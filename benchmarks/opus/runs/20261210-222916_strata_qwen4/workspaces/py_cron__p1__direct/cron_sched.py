"""Parser e iteratore per espressioni cron a 5 campi.

Campi: minuto ora giorno_mese mese giorno_settimana

Sintassi supportata per ogni campo:
    *        tutti i valori
    n        valore singolo
    a-b      intervallo inclusivo
    a,b,c    lista (ogni elemento può essere uno qualsiasi dei formati)
    */n      step sull'intero intervallo
    a-b/n    step su un intervallo
    a/n      step da a fino al massimo del campo

Giorno della settimana: 0-7, dove sia 0 che 7 indicano domenica.
Se sia giorno_mese sia giorno_settimana sono ristretti (non '*'), un giorno
corrisponde se soddisfa almeno uno dei due (semantica standard di cron).
"""

from datetime import datetime, timedelta, timezone

__all__ = ["CronExpression", "parse", "next_runs"]

# (nome, minimo, massimo)
_FIELDS = (
    ("minuto", 0, 59),
    ("ora", 0, 23),
    ("giorno_mese", 1, 31),
    ("mese", 1, 12),
    ("giorno_settimana", 0, 7),
)

# Orizzonte massimo di ricerca: copre anche il 29 febbraio (gli anni
# secolari non bisestili possono creare buchi fino a 8 anni).
_MAX_SEARCH_DAYS = 366 * 30


def _parse_int(token, name, lo, hi):
    if not token.isdigit():
        raise ValueError(f"valore non valido {token!r} nel campo {name}")
    value = int(token)
    if not lo <= value <= hi:
        raise ValueError(
            f"valore {value} fuori intervallo [{lo}-{hi}] nel campo {name}"
        )
    return value


def _parse_field(text, name, lo, hi):
    if text == "":
        raise ValueError(f"campo {name} vuoto")
    values = set()
    for part in text.split(","):
        if part == "":
            raise ValueError(f"elemento vuoto nella lista del campo {name}")
        if part.count("/") > 1:
            raise ValueError(f"step non valido {part!r} nel campo {name}")
        base, sep, step_txt = part.partition("/")
        if sep:
            if not step_txt.isdigit() or int(step_txt) == 0:
                raise ValueError(f"step non valido {part!r} nel campo {name}")
            step = int(step_txt)
        else:
            step = 1

        if base == "*":
            start, end = lo, hi
        elif "-" in base:
            a, dash, b = base.partition("-")
            start = _parse_int(a, name, lo, hi)
            end = _parse_int(b, name, lo, hi)
            if start > end:
                raise ValueError(
                    f"intervallo invertito {base!r} nel campo {name}"
                )
        else:
            start = _parse_int(base, name, lo, hi)
            end = hi if sep else start

        values.update(range(start, end + 1, step))
    return frozenset(values)


class CronExpression:
    """Espressione cron a 5 campi già validata."""

    def __init__(self, expr):
        if not isinstance(expr, str):
            raise ValueError("l'espressione cron deve essere una stringa")
        parts = expr.split()
        if len(parts) != 5:
            raise ValueError(
                f"l'espressione cron deve avere 5 campi, trovati {len(parts)}"
            )
        self.expr = expr
        parsed = [
            _parse_field(p, name, lo, hi)
            for p, (name, lo, hi) in zip(parts, _FIELDS)
        ]
        self.minutes, self.hours, self.days, self.months, dow = parsed
        # 7 == domenica == 0
        self.weekdays = frozenset(0 if d == 7 else d for d in dow)
        self._dom_star = parts[2].startswith("*")
        self._dow_star = parts[4].startswith("*")
        self._sorted_hours = sorted(self.hours)
        self._sorted_minutes = sorted(self.minutes)

    def _day_matches(self, d):
        if d.month not in self.months:
            return False
        dom_ok = d.day in self.days
        # Python: lunedì=0 ... domenica=6  ->  cron: domenica=0 ... sabato=6
        dow_ok = (d.weekday() + 1) % 7 in self.weekdays
        if self._dom_star and self._dow_star:
            return True
        if self._dom_star:
            return dow_ok
        if self._dow_star:
            return dom_ok
        return dom_ok or dow_ok

    def iter_after(self, start_dt):
        """Genera indefinitamente i datetime UTC strettamente successivi a start_dt."""
        start = _to_utc(start_dt)
        # primo minuto intero strettamente successivo
        current = start.replace(second=0, microsecond=0) + timedelta(minutes=1)
        day = current.replace(hour=0, minute=0)
        first_day = True
        days_without_match = 0
        while True:
            if self._day_matches(day):
                days_without_match = 0
                for h in self._sorted_hours:
                    for m in self._sorted_minutes:
                        candidate = day.replace(hour=h, minute=m)
                        if first_day and candidate < current:
                            continue
                        yield candidate
            else:
                days_without_match += 1
                if days_without_match > _MAX_SEARCH_DAYS:
                    raise ValueError(
                        f"l'espressione {self.expr!r} non produce mai esecuzioni"
                    )
            first_day = False
            day += timedelta(days=1)

    def matches(self, dt):
        dt = _to_utc(dt)
        return (
            self._day_matches(dt)
            and dt.hour in self.hours
            and dt.minute in self.minutes
        )

    def __repr__(self):
        return f"CronExpression({self.expr!r})"


def _to_utc(dt):
    if not isinstance(dt, datetime):
        raise TypeError("start_dt deve essere un datetime")
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def parse(expr):
    """Valida e restituisce un CronExpression; ValueError se non valida."""
    return CronExpression(expr)


def next_runs(expr, start_dt, count=5):
    """Restituisce i prossimi `count` datetime UTC strettamente successivi a start_dt.

    start_dt naive è interpretato come UTC; se aware viene convertito in UTC.
    Solleva ValueError per espressioni non valide o che non scattano mai.
    """
    cron = expr if isinstance(expr, CronExpression) else CronExpression(expr)
    if isinstance(count, bool) or not isinstance(count, int) or count < 0:
        raise ValueError("count deve essere un intero >= 0")
    result = []
    if count == 0:
        _to_utc(start_dt)
        return result
    for dt in cron.iter_after(start_dt):
        result.append(dt)
        if len(result) >= count:
            break
    return result

"""Parser e iteratore di espressioni cron a 5 campi.

Campi: minuto, ora, giorno_mese, mese, giorno_settimana.
Sintassi supportata per ogni campo: ``*``, numeri, intervalli ``a-b``,
liste ``a,b,c``, step ``*/n`` e ``a-b/n`` (anche combinati nelle liste).

Semantica giorno_mese / giorno_settimana come in Vixie cron: se entrambi i
campi sono ristretti (cioè non ``*``), una data corrisponde se soddisfa
almeno uno dei due. Il giorno della settimana va da 0 (domenica) a 6
(sabato); 7 è accettato come alias della domenica.
"""

from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from typing import FrozenSet, Iterator, List

__all__ = ["CronExpr", "parse", "iter_runs", "next_runs"]

# (nome, minimo, massimo)
_FIELDS = (
    ("minuto", 0, 59),
    ("ora", 0, 23),
    ("giorno_mese", 1, 31),
    ("mese", 1, 12),
    ("giorno_settimana", 0, 7),
)

# Limite di ricerca: con combinazioni valide il gap massimo è ~8 anni
# (29 febbraio attraverso un secolo non bisestile).
_MAX_SEARCH_DAYS = 366 * 30


def _parse_int(token: str, name: str, lo: int, hi: int) -> int:
    if not token or not token.isdigit():
        raise ValueError(f"valore non valido {token!r} nel campo {name}")
    value = int(token)
    if not lo <= value <= hi:
        raise ValueError(
            f"valore {value} fuori intervallo [{lo}-{hi}] nel campo {name}"
        )
    return value


def _parse_field(spec: str, name: str, lo: int, hi: int) -> FrozenSet[int]:
    if not spec:
        raise ValueError(f"campo {name} vuoto")
    values = set()
    for part in spec.split(","):
        if not part:
            raise ValueError(f"elemento vuoto nella lista del campo {name}")
        if "/" in part:
            base, _, step_s = part.partition("/")
            if "/" in step_s:
                raise ValueError(f"step multiplo non valido {part!r} nel campo {name}")
            if not step_s.isdigit() or int(step_s) == 0:
                raise ValueError(f"step non valido {step_s!r} nel campo {name}")
            step = int(step_s)
        else:
            base, step = part, 1

        if base == "*":
            start, end = lo, hi
        elif "-" in base:
            a, _, b = base.partition("-")
            start = _parse_int(a, name, lo, hi)
            end = _parse_int(b, name, lo, hi)
            if start > end:
                raise ValueError(f"intervallo invertito {base!r} nel campo {name}")
        else:
            if "/" in part:
                raise ValueError(
                    f"step ammesso solo su '*' o intervalli: {part!r} nel campo {name}"
                )
            start = end = _parse_int(base, name, lo, hi)

        values.update(range(start, end + 1, step))
    return frozenset(values)


@dataclass(frozen=True)
class CronExpr:
    minutes: FrozenSet[int]
    hours: FrozenSet[int]
    days: FrozenSet[int]
    months: FrozenSet[int]
    weekdays: FrozenSet[int]  # 0=domenica ... 6=sabato
    dom_restricted: bool
    dow_restricted: bool

    def matches_date(self, d: date) -> bool:
        if d.month not in self.months:
            return False
        dom_ok = d.day in self.days
        # date.weekday(): lunedì=0 ... domenica=6 -> cron: domenica=0
        dow_ok = (d.weekday() + 1) % 7 in self.weekdays
        if self.dom_restricted and self.dow_restricted:
            return dom_ok or dow_ok
        if self.dom_restricted:
            return dom_ok
        if self.dow_restricted:
            return dow_ok
        return True

    def matches(self, dt: datetime) -> bool:
        return (
            dt.minute in self.minutes
            and dt.hour in self.hours
            and self.matches_date(dt.date())
        )


def parse(expr: str) -> CronExpr:
    """Analizza un'espressione cron a 5 campi. Solleva ValueError se non valida."""
    if not isinstance(expr, str):
        raise ValueError("l'espressione cron deve essere una stringa")
    parts = expr.split()
    if len(parts) != 5:
        raise ValueError(
            f"l'espressione cron deve avere 5 campi, trovati {len(parts)}: {expr!r}"
        )
    sets = [
        _parse_field(spec, name, lo, hi)
        for spec, (name, lo, hi) in zip(parts, _FIELDS)
    ]
    minutes, hours, days, months, weekdays = sets
    weekdays = frozenset(0 if d == 7 else d for d in weekdays)
    dom_restricted = not parts[2].startswith("*")
    dow_restricted = not parts[4].startswith("*")

    cron = CronExpr(
        minutes, hours, days, months, weekdays, dom_restricted, dow_restricted
    )

    # Rifiuta combinazioni giorno/mese che non possono mai verificarsi
    # (es. "0 0 30 2 *"), a meno che il giorno settimana offra alternative.
    if dom_restricted and not dow_restricted:
        possible = any(
            d <= calendar.monthrange(2000, m)[1]  # 2000 è bisestile: feb=29
            for m in months
            for d in days
        )
        if not possible:
            raise ValueError(f"l'espressione cron non può mai verificarsi: {expr!r}")
    return cron


def _to_utc(dt: datetime) -> datetime:
    if not isinstance(dt, datetime):
        raise TypeError("start_dt deve essere un datetime")
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def iter_runs(expr, start_dt: datetime) -> Iterator[datetime]:
    """Itera (all'infinito) sulle esecuzioni strettamente successive a start_dt.

    ``expr`` può essere una stringa o un CronExpr già analizzato.
    Un ``start_dt`` naive è interpretato come UTC. I risultati sono
    datetime UTC aware con secondi e microsecondi a zero.
    """
    cron = expr if isinstance(expr, CronExpr) else parse(expr)
    start = _to_utc(start_dt)
    # Primo minuto candidato: strettamente dopo start.
    current = start.replace(second=0, microsecond=0) + timedelta(minutes=1)

    minutes = sorted(cron.minutes)
    hours = sorted(cron.hours)

    day = current.date()
    first_day = True
    days_without_match = 0
    while True:
        if cron.matches_date(day):
            days_without_match = 0
            for h in hours:
                if first_day and h < current.hour:
                    continue
                for m in minutes:
                    if first_day and h == current.hour and m < current.minute:
                        continue
                    yield datetime.combine(day, time(h, m), tzinfo=timezone.utc)
        else:
            days_without_match += 1
            if days_without_match > _MAX_SEARCH_DAYS:
                raise ValueError("nessuna esecuzione trovata nell'intervallo di ricerca")
        first_day = False
        if day == date.max:
            return
        day += timedelta(days=1)


def next_runs(expr: str, start_dt: datetime, count: int = 5) -> List[datetime]:
    """Restituisce i prossimi ``count`` datetime UTC successivi a ``start_dt``.

    Solleva ValueError se l'espressione non è valida o se count è negativo.
    """
    if not isinstance(count, int) or isinstance(count, bool) or count < 0:
        raise ValueError("count deve essere un intero >= 0")
    cron = parse(expr)  # valida subito, anche se count == 0
    result: List[datetime] = []
    if count == 0:
        return result
    for dt in iter_runs(cron, start_dt):
        result.append(dt)
        if len(result) >= count:
            break
    return result

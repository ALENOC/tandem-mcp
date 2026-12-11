"""Parser e iteratore per espressioni cron a 5 campi.

Campi: minuto ora giorno_mese mese giorno_settimana

Sintassi supportata per ogni campo:
  *          tutti i valori
  n          valore singolo
  a-b        intervallo inclusivo
  a,b,c      lista (ogni elemento può essere uno qualsiasi degli altri forme)
  */n        step su tutto l'intervallo
  a-b/n      step su un intervallo
  a/n        step da a fino al massimo del campo

Giorno della settimana: 0-7, dove 0 e 7 indicano entrambi domenica.
Come nel cron standard, se sia giorno_mese sia giorno_settimana sono
ristretti (non '*'), basta che uno dei due corrisponda (semantica OR).

Tutti i calcoli avvengono in UTC: i datetime naive sono interpretati come
UTC, quelli aware vengono convertiti in UTC.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import FrozenSet, Iterator, List

__all__ = ["CronExpr", "parse", "iter_runs", "next_runs"]

# (nome, minimo, massimo)
_FIELDS = [
    ("minuto", 0, 59),
    ("ora", 0, 23),
    ("giorno_mese", 1, 31),
    ("mese", 1, 12),
    ("giorno_settimana", 0, 7),
]

# Limite di ricerca: 8 anni coprono sempre almeno un 29 febbraio.
_MAX_SEARCH_DAYS = 366 * 8 + 2


@dataclass(frozen=True)
class CronExpr:
    minutes: FrozenSet[int]
    hours: FrozenSet[int]
    days: FrozenSet[int]
    months: FrozenSet[int]
    weekdays: FrozenSet[int]  # 0 = domenica ... 6 = sabato
    dom_any: bool
    dow_any: bool

    def matches_day(self, d: datetime) -> bool:
        if d.month not in self.months:
            return False
        dom_ok = d.day in self.days
        # Python: lunedì=0 ... domenica=6  ->  cron: domenica=0 ... sabato=6
        dow_ok = (d.weekday() + 1) % 7 in self.weekdays
        if self.dom_any and self.dow_any:
            return True
        if self.dom_any:
            return dow_ok
        if self.dow_any:
            return dom_ok
        return dom_ok or dow_ok

    def matches(self, dt: datetime) -> bool:
        return (
            dt.minute in self.minutes
            and dt.hour in self.hours
            and self.matches_day(dt)
        )


def _parse_int(text: str, name: str) -> int:
    if not text.isdigit():
        raise ValueError(f"valore non numerico {text!r} nel campo {name}")
    return int(text)


def _parse_field(text: str, name: str, lo: int, hi: int) -> FrozenSet[int]:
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
            step = _parse_int(step_txt, name)
            if step <= 0:
                raise ValueError(f"step deve essere > 0 nel campo {name}")
        else:
            step = 1

        if base == "*":
            start, end = lo, hi
        elif "-" in base:
            a, _, b = base.partition("-")
            start, end = _parse_int(a, name), _parse_int(b, name)
            if start > end:
                raise ValueError(
                    f"intervallo invertito {base!r} nel campo {name}"
                )
        else:
            start = _parse_int(base, name)
            # "a/n" significa da a fino al massimo del campo
            end = hi if sep else start

        if start < lo or end > hi:
            raise ValueError(
                f"valore fuori intervallo {lo}-{hi} in {part!r} (campo {name})"
            )
        values.update(range(start, end + 1, step))
    return frozenset(values)


def parse(expr: str) -> CronExpr:
    """Analizza un'espressione cron a 5 campi. Solleva ValueError se non valida."""
    if not isinstance(expr, str):
        raise ValueError("l'espressione cron deve essere una stringa")
    parts = expr.split()
    if len(parts) != 5:
        raise ValueError(
            f"attesi 5 campi, trovati {len(parts)} in {expr!r}"
        )
    sets = [
        _parse_field(text, name, lo, hi)
        for text, (name, lo, hi) in zip(parts, _FIELDS)
    ]
    minutes, hours, days, months, weekdays = sets
    weekdays = frozenset(0 if d == 7 else d for d in weekdays)
    return CronExpr(
        minutes=minutes,
        hours=hours,
        days=days,
        months=months,
        weekdays=weekdays,
        dom_any=parts[2] == "*",
        dow_any=parts[4] == "*",
    )


def _to_utc(dt: datetime) -> datetime:
    if not isinstance(dt, datetime):
        raise TypeError("start_dt deve essere un datetime")
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def iter_runs(expr: "str | CronExpr", start_dt: datetime) -> Iterator[datetime]:
    """Generatore infinito degli istanti (UTC, aware) strettamente successivi a start_dt.

    Solleva ValueError se l'espressione non può mai corrispondere
    (es. "0 0 30 2 *").
    """
    cron = parse(expr) if isinstance(expr, str) else expr
    minutes = sorted(cron.minutes)
    hours = sorted(cron.hours)

    # Primo minuto candidato: il minuto intero successivo a start_dt.
    cur = _to_utc(start_dt).replace(second=0, microsecond=0) + timedelta(minutes=1)
    day = cur.replace(hour=0, minute=0)
    first_day = True
    days_without_match = 0

    while True:
        if cron.matches_day(day):
            days_without_match = 0
            for h in hours:
                if first_day and h < cur.hour:
                    continue
                for m in minutes:
                    if first_day and h == cur.hour and m < cur.minute:
                        continue
                    yield day.replace(hour=h, minute=m)
        else:
            days_without_match += 1
            if days_without_match > _MAX_SEARCH_DAYS:
                raise ValueError(
                    "l'espressione cron non corrisponde mai a una data valida"
                )
        first_day = False
        day += timedelta(days=1)


def next_runs(expr: str, start_dt: datetime, count: int = 5) -> List[datetime]:
    """Restituisce i prossimi `count` datetime UTC strettamente successivi a start_dt."""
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

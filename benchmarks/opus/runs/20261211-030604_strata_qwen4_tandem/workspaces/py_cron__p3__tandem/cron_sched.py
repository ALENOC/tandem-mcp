"""Parser e iteratore di espressioni cron a 5 campi.

Campi: minuto, ora, giorno_mese, mese, giorno_settimana.
Sintassi supportata per ogni campo: '*', numero singolo, intervallo 'a-b',
lista 'a,b,c' (gli elementi possono essere intervalli o step), step '*/n'
e 'a-b/n'. Il giorno_settimana usa 0=domenica ... 6=sabato; 7 e' accettato
come domenica.

Solo libreria standard Python 3.
"""

import calendar
from datetime import datetime, timedelta, timezone

UTC = timezone.utc

# (nome campo, valore minimo, valore massimo)
FIELD_SPECS = (
    ("minute", 0, 59),
    ("hour", 0, 23),
    ("day", 1, 31),
    ("month", 1, 12),
    ("weekday", 0, 6),
)

# Limite di ricerca: se nessuna data corrisponde entro questo periodo,
# l'iterazione termina con ValueError.
MAX_YEARS = 5


class CronExpr:
    """Espressione cron compilata: insiemi di valori validi per ogni campo."""

    def __init__(self, expr):
        if not isinstance(expr, str):
            raise ValueError("cron expression must be a string")
        fields = expr.split()
        if len(fields) != 5:
            raise ValueError(
                "cron expression must have 5 fields, got %d" % len(fields)
            )
        self.expr = expr
        self.minutes = _parse_field(fields[0], 0, 59)
        self.hours = _parse_field(fields[1], 0, 23)
        self.days = _parse_field(fields[2], 1, 31)
        self.months = _parse_field(fields[3], 1, 12)
        # Nel campo giorno_settimana il valore 7 e' accettato come domenica.
        self.weekdays = _parse_field(fields[4], 0, 6, seven_is_zero=True)
        # Regola OR del giorno: se giorno_mese e giorno_settimana sono entrambi
        # ristretti (non '*'), basta che uno dei due corrisponda.
        self.day_restricted = fields[2] != "*"
        self.weekday_restricted = fields[4] != "*"
        self.day_mode = "or" if (self.day_restricted and self.weekday_restricted) else "any"

    def day_matches(self, dt):
        """True se il giorno di dt soddisfa la regola giorno_mese/giorno_settimana."""
        dom_ok = dt.day in self.days
        # Python: lunedi=0 ... domenica=6; cron: 0=domenica ... 6=sabato.
        cron_dow = (dt.weekday() + 1) % 7
        dow_ok = cron_dow in self.weekdays
        if self.day_mode == "or":
            return dom_ok or dow_ok
        if self.day_restricted:
            return dom_ok
        if self.weekday_restricted:
            return dow_ok
        return True

    def __repr__(self):
        return "CronExpr(%r)" % self.expr


def _parse_field(token, lo, hi, seven_is_zero=False):
    """Compila un singolo campo in un insieme di valori validi."""
    values = set()
    for part in token.split(","):
        if not part:
            raise ValueError("empty token in cron field: %r" % token)
        step = 1
        spec = part
        if "/" in part:
            spec, _, step_s = part.partition("/")
            step = _parse_int(step_s, "step")
            if step <= 0:
                raise ValueError("step must be > 0 in cron field: %r" % token)
        if spec == "*":
            start, end = lo, hi
        elif "-" in spec:
            a_s, _, b_s = spec.partition("-")
            start = _parse_int(a_s, "range start")
            end = _parse_int(b_s, "range end")
            if start > end:
                raise ValueError(
                    "invalid range %r: start greater than end" % spec
                )
        else:
            start = end = _parse_int(spec, "value")
            if seven_is_zero and start == 7:
                start = end = 0  # 7 e' accettato come domenica
        if start < lo or end > hi:
            raise ValueError(
                "value out of range %d-%d in field %r (allowed %d-%d)"
                % (start, end, token, lo, hi)
            )
        values.update(range(start, end + 1, step))
    return frozenset(values)


def _parse_int(text, what):
    """Converte un token in int; solleva ValueError se non numerico."""
    try:
        return int(text)
    except ValueError:
        raise ValueError("non-numeric %s in cron field: %r" % (what, text))


def parse(expr):
    """Compila un'espressione cron e restituisce una CronExpr."""
    return CronExpr(expr)


def _to_utc(dt):
    """Normalizza start_dt: naive interpretato come UTC, aware convertito in UTC."""
    if not isinstance(dt, datetime):
        raise ValueError("start_dt must be a datetime")
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _next_day(cur, days_in_month):
    """Il giorno successivo a cur (o il primo giorno del mese/anno successivo)."""
    if cur.day >= days_in_month:
        if cur.month == 12:
            return cur.replace(year=cur.year + 1, month=1, day=1,
                               hour=0, minute=0)
        return cur.replace(month=cur.month + 1, day=1, hour=0, minute=0)
    return cur.replace(day=cur.day + 1, hour=0, minute=0)


def _iter_runs(cron, start_dt):
    """Generatore di run successivi a start_dt (escluso), in ordine."""
    cur = _to_utc(start_dt)
    # Il primo run deve essere strettamente successivo a start_dt.
    cur = cur.replace(second=0, microsecond=0) + timedelta(minutes=1)
    limit_year = cur.year + MAX_YEARS
    while cur.year <= limit_year:
        if cur.month not in cron.months:
            # Salta all'inizio del mese successivo.
            if cur.month == 12:
                cur = cur.replace(year=cur.year + 1, month=1, day=1,
                                  hour=0, minute=0)
            else:
                cur = cur.replace(month=cur.month + 1, day=1,
                                  hour=0, minute=0)
            continue
        days_in_month = calendar.monthrange(cur.year, cur.month)[1]
        if cur.day > days_in_month or not cron.day_matches(cur):
            # Salta al giorno successivo (o al mese successivo).
            cur = _next_day(cur, days_in_month)
            continue
        if cur.hour not in cron.hours:
            # Salta all'ora successiva; se non ci sono altre ore nel giorno,
            # passa al giorno successivo.
            next_hours = [h for h in cron.hours if h > cur.hour]
            if next_hours:
                cur = cur.replace(hour=min(next_hours), minute=0)
            else:
                cur = _next_day(cur, days_in_month)
            continue
        if cur.minute not in cron.minutes:
            next_minutes = [m for m in cron.minutes if m > cur.minute]
            if next_minutes:
                cur = cur.replace(minute=min(next_minutes))
            else:
                # Nessuna altro minuto nell'ora corrente: prova l'ora
                # successiva dello stesso giorno, o il giorno successivo.
                next_hours = [h for h in cron.hours if h > cur.hour]
                if next_hours:
                    cur = cur.replace(hour=min(next_hours), minute=0)
                else:
                    cur = _next_day(cur, days_in_month)
            continue
        yield cur
        # Run trovato: il successivo parte dal minuto seguente.
        cur = cur + timedelta(minutes=1)


def iter_runs(expr, start_dt):
    """Generatore di run successivi a start_dt per l'espressione cron data."""
    cron = parse(expr)
    return _iter_runs(cron, start_dt)


def next_runs(expr, start_dt, count=5):
    """Restituisce i prossimi count datetime UTC strettamente successivi a start_dt."""
    if not isinstance(count, int) or isinstance(count, bool):
        raise ValueError("count must be an integer")
    if count < 0:
        raise ValueError("count must be >= 0")
    if count == 0:
        return []
    cron = parse(expr)
    runs = []
    for run in _iter_runs(cron, start_dt):
        runs.append(run)
        if len(runs) == count:
            break
    if len(runs) < count:
        raise ValueError(
            "no matching datetime within %d years for expression %r"
            % (MAX_YEARS, expr)
        )
    return runs
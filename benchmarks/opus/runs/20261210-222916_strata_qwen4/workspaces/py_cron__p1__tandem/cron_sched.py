"""Parser e iteratore di espressioni cron a 5 campi.

Campi: minuto, ora, giorno_mese, mese, giorno_settimana.
Sintassi per campo: '*', numero singolo, intervallo 'a-b', lista 'a,b,c'
(elementi possono essere intervalli o step), step '*/n' e 'a-b/n'.
"""

from datetime import datetime, timedelta, timezone

UTC = timezone.utc

# (nome, min, max, allow_seven)
_FIELD_BOUNDS = (
    ("minute", 0, 59, False),
    ("hour", 0, 23, False),
    ("day", 1, 31, False),
    ("month", 1, 12, False),
    ("dow", 0, 6, True),
)

# Limite di ricerca in giorni per evitare cicli infiniti su espressioni
# impossibili (es. '0 0 31 2 *').
_MAX_SEARCH_DAYS = 366 * 5


def _parse_int(token, what):
    if not token.isdigit():
        raise ValueError("token non numerico in {}: {!r}".format(what, token))
    return int(token)


def _in_range(value, lo, hi, allow_seven):
    return lo <= value <= hi or (allow_seven and value == 7)


def _parse_field(token, lo, hi, allow_seven):
    """Ritorna (values, is_star) per un singolo campo cron."""
    if token == "*":
        return frozenset(range(lo, hi + 1)), True
    values = set()
    for part in token.split(","):
        if part == "":
            raise ValueError("token vuoto nel campo: {!r}".format(token))
        step = 1
        base = part
        if "/" in part:
            base, _, step_text = part.partition("/")
            step = _parse_int(step_text, "step")
            if step <= 0:
                raise ValueError("step deve essere > 0: {!r}".format(token))
        if base == "*":
            start, end = lo, hi
        elif "-" in base:
            a_text, _, b_text = base.partition("-")
            a = _parse_int(a_text, "intervallo")
            b = _parse_int(b_text, "intervallo")
            if not _in_range(a, lo, hi, allow_seven):
                raise ValueError("valore fuori range: {}".format(a))
            if not _in_range(b, lo, hi, allow_seven):
                raise ValueError("valore fuori range: {}".format(b))
            if a > b:
                raise ValueError("intervallo con a > b: {!r}".format(token))
            start, end = a, b
        else:
            if "/" in part:
                raise ValueError("step ammesso solo con '*' o intervallo")
            v = _parse_int(base, "valore")
            if not _in_range(v, lo, hi, allow_seven):
                raise ValueError("valore fuori range: {}".format(v))
            values.add(v)
            continue
        values.update(range(start, end + 1, step))
    if allow_seven and 7 in values:
        values.discard(7)
        values.add(0)
    return frozenset(values), False


class CronExpr:
    """Espressione cron compilata: insiemi di valori ammessi per campo."""

    def __init__(self, minutes, hours, days, months, dow, dom_star, dow_star):
        self.minutes = minutes
        self.hours = hours
        self.days = days
        self.months = months
        self.dow = dow
        self.dom_star = dom_star
        self.dow_star = dow_star

    def date_matches(self, day):
        """True se il giorno soddisfa la semantica cron standard.

        Se sia giorno_mese sia giorno_settimana sono ristretti (non '*'),
        la data corrisponde se soddisfa UNO dei due (OR); altrimenti si
        applica quello ristretto.
        """
        if day.month not in self.months:
            return False
        if self.dom_star and self.dow_star:
            return True
        dom_ok = day.day in self.days
        dow_ok = ((day.weekday() + 1) % 7) in self.dow
        if self.dom_star:
            return dow_ok
        if self.dow_star:
            return dom_ok
        return dom_ok or dow_ok


def parse(expr):
    """Compila un'espressione cron a 5 campi in un CronExpr."""
    if not isinstance(expr, str):
        raise ValueError("expr deve essere una stringa")
    fields = expr.split()
    if len(fields) != 5:
        raise ValueError(
            "l'espressione deve avere 5 campi, trovati {}".format(len(fields))
        )
    parsed = []
    for token, (name, lo, hi, allow_seven) in zip(fields, _FIELD_BOUNDS):
        parsed.append(_parse_field(token, lo, hi, allow_seven))
    (minutes, m_star) = parsed[0]
    (hours, h_star) = parsed[1]
    (days, dom_star) = parsed[2]
    (months, mo_star) = parsed[3]
    (dow, dow_star) = parsed[4]
    return CronExpr(minutes, hours, days, months, dow, dom_star, dow_star)


def next_runs(expr, start_dt, count=5):
    """I prossimi `count` datetime UTC strettamente successivi a start_dt.

    start_dt naive viene interpretato come UTC; aware viene convertito in UTC.
    I risultati hanno secondi e microsecondi a 0 e sono in ordine crescente.
    """
    cron = parse(expr)
    if isinstance(count, bool) or not isinstance(count, int) or count < 0:
        raise ValueError("count deve essere un intero >= 0")
    if not isinstance(start_dt, datetime):
        raise ValueError("start_dt deve essere un datetime")
    if start_dt.tzinfo is None:
        start = start_dt.replace(tzinfo=UTC)
    else:
        start = start_dt.astimezone(UTC)

    results = []
    day = start.date()
    limit = start.date() + timedelta(days=_MAX_SEARCH_DAYS)
    hours = sorted(cron.hours)
    minutes = sorted(cron.minutes)
    # Confine esclusivo sul primo giorno: i candidati <= start vengono saltati.
    cur_hour = start.hour
    cur_minute = start.minute

    while len(results) < count:
        if day > limit:
            raise ValueError(
                "nessuna data corrispondente entro il limite di ricerca"
            )
        if not cron.date_matches(day):
            day += timedelta(days=1)
            cur_hour = -1
            cur_minute = -1
            continue
        found = False
        for h in hours:
            if h < cur_hour:
                continue
            for m in minutes:
                if h == cur_hour and m <= cur_minute:
                    continue
                cand = datetime(day.year, day.month, day.day, h, m, tzinfo=UTC)
                results.append(cand)
                cur_hour = h
                cur_minute = m
                found = True
                break
            if found:
                break
        if not found:
            day += timedelta(days=1)
            cur_hour = -1
            cur_minute = -1
    return results
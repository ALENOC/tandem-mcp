"""Parser e iteratore di espressioni cron a 5 campi.

Formato dell'espressione::

    minuto  ora  giorno_mese  mese  giorno_settimana

Sintassi supportata per ogni campo: ``*``, numero, intervallo ``a-b``,
lista ``a,b,c`` (gli elementi possono essere intervalli o step), step ``*/n``
e ``a-b/n``.

Giorno della settimana: 0 e 7 sono domenica, 1 e' lunedi' e cosi via.
Tutti i risultati di :func:`next_runs` sono datetime timezone-aware in UTC,
con secondi e microsecondi a 0.
"""

from datetime import date, datetime, timedelta, timezone

UTC = timezone.utc

FIELD_NAMES = ("minute", "hour", "day_of_month", "month", "day_of_week")
FIELD_RANGES = ((0, 59), (0, 23), (1, 31), (1, 12), (0, 7))

# Limite di ricerca: espressioni mai soddisfacibili (es. "0 0 30 2 *")
# sollevano ValueError invece di ciclare all'infinito.
MAX_SEARCH_DAYS = 366 * 5


def _parse_int(text, what):
    """Converte ``text`` in int, sollevando ValueError se non e' numerico."""
    if not text or not text.isdigit():
        raise ValueError("token non numerico %r in %s" % (text, what))
    return int(text)


def _parse_field(token, low, high, name):
    """Interpreta un singolo campo.

    Ritorna ``(valori_ordinati, restricted)`` dove ``restricted`` e' True se
    il campo e' ristretto, cioe' non e' esattamente ``*``.
    """
    values = set()
    restricted = token != "*"
    for part in token.split(","):
        part = part.strip()
        if not part:
            raise ValueError("token vuoto nel campo %r" % name)
        base, slash, step_text = part.partition("/")
        if slash:
            step = _parse_int(step_text, "step del campo %r" % name)
            if step <= 0:
                raise ValueError("step deve essere > 0 nel campo %r" % name)
        else:
            step = 1
        if base == "*":
            start, end = low, high
        elif "-" in base:
            left, _, right = base.partition("-")
            start = _parse_int(left, "intervallo del campo %r" % name)
            end = _parse_int(right, "intervallo del campo %r" % name)
            if start > end:
                raise ValueError(
                    "intervallo invertito (%d > %d) nel campo %r" % (start, end, name)
                )
        else:
            start = _parse_int(base, "valore del campo %r" % name)
            # Un numero singolo con step va dal numero al massimo del campo.
            end = high if slash else start
        if not low <= start <= high or not low <= end <= high:
            raise ValueError(
                "valore fuori range (%d-%d, atteso %d-%d) nel campo %r"
                % (start, end, low, high, name)
            )
        values.update(range(start, end + 1, step))
    return sorted(values), restricted


class CronExpression:
    """Espressione cron a 5 campi compilata e interrogabile."""

    def __init__(self, expr):
        if not isinstance(expr, str):
            raise ValueError("l'espressione cron deve essere una stringa")
        fields = expr.split()
        if len(fields) != 5:
            raise ValueError(
                "l'espressione cron deve avere esattamente 5 campi, ricevuti %d"
                % len(fields)
            )
        self.raw = fields
        self.minutes, _ = _parse_field(fields[0], *FIELD_RANGES[0], name=FIELD_NAMES[0])
        self.hours, _ = _parse_field(fields[1], *FIELD_RANGES[1], name=FIELD_NAMES[1])
        self.days_of_month, dom_restricted = _parse_field(
            fields[2], *FIELD_RANGES[2], name=FIELD_NAMES[2]
        )
        self.months, _ = _parse_field(fields[3], *FIELD_RANGES[3], name=FIELD_NAMES[3])
        dow, dow_restricted = _parse_field(fields[4], *FIELD_RANGES[4], name=FIELD_NAMES[4])
        # 7 e' un sinonimo di 0 (domenica).
        self.days_of_week = sorted({0 if d == 7 else d for d in dow})

        self._minutes = set(self.minutes)
        self._hours = set(self.hours)
        self._dom = set(self.days_of_month)
        self._months = set(self.months)
        self._dow = set(self.days_of_week)
        self.dom_restricted = dom_restricted
        self.dow_restricted = dow_restricted

    def day_matches(self, day):
        """Applica la regola Vixie cron su giorno_mese / giorno_settimana."""
        if day.month not in self._months:
            return False
        dom_ok = day.day in self._dom
        dow_ok = (day.isoweekday() % 7) in self._dow
        if self.dom_restricted and self.dow_restricted:
            return dom_ok or dow_ok
        if self.dom_restricted:
            return dom_ok
        if self.dow_restricted:
            return dow_ok
        return True

    def next_runs(self, start_dt, count=5):
        """I prossimi ``count`` datetime UTC strettamente successivi a ``start_dt``."""
        if not isinstance(count, int) or count <= 0:
            raise ValueError("count deve essere un intero > 0")
        start = _as_utc(start_dt)
        # Il cursor resta all'intero minuto di start: cosi' un run nello stesso
        # minuto ma con secondi a 0 e' ancora strettamente successivo a start.
        cursor = start.replace(second=0, microsecond=0)
        results = []
        day = cursor.date()
        limit = (start + timedelta(days=MAX_SEARCH_DAYS)).date()
        while len(results) < count:
            if day > limit:
                raise ValueError(
                    "nessuna corrispondenza entro %d giorni: espressione non soddisfacibile"
                    % MAX_SEARCH_DAYS
                )
            if day.month not in self._months:
                # Salta l'intero mese non corrispondente.
                later = [m for m in self.months if m > day.month]
                if later:
                    day = date(day.year, later[0], 1)
                else:
                    day = date(day.year + 1, self.months[0], 1)
                continue
            if self.day_matches(day):
                for hour in self.hours:
                    for minute in self.minutes:
                        candidate = datetime(
                            day.year, day.month, day.day, hour, minute, tzinfo=UTC
                        )
                        if candidate > cursor:
                            results.append(candidate)
                            if len(results) == count:
                                break
                    if len(results) == count:
                        break
            day += timedelta(days=1)
        return results

    def iter_runs(self, start_dt):
        """Generatore infinito di run successivi a ``start_dt``."""
        cursor = start_dt
        while True:
            batch = self.next_runs(cursor, 1)
            cursor = batch[0]
            yield batch[0]


def _as_utc(dt):
    """Interpreta un datetime naive come UTC e converte gli aware in UTC."""
    if not isinstance(dt, datetime):
        raise ValueError("start_dt deve essere un datetime")
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def next_runs(expr, start_dt, count=5):
    """Prossimi ``count`` datetime UTC strettamente successivi a ``start_dt``."""
    return CronExpression(expr).next_runs(start_dt, count)
"""Parser and iterator for 5 field cron expressions.

Supported syntax for every field: ``*``, ``N``, ``A-B``, ``A,B,C``, ``*/N``
and ``A-B/N``.  The fields are, in order: minute, hour, day of month, month
and day of week (0 = Sunday, 7 is also accepted as Sunday).

Public entry point: ``next_runs(expr, start_dt, count=5)``.
"""

from datetime import datetime, timedelta, timezone
from itertools import islice

UTC = timezone.utc

#: Maximum span searched before giving up with a ValueError.
MAX_SEARCH_YEARS = 5

_FIELD_SPECS = (
    ("minute", 0, 59),
    ("hour", 0, 23),
    ("day_of_month", 1, 31),
    ("month", 1, 12),
    ("day_of_week", 0, 7),
)


def _is_number(token):
    """True only for plain ASCII digit strings."""
    return token.isascii() and token.isdigit()


def _to_int(token, name):
    if not _is_number(token):
        raise ValueError("invalid number %r in field %r" % (token, name))
    return int(token)


def _parse_field(field, low, high, name):
    """Parse one cron field into a frozenset of accepted values."""
    if not field:
        raise ValueError("empty field %r" % name)
    values = set()
    for part in field.split(","):
        part = part.strip()
        if not part:
            raise ValueError("empty token in field %r" % name)
        spec = part
        step = 1
        if "/" in part:
            spec, _, step_token = part.partition("/")
            if "/" in step_token:
                raise ValueError("invalid step %r in field %r" % (step_token, name))
            step = _to_int(step_token.strip(), name)
            if step <= 0:
                raise ValueError("step must be positive in field %r" % name)
        if spec == "*":
            start, end = low, high
        elif "-" in spec:
            left, _, right = spec.partition("-")
            start = _to_int(left.strip(), name)
            end = _to_int(right.strip(), name)
            if start > end:
                raise ValueError("reversed range %r in field %r" % (spec, name))
        else:
            start = _to_int(spec.strip(), name)
            end = high if step > 1 else start
        if start < low or end > high:
            raise ValueError("value out of range in field %r: %r" % (name, part))
        values.update(range(start, end + 1, step))
    return frozenset(values)


def _to_utc(dt):
    """Naive datetimes are treated as UTC, aware ones are converted."""
    if not isinstance(dt, datetime):
        raise ValueError("start_dt must be a datetime")
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _first_of_next_month(dt):
    if dt.month == 12:
        return dt.replace(year=dt.year + 1, month=1, day=1, hour=0, minute=0)
    return dt.replace(month=dt.month + 1, day=1, hour=0, minute=0)


def _search_limit(start):
    try:
        return start.replace(year=start.year + MAX_SEARCH_YEARS)
    except ValueError:
        return start + timedelta(days=MAX_SEARCH_YEARS * 366)


class CronExpression:
    """A parsed 5 field cron expression."""

    def __init__(self, expr):
        if not isinstance(expr, str):
            raise ValueError("cron expression must be a string")
        fields = expr.split()
        if len(fields) != len(_FIELD_SPECS):
            raise ValueError(
                "cron expression must have %d fields, got %d"
                % (len(_FIELD_SPECS), len(fields))
            )
        self.raw_fields = fields
        self.minutes = _parse_field(fields[0], 0, 59, "minute")
        self.hours = _parse_field(fields[1], 0, 23, "hour")
        self.days_of_month = _parse_field(fields[2], 1, 31, "day_of_month")
        self.months = _parse_field(fields[3], 1, 12, "month")
        dow = _parse_field(fields[4], 0, 7, "day_of_week")
        self.days_of_week = frozenset(0 if value == 7 else value for value in dow)
        self.dom_restricted = fields[2].strip() != "*"
        self.dow_restricted = fields[4].strip() != "*"

    def _day_matches(self, dt):
        dom_ok = dt.day in self.days_of_month
        dow_ok = ((dt.weekday() + 1) % 7) in self.days_of_week
        if self.dom_restricted and self.dow_restricted:
            return dom_ok or dow_ok
        return dom_ok and dow_ok

    def matches(self, dt):
        """True if the (UTC) datetime satisfies the expression."""
        if dt.month not in self.months:
            return False
        if not self._day_matches(dt):
            return False
        return dt.hour in self.hours and dt.minute in self.minutes

    def _iter(self, start, limit):
        cur = start
        while cur <= limit:
            if cur.month not in self.months:
                cur = _first_of_next_month(cur)
                continue
            if not self._day_matches(cur):
                cur = cur.replace(hour=0, minute=0) + timedelta(days=1)
                continue
            if cur.hour not in self.hours:
                cur = cur.replace(minute=0) + timedelta(hours=1)
                continue
            if cur.minute not in self.minutes:
                cur += timedelta(minutes=1)
                continue
            yield cur
            cur += timedelta(minutes=1)

    def next_runs(self, start_dt, count=5):
        """List of ``count`` UTC datetimes strictly after ``start_dt``."""
        if isinstance(count, bool) or not isinstance(count, int) or count <= 0:
            raise ValueError("count must be a positive integer")
        start = _to_utc(start_dt).replace(second=0, microsecond=0)
        start += timedelta(minutes=1)
        limit = _search_limit(start)
        runs = list(islice(self._iter(start, limit), count))
        if len(runs) < count:
            raise ValueError(
                "no %d matching dates found within %d years" % (count, MAX_SEARCH_YEARS)
            )
        return runs


def parse(expr):
    """Parse ``expr`` and return a :class:`CronExpression`."""
    return CronExpression(expr)


def next_runs(expr, start_dt, count=5):
    """Return the next ``count`` UTC datetimes strictly after ``start_dt``."""
    return CronExpression(expr).next_runs(start_dt, count)
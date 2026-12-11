"""Parser and iterator for 5-field cron expressions.

Fields, in order: minute, hour, day_of_month, month, day_of_week.

Supported syntax for every field:
    *          any value
    n          a single value
    a-b        an inclusive range
    a,b,c      a list (elements may be ranges or steps)
    */n        every n-th value of the whole range
    a-b/n      every n-th value of the range

Day of week uses 0 for Sunday; 7 is also accepted and means Sunday.

Standard cron semantics: when both day_of_month and day_of_week are
restricted (not '*'), a date matches if it satisfies at least one of the
two (OR). Otherwise only the restricted field is applied.
"""

import itertools
from datetime import date, datetime, timedelta, timezone

UTC = timezone.utc

__all__ = ["CronSpec", "parse_expression", "next_runs", "iter_runs", "UTC"]

# day_of_week upper bound is 7 so that "7" (Sunday) parses, then mapped to 0.
FIELD_BOUNDS = ((0, 59), (0, 23), (1, 31), (1, 12), (0, 7))
FIELD_NAMES = ("minute", "hour", "day_of_month", "month", "day_of_week")

# How far ahead we look before declaring an expression unsatisfiable.
MAX_SEARCH_DAYS = 366 * 5


class CronSpec:
    """A parsed cron expression."""

    __slots__ = (
        "expr",
        "minutes",
        "hours",
        "day_of_month",
        "months",
        "day_of_week",
        "dom_restricted",
        "dow_restricted",
    )

    def __init__(self, expr, minutes, hours, day_of_month, months, day_of_week,
                 dom_restricted, dow_restricted):
        self.expr = expr
        self.minutes = minutes
        self.hours = hours
        self.day_of_month = day_of_month
        self.months = months
        self.day_of_week = day_of_week
        self.dom_restricted = dom_restricted
        self.dow_restricted = dow_restricted

    def __repr__(self):
        return "CronSpec(%r)" % (self.expr,)


def _to_int(text, what):
    if not text or not text.isdigit():
        raise ValueError("invalid %s: %r" % (what, text))
    return int(text)


def _parse_field(token, lo, hi, name):
    """Return (frozenset of values, restricted flag) for one cron field."""
    values = set()
    restricted = token != "*"
    for part in token.split(","):
        part = part.strip()
        if not part:
            raise ValueError("empty element in %s field: %r" % (name, token))
        step = 1
        base = part
        if "/" in part:
            base, _, step_text = part.partition("/")
            if not step_text.isdigit():
                raise ValueError("invalid step in %s field: %r" % (name, part))
            step = int(step_text)
            if step <= 0:
                raise ValueError("step must be greater than 0 in %s field: %r"
                                 % (name, part))
        if base == "*":
            start, end = lo, hi
        elif "-" in base:
            start_text, _, end_text = base.partition("-")
            start = _to_int(start_text, "%s range start" % name)
            end = _to_int(end_text, "%s range end" % name)
            if start > end:
                raise ValueError("reversed range in %s field: %r" % (name, part))
        else:
            start = end = _to_int(base, "%s value" % name)
        if start < lo or end > hi:
            raise ValueError("value out of range in %s field: %r" % (name, part))
        for value in range(start, end + 1, step):
            if name == "day_of_week" and value == 7:
                value = 0
            values.add(value)
    return frozenset(values), restricted


def parse_expression(expr):
    """Parse a 5-field cron expression into a CronSpec."""
    if not isinstance(expr, str):
        raise ValueError("cron expression must be a string, got %r" % (expr,))
    fields = expr.split()
    if len(fields) != 5:
        raise ValueError("expected 5 fields, got %d: %r" % (len(fields), expr))
    parsed = [_parse_field(token, bounds[0], bounds[1], name)
              for token, bounds, name in zip(fields, FIELD_BOUNDS, FIELD_NAMES)]
    minutes, minutes_restricted = parsed[0]
    hours, _ = parsed[1]
    day_of_month, dom_restricted = parsed[2]
    months, _ = parsed[3]
    day_of_week, dow_restricted = parsed[4]
    return CronSpec(expr, minutes, hours, day_of_month, months, day_of_week,
                    dom_restricted, dow_restricted)


def _as_utc(start_dt):
    if not isinstance(start_dt, datetime):
        raise ValueError("start_dt must be a datetime, got %r" % (start_dt,))
    if start_dt.tzinfo is None or start_dt.tzinfo.utcoffset(start_dt) is None:
        return start_dt.replace(tzinfo=UTC)
    return start_dt.astimezone(UTC)


def _weekday(d):
    """Cron day of week: Sunday == 0."""
    return (d.weekday() + 1) % 7


def _matches_day(spec, d):
    if d.month not in spec.months:
        return False
    if spec.dom_restricted and spec.dow_restricted:
        return d.day in spec.day_of_month or _weekday(d) in spec.day_of_week
    if spec.dom_restricted:
        return d.day in spec.day_of_month
    if spec.dow_restricted:
        return _weekday(d) in spec.day_of_week
    return True


def _first_day_of_next_month(d):
    if d.month == 12:
        return date(d.year + 1, 1, 1)
    return date(d.year, d.month + 1, 1)


def _walk(spec, start):
    """Yield matching UTC datetimes strictly greater than start."""
    cur = start
    limit_date = (cur + timedelta(days=MAX_SEARCH_DAYS)).date()
    minutes = sorted(spec.minutes)
    hours = sorted(spec.hours)
    d = cur.date()
    while True:
        if d > limit_date:
            raise ValueError(
                "no matching datetime within %d days for %r"
                % (MAX_SEARCH_DAYS, spec.expr))
        if d.month not in spec.months:
            d = _first_day_of_next_month(d)
            continue
        if _matches_day(spec, d):
            for hour in hours:
                for minute in minutes:
                    candidate = datetime(d.year, d.month, d.day, hour, minute,
                                         tzinfo=UTC)
                    if candidate <= cur:
                        continue
                    yield candidate
        d += timedelta(days=1)


def iter_runs(expr, start_dt):
    """Lazily yield matching UTC datetimes strictly greater than start_dt."""
    spec = parse_expression(expr)
    return _walk(spec, _as_utc(start_dt))


def next_runs(expr, start_dt, count=5):
    """Return the next count UTC datetimes strictly greater than start_dt."""
    spec = parse_expression(expr)
    if isinstance(count, bool) or not isinstance(count, int):
        raise ValueError("count must be an integer, got %r" % (count,))
    if count < 0:
        raise ValueError("count must be greater than or equal to 0")
    if count == 0:
        return []
    start = _as_utc(start_dt)
    return list(itertools.islice(_walk(spec, start), count))
"""Parser and iterator for 5 field cron expressions.

Fields (in order): minute, hour, day_of_month, month, day_of_week.

Supported syntax per field:
    *        every value
    n        a single value
    a-b      inclusive range
    a,b,c    list
    */n      every n-th value
    a-b/n    every n-th value inside the range
    a/n      every n-th value from a to the field maximum

Only the Python standard library is used.
"""

from datetime import datetime, timedelta, timezone

UTC = timezone.utc

# (name, low, high) for each of the five fields.
FIELD_RANGES = (
    ("minute", 0, 59),
    ("hour", 0, 23),
    ("day_of_month", 1, 31),
    ("month", 1, 12),
    ("day_of_week", 0, 6),
)

# How far ahead we look before giving up (constraint: bounded search).
MAX_SEARCH_YEARS = 5


def _to_int(text, item):
    """Strict integer conversion (no underscores, no leading plus)."""
    text = text.strip()
    if text.startswith("-"):
        if not text[1:].isdigit():
            raise ValueError("non numeric token %r in %r" % (text, item))
        return -int(text[1:])
    if text.isdigit():
        return int(text)
    raise ValueError("non numeric token %r in %r" % (text, item))


def _parse_item(item, lo, hi, name):
    """Return the set of values produced by one comma separated item."""
    step = 1
    body = item
    has_step = "/" in item
    if has_step:
        body, _, step_text = item.partition("/")
        if not step_text.strip():
            raise ValueError("missing step in %r" % item)
        step = _to_int(step_text, item)
        if step <= 0:
            raise ValueError("step must be positive in %r" % item)

    if body == "*":
        start, end = lo, hi
    elif "-" in body:
        parts = body.split("-")
        if len(parts) != 2:
            raise ValueError("bad range %r" % item)
        start = _to_int(parts[0], item)
        end = _to_int(parts[1], item)
        if start > end:
            raise ValueError("range start is greater than end in %r" % item)
    else:
        start = _to_int(body, item)
        end = hi if has_step else start

    values = set()
    for value in range(start, end + 1, step):
        if name == "day_of_week" and value == 7:
            value = 0  # 7 is accepted as Sunday
        if value < lo or value > hi:
            raise ValueError(
                "value %d out of range %d-%d for %s" % (value, lo, hi, name)
            )
        values.add(value)
    return values


def _parse_field(field, index):
    name, lo, hi = FIELD_RANGES[index]
    values = set()
    for item in field.split(","):
        item = item.strip()
        if not item:
            raise ValueError("empty token in field %s" % name)
        values |= _parse_item(item, lo, hi, name)
    return values


def parse(expr):
    """Return the five sets of allowed values for a cron expression."""
    if not isinstance(expr, str):
        raise ValueError("cron expression must be a string")
    fields = expr.split()
    if len(fields) != 5:
        raise ValueError(
            "expected 5 fields, got %d" % len(fields)
        )
    return tuple(_parse_field(field, i) for i, field in enumerate(fields))


def _is_star(field):
    return field.strip() == "*"


def _to_utc(start_dt):
    if not isinstance(start_dt, datetime):
        raise ValueError("start_dt must be a datetime")
    if start_dt.tzinfo is None:
        return start_dt.replace(tzinfo=UTC)
    return start_dt.astimezone(UTC)


def _plus_years(moment, years):
    try:
        return moment.replace(year=moment.year + years)
    except ValueError:  # February 29
        return moment.replace(year=moment.year + years, day=28)


def _first_of_next_month(moment):
    if moment.month == 12:
        return datetime(moment.year + 1, 1, 1, 0, 0, tzinfo=UTC)
    return datetime(moment.year, moment.month + 1, 1, 0, 0, tzinfo=UTC)


def _cron_weekday(moment):
    # Python isoweekday: Monday=1 .. Sunday=7 -> cron Sunday=0 .. Saturday=6
    return moment.isoweekday() % 7


def _day_matches(moment, doms, dows, dom_star, dow_star):
    if dom_star and dow_star:
        return True
    if dom_star:
        return _cron_weekday(moment) in dows
    if dow_star:
        return moment.day in doms
    # Both restricted: standard cron OR semantics.
    return moment.day in doms or _cron_weekday(moment) in dows


def next_runs(expr, start_dt, count=5):
    """Return the next ``count`` UTC datetimes strictly after ``start_dt``."""
    if not isinstance(count, int) or isinstance(count, bool) or count < 1:
        raise ValueError("count must be an integer greater than zero")

    fields = expr.split() if isinstance(expr, str) else []
    minutes, hours, doms, months, dows = parse(expr)
    dom_star = _is_star(fields[2])
    dow_star = _is_star(fields[4])

    start = _to_utc(start_dt)
    limit = _plus_years(start, MAX_SEARCH_YEARS)

    current = (start + timedelta(minutes=1)).replace(second=0, microsecond=0)
    results = []
    while len(results) < count:
        if current > limit:
            raise ValueError("no matching date found within %d years" % MAX_SEARCH_YEARS)
        if current.month not in months:
            current = _first_of_next_month(current)
            continue
        if not _day_matches(current, doms, dows, dom_star, dow_star):
            current = (current + timedelta(days=1)).replace(hour=0, minute=0)
            continue
        if current.hour not in hours:
            current = (current + timedelta(hours=1)).replace(minute=0)
            continue
        if current.minute not in minutes:
            current += timedelta(minutes=1)
            continue
        results.append(current)
        current += timedelta(minutes=1)
    return results
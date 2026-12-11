"""Test unittest per cron_sched."""

import unittest
from datetime import datetime, timedelta, timezone

from cron_sched import CronExpr, next_runs, parse

UTC = timezone.utc


class ParseTests(unittest.TestCase):
    def test_parse_star_fields(self):
        cron = parse("* * * * *")
        self.assertEqual(cron.minutes, frozenset(range(0, 60)))
        self.assertEqual(cron.hours, frozenset(range(0, 24)))
        self.assertEqual(cron.days, frozenset(range(1, 32)))
        self.assertEqual(cron.months, frozenset(range(1, 13)))
        self.assertEqual(cron.dow, frozenset(range(0, 7)))

    def test_parse_step_and_range(self):
        cron = parse("*/15 9-17/4 1,15 1-6 1-5")
        self.assertEqual(cron.minutes, frozenset(range(0, 60, 15)))
        self.assertEqual(cron.hours, frozenset({9, 13, 17}))
        self.assertEqual(cron.days, frozenset({1, 15}))
        self.assertEqual(cron.months, frozenset(range(1, 7)))
        self.assertEqual(cron.dow, frozenset(range(1, 6)))

    def test_parse_dow_seven_is_sunday(self):
        cron = parse("* * * * 7")
        self.assertEqual(cron.dow, frozenset({0}))

    def test_parse_wrong_field_count(self):
        with self.assertRaises(ValueError):
            parse("* * * *")
        with self.assertRaises(ValueError):
            parse("* * * * * *")

    def test_parse_out_of_range(self):
        for bad in ["60 * * * *", "* 24 * * *", "* * 0 * *",
                    "* * * 13 *", "* * * * 8"]:
            with self.assertRaises(ValueError):
                parse(bad)

    def test_parse_reversed_range(self):
        with self.assertRaises(ValueError):
            parse("5-1 * * * *")

    def test_parse_bad_step(self):
        with self.assertRaises(ValueError):
            parse("*/0 * * * *")
        with self.assertRaises(ValueError):
            parse("*/a * * * *")

    def test_parse_non_numeric_and_empty_tokens(self):
        with self.assertRaises(ValueError):
            parse("a * * * *")
        with self.assertRaises(ValueError):
            parse("1,,2 * * * *")
        with self.assertRaises(ValueError):
            parse("")

    def test_parse_non_string(self):
        with self.assertRaises(ValueError):
            parse(5)


class NextRunsTests(unittest.TestCase):
    def test_every_fifteen_minutes(self):
        r = next_runs("*/15 * * * *", datetime(2026, 1, 1, 0, 0, tzinfo=UTC), 3)
        self.assertEqual(r, [
            datetime(2026, 1, 1, 0, 15, tzinfo=UTC),
            datetime(2026, 1, 1, 0, 30, tzinfo=UTC),
            datetime(2026, 1, 1, 0, 45, tzinfo=UTC),
        ])

    def test_naive_start_is_utc(self):
        r = next_runs("0 9-17/4 * * 1-5", datetime(2026, 12, 11, 18, 0), 3)
        self.assertEqual(r, [
            datetime(2026, 12, 14, 9, 0, tzinfo=UTC),
            datetime(2026, 12, 14, 13, 0, tzinfo=UTC),
            datetime(2026, 12, 14, 17, 0, tzinfo=UTC),
        ])

    def test_aware_start_converted_to_utc(self):
        other = timezone(timedelta(hours=2))
        start = datetime(2026, 1, 1, 1, 30, tzinfo=other)  # 23:30 UTC del 31/12
        r = next_runs("*/15 * * * *", start, 2)
        self.assertEqual(r[0], datetime(2025, 12, 31, 23, 45, tzinfo=UTC))
        self.assertEqual(r[1], datetime(2026, 1, 1, 0, 0, tzinfo=UTC))

    def test_leap_day_feb_29(self):
        r = next_runs("30 2 29 2 *", datetime(2026, 1, 1, tzinfo=UTC), 1)
        self.assertEqual(r, [datetime(2028, 2, 29, 2, 30, tzinfo=UTC)])

    def test_dom_dow_or_semantics(self):
        r = next_runs("0 0 1,15 * 0", datetime(2026, 12, 1, 0, 0, tzinfo=UTC), 3)
        self.assertEqual(r, [
            datetime(2026, 12, 6, 0, 0, tzinfo=UTC),
            datetime(2026, 12, 13, 0, 0, tzinfo=UTC),
            datetime(2026, 12, 15, 0, 0, tzinfo=UTC),
        ])

    def test_year_rollover(self):
        r = next_runs("59 23 31 12 *", datetime(2026, 12, 31, 23, 59, tzinfo=UTC), 1)
        self.assertEqual(r, [datetime(2027, 12, 31, 23, 59, tzinfo=UTC)])

    def test_count_zero_returns_empty(self):
        self.assertEqual(next_runs("* * * * *", datetime(2026, 1, 1, tzinfo=UTC), 0), [])

    def test_default_count_is_five(self):
        r = next_runs("* * * * *", datetime(2026, 1, 1, 0, 0, tzinfo=UTC))
        self.assertEqual(len(r), 5)
        self.assertEqual(r[0], datetime(2026, 1, 1, 0, 1, tzinfo=UTC))

    def test_results_strictly_greater_and_sorted(self):
        r = next_runs("*/15 * * * *", datetime(2026, 1, 1, 0, 0, tzinfo=UTC), 10)
        self.assertTrue(all(x > datetime(2026, 1, 1, 0, 0, tzinfo=UTC) for x in r))
        self.assertEqual(r, sorted(r))
        self.assertTrue(all(x.second == 0 and x.microsecond == 0 for x in r))
        self.assertTrue(all(x.tzinfo == UTC for x in r))

    def test_invalid_count_raises(self):
        start = datetime(2026, 1, 1, tzinfo=UTC)
        with self.assertRaises(ValueError):
            next_runs("* * * * *", start, -1)
        with self.assertRaises(ValueError):
            next_runs("* * * * *", start, 1.5)

    def test_impossible_expression_raises(self):
        with self.assertRaises(ValueError):
            next_runs("0 0 31 2 *", datetime(2026, 1, 1, tzinfo=UTC), 1)

    def test_invalid_expressions_raise(self):
        start = datetime(2026, 1, 1, tzinfo=UTC)
        for bad in ["* * * *", "60 * * * *", "* 24 * * *", "* * 0 * *",
                    "* * * 13 *", "* * * * 8", "5-1 * * * *", "*/0 * * * *",
                    "a * * * *", "1,,2 * * * *", "* * * * * *", ""]:
            with self.assertRaises(ValueError):
                next_runs(bad, start, 1)

    def test_cron_expr_type(self):
        cron = parse("0 12 * * *")
        self.assertIsInstance(cron, CronExpr)
        self.assertEqual(cron.minutes, frozenset({0}))
        self.assertEqual(cron.hours, frozenset({12}))


if __name__ == "__main__":
    unittest.main()
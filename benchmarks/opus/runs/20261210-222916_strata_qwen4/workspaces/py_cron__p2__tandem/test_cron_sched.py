"""Unit tests for cron_sched."""

import unittest
from datetime import datetime, timedelta, timezone

from cron_sched import CronExpression, next_runs, parse

UTC = timezone.utc


def dt(*args):
    return datetime(*args, tzinfo=UTC)


class StarAndNumberTests(unittest.TestCase):
    def test_star_every_minute(self):
        start = dt(2024, 1, 1, 0, 0)
        self.assertEqual(
            next_runs("* * * * *", start, 3),
            [dt(2024, 1, 1, 0, 1), dt(2024, 1, 1, 0, 2), dt(2024, 1, 1, 0, 3)],
        )

    def test_single_numbers(self):
        start = dt(2024, 1, 1, 0, 0)
        self.assertEqual(
            next_runs("5 4 * * *", start, 2),
            [dt(2024, 1, 1, 4, 5), dt(2024, 1, 2, 4, 5)],
        )

    def test_default_count_is_five(self):
        start = dt(2024, 1, 1, 0, 0)
        self.assertEqual(len(next_runs("*/20 * * * *", start)), 5)


class RangeListStepTests(unittest.TestCase):
    def test_range(self):
        start = dt(2024, 1, 1, 0, 0)
        self.assertEqual(
            next_runs("0 8-10 * * *", start, 3),
            [dt(2024, 1, 1, 8, 0), dt(2024, 1, 1, 9, 0), dt(2024, 1, 1, 10, 0)],
        )

    def test_list(self):
        start = dt(2024, 1, 1, 0, 0)
        self.assertEqual(
            next_runs("5,10 * * * *", start, 2),
            [dt(2024, 1, 1, 0, 5), dt(2024, 1, 1, 0, 10)],
        )

    def test_list_with_duplicates_is_sorted_and_unique(self):
        start = dt(2024, 1, 1, 0, 0)
        self.assertEqual(
            next_runs("10,5,5 * * * *", start, 2),
            [dt(2024, 1, 1, 0, 5), dt(2024, 1, 1, 0, 10)],
        )

    def test_star_step(self):
        start = dt(2024, 1, 1, 0, 0)
        self.assertEqual(
            next_runs("*/15 * * * *", start, 3),
            [dt(2024, 1, 1, 0, 15), dt(2024, 1, 1, 0, 30), dt(2024, 1, 1, 0, 45)],
        )

    def test_range_step(self):
        start = dt(2024, 1, 1, 0, 0)
        self.assertEqual(
            next_runs("0 12 1-10/3 * *", start, 4)[3], dt(2024, 1, 10, 12)
        )

    def test_range_step_minutes(self):
        start = dt(2024, 1, 1, 0, 0)
        self.assertEqual(
            next_runs("10-40/15 * * * *", start, 3),
            [dt(2024, 1, 1, 0, 10), dt(2024, 1, 1, 0, 25), dt(2024, 1, 1, 0, 40)],
        )


class DayMatchingTests(unittest.TestCase):
    def test_dom_and_dow_restricted_uses_or(self):
        start = dt(2024, 1, 1, 0, 0)
        self.assertEqual(
            next_runs("0 0 13 * 5", start, 3),
            [dt(2024, 1, 5), dt(2024, 1, 12), dt(2024, 1, 13)],
        )

    def test_dom_restricted_dow_star_uses_and(self):
        start = dt(2024, 1, 1, 0, 0)
        self.assertEqual(
            next_runs("0 0 13 * *", start, 3),
            [dt(2024, 1, 13), dt(2024, 2, 13), dt(2024, 3, 13)],
        )

    def test_dow_restricted_dom_star_uses_and(self):
        start = dt(2024, 1, 1, 0, 0)
        self.assertEqual(
            next_runs("30 9 * * 1-5", dt(2024, 1, 5, 10, 0), 2),
            [dt(2024, 1, 8, 9, 30), dt(2024, 1, 9, 9, 30)],
        )

    def test_dow_seven_is_sunday(self):
        start = dt(2024, 1, 1, 0, 0)
        self.assertEqual(
            next_runs("0 0 * * 7", start, 2),
            [dt(2024, 1, 7), dt(2024, 1, 14)],
        )

    def test_month_and_year_rollover(self):
        start = dt(2024, 1, 31, 23, 59)
        self.assertEqual(
            next_runs("0 0 * * *", start, 2),
            [dt(2024, 2, 1, 0, 0), dt(2024, 2, 2, 0, 0)],
        )

    def test_leap_day_feb_29(self):
        start = dt(2024, 1, 1, 0, 0)
        self.assertEqual(
            next_runs("0 0 29 2 *", start, 2),
            [dt(2024, 2, 29), dt(2028, 2, 29)],
        )

    def test_day_31_skips_short_months(self):
        start = dt(2024, 1, 1, 0, 0)
        self.assertEqual(
            next_runs("0 0 31 * *", start, 3),
            [dt(2024, 1, 31), dt(2024, 3, 31), dt(2024, 5, 31)],
        )


class StartDateTimeTests(unittest.TestCase):
    def test_naive_start_is_treated_as_utc(self):
        naive = datetime(2024, 1, 1, 0, 0)
        self.assertEqual(
            next_runs("*/30 * * * *", naive, 2),
            [dt(2024, 1, 1, 0, 30), dt(2024, 1, 1, 1, 0)],
        )

    def test_aware_start_is_converted_to_utc(self):
        tz_plus_two = timezone(timedelta(hours=2))
        start = datetime(2024, 1, 1, 10, 0, tzinfo=tz_plus_two)
        runs = next_runs("0 9 * * *", start, 1)
        self.assertEqual(runs, [dt(2024, 1, 1, 9, 0)])
        self.assertEqual(runs[0].tzinfo, UTC)

    def test_results_are_strictly_greater_and_ascending(self):
        start = dt(2024, 1, 1, 0, 0)
        runs = next_runs("* * * * *", start, 4)
        self.assertEqual(runs, sorted(runs))
        self.assertTrue(all(run > start for run in runs))

    def test_seconds_and_microseconds_are_zeroed(self):
        start = dt(2024, 1, 1, 0, 0, 30, 999999)
        runs = next_runs("0 * * * *", start, 1)
        self.assertEqual(runs[0], dt(2024, 1, 1, 1, 0))
        self.assertEqual(runs[0].second, 0)
        self.assertEqual(runs[0].microsecond, 0)


class ValidationTests(unittest.TestCase):
    def test_wrong_field_count_raises(self):
        start = dt(2024, 1, 1, 0, 0)
        for expr in ("* * * *", "* * * * * *", ""):
            with self.assertRaises(ValueError):
                next_runs(expr, start)

    def test_out_of_range_values_raise(self):
        start = dt(2024, 1, 1, 0, 0)
        for expr in (
            "60 * * * *",
            "* 24 * * *",
            "* 0 0 * *",
            "* * 0 * *",
            "* * 32 * *",
            "* * * 0 *",
            "* * * 13 *",
            "* * * * 8",
        ):
            with self.assertRaises(ValueError):
                next_runs(expr, start)

    def test_reversed_range_raises(self):
        start = dt(2024, 1, 1, 0, 0)
        for expr in ("5-1 * * * *", "* * * 12-2 *", "* * * * 6-0"):
            with self.assertRaises(ValueError):
                next_runs(expr, start)

    def test_bad_step_raises(self):
        start = dt(2024, 1, 1, 0, 0)
        for expr in ("*/0 * * * *", "*/a * * * *", "0-30/-5 * * * *", "*/2/3 * * * *"):
            with self.assertRaises(ValueError):
                next_runs(expr, start)

    def test_empty_or_non_numeric_token_raises(self):
        start = dt(2024, 1, 1, 0, 0)
        for expr in ("a * * * *", "1,,2 * * * *", "1, * * * *", "* * * *,", "1- * * * *"):
            with self.assertRaises(ValueError):
                next_runs(expr, start)

    def test_non_positive_count_raises(self):
        start = dt(2024, 1, 1, 0, 0)
        for count in (0, -1):
            with self.assertRaises(ValueError):
                next_runs("* * * * *", start, count)

    def test_impossible_date_raises_instead_of_looping(self):
        start = dt(2024, 1, 1, 0, 0)
        with self.assertRaises(ValueError):
            next_runs("0 0 30 2 *", start, 1)

    def test_parser_exposes_parsed_fields(self):
        sched = parse("0-5,30 8 1,15 */3 1-3")
        self.assertIsInstance(sched, CronExpression)
        self.assertEqual(sorted(sched.minutes), [0, 1, 2, 3, 4, 5, 30])
        self.assertEqual(sorted(sched.hours), [8])
        self.assertEqual(sorted(sched.days_of_month), [1, 15])
        self.assertEqual(sorted(sched.months), [1, 4, 7, 10])
        self.assertEqual(sorted(sched.days_of_week), [1, 2, 3])
        self.assertTrue(sched.dom_restricted)
        self.assertTrue(sched.dow_restricted)


if __name__ == "__main__":
    unittest.main()
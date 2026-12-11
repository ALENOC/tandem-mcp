"""Unit tests for cron_sched."""

import unittest
from datetime import datetime, timedelta, timezone

from cron_sched import next_runs, parse_expression

UTC = timezone.utc


def dt(*args):
    return datetime(*args, tzinfo=UTC)


class ParsingTests(unittest.TestCase):
    def test_parses_five_fields(self):
        spec = parse_expression("*/15 9-17 1,15 * 1-5")
        self.assertEqual(sorted(spec.minutes), [0, 15, 30, 45])
        self.assertEqual(sorted(spec.hours), list(range(9, 18)))
        self.assertEqual(sorted(spec.day_of_month), [1, 15])
        self.assertEqual(sorted(spec.day_of_week), [1, 2, 3, 4, 5])

    def test_wildcard_is_not_restricted(self):
        spec = parse_expression("* * * * *")
        self.assertFalse(spec.dom_restricted)
        self.assertFalse(spec.dow_restricted)
        self.assertEqual(len(spec.minutes), 60)

    def test_rejects_wrong_field_count(self):
        for expr in ("", "* * * *", "* * * * * *"):
            with self.assertRaises(ValueError):
                parse_expression(expr)

    def test_rejects_non_string(self):
        with self.assertRaises(ValueError):
            parse_expression(5)
        with self.assertRaises(ValueError):
            parse_expression(None)

    def test_rejects_out_of_range_values(self):
        for expr in ("60 * * * *", "* 24 * * *", "* * 0 * *", "* * * 13 *",
                     "* * * * 8", "0 0 32 * *"):
            with self.assertRaises(ValueError):
                parse_expression(expr)

    def test_rejects_reversed_range(self):
        with self.assertRaises(ValueError):
            parse_expression("5-1 * * * *")

    def test_rejects_bad_steps(self):
        for expr in ("*/0 * * * *", "*/x * * * *", "*/-1 * * * *"):
            with self.assertRaises(ValueError):
                parse_expression(expr)

    def test_rejects_non_numeric_and_empty_tokens(self):
        for expr in ("a * * * *", "1,,2 * * * *", "1 2 3 4 5,", "* * * * 1-"):
            with self.assertRaises(ValueError):
                parse_expression(expr)

    def test_step_on_range(self):
        spec = parse_expression("0 9-17/4 * * *")
        self.assertEqual(sorted(spec.hours), [9, 13, 17])


class NextRunsTests(unittest.TestCase):
    def test_step_minutes(self):
        self.assertEqual(
            next_runs("*/15 * * * *", dt(2024, 1, 1, 0, 0), 3),
            [dt(2024, 1, 1, 0, 15), dt(2024, 1, 1, 0, 30), dt(2024, 1, 1, 0, 45)])

    def test_default_count_is_five(self):
        self.assertEqual(len(next_runs("* * * * *", dt(2024, 1, 1))), 5)

    def test_range_with_step_and_weekdays(self):
        self.assertEqual(
            next_runs("0 9-17/4 * * 1-5", dt(2024, 1, 5, 10, 0), 3),
            [dt(2024, 1, 5, 13, 0), dt(2024, 1, 5, 17, 0), dt(2024, 1, 8, 9, 0)])

    def test_leap_day(self):
        self.assertEqual(next_runs("0 0 29 2 *", dt(2024, 3, 1), 1),
                         [dt(2028, 2, 29)])

    def test_day_list(self):
        self.assertEqual(
            next_runs("30 12 1,15 * *", dt(2024, 1, 1, 12, 30), 2),
            [dt(2024, 1, 15, 12, 30), dt(2024, 2, 1, 12, 30)])

    def test_dom_and_dow_are_ored(self):
        self.assertEqual(
            next_runs("0 0 13 * 5", dt(2024, 1, 1), 3),
            [dt(2024, 1, 5), dt(2024, 1, 12), dt(2024, 1, 13)])

    def test_sunday_as_zero(self):
        self.assertEqual(next_runs("0 0 * * 0", dt(2024, 1, 1), 1),
                         [dt(2024, 1, 7)])

    def test_sunday_as_seven(self):
        self.assertEqual(next_runs("0 0 * * 7", dt(2024, 1, 1), 1),
                         [dt(2024, 1, 7)])

    def test_naive_start_is_utc(self):
        self.assertEqual(next_runs("0 0 * * *", datetime(2024, 1, 1, 0, 0), 1),
                         [dt(2024, 1, 2, 0, 0)])

    def test_aware_start_is_converted_to_utc(self):
        start = datetime(2023, 12, 31, 23, 59, 30,
                         tzinfo=timezone(timedelta(hours=1)))
        result = next_runs("0 0 1 1 *", start, 1)
        self.assertEqual(result, [dt(2024, 1, 1)])
        self.assertIs(result[0].tzinfo, UTC)
        self.assertEqual(result[0].utcoffset(), timedelta(0))

    def test_seconds_and_microseconds_are_zero(self):
        result = next_runs("* * * * *", dt(2024, 1, 1, 0, 0, 30, 500), 2)
        for value in result:
            self.assertEqual(value.second, 0)
            self.assertEqual(value.microsecond, 0)

    def test_results_are_strictly_greater_and_sorted(self):
        result = next_runs("* * * * *", dt(2024, 1, 1, 0, 0), 4)
        self.assertEqual(result[0], dt(2024, 1, 1, 0, 1))
        self.assertEqual(result, sorted(result))
        self.assertTrue(all(value > dt(2024, 1, 1, 0, 0) for value in result))

    def test_count_zero_returns_empty_list(self):
        self.assertEqual(next_runs("* * * * *", dt(2024, 1, 1), 0), [])

    def test_negative_count_raises(self):
        with self.assertRaises(ValueError):
            next_runs("* * * * *", dt(2024, 1, 1), -1)

    def test_non_integer_count_raises(self):
        for count in (1.5, "3", None):
            with self.assertRaises(ValueError):
                next_runs("* * * * *", dt(2024, 1, 1), count)

    def test_impossible_dates_raise(self):
        for expr in ("0 0 30 2 *", "0 0 31 4 *"):
            with self.assertRaises(ValueError):
                next_runs(expr, dt(2024, 1, 1), 1)

    def test_month_restriction_skips_fast(self):
        self.assertEqual(
            next_runs("0 0 1 3 *", dt(2024, 1, 1), 2),
            [dt(2024, 3, 1), dt(2025, 3, 1)])


if __name__ == "__main__":
    unittest.main()
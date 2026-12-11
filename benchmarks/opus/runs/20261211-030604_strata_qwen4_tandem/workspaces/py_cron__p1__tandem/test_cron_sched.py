"""Test unittest per cron_sched."""

import unittest
from datetime import datetime, timedelta, timezone

from cron_sched import CronExpression, next_runs

UTC = timezone.utc


class TestParsing(unittest.TestCase):
    def test_star_field_parses_all_values(self):
        expr = CronExpression("* * * * *")
        self.assertEqual(expr.minutes, list(range(0, 60)))
        self.assertEqual(expr.hours, list(range(0, 24)))
        self.assertEqual(expr.days_of_month, list(range(1, 32)))
        self.assertEqual(expr.months, list(range(1, 13)))
        self.assertEqual(expr.days_of_week, list(range(0, 7)))

    def test_single_number_field(self):
        expr = CronExpression("5 9 13 6 2")
        self.assertEqual(expr.minutes, [5])
        self.assertEqual(expr.hours, [9])
        self.assertEqual(expr.days_of_month, [13])
        self.assertEqual(expr.months, [6])
        self.assertEqual(expr.days_of_week, [2])

    def test_range_field(self):
        expr = CronExpression("10-15 * * * *")
        self.assertEqual(expr.minutes, [10, 11, 12, 13, 14, 15])

    def test_list_field(self):
        expr = CronExpression("1,3,7 * * * *")
        self.assertEqual(expr.minutes, [1, 3, 7])

    def test_list_with_ranges_and_steps(self):
        expr = CronExpression("0,10-12,30/15 * * * *")
        self.assertEqual(expr.minutes, [0, 10, 11, 12, 30, 45])

    def test_step_on_star(self):
        expr = CronExpression("*/15 * * * *")
        self.assertEqual(expr.minutes, [0, 15, 30, 45])

    def test_step_on_range(self):
        expr = CronExpression("0-30/10 * * * *")
        self.assertEqual(expr.minutes, [0, 10, 20, 30])

    def test_day_of_week_seven_is_sunday(self):
        expr = CronExpression("0 0 * * 7")
        self.assertEqual(expr.days_of_week, [0])


class TestErrors(unittest.TestCase):
    def test_wrong_field_count(self):
        for bad in ("", "* * * *", "* * * * * *"):
            with self.assertRaises(ValueError):
                next_runs(bad, datetime(2024, 1, 1, tzinfo=UTC))

    def test_non_string_expression(self):
        with self.assertRaises(ValueError):
            next_runs(None, datetime(2024, 1, 1, tzinfo=UTC))
        with self.assertRaises(ValueError):
            next_runs(["*", "*", "*", "*", "*"], datetime(2024, 1, 1, tzinfo=UTC))

    def test_out_of_range_values(self):
        for bad in (
            "60 * * * *",
            "* 24 * * *",
            "* * 0 * *",
            "* * 32 * *",
            "* * * 13 *",
            "* * * * 8",
        ):
            with self.assertRaises(ValueError):
                next_runs(bad, datetime(2024, 1, 1, tzinfo=UTC))

    def test_inverted_range(self):
        with self.assertRaises(ValueError):
            next_runs("5-1 * * * *", datetime(2024, 1, 1, tzinfo=UTC))

    def test_bad_step(self):
        for bad in ("*/0 * * * *", "*/x * * * *", "0-10/-2 * * * *"):
            with self.assertRaises(ValueError):
                next_runs(bad, datetime(2024, 1, 1, tzinfo=UTC))

    def test_empty_or_non_numeric_tokens(self):
        for bad in ("a * * * *", "1,,2 * * * *", "* * * * ", "1- * * * *"):
            with self.assertRaises(ValueError):
                next_runs(bad, datetime(2024, 1, 1, tzinfo=UTC))

    def test_invalid_count(self):
        for count in (0, -1, -5):
            with self.assertRaises(ValueError):
                next_runs("* * * * *", datetime(2024, 1, 1, tzinfo=UTC), count)

    def test_non_integer_count(self):
        with self.assertRaises(ValueError):
            next_runs("* * * * *", datetime(2024, 1, 1, tzinfo=UTC), "5")
        with self.assertRaises(ValueError):
            next_runs("* * * * *", datetime(2024, 1, 1, tzinfo=UTC), 2.5)

    def test_impossible_expression_raises(self):
        with self.assertRaises(ValueError):
            next_runs("0 0 30 2 *", datetime(2024, 3, 1, tzinfo=UTC), 1)


class TestNextRuns(unittest.TestCase):
    def test_step_every_fifteen_minutes(self):
        runs = next_runs(
            "*/15 * * * *", datetime(2024, 1, 1, 0, 0, tzinfo=UTC), 3
        )
        self.assertEqual(
            runs,
            [
                datetime(2024, 1, 1, 0, 15, tzinfo=UTC),
                datetime(2024, 1, 1, 0, 30, tzinfo=UTC),
                datetime(2024, 1, 1, 0, 45, tzinfo=UTC),
            ],
        )

    def test_list_and_range_with_step(self):
        runs = next_runs(
            "5,10-12 1 * * *", datetime(2024, 1, 1, 1, 10, tzinfo=UTC), 3
        )
        self.assertEqual(
            runs,
            [
                datetime(2024, 1, 1, 1, 11, tzinfo=UTC),
                datetime(2024, 1, 1, 1, 12, tzinfo=UTC),
                datetime(2024, 1, 2, 1, 5, tzinfo=UTC),
            ],
        )

    def test_dow_range_with_step(self):
        runs = next_runs(
            "30 9 * * 1-5/2", datetime(2024, 1, 1, 10, 0, tzinfo=UTC), 3
        )
        self.assertEqual(
            runs,
            [
                datetime(2024, 1, 3, 9, 30, tzinfo=UTC),
                datetime(2024, 1, 5, 9, 30, tzinfo=UTC),
                datetime(2024, 1, 8, 9, 30, tzinfo=UTC),
            ],
        )

    def test_results_are_sorted_and_strictly_after_start(self):
        start = datetime(2024, 5, 17, 8, 30, tzinfo=UTC)
        runs = next_runs("* * * * *", start, 5)
        self.assertEqual(len(runs), 5)
        self.assertEqual(runs, sorted(runs))
        for run in runs:
            self.assertGreater(run, start)
            self.assertEqual(run.second, 0)
            self.assertEqual(run.microsecond, 0)
            self.assertEqual(run.tzinfo, UTC)

    def test_year_change(self):
        runs = next_runs("0 0 1 1 *", datetime(2024, 6, 1, tzinfo=UTC), 2)
        self.assertEqual(
            runs,
            [datetime(2025, 1, 1, tzinfo=UTC), datetime(2026, 1, 1, tzinfo=UTC)],
        )

    def test_leap_day(self):
        runs = next_runs("0 0 29 2 *", datetime(2024, 3, 1, tzinfo=UTC), 1)
        self.assertEqual(runs, [datetime(2028, 2, 29, tzinfo=UTC)])

    def test_sunday_as_seven(self):
        runs = next_runs("0 0 * * 7", datetime(2024, 1, 1, tzinfo=UTC), 1)
        self.assertEqual(runs, [datetime(2024, 1, 7, tzinfo=UTC)])

    def test_friday_the_thirteenth(self):
        runs = next_runs("0 12 13 * 5", datetime(2024, 9, 1, tzinfo=UTC), 3)
        self.assertEqual(
            runs,
            [
                datetime(2024, 9, 6, 12, tzinfo=UTC),
                datetime(2024, 9, 13, 12, tzinfo=UTC),
                datetime(2024, 9, 20, 12, tzinfo=UTC),
            ],
        )

    def test_dom_and_dow_or_rule(self):
        # entrambi ristretti: basta corrispondere a uno dei due
        runs = next_runs("0 0 13 * 5", datetime(2024, 9, 1, tzinfo=UTC), 3)
        self.assertEqual(
            runs,
            [
                datetime(2024, 9, 6, tzinfo=UTC),
                datetime(2024, 9, 13, tzinfo=UTC),
                datetime(2024, 9, 20, tzinfo=UTC),
            ],
        )

    def test_dom_star_ignores_dow(self):
        expr = CronExpression("0 0 * * 5")
        self.assertTrue(expr.day_matches(datetime(2024, 9, 13)))
        self.assertFalse(expr.day_matches(datetime(2024, 9, 12)))

    def test_naive_start_is_utc(self):
        naive = datetime(2024, 1, 1, 0, 0)
        aware = datetime(2024, 1, 1, 0, 0, tzinfo=UTC)
        self.assertEqual(next_runs("*/15 * * * *", naive, 2),
                         next_runs("*/15 * * * *", aware, 2))

    def test_aware_start_is_converted_to_utc(self):
        other = timezone(timedelta(hours=2))
        start = datetime(2024, 1, 1, 1, 30, tzinfo=other)  # 2023-12-31 23:30 UTC
        runs = next_runs("*/15 * * * *", start, 2)
        self.assertEqual(
            runs,
            [
                datetime(2023, 12, 31, 23, 45, tzinfo=UTC),
                datetime(2024, 1, 1, 0, 0, tzinfo=UTC),
            ],
        )

    def test_default_count_is_five(self):
        self.assertEqual(len(next_runs("* * * * *", datetime(2024, 1, 1))), 5)

    def test_iter_runs_generator(self):
        expr = CronExpression("0 0 * * *")
        gen = expr.iter_runs(datetime(2024, 1, 1, 0, 0, tzinfo=UTC))
        self.assertEqual(next(gen), datetime(2024, 1, 2, 0, 0, tzinfo=UTC))
        self.assertEqual(next(gen), datetime(2024, 1, 3, 0, 0, tzinfo=UTC))


if __name__ == "__main__":
    unittest.main()
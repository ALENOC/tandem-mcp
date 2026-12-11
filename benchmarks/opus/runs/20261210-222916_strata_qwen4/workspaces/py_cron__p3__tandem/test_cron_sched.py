"""Unit tests for cron_sched."""

import unittest
from datetime import datetime, timedelta, timezone

from cron_sched import next_runs, parse

UTC = timezone.utc
START = datetime(2026, 1, 1, 0, 0, tzinfo=UTC)


class ParseTests(unittest.TestCase):
    def test_parse_returns_five_sets(self):
        result = parse("*/15 * * * *")
        self.assertEqual(len(result), 5)
        self.assertEqual(result[0], {0, 15, 30, 45})
        self.assertEqual(result[1], set(range(24)))

    def test_parse_single_values_and_lists(self):
        minutes, hours, *_ = parse("5,10 1-3/2 * * *")
        self.assertEqual(minutes, {5, 10})
        self.assertEqual(hours, {1, 3})

    def test_parse_ranges(self):
        hours = parse("0 9-11 * * *")[1]
        self.assertEqual(hours, {9, 10, 11})

    def test_parse_day_of_week_seven_is_sunday(self):
        dows = parse("* * * * 7")[4]
        self.assertEqual(dows, {0})

    def test_parse_rejects_wrong_field_count(self):
        for bad in ["* * * *", "* * * * * *", ""]:
            with self.assertRaises(ValueError):
                parse(bad)

    def test_parse_rejects_out_of_range(self):
        for bad in ["60 * * * *", "* 24 * * *", "* * 0 * *", "* * * 13 *", "* * * * 8"]:
            with self.assertRaises(ValueError):
                parse(bad)

    def test_parse_rejects_bad_step(self):
        for bad in ["*/0 * * * *", "*/-1 * * * *", "1-5/0 * * * *"]:
            with self.assertRaises(ValueError):
                parse(bad)

    def test_parse_rejects_reversed_range(self):
        with self.assertRaises(ValueError):
            parse("5-1 * * * *")

    def test_parse_rejects_non_numeric_and_empty_tokens(self):
        for bad in ["a * * * *", "1,,2 * * * *", "1, * * * *", "1- * * * *"]:
            with self.assertRaises(ValueError):
                parse(bad)


class NextRunsTests(unittest.TestCase):
    def test_next_runs_every_fifteen_minutes(self):
        self.assertEqual(
            next_runs("*/15 * * * *", START, 3),
            [
                datetime(2026, 1, 1, 0, 15, tzinfo=UTC),
                datetime(2026, 1, 1, 0, 30, tzinfo=UTC),
                datetime(2026, 1, 1, 0, 45, tzinfo=UTC),
            ],
        )

    def test_next_runs_weekday_morning(self):
        self.assertEqual(
            next_runs("0 9 * * 1-5", START, 2),
            [datetime(2026, 1, 1, 9, 0, tzinfo=UTC), datetime(2026, 1, 2, 9, 0, tzinfo=UTC)],
        )

    def test_next_runs_leap_day(self):
        self.assertEqual(
            next_runs("0 0 29 2 *", START, 1),
            [datetime(2028, 2, 29, 0, 0, tzinfo=UTC)],
        )

    def test_next_runs_list_and_stepped_range(self):
        self.assertEqual(
            next_runs("5,10 1-3/2 * * *", START, 4),
            [
                datetime(2026, 1, 1, 1, 5, tzinfo=UTC),
                datetime(2026, 1, 1, 1, 10, tzinfo=UTC),
                datetime(2026, 1, 1, 3, 5, tzinfo=UTC),
                datetime(2026, 1, 1, 3, 10, tzinfo=UTC),
            ],
        )

    def test_next_runs_dom_and_dow_or_semantics(self):
        self.assertEqual(
            next_runs("0 0 1 * 0", START, 3),
            [
                datetime(2026, 1, 4, tzinfo=UTC),
                datetime(2026, 1, 11, tzinfo=UTC),
                datetime(2026, 1, 18, tzinfo=UTC),
            ],
        )

    def test_next_runs_default_count_is_five(self):
        self.assertEqual(len(next_runs("* * * * *", START)), 5)

    def test_next_runs_results_are_utc_and_minute_aligned(self):
        results = next_runs("* * * * *", START, 3)
        for result in results:
            self.assertEqual(result.tzinfo, UTC)
            self.assertEqual(result.second, 0)
            self.assertEqual(result.microsecond, 0)
            self.assertGreater(result, START)

    def test_next_runs_naive_start_is_treated_as_utc(self):
        naive = datetime(2026, 1, 1, 0, 0, 30)
        self.assertEqual(
            next_runs("* * * * *", naive, 1),
            [datetime(2026, 1, 1, 0, 1, tzinfo=UTC)],
        )

    def test_next_runs_aware_start_is_converted_to_utc(self):
        plus_two = timezone(timedelta(hours=2))
        aware = datetime(2026, 1, 1, 5, 0, tzinfo=plus_two)  # 03:00 UTC
        self.assertEqual(
            next_runs("* * * * *", aware, 1),
            [datetime(2026, 1, 1, 3, 1, tzinfo=UTC)],
        )

    def test_next_runs_rejects_invalid_count(self):
        for bad in [0, -1]:
            with self.assertRaises(ValueError):
                next_runs("* * * * *", START, bad)

    def test_next_runs_raises_when_no_date_exists(self):
        with self.assertRaises(ValueError):
            next_runs("0 0 30 2 *", START, 1)

    def test_next_runs_propagates_parse_errors(self):
        for bad in ["* * * *", "60 * * * *", "*/0 * * * *", "5-1 * * * *", "a * * * *"]:
            with self.assertRaises(ValueError):
                next_runs(bad, START, 1)

    def test_next_runs_skips_unmatched_months(self):
        results = next_runs("0 0 1 3 *", START, 2)
        self.assertEqual(
            results,
            [datetime(2026, 3, 1, 0, 0, tzinfo=UTC), datetime(2027, 3, 1, 0, 0, tzinfo=UTC)],
        )


if __name__ == "__main__":
    unittest.main()
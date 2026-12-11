"""Test unittest per cron_sched.py."""

import unittest
from datetime import datetime, timedelta, timezone

from cron_sched import CronExpr, iter_runs, next_runs, parse

UTC = timezone.utc


class TestStarAndNumbers(unittest.TestCase):
    def test_star_every_minute(self):
        start = datetime(2024, 1, 1, 0, 0)
        runs = next_runs("* * * * *", start, 3)
        self.assertEqual(runs, [
            datetime(2024, 1, 1, 0, 1, tzinfo=UTC),
            datetime(2024, 1, 1, 0, 2, tzinfo=UTC),
            datetime(2024, 1, 1, 0, 3, tzinfo=UTC),
        ])

    def test_single_numbers(self):
        runs = next_runs("30 12 * * *", datetime(2024, 3, 10, 0, 0), 2)
        self.assertEqual(runs, [
            datetime(2024, 3, 10, 12, 30, tzinfo=UTC),
            datetime(2024, 3, 11, 12, 30, tzinfo=UTC),
        ])


class TestRangesAndLists(unittest.TestCase):
    def test_range(self):
        # Minuti 0-2 di ogni ora: 00:01, 00:02, poi 01:00, 01:01.
        runs = next_runs("0-2 * * * *", datetime(2024, 1, 1, 0, 0), 4)
        self.assertEqual(runs, [
            datetime(2024, 1, 1, 0, 1, tzinfo=UTC),
            datetime(2024, 1, 1, 0, 2, tzinfo=UTC),
            datetime(2024, 1, 1, 1, 0, tzinfo=UTC),
            datetime(2024, 1, 1, 1, 1, tzinfo=UTC),
        ])

    def test_list_with_range_elements(self):
        # Minuti 0, 10-12: 00:00 non e' strettamente dopo start 00:00,
        # quindi il primo run e' 00:10.
        runs = next_runs("0,10-12 * * * *", datetime(2024, 1, 1, 0, 0), 4)
        self.assertEqual(runs, [
            datetime(2024, 1, 1, 0, 10, tzinfo=UTC),
            datetime(2024, 1, 1, 0, 11, tzinfo=UTC),
            datetime(2024, 1, 1, 0, 12, tzinfo=UTC),
            datetime(2024, 1, 1, 1, 0, tzinfo=UTC),
        ])


class TestSteps(unittest.TestCase):
    def test_step_star(self):
        start = datetime(2024, 1, 31, 23, 58)
        runs = next_runs("*/15 * * * *", start, 3)
        self.assertEqual(runs, [
            datetime(2024, 2, 1, 0, 0, tzinfo=UTC),
            datetime(2024, 2, 1, 0, 15, tzinfo=UTC),
            datetime(2024, 2, 1, 0, 30, tzinfo=UTC),
        ])

    def test_step_range(self):
        runs = next_runs("0 9 * * 1-5/2", datetime(2024, 1, 1, 9, 0), 3)
        self.assertEqual(runs, [
            datetime(2024, 1, 3, 9, 0, tzinfo=UTC),
            datetime(2024, 1, 5, 9, 0, tzinfo=UTC),
            datetime(2024, 1, 8, 9, 0, tzinfo=UTC),
        ])


class TestWeekday(unittest.TestCase):
    def test_weekday_sunday(self):
        # 2024-01-07 e' domenica (cron 0).
        runs = next_runs("0 0 * * 0", datetime(2024, 1, 1, 0, 0), 2)
        self.assertEqual(runs, [
            datetime(2024, 1, 7, 0, 0, tzinfo=UTC),
            datetime(2024, 1, 14, 0, 0, tzinfo=UTC),
        ])

    def test_weekday_seven_is_sunday(self):
        runs = next_runs("0 0 * * 7", datetime(2024, 1, 1, 0, 0), 1)
        self.assertEqual(runs, [datetime(2024, 1, 7, 0, 0, tzinfo=UTC)])


class TestDayOrRule(unittest.TestCase):
    def test_day_or_rule(self):
        # giorno_mese=15 OR giorno_settimana=1 (lunedi).
        # Dal 2024-01-10 (mercoledi): ven 15, lun 22, lun 29.
        runs = next_runs("0 0 15 * 1", datetime(2024, 1, 10, 0, 0), 3)
        self.assertEqual(runs, [
            datetime(2024, 1, 15, 0, 0, tzinfo=UTC),
            datetime(2024, 1, 22, 0, 0, tzinfo=UTC),  # lunedi' 22
            datetime(2024, 1, 29, 0, 0, tzinfo=UTC),  # lunedi' 29
        ])

    def test_day_restricted_only(self):
        # giorno_mese ristretto, giorno_settimana '*': vale solo il giorno.
        runs = next_runs("0 0 3 * *", datetime(2024, 1, 1, 0, 0), 2)
        self.assertEqual(runs, [
            datetime(2024, 1, 3, 0, 0, tzinfo=UTC),
            datetime(2024, 2, 3, 0, 0, tzinfo=UTC),
        ])


class TestMonthYearRollover(unittest.TestCase):
    def test_month_rollover(self):
        runs = next_runs("0 0 1 * *", datetime(2024, 1, 15, 12, 0), 2)
        self.assertEqual(runs, [
            datetime(2024, 2, 1, 0, 0, tzinfo=UTC),
            datetime(2024, 3, 1, 0, 0, tzinfo=UTC),
        ])

    def test_year_rollover(self):
        runs = next_runs("0 0 1 1 *", datetime(2024, 2, 1, 0, 0), 2)
        self.assertEqual(runs, [
            datetime(2025, 1, 1, 0, 0, tzinfo=UTC),
            datetime(2026, 1, 1, 0, 0, tzinfo=UTC),
        ])


class TestLeapDay(unittest.TestCase):
    def test_feb_29(self):
        start = datetime(2024, 1, 31, 23, 58)
        runs = next_runs("0 0 29 2 *", start, 2)
        self.assertEqual(runs, [
            datetime(2024, 2, 29, 0, 0, tzinfo=UTC),
            datetime(2028, 2, 29, 0, 0, tzinfo=UTC),
        ])


class TestStartDtHandling(unittest.TestCase):
    def test_naive_is_utc(self):
        runs = next_runs("0 0 * * *", datetime(2024, 1, 1, 0, 0), 1)
        self.assertEqual(runs[0].tzinfo, UTC)

    def test_aware_non_utc_converted(self):
        plus2 = timezone(timedelta(hours=2))
        # 2024-01-01 05:00 +02:00 == 03:00 UTC; il prossimo run e' 2024-01-02 00:00 UTC.
        start = datetime(2024, 1, 1, 5, 0, tzinfo=plus2)
        runs = next_runs("0 0 * * *", start, 1)
        self.assertEqual(runs, [datetime(2024, 1, 2, 0, 0, tzinfo=UTC)])

    def test_strictly_after_start(self):
        start = datetime(2024, 1, 1, 0, 0, 30, 500)
        runs = next_runs("* * * * *", start, 1)
        self.assertEqual(runs, [datetime(2024, 1, 1, 0, 1, tzinfo=UTC)])
        self.assertEqual(runs[0].second, 0)
        self.assertEqual(runs[0].microsecond, 0)


class TestCount(unittest.TestCase):
    def test_count_zero(self):
        self.assertEqual(next_runs("* * * * *", datetime(2024, 1, 1), 0), [])

    def test_count_negative(self):
        with self.assertRaises(ValueError):
            next_runs("* * * * *", datetime(2024, 1, 1), -1)

    def test_count_non_integer(self):
        with self.assertRaises(ValueError):
            next_runs("* * * * *", datetime(2024, 1, 1), 2.5)


class TestValueErrors(unittest.TestCase):
    def test_wrong_field_count(self):
        for expr in ["* * * *", "* * * * * *", ""]:
            with self.assertRaises(ValueError):
                next_runs(expr, datetime(2024, 1, 1))

    def test_out_of_range(self):
        for expr in ["60 * * * *", "* 24 * * *", "* * 0 * *",
                     "* * * 13 *", "* * * * 8"]:
            with self.assertRaises(ValueError):
                next_runs(expr, datetime(2024, 1, 1))

    def test_reversed_range(self):
        with self.assertRaises(ValueError):
            next_runs("5-2 * * * *", datetime(2024, 1, 1))

    def test_bad_step(self):
        for expr in ["*/0 * * * *", "*/a * * * *", "0-30/x * * * *"]:
            with self.assertRaises(ValueError):
                next_runs(expr, datetime(2024, 1, 1))

    def test_non_numeric_token(self):
        with self.assertRaises(ValueError):
            next_runs("a * * * *", datetime(2024, 1, 1))

    def test_empty_token(self):
        with self.assertRaises(ValueError):
            next_runs("1,,2 * * * *", datetime(2024, 1, 1))

    def test_non_string_expr(self):
        with self.assertRaises(ValueError):
            next_runs(5, datetime(2024, 1, 1))

    def test_no_match_within_five_years(self):
        with self.assertRaises(ValueError):
            next_runs("0 0 30 2 *", datetime(2024, 1, 1))


class TestParseAndIterator(unittest.TestCase):
    def test_parse_returns_sets(self):
        cron = parse("0-5,10 */15 1,15 * 1-3")
        self.assertIsInstance(cron, CronExpr)
        self.assertEqual(cron.minutes, frozenset({0, 1, 2, 3, 4, 5, 10}))
        self.assertEqual(cron.hours, frozenset(range(0, 24, 15)))
        self.assertEqual(cron.days, frozenset({1, 15}))
        self.assertEqual(cron.months, frozenset(range(1, 13)))
        self.assertEqual(cron.weekdays, frozenset({1, 2, 3}))

    def test_iter_runs_generator(self):
        gen = iter_runs("30 4 * * *", datetime(2024, 1, 1, 0, 0))
        self.assertEqual(next(gen), datetime(2024, 1, 1, 4, 30, tzinfo=UTC))
        self.assertEqual(next(gen), datetime(2024, 1, 2, 4, 30, tzinfo=UTC))

    def test_default_count_five(self):
        runs = next_runs("5 4 * * *", datetime(2024, 1, 31, 23, 58))
        self.assertEqual(len(runs), 5)
        self.assertEqual(runs[0], datetime(2024, 2, 1, 4, 5, tzinfo=UTC))


if __name__ == "__main__":
    unittest.main()
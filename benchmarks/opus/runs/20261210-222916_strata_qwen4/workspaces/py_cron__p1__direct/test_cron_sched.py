import unittest
from datetime import datetime, timedelta, timezone

from cron_sched import CronExpression, next_runs, parse

UTC = timezone.utc


def dt(*args):
    return datetime(*args, tzinfo=UTC)


class TestParser(unittest.TestCase):
    def test_star(self):
        c = parse("* * * * *")
        self.assertEqual(c.minutes, frozenset(range(60)))
        self.assertEqual(c.hours, frozenset(range(24)))
        self.assertEqual(c.days, frozenset(range(1, 32)))
        self.assertEqual(c.months, frozenset(range(1, 13)))
        self.assertEqual(c.weekdays, frozenset(range(7)))

    def test_number_range_list(self):
        c = parse("5 1-3 1,15,31 * *")
        self.assertEqual(c.minutes, {5})
        self.assertEqual(c.hours, {1, 2, 3})
        self.assertEqual(c.days, {1, 15, 31})

    def test_steps(self):
        c = parse("*/15 0-12/4 */10 * *")
        self.assertEqual(c.minutes, {0, 15, 30, 45})
        self.assertEqual(c.hours, {0, 4, 8, 12})
        self.assertEqual(c.days, {1, 11, 21, 31})

    def test_mixed_list_with_ranges_and_steps(self):
        c = parse("1,10-12,*/30 * * * *")
        self.assertEqual(c.minutes, {0, 1, 10, 11, 12, 30})

    def test_weekday_7_is_sunday(self):
        self.assertEqual(parse("* * * * 7").weekdays, {0})
        self.assertEqual(parse("* * * * 5-7").weekdays, {0, 5, 6})

    def test_invalid_expressions(self):
        invalid = [
            "",
            "* * * *",
            "* * * * * *",
            "60 * * * *",
            "* 24 * * *",
            "* * 0 * *",
            "* * 32 * *",
            "* * * 0 *",
            "* * * 13 *",
            "* * * * 8",
            "5-1 * * * *",
            "*/0 * * * *",
            "*/ * * * *",
            "a * * * *",
            "-1 * * * *",
            "1,,2 * * * *",
            "1, * * * *",
            "1-2-3 * * * *",
            "*/5/2 * * * *",
            "1.5 * * * *",
        ]
        for expr in invalid:
            with self.subTest(expr=expr):
                with self.assertRaises(ValueError):
                    parse(expr)
                with self.assertRaises(ValueError):
                    next_runs(expr, dt(2026, 1, 1))

    def test_non_string_raises(self):
        with self.assertRaises(ValueError):
            parse(None)


class TestNextRuns(unittest.TestCase):
    def test_every_minute_strictly_after(self):
        start = dt(2026, 1, 1, 10, 0, 0)
        self.assertEqual(
            next_runs("* * * * *", start, 3),
            [dt(2026, 1, 1, 10, 1), dt(2026, 1, 1, 10, 2), dt(2026, 1, 1, 10, 3)],
        )

    def test_seconds_are_rounded_up(self):
        start = dt(2026, 1, 1, 10, 0, 30, 500)
        self.assertEqual(next_runs("* * * * *", start, 1), [dt(2026, 1, 1, 10, 1)])

    def test_default_count_is_five(self):
        runs = next_runs("*/15 * * * *", dt(2026, 1, 1, 23, 50))
        self.assertEqual(
            runs,
            [
                dt(2026, 1, 2, 0, 0),
                dt(2026, 1, 2, 0, 15),
                dt(2026, 1, 2, 0, 30),
                dt(2026, 1, 2, 0, 45),
                dt(2026, 1, 2, 1, 0),
            ],
        )

    def test_daily_at_fixed_time(self):
        runs = next_runs("30 9 * * *", dt(2026, 1, 1, 9, 30), 2)
        self.assertEqual(runs, [dt(2026, 1, 2, 9, 30), dt(2026, 1, 3, 9, 30)])

    def test_month_and_year_rollover(self):
        runs = next_runs("0 0 1 * *", dt(2026, 11, 15), 3)
        self.assertEqual(runs, [dt(2026, 12, 1), dt(2027, 1, 1), dt(2027, 2, 1)])

    def test_day_31_skips_short_months(self):
        runs = next_runs("0 12 31 * *", dt(2026, 1, 31, 13), 3)
        self.assertEqual(
            runs, [dt(2026, 3, 31, 12), dt(2026, 5, 31, 12), dt(2026, 7, 31, 12)]
        )

    def test_leap_day(self):
        runs = next_runs("0 0 29 2 *", dt(2026, 1, 1), 2)
        self.assertEqual(runs, [dt(2028, 2, 29), dt(2032, 2, 29)])

    def test_weekdays_mon_to_fri(self):
        # 2026-12-11 è venerdì
        runs = next_runs("0 8 * * 1-5", dt(2026, 12, 11, 9), 3)
        self.assertEqual(
            runs, [dt(2026, 12, 14, 8), dt(2026, 12, 15, 8), dt(2026, 12, 16, 8)]
        )
        for r in runs:
            self.assertLess(r.weekday(), 5)

    def test_sunday_with_0_and_7(self):
        a = next_runs("0 0 * * 0", dt(2026, 12, 10), 3)
        b = next_runs("0 0 * * 7", dt(2026, 12, 10), 3)
        self.assertEqual(a, b)
        self.assertEqual(a[0], dt(2026, 12, 13))
        self.assertTrue(all(r.weekday() == 6 for r in a))

    def test_dom_and_dow_use_or_semantics(self):
        # giorno 1 del mese OPPURE lunedì; dicembre 2026: lun 14, 21, 28
        runs = next_runs("0 0 1 * 1", dt(2026, 12, 10), 4)
        self.assertEqual(
            runs, [dt(2026, 12, 14), dt(2026, 12, 21), dt(2026, 12, 28), dt(2027, 1, 1)]
        )

    def test_range_with_step(self):
        runs = next_runs("10-40/15 * * * *", dt(2026, 1, 1, 0, 0), 4)
        self.assertEqual(
            runs,
            [
                dt(2026, 1, 1, 0, 10),
                dt(2026, 1, 1, 0, 25),
                dt(2026, 1, 1, 0, 40),
                dt(2026, 1, 1, 1, 10),
            ],
        )

    def test_results_are_utc_aware_and_increasing(self):
        runs = next_runs("*/7 */5 * * *", dt(2026, 6, 1), 20)
        self.assertEqual(len(runs), 20)
        for r in runs:
            self.assertEqual(r.utcoffset(), timedelta(0))
        self.assertEqual(runs, sorted(set(runs)))

    def test_naive_start_treated_as_utc(self):
        naive = datetime(2026, 1, 1, 10, 0)
        self.assertEqual(
            next_runs("0 * * * *", naive, 1), [dt(2026, 1, 1, 11, 0)]
        )

    def test_aware_non_utc_start_is_converted(self):
        rome = timezone(timedelta(hours=1))
        start = datetime(2026, 1, 1, 10, 0, tzinfo=rome)  # 09:00 UTC
        self.assertEqual(next_runs("0 * * * *", start, 1), [dt(2026, 1, 1, 10, 0)])

    def test_count_zero_and_invalid_count(self):
        self.assertEqual(next_runs("* * * * *", dt(2026, 1, 1), 0), [])
        with self.assertRaises(ValueError):
            next_runs("* * * * *", dt(2026, 1, 1), -1)

    def test_impossible_date_raises(self):
        with self.assertRaises(ValueError):
            next_runs("0 0 30 2 *", dt(2026, 1, 1))

    def test_accepts_parsed_expression(self):
        c = CronExpression("0 0 * * *")
        self.assertEqual(next_runs(c, dt(2026, 1, 1), 1), [dt(2026, 1, 2)])
        self.assertTrue(c.matches(dt(2026, 1, 2)))
        self.assertFalse(c.matches(dt(2026, 1, 2, 0, 1)))


if __name__ == "__main__":
    unittest.main()

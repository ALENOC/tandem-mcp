import unittest
from datetime import datetime, timedelta, timezone

from cron_sched import next_runs, parse

UTC = timezone.utc


def dt(*args):
    return datetime(*args, tzinfo=UTC)


class TestParse(unittest.TestCase):
    def test_star(self):
        c = parse("* * * * *")
        self.assertEqual(c.minutes, frozenset(range(60)))
        self.assertEqual(c.hours, frozenset(range(24)))
        self.assertEqual(c.days, frozenset(range(1, 32)))
        self.assertEqual(c.months, frozenset(range(1, 13)))
        self.assertEqual(c.weekdays, frozenset(range(7)))

    def test_numbers_ranges_lists(self):
        c = parse("5 1-3 1,15,31 6 0")
        self.assertEqual(c.minutes, {5})
        self.assertEqual(c.hours, {1, 2, 3})
        self.assertEqual(c.days, {1, 15, 31})
        self.assertEqual(c.months, {6})
        self.assertEqual(c.weekdays, {0})

    def test_steps(self):
        c = parse("*/15 0-10/5 * */3 1-5/2")
        self.assertEqual(c.minutes, {0, 15, 30, 45})
        self.assertEqual(c.hours, {0, 5, 10})
        self.assertEqual(c.months, {1, 4, 7, 10})
        self.assertEqual(c.weekdays, {1, 3, 5})

    def test_mixed_list(self):
        c = parse("1,10-12,*/20 * * * *")
        self.assertEqual(c.minutes, {0, 1, 10, 11, 12, 20, 40})

    def test_sunday_alias_7(self):
        self.assertEqual(parse("0 0 * * 7").weekdays, {0})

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
            "*/0 * * * *",
            "5-1 * * * *",
            "a * * * *",
            "1,,2 * * * *",
            "-1 * * * *",
            "5/2 * * * *",
            "*/ * * * *",
            "1-2-3 * * * *",
            "0 0 30 2 *",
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
        res = next_runs("* * * * *", dt(2026, 1, 1, 12, 0), 3)
        self.assertEqual(res, [dt(2026, 1, 1, 12, 1), dt(2026, 1, 1, 12, 2),
                               dt(2026, 1, 1, 12, 3)])

    def test_seconds_truncated(self):
        res = next_runs("* * * * *", dt(2026, 1, 1, 12, 0, 30, 500), 1)
        self.assertEqual(res, [dt(2026, 1, 1, 12, 1)])

    def test_default_count_and_step(self):
        res = next_runs("*/15 * * * *", dt(2026, 1, 1, 23, 20))
        self.assertEqual(len(res), 5)
        self.assertEqual(res, [
            dt(2026, 1, 1, 23, 30), dt(2026, 1, 1, 23, 45),
            dt(2026, 1, 2, 0, 0), dt(2026, 1, 2, 0, 15), dt(2026, 1, 2, 0, 30),
        ])

    def test_year_rollover(self):
        res = next_runs("0 0 1 1 *", dt(2026, 6, 15), 2)
        self.assertEqual(res, [dt(2027, 1, 1), dt(2028, 1, 1)])

    def test_leap_day(self):
        res = next_runs("0 12 29 2 *", dt(2026, 1, 1), 2)
        self.assertEqual(res, [dt(2028, 2, 29, 12), dt(2032, 2, 29, 12)])

    def test_day_31_skips_short_months(self):
        res = next_runs("0 0 31 * *", dt(2026, 1, 31), 3)
        self.assertEqual(res, [dt(2026, 3, 31), dt(2026, 5, 31), dt(2026, 7, 31)])

    def test_weekdays(self):
        # 2026-12-10 è un giovedì
        res = next_runs("30 9 * * 1-5", dt(2026, 12, 10, 10, 0), 3)
        self.assertEqual(res, [dt(2026, 12, 11, 9, 30), dt(2026, 12, 14, 9, 30),
                               dt(2026, 12, 15, 9, 30)])

    def test_sunday_0_and_7_equivalent(self):
        start = dt(2026, 12, 10)
        self.assertEqual(next_runs("0 0 * * 0", start), next_runs("0 0 * * 7", start))
        self.assertEqual(next_runs("0 0 * * 0", start, 1), [dt(2026, 12, 13)])

    def test_dom_dow_or_semantics(self):
        # giorno 15 OPPURE lunedì
        res = next_runs("0 0 15 * 1", dt(2026, 12, 10), 4)
        self.assertEqual(res, [dt(2026, 12, 14), dt(2026, 12, 15),
                               dt(2026, 12, 21), dt(2026, 12, 28)])

    def test_naive_start_treated_as_utc(self):
        res = next_runs("0 * * * *", datetime(2026, 1, 1, 10, 5), 1)
        self.assertEqual(res, [dt(2026, 1, 1, 11, 0)])
        self.assertEqual(res[0].tzinfo, UTC)

    def test_aware_start_converted_to_utc(self):
        rome = timezone(timedelta(hours=1))
        start = datetime(2026, 1, 1, 10, 5, tzinfo=rome)  # 09:05 UTC
        res = next_runs("0 * * * *", start, 1)
        self.assertEqual(res, [dt(2026, 1, 1, 10, 0)])

    def test_results_sorted_unique_and_matching(self):
        c = parse("*/7 */5 1-10 */2 *")
        res = next_runs("*/7 */5 1-10 */2 *", dt(2026, 2, 27), 50)
        self.assertEqual(len(res), 50)
        self.assertEqual(res, sorted(set(res)))
        for r in res:
            self.assertTrue(c.matches(r))

    def test_count_zero_and_invalid_count(self):
        self.assertEqual(next_runs("* * * * *", dt(2026, 1, 1), 0), [])
        with self.assertRaises(ValueError):
            next_runs("* * * * *", dt(2026, 1, 1), -1)

    def test_list_of_hours(self):
        res = next_runs("0 6,18 * * *", dt(2026, 3, 1, 6, 0), 3)
        self.assertEqual(res, [dt(2026, 3, 1, 18), dt(2026, 3, 2, 6),
                               dt(2026, 3, 2, 18)])


if __name__ == "__main__":
    unittest.main()

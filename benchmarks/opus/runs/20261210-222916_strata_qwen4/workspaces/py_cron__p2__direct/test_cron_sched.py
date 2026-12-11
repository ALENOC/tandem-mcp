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

    def test_number_range_list(self):
        c = parse("5 1-3 1,15,31 * *")
        self.assertEqual(c.minutes, {5})
        self.assertEqual(c.hours, {1, 2, 3})
        self.assertEqual(c.days, {1, 15, 31})

    def test_steps(self):
        c = parse("*/15 0-12/4 * * *")
        self.assertEqual(c.minutes, {0, 15, 30, 45})
        self.assertEqual(c.hours, {0, 4, 8, 12})

    def test_list_with_mixed_elements(self):
        c = parse("1,10-12,*/20 * * * *")
        self.assertEqual(c.minutes, {0, 1, 10, 11, 12, 20, 40})

    def test_weekday_7_is_sunday(self):
        self.assertEqual(parse("* * * * 7").weekdays, {0})
        self.assertEqual(parse("* * * * 5-7").weekdays, {0, 5, 6})

    def test_invalid_expressions(self):
        bad = [
            "",
            "* * * *",
            "* * * * * *",
            "60 * * * *",
            "* 24 * * *",
            "* * 0 * *",
            "* * 32 * *",
            "* * * 13 *",
            "* * * * 8",
            "5-1 * * * *",
            "*/0 * * * *",
            "a * * * *",
            "1,,2 * * * *",
            "-1 * * * *",
            "1-2-3 * * * *",
            "*/2/3 * * * *",
            "1- * * * *",
        ]
        for expr in bad:
            with self.subTest(expr=expr):
                with self.assertRaises(ValueError):
                    parse(expr)

    def test_non_string_raises(self):
        with self.assertRaises(ValueError):
            parse(None)


class TestNextRuns(unittest.TestCase):
    def test_every_minute_strictly_after(self):
        res = next_runs("* * * * *", dt(2026, 1, 1, 10, 0, 0))
        self.assertEqual(
            res, [dt(2026, 1, 1, 10, m) for m in range(1, 6)]
        )

    def test_seconds_are_truncated(self):
        res = next_runs("* * * * *", dt(2026, 1, 1, 10, 0, 30), count=2)
        self.assertEqual(res, [dt(2026, 1, 1, 10, 1), dt(2026, 1, 1, 10, 2)])

    def test_default_count_is_five(self):
        self.assertEqual(len(next_runs("0 * * * *", dt(2026, 1, 1))), 5)

    def test_every_15_minutes(self):
        res = next_runs("*/15 * * * *", dt(2026, 3, 1, 23, 40), count=4)
        self.assertEqual(
            res,
            [
                dt(2026, 3, 1, 23, 45),
                dt(2026, 3, 2, 0, 0),
                dt(2026, 3, 2, 0, 15),
                dt(2026, 3, 2, 0, 30),
            ],
        )

    def test_year_rollover(self):
        res = next_runs("0 0 1 1 *", dt(2026, 6, 15), count=2)
        self.assertEqual(res, [dt(2027, 1, 1), dt(2028, 1, 1)])

    def test_day_31_skips_short_months(self):
        res = next_runs("0 12 31 * *", dt(2026, 1, 31, 12, 0), count=3)
        self.assertEqual(
            res, [dt(2026, 3, 31, 12), dt(2026, 5, 31, 12), dt(2026, 7, 31, 12)]
        )

    def test_leap_day(self):
        res = next_runs("0 0 29 2 *", dt(2026, 1, 1), count=2)
        self.assertEqual(res, [dt(2028, 2, 29), dt(2032, 2, 29)])

    def test_weekday_only(self):
        # 2026-12-10 è un giovedì; lun-ven alle 9:00
        res = next_runs("0 9 * * 1-5", dt(2026, 12, 10, 10, 0), count=3)
        self.assertEqual(
            res, [dt(2026, 12, 11, 9), dt(2026, 12, 14, 9), dt(2026, 12, 15, 9)]
        )

    def test_dom_dow_or_semantics(self):
        # giorno 1 del mese OPPURE domenica
        res = next_runs("0 0 1 * 0", dt(2026, 12, 10), count=4)
        self.assertEqual(
            res,
            [dt(2026, 12, 13), dt(2026, 12, 20), dt(2026, 12, 27), dt(2027, 1, 1)],
        )

    def test_range_with_step(self):
        res = next_runs("10-30/10 8 * * *", dt(2026, 5, 5, 8, 10), count=4)
        self.assertEqual(
            res,
            [
                dt(2026, 5, 5, 8, 20),
                dt(2026, 5, 5, 8, 30),
                dt(2026, 5, 6, 8, 10),
                dt(2026, 5, 6, 8, 20),
            ],
        )

    def test_naive_datetime_treated_as_utc(self):
        res = next_runs("30 * * * *", datetime(2026, 1, 1, 10, 0), count=1)
        self.assertEqual(res, [dt(2026, 1, 1, 10, 30)])
        self.assertEqual(res[0].tzinfo, UTC)

    def test_aware_datetime_converted_to_utc(self):
        rome = timezone(timedelta(hours=1))
        start = datetime(2026, 1, 1, 12, 0, tzinfo=rome)  # 11:00 UTC
        res = next_runs("0 * * * *", start, count=1)
        self.assertEqual(res, [dt(2026, 1, 1, 12, 0)])

    def test_count_zero(self):
        self.assertEqual(next_runs("* * * * *", dt(2026, 1, 1), count=0), [])

    def test_invalid_count(self):
        with self.assertRaises(ValueError):
            next_runs("* * * * *", dt(2026, 1, 1), count=-1)

    def test_invalid_expr_raises(self):
        with self.assertRaises(ValueError):
            next_runs("61 * * * *", dt(2026, 1, 1))
        with self.assertRaises(ValueError):
            next_runs("* * * *", dt(2026, 1, 1), count=0)

    def test_impossible_date_raises(self):
        with self.assertRaises(ValueError):
            next_runs("0 0 30 2 *", dt(2026, 1, 1))

    def test_results_strictly_increasing(self):
        res = next_runs("*/7 */5 * * *", dt(2026, 1, 1), count=50)
        self.assertEqual(len(res), 50)
        self.assertTrue(all(a < b for a, b in zip(res, res[1:])))
        self.assertTrue(all(r > dt(2026, 1, 1) for r in res))


if __name__ == "__main__":
    unittest.main()

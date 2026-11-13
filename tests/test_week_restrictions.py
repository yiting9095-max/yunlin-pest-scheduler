"""Regression tests: calendar weeks are Monday–Sunday, with partial edge weeks."""
import unittest
from datetime import date

from week_restrictions import (
    LAST_WEEK,
    describe_weeks,
    month_last_week,
    month_week_ranges,
    parse_limited_weeks,
    visit_week_limits,
    week_allowed,
    week_matches,
    week_of_month,
)


class WeekRestrictionTests(unittest.TestCase):
    def test_fixed_week_ranges(self):
        self.assertEqual(parse_limited_weeks("限定第1、3週"), ({1, 3}, None))
        self.assertEqual(parse_limited_weeks("限定第2～4週"), ({2, 3, 4}, None))
        self.assertEqual(parse_limited_weeks("限定第2週；下午施工"), ({2}, None))
        self.assertEqual(parse_limited_weeks("限定第6週"), ({6}, None))
        self.assertIsNone(parse_limited_weeks("限定第7週")[0])
        self.assertIsNotNone(parse_limited_weeks("限定第7週")[1])

    def test_january_2027_monday_sunday_week_numbers(self):
        # Jan 1 is Friday; Jan 4 is the second week's Monday.
        self.assertEqual(week_of_month(date(2027, 1, 1)), 1)
        self.assertEqual(week_of_month(date(2027, 1, 3)), 1)
        self.assertEqual(week_of_month(date(2027, 1, 5)), 2)
        self.assertEqual(week_of_month(date(2027, 1, 11)), 3)
        self.assertEqual(week_of_month(date(2027, 1, 17)), 3)
        self.assertEqual(week_of_month(date(2027, 1, 19)), 4)
        self.assertEqual(week_of_month(date(2027, 1, 31)), 5)

    def test_visible_week_ranges(self):
        self.assertEqual(month_week_ranges(date(2027, 1, 1)),
                         [(1, 1, 3), (2, 4, 10), (3, 11, 17),
                          (4, 18, 24), (5, 25, 31)])
        self.assertEqual(month_week_ranges(date(2027, 5, 1))[-1], (6, 31, 31))

    def test_four_five_and_six_week_months(self):
        self.assertEqual(month_last_week(date(2027, 2, 1)), 4)
        self.assertEqual(month_last_week(date(2027, 3, 1)), 5)
        self.assertEqual(month_last_week(date(2028, 2, 1)), 5)
        self.assertEqual(month_last_week(date(2027, 5, 1)), 6)
        self.assertEqual(week_of_month(date(2027, 5, 30)), 5)
        self.assertEqual(week_of_month(date(2027, 5, 31)), 6)

    def test_adaptive_last_week(self):
        for note in ("限定最後一週", "每月最後一週", "只限每月最後一週"):
            self.assertEqual(parse_limited_weeks(note), ({LAST_WEEK}, None))
        job = {"weeks": {LAST_WEEK}}
        self.assertFalse(week_allowed(job, date(2027, 2, 21)))
        self.assertTrue(week_allowed(job, date(2027, 2, 22)))
        self.assertTrue(week_allowed(job, date(2027, 2, 28)))
        self.assertFalse(week_allowed(job, date(2027, 3, 28)))
        self.assertTrue(week_allowed(job, date(2027, 3, 29)))
        self.assertFalse(week_allowed(job, date(2027, 5, 30)))
        self.assertTrue(week_allowed(job, date(2027, 5, 31)))
        self.assertEqual(describe_weeks(job["weeks"]), "最後一週")

    def test_twice_monthly_in_week_one_and_three(self):
        limits = visit_week_limits({1, 3}, 2, date(2027, 1, 1))
        self.assertEqual(limits, [{1}, {3}])
        self.assertTrue(week_matches(limits[0], date(2027, 1, 1)))
        self.assertFalse(week_matches(limits[0], date(2027, 1, 5)))
        self.assertTrue(week_matches(limits[1], date(2027, 1, 11)))
        self.assertFalse(week_matches(limits[1], date(2027, 1, 19)))
        self.assertEqual(visit_week_limits({1, 3}, 1, date(2027, 1, 1)),
                         [{1, 3}])

    def test_fixed_week_never_shifts_to_last_week(self):
        self.assertTrue(week_matches({4}, date(2027, 3, 28)))
        self.assertFalse(week_matches({4}, date(2027, 3, 29)))
        self.assertFalse(week_matches({5}, date(2027, 2, 28)))
        self.assertTrue(week_matches({5}, date(2027, 3, 29)))

    def test_unrelated_historical_note_is_not_a_limit(self):
        self.assertEqual(parse_limited_weeks("上個月最後一週施作"), (None, None))
        self.assertEqual(parse_limited_weeks("上個月第2週已施工"), (None, None))


if __name__ == "__main__":
    unittest.main()

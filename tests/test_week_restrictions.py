"""Regression tests: calendar weeks are Monday–Sunday, with partial edge weeks."""
import unittest
from datetime import date

from week_restrictions import (
    LAST_WEEK,
    first_week_has_weekday,
    describe_weeks,
    month_last_week,
    month_week_ranges,
    parse_limited_weeks,
    visit_week_limits,
    shifted_visit_week_limits,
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

    def test_colloquial_week_joiner_and_ambiguous_shorthand(self):
        self.assertEqual(parse_limited_weeks("限定第一週跟第二週"),
                         ({1, 2}, None))
        self.assertEqual(parse_limited_weeks("限定每月第四、五週"),
                         ({4, 5}, None))
        weeks, error = parse_limited_weeks("限定第一週w4")
        self.assertIsNone(weeks)
        self.assertIn("W", error)

    def test_explicit_week_clause_in_customer_notes(self):
        self.assertEqual(parse_limited_weeks("固定禮拜一公休不安排\n第1、3週"),
                         ({1, 3}, None))
        self.assertEqual(parse_limited_weeks("星期二日公休，第1、2週"),
                         ({1, 2}, None))
        self.assertEqual(parse_limited_weeks("每個月第四週禮拜2、3、4、5的11:30"),
                         ({4}, None))
        self.assertEqual(parse_limited_weeks("只能安排第一週跟第三週早上9:00或9:30"),
                         ({1, 3}, None))
        self.assertEqual(parse_limited_weeks("之前都固定W4"), (None, None))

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
        # Explicit customer limit: never shifted, even though
        # 2027-01-01 is a blocked holiday.
        limits = visit_week_limits({1, 3}, 2, date(2027, 1, 1),
                                   explicit=True)
        self.assertEqual(limits, [{1}, {3}])
        self.assertTrue(week_matches(limits[0], date(2027, 1, 1)))
        self.assertFalse(week_matches(limits[0], date(2027, 1, 5)))
        self.assertTrue(week_matches(limits[1], date(2027, 1, 11)))
        self.assertFalse(week_matches(limits[1], date(2027, 1, 19)))
        self.assertEqual(visit_week_limits({1, 3}, 1, date(2027, 1, 1)),
                         [{1, 3}])

    def test_week_one_weekend_only_shifts_both_visits(self):
        # Aug 1, 2027 is Sunday: first week has no Monday–Friday dates.
        month = date(2027, 8, 1)
        self.assertFalse(first_week_has_weekday(month))
        limits = visit_week_limits({1, 3}, 2, month)
        self.assertEqual(limits, [{2}, {4}])
        self.assertTrue(week_matches(limits[0], date(2027, 8, 2)))
        self.assertFalse(week_matches(limits[0], date(2027, 8, 1)))
        self.assertTrue(week_matches(limits[1], date(2027, 8, 16)))
        self.assertFalse(week_matches(limits[1], date(2027, 8, 9)))
        self.assertFalse(week_matches(limits[1], date(2027, 8, 23)))

        # Jan 1, 2028 is Saturday: same rule for a two-day first week.
        self.assertFalse(first_week_has_weekday(date(2028, 1, 1)))
        self.assertEqual(visit_week_limits({1, 3}, 2, date(2028, 1, 1)),
                         [{2}, {4}])

    def test_week_one_saturday_start_moves_to_second_and_fourth(self):
        # Jan 1, 2028 is Saturday. Week 2 is Jan 3–9,
        # and week 4 is Jan 17–23.
        month = date(2028, 1, 1)
        limits = visit_week_limits({1, 3}, 2, month)
        self.assertEqual(limits, [{2}, {4}])
        self.assertTrue(week_matches(limits[0], date(2028, 1, 3)))
        self.assertTrue(week_matches(limits[1], date(2028, 1, 17)))
        self.assertFalse(week_matches(limits[1], date(2028, 1, 10)))

    def test_week_one_with_weekday_does_not_shift(self):
        # Mar 1, 2027 is Monday: week 1 is schedulable, so the default
        # plan stays 1/3 and 2/4 remains the paired fallback.
        month = date(2027, 3, 1)
        self.assertTrue(first_week_has_weekday(month))
        self.assertEqual(visit_week_limits({1, 3}, 2, month), [{1}, {3}])
        self.assertEqual(shifted_visit_week_limits({1, 3}, 2, month),
                         [{2}, {4}])
        self.assertFalse(week_matches({1}, date(2027, 3, 8)))
        # Jan 1, 2027 is a Friday holiday: week 1 has a weekday but no
        # schedulable date, so the default pair moves to 2/4 up front
        # and there is no second fallback.
        january = date(2027, 1, 1)
        self.assertTrue(first_week_has_weekday(january))
        self.assertEqual(visit_week_limits({1, 3}, 2, january),
                         [{2}, {4}])
        self.assertIsNone(shifted_visit_week_limits({1, 3}, 2, january))

    def test_shifted_pair_only_for_week_one_three_pattern(self):
        self.assertIsNone(shifted_visit_week_limits({1, 3}, 2, date(2027, 8, 1)))
        self.assertIsNone(shifted_visit_week_limits({1, 2}, 2, date(2027, 1, 1)))
        self.assertIsNone(shifted_visit_week_limits({1, 3}, 1, date(2027, 1, 1)))
        self.assertIsNone(shifted_visit_week_limits(None, 2, date(2027, 1, 1)))

    def test_week_one_fallback_does_not_change_other_patterns(self):
        month = date(2027, 8, 1)
        self.assertEqual(visit_week_limits({1, 2}, 2, month), [{1}, {2}])
        self.assertEqual(visit_week_limits({1, 3}, 1, month), [{1, 3}])
        self.assertEqual(visit_week_limits({1, 3}, 3, month),
                         [{1, 3}, {1, 3}, {1, 3}])
        self.assertEqual(visit_week_limits(None, 2, month), [None, None])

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

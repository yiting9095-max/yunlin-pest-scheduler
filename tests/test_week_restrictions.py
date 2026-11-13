"""Regression tests for 4-week and 5-week month customer note limits."""
import unittest
from datetime import date

from week_restrictions import (
    LAST_WEEK,
    describe_weeks,
    month_last_week,
    parse_limited_weeks,
    week_allowed,
    week_matches,
    week_of_month,
)


class WeekRestrictionTests(unittest.TestCase):
    def test_fixed_week_ranges(self):
        self.assertEqual(parse_limited_weeks("限定第1、3週"), ({1, 3}, None))
        self.assertEqual(parse_limited_weeks("限定第2～4週"), ({2, 3, 4}, None))
        self.assertEqual(parse_limited_weeks("限定第2週；下午施工"), ({2}, None))
        self.assertEqual(parse_limited_weeks("限定第6週")[0], None)
        self.assertIsNotNone(parse_limited_weeks("限定第6週")[1])

    def test_four_week_and_five_week_month(self):
        self.assertEqual(month_last_week(date(2027, 2, 1)), 4)
        self.assertEqual(month_last_week(date(2027, 3, 1)), 5)
        self.assertEqual(month_last_week(date(2028, 2, 1)), 5)
        self.assertEqual(week_of_month(date(2027, 2, 28)), 4)
        self.assertEqual(week_of_month(date(2027, 3, 29)), 5)

    def test_adaptive_last_week(self):
        for note in ("限定最後一週", "每月最後一週", "只限每月最後一週"):
            self.assertEqual(parse_limited_weeks(note), ({LAST_WEEK}, None))
        job = {"weeks": {LAST_WEEK}}
        self.assertFalse(week_allowed(job, date(2027, 2, 21)))
        self.assertTrue(week_allowed(job, date(2027, 2, 22)))
        self.assertTrue(week_allowed(job, date(2027, 2, 28)))
        self.assertFalse(week_allowed(job, date(2027, 3, 28)))
        self.assertTrue(week_allowed(job, date(2027, 3, 29)))
        self.assertTrue(week_allowed(job, date(2027, 3, 31)))
        self.assertEqual(describe_weeks(job["weeks"]), "最後一週")

    def test_fixed_week_four_never_shifts_to_five(self):
        self.assertTrue(week_matches({4}, date(2027, 3, 28)))
        self.assertFalse(week_matches({4}, date(2027, 3, 29)))

    def test_fixed_week_five_does_not_fallback_in_february(self):
        self.assertFalse(week_matches({5}, date(2027, 2, 28)))
        self.assertTrue(week_matches({5}, date(2027, 3, 29)))

    def test_unrelated_historical_note_is_not_a_limit(self):
        self.assertEqual(parse_limited_weeks("上個月最後一週施作"), (None, None))
        self.assertEqual(parse_limited_weeks("上個月第2週已施工"), (None, None))


if __name__ == "__main__":
    unittest.main()

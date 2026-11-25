"""New Year holiday regression coverage."""
import unittest
from datetime import date
from holidays import holiday_name, is_nonworking_day
from week_restrictions import first_week_has_weekday, visit_week_limits


class NewYearHolidayTests(unittest.TestCase):
    def test_new_year_excluded(self):
        self.assertEqual(holiday_name(date(2027, 1, 1)), "元旦")
        self.assertTrue(is_nonworking_day(date(2027, 1, 1)))
        self.assertTrue(is_nonworking_day(date(2028, 1, 1)))
        self.assertFalse(is_nonworking_day(date(2027, 1, 4)))

    def test_first_week_only_holiday(self):
        self.assertFalse(first_week_has_weekday(date(2027, 1, 1)))
        self.assertEqual(visit_week_limits({1, 3}, 2, date(2027, 1, 1)), [{2}, {4}])

    def test_full_year(self):
        from datetime import timedelta
        start = date(2027, 1, 1)
        self.assertEqual(sum(is_nonworking_day(start + timedelta(days=i)) for i in range(365)), 121)
        self.assertTrue(is_nonworking_day(date(2027, 2, 10)))
        self.assertFalse(is_nonworking_day(date(2027, 2, 11)))

    def test_other_months(self):
        self.assertTrue(first_week_has_weekday(date(2027, 2, 1)))
        self.assertEqual(visit_week_limits({1, 3}, 2, date(2027, 2, 1)), [{1}, {3}])


if __name__ == "__main__":
    unittest.main()

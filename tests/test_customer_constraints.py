"""Regression tests for scheduling availability parsed from customer notes."""
import unittest

from customer_constraints import effective_weekdays, customer_start_options
from cross_month import annual_months_from_note, explicit_roc_months


class CustomerConstraintTests(unittest.TestCase):
    def test_explicit_weekend_only_is_not_treated_as_weekdays(self):
        self.assertEqual(effective_weekdays("週六、週日"), set())
        self.assertEqual(effective_weekdays("週六"), set())
        self.assertEqual(effective_weekdays("115/2\n115/4"), set())

    def test_weekday_closure_shorthand_is_not_calendar_week(self):
        self.assertEqual(effective_weekdays("週一、週二、週三、週四、週五",
                                            "固定W2公休"), {0, 2, 3, 4})
        self.assertEqual(effective_weekdays("週一、週二、週三、週四、週五",
                                            "固定w2、3公休"), {0, 3, 4})
        self.assertEqual(effective_weekdays("週四、週五",
                                            "只能安排五六日施工"), {4})

    def test_closed_day_service_is_allowed(self):
        self.assertEqual(effective_weekdays("週二", "W2公休施工"), {1})
        self.assertEqual(effective_weekdays("週二", "固定W2公休"), set())
        self.assertEqual(effective_weekdays("週一、週二、週三",
                                            "W2公休施工，週三不安排"), {0, 1})

    def test_exact_time_and_alternatives(self):
        starts, error = customer_start_options("15:00、15:30", "", 60)
        self.assertIsNone(error)
        self.assertEqual(starts, [900, 930])
        starts, error = customer_start_options("10:00或是10:30", "", 60)
        self.assertIsNone(error)
        self.assertEqual(starts, [600, 630])

    def test_multiple_disjoint_windows(self):
        starts, error = customer_start_options("08:00-11:00，14:00-16:00", "", 60)
        self.assertIsNone(error)
        self.assertIn(480, starts)
        self.assertIn(900, starts)
        self.assertNotIn(720, starts)

    def test_note_restriction_intersection(self):
        starts, error = customer_start_options("9:30-17:00",
                                               "施工時間:3點後，W5公休不能排", 40)
        self.assertIsNone(error)
        self.assertTrue(all(t >= 900 for t in starts))

    def test_annual_months_and_roc_months(self):
        self.assertEqual(annual_months_from_note(
            "每年2月4月6月8月10月12月安排施工"), {2, 4, 6, 8, 10, 12})
        self.assertEqual(explicit_roc_months("115/2\n115/4\n115/12", 2026),
                         {2, 4, 12})
        self.assertEqual(explicit_roc_months("115/2\n115/4", 2027), set())


if __name__ == "__main__":
    unittest.main()

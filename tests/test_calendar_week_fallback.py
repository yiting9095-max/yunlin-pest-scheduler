"""Manual calendar must accept complete week-2/4 shifts but reject mixed plans."""
import unittest
import pandas as pd

from calendar_view import validate_schedule


def schedule(first, second):
    return pd.DataFrame([
        {"日期": first, "師傅": "A", "協作師傅": "",
         "開始": "08:00", "結束": "09:00", "區域": "斗六",
         "店家": "A店", "第幾次": 1},
        {"日期": second, "師傅": "A", "協作師傅": "",
         "開始": "08:00", "結束": "09:00", "區域": "斗六",
         "店家": "A店", "第幾次": 2},
    ])


class ManualPairValidationTests(unittest.TestCase):
    def issues(self, first, second):
        limits = {
            "A店": {1, 3},
            ("A店", 1): {1, 2},
            ("A店", 2): {3, 4},
        }
        plans = {"A店": {(1, 3), (2, 4)}}
        return validate_schedule(
            schedule(first, second),
            {tech: set() for tech in "ABCD"},
            travel=15, limit=10,
            week_limits=limits, paired_week_limits=plans,
        )

    def test_original_week_one_three_accepted(self):
        self.assertEqual(self.issues("2027-01-01", "2027-01-11"), [])

    def test_shifted_week_two_four_accepted(self):
        self.assertEqual(self.issues("2027-01-04", "2027-01-18"), [])

    def test_mixed_week_one_four_rejected(self):
        self.assertTrue(any("不能只順延其中一趟" in issue
                            for issue in self.issues("2027-01-01", "2027-01-18")))

    def test_mixed_week_two_three_rejected(self):
        self.assertTrue(any("不能只順延其中一趟" in issue
                            for issue in self.issues("2027-01-04", "2027-01-11")))


if __name__ == "__main__":
    unittest.main()

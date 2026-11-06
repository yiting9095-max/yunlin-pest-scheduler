"""Regression tests: 松川精密 uses one two-person crew for the whole day."""
import unittest
from datetime import date

from songchuan_group import is_songchuan, plan_songchuan_day


class SongchuanTwoPersonTests(unittest.TestCase):
    def setUp(self):
        self.jobs = [
            {
                "name": f"松川精密據點{i}",
                "open_from": 480,
                "open_until": 600,
                "duration": 40,
                "permitted": set(range(5)),
                "earliest": 1,
                "latest": 31,
                "min_staff": 2,
                "techs": list("ABCD"),
                "visit": 1,
            }
            for i in range(7)
        ]
        self.dates = [date(2026, 12, 10), date(2026, 12, 15)]

    def test_one_pair_one_day_with_lunch(self):
        plan = plan_songchuan_day(self.jobs, self.dates, {})
        self.assertEqual(len(plan), 7)
        self.assertEqual(len({day for _, day, _, _, _ in plan}), 1)
        self.assertEqual(len({pair for _, _, pair, _, _ in plan}), 1)
        self.assertEqual(len(plan[0][2]), 2)
        self.assertEqual(plan[0][3], 480)  # 08:00
        self.assertEqual(plan[-1][4], 820)  # 13:40 with 30-minute lunch
        for previous, current in zip(plan, plan[1:]):
            self.assertGreaterEqual(current[3] - previous[4], 5)
        self.assertGreaterEqual(
            max(current[3] - previous[4] for previous, current in zip(plan, plan[1:])),
            30,
        )

    def test_never_split_into_four_technicians(self):
        day = self.dates[0].isoformat()
        plan = plan_songchuan_day(self.jobs, self.dates, {"A": {day}, "B": {day}})
        self.assertIsNotNone(plan)
        self.assertEqual(len({tech for _, _, pair, _, _ in plan for tech in pair}), 2)

    def test_all_or_none_if_insufficient_time_or_daily_capacity(self):
        self.assertIsNone(plan_songchuan_day(self.jobs, self.dates, {}, end_minutes=780))
        self.assertIsNone(plan_songchuan_day(self.jobs, self.dates, {}, max_jobs=6))

    def test_customer_prefix(self):
        self.assertTrue(is_songchuan("松川精密(外勞餐廳)"))
        self.assertFalse(is_songchuan("其他客戶"))


if __name__ == "__main__":
    unittest.main()

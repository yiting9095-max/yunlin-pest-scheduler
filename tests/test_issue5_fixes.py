"""Regression tests for Issue #5 fixes (synthetic data only)."""
import unittest
from datetime import date, timedelta

import pandas as pd

from calendar_view import validate_schedule
from customer_constraints import customer_start_options
from schedule_guard import overwrite_decision
from schedule_repair import rescue_pending
from week_restrictions import (
    default_twice_monthly_weeks,
    first_week_has_schedulable_day,
    first_week_has_weekday,
    month_schedulable_dates,
    shifted_visit_week_limits,
    visit_week_limits,
)


class WeekPairTests(unittest.TestCase):
    def test_holiday_friday_first_week_has_no_schedulable_day(self):
        # 2027-01-01 is a Friday but a blocked holiday, so week 1
        # (Jan 1-3) contains a weekday yet no schedulable date.
        month = date(2027, 1, 1)
        self.assertTrue(first_week_has_weekday(month))
        self.assertFalse(first_week_has_schedulable_day(month))
        self.assertNotIn(date(2027, 1, 1), month_schedulable_dates(month))
        self.assertEqual(month_schedulable_dates(month)[0], date(2027, 1, 4))

    def test_default_pair_decided_up_front_as_second_fourth(self):
        month = date(2027, 1, 1)
        self.assertEqual(default_twice_monthly_weeks(month), {2, 4})
        self.assertEqual(
            visit_week_limits({1, 3}, 2, month, explicit=False),
            [{2}, {4}])
        # A normal month keeps the 1/3 default.
        self.assertEqual(default_twice_monthly_weeks(date(2027, 3, 1)),
                         {1, 3})

    def test_explicit_limit_never_shifts(self):
        month = date(2027, 1, 1)
        self.assertEqual(
            visit_week_limits({1, 3}, 2, month, explicit=True),
            [{1}, {3}])
        self.assertIsNone(
            shifted_visit_week_limits({1, 3}, 2, month, explicit=True))
        # Explicit single-week limit also stays put.
        self.assertEqual(
            visit_week_limits({1}, 1, month, explicit=True), [{1}])

    def test_default_fallback_still_available_when_week_one_schedulable(self):
        month = date(2027, 3, 1)  # Mar 1, 2027 is a Monday.
        self.assertEqual(
            shifted_visit_week_limits({1, 3}, 2, month, explicit=False),
            [{2}, {4}])


class OverwriteGuardTests(unittest.TestCase):
    def test_first_save_and_better_result_allowed(self):
        self.assertTrue(overwrite_decision(0, 60)[0])
        self.assertTrue(overwrite_decision(100, 100)[0])
        self.assertTrue(overwrite_decision(418, 410)[0])

    def test_materially_worse_result_blocked(self):
        allowed, reason = overwrite_decision(418, 313)
        self.assertFalse(allowed)
        self.assertIn("418", reason)
        self.assertIn("313", reason)
        self.assertFalse(overwrite_decision(100, 60)[0])


class TimeParsingTests(unittest.TestCase):
    def test_invalid_minutes_and_hour_rejected(self):
        for value in ("9:99", "24:00", "25:30", "08:00-9:99"):
            starts, error = customer_start_options(value, "", 40)
            self.assertEqual(starts, [], value)
            self.assertEqual(error, "施工時間格式無效", value)

    def test_valid_times_still_parse(self):
        starts, error = customer_start_options("09:30", "", 40)
        self.assertIsNone(error)
        self.assertEqual(starts, [570])


def _job(name, visit, order):
    return {
        "name": name, "visit": visit, "order": order, "area": "斗六",
        "duration": 40, "earliest": 1, "latest": 31, "weeks": {3},
        "permitted": {0, 1, 2, 3, 4}, "techs": ["A"], "min_staff": 1,
        "pref": 480, "start_options": [480],
        "open_from": 480, "open_until": 1140,
    }


def _rescue_fixture(with_same_shop_other_tech):
    month = date(2027, 1, 1)
    dates = [month + timedelta(days=i) for i in range(31)
             if (month + timedelta(days=i)).weekday() < 5
             and (month + timedelta(days=i)) != date(2027, 1, 1)]
    occupied = {(day, tech): [] for day in dates for tech in "ABCD"}
    scheduled = []
    day = date(2027, 1, 11)  # Monday, week 3.
    blocker = _job("合成乙店", 1, 2)
    blocker_row = {"日期": day.isoformat(), "師傅": "A", "開始": "08:00",
                   "結束": "08:40", "區域": "斗六", "店家": "合成乙店",
                   "第幾次": 1}
    occupied[(day, "A")].append(
        {"begin": 480, "finish": 520, "area": "斗六", "job": blocker,
         "schedule_row": blocker_row})
    scheduled.append(blocker_row)
    if with_same_shop_other_tech:
        other = _job("合成甲店", 2, 1)
        other["techs"] = ["B"]
        other_row = {"日期": day.isoformat(), "師傅": "B", "開始": "10:00",
                     "結束": "10:40", "區域": "斗六", "店家": "合成甲店",
                     "第幾次": 2}
        occupied[(day, "B")].append(
            {"begin": 600, "finish": 640, "area": "斗六", "job": other,
             "schedule_row": other_row})
        scheduled.append(other_row)
    pending = _job("合成甲店", 1, 1)
    return dates, occupied, scheduled, pending


def _lunch_possible(intervals):
    busy = sorted(intervals)
    cursor = 660
    for begin, finish in busy:
        if finish <= 660 or begin >= 870:
            continue
        if max(660, begin) - cursor >= 30:
            return True
        cursor = max(cursor, min(finish, 870))
    return 870 - cursor >= 30


class RescueSameDayTests(unittest.TestCase):
    def _run(self, with_same_shop_other_tech):
        dates, occupied, scheduled, pending = _rescue_fixture(
            with_same_shop_other_tech)
        remaining = rescue_pending(
            [pending], occupied, scheduled, dates, {}, 15, 10,
            lambda a, b: 0, _lunch_possible, end_minutes=1140)
        return remaining, scheduled

    def test_rescue_places_when_no_same_shop_that_day(self):
        remaining, scheduled = self._run(False)
        self.assertEqual(remaining, [])
        self.assertTrue(any(
            row["店家"] == "合成甲店" and row["日期"] == "2027-01-11"
            for row in scheduled))

    def test_rescue_blocked_by_same_shop_other_technician(self):
        remaining, scheduled = self._run(True)
        self.assertEqual(len(remaining), 1)
        same_day = [row for row in scheduled
                    if row["店家"] == "合成甲店"
                    and row["日期"] == "2027-01-11"]
        self.assertEqual(len(same_day), 1)  # only the pre-existing visit


class ValidateDuplicateTests(unittest.TestCase):
    def test_duplicate_shop_visit_flagged(self):
        rows = [
            {"日期": "2027-01-11", "師傅": "A", "協作師傅": "",
             "開始": "08:00", "結束": "08:40", "區域": "斗六",
             "店家": "合成甲店", "第幾次": 1},
            {"日期": "2027-01-12", "師傅": "B", "協作師傅": "",
             "開始": "08:00", "結束": "08:40", "區域": "斗六",
             "店家": "合成甲店", "第幾次": 1},
        ]
        issues = validate_schedule(pd.DataFrame(rows), {}, 15, 10, 1140)
        self.assertTrue(any("重複排班" in issue for issue in issues))

    def test_distinct_visits_not_flagged_as_duplicate(self):
        rows = [
            {"日期": "2027-01-11", "師傅": "A", "協作師傅": "",
             "開始": "08:00", "結束": "08:40", "區域": "斗六",
             "店家": "合成甲店", "第幾次": 1},
            {"日期": "2027-01-25", "師傅": "B", "協作師傅": "",
             "開始": "08:00", "結束": "08:40", "區域": "斗六",
             "店家": "合成甲店", "第幾次": 2},
        ]
        issues = validate_schedule(pd.DataFrame(rows), {}, 15, 10, 1140)
        self.assertFalse(any("重複排班" in issue for issue in issues))


if __name__ == "__main__":
    unittest.main()

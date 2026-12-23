"""Tests for transactional week-1/3 -> week-2/4 pair scheduling."""
import unittest
from datetime import date, timedelta

from schedule_fallback import shift_unplaced_pairs
from week_restrictions import week_of_month


def make_job(name, visit, week, order=0, blocked=(), techs=("A",)):
    return {
        "name": name, "visit": visit, "weeks": {week}, "order": order,
        "blocked": set(blocked), "techs": techs,
    }


def fixture():
    # Mar 1, 2027 is Monday: week 1 is schedulable, so the default 1/3
    # plan applies and the 2/4 paired fallback is available.
    month = date(2027, 3, 1)
    dates = [month + timedelta(days=i) for i in range(31)]
    occupied = {(day, tech): [] for day in dates for tech in "ABCD"}
    scheduled = []

    def place_job(job):
        for day in dates:
            if day.weekday() >= 5 or week_of_month(day) not in job["weeks"]:
                continue
            if week_of_month(day) in job["blocked"]:
                continue
            if any(row["店家"] == job["name"] and row["日期"] == day.isoformat()
                   for row in scheduled):
                continue
            if any(occupied[(day, tech)] for tech in job["techs"]):
                continue
            row = {"店家": job["name"], "第幾次": job["visit"],
                   "日期": day.isoformat(), "師傅": job["techs"][0]}
            for tech in job["techs"]:
                occupied[(day, tech)].append({"job": job, "schedule_row": row})
            scheduled.append(row)
            return True
        return False

    return month, occupied, scheduled, place_job


class PairFallbackTests(unittest.TestCase):
    def test_first_visit_blocked_moves_both_to_second_and_fourth(self):
        month, occupied, scheduled, place = fixture()
        first = make_job("A店", 1, 1, blocked={1})
        second = make_job("A店", 2, 3)
        self.assertTrue(place(second))
        old_second = scheduled[0]
        remaining, shifted = shift_unplaced_pairs(
            [first, second], [first], occupied, scheduled, place, month)
        self.assertEqual(remaining, [])
        self.assertEqual(shifted, ["A店"])
        self.assertEqual([week_of_month(date.fromisoformat(row["日期"]))
                          for row in sorted(scheduled, key=lambda r: r["第幾次"])],
                         [2, 4])
        self.assertNotIn(old_second, scheduled)
        self.assertEqual(first["weeks"], {2})
        self.assertEqual(second["weeks"], {4})

    def test_second_visit_blocked_moves_both_as_a_pair(self):
        month, occupied, scheduled, place = fixture()
        first = make_job("A店", 1, 1)
        second = make_job("A店", 2, 3, blocked={3})
        self.assertTrue(place(first))
        remaining, shifted = shift_unplaced_pairs(
            [first, second], [second], occupied, scheduled, place, month)
        self.assertEqual(remaining, [])
        self.assertEqual(shifted, ["A店"])
        self.assertEqual({row["第幾次"]: week_of_month(date.fromisoformat(row["日期"]))
                          for row in scheduled}, {1: 2, 2: 4})

    def test_failed_second_replacement_restores_original_bookings(self):
        month, occupied, scheduled, place = fixture()
        first = make_job("A店", 1, 1, blocked={1})
        second = make_job("A店", 2, 3, blocked={4})
        self.assertTrue(place(second))
        original_row = scheduled[0]
        original_appointments = {
            key: appointments[:] for key, appointments in occupied.items()
        }
        remaining, shifted = shift_unplaced_pairs(
            [first, second], [first], occupied, scheduled, place, month)
        self.assertEqual(shifted, [])
        self.assertEqual(remaining, [first])
        self.assertEqual(len(scheduled), 1)
        self.assertIs(scheduled[0], original_row)
        self.assertEqual(first["weeks"], {1})
        self.assertEqual(second["weeks"], {3})
        for key, appointments in original_appointments.items():
            self.assertEqual(occupied[key], appointments)

    def test_two_technicians_have_no_ghost_reservations(self):
        month, occupied, scheduled, place = fixture()
        first = make_job("雙人店", 1, 1, blocked={1}, techs=("A", "B"))
        second = make_job("雙人店", 2, 3, techs=("A", "B"))
        self.assertTrue(place(second))
        remaining, shifted = shift_unplaced_pairs(
            [first, second], [first], occupied, scheduled, place, month)
        self.assertFalse(remaining)
        self.assertEqual(shifted, ["雙人店"])
        for (day, tech), appointments in occupied.items():
            if any(item["job"]["name"] == "雙人店" for item in appointments):
                self.assertIn(week_of_month(day), (2, 4))
        self.assertEqual(sum(len(a) for a in occupied.values()), 4)

    def test_complete_original_pair_is_not_moved(self):
        month, occupied, scheduled, place = fixture()
        first = make_job("A店", 1, 1)
        second = make_job("A店", 2, 3)
        self.assertTrue(place(first))
        self.assertTrue(place(second))
        before = scheduled[:]
        remaining, shifted = shift_unplaced_pairs(
            [first, second], [], occupied, scheduled, place, month)
        self.assertEqual(remaining, [])
        self.assertEqual(shifted, [])
        self.assertEqual(scheduled, before)
        self.assertEqual(first["weeks"], {1})
        self.assertEqual(second["weeks"], {3})

    def test_other_week_patterns_do_not_shift(self):
        month, occupied, scheduled, place = fixture()
        first = make_job("B店", 1, 1, blocked={1})
        second = make_job("B店", 2, 2)
        remaining, shifted = shift_unplaced_pairs(
            [first, second], [first, second], occupied, scheduled, place, month)
        self.assertEqual(remaining, [first, second])
        self.assertEqual(shifted, [])


if __name__ == "__main__":
    unittest.main()

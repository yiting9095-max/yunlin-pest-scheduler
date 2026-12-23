"""Synthetic regression tests for Issue #5. No live API calls."""
import unittest
from datetime import date
from unittest.mock import patch
import pandas as pd
import schedule_store as store
from week_restrictions import preferred_pair_weeks, visit_week_limits, visit_spacing_ok

class WeekTests(unittest.TestCase):
    def test_real_workdays_choose_soft_pair(self):
        m = date(2027,1,1)
        dates = [date(2027,1,i) for i in range(4,30) if date(2027,1,i).weekday()<5]
        self.assertEqual(preferred_pair_weeks(m,dates),(2,4))
        self.assertEqual(preferred_pair_weeks(m,[date(2027,1,11),date(2027,1,25)]),(3,5))
    def test_explicit_week_never_shifts(self):
        self.assertEqual(visit_week_limits({1,3},2,date(2027,5,1),explicit=True),[{1},{3}])
    def test_flexible_gap_and_order(self):
        first={"name":"Synthetic client","visit":1,"min_gap":10}
        second={"name":"Synthetic client","visit":2,"min_gap":10}
        occupied={(date(2027,1,11),"A"):[{"job":first}]}
        self.assertFalse(visit_spacing_ok(second,date(2027,1,20),occupied))
        self.assertTrue(visit_spacing_ok(second,date(2027,1,21),occupied))
        self.assertFalse(visit_spacing_ok(second,date(2027,1,10),occupied))
        self.assertFalse(visit_spacing_ok(second,date(2027,1,11),occupied))

class PreviewTests(unittest.TestCase):
    def test_stale_preview_never_writes(self):
        old={"scheduled":[],"pending":[],"updated_at":"old"}
        new={"scheduled":[{"synthetic":1}],"pending":[],"updated_at":"new"}
        with patch.object(store,"load_month",return_value=new),patch.object(store,"api") as api:
            with self.assertRaises(RuntimeError):
                store.save_confirmed_preview("2027-01",pd.DataFrame(),pd.DataFrame(),old)
            api.assert_not_called()
    def test_concurrent_update_rejected(self):
        old={"scheduled":[],"pending":[],"updated_at":"2026-12-23T00:00:00+00:00"}
        with patch.object(store,"load_month",return_value=old),patch.object(store,"api",return_value=[]) as api:
            with self.assertRaises(RuntimeError):
                store.save_confirmed_preview("2027-01",pd.DataFrame(),pd.DataFrame(),old)
            self.assertEqual(api.call_args.args[0],"PATCH")
            self.assertIn("updated_at=eq.",api.call_args.args[1])
    def test_new_month_conflict_is_not_overwritten(self):
        with patch.object(store,"load_month",return_value=None),patch.object(store,"api",return_value=[]) as api:
            with self.assertRaises(RuntimeError):
                store.save_confirmed_preview("2027-01",pd.DataFrame(),pd.DataFrame(),None)
            self.assertIn("ignore-duplicates",api.call_args.args[3])
    def test_confirmed_preview_saves_only_selected_month(self):
        old={"scheduled":[],"pending":[],"updated_at":"2026-12-23T00:00:00+00:00"}
        with patch.object(store,"load_month",return_value=old),patch.object(store,"api",return_value=[{"month":"2027-01"}]) as api:
            store.save_confirmed_preview("2027-01",pd.DataFrame([{"店家":"Synthetic"}]),pd.DataFrame(),old)
            self.assertIn("month=eq.2027-01",api.call_args.args[1])
            self.assertEqual(api.call_args.args[2]["scheduled"],[{"店家":"Synthetic"}])

if __name__ == "__main__":
    unittest.main()

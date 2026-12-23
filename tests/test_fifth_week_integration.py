"""Run real allocator functions with synthetic input without starting UI or DB."""
import ast
import types
import sys
import unittest
from pathlib import Path
from datetime import date
import pandas as pd
from week_restrictions import month_schedulable_dates, fifth_week_pairs

# Do not execute app.py top-level UI or data access. Extract only its
# allocator functions and the local imports that they require.
def allocator():
    tree = ast.parse((Path(__file__).resolve().parents[1] / "app.py").read_text())
    modules = {"datetime", "calendar", "itertools", "schedule_repair",
               "schedule_fallback", "team_rules", "customer_constraints",
               "route_preferences", "cross_month", "songchuan_group", "week_restrictions"}
    functions = {"minutes", "time_bounds", "normalized_frequency", "cycle_months",
                 "parse_date", "elapsed_months", "frequency", "address_route_key",
                 "same_site_gap", "address_route_score", "allocate", "_allocate_once"}
    body = [n for n in tree.body if
            (isinstance(n, ast.ImportFrom) and n.module in modules) or
            (isinstance(n, ast.FunctionDef) and n.name in functions)]
    ns = {"pd": pd, "st": types.SimpleNamespace(
        success=lambda *a: None, info=lambda *a: None, warning=lambda *a: None)}
    exec(compile(ast.Module(body=body, type_ignores=[]), "app_allocator", "exec"), ns)
    return ns["allocate"]

class FifthWeekIntegration(unittest.TestCase):
    def setUp(self):
        self.month = date(2027, 1, 1)
        self.dates = month_schedulable_dates(self.month)
        self.allocate = allocator()

    def run_case(self, note="", free=(5,26), staff=1):
        frame = pd.DataFrame([{"客戶／案場":"合成測試A","區域":"斗六",
            "施工頻率":"每月兩次","預估工時(分鐘)":30,
            "可施工星期":"週二","指定防治師":"A",
            "建議施工時間":"09:00","特殊限制／備註":note,
            "最低派工人數":staff}])
        off = {t:{d.isoformat() for d in self.dates if d.day not in free}
               for t in "ABCD"}
        return self.allocate(frame,self.month,15,5,off,1020)

    def test_actual_allocator_uses_jan_26(self):
        scheduled,pending=self.run_case()
        self.assertTrue(pending.empty)
        self.assertEqual(scheduled["日期"].tolist(),["2027-01-05","2027-01-26"])
        self.assertEqual(scheduled["開始"].tolist(),["09:00","09:00"])
        self.assertEqual(scheduled["師傅"].tolist(),["A","A"])

    def test_explicit_restriction_is_not_bypassed(self):
        scheduled,pending=self.run_case(note="限定第2、4週")
        self.assertEqual(scheduled["日期"].tolist(),["2027-01-05"])
        self.assertEqual(len(pending),1)

    def test_leave_and_weekday_preserved(self):
        scheduled,pending=self.run_case(free=(5,27))
        self.assertEqual(scheduled["日期"].tolist(),["2027-01-05"])
        self.assertEqual(len(pending),1)

    def test_two_staff_reservation(self):
        scheduled,pending=self.run_case(staff=2)
        self.assertTrue(pending.empty)
        self.assertEqual(scheduled["日期"].tolist(),["2027-01-05","2027-01-26"])
        self.assertTrue(all(scheduled["協作師傅"].isin(["B","C","D"])))

    def test_manual_validate_new_pair(self):
        # calendar_view only needs streamlit for rendering, which is never called.
        if "streamlit" not in sys.modules:
            sys.modules["streamlit"] = types.ModuleType("streamlit")
        from calendar_view import validate_schedule
        schedule,_=self.run_case()
        name="合成測試A"
        plans={(2,4),*fifth_week_pairs(self.month)}
        limits={(name,i):{p[i-1] for p in plans} for i in (1,2)}
        self.assertEqual(validate_schedule(schedule,{},15,5,1020,limits,{name:plans}),[])
        # An invalid 4/5 pairing cannot pass manual validation.
        schedule.loc[0,"日期"]="2027-01-19"
        self.assertTrue(validate_schedule(schedule,{},15,5,1020,limits,{name:plans}))

if __name__=="__main__":
    unittest.main()

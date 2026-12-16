import copy
import unittest
from contextlib import ExitStack
from datetime import date
from unittest.mock import patch

from streamlit.testing.v1 import AppTest
import schedule_store
import month_wall_calendar


def visit(name, day="2027-02-10", tech="A", start="09:00", end="09:40", number=1):
    return dict(zip(["店家", "日期", "師傅", "開始", "結束", "第幾次", "協作師傅", "區域"],
                    [name, day, tech, start, end, number, "", "斗六"]))


class QuickEditTest(unittest.TestCase):
    def setUp(self):
        self.db = {"2027-02": {"scheduled": [
            visit("測試店甲"), visit("測試店甲", "2027-02-24", number=2),
            visit("另一家", tech="B")
        ], "pending": [{"店家": "測試待排", "第幾次": 1}]},
                   "2027-01": {"scheduled": [visit("測試店甲", "2027-01-13")], "pending": []}}
        self.before = copy.deepcopy(self.db)
        self.writes = []
        self.calendar_runs = []
        def write(month, scheduled, pending):
            self.writes.append(month)
            self.db[month] = {"scheduled": scheduled.fillna("").to_dict("records"),
                              "pending": pending.to_dict("records")}
        real_calendar = month_wall_calendar.build_month_wall_calendar
        def calendar(month, scheduled, n):
            self.calendar_runs.append(scheduled.copy())
            return real_calendar(month, scheduled, n)
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        overrides = dict(configured=lambda: True, list_months=lambda: [
            {"month": month} for month in self.db], load_customers=lambda: [],
            load_month=lambda month: copy.deepcopy(self.db.get(month)),
            save_month=write, api=lambda *args, **kwargs: [])
        for name, fake in overrides.items():
            self.stack.enter_context(patch.object(schedule_store, name, fake))
        self.stack.enter_context(patch.object(month_wall_calendar, "build_month_wall_calendar", calendar))
        self.app = AppTest.from_file("app.py", default_timeout=15)
        self.run_ui()
        self.app.text_input(key="shop_search").set_value("測試店甲")
        self.run_ui()
        self.choice = next(x.key for x in self.app.selectbox if x.label == "選擇要修改的趟次")
        self.assertEqual(len(self.app.selectbox(key=self.choice).options), 2)
        self.app.selectbox(key=self.choice).select(0)
        self.run_ui()

    def run_ui(self):
        self.app.run()
        self.assertFalse(self.app.exception, [x.message for x in self.app.exception])

    def button(self, label):
        return next(x for x in self.app.button if x.label == label)

    def preview(self):
        self.button("預覽修改").click()
        self.run_ui()

    def edit_start(self, value):
        next(x for x in self.app.text_input if x.label == "開始時間（HH:MM）").set_value(value)

    def test_save_one_visit_then_refresh_calendar(self):
        self.edit_start("08:50")
        next(x for x in self.app.text_area if x.label.startswith("本趟備註")).set_value("改用側門")
        self.preview()
        self.assertEqual(self.writes, [])
        self.button("確認儲存這一趟").click()
        self.run_ui()
        self.assertEqual(self.writes, ["2027-02"])
        self.assertEqual(self.db["2027-01"], self.before["2027-01"])
        self.assertEqual(self.db["2027-02"]["pending"], self.before["2027-02"]["pending"])
        rows = self.db["2027-02"]["scheduled"]
        self.assertEqual([(r["店家"],r["開始"]) for r in rows],
                         [("測試店甲","08:50"),("另一家","09:00"),("測試店甲","09:00")])
        self.assertEqual(rows[0]["本趟備註"], "改用側門")
        self.assertEqual(rows[2]["本趟備註"], "")
        self.assertTrue(any("已儲存「測試店甲」" in x.value for x in self.app.success))
        self.assertEqual(self.calendar_runs[-1].iloc[0]["開始"], "08:50")

    def test_conflicting_staff_is_rejected(self):
        next(x for x in self.app.selectbox if x.label == "主責師傅").select("B")
        self.preview()
        self.button("確認儲存這一趟").click()
        self.run_ui()
        self.assertFalse(self.writes)
        self.assertTrue(any("新" in x.value and "衝突" in x.value for x in self.app.error))

    def test_stale_session_is_rejected(self):
        self.edit_start("08:50")
        self.preview()
        self.db["2027-02"]["scheduled"][2]["本趟備註"] = "別人剛存"
        self.button("確認儲存這一趟").click()
        self.run_ui()
        self.assertFalse(self.writes)
        self.assertTrue(any("正式班表已變更" in x.value for x in self.app.error))

    def test_invalid_time_never_reaches_confirmation(self):
        self.edit_start("25:00")
        self.preview()
        self.assertFalse(self.writes)
        self.assertTrue(any("HH:MM" in x.value for x in self.app.error))

    def test_discard_preview(self):
        self.edit_start("08:50")
        self.preview()
        self.button("返回修改").click()
        self.run_ui()
        self.assertFalse(self.writes)
        self.button("預覽修改")
        self.assertEqual(next(x for x in self.app.text_input if x.label == "開始時間（HH:MM）").value, "08:50")


if __name__ == "__main__":
    unittest.main()

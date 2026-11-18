"""AI scheduling advisor must remain read-only and ground its suggestions in data."""
import unittest
from datetime import date

import pandas as pd

from schedule_ai_advisor import build_advice_context, request_schedule_advice


class ScheduleAIAdvisorTests(unittest.TestCase):
    def setUp(self):
        self.jobs = pd.DataFrame([
            {"日期": "2026-12-10", "開始": "08:00", "結束": "08:40",
             "店家": "甲公司", "區域": "斗六", "師傅": "A", "協作師傅": "C",
             "第幾次": 1, "地址": "不可傳送的地址", "電話": "0912345678"},
            {"日期": "2026-12-10", "開始": "09:00", "結束": "09:40",
             "店家": "乙公司", "區域": "虎尾", "師傅": "B", "協作師傅": "",
             "第幾次": 1},
            {"日期": "2026-12-11", "開始": "10:00", "結束": "10:40",
             "店家": "丙公司", "區域": "斗南", "師傅": "D", "協作師傅": "",
             "第幾次": 1},
        ])
        self.customers = [
            {"customer_key": "甲公司", "details": {
                "客戶／案場": "甲公司", "施工頻率": "每月一次",
                "可施工星期": "週四、週五", "建議施工時間": "08:00-10:00",
                "最低派工人數": 2, "特殊限制／備註": "先聯絡0912345678",
                "地址": "不可傳送的地址",
            }},
        ]

    def test_context_contains_both_collaborating_staff_and_workloads(self):
        before = self.jobs.copy(deep=True)
        context = build_advice_context(
            "2026-12", self.jobs, pd.DataFrame(), self.customers,
            date(2026, 12, 10), technician="C",
            leave={"A": {"2026-12-10"}},
            question="甲公司臨時改期",
        )
        self.assertEqual(context["本月已排總趟數"], 3)
        self.assertEqual(context["每日各師傅已排趟數"]["2026-12-10"]["A"], 1)
        self.assertEqual(context["每日各師傅已排趟數"]["2026-12-10"]["C"], 1)
        self.assertEqual(context["每日各師傅已排趟數"]["2026-12-10"]["B"], 1)
        self.assertEqual(context["施工規則"]["休假日期"]["A"], ["2026-12-10"])
        self.assertEqual(context["相關客戶施工限制"][0]["店家"], "甲公司")
        self.assertTrue(any("虎尾＋土庫" in x["建議路線"]
                            for x in context["區域路線優先搭配"]))
        self.assertIn("湖山水庫", context["待補門牌／核對車程地點"])
        self.assertNotIn("0912345678", str(context))
        self.assertNotIn("不可傳送的地址", str(context))
        self.assertNotIn("_day", str(context))
        pd.testing.assert_frame_equal(self.jobs, before)

    def test_invalid_date_and_technician(self):
        with self.assertRaises(ValueError):
            build_advice_context("2026-12", self.jobs, None, [], "2027-01-01")
        with self.assertRaises(ValueError):
            build_advice_context("2026-12", self.jobs, None, [],
                                 "2026-12-10", technician="E")

    def test_no_api_key_never_makes_request(self):
        with self.assertRaisesRegex(ValueError, "OPENAI_API_KEY"):
            request_schedule_advice("", {}, "A 師傅臨時請假")

    def test_empty_schedule_is_supported(self):
        context = build_advice_context(
            "2026-12", pd.DataFrame(), pd.DataFrame(), [],
            "2026-12-10",
        )
        self.assertEqual(context["本月已排總趟數"], 0)
        self.assertEqual(context["相關班表明細"], [])
        self.assertEqual(context["每日各師傅已排趟數"]["2026-12-10"]["A"], 0)


if __name__ == "__main__":
    unittest.main()

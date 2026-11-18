"""Regression tests for the combined printable monthly wall calendar."""
import re
import unittest

import pandas as pd

from month_wall_calendar import build_month_wall_calendar, calendar_filename


class MonthWallCalendarTests(unittest.TestCase):
    def test_combined_four_technicians_and_escaped_names(self):
        data = pd.DataFrame([
            {"日期": "2026-12-10", "開始": "08:00", "結束": "08:40",
             "店家": "甲&乙", "師傅": "A", "協作師傅": "C", "區域": "斗六"},
            {"日期": "2026-12-10", "開始": "09:00", "結束": "09:40",
             "店家": "<咖啡店>", "師傅": "B", "協作師傅": "", "區域": "虎尾"},
            {"日期": "2026-12-11", "開始": "10:00", "結束": "10:40",
             "店家": "早餐店", "師傅": "D", "協作師傅": "", "區域": "斗南"},
        ])
        html = build_month_wall_calendar("2026-12", data, 3)
        self.assertIn("甲&amp;乙", html)
        self.assertIn("&lt;咖啡店&gt;", html)
        self.assertIn("A＋C", html)
        self.assertIn("B 師傅", html)
        self.assertIn("D 師傅", html)
        self.assertIn("待排／待確認 3 項", html)
        self.assertIn("@page { size: A3 landscape", html)
        self.assertEqual(html.count('class="week-head'), 7)
        self.assertEqual(html.count('class="day-number') + html.count('class="day outside"'), 35)

    def test_month_with_six_calendar_rows(self):
        html = build_month_wall_calendar("2027-08", pd.DataFrame())
        self.assertIn("--week-rows:5", html)
        self.assertEqual(html.count('class="day-number') + html.count('class="day outside"'), 35)
        self.assertEqual(calendar_filename("2027-08"),
                         "耘箖環衛_2027-08_全體師傅_每人一列_整月排班月曆.html")
        self.assertEqual(calendar_filename("2027-08", "C"),
                         "耘箖環衛_2027-08_C師傅_整月排班月曆.html")

    def test_each_technician_sees_only_their_jobs_including_collaboration(self):
        data = pd.DataFrame([
            {"日期": "2026-12-10", "開始": "08:00", "結束": "08:40",
             "店家": "A單人", "師傅": "A", "協作師傅": ""},
            {"日期": "2026-12-10", "開始": "09:00", "結束": "09:40",
             "店家": "B主C協作", "師傅": "B", "協作師傅": "C"},
            {"日期": "2026-12-11", "開始": "10:00", "結束": "10:40",
             "店家": "A主D協作", "師傅": "A", "協作師傅": "D"},
        ])
        a = build_month_wall_calendar("2026-12", data, technician="A")
        self.assertIn("A單人", a)
        self.assertIn("A主D協作", a)
        self.assertNotIn("B主C協作", a)
        self.assertIn("已排 2 趟", a)
        self.assertIn("A 師傅月曆", a)

        c = build_month_wall_calendar("2026-12", data, technician="C")
        self.assertIn("B主C協作", c)
        self.assertNotIn("A單人", c)
        self.assertNotIn("A主D協作", c)
        self.assertIn("已排 1 趟", c)

        d = build_month_wall_calendar("2026-12", data, technician="D")
        self.assertIn("A主D協作", d)
        self.assertNotIn("B主C協作", d)

        full = build_month_wall_calendar("2026-12", data, technician="全部")
        self.assertIn("已排 3 趟", full)
        self.assertIn("A單人", full)
        self.assertIn("B主C協作", full)

    def test_every_week_has_four_staff_rows_and_jobs_in_correct_cells(self):
        data = pd.DataFrame([
            {"日期": "2026-12-10", "開始": "08:00", "結束": "08:40",
             "店家": "A單人", "師傅": "A", "協作師傅": ""},
            {"日期": "2026-12-10", "開始": "09:00", "結束": "09:40",
             "店家": "B主C協作", "師傅": "B", "協作師傅": "C"},
            {"日期": "2026-12-11", "開始": "10:00", "結束": "10:40",
             "店家": "D單人", "師傅": "D", "協作師傅": ""},
        ])
        html = build_month_wall_calendar("2026-12", data)
        self.assertIn("全體師傅｜每人一列", html)
        self.assertEqual(html.count('class="tech-label"'), 5 * 4)
        self.assertEqual(html.count('class="week-head'), 8)
        self.assertEqual(
            re.findall(r'data-day="2026-12-10" data-tech="([ABCD])"', html),
            ["A", "B", "C", "D"],
        )
        def cell(day, tech):
            pattern = (r'data-day="' + day + r'" data-tech="' + tech
                       + r'">(.*?)</div></div>')
            found = re.search(pattern, html, re.S)
            self.assertIsNotNone(found)
            return found.group(1)
        self.assertIn("A單人", cell("2026-12-10", "A"))
        self.assertNotIn("B主C協作", cell("2026-12-10", "A"))
        self.assertIn("B主C協作", cell("2026-12-10", "B"))
        self.assertIn("B主C協作", cell("2026-12-10", "C"))
        self.assertIn("D單人", cell("2026-12-11", "D"))
        self.assertIn("已排 3 趟", html)  # Collaborative visit counts once.

    def test_invalid_technician_is_rejected(self):
        with self.assertRaises(ValueError):
            build_month_wall_calendar("2026-12", pd.DataFrame(), technician="X")

    def test_empty_schedule_and_no_mutation(self):
        html = build_month_wall_calendar("2026-11", pd.DataFrame())
        self.assertIn("已排 0 趟", html)
        self.assertIn("星期日", html)


if __name__ == "__main__":
    unittest.main()

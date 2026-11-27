import unittest
from datetime import date
from company_holidays import workdays, is_workday
import pandas as pd
from calendar_view import validate_schedule

class HolidayTests(unittest.TestCase):
    def test_february_2027(self):
        self.assertEqual([d.day for d in workdays(date(2027,2,1))],
                         [1,2,3,11,12,15,16,17,18,19,22,23,24,25,26])
    def test_annual_calendar(self):
        for y, expected in [(2026,120),(2027,121)]:
            self.assertEqual((366 if y%4==0 else 365)-sum(len(workdays(date(y,m,1))) for m in range(1,13)),expected)
    def test_unknown_year_fails_closed(self):
        with self.assertRaises(ValueError):
            workdays(date(2028,1,1))
    def test_manual_holiday_rejected(self):
        frame = pd.DataFrame([{"日期":"2027-02-09","師傅":"A","協作師傅":"","開始":"08:00","結束":"09:00","區域":"民雄","店家":"測試","第幾次":1}])
        self.assertTrue(any("國定假日" in s for s in validate_schedule(frame, {}, 30, 6)))

"""Company scheduling exclusions based on DGPA 2026/2027 calendars.
https://www.dgpa.gov.tw/information?pid=12574&uid=82
https://www.dgpa.gov.tw/information?pid=12983&uid=82
Future years require explicit calendar updates before automatic scheduling.
"""
from datetime import date
from calendar import monthrange

HOLIDAYS = {
    2026: {"01-01", "02-16", "02-17", "02-18", "02-19", "02-20",
           "02-27", "04-03", "04-06", "05-01", "06-19", "09-25",
           "09-28", "10-09", "10-26", "12-25"},
    2027: {"01-01", "02-04", "02-05", "02-08", "02-09", "02-10",
           "03-01", "04-05", "04-06", "04-30", "06-09", "09-15",
           "09-28", "10-11", "10-25", "12-24", "12-31"},
}

def is_workday(day):
    return (day.year in HOLIDAYS and day.weekday() < 5
            and day.strftime("%m-%d") not in HOLIDAYS[day.year])

def workdays(month):
    if month.year not in HOLIDAYS:
        raise ValueError("該年度國定假日尚未核對，不可自動排班")
    return [date(month.year, month.month, d)
            for d in range(1, monthrange(month.year, month.month)[1] + 1)
            if is_workday(date(month.year, month.month, d))]

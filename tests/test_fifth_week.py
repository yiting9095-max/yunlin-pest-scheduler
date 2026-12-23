"""Synthetic regression tests for fifth-week recovery."""
import unittest
from datetime import date
from week_restrictions import month_schedulable_dates, week_of_month, fifth_week_pairs, week_allowed
from schedule_fallback import fill_fifth_week

MONTH = date(2027, 1, 1)

def fixture(explicit=False, first_booked=True, free=(4, 26)):
    dates = month_schedulable_dates(MONTH)
    jobs = [dict(name="Synthetic", order=0, visit=i, weeks={w},
                 earliest=1, latest=31, explicit_weeks=explicit)
            for i,w in [(1,2),(2,4)]]
    occupied = {(d,"A"): [] for d in dates}
    scheduled = []
    def place(job):
        for d in dates:
            if (d.day in free and job["earliest"] <= d.day <= job["latest"]
                    and week_allowed(job,d) and not occupied[d,"A"]):
                row={"日期":d.isoformat(),"店家":job["name"],"第幾次":job["visit"]}
                scheduled.append(row)
                occupied[d,"A"].append({"job":job,"schedule_row":row})
                return True
        return False
    if first_booked:
        assert place(jobs[0])
    remaining = jobs[1:] if first_booked else jobs[:]
    return jobs, remaining, occupied, scheduled, place, dates

class FifthWeekTests(unittest.TestCase):
    def run_case(self, **kw):
        jobs, remaining, occupied, rows, place, dates = fixture(**kw)
        before = rows[:]
        result = fill_fifth_week(jobs,remaining,occupied,rows,place,MONTH,dates)
        return result, rows, before, jobs
    def test_january_preserve_first(self):
        (pending,names),rows,before,_ = self.run_case()
        self.assertEqual(pending,[])
        self.assertEqual(names,["Synthetic"])
        self.assertIs(rows[0],before[0])
        self.assertEqual(rows[1]["日期"],"2027-01-26")
    def test_explicit_not_moved(self):
        (pending,names),rows,before,_ = self.run_case(explicit=True)
        self.assertEqual(len(pending),1)
        self.assertEqual(names,[])
        self.assertEqual(rows,before)
    def test_rollback_no_fifth_slot(self):
        (pending,names),rows,before,jobs = self.run_case(free=(4,))
        self.assertEqual(len(pending),1)
        self.assertEqual(rows,before)
        self.assertIs(rows[0],before[0])
        self.assertEqual([j["weeks"] for j in jobs],[{2},{4}])
        self.assertEqual(jobs[1]["earliest"],1)
    def test_atomic_pair(self):
        (pending,names),rows,_,_ = self.run_case(first_booked=False,free=(12,26))
        self.assertEqual(pending,[])
        self.assertEqual([r["日期"] for r in rows],["2027-01-12","2027-01-26"])
    def test_fourth_week_not_moved_to_fifth_as_pair(self):
        (pending,names),rows,_,_ = self.run_case(first_booked=False,free=(18,26))
        self.assertEqual(len(pending),2)
        self.assertEqual(rows,[])
    def test_gap_at_boundary(self):
        (pending,names),rows,_,_ = self.run_case(first_booked=False,free=(15,25))
        self.assertEqual(pending,[])
        self.assertEqual([r["日期"] for r in rows],["2027-01-15","2027-01-25"])
    def test_no_working_fifth_week(self):
        self.assertEqual(fifth_week_pairs(MONTH,[date(2027,1,4),date(2027,1,11)]),[])
    def test_actual_dates(self):
        self.assertEqual(fifth_week_pairs(MONTH),[(2,5),(3,5)])
        self.assertEqual(week_of_month(date(2027,1,26)),5)

if __name__ == "__main__":
    unittest.main()

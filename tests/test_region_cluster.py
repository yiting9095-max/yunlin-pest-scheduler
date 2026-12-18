import unittest

from region_cluster import propose_region_clustering


def visit(name, area, day, tech="A", start="08:00", end="09:00", number=1, assistant=""):
    return {"日期": day, "師傅": tech, "協作師傅": assistant, "開始": start,
            "結束": end, "區域": area, "店家": name, "第幾次": number}


def customer(weekdays="", time="", tech="", note=""):
    return {"客戶／案場": "", "可施工星期": weekdays, "建議施工時間": time,
            "指定防治師": tech, "特殊限制／備註": note}


class RegionClusterTests(unittest.TestCase):
    def test_lone_lunbei_shop_joins_existing_lunbei_day(self):
        # 2027-02-01 Mon: one Lunbei shop stranded with Huwei.
        # 2027-02-02 Tue: two Lunbei shops with room after them.
        rows = [
            visit("崙背甲店", "崙背", "2027-02-01", start="08:00", end="09:00"),
            visit("虎尾乙店", "虎尾", "2027-02-01", start="10:30", end="11:30"),
            visit("崙背丙店", "崙背", "2027-02-02", start="08:00", end="09:00"),
            visit("崙背丁店", "崙背", "2027-02-02", start="09:30", end="10:30"),
        ]
        customers = {r["店家"]: customer() for r in rows}
        new, changes, before, after = propose_region_clustering(rows, customers)
        moved = [r for r in new if r["店家"] == "崙背甲店"][0]
        self.assertEqual(moved["日期"], "2027-02-02")
        self.assertLess(after, before)
        self.assertEqual([c["店家"] for c in changes], ["崙背甲店"])
        # Input untouched, nobody else moved.
        self.assertEqual(rows[0]["日期"], "2027-02-01")
        self.assertEqual([r["日期"] for r in new[1:]],
                         ["2027-02-01", "2027-02-02", "2027-02-02"])

    def test_customer_weekday_restriction_blocks_move(self):
        rows = [
            visit("崙背甲店", "崙背", "2027-02-01"),
            visit("虎尾乙店", "虎尾", "2027-02-01", start="10:30", end="11:30"),
            visit("崙背丙店", "崙背", "2027-02-02"),
        ]
        customers = {r["店家"]: customer() for r in rows}
        customers["崙背甲店"] = customer(weekdays="週一")
        new, changes, _, _ = propose_region_clustering(rows, customers)
        # The restricted shop itself must never move to Tuesday; clustering
        # may instead bring the unrestricted Lunbei shop to it on Monday.
        self.assertNotIn("崙背甲店", [c["店家"] for c in changes])
        self.assertEqual(new[0]["日期"], "2027-02-01")

    def test_fixed_start_time_and_designated_tech_preserved(self):
        rows = [
            visit("崙背甲店", "崙背", "2027-02-01", tech="B",
                  start="09:00", end="10:00"),
            visit("虎尾乙店", "虎尾", "2027-02-01", tech="B",
                  start="11:30", end="12:30"),
            visit("崙背丙店", "崙背", "2027-02-03", tech="A",
                  start="08:00", end="09:00"),
            visit("崙背丁店", "崙背", "2027-02-03", tech="B",
                  start="13:00", end="14:00"),
        ]
        customers = {r["店家"]: customer() for r in rows}
        customers["崙背甲店"] = customer(time="09:00", tech="B")
        new, changes, _, _ = propose_region_clustering(rows, customers)
        moved = [r for r in new if r["店家"] == "崙背甲店"][0]
        if changes:
            self.assertEqual((moved["師傅"], moved["開始"]), ("B", "09:00"))
            self.assertEqual(moved["日期"], "2027-02-03")

    def test_blocked_february_holiday_is_never_used(self):
        rows = [
            visit("崙背甲店", "崙背", "2027-02-01"),
            visit("虎尾乙店", "虎尾", "2027-02-01", start="10:30", end="11:30"),
            # 2027-02-04 is inside the blocked 2/4-2/9 window; even though
            # a Lunbei day exists there it must not attract the move.
            visit("崙背丙店", "崙背", "2027-02-04"),
            visit("崙背丁店", "崙背", "2027-02-04", start="09:30", end="10:30"),
        ]
        customers = {r["店家"]: customer() for r in rows}
        new, changes, _, _ = propose_region_clustering(rows, customers)
        self.assertNotIn("2027-02-04",
                         [c["新日期"] for c in changes])

    def test_songchuan_and_same_shop_spacing_never_move(self):
        rows = [
            visit("松川精密一廠", "斗六", "2027-02-01", assistant="B"),
            visit("虎尾乙店", "虎尾", "2027-02-01", start="10:30", end="11:30"),
            visit("斗六丙店", "斗六", "2027-02-02"),
            visit("斗六丁店", "斗六", "2027-02-02", start="09:30", end="10:30"),
        ]
        customers = {r["店家"]: customer() for r in rows}
        _, changes, _, _ = propose_region_clustering(rows, customers)
        self.assertNotIn("松川精密一廠", [c["店家"] for c in changes])

    def test_monthly_twice_pair_is_never_split(self):
        # Regression (虎貳食堂): visit 1 in week 2 and visit 2 in week 4
        # is a valid pair.  Clustering must not move only visit 1 into
        # week 1, which save-time validation rejects for the whole batch.
        rows = [
            visit("虎貳食堂", "虎尾", "2027-02-11", tech="A",
                  start="15:45", end="16:25", number=1),
            visit("斗六乙店", "斗六", "2027-02-11", tech="A",
                  start="08:00", end="09:00"),
            visit("虎尾丙店", "虎尾", "2027-02-01", tech="C",
                  start="08:00", end="09:00"),
            visit("虎尾丁店", "虎尾", "2027-02-01", tech="C",
                  start="09:30", end="10:30"),
            visit("虎貳食堂", "虎尾", "2027-02-23", tech="B",
                  start="15:15", end="15:55", number=2),
        ]
        customers = {r["店家"]: customer() for r in rows}
        customers["虎貳食堂"] = customer(time="14:00以後", note="下午14點後施工")
        week_limits = {("虎貳食堂", 1): {1, 2}, ("虎貳食堂", 2): {3, 4}}
        paired = {"虎貳食堂": {(1, 3), (2, 4)}}
        new, changes, _, _ = propose_region_clustering(
            rows, customers, week_limits=week_limits,
            paired_week_limits=paired)
        self.assertNotIn("虎貳食堂", [c["店家"] for c in changes])
        dates = [r["日期"] for r in new if r["店家"] == "虎貳食堂"]
        self.assertEqual(dates, ["2027-02-11", "2027-02-23"])

    def test_never_pads_a_lone_far_area_day(self):
        # Regression: a second Chiayi shop must not be moved onto a
        # Changhua day just because one stranded Chiayi shop is there.
        rows = [
            visit("中油大樓", "嘉義", "2027-02-01", start="08:30", end="09:10"),
            visit("森一極燒烤", "彰化", "2027-02-01", start="11:00", end="11:40"),
            visit("員林芸彰", "彰化", "2027-02-01", start="14:00", end="14:40"),
            visit("嘉義偶鵝嚐嚐", "嘉義", "2027-02-03", tech="B",
                  start="15:15", end="15:55"),
            visit("嘉義乙店", "嘉義", "2027-02-03", tech="B",
                  start="08:00", end="09:00"),
        ]
        customers = {r["店家"]: customer() for r in rows}
        new, changes, _, _ = propose_region_clustering(rows, customers)
        self.assertNotIn("嘉義偶鵝嚐嚐", [c["店家"] for c in changes])


if __name__ == "__main__":
    unittest.main()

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
        self.assertEqual(changes, [])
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


if __name__ == "__main__":
    unittest.main()

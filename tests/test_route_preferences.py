"""Regression tests for conservative route clustering preferences."""
import unittest
from datetime import date

from route_preferences import (
    normalized_area, area_relation, route_pair_rank, route_fit,
    route_day_preference, fixed_route_weekday, route_guidance_rows,
    lone_far_visits,
)


class RoutePreferencesTests(unittest.TestCase):
    def test_city_and_county_names_are_not_lost(self):
        self.assertEqual(normalized_area("雲林縣北港鎮"), "北港")
        self.assertEqual(normalized_area("嘉義市"), "嘉義市")
        self.assertEqual(normalized_area("嘉義市東區"), "嘉義市")
        self.assertEqual(normalized_area("嘉義縣民雄鄉"), "民雄")
        self.assertEqual(normalized_area("台中市西屯區"), "西屯")

    def test_confirmed_preferred_pairs_have_nearby_buffer(self):
        for left, right in (
            ("虎尾", "土庫"), ("土庫", "褒忠"),
            ("斗南", "斗六"), ("斗六", "古坑"),
            ("西螺", "二崙"), ("二崙", "崙背"),
            ("元長", "北港"), ("北港", "水林"), ("北港", "新港"),
            ("四湖", "口湖"), ("台西", "東勢"),
            ("民雄", "大林"), ("太保", "朴子"),
            ("鹽水", "新營"),
        ):
            with self.subTest(pair=(left, right)):
                self.assertEqual(area_relation(left, right), 1)
                self.assertEqual(area_relation(right, left), 1)
                self.assertEqual(route_pair_rank(left, right), 1)

    def test_legacy_nearby_buffers_do_not_become_route_priorities(self):
        self.assertEqual(area_relation("虎尾", "斗南"), 1)
        self.assertEqual(route_pair_rank("虎尾", "斗南"), 4)

    def test_tentative_and_unverified_pairs_keep_conservative_buffer(self):
        for left, right in (
            ("斗南", "大埤"), ("斗六", "小東"),
            ("斗六", "斗南新光"), ("竹山", "信義"),
        ):
            with self.subTest(pair=(left, right)):
                self.assertEqual(route_pair_rank(left, right), 2)
                self.assertEqual(area_relation(left, right), 2)
        self.assertEqual(area_relation("麥寮橋頭", "麥寮"), 2)
        self.assertEqual(area_relation("後安", "麥寮"), 2)
        self.assertEqual(area_relation("湖山水庫", "古坑"), 2)
        self.assertEqual(area_relation("未知", ""), 2)

    def test_same_area_is_preferred(self):
        self.assertEqual(route_pair_rank("雲林縣虎尾鎮", "虎尾"), 0)
        self.assertEqual(area_relation("嘉義市", "嘉義市東區"), 0)

    def test_halfday_prefers_separate_nearby_areas(self):
        appointments = [{"area": "虎尾", "begin": 480, "finish": 540}]
        self.assertEqual(route_fit("土庫", appointments, 780, 840), (1, 0, 1))
        self.assertEqual(route_fit("土庫", appointments, 600, 660), (1, 1, 1))
        self.assertEqual(route_fit("虎尾", appointments, 600, 660), (0, 0, 0))
        self.assertEqual(route_fit("虎尾", [], 480, 540), (3, 0, 0))

    def test_lone_far_area_visit_ranks_worst(self):
        changhua_day = [{"area": "彰化", "begin": 660, "finish": 700},
                        {"area": "彰化", "begin": 840, "finish": 880}]
        self.assertEqual(route_fit("嘉義", changhua_day, 510, 550)[0], 5)
        chiayi_day = [{"area": "嘉義", "begin": 600, "finish": 640}]
        self.assertEqual(route_fit("嘉義", chiayi_day, 510, 550)[0], 0)

    def test_lone_far_visits_counts_only_isolated_far_shops(self):
        rows = [
            {"日期": "2027-02-01", "師傅": "A", "區域": "嘉義"},
            {"日期": "2027-02-01", "師傅": "A", "區域": "彰化"},
            {"日期": "2027-02-01", "師傅": "A", "區域": "彰化"},
            {"日期": "2027-02-02", "師傅": "B", "區域": "虎尾"},
            {"日期": "2027-02-02", "師傅": "B", "區域": "土庫"},
        ]
        self.assertEqual(lone_far_visits(rows), 1)

    def test_fixed_weekday_and_soft_monday_anchor(self):
        self.assertEqual(fixed_route_weekday("北港鬥牛牛排館", "北港"), 1)
        self.assertEqual(fixed_route_weekday("北港斗牛牛排館", "雲林縣北港鎮"), 1)
        self.assertIsNone(fixed_route_weekday("鬥牛牛排館", "斗六"))
        self.assertEqual(route_day_preference("彰化縣員林市", date(2026, 11, 16)), 0)
        self.assertEqual(route_day_preference("員林", date(2026, 11, 17)), 1)
        self.assertEqual(route_day_preference("虎尾", date(2026, 11, 17)), 0)

    def test_ai_guidance_covers_route_table(self):
        rows = route_guidance_rows()
        self.assertEqual(len(rows), 8)
        self.assertTrue(any("虎尾＋土庫" in x["建議路線"] for x in rows))
        self.assertTrue(any("員林" in x["安排原則"] for x in rows))


if __name__ == "__main__":
    unittest.main()

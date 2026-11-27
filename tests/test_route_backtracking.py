import unittest
from route_preferences import route_backtracks, added_backtracks


class RouteBacktrackingTests(unittest.TestCase):
    def test_county_return(self):
        jobs = [{"area": "民雄", "begin": 495},
                {"area": "斗南", "begin": 650}]
        self.assertEqual(added_backtracks("民雄", jobs, 975), (1, 1))
        self.assertEqual(added_backtracks("民雄", jobs, 555), (0, 0))

    def test_county_return_different_town(self):
        jobs = [{"area": "民雄", "begin": 495},
                {"area": "斗南", "begin": 650}]
        self.assertEqual(added_backtracks("大林", jobs, 975), (1, 0))

    def test_no_return(self):
        self.assertEqual(route_backtracks([
            {"area": "民雄", "begin": 495},
            {"area": "大林", "begin": 600},
            {"area": "斗南", "begin": 700}]), (0, 0))


if __name__ == "__main__":
    unittest.main()

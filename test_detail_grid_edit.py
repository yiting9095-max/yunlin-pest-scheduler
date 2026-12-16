from datetime import date
import json
from unittest.mock import patch
import unittest

import pandas as pd
from detail_grid_edit import prepare_detail_changes
from test_quick_visit_edit import visit, QuickEditTest as _QuickEditTest


class GridSemantics(unittest.TestCase):
    month = date(2027, 2, 1)

    def setUp(self):
        self.scheduled = pd.DataFrame([
            visit("測試店甲") | {"施工備註": "原店備註", "本趟備註": "原趟備註"},
            visit("測試店丙", tech="B"),
        ])
        self.pending = pd.DataFrame([{"店家": "測試店乙", "第幾次": 2, "原因": "原待排"}])
        self.customers = {
            "測試店乙": {"區域": "虎尾", "可施工星期": "週三",
                         "建議施工時間": "09:00-10:00", "預估工時(分鐘)": 30,
                         "特殊限制／備註": "新店備註", "施工頻率": "2/月"}
        }
        self.edit = self.scheduled.iloc[[0]].copy()
        self.edit["移至待排"] = False

    def prepare(self):
        return prepare_detail_changes(self.scheduled, self.pending, self.scheduled.iloc[[0]],
                                      self.edit, self.customers, self.month, 1140,
                                      lambda raw: 2 if raw == "2/月" else 0)

    def test_time_only_retains_original_customer_and_pending(self):
        self.edit.loc[0, "開始"] = "08:50"
        rows, pending, impact = self.prepare()
        self.assertEqual(rows.loc[0, "開始"], "08:50")
        self.assertEqual(rows.loc[0, "店家"], "測試店甲")
        self.assertEqual(rows.loc[0, "本趟備註"], "原趟備註")
        self.assertEqual(len(impact), 1)
        pd.testing.assert_frame_equal(pending, self.pending)

    def test_replacement_retains_original_in_pending_and_updates_metadata(self):
        self.edit.loc[0, "店家"] = "測試店乙"
        rows, pending, impact = self.prepare()
        self.assertEqual(rows.loc[0, ["店家", "第幾次", "區域", "施工備註", "本趟備註"]].tolist(),
                         ["測試店乙", 2, "虎尾", "新店備註", ""])
        self.assertEqual(pending["店家"].tolist(), ["測試店甲"])
        self.assertEqual(rows.loc[1, "店家"], "測試店丙")
        self.assertIn("測試店乙", impact[0]["修改後"])
        self.assertEqual(self.scheduled.loc[0, "店家"], "測試店甲")

    def test_block_unregistered_target(self):
        self.edit.loc[0, "店家"] = "不在名單"
        with self.assertRaisesRegex(ValueError, "正式客戶名單"):
            self.prepare()

    def test_block_replacement_outside_customer_window(self):
        self.edit.loc[0, ["店家","開始","結束"]] = ["測試店乙", "08:00", "08:40"]
        with self.assertRaisesRegex(ValueError, "不符合客戶施工時段"):
            self.prepare()

    def test_bad_time_is_rejected(self):
        self.edit.loc[0, "開始"] = "25:00"
        with self.assertRaisesRegex(ValueError, "HH:MM"):
            self.prepare()

    def test_cancel_checks_instead_of_dropping_original(self):
        self.edit.loc[0, "移至待排"] = True
        rows, pending, impact = self.prepare()
        self.assertEqual(rows["店家"].tolist(), ["測試店丙"])
        self.assertEqual(pending["店家"].tolist(), ["測試店乙", "測試店甲"])
        self.assertEqual(impact[0]["修改後"], "移至待排")


class GridEntry(_QuickEditTest):
    def test_edit_grid_widget_then_preview_and_save(self):
        editor = next(x for x in self.app.get("dataframe")
                      if "manual_editor_" in x.proto.id)
        editor_id = editor.proto.id
        source = self.app._tree.get_widget_states

        def widget_states():
            packet = source()
            widget = packet.widgets.add()
            widget.id = editor_id
            widget.string_value = json.dumps({"edited_rows": {0: {"開始": "08:50"}},
                                              "added_rows": [], "deleted_rows": []})
            return packet

        self.button("預覽班表修改").click()
        with patch.object(self.app._tree, "get_widget_states", widget_states):
            self.run_ui()
        self.assertFalse(self.writes)
        self.button("確認儲存並更新月曆").click()
        self.run_ui()
        self.assertEqual(self.writes, ["2027-02"])
        self.assertEqual(self.db["2027-02"]["scheduled"][0]["開始"], "08:50")

    def test_detail_grid_entry_leaves_data_unchanged(self):
        self.button("預覽班表修改").click()
        self.run_ui()
        self.assertFalse(self.writes)
        self.assertTrue(any("表格沒有修改" in x.value for x in self.app.info))


del _QuickEditTest

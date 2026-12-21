import unittest

from toolcall.repair import RepairError, repair_json


class TestRepair(unittest.TestCase):
    def test_strips_markdown_fence(self):
        value, repairs = repair_json('```json\n{"a": 1}\n```')
        self.assertEqual(value, {"a": 1})
        self.assertIn("stripped_markdown_fence", repairs)

    def test_removes_trailing_commas(self):
        value, repairs = repair_json('{"a": 1, "b": 2,}')
        self.assertEqual(value, {"a": 1, "b": 2})
        self.assertIn("removed_trailing_commas", repairs)

    def test_rejects_raw_control_characters(self):
        with self.assertRaises(RepairError):
            repair_json('{"a": "x\x01y"}')

    def test_valid_json_with_comma_inside_string_is_not_repaired(self):
        value, repairs = repair_json('{"url": "x,}"}')
        self.assertEqual(value, {"url": "x,}"})
        self.assertEqual(repairs, [])
        value, repairs = repair_json('{"a": "x,]", "b": 2}')
        self.assertEqual(value, {"a": "x,]", "b": 2})
        self.assertEqual(repairs, [])

    def test_still_repairs_trailing_comma_outside_strings(self):
        value, repairs = repair_json('{"a": 1, "b": 2,}')
        self.assertEqual(value, {"a": 1, "b": 2})
        self.assertIn("removed_trailing_commas", repairs)

    def test_strips_bom(self):
        value, repairs = repair_json('\ufeff{"a": 1}')
        self.assertEqual(value, {"a": 1})
        self.assertIn("stripped_bom", repairs)

    def test_rejects_nan(self):
        with self.assertRaises(RepairError):
            repair_json('{"a": NaN}')

    def test_does_not_repair_single_quotes(self):
        with self.assertRaises(RepairError):
            repair_json("{'a': 1}")

    def test_rejects_empty(self):
        with self.assertRaises(RepairError):
            repair_json("   ")

    def test_rejects_non_string(self):
        with self.assertRaises(RepairError):
            repair_json(None)  # type: ignore[arg-type]

    def test_reports_repairs_applied_before_failure(self):
        with self.assertRaises(RepairError) as ctx:
            repair_json('{"a": 1,}\n oops')
        self.assertIn("removed_trailing_commas", ctx.exception.repairs)


if __name__ == "__main__":
    unittest.main()

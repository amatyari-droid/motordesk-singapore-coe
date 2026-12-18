import importlib.util
import pathlib
import unittest

SCRIPT = pathlib.Path(__file__).resolve().parents[2] / "10_Operations" / "scripts" / "update_coe.py"
spec = importlib.util.spec_from_file_location("update_coe", SCRIPT)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

def record(month, bid, cat, premium):
    return {"month": month, "bidding_no": str(bid), "vehicle_class": "Category " + cat, "premium": str(premium)}

class COETests(unittest.TestCase):
    def test_latest_matching_pair(self):
        rows = [record("2026-11", 2, "A", "130100"), record("2026-11", 2, "B", "125600"), record("2026-12", 1, "A", "140000")]
        result = mod.parse(rows)
        self.assertEqual(result["exercise"], {"month": "2026-11", "bidding_no": 2})
        self.assertEqual(result["premiums_sgd"], {"A": 130100, "B": 125600})
    def test_incomplete_rejected(self):
        with self.assertRaises(ValueError): mod.parse([record("2026-12", 1, "A", 100000)])
    def test_invalid_numbers_rejected(self):
        with self.assertRaises(ValueError): mod.parse([record("2026-12", 1, "A", -1), record("2026-12", 1, "B", 100000)])
    def test_rollback_prevented(self):
        prev = mod.parse([record("2026-12", 1, "A", 110000), record("2026-12", 1, "B", 120000)])
        with self.assertRaises(ValueError): mod.parse([record("2026-11", 2, "A", 110000), record("2026-11", 2, "B", 120000)], prev)
    def test_change_same_exercise_requires_review(self):
        prev = mod.parse([record("2026-12", 1, "A", 110000), record("2026-12", 1, "B", 120000)])
        with self.assertRaises(ValueError): mod.parse([record("2026-12", 1, "A", 111000), record("2026-12", 1, "B", 120000)], prev)

if __name__ == "__main__":
    unittest.main()

import importlib.util
import pathlib
import unittest
import sys
import json
import tempfile
import datetime as dt
from unittest.mock import patch

SCRIPT = pathlib.Path(__file__).resolve().parents[2] / "10_Operations" / "scripts" / "update_coe.py"
sys.path.insert(0, str(SCRIPT.parent))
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

    def test_future_month(self):
        with self.assertRaisesRegex(ValueError, "Future"):
            mod.parse([record("2099-12", 1, "A", 100000), record("2099-12", 1, "B", 100000)])
    def test_conflicting_duplicate(self):
        with self.assertRaisesRegex(ValueError, "Conflicting"):
            mod.parse([record("2026-12", 1, "A", 100000), record("2026-12", 1, "A", 100001), record("2026-12", 1, "B", 100000)])
    def test_identical_duplicate(self):
        a = record("2026-12", 1, "A", 100000)
        self.assertEqual(mod.parse([a, a, record("2026-12", 1, "B", 100000)])["premiums_sgd"]["A"], 100000)
    def test_strict_bounds(self):
        for value in (1000, 500000):
            with self.assertRaises(ValueError):
                mod.parse([record("2026-12", 1, "A", value), record("2026-12", 1, "B", 100000)])
        self.assertEqual(mod.parse([record("2026-12", 1, "A", 1001), record("2026-12", 1, "B", 499999)])["premiums_sgd"], {"A":1001,"B":499999})


class SameMonthTests(unittest.TestCase):
    def test_same_month_bid1_cannot_replace_bid2(self):
        previous = mod.parse([record("2026-12", 2, "A", 115001), record("2026-12", 2, "B", 90001)])
        with self.assertRaisesRegex(ValueError, "older than last validated"):
            mod.parse([record("2026-12", 1, "A", 128790), record("2026-12", 1, "B", 128989)], previous)


class MainFlowTests(unittest.TestCase):
    def _run_unchanged(self, checked_at, verify_side_effect=None):
        now = dt.datetime.now(dt.timezone.utc)
        previous = {
            "schema_version": 1,
            "source": mod.SOURCE_URL,
            "exercise": {"month": "2026-12", "bidding_no": 2},
            "premiums_sgd": {"A": 115001, "B": 90001},
            "status": "verified_dataset_snapshot",
            "checked_at_utc": checked_at
        }
        rows = [record("2026-12", 2, "A", 115001), record("2026-12", 2, "B", 90001)]
        with tempfile.TemporaryDirectory() as td:
            dest = pathlib.Path(td) / "latest.json"
            original = json.dumps(previous, indent=2)
            dest.write_text(original, encoding="utf-8")
            with patch.object(mod, "DEST", dest), patch.object(mod, "fetch_all", return_value=rows), patch("coe_corroboration.fetch_verify", side_effect=verify_side_effect or (lambda _: "2026-12-23T16:00:00+08:00")), patch("sys.argv", ["update_coe.py"]):
                mod.main()
            return json.loads(dest.read_text(encoding="utf-8")), original

    def test_unchanged_snapshot_still_corroborates(self):
        recent = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=2)).isoformat()
        with patch("coe_corroboration.fetch_verify") as verify:
            result, original = self._run_unchanged(recent, verify)
            verify.assert_called_once()
        self.assertEqual(result["premiums_sgd"], {"A": 115001, "B": 90001})
        self.assertEqual(result["checked_at_utc"], recent)

    def test_stale_unchanged_snapshot_refreshes_check_timestamp(self):
        old = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=8)).isoformat()
        result, original = self._run_unchanged(old)
        self.assertEqual(result["exercise"], {"month": "2026-12", "bidding_no": 2})
        self.assertGreater(dt.datetime.fromisoformat(result["checked_at_utc"]), dt.datetime.fromisoformat(old))

    def test_lta_mismatch_blocks_even_unchanged_snapshot(self):
        old = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=2)).isoformat()
        def mismatch(_):
            raise ValueError("LTA exercise timing mismatch")
        with self.assertRaisesRegex(ValueError, "LTA exercise timing mismatch"):
            self._run_unchanged(old, mismatch)

if __name__ == "__main__":
    unittest.main()

"""Unit tests of receipt.py (design 0052): ill-typed records never raise, and approval follows tier and severity."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import receipt  # noqa: E402


class BuildReceiptTests(unittest.TestCase):
    def test_ill_typed_records_never_raise(self):
        for record in (None, [], "x", {"work_packages": [1], "pending": {"a": 1}, "verification": "v",
                                       "usage": {"total": {"input": "9"}}, "not_checked": [3]}):
            with self.subTest(record=record):
                r = receipt.build_receipt(record)
                self.assertEqual(r["metrics"]["tokens"], None)
                self.assertTrue(receipt.render_receipt(r).startswith("# Run receipt"))

    def test_approval_follows_the_tier_and_the_severity(self):
        pending = [{"type": "a", "tier": "floor"}, {"type": "b", "severity": "critical"},
                   {"type": "c", "severity": "medium"}, {"type": "d", "tier": "finish", "severity": "low"}]
        self.assertEqual([p["type"] for p in receipt.build_receipt({"pending": pending})["approval_needed"]],
                         ["a", "b"])

    def test_verifications_count_the_failures_plus_the_last(self):
        r = receipt.build_receipt({"verification_failures": [{}, {}]})
        self.assertEqual(r["metrics"]["verifications"], 3)
        self.assertIsNone(r["metrics"]["tokens_per_accepted_package"])


if __name__ == "__main__":
    unittest.main()

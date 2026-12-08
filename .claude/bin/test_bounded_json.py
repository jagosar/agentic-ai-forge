"""Unit tests of verification.bounded (design 0056, issue 203)."""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import verification  # noqa: E402

FULL = ".claude/state/runs/verify.json"


def record(tail=8, lines=40, failing=10, width=300):
    line = "x" * width
    return {"ok": False, "blocking": ["tests"], "preexisting_failures": [],
            "suspects": {"WP-01": {"phases": ["tests"], "files": ["src/a.py"], "lines": [line] * lines}},
            "phases": [{"name": "tests", "status": "fails", "tail": [line] * tail,
                        "failing_lines": [line] * failing}]}


class BoundedTests(unittest.TestCase):
    def test_a_short_record_is_printed_whole(self):
        data = record(tail=1, lines=1, failing=1, width=10)
        self.assertEqual(json.loads(verification.bounded(data, FULL)), data)

    def test_a_long_record_fits_and_keeps_what_the_engines_need(self):
        data = record()
        text = verification.bounded(data, FULL)
        self.assertLessEqual(len(text), verification.PRINT_MAX_CHARS)
        out = json.loads(text)
        self.assertEqual((out["trimmed"], out["full"], out["ok"], out["blocking"]), (True, FULL, False, ["tests"]))
        self.assertEqual(len(out["phases"][0]["failing_lines"]), 10, "failing_lines are never shortened")
        self.assertEqual(len(data["suspects"]["WP-01"]["lines"]), 40, "the caller's record is left untouched")

    def test_the_mildest_step_that_fits_is_used(self):
        out = json.loads(verification.bounded(record(tail=40, lines=1, failing=1), FULL))
        self.assertEqual(len(out["phases"][0]["tail"]), verification.TRIMMED_TAIL)
        self.assertIn("lines", out["suspects"]["WP-01"])

    def test_a_record_that_never_fits_is_cut_and_still_marked(self):
        out = json.loads(verification.bounded(record(failing=200, width=300), FULL))
        self.assertTrue(out["trimmed"])
        self.assertEqual(len(out["phases"][0]["failing_lines"]), 200)
        self.assertLessEqual(max(len(x) for x in out["phases"][0]["failing_lines"]), verification.TRIMMED_STRING)


if __name__ == "__main__":
    unittest.main()

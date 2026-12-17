"""Acceptance tests of design 0091 (package B of #244): the test-auditor checks each branch of a test double against
the real call's shape (issue 289), and a relaunch after a design amendment rewrites only the amended criteria's
acceptance tests, red, audited, before its start wave (issue 291). Docs: docs/architecture/0091-package-b-wave0.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_zzc.py
"""
import sys
import unittest
from pathlib import Path

BIN = Path(__file__).resolve().parent
sys.path.insert(0, str(BIN))
import launch  # noqa: E402

AGENTS = BIN.parent / "agents"


class DoubleShapeTests(unittest.TestCase):
    def test_ac_001_the_auditor_checks_each_branch_of_a_double_with_the_real_call_s_shape(self):
        text = (AGENTS / "test-auditor.md").read_text(encoding="utf-8")
        self.assertIn("**Doubles out of shape:**", text)
        self.assertIn("the real call's shape", text)

    def test_ac_001_the_test_author_exercises_each_branch_with_the_real_call_s_shape(self):
        text = (AGENTS / "test-author.md").read_text(encoding="utf-8")
        self.assertIn("each branch with the real call's shape", text)


class AmendedArgsTests(unittest.TestCase):
    def test_ac_002_run_pipeline_takes_the_amended_criteria_with_a_start_wave(self):
        cases = ((["--start-wave", "2", "--amended", "AC-001,AC-003"], (["--start-wave", "2"], ["AC-001", "AC-003"])),
                 (["--start-wave", "2", "--only", "WP-03", "--amended", "AC-7"],
                  (["--start-wave", "2", "--only", "WP-03"], ["AC-7"])),
                 (["--start-wave", "3"], (["--start-wave", "3"], [])))
        for args, expected in cases:
            with self.subTest(args=args):
                self.assertEqual(launch.amended_args(args), expected)

    def test_ac_002_amended_criteria_need_a_start_wave_and_valid_ids(self):
        for args in (["--amended", "AC-001"], ["--start-wave", "2", "--amended", "WP-01"],
                     ["--start-wave", "2", "--amended"]):
            with self.subTest(args=args), self.assertRaises(SystemExit):
                launch.amended_args(args)


if __name__ == "__main__":
    unittest.main()

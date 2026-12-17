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
import pipeline_parts  # noqa: E402
import test_pipeline  # noqa: E402
from test_agentic import Repo  # noqa: E402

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


AMENDED = {"start_wave": 2, "amended_acs": ["AC-001"]}
WEAK = {"severity": "critical", "wp": "AT", "file": "acceptance/test_a.py", "problem": "p", "evidence": "e"}


class AmendedRunTests(unittest.TestCase):
    def test_ac_002_the_amended_wave_0_runs_before_the_start_wave_and_nothing_else(self):
        s = test_pipeline.run_scenario({"args": AMENDED})
        self.assertEqual(s["gates"][:6], ["hooks-check", "pipeline-plan", "briefs", "open-stage acceptance",
                                          "close-stage acceptance AT=done --expect red --amended", "open-stage 2"])
        self.assertFalse([g for g in s["gates"] if g == "baseline" or g.startswith("open-stage 1")], s["gates"])
        self.assertEqual(s["prompts"]["test-author:test-author#1"], "Rewrite only the acceptance tests of these "
                         "amended criteria: AC-001. Your brief is .claude/state/briefs/AT.md. Leave the other "
                         "criteria's tests as they are.")

    def test_ac_002_amended_criteria_without_a_start_wave_change_nothing(self):
        plain = test_pipeline.run_scenario({})
        ignored = test_pipeline.run_scenario({"args": {"amended_acs": ["AC-001"]}})
        self.assertEqual((ignored["gates"], ignored["prompts"]), (plain["gates"], plain["prompts"]))

    def test_ac_003_the_audit_and_its_revision_judge_only_the_amended_criteria(self):
        s = test_pipeline.run_scenario({"args": AMENDED, "audit": [{"status": "FAIL", "findings": [WEAK]},
                                                                   {"status": "PASS", "findings": []}]})
        scope = " Only these amended criteria are in scope: AC-001."
        for key in ("test-auditor:test-auditor#1", "test-author:test-author (revision)#1"):
            self.assertTrue(s["prompts"][key].endswith(scope), s["prompts"][key])

    def test_ac_003_a_stop_in_the_amended_wave_0_relaunches_with_the_same_criteria(self):
        result = test_pipeline.raw_run({"args": AMENDED, "test_author": [{"status": "BLOCKER", "blocker": "x"}]})
        self.assertEqual(result["failed_stage"], "wave 0")
        self.assertEqual(result["relaunch"], pipeline_parts.RELAUNCH_AMENDED)
        self.assertIn("with the same `start_wave` and `amended_acs`", result["relaunch"])
        plain = test_pipeline.raw_run({"test_author": [{"status": "BLOCKER", "blocker": "x"}]})
        self.assertEqual(plain["relaunch"], pipeline_parts.RELAUNCH)

    def test_ac_003_the_amended_close_leaves_the_gate_the_whole_acceptance_command(self):
        repo = Repo()
        self.addCleanup(repo.cleanup)
        repo.run("open-stage", "acceptance")
        run_files = repo.dir / ".claude/state/acceptance-files.json"
        self.assertTrue(run_files.exists())
        repo.run("close-stage", "acceptance", "AT=done", "--amended")
        self.assertFalse(run_files.exists(), "no recorded files: the gate runs the whole acceptance command")


if __name__ == "__main__":
    unittest.main()

"""Acceptance tests of design 0084 (issue 272): a relaunch's only-N.json never narrows a later run's plan, and a
wave's close needs a state for every package of the open stage. AC-001 .. AC-004 of
docs/architecture/0084-stale-only-marker.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_zr.py
"""
import json
import sys
import unittest
from pathlib import Path

BIN = Path(__file__).resolve().parent
ROOT = BIN.parents[1]
sys.path.insert(0, str(BIN))
import core  # noqa: E402
import test_cycle_c  # noqa: E402
from test_agentic import MANIFEST, Repo  # noqa: E402

FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
MARKER = ".claude/state/only-1.json"
REPAIRED = "a wave blocked by the acceptance tests is repaired and resumed"


class Case(unittest.TestCase):
    def setUp(self):
        self.repo = Repo(MANIFEST)
        self.addCleanup(self.repo.cleanup)

    def relaunch_marker(self):
        """A stopped wave 1 (WP-02 blocked), then a relaunch that opens it for WP-02 only."""
        self.assertEqual(self.repo.run("open-stage", "1").returncode, 0)
        self.repo.run("close-stage", "1", "WP-01=done", "WP-02=blocker")
        self.assertEqual(self.repo.run("open-stage", "1", "--only", "WP-02").returncode, 0)
        self.assertTrue((self.repo.dir / MARKER).exists())


class PlanTests(Case):
    def test_ac_001_a_fresh_run_plans_every_package_of_the_wave(self):
        self.relaunch_marker()
        r = self.repo.run("pipeline-plan")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        plan = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertEqual(plan["work_packages"]["1"], ["WP-01", "WP-02"])
        self.assertFalse((self.repo.dir / MARKER).exists(), "pipeline-plan clears a relaunch's marker")


class CloseTests(Case):
    def test_ac_002_a_package_without_a_state_fails_the_close(self):
        self.assertEqual(self.repo.run("open-stage", "1").returncode, 0)
        r = self.repo.run("close-stage", "1", "WP-02=done")
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        self.assertIn("WP-01: no state given", r.stdout)

    def test_ac_002_a_relaunch_and_a_fix_close_name_only_their_packages(self):
        self.relaunch_marker()
        r = self.repo.run("close-stage", "1", "WP-02=done")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.repo.run("open-stage", "1").returncode, 0)
        r = self.repo.run("close-stage", "1", "WP-02=done@1", "--fix")
        self.assertNotIn("no state given", r.stdout)


class EnginesTests(unittest.TestCase):
    agree = test_cycle_c.EngineTests.agree

    def test_ac_003_the_repair_reopens_the_wave_for_the_blocked_packages(self):
        s = self.agree(REPAIRED)
        self.assertIn("open-stage 1 --only WP-02", s["gates"])
        self.assertEqual(s["result"], "OK")


@FLOW_REPO_ONLY  # it reads this repository's release notes
class NotesTests(unittest.TestCase):
    def test_ac_004_the_note(self):
        import upgrade
        self.assertIn("272", " ".join(upgrade.NOTES["2.29.1"]))


if __name__ == "__main__":
    unittest.main()

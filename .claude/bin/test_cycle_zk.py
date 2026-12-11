"""Acceptance tests of design 0077 (issue 239, lot 257): a relaunch can run only the blocked packages of its first
wave (`only_wps`), and `open-stage N --only` refuses unless the others of that wave are done in the ledger. AC-001 ..
AC-004 of docs/architecture/0077-only-wps.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_zk.py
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
SCENARIO = "only_wps relaunches only the blocked packages of the first wave"


class OpenStageTests(unittest.TestCase):
    def setUp(self):
        self.repo = Repo(MANIFEST)
        self.addCleanup(self.repo.cleanup)
        self.assertEqual(self.repo.run("open-stage", "1").returncode, 0)
        self.repo.run("close-stage", "1", "WP-01=done", "WP-02=blocker")

    def test_ac_001_the_blocked_package_is_opened_alone(self):
        r = self.repo.run("open-stage", "1", "--only", "WP-02")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(json.loads(r.stdout.strip().splitlines()[-1])["owners"], ["WP-02"])

    def test_ac_001_a_package_not_done_or_outside_the_wave_is_refused(self):
        r = self.repo.run("open-stage", "1", "--only", "WP-01")
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        self.assertIn("WP-02 of wave 1 is blocker, not done", r.stdout + r.stderr)
        r = self.repo.run("open-stage", "1", "--only", "WP-03")
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        self.assertIn("WP-03 is not a package of wave 1", r.stdout + r.stderr)

    def test_ac_001_a_relaunched_package_may_not_write_a_done_one_s_files(self):
        self.assertEqual(self.repo.run("open-stage", "1", "--only", "WP-02").returncode, 0)
        self.repo.write("src/a.py", "changed = True\n")
        r = self.repo.run("close-stage", "1", "WP-02=done")
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        self.assertIn("src/a.py", r.stdout + r.stderr)

    def test_ac_001_without_only_nothing_changes(self):
        r = self.repo.run("open-stage", "1")
        self.assertEqual(json.loads(r.stdout.strip().splitlines()[-1])["owners"], ["WP-01", "WP-02"])


class EnginesTests(unittest.TestCase):
    agree = test_cycle_c.EngineTests.agree

    def test_ac_002_both_engines_run_only_those_packages(self):
        s = self.agree(SCENARIO)
        self.assertEqual(s["result"], "OK")
        self.assertIn("open-stage 1 --only WP-02", s["gates"])
        closes = [g for g in s["gates"] if g.startswith("close-stage 1 ")]
        self.assertTrue(closes and "WP-02=" in closes[0] and "WP-01" not in closes[0], closes)
        self.assertNotIn("implementer:WP-01", s["agents"])
        self.assertIn("implementer:WP-03", s["agents"])


class RelaunchTests(unittest.TestCase):
    def test_ac_003_the_hint_and_the_cli(self):
        import launch
        import pipeline_parts
        self.assertIn("only_wps", pipeline_parts.RELAUNCH)
        self.assertIn("no `start_wave` if it stopped at prepare, baseline or wave 0", pipeline_parts.RELAUNCH)
        js = (ROOT / ".claude/workflows/agentic-implement.js").read_text(encoding="utf-8")
        self.assertIn("only_wps", js[js.index("const RELAUNCH"):][:400])
        self.assertEqual(launch.pipeline_args(["--start-wave", "1", "--only", "WP-02,WP-03"]),
                         (1, ["WP-02", "WP-03"], False))
        with self.assertRaises(SystemExit):
            launch.pipeline_args(["--only", "WP-02"])


@FLOW_REPO_ONLY  # it reads this repository's docs and release notes
class DocsTests(unittest.TestCase):
    def test_ac_004_docs_and_note(self):
        self.assertIn("only_wps", (ROOT / ".claude/commands/implement.md").read_text(encoding="utf-8"))
        self.assertIn("--only", (ROOT / "docs/how-it-works.md").read_text(encoding="utf-8"))
        import upgrade
        notes = " ".join(upgrade.NOTES["2.28.0"])
        self.assertTrue(all(n in notes for n in ("239", "240", "241", "242", "252", "255", "256")), notes)


if __name__ == "__main__":
    unittest.main()

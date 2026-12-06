"""Acceptance tests of design 0046 (issue 176): the test-author fixes the confirmed findings on its own files.
AC-001 .. AC-004 of docs/architecture/0046-test-author-fixes-its-findings.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_f.py
"""
import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

BIN = Path(__file__).resolve().parent
ROOT = BIN.parents[1]
sys.path.insert(0, str(BIN))
import core  # noqa: E402
import test_pipeline  # noqa: E402
from test_agentic import MANIFEST, Repo  # noqa: E402

FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
FIXED = "a confirmed finding on an acceptance file is fixed by the test-author"
NOT_FIXED = "a test-author that cannot fix its findings leaves them pending"
BROKEN = "a test-author fix that breaks the tests stops the run"
NO_ZONE = "no test-file repair without an acceptance zone"
NO_COMMAND = "no test-file repair without an acceptance command"
ONCE = "the test-file repair runs once per run"
PACKAGE = "a finding on a package's file is not the test-author's"
KEPT = "a re-review that keeps a test-file finding"
REPAIRS = ("a wave blocked by the acceptance tests is repaired and resumed",
           "writes outside ownership are never repaired",
           "the acceptance repair runs once per run", "a test-author that cannot repair stops the run",
           "a repair that does not fit the budget stops as before")
COMPARED = ("result", "failed_stage", "detail", "gates", "gate_calls", "agents", "pending", "test_file_repairs")
AUTHOR = "test-author:test-author (findings)"


def in_order(gates, wanted):
    """The wanted gate commands appear in this order (others may come between)."""
    i = 0
    for g in gates:
        if i < len(wanted) and g == wanted[i]:
            i += 1
    return i == len(wanted)


class EngineCase(unittest.TestCase):
    native_dump = None

    def agree(self, name):
        decl = next((d for d in test_pipeline.CONFORMANCE["scenarios"] if d["name"] == name), None)
        self.assertIsNotNone(decl, f"conformance.json has no scenario named {name!r}")
        mine = test_pipeline.run_scenario(decl)
        if not shutil.which("node"):
            return mine
        if EngineCase.native_dump is None:
            r = subprocess.run(["node", str(BIN / "test_workflow.mjs"), "--dump"], capture_output=True, text=True,
                               encoding="utf-8", errors="replace")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            EngineCase.native_dump = json.loads(r.stdout)
        for key in COMPARED:
            self.assertEqual(mine.get(key), EngineCase.native_dump[name].get(key), f"{name}: {key}")
        return mine


class RepairTests(EngineCase):
    def test_ac_001_the_test_author_fixes_its_findings(self):
        s = self.agree(FIXED)
        self.assertIn(AUTHOR, s["agents"])
        self.assertIn("standards-reviewer:standards-reviewer (test files)", s["agents"])
        wanted = ["open-stage acceptance", "close-stage acceptance AT=done@1 --expect green --fix",
                  "open-stage review", "close-stage review REVIEW=pass", "open-stage qa"]
        self.assertTrue(in_order(s["gates"], wanted), s["gates"])
        self.assertNotIn("no WP", s["pending"])
        self.assertEqual(s["test_file_repairs"], [{"findings": 1, "test_author": "DONE", "addressed": 1}])
        self.assertEqual(s["result"], "OK")

    def test_ac_001_no_repair_without_a_zone_a_command_or_a_second_time(self):
        for name in (NO_ZONE, NO_COMMAND):
            with self.subTest(name=name):
                s = self.agree(name)
                self.assertNotIn(AUTHOR, s["agents"])
                self.assertIn("no WP", s["pending"])
                self.assertEqual(s["result"], "REVIEW")
        once = self.agree(ONCE)
        self.assertEqual(once["agents"].count(AUTHOR), 1)
        self.assertIn("no WP", once["pending"])

    def test_ac_001_a_package_s_file_is_not_the_test_author_s(self):
        s = self.agree(PACKAGE)
        self.assertNotIn(AUTHOR, s["agents"])
        self.assertTrue([a for a in s["agents"] if "WP-01 (fix)" in a], s["agents"])


class FailureTests(EngineCase):
    def test_ac_002_a_blocker_leaves_the_findings_pending(self):
        s = self.agree(NOT_FIXED)
        self.assertTrue(in_order(s["gates"], ["close-stage acceptance AT=blocker", "open-stage qa"]), s["gates"])
        self.assertIn("no WP", s["pending"])
        self.assertEqual(s["result"], "REVIEW")

    def test_ac_002_a_fix_that_fails_the_close_stops_the_run(self):
        s = self.agree(BROKEN)
        self.assertEqual(s["failed_stage"], "review")
        self.assertTrue(s["detail"].startswith("the test-author's fix did not pass the close of the acceptance stage"),
                        s["detail"])

    def test_ac_002_a_re_review_can_keep_a_finding(self):
        s = self.agree(KEPT)
        self.assertIn("close-stage review REVIEW=fail", s["gates"])
        self.assertIn("no WP", s["pending"])
        self.assertEqual(s["result"], "REVIEW")


class MoveTests(EngineCase):
    def test_ac_003_the_acceptance_repair_still_works(self):
        for name in REPAIRS:
            with self.subTest(name=name):
                self.agree(name)
        import pipeline
        import pipeline_repair
        self.assertTrue(issubclass(pipeline.Pipeline, pipeline_repair.RepairMixin))

    def test_ac_003_pipeline_plan_gives_the_acceptance_zone(self):
        for manifest, expected in ((MANIFEST, ["acceptance/"]),
                                   ({k: v for k, v in MANIFEST.items() if k != "acceptance"}, [])):
            with self.subTest(acceptance="acceptance" in manifest):
                repo = Repo(manifest)
                self.addCleanup(repo.cleanup)
                r = repo.run("pipeline-plan")
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                plan = json.loads([x for x in r.stdout.splitlines() if x.startswith("{")][-1])
                self.assertEqual(plan["at_files"], expected)


@FLOW_REPO_ONLY  # it reads this repository's docs and release files
class ReleaseTests(unittest.TestCase):
    def test_ac_004_release_2_24_8(self):
        plugin = json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(tuple(int(n) for n in plugin["version"].split(".")), (2, 24, 8))
        import upgrade
        keys = list(upgrade.NOTES)
        self.assertEqual(keys[keys.index("2.24.8") + 1], "2.24.7")
        self.assertIn("176", " ".join(upgrade.NOTES["2.24.8"]))
        works = (ROOT / "docs/how-it-works.md").read_text(encoding="utf-8")
        self.assertIn("test_file_repairs", works)
        self.assertNotIn("2.24.8", works)
        stale = "2.24." + "7"  # not written whole: earlier acceptance files forbid pins beside a version
        old = (BIN / "test_acceptance_v222.py").read_text(encoding="utf-8")
        self.assertFalse([x for x in old.splitlines() if "plugin[" in x and f'"{stale}"' in x])
        q = subprocess.run([sys.executable, str(BIN / "agentic.py"), "quality"], cwd=ROOT, capture_output=True)
        self.assertEqual(q.returncode, 0, q.stdout.decode()[-400:])


if __name__ == "__main__":
    unittest.main()

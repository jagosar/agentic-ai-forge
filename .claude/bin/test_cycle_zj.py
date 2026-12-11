"""Acceptance tests of design 0076 (issue 241, lot 257): a failure no package owns that passes when rerun alone is
flaky, in verify phases and acceptance, and both engines list it for a person and go on. AC-001 .. AC-004 of
docs/architecture/0076-unowned-retry.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_zj.py
"""
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

BIN = Path(__file__).resolve().parent
ROOT = BIN.parents[1]
sys.path.insert(0, str(BIN))
import core  # noqa: E402
import manifest_check  # noqa: E402
import verification  # noqa: E402
from test_agentic import MANIFEST, PY, Repo  # noqa: E402
import test_cycle_c  # noqa: E402
from test_cycle_k import RETRY as RETRY_SCRIPT, last_json  # noqa: E402

FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
REPORT = '<testsuite><testcase name="{name}" file="{file}"><failure message="{message}"/></testcase></testsuite>'
FAILED = {"name": "tests", "passed": False, "status": "fails", "report": "read"}
UNOWNED = {"command": "runner {tests}"}
ACCEPTANCE = """import sys
CASE = '<testcase name="test_old_thing"><failure message="boom"/></testcase>'
open("acc.xml", "w").write('<testsuite>' + CASE + '</testsuite>')
sys.exit(1)
"""
SCENARIO = "a retried test that passed is listed for a person"


class RetryCase(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="unowned-retry-"))
        self.addCleanup(shutil.rmtree, self.root, True)
        patcher = mock.patch.object(verification, "ROOT", self.root)
        patcher.start()
        self.addCleanup(patcher.stop)

    def retry(self, name="test_old_thing", file="tests/old.py", message="boom", retry=UNOWNED, acs=None):
        (self.root / "junit.xml").write_text(REPORT.format(name=name, file=file, message=message), encoding="utf-8")
        packages = [dict(wp, acs=acs) if acs and wp["id"] == "WP-01" else wp for wp in MANIFEST["work_packages"]]
        manifest = dict(MANIFEST, work_packages=packages, reports={"tests": "junit.xml"}, retry=retry)
        with mock.patch.object(verification, "run_command", return_value=(0, ["tail"])) as run:
            out = verification.retry_flaky(manifest, dict(FAILED), time.monotonic())
        return out, run


class UnownedTests(RetryCase):
    def test_ac_001_an_unowned_failure_is_retried_without_a_pattern(self):
        out, run = self.retry()
        self.assertEqual(run.call_args[0][0], ["runner", "test_old_thing"])
        self.assertEqual((out["passed"], out["status"], out["flaky"]), (True, "ok", ["test_old_thing"]))

    def test_ac_001_an_owned_failure_is_not_retried_without_a_pattern(self):
        for fields in ({"file": "src/a.py"}, {"message": "src/a.py:3 boom"},
                       {"name": "test_ac_001_x", "acs": ["AC-001"]}):
            with self.subTest(fields=fields):
                out, run = self.retry(**fields)
                run.assert_not_called()
                self.assertFalse(out["passed"])

    def test_ac_001_a_pattern_keeps_today_s_rule(self):
        out, run = self.retry(name="e2e_a", file="src/a.py", retry={"pattern": "^e2e_", "command": "runner {tests}"})
        self.assertTrue(out["passed"], "a pattern retries owned names too, as design 0051 did")


class AcceptanceTests(unittest.TestCase):
    def test_ac_001_the_acceptance_phase_is_retried(self):
        manifest = dict(MANIFEST, acceptance={"files": ["acceptance/"], "command": f"{PY} acc.py"},
                        reports={"acceptance": "acc.xml"}, retry={"command": f"{PY} retry.py {{tests}}"})
        repo = Repo(manifest)
        self.addCleanup(repo.cleanup)
        repo.write("acc.py", ACCEPTANCE)
        repo.write("retry.py", RETRY_SCRIPT.format(code=0))
        r = repo.run("verify", env={"AGENTIC_NO_CACHE": "1"})
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn({"phase": "acceptance", "tests": ["test_old_thing"]}, last_json(r.stdout)["flaky"])


class ValidateTests(unittest.TestCase):
    def test_ac_002_the_new_shapes(self):
        for reports in ({"tests": "t.xml"}, {"acceptance": "a.xml"}):
            with self.subTest(reports=reports):
                self.assertEqual(manifest_check.retry_errors({"reports": reports, "retry": {"command": "x {tests}"}}),
                                 [])
        bad = manifest_check.retry_errors({"reports": {"tests": "t.xml"},
                                           "retry": {"pattern": "(", "command": "x {tests}"}})
        self.assertTrue([e for e in bad if "'pattern'" in e], bad)
        none = manifest_check.retry_errors({"retry": {"command": "x {tests}"}})
        self.assertTrue([e for e in none if "acceptance" in e], none)
        self.assertTrue(manifest_check.retry_errors({"reports": {"tests": "t.xml"}, "retry": {"command": "x tests"}}))


class EnginesTests(unittest.TestCase):
    agree = test_cycle_c.EngineTests.agree

    def test_ac_003_both_engines_list_it_and_go_on(self):
        s = self.agree(SCENARIO)
        self.assertEqual(s["result"], "OK")
        self.assertEqual(s["pending"], ["flaky test"])

    def test_ac_003_the_problem_text_is_the_same(self):
        import pipeline_parts
        js = (ROOT / ".claude/workflows/agentic-implement.js").read_text(encoding="utf-8")
        self.assertIn(f"const RETRIED_PROBLEM = '{pipeline_parts.RETRIED_PROBLEM}'", js)


@FLOW_REPO_ONLY  # it reads this repository's docs and release notes
class DocsTests(unittest.TestCase):
    def test_ac_004_docs_and_note(self):
        bullet = [x for x in (ROOT / ".claude/commands/architect.md").read_text(encoding="utf-8").splitlines()
                  if x.startswith("- **`retry`")]
        self.assertTrue(bullet and "optional" in bullet[0] and "acceptance" in bullet[0], bullet)
        self.assertIn("passes when rerun alone", (ROOT / "docs/how-it-works.md").read_text(encoding="utf-8"))
        import upgrade
        notes = " ".join(upgrade.NOTES["2.28.0"])
        self.assertTrue(all(n in notes for n in ("241", "240", "242", "252", "255", "256")), notes)


if __name__ == "__main__":
    unittest.main()

"""Acceptance tests of design 0112 (issue 336): a script that PowerShell's execution policy refused is a command that
could not be run, not a red test.
Docs: docs/architecture/0112-policy-refused.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_zzv.py
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

BIN = Path(__file__).resolve().parent
sys.path.insert(0, str(BIN))
import command_log  # noqa: E402
import core  # noqa: E402
import reports  # noqa: E402
import unrun_scan  # noqa: E402
import verification  # noqa: E402
from test_agentic import MANIFEST, PY, Repo  # noqa: E402

ROOT = BIN.parents[1]
FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
REFUSED = getattr(command_log, "POLICY_REFUSED", "the design is not implemented")
CATEGORY = "    + CategoryInfo          : SecurityError: (:) [], PSSecurityException"
ERROR_ID = "    + FullyQualifiedErrorId : UnauthorizedAccess"
TOPIC = "File C:\\t.ps1 cannot be loaded. For more information, see about_Execution_Policies."
DENIED = "System.UnauthorizedAccessException: Access to the path 'C:\\x' is denied."
RED = "RED, as it should be before the code"


class Case(unittest.TestCase):
    """acceptance_result with a child process that prints the lines and exits with the code."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.trees = 0  # one per manifest: a case never replays another's result
        self.log = self.dir / "commands.jsonl"
        patches = [mock.patch.object(command_log, "COMMAND_LOG", self.log),
                   mock.patch.object(command_log, "CACHE_DIR", self.dir / "cache"),
                   mock.patch.object(command_log, "tree_key", lambda: f"tree-{self.trees}"),
                   mock.patch.object(verification, "ledger_stage")]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)

    def manifest(self, lines, code=1):
        self.trees += 1
        script = self.dir / "tool.py"
        script.write_text(f"print({chr(10).join(lines)!r})\nraise SystemExit({code})\n", encoding="utf-8")
        command = f'"{Path(sys.executable).as_posix()}" "{script.as_posix()}"'
        return {"acceptance": {"files": ["acceptance/"], "command": command}, "work_packages": []}

    def result(self, lines, code=1, expect="red"):
        return verification.acceptance_result(self.manifest(lines, code), expect)


class RefusedTests(Case):
    def test_ac_013_each_mark_is_a_command_that_could_not_be_run(self):
        for lines in ([CATEGORY, ERROR_ID], [CATEGORY], [ERROR_ID], [TOPIC]):
            for expect in ("red", "green"):
                with self.subTest(lines=lines, expect=expect):
                    r = self.result(lines, expect=expect)
                    self.assertEqual((r["code"], r["ok"], r["scan"]), (126, False, []))
                    self.assertEqual(r["tail"][-1], REFUSED)
                    self.assertTrue(r["verdict"].startswith("ERROR"), r["verdict"])
                    self.assertTrue(r["verdict"].endswith(REFUSED), r["verdict"])

    def test_ac_013_it_is_never_replayed_and_the_log_says_126(self):
        manifest = self.manifest([ERROR_ID])
        for _ in range(2):
            r = verification.acceptance_result(manifest, "red")
            self.assertFalse(r["cached"])
        lines = [json.loads(x) for x in self.log.read_text(encoding="utf-8").splitlines()]
        self.assertEqual([x["exit"] for x in lines], [126, 126])

    def test_ac_013_the_remedy_is_a_persons(self):
        self.assertIn("An agent never changes that policy", REFUSED)

    def test_ac_013_a_mark_far_from_the_end_counts(self):
        self.assertEqual(self.result([ERROR_ID, *["more"] * 50])["code"], 126)


class OtherFailureTests(Case):
    def test_ac_014_a_failure_without_a_mark_is_red(self):
        for lines in (["1 failed"], [DENIED]):
            with self.subTest(lines=lines):
                r = self.result(lines)
                self.assertEqual((r["code"], r["ok"], r["verdict"]), (1, True, RED))
                self.assertNotIn(REFUSED, r["tail"])

    def test_ac_014_a_pass_that_prints_the_marks_is_a_pass(self):
        r = self.result([CATEGORY, ERROR_ID], code=0, expect="green")
        self.assertEqual((r["code"], r["verdict"]), (0, "GREEN"))

    def test_ac_014_a_report_with_tests_keeps_the_red(self):
        with mock.patch.object(command_log, "ran_any", lambda manifest, key: True):
            r = self.result([CATEGORY, ERROR_ID])
        self.assertEqual((r["code"], r["ok"], r["verdict"]), (1, True, RED))

    def test_ac_014_an_output_that_counts_a_test_keeps_the_red(self):
        for count in ("1 failed, 2 passed in 0.10s", "Ran 3 tests in 0.1s", "Tests Passed: 0, Failed: 2, Skipped: 0",
                      "--- FAIL: TestOpen (0.00s)", "Tests:       1 failed, 4 passed, 5 total",
                      "Tests run: 3, Failures: 0", "\x1b[31m1 failed\x1b[0m",
                      "# tests 3", "# fail 2", "not ok 1 - opens"):
            with self.subTest(count=count):
                r = self.result([CATEGORY, ERROR_ID, count])
                self.assertEqual((r["code"], r["ok"], r["verdict"]), (1, True, RED))

    def test_ac_014_a_refused_profile_is_not_the_command(self):
        profile = [". : File C:\\Users\\x\\Documents\\WindowsPowerShell\\Microsoft.PowerShell_pro",
                   "file.ps1 cannot be",
                   "loaded because running scripts is disabled. See about_Execution_Policies.", CATEGORY, ERROR_ID]
        r = self.result([*profile, "src/a.ts(3,5): error TS2322: Type x"])
        self.assertEqual((r["code"], r["ok"], r["verdict"]), (1, True, RED))
        r = self.result([*profile, *["error TS2322"] * 6])  # the last lines are the profile's error without its name
        self.assertEqual((r["code"], r["ok"]), (1, True))
        short = "{} cannot be loaded. See about_Execution_Policies."  # PowerShell 7: one line for each error
        r = self.result([short.format("C:\\d\\Microsoft.PowerShell_profile.ps1"), short.format("C:\\p\\tests.ps1")])
        self.assertEqual(r["code"], 126)
        module = ["Import-Module : File C:\\m\\posh-git.psm1 cannot be loaded. See about_Execution_Policies.",
                  "At C:\\Users\\x\\Microsoft.PowerShell_profile.ps1:3 char:1", "+ Import-Module posh-git", CATEGORY,
                  ERROR_ID]
        self.assertEqual(self.result([*module, "error TS2322"])["code"], 1, "what the profile loads")
        own = self.result(["File C:\\p\\tests\\UserProfile.ps1 cannot be loaded.", CATEGORY, ERROR_ID])
        self.assertEqual(own["code"], 126, "a script of the project with a like name")
        r = self.result([*profile, "File C:\\p\\tests.ps1 cannot be loaded.", CATEGORY, ERROR_ID])
        self.assertEqual(r["code"], 126)

    def test_ac_014_a_runner_that_counted_nothing_was_refused(self):
        for count in ("Tests Passed: 0, Failed: 0, Skipped: 0 NotRun: 0", "Container failed: 1", "Found 0 tests",
                      "    1 Error(s)", "> myapp@1.2.3 test", "Total: 3 files",
                      "Copied 4 specs", "Running 3 test files"):
            with self.subTest(count=count):
                self.assertEqual(self.result([CATEGORY, ERROR_ID, count])["code"], 126)

    def test_ac_014_a_report_without_tests_does_not(self):
        path = self.dir / "report.xml"
        for case, found in (("", False), ('<test-case name="AC-001 a" result="Failure"/>', True)):
            path.write_text('<test-results name="Pester"><test-suite name="Pester"><results>' + case
                            + "</results></test-suite></test-results>", encoding="utf-8")
            self.assertEqual(reports.has_cases(path), found)
        self.assertIs(reports.has_cases(self.dir / "none.xml"), False)
        path.write_text("<testsuite><testcase name='a\x1b'/>", encoding="utf-8")
        self.assertIsNone(reports.has_cases(path))
        for found, ran in ((None, True), (True, True), (False, False)):
            with mock.patch.object(unrun_scan, "has_cases", lambda path, found=found: found):
                self.assertEqual(unrun_scan.ran_any({"reports": {"tests": "r.xml"}}, "tests"), ran)
        with mock.patch.object(command_log, "ran_any", lambda manifest, key: False):
            self.assertEqual(self.result([ERROR_ID])["code"], 126)


class VerifyTests(unittest.TestCase):
    """agentic.py verify in a repository whose tool.py is what verify.tests, or acceptance, runs."""

    def repo(self, key="tests"):
        manifest = dict(json.loads(json.dumps(MANIFEST)), verify={"tests": f"{PY} ok.py"})
        manifest["acceptance"]["command"] = f"{PY} ok.py"
        if key == "tests":
            manifest["verify"]["tests"] = f"{PY} tool.py"
        else:
            manifest["acceptance"]["command"] = f"{PY} tool.py"
        repo = Repo(manifest)
        self.addCleanup(repo.cleanup)
        repo.write("ok.py", "print('ok')\n")
        self.owned = next(f for f in manifest["work_packages"][0]["files"] if not f.endswith("/"))
        return repo

    @staticmethod
    def tool(repo, lines, code):
        repo.write("tool.py", f"print({chr(10).join(lines)!r})\nraise SystemExit({code})\n")

    def verify(self, repo, name):
        self.tool(repo, [f"File {self.owned} cannot be loaded", CATEGORY, ERROR_ID], 1)
        r = repo.run("verify")
        said = json.loads(r.stdout)
        phase = next(p for p in said["phases"] if p["name"] == name)
        self.assertEqual(r.returncode, 3, r.stdout)
        self.assertEqual((said["ok"], said["blocking"], said["suspects"]), (False, [name], {}))
        self.assertEqual((phase["status"], phase["tail"][-1]), ("fails", REFUSED))
        return phase

    def test_ac_015_a_refused_phase_blocks_whatever_the_baseline_was(self):
        for code in (1, 0, None):
            with self.subTest(baseline_exit=code):
                repo = self.repo()
                if code is not None:
                    self.tool(repo, ["nothing to say"], code)
                    repo.run("baseline")
                self.assertEqual(self.verify(repo, "tests")["exit"], 126)

    def test_ac_015_a_refused_acceptance_says_why(self):
        phase = self.verify(self.repo("acceptance"), "acceptance")
        self.assertTrue(phase["verdict"].endswith(REFUSED), phase["verdict"])


@FLOW_REPO_ONLY
class GuideTests(unittest.TestCase):
    def test_ac_016_the_guide_says_it(self):
        lines = [x for x in (ROOT / "docs/how-it-works.md").read_text(encoding="utf-8").splitlines() if x]
        before = next(i for i, x in enumerate(lines)
                      if x.startswith("Each verify, baseline, acceptance or suite command may take"))
        text = lines[before + 1]
        for part in ("execution policy", "126", "Set-ExecutionPolicy -Scope CurrentUser RemoteSigned", "Group Policy"):
            self.assertIn(part, text)
        for part in ("Bypass", "LocalMachine"):
            self.assertNotIn(part, text)


if __name__ == "__main__":
    unittest.main()

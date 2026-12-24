"""Acceptance tests of design 0118 (issues 364 and 365): a security finding nobody settles no longer costs the review
and QA, a scanner that cannot see the run's code is told, and a quoted output comes from the code.
Docs: docs/architecture/0118-security-and-quotes.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_zzzb.py
"""
import json
import subprocess
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

BIN = Path(__file__).resolve().parent
sys.path.insert(0, str(BIN))
import core  # noqa: E402
import feedback  # noqa: E402
import findings  # noqa: E402
import pipeline_parts  # noqa: E402
import security_scan  # noqa: E402
import test_pipeline  # noqa: E402
import upgrade_notes  # noqa: E402
import verification  # noqa: E402
from test_agentic import MANIFEST, PY, Repo  # noqa: E402

ROOT = BIN.parents[1]
FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
SECRET = "x-client-9f8a7b6c5d4e"
NO_OWNER = "a verification phase fails and no work package owns the failure (see verification)"


def finding(line=12, path="src/client.py", rule="generic-api-key"):
    return (f'Finding:     HEADER = "{SECRET}"\nSecret:      {SECRET}\nRuleID:      {rule}\nEntropy:     3.92\n'
            f"File:        {path}\nLine:        {line}\nFingerprint: {path}:{rule}:{line}\n")


class PhaseTests(unittest.TestCase):
    def repo(self, before="", code=1):
        repo = Repo(dict(MANIFEST, verify={"security": f"{PY} scan.py"}))
        self.addCleanup(repo.cleanup)
        repo.write("acc.py", "")
        repo.write("scan.py", "import pathlib, sys\nt = pathlib.Path('.agentic-tmp/out.txt').read_text()\nprint(t)\n"
                              f"sys.exit({code} if t else 0)\n")
        self.prints(repo, before)
        repo.run("baseline")
        return repo

    def prints(self, repo, text):
        repo.write(".agentic-tmp/out.txt", text)
        repo.write("src/a.py", json.dumps(text))  # another tree: no stored result is reused

    def verify(self, repo, text):
        self.prints(repo, text)
        r = repo.run("verify")
        self.assertNotIn(SECRET, r.stdout + r.stderr)
        return json.loads(r.stdout)

    def test_ac_013_rule_file_and_line_and_never_the_secret(self):
        repo = self.repo(finding(path="old.py"))
        said = self.verify(repo, finding(path="old.py") + finding())
        shown = "\n".join(said["security"]["item"]["findings"])
        self.assertIn("src/client.py:generic-api-key:12", shown)
        self.assertNotIn("old.py", shown, "only what is new")
        self.assertEqual((said["security"]["item"]["type"], said["security"]["item"]["severity"]),
                         ("security finding", "high"))
        kept = [p for p in (repo.dir / ".claude/state").rglob("*") if p.is_file()]
        self.assertTrue({"verify.json", "baseline.json"} <= {p.name for p in kept})
        for path in kept:
            self.assertNotIn(SECRET.encode(), path.read_bytes(), path.name)

    def test_ac_013_the_forms_a_secret_takes(self):
        pem = "MIIEpAIBAAKCAQEA7bq2n8Zk3v0"
        lines = [f"Raw result: {SECRET}", f'{{"File":"src/a.py","Secret":"{SECRET}","StartLine":3}}', pem,
                 "12\tpassword = 'hunter2'",
                 ">> Issue: [B105:hardcoded_password] Possible hardcoded password: 'hunter2'",
                 f"src/a.py:12: token={SECRET}{SECRET}"]
        kept = "\n".join(security_scan.masked(lines))
        for secret in (SECRET, pem, "hunter2"):
            self.assertNotIn(secret, kept)
        for name in ('"File":"src/a.py"', "[B105:hardcoded_password]", "src/a.py:12:"):
            self.assertIn(name, kept)
        jwt = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0In0.dozjgNryP4J3jVmN"
        cut = "x = '" + "ab" * 147
        cut += "c" * (verification.MAX_TAIL_LINE - len(cut))
        early = f'{{"Name":"{"value " * 30}","Raw":"abab correct horse batt'
        early += " " * (verification.MAX_TAIL_LINE - len(early))
        for line in (f"src/a.py:3: t = {jwt}", f'src/a.py:3: t = "{jwt}"', cut, early):
            for said in security_scan.masked([line], cut=True):
                self.assertIn("***", said)
                self.assertNotRegex(said, "dozjgN|eyJ|abab")
        for line in (r'"code": "12 password = \"hunter2\"\n13 x"', "src/a.py:3: don't hardcode password 'hunter2'",
                     "key wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLE2EY",
                     'src/a.py:3: key = b"hunter2"', "src/a.py:3: key = rb'hunter2'",
                     "PASSWORD=hunter2Sup3rSecret99.prod",
                     '"password=hunter2.horse"'):
            self.assertNotRegex(security_scan.masked([line])[0], "hunter2|wJalr")
        self.assertNotIn("hunter2", security_scan.masked(["word " * 60 + '"R":"hunter2:'], cut=True)[0])
        started = time.monotonic()
        security_scan.masked(['"' + r"\n" * 5000, '"' + r"\"" * 5000], cut=True)
        self.assertLess(time.monotonic() - started, 5, "a cut value is not read again and again")
        self.assertEqual(security_scan.failing(["Location: a/b:x.py:rule:12:4"]), ["Location: a/b:x.py:rule"])
        plain = ["Location: src/deep/module2/some_long_file_name.py:12:4", "GHSA-ab12-cd34-ef56 high in lodash",
                 "Fingerprint: src/client.py:generic-api-key:12", 'File "/repo/src/a.py", line 3',
                 r"C:\repo\src\b2\a_long_file_name.py", "::error file=src/module2/client.py,line=12",
                 "Module: github.com/golang-jwt/jwt/v4", 'at "src/deep/module2/some_client.py:12"',
                 "It doesn't validate " + "the input " * 30 + "src/client.py:12",
                 "WRN leaks found: 1", "RUSTSEC-2024-0001"]
        self.assertEqual(security_scan.masked(plain), plain)

    def test_ac_013_the_labels_of_a_first_failure(self):
        shown = self.verify(self.repo(), finding())["security"]["item"]["findings"]
        self.assertTrue(any(x.startswith("RuleID:") for x in shown), shown)
        self.assertTrue(any(x.startswith("Line:") for x in shown), shown)

    def test_ac_013_one_that_moved_is_the_same_and_one_more_is_new(self):
        repo = self.repo(finding(12))
        said = self.verify(repo, finding(40))
        self.assertEqual((said["ok"], said["preexisting_failures"]), (True, ["security"]))
        said = self.verify(repo, finding(12) + finding(40))
        self.assertEqual((said["ok"], said["blocking"]), (False, ["security"]))
        self.assertTrue(said["security"]["item"]["findings"])

    def test_ac_013_a_baseline_of_an_earlier_version(self):
        repo = self.repo(finding(12))
        path = repo.dir / ".claude/state/baseline.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data["phases"][0]["failures"] = ["File: src/client.py", "Fingerprint: src/client.py:generic-api-key:12"]
        for phase in data["phases"]:
            phase.pop("lint_form", None)
        path.write_text(json.dumps(data), encoding="utf-8")
        self.assertTrue(self.verify(repo, finding(12))["ok"])
        self.assertTrue(self.verify(repo, finding(12) + finding(40))["ok"], "it counted no repeats")

    def test_ac_013_files_with_no_extension(self):
        repo = self.repo(finding(path="old.py"))
        for path in ("services/api-v2-long/Dockerfile", "config/.env"):
            repo.write(path, "x")
            with self.subTest(path=path):
                said = self.verify(repo, finding(path="old.py") + finding(path=path))
                self.assertFalse(said["ok"], "a new finding")
                self.assertIn(path, " ".join(said["security"]["item"]["findings"]))

    def test_ac_013_a_path_with_no_label_and_lines_of_no_form(self):
        repo = self.repo("something failed")
        repo.write("services/Dockerfile", "x")
        said = self.verify(repo, "something failed\nservices/Dockerfile:12: generic-api-key")
        self.assertFalse(said["ok"], "a new finding")
        phase = {"name": "security", "status": "fails", "exit": 1}
        said = security_scan.found(MANIFEST, [phase], {"security": ["odd"]}, {"WP-01": {"phases": ["security"]}})
        self.assertEqual(said["security"]["by"]["WP-01"], said["security"]["ids"])

    def test_ac_013_the_evidence_of_a_finding_is_its_own(self):
        lines = [f"FAILED src/a.py::test_{n}" for n in range(30)]
        suspects = {"WP-01": {"phases": ["tests", "security"], "files": ["src/a.py"], "acs": []}}
        verification.own_lines(MANIFEST, suspects, "tests", lines, True)
        verification.own_lines(MANIFEST, suspects, "security", ["File: src/a.py"], False)
        self.assertIn("security: File: src/a.py", suspects["WP-01"]["lines"])
        both = [{"name": n, "status": "fails", "failing_lines": [f"{n} line"]} for n in ("tests", "security")]
        red = {"phases": both, "suspects": {"WP-01": {"phases": ["security"]}}}
        said = findings.verification_evidence(red, "WP-01", {})
        self.assertEqual(said, "security: security line")

    def test_ac_013_whose_each_finding_is(self):
        said = self.verify(self.repo(), finding(path="src/a.py") + finding(path="src/b/x.py", rule="key"))["security"]
        self.assertEqual(set(said["by"]), {"WP-01", "WP-02"})
        self.assertFalse(set(said["by"]["WP-01"]) & set(said["by"]["WP-02"]))

    def test_ac_013_the_tests_no_suite_runs_are_still_told(self):
        phase = {"name": "security", "status": "fails", "exit": 1, "_scan": ["src/a.py:1"]}
        with mock.patch.object(verification, "unrun_tests", lambda *a: ["tests/test_x.py"]), \
                mock.patch.object(verification, "ledger_stage"), \
                mock.patch.object(verification, "print_bounded") as printed, self.assertRaises(SystemExit):
            verification._print_verify(MANIFEST, [phase], None, [], [])
        self.assertEqual(printed.call_args[0][0]["unrun_tests"], ["tests/test_x.py"])

    def test_ac_013_a_long_line_is_the_same_finding_twice(self):
        said = json.dumps({"File": "src/client.py", "Names": [f"value {n}" for n in range(60)], "Line": 3})
        self.assertGreater(len(said), verification.MAX_TAIL_LINE)
        repo = self.repo(said)
        self.assertEqual(self.verify(repo, said + "\n")["preexisting_failures"], ["security"])

    def test_ac_013_a_retry_is_masked_too(self):
        manifest = {"retry": {"pattern": "x", "command": "scan {tests}"}, "reports": {"security": "s.xml"}}
        phase = {"name": "security", "passed": False, "report": "read"}
        printed = [f"Secret: {SECRET}", "File: a.py"]
        with mock.patch.object(verification, "failed_tests", lambda path: [{"name": "x"}]), \
                mock.patch.object(verification, "run_command", lambda *a, **k: (1, printed)):
            said = verification.retry_flaky(manifest, phase, 0)
        self.assertEqual(said["retry"]["tail"], ["File: a.py"])

    def test_ac_013_nothing_without_an_answer(self):
        self.assertNotIn("security", self.verify(self.repo(), ""))
        self.assertNotIn("security", self.verify(self.repo(code=127), finding()))
        phase = {"name": "security", "status": "fails", "exit": 1}
        self.assertTrue(security_scan.found(MANIFEST, [phase], {"security": ["src/a.py:1"]}, {}))
        for more in ({"exit": 124}, {"timed_out": True}, {"status": "ok"}, {"status": "pre-existing failure"}):
            said = security_scan.found(MANIFEST, [dict(phase, **more)], {"security": ["src/a.py:1"]}, {})
            self.assertEqual(said, {}, more)

    def test_ac_013_a_quiet_scanner_and_many_findings(self):
        said = self.verify(self.repo(), "WRN leaks found: 1")["security"]
        self.assertEqual(said["ids"], [])
        self.assertIn("names no finding", said["item"]["problem"])
        scan = [f"src/f{i}.py:1: x" for i in range(60)]
        phase = {"name": "security", "status": "fails", "exit": 1}
        said = security_scan.found(MANIFEST, [phase], {"security": scan}, {})["security"]
        self.assertEqual((len(said["item"]["findings"]), len(set(said["ids"]))), (20, 60))
        self.assertIn("40 more lines are not shown", said["item"]["problem"])
        long = security_scan.found(MANIFEST, [{"name": "security", "status": "fails"}],
                                   {"security": ["src/a.py " + "word " * 4000]}, {})
        self.assertLess(len(json.dumps(long)), 1000)


def run(name):
    decls = {d["name"]: d for d in json.loads((BIN / "conformance.json").read_text(encoding="utf-8"))["scenarios"]}
    return test_pipeline.run_scenario(decls[name])


class RunTests(unittest.TestCase):
    def went_on(self, s, cycles=0):
        self.assertEqual((s["result"], s["failed_stage"], s["fix_cycles"]), ("REVIEW", None, cycles))
        self.assertIn("qa:qa", s["agents"])
        self.assertEqual(len(s["security"]), 1)
        self.assertNotIn("open-stage docs", s["gates"])

    def test_ac_014_nobody_owns_it_or_it_names_nothing(self):
        self.went_on(run("a security finding nobody owns does not stop the run"))
        self.went_on(run("a security command that names nothing does not stop the run"))

    def test_ac_014_its_package_cannot_fix_it(self):
        s = run("a security finding its package cannot fix does not stop the run")
        self.went_on(s, 1)
        self.assertEqual(s["pending"], ["security finding"])
        self.assertEqual(s["security"][0]["blocker"], "WP-01: generic-api-key, src/a.py:12: a header's name")

    def test_ac_014_nobody_gets_it_twice(self):
        s = run("a security finding the run left behind is given to nobody again")
        self.assertEqual(s["agents"].count("implementer:WP-01 (fix)"), 1)
        self.assertEqual(s["agents"].count("implementer:WP-03 (fix)"), 1)
        self.went_on(s, 2)
        self.assertIn("a header's name", s["security"][0]["blocker"])

    def test_ac_014_a_new_one_of_another_package_does_not_send_it_again(self):
        s = run("a new security finding of another package does not send the first one again")
        self.assertEqual([s["agents"].count(f"implementer:WP-0{n} (fix)") for n in (1, 2)], [1, 1])

    def test_ac_014_beside_failing_tests_the_answer_is_on_the_finding_only(self):
        s = run("a package that cannot settle a security finding still gets its tests fixed")
        self.assertEqual(s["agents"].count("implementer:WP-01 (fix)"), 2)
        self.went_on(s, 2)
        self.assertIn("a header's name", s["security"][0]["blocker"])

    def test_ac_014_a_reason_about_the_tests_is_not_said_of_the_finding(self):
        s = run("a reason about the tests, beside a security finding, blocks the package as before")
        self.assertEqual(s["agents"].count("implementer:WP-01 (fix)"), 1)
        self.assertNotIn("blocker", s["security"][0])

    def test_ac_014_a_test_qa_left_red_needs_no_repair(self):
        s = run("a security finding left behind beside a test QA left red opens the review")
        self.assertEqual((s["qa_test_repairs"], len(s["security"])), ([], 1))

    def test_ac_014_a_reason_is_of_its_own_finding(self):
        s = run("a reason given for a security finding is not said of another one")
        self.assertNotIn("blocker", s["security"][0])
        s = run("a reason a package gave for its tests is not said of a security finding")
        self.assertEqual(s["result"], "REVIEW")
        self.assertNotIn("blocker", s["security"][0])

    def test_ac_014_a_new_one_is_its_packages(self):
        s = run("a new security finding goes to its package though another was left behind")
        self.assertEqual(s["agents"].count("implementer:WP-01 (fix)"), 1)
        self.went_on(s, 2)

    def test_ac_014_a_verification_that_passes_empties_it(self):
        s = run("a security finding that a later fix removes is not pending")
        self.assertEqual((s["result"], s["security"], s["pending"]), ("OK", [], []))

    def test_ac_014_a_scoped_one_is_confirmed(self):
        s = run("a security finding in a scoped verification is confirmed by a full one")
        self.went_on(s, 1)
        self.assertIn("verify --scope WP-01", s["gates"])
        self.assertGreater(s["gates"].index("open-stage review"), s["gates"].index("verify --scope WP-01"))

    def test_ac_014_when_it_still_stops(self):
        for name, items in (("a security finding beside another red phase stops the run", 1),
                            ("a security phase that gave no answer stops the run", 0)):
            with self.subTest(name=name):
                s = run(name)
                self.assertEqual((s["result"], s["failed_stage"], len(s["security"])),
                                 ("REVIEW", "verification", items))
                self.assertTrue(s["detail"].startswith(NO_OWNER))
        s = run("a package blocked by a security phase that gave no answer stops the run")
        self.assertEqual((s["result"], s["security"], s["pending"]), ("REVIEW", [], ["blocked fix"]))
        self.assertNotIn("qa:qa", s["agents"])


class MarkTests(unittest.TestCase):
    def test_ac_015_the_fix_says_what_to_do_with_a_false_positive(self):
        s = run("a security finding its package cannot fix does not stop the run")
        self.assertIn(pipeline_parts.SECURITY_FIX, s["prompts"]["implementer:WP-01 (fix)#1"])

    def test_ac_015_the_hook_refuses_a_mark(self):
        for mark in ("#gitleaks:allow", "# trufflehog:ignore", "# pragma: allowlist secret", "# nosec B105",
                     "# nosemgrep: x", "# nosem", "# pragma: whitelist secret",
                     "# noqa: S105", "//nolint:gosec", "// NOSONAR", "# checkov:skip=CKV_AWS_20: x",
                     "#trivy:ignore:AVD-1"):
            with self.subTest(mark=mark):
                new = f"KEY = 'a'  {mark}\n"
                self.assertEqual(core.shortcut_problems("src/a.py", "KEY = 'a'\n", new),
                                 ["a mark that silences a security scanner"])
                self.assertEqual(core.shortcut_problems("src/a.py", new, new + "x = 1\n"), [])
        for path in ("config/settings.yml", "Dockerfile", ".env"):
            self.assertTrue(core.shortcut_problems(path, "", "k: v  # gitleaks:allow\n"), path)
        self.assertEqual(core.shortcut_problems("docs/a.md", "", "use `# nosec`"), [])
        self.assertTrue(core.shortcut_problems(".gitleaksignore", "", "src/a.py:key:3\n"))
        self.assertEqual(core.shortcut_problems(".gitleaksignore", "a\nb\n", "a\n"), [])
        self.assertEqual(core.shortcut_problems("src/a.py", "", "import x  # noqa: E402\n"), [])
        self.assertTrue(core.config_refused("a/.gitleaks.toml", False), "a new one too")
        self.assertEqual([core.config_refused("ruff.toml", x) for x in (True, False)], [True, False])
        repo = Repo()
        self.addCleanup(repo.cleanup)
        repo.write("src/old.py", "run(argv)  # nosec B603\n# nosec\n")
        for args in (["add", "-A"], ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "c"]):
            subprocess.run(["git", *args], cwd=repo.dir, check=True, capture_output=True)
        moved = {"file_path": str(repo.dir / "src/a.py"), "content": "x = 1\n    run(argv)  # nosec B603\n"}
        alone = {"file_path": str(repo.dir / "src/a.py"), "content": "# nosec\nrun(argv)\n"}
        self.assertNotEqual(repo.hook({"tool_name": "Write", "tool_input": alone}, wp="WP-01"), 0)
        self.assertEqual(repo.hook({"tool_name": "Write", "tool_input": moved}, wp="WP-01"), 0, "code that moves")
        write = {"file_path": str(repo.dir / "src/a.py"), "content": "x = 1  # nosec\n"}
        payload = {"tool_name": "Write", "tool_input": write}
        self.assertNotEqual(repo.hook(payload, wp="WP-01"), 0)


class ValidateTests(unittest.TestCase):
    GIT = ("gitleaks git .", "gitleaks git -v --redact", "gitleaks detect", "gitleaks -v detect --source .",
           "gitleaks -c cfg.toml git .", "gitleaks protect --staged", "trufflehog git file://. --fail")
    SILENT = ("trufflehog filesystem .", "trufflehog --json filesystem .",
              "trufflehog filesystem . --fail-on-scan-errors", "detect-secrets scan",
              "detect-secrets scan --all-files")
    FINE = ("gitleaks dir . -v --redact", "gitleaks detect --no-git", "trufflehog filesystem . --fail", "npm audit",
            "bandit -r src", "gitleaks dir tools/git", "gitleaks dir git",
            "detect-secrets-hook a.py", "tools/scan.sh", None, 3)

    def test_ac_016_what_each_command_can_find(self):
        for commands, why in ((self.GIT, security_scan.GIT), (self.SILENT, security_scan.SILENT)):
            for command in commands:
                with self.subTest(command=command):
                    said = security_scan.blind(command)
                    self.assertEqual(said[0], why)
                    self.assertIsNone(security_scan.blind(said[1]), "the advice itself is fine")
        for command in self.FINE:
            with self.subTest(command=command):
                self.assertIsNone(security_scan.blind(command))

    def warnings(self, verify, ci=None):
        repo = Repo(dict(MANIFEST, verify=verify))
        self.addCleanup(repo.cleanup)
        if ci:
            repo.write(".gitlab-ci.yml", ci)
        r = repo.run("validate")
        self.assertIn("Manifest valid", r.stdout, r.stderr)
        return [x for x in r.stdout.splitlines() if "gitleaks dir" in x]

    def test_ac_016_validate_warns(self):
        found = self.warnings({"security": "gitleaks git ."})
        self.assertEqual(len(found), 1)
        self.assertIn("gitleaks dir . -v --redact", found[0])
        self.assertEqual(self.warnings({"security": "gitleaks dir . -v"}), [])
        ci = "scan:\n  script:\n    - gitleaks git --exit-code 1 .\n"
        found = self.warnings({"tests": f"{PY} t.py"}, ci)
        self.assertEqual(len(found), 1)
        self.assertIn("gitleaks dir . -v --redact", found[0])


class QuoteTests(unittest.TestCase):
    def test_ac_017_the_three_agents(self):
        def read(rel):
            return (ROOT / ".claude" / rel).read_text(encoding="utf-8")
        self.assertIn("with the `file:line` that prints it beside the quote", read("commands/architect.md"))
        self.assertIn("**Quoted outputs:** open the line", read("agents/plan-reviewer.md"))
        rule = next(x for x in read("agents/test-author.md").splitlines() if x.startswith("8. "))
        self.assertIn("not from the plan's quote", rule)


@FLOW_REPO_ONLY
class ReleaseTests(unittest.TestCase):
    def test_ac_018_the_notes_and_the_guide(self):
        notes = upgrade_notes.NOTES["2.46.4"]
        for issue in ("#364", "#365"):
            self.assertTrue(any(n.startswith("fix: ") and issue in n for n in notes), issue)
        self.assertFalse([n for n in notes if n.startswith("feat")])
        self.assertIn("security finding", feedback.PENDING)
        for rel in ("docs/how-it-works.md", ".claude/commands/implement.md"):
            self.assertIn("security finding", (ROOT / rel).read_text(encoding="utf-8").lower(), rel)


if __name__ == "__main__":
    unittest.main()

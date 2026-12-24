"""Acceptance tests of design 0118 (issues 364 and 365): a security finding nobody settles no longer costs the review
and QA, a scanner that cannot see the run's code is told, and a quoted output comes from the code.
Docs: docs/architecture/0118-security-and-quotes.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_zzzb.py
"""
import json
import re
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

BIN = Path(__file__).resolve().parent
sys.path.insert(0, str(BIN))
import core  # noqa: E402
import feedback  # noqa: E402
import findings  # noqa: E402
import path_forms  # noqa: E402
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
        repo.write("src/client.py", "x")
        said = self.verify(repo, finding(path="old.py") + finding())
        shown = "\n".join(said["security"]["item"]["findings"])
        self.assertIn("src/client.py:12 rule=generic-api-key", shown)
        self.assertNotIn("old.py", shown, "only what is new")
        self.assertEqual((said["security"]["item"]["type"], said["security"]["item"]["severity"]),
                         ("security finding", "high"))
        kept = [p for p in (repo.dir / ".claude/state").rglob("*") if p.is_file()]
        self.assertTrue({"verify.json", "baseline.json"} <= {p.name for p in kept})
        for path in kept:
            self.assertNotIn(SECRET.encode(), path.read_bytes(), path.name)

    def facts(self, *lines):
        files = ("src/client.py", "src/a.py", "services/Dockerfile", "config/.env")
        known = (set(files), {f.rsplit("/", 1)[-1] for f in files}, ["lib/"], ["app/[slug]/my page.tsx"])
        with mock.patch.object(path_forms, "_repo_index", lambda: path_forms._by_name(files)), \
                mock.patch.object(security_scan, "_known_files", lambda: known):
            return security_scan.facts(lines), security_scan.failing(lines)

    def bare(self, *lines):
        """The facts without the digest of their line."""
        return [re.sub(r" ~[0-9a-f]{4}$", "", x) for x in self.facts(*lines)[0]]

    def test_ac_013_only_what_a_line_names_is_kept(self):
        for line, kept in (
                (f'Finding:     HEADER = "{SECRET}"', []), ("Secret: hunter2", []), ("Raw result: a.b/c.d", []),
                ("12\tpassword = 'hunter2'", []), ("MIIEpAIBAAKCAQEA7bq2n8Zk3v0", []), ("leaks found: 1", []),
                ("RuleID:      generic-api-key", ["rule=generic-api-key"]), ("Line:  12", ["line=12"]),
                ("Fingerprint: src/client.py:generic-api-key:12", ["src/client.py:12 rule=generic-api-key"]),
                (">> Issue: [B105:hardcoded_password] Possible password: 'hunter2'", ["rule=B105"]),
                ("   Location: src/a.py:12:4", ["src/a.py:12"]), ('src/a.py:3: if p == "hunter2":', ["src/a.py:3"]),
                ("services\\Dockerfile:12: generic-api-key", ["services/Dockerfile:12"]),
                ("url: src/a.py:Sup3rSecret:6379", ["src/a.py"]),
                ("a1" * 20 + ":src/a.py:key:3", ["src/a.py:3 rule=key"]),
                ("src/a.py:3: x-client-9f8a7b6c5d4e", ["src/a.py:3"]), ("src/a.py:3: AKIA-QWER-TYUI", ["src/a.py:3"]),
                ("[src/a.py:12] - G404 (CWE-338): weak", ["src/a.py:12 rule=G404"]),
                ("src/a.py:3 CKV_AWS_20 public", ["src/a.py:3 rule=CKV_AWS_20"]),
                ("File: app/[slug]/my page.tsx", ["app/[slug]/my page.tsx"]),
                ("app/[slug]/my page.tsx:generic-api-key:12", ["app/[slug]/my page.tsx:12 rule=generic-api-key"]),
                ("Dockerfile DL3002 last user is root", ["Dockerfile rule=DL3002"]),
                ("config/.env:3: x", ["config/.env:3"]),
                (f'{{"File":"src/a.py","Secret":"{SECRET}","RuleID":"aws-key"}}', ["src/a.py rule=aws-key"]),
                ("filepath=src/client.py uses x", ["src/client.py"]),
                ("src/a.py(3,4): warning S105 x", ["src/a.py:3 rule=S105"]),
                ('File "src/a.py", line 3', ["src/a.py:3"]),
                ("lib/new.py:4 B602 x", ["lib/new.py:4 rule=B602"]),
                ("lodash <4.17 GHSA-ab12-cd34-ef56", ["GHSA-ab12-cd34-ef56"])):
            with self.subTest(line=line):
                self.assertEqual(self.bare(line), kept)
                self.assertEqual(self.facts(*self.facts(line)[0]), self.facts(line), "read twice, it is the same")

    def test_ac_013_a_file_nobody_knows_counts_and_says_nothing(self):
        kept, found = self.facts("pkg/gone.py:3: generic-api-key", "k = eyJhbGciOi.eyJzdWIi.dozjgN")
        self.assertRegex(kept[0], r"^file\?[0-9a-f]{8}:3 ~[0-9a-f]{4}$")
        self.assertRegex(kept[1], r"^file\?[0-9a-f]{8} ~[0-9a-f]{4}$")
        self.assertEqual(len(found), 2)
        self.assertEqual(self.facts(*kept), (kept, found), "read twice, it is the same")

    def test_ac_013_two_findings_never_read_as_one(self):
        first = "src/a.py:3: weak hash"
        self.assertEqual(self.facts(first)[1], self.facts("src/a.py:9: weak hash")[1], "it only moved")
        self.assertNotEqual(self.facts("src/a.py:3: weak md5")[1], self.facts("src/a.py:3: weak sha1")[1])
        for one, other in (("12\t  self.password = x in src/a.py", "13\t  self.password = x in src/a.py"),
                           ("[src/a.py:12-14] - G404", "[src/a.py:15-17] - G404"),
                           ("[gosec] 2026/12/24 10:01:02 Checking file: src/a.py",
                            "[gosec] 2026/12/25 11:07:09 Checking file: src/a.py"),
                           ('{"line_number": 12, "filename": "src/a.py"}',
                            '{"line_number": 9, "filename": "src/a.py"}'),
                           ("Vulnerability #1: GO-2024-1234", "Vulnerability #2: GO-2024-1234")):
            self.assertEqual(self.facts(one)[1], self.facts(other)[1], one)
        for other in ("src/a.py:3: weak cipher", "src/a.py:3: XX_weak hash"):
            self.assertNotEqual(self.facts(first)[1], self.facts(other)[1])
        one, two = ({"File": "src/a.py", "RuleID": "key", "StartLine": n} for n in (3, 40))
        self.assertEqual(self.facts(json.dumps([one]))[1], self.facts(json.dumps([dict(one, StartLine=5)]))[1])
        self.assertNotEqual(self.facts(json.dumps([one]))[1], self.facts(json.dumps([one, two]))[1])
        self.assertEqual(len(self.facts(first, first)[1]), 2, "a repeat counts")

    def test_ac_013_a_baseline_of_an_earlier_version(self):
        found = self.facts("src/a.py:3: weak hash", "src/client.py:1: other")[1]
        old = self.facts("src/a.py: weak  hash in text")[1]
        with mock.patch.object(security_scan, "failing", lambda lines: old):
            self.assertEqual(security_scan.known("security", ["old"], False, found), found[:1])
        self.assertEqual(security_scan.known("security", ["old"], True, found), ["old"])
        self.assertIsNone(security_scan.known("security", None, False, found))

    def test_ac_013_what_the_environment_did_is_still_told(self):
        repo = self.repo()
        self.prints(repo, f"cannot open cache: EACCES {SECRET}")
        said = json.loads(repo.run("verify").stdout)
        phase = next(p for p in said["phases"] if p["name"] == "security")
        self.assertEqual(phase["tail"], ["EACCES"])
        self.assertTrue(verification.environment_failed(phase))
        self.prints(repo, "src/a.py:12: B105\n14  if e.errno == errno.EACCES:")
        phase = next(p for p in json.loads(repo.run("verify").stdout)["phases"] if p["name"] == "security")
        self.assertFalse(verification.environment_failed(phase), "the word is the code's")
        self.assertEqual(security_scan.environment("Error: EBUSY: locked, open 'src/a.py'"), "EBUSY")
        self.assertIsNone(security_scan.environment("if (e.code === 'EACCES') {"))

    def test_ac_013_a_hostile_line_costs_nothing(self):
        started = time.monotonic()
        self.facts('"' + r"\n" * 5000, "a/" * 5000, "x" * 20000, "[" * 5000, "a-" * 5000, "src/a.py " + "x" * 200000)
        self.assertLess(time.monotonic() - started, 5)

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
        repo = self.repo("services/Dockerfile:12: generic-api-key")
        repo.write("services/Dockerfile", "x")
        repo.run("baseline")
        self.assertTrue(self.verify(repo, "services/Dockerfile:13: generic-api-key")["ok"], "it only moved")

    def test_ac_013_the_evidence_of_a_finding_is_its_own(self):
        lines = [f"FAILED src/a.py::test_{n}" for n in range(30)]
        suspects = {"WP-01": {"phases": ["tests", "security"], "files": ["src/a.py"], "acs": []}}
        verification.own_lines(MANIFEST, suspects, "tests", lines, True)
        verification.own_lines(MANIFEST, suspects, "security", ["src/a.py"], False)
        self.assertEqual(suspects["WP-01"]["lines"][0], "security: src/a.py")
        both = [{"name": n, "status": "fails", "failing_lines": [f"{n} line"]} for n in ("tests", "security")]
        red = {"phases": both, "suspects": {"WP-01": {"phases": ["security"]}}}
        said = findings.verification_evidence(red, "WP-01", {})
        self.assertEqual(said, "security: security line")
        red["suspects"]["WP-01"]["phases"] = ["tests"]
        self.assertEqual(findings.verification_evidence(red, "WP-01", {}), "tests: tests line")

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
        self.assertNotIn(SECRET, str(said))
        self.assertEqual(len(said["retry"]["tail"]), 1)

    def test_ac_013_nothing_without_an_answer(self):
        self.assertNotIn("security", self.verify(self.repo(), ""))
        self.assertNotIn("security", self.verify(self.repo(code=127), finding()))
        phase = {"name": "security", "status": "fails", "exit": 1}
        self.assertTrue(security_scan.found(MANIFEST, [phase], {"security": ["src/a.py:1"]}))
        for more in ({"exit": 124}, {"timed_out": True}, {"status": "ok"}, {"status": "pre-existing failure"}):
            said = security_scan.found(MANIFEST, [dict(phase, **more)], {"security": ["src/a.py:1"]})
            self.assertEqual(said, {}, more)

    def test_ac_013_a_quiet_scanner_and_many_findings(self):
        said = self.verify(self.repo(), "WRN leaks found: 1")["security"]
        self.assertEqual(said["ids"], [])
        self.assertIn("names no file, rule or advisory", said["item"]["problem"])
        scan = [f"src/f{i}.py:1: x" for i in range(60)]
        phase = {"name": "security", "status": "fails", "exit": 1}
        said = security_scan.found(MANIFEST, [phase], {"security": scan})["security"]
        self.assertEqual((len(said["item"]["findings"]), len(set(said["ids"]))), (20, 60))
        self.assertIn("40 more lines are not shown", said["item"]["problem"])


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

    def test_ac_014_the_test_author_wrote_outside_its_zone(self):
        s = run("a test-author that keeps the test and writes outside its zone stops the run")
        self.assertEqual((s["result"], s["failed_stage"]), ("REVIEW", "verification"))
        self.assertIn("did not pass the close", s["detail"])
        self.assertNotIn("open-stage review", s["gates"])

    def test_ac_014_the_fix_limit_of_a_verification_that_later_passes(self):
        s = run("a fix limit of a verification is not pending once one passes")
        self.assertEqual((s["result"], s["pending"]), ("OK", []))
        s = run("scoped until final: a fix limit stays pending when a scoped verification passes")
        self.assertEqual(s["result"], "REVIEW")
        self.assertIn("fix limit reached", s["pending"])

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
        for rel in ("a/.gitleaks.toml", ".bandit", "sonar-project.properties", ".tfsec/config.yml"):
            self.assertTrue(core.config_refused(rel, False), "a new one too")
        for mark in ("# noqa", "//nolint", "//nolint:all", "//nolint:errcheck, gosec"):
            self.assertTrue(core.shortcut_problems("src/a.go", "", f"x = 1 {mark}\n"), mark)
        old = "run(argv)  # nosec B603\n"
        self.assertEqual(core.shortcut_problems("src/a.py", old, "run(argv, cwd)  # nosec B603\n"), [], "edited")
        self.assertTrue(core.shortcut_problems("src/a.py", old, "PASSWORD = 'x'  # nosec\n"), "taken from another line")
        for line, code in ((")  # nosec B603", True), ('"""  # nosec B608', True), ("run(x)  # nosec", True),
                           ("# nosec", False), ("' nosec", False),
                           ("{/* nosemgrep */}", False), ("{# nosec #}", False), ("(* nosec *)", False)):
            self.assertEqual(bool(security_scan._code(line)), code, line)
        self.assertEqual([core.config_refused(x, True) for x in ("trivy.yaml", "k8s/trivy.yaml")], [True, False])
        plan = dict(MANIFEST, verify={"security": "trivy fs --config ./ci/scan.yaml ."})
        with mock.patch.object(core, "load_manifest", lambda: plan):
            self.assertEqual([core.config_refused(f"ci/{x}.yaml", False) for x in ("scan", "other")], [True, False])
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
    WHOLE = ("gitleaks dir . -v --redact", "gitleaks dir ./", "gitleaks detect --no-git -s .",
             "gitleaks dir src config -v", "trufflehog filesystem . --fail", "trufflehog --json filesystem --fail .")
    SILENT = ("trufflehog filesystem .", "trufflehog --json filesystem .",
              "trufflehog filesystem src --fail-on-scan-errors", "detect-secrets scan",
              "detect-secrets scan --all-files")
    FINE = ("gitleaks dir src -v --redact", "gitleaks detect --no-git", "trufflehog filesystem src --fail", "npm audit",
            "gitleaks dir ./src", "gitleaks dir .github", "gitleaks dir src -c cfg.toml",
            "gitleaks dir src && npm audit",
            "gitleaks dir src 2>&1", "gitleaks dir src | tee x",
            "trufflehog filesystem . --fail --exclude-paths x.txt", "trufflehog filesystem src lib --fail",
            "bandit -r src", "gitleaks dir tools/git", "gitleaks dir git",
            "detect-secrets-hook a.py", "tools/scan.sh", None, 3)

    def test_ac_016_what_each_command_can_find(self):
        for commands, why in ((self.GIT, security_scan.GIT), (self.SILENT, security_scan.SILENT),
                              (self.WHOLE, security_scan.RECORD)):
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

    def test_ac_016_a_configuration_that_leaves_the_record_out(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(core, "ROOT", Path(tmp)):
            config = Path(tmp, ".gitleaks.toml")
            config.write_text("[extend]\nuseDefault = true\n", encoding="utf-8")
            self.assertTrue(security_scan.blind("gitleaks dir ."))
            config.write_text("[[allowlists]]\npaths = ['^\\.claude/state/']\n", encoding="utf-8")
            self.assertIsNone(security_scan.blind("gitleaks dir ."))
            self.assertTrue(security_scan.blind("gitleaks git ."))
            self.assertTrue(security_scan.blind("gitleaks dir . -c other.toml"), "it reads another one")
            for text in ("# .claude/state", "paths = ['.claude/agents/']"):
                config.write_text(text, encoding="utf-8")
                self.assertTrue(security_scan.blind("gitleaks dir ."), text)

    def test_ac_016_validate_warns(self):
        found = self.warnings({"security": "gitleaks git ."})
        self.assertEqual(len(found), 1)
        self.assertIn("gitleaks dir src -v --redact", found[0])
        self.assertEqual(self.warnings({"security": "gitleaks dir src -v"}), [])
        ci = "scan:\n  script:\n    - gitleaks git --exit-code 1 .\n"
        found = self.warnings({"tests": f"{PY} t.py"}, ci)
        self.assertEqual(len(found), 1)
        self.assertIn("gitleaks dir src -v --redact", found[0])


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

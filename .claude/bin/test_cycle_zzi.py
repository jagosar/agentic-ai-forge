"""Acceptance tests of design 0097 (package F of #244): one full verification at the end of a run, opt-in (issue 326), a
docs reason on every stop (325), the run's test files no suite runs (312), secret scanners in CI (314), selectors no
package owns (305), what an update found already failing (300) and the informative line of a failure (324).
Docs: docs/architecture/0097-package-f.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_zzi.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

BIN = Path(__file__).resolve().parent
sys.path.insert(0, str(BIN))
import core  # noqa: E402
import lint_scan  # noqa: E402
import pipeline_parts  # noqa: E402
import plan_text  # noqa: E402
import receipt  # noqa: E402
import reports  # noqa: E402
import scoping  # noqa: E402
import test_pipeline  # noqa: E402
import unrun_scan  # noqa: E402
import verification  # noqa: E402
from test_agentic import MANIFEST, PY, Repo  # noqa: E402
from test_install import commit  # noqa: E402

ROOT = BIN.parents[1]
FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
UNTIL = "scoped until final: "


def text(path):
    return Path(path).read_text(encoding="utf-8")


def run(name, whole=False):
    decl = next(d for d in json.loads(text(BIN / "conformance.json"))["scenarios"] if d["name"] == name)
    return test_pipeline.raw_run(decl) if whole else test_pipeline.run_scenario(decl)


def temp_repo(case, manifest):
    repo = Repo(manifest)
    case.addCleanup(repo.cleanup)
    return repo


class ScopedUntilFinalTests(unittest.TestCase):
    def test_ac_001_a_qa_fix_is_verified_in_scope_and_the_whole_project_once_at_the_end(self):
        s = run(UNTIL + "a QA fix is verified in scope and the whole project once at the end")
        gates = s["gates"]
        i = gates.index("verify --scope WP-02")
        self.assertEqual(gates[i + 1:i + 3], ["open-stage review", "callers"], gates)
        self.assertEqual(gates[i + 3:i + 10], ["close-stage review REVIEW=pass", "open-stage qa",
                                               "close-stage qa QA=pass --end", "verify --no-acceptance",
                                               "verify --acceptance-only", "codemap", "open-stage docs"], gates)
        self.assertEqual((s["result"], s["fix_cycles"]), ("OK", 1))
        self.assertEqual(s["verifications"], {"mode": "scoped-until-final", "full": 2, "scoped": 1})
        again = s["prompts"]["qa:qa (re-check)#1"]
        self.assertTrue(again.endswith(pipeline_parts.QA_AT_END), again[-300:])
        self.assertNotIn("the full suite again", again)
        self.assertNotIn(pipeline_parts.QA_AT_END, s["prompts"]["qa:qa#1"], "its suite is the cached full one")

    def test_ac_001_a_final_verification_that_fails_goes_to_a_fix_cycle(self):
        s = run(UNTIL + "a final verification that fails goes to a fix cycle")
        self.assertEqual((s["result"], s["fix_cycles"]), ("OK", 2), s["detail"])
        self.assertEqual(s["verifications"]["scoped"], 2)
        self.assertGreater(s["gates"].index("open-stage docs"),
                           max(i for i, g in enumerate(s["gates"]) if g == "verify --acceptance-only"))

    def test_ac_001_final_verifications_that_keep_failing_never_end_ok(self):
        s = run(UNTIL + "final verifications that keep failing end in REVIEW")
        self.assertEqual((s["result"], s["pending"]), ("REVIEW", ["fix limit reached"]))
        self.assertEqual(s["docs_skipped"], "blocking pending: fix limit reached")
        self.assertNotIn("open-stage docs", s["gates"])

    def test_ac_001_a_scoped_failure_that_qa_explains_still_owes_the_full_verification(self):
        s = run(UNTIL + "a scoped failure that QA's red tests explain still owes the full one")
        i = s["gates"].index("verify --scope WP-02")
        self.assertEqual(s["gates"][i + 1], "open-stage review", s["gates"])
        self.assertEqual((s["result"], s["verifications"]["full"]), ("OK", 2))

    def test_ac_001_a_run_without_fixes_verifies_once(self):
        s = run(UNTIL + "no fix, one verification")
        self.assertEqual(s["verifications"], {"mode": "scoped-until-final", "full": 1, "scoped": 0})
        self.assertEqual(s["gates"].count("verify --acceptance-only"), 1)

    def test_ac_001_a_run_held_by_a_defect_does_not_pay_for_the_full_verification_and_says_so(self):
        s = run(UNTIL + "a run held by a defect does not pay for the full one")
        self.assertEqual((s["result"], s["verifications"]["full"]), ("REVIEW", 1))
        self.assertIn("no full verification has passed on the final files", s["detail"])

    def test_ac_001_a_verification_fix_goes_to_the_review_after_its_scoped_verify(self):
        s = run(UNTIL + "a verification fix goes to the review after its scoped verify")
        i = s["gates"].index("verify --scope WP-02")
        self.assertEqual(s["gates"][i + 1], "open-stage review")
        self.assertTrue(s["prompts"]["qa:qa#1"].endswith(pipeline_parts.QA_AT_END), "the suite would be run whole")
        self.assertEqual((s["result"], s["verifications"]["full"]), ("OK", 2))

    def test_ac_001_a_scoped_verify_covers_the_packages_that_depend_on_the_fixed_ones(self):
        chain = {"work_packages": [{"id": "WP-01"}, {"id": "WP-02", "depends_on": ["WP-01"]},
                                   {"id": "WP-03", "depends_on": ["WP-02"]}, {"id": "WP-04"}]}
        self.assertEqual(scoping.dependents(chain, ["WP-01"]), ["WP-01", "WP-02", "WP-03"])
        plain = dict(chain, scoped_tests="pytest {files}")
        self.assertEqual(scoping.scope_of(plain, ["WP-01"]), ["WP-01"])
        self.assertEqual(scoping.scope_of(dict(plain, scoped_until_final=True), ["WP-01"]), ["WP-01", "WP-02", "WP-03"])
        self.assertIsNone(scoping.scope_of(chain, ["WP-01"]))

    def test_ac_001_validate_refuses_the_key_without_scoped_tests(self):
        scoped = {"scoped_tests": f"{PY} -m unittest {{files}}"}
        for extra, code, said in (({"scoped_until_final": "yes"}, 1, "scoped_until_final"),
                                  ({"scoped_until_final": True}, 1, "needs scoped_tests"),
                                  ({"scoped_until_final": True, **scoped}, 0, "files_command")):
            with self.subTest(extra=extra):
                repo = temp_repo(self, dict(MANIFEST, verify={"tests": f"{PY} -m unittest"}, **extra))
                r = repo.run("validate")
                self.assertEqual(r.returncode, code, r.stdout + r.stderr)
                self.assertIn(said, r.stdout + r.stderr)


class StopTests(unittest.TestCase):
    def test_ac_002_a_stop_says_why_the_docs_did_not_run(self):
        s = run("a stop at verification says why the docs did not run")
        self.assertEqual((s["failed_stage"], s["docs_skipped"]), ("verification", "the run stopped at verification"))
        self.assertIsNone(run("verification fails with no owner", whole=True)["docs"], "this plan has no docs")


SUITE = """import sys
names = [n for n in ("test_a", "test_acc", "test_b") if n in sys.argv[2:]]
cases = "".join(f'<testcase classname="t" name="{n}"/>' for n in names)
open(sys.argv[1], "w").write(f'<testsuite name="s" tests="{len(names)}">{cases}</testsuite>')
sys.exit("fail" in sys.argv)
"""


class UnrunTests(unittest.TestCase):
    def verify(self, tests="test_a", acc="test_acc", reports_=("tests", "acceptance"), new=("tests/test_b.py",),
               args=()):
        manifest = dict(MANIFEST, verify={"tests": f"{PY} suite.py t.xml {tests}"},
                        acceptance={"files": ["acceptance/"], "command": f"{PY} suite.py a.xml {acc}"},
                        reports={k: {"tests": "t.xml", "acceptance": "a.xml"}[k] for k in reports_})
        repo = temp_repo(self, manifest)
        repo.write("suite.py", SUITE)
        repo.write("tests/test_a.py", "def test_a():\n    assert 1 == 1\n")
        repo.write("acceptance/test_acc.py", "def test_acc():\n    assert 1 == 1\n")
        commit(repo.dir, "base")
        for path in new:
            repo.write(path, "def test_b():\n    assert 2 == 2\n")
        if args == ("--acceptance-only",):
            repo.run("verify", "--no-acceptance")
        r = repo.run("verify", *args)
        return json.loads(r.stdout.strip().splitlines()[-1]).get("unrun_tests")

    def test_ac_003_a_new_test_file_that_no_report_mentions_is_named(self):
        self.assertEqual(self.verify(), ["tests/test_b.py"])
        self.assertEqual(self.verify(tests="test_a test_b"), [])
        self.assertEqual(self.verify(args=("--acceptance-only",)), ["tests/test_b.py"], "in two gate calls, as a run")

    def test_ac_003_it_says_nothing_when_the_reports_cannot_tell(self):
        self.assertEqual(self.verify(reports_=("tests",)), [], "the acceptance command has no report")
        self.assertEqual(self.verify(tests="none", acc="none"), [], "a report with no test of the repository")
        self.assertEqual(self.verify(new=()), [])

    def test_ac_003_a_cached_suite_keeps_the_names_of_its_own_run(self):
        manifest = dict(MANIFEST, verify={"tests": f"{PY} suite.py t.xml test_a test_b"}, reports={
            "tests": "t.xml", "acceptance": "a.xml"},
            acceptance={"files": ["acceptance/"], "command": f"{PY} suite.py a.xml test_acc"})
        repo = temp_repo(self, manifest)
        for path, body in (("suite.py", SUITE), ("tests/test_a.py", "def test_a():\n    assert 1 == 1\n"),
                           (".gitignore", ".claude/state/\n*.xml\n")):
            repo.write(path, body)
        commit(repo.dir, "base")
        repo.write("tests/test_b.py", "def test_b():\n    assert 2 == 2\n")
        repo.run("verify")
        subprocess.run([sys.executable, "suite.py", "t.xml", "test_a"], cwd=repo.dir, check=True)  # one test by hand
        out = json.loads(repo.run("verify").stdout.strip().splitlines()[-1])
        self.assertTrue(all(p["cached"] for p in out["phases"] if p["name"] in ("tests", "acceptance")), out["phases"])
        self.assertEqual(out["unrun_tests"], [])
        self.assertFalse([k for p in out["phases"] for k in p if k.startswith("_")], "nothing internal is printed")

    def test_ac_003_only_a_whole_full_verification_answers(self):
        self.assertIsNone(self.verify(args=("--no-acceptance",)), "the head")
        self.assertIsNone(self.verify(acc="test_acc fail"), "a failed verify")
        flaky = [{"name": "tests", "flaky": ["test_a"]}]
        self.assertEqual(unrun_scan.unrun_tests(MANIFEST, flaky), [], "a rerun rewrites the report with fewer tests")

    def test_ac_003_the_names_of_each_language(self):
        for path, body, names in (
                ("a_test.go", "func TestAC1_Open(t *testing.T) {", ["TestAC1_Open"]),
                ("a.test.ts", "it('opens the link', () => {})\ntest.skip(\"b\", f)", ["opens the link", "b"]),
                ("a.Tests.ps1", "  It 'returns 3' {", ["returns 3"]),
                ("ATest.java", "@Test\n  public void opensIt() {", ["opensIt"]),
                ("a_test.rs", "#[test]\nfn opens() {", ["opens"]), ("test_a.py", "x = 1", []),
                ("ATest.kt", "@Test fun opensIt() {\n  assertEquals(1, f())", ["opensIt"]),
                ("ATest.kt", "@Test\n@Tag(\"x\")\nfun `opens the link`() {", ["opens the link"]),
                ("UserTests.cs", "[Fact] public async Task Opens() {\n Assert.Equal(1, F());", ["Opens"]),
                ("UserTests.cs", "[Theory]\n[InlineData(1)]\npublic void Adds(int n) {", ["Adds"]),
                ("a.test.ts", "it('doesn\\'t open', f)\n/x/.test('foo')", ["doesn't open"]),
                ("a.test.ts", "it.each([[1, f(2)]])('adds', f)\ntest(`n ${x}`, f)\nit('is %s', f)", ["adds"]),
                ("a.Tests.ps1", "It 'don''t' {\nIt 'adds <n>' -ForEach $x {", ["don't"])):
            with self.subTest(path=path):
                self.assertEqual(unrun_scan.test_names(body, path), names)

    def test_ac_003_the_item_is_pending_and_does_not_block(self):
        s = run("a test file no suite runs is pending")
        self.assertEqual((s["result"], s["pending"]), ("OK", ["tests never run"]))


class ValidateWarningTests(unittest.TestCase):
    CI = "scan:\n  script:\n    - gitleaks git --exit-code 1 .\n"

    def scan(self, ci, verify):
        repo = temp_repo(self, dict(MANIFEST, verify=verify))
        repo.write(".gitlab-ci.yml", ci)
        out = repo.run("validate")
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        return [x for x in out.stdout.splitlines() if "secret" in x]

    def test_ac_004_a_secret_scanner_in_ci_without_a_security_phase_warns(self):
        found = self.scan(self.CI, {"tests": f"{PY} t.py"})
        self.assertEqual(len(found), 1, found)
        for part in ("gitleaks git --exit-code 1 .", ".gitlab-ci.yml", "verify.security"):
            self.assertIn(part, found[0])
        self.assertEqual(self.scan(self.CI, {"security": "gitleaks git ."}), [])
        self.assertEqual(self.scan(self.CI, {"lint": "tools/prepush.sh gitleaks"}), [])
        self.assertEqual(self.scan("# gitleaks is gone\n", {"tests": f"{PY} t.py"}), [])
        self.assertIn("gitleaks", lint_scan.SCANNERS)

    def selectors(self, files, owner_wave=None, ac_wave=1, names="`data-state` on `li[data-step]`"):
        wps = [{"id": "WP-01", "wave": ac_wave, "files": ["src/a.py"], "acs": ["AC-001"]}]
        if owner_wave:
            wps.append({"id": "WP-02", "wave": owner_wave, "files": ["web/"], "acs": []})
        repo = temp_repo(self, dict(MANIFEST, work_packages=wps))
        for path in files:
            repo.write(path, "<li data-step={s}>\n")
        plan = ("## 8. Work packages\n### Acceptance criteria\n- AC-001 · x\n"
                f"  - Expected: {names}\n### Work packages\n")
        code = ("import json,sys\nsys.path.insert(0, %r)\nimport plan_text, core\n"
                "print(json.dumps(plan_text.unowned_selectors(core.load_manifest(), sys.stdin.read())))") % str(BIN)
        r = subprocess.run([sys.executable, "-c", code], cwd=repo.dir, input=plan, capture_output=True, text=True,
                           encoding="utf-8", env=dict(os.environ, CLAUDE_PROJECT_DIR=str(repo.dir)))
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_ac_004_a_selector_rendered_by_a_file_nobody_owns_in_time_warns(self):
        web = ["web/StepTrace.svelte"]
        for owner in (None, 2):
            found = self.selectors(web, owner)
            self.assertEqual(len(found), 1, found)
            self.assertIn("AC-001 names data-step, rendered by web/StepTrace.svelte", found[0])
        self.assertEqual(self.selectors(web, 1), [])
        self.assertEqual(self.selectors(web, 1, ac_wave=2), [])
        self.assertEqual(self.selectors([f"web/P{n}.svelte" for n in range(4)]), [], "too common to say whose it is")
        self.assertEqual(self.selectors(["web/tests/a.test.tsx"]), [])
        self.assertEqual(self.selectors(web, names="`data-st`"), [], "data-step is another attribute")
        self.assertEqual(self.selectors(web, names="data-step, not in backticks"), [])
        self.assertTrue(callable(plan_text.unowned_selectors))


class UpdateTests(unittest.TestCase):
    LONG = "x = 1  # " + "a" * 200 + "\n"

    def update(self, target):
        return subprocess.run([sys.executable, str(BIN / "agentic.py"), "update", str(target)], capture_output=True,
                              text=True, encoding="utf-8", errors="replace")

    def target(self):
        target = Path(tempfile.mkdtemp(prefix="update-"))
        self.addCleanup(shutil.rmtree, target, ignore_errors=True)
        subprocess.run(["git", "init", "-q"], cwd=target, check=True)
        (target / "main.py").write_text("x = 1\n", encoding="utf-8")
        commit(target, "base")
        self.assertEqual(self.update(target).returncode, 0)
        commit(target, "the flow")
        return target

    def test_ac_005_a_failure_that_was_there_before_the_update_says_so(self):
        target = self.target()
        (target / "main.py").write_text(self.LONG, encoding="utf-8")
        commit(target, "debt")
        r = self.update(target)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        marked = [x for x in r.stdout.splitlines() if "main.py" in x and x.startswith("  [")]
        self.assertTrue(marked and all(x.startswith("  [already there] ") for x in marked), r.stdout)
        self.assertNotIn("[new with this version]", r.stdout)

    def test_ac_005_a_failure_only_the_new_flow_reports_is_new(self):
        target = self.target()
        (target / "main.py").write_text(self.LONG, encoding="utf-8")
        entry = target / ".claude/bin/agentic.py"
        entry.write_text("print('all fine')\n", encoding="utf-8")  # an earlier flow that had no such check
        commit(target, "debt an earlier flow did not see")
        r = self.update(target)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        new = [x for x in r.stdout.splitlines() if "main.py" in x and "[new with this version]" in x]
        self.assertTrue(new, r.stdout)

    def test_ac_005_an_earlier_flow_that_cannot_answer_is_no_comparison(self):
        for body in ("raise RuntimeError('broken')\n", "import sys\nprint('Usage: validate')\nsys.exit(1)\n"):
            with self.subTest(body=body):
                target = self.target()
                (target / "main.py").write_text(self.LONG, encoding="utf-8")
                (target / ".claude/bin/agentic.py").write_text(body, encoding="utf-8")
                commit(target, "an earlier flow that cannot answer")
                r = self.update(target)
                self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
                self.assertIn("not compared with the version before", r.stdout)
                self.assertNotIn("[new with this version]", r.stdout)

    def test_ac_005_without_an_earlier_run_to_compare_it_says_so(self):
        target = self.target()
        shutil.rmtree(target / ".claude/bin")
        (target / "main.py").write_text(self.LONG, encoding="utf-8")
        commit(target, "no flow")
        r = self.update(target)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("not compared with the version before", r.stdout)
        self.assertNotIn("[already there]", r.stdout)


class InformativeLineTests(unittest.TestCase):
    def message(self, body):
        path = Path(tempfile.mkdtemp(prefix="report-")) / "r.xml"
        self.addCleanup(shutil.rmtree, path.parent, ignore_errors=True)
        esc = body.replace("&", "&amp;").replace("<", "&lt;")
        path.write_text(f'<testsuite><testcase name="gate"><failure>{esc}</failure></testcase></testsuite>',
                        encoding="utf-8")
        return reports.failed_tests(path)[0]["message"]

    def test_ac_006_the_first_line_with_a_failure_marker_is_shown(self):
        self.assertEqual(self.message("? xmm-next/catalog [no test files]\nok  a\n--- FAIL: TestX (0.1s)\n  x"),
                         "--- FAIL: TestX (0.1s)")
        self.assertEqual(self.message("AssertionError: 1 != 2\npanic: other"), "AssertionError: 1 != 2")
        self.assertEqual(self.message("first\nsecond"), "first")
        for line in ("FAIL: test_x (mod.Case)", "ERROR: test_x (mod.Case)", "FAILED t.py::test_x - boom",
                     "  [-] returns 3 12ms", "  ✕ opens the link", "panic: nil map"):
            with self.subTest(line=line):
                self.assertEqual(self.message("? pkg [no test files]\n" + line), line.strip().split(" - ")[0])

    def test_a_pytest_line_is_shown_without_its_message(self):
        for line, shown in (("FAILED t.py::test_a[x y] - assert 7 == a81f", "FAILED t.py::test_a[x y]"),
                            ("FAILED t.py::test_a[a - b] - assert 7", "FAILED t.py::test_a[a - b]"),
                            ("ERROR tests/b.py - ImportError: y", "ERROR tests/b.py"),
                            ("ERROR t.py::test_a - fixture 'db' not found", "ERROR t.py::test_a")):
            with self.subTest(line=line):
                self.assertEqual(self.message("exit status 1\n" + line), shown)

    def test_a_first_line_from_pytest_is_shown_without_its_message_too(self):
        for line, shown in (("FAILED t.py::b - AssertionError: 7 != a81f", "FAILED t.py::b"),
                            ("ERROR tests/b.py - ImportError: y", "ERROR tests/b.py"),
                            ("ERROR db - Error: timeout", "ERROR db - Error: timeout")):
            with self.subTest(line=line):
                self.assertEqual(self.message(line), shown)

    def test_a_pytest_first_line_that_already_failed_stays_a_pre_existing_failure(self):
        suite = ("import sys\nbody = open('fails.txt').read()\n"
                 "open('t.xml', 'w').write('<testsuite><testcase name=\"gate\"><failure>' + body"
                 " + '</failure></testcase></testsuite>')\nsys.exit(1)\n")
        repo = temp_repo(self, dict(MANIFEST, verify={"tests": f"{PY} suite.py"}, reports={"tests": "t.xml"}))
        repo.write("suite.py", suite)
        repo.write("acc.py", "print('1 passed')\n")
        repo.write("fails.txt", "FAILED t.py::a - AssertionError: x\nFAILED t.py::b - AssertionError: 7 != a81f")
        repo.run("baseline")
        for fails, status in (("FAILED t.py::b - AssertionError: 7 != a81f", "pre-existing failure"),
                              ("FAILED t.py::b - AssertionError: 7 != c93d", "pre-existing failure"),
                              ("FAILED t.py::new - AssertionError: x", "regression")):
            with self.subTest(fails=fails):
                repo.write("fails.txt", fails)
                out = json.loads(repo.run("verify").stdout.strip().splitlines()[-1])
                self.assertEqual({p["name"]: p.get("status") for p in out["phases"]}["tests"], status)

    def test_a_later_line_that_only_describes_values_does_not_replace_the_first(self):
        """Design 0099: such a line often holds an id or a date, and made an old failure look new."""
        for line in ("Expected: 200", "expected id 7 but got a81f-1700000001", "Error: request 91c3 timed out",
                     "ERROR 2026-12-22 connection a81f lost", "AssertionError: 1 != 2"):
            with self.subTest(line=line):
                self.assertEqual(self.message("order total is wrong\n" + line), "order total is wrong")

    def test_an_old_failure_whose_values_change_stays_a_pre_existing_one(self):
        suite = ("n = open('n.txt').read()\nopen('t.xml', 'w').write('<testsuite><testcase name=\"total\"><failure>"
                 "order total is wrong\\nexpected id 7 but got a81f-' + n + '</failure></testcase></testsuite>')\n"
                 "raise SystemExit(1)\n")
        repo = temp_repo(self, dict(MANIFEST, verify={"tests": f"{PY} suite.py"}, reports={"tests": "t.xml"}))
        repo.write("suite.py", suite)
        repo.write("acc.py", "print('1 passed')\n")
        repo.write("n.txt", "1700000001")
        repo.run("baseline")
        repo.write("n.txt", "1700009999")
        out = json.loads(repo.run("verify").stdout.strip().splitlines()[-1])
        self.assertEqual({p["name"]: p.get("status") for p in out["phases"]}["tests"], "pre-existing failure")

    def test_ac_006_an_old_baseline_is_compared_by_phase(self):
        def phase():
            return {"name": "tests", "passed": False, "report": "read", "_scan": ["FAILED gate --- FAIL: TestX"]}
        old = {"tests": {"passed": False, "report": "read", "failures": ["FAILED gate ? no test files"]}}
        ph = phase()
        verification._classify(ph, old)
        self.assertEqual(ph["status"], "pre-existing failure")
        old["tests"]["message_form"] = 2  # 2.41.0's: it kept other lines
        ph = phase()
        verification._classify(ph, old)
        self.assertEqual(ph["status"], "pre-existing failure")
        old["tests"]["message_form"] = reports.MESSAGE_FORM
        ph = phase()
        verification._classify(ph, old)
        self.assertEqual(ph["status"], "regression")

    def test_ac_006_a_case_with_two_old_failures_stays_known_when_one_is_fixed(self):
        for attribute in ("", ' file=\\"a_test.go\\"'):
            with self.subTest(attribute=attribute):
                self.known_failures(attribute)

    def known_failures(self, attribute):
        suite = ("import sys\nfails = open('fails.txt').read().split()\n"
                 "body = ''.join('--- FAIL: ' + n + '\\n' for n in fails)\n"
                 "open('t.xml', 'w').write('<testsuite><testcase name=\"gate\"%s><failure>? pkg [no test files]\\n'"
                 " + body + '</failure></testcase></testsuite>')\nsys.exit(1)\n").replace("%s", attribute)
        repo = temp_repo(self, dict(MANIFEST, verify={"tests": f"{PY} suite.py"}, reports={"tests": "t.xml"}))
        repo.write("suite.py", suite)
        repo.write("acc.py", "print('1 passed')\n")
        repo.write("fails.txt", "TestX TestY")
        repo.run("baseline")
        for fails, status in (("TestY", "pre-existing failure"), ("TestY TestX", "pre-existing failure"),
                              ("TestNew TestY", "regression")):
            with self.subTest(fails=fails):
                repo.write("fails.txt", fails)
                out = json.loads(repo.run("verify").stdout.strip().splitlines()[-1])
                self.assertEqual({p["name"]: p.get("status") for p in out["phases"]}["tests"], status)


class ReleaseTests(unittest.TestCase):
    def test_ac_007_the_receipt_and_the_history_hold_the_verification_mode(self):
        counts = {"mode": "scoped-until-final", "full": 2, "scoped": 3}
        self.assertEqual(receipt.build_receipt({"verifications": counts})["metrics"]["verification_mode"], counts)
        self.assertIn('result.get("verifications")', text(BIN / "run_history.py"))

    @FLOW_REPO_ONLY  # it reads this repository's release files
    def test_ac_007_release_2_41_0(self):
        import upgrade
        plugin = json.loads(text(ROOT / ".claude-plugin/plugin.json"))
        self.assertGreaterEqual(upgrade.version_key(plugin["version"]), (2, 41, 0))
        self.assertEqual(upgrade.bump_problems("2.41.0", "2.40.0", upgrade.NOTES["2.41.0"]), [])
        notes = " ".join(upgrade.NOTES["2.41.0"])
        for issue in ("326", "325", "312", "314", "305", "300", "324"):
            self.assertIn("#" + issue, notes)
        self.assertIn("scoped_until_final", text(BIN.parent / "commands/architect.md"))


if __name__ == "__main__":
    unittest.main()

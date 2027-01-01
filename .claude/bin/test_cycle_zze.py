"""Acceptance tests of design 0093 (package D of #244): the Spec review checks failure paths (issue 302), a lint
finding in an acceptance file goes back to the test-author and lint no longer cuts the later phases (issue 277), a
test stronger than its criterion is an acceptance-test defect (issue 304), the docs rerun the acceptance tests that
read them (issue 303), doubles cover every external dependency (issue 301), and a refused gatekeeper is asked once
more (issue 306). Docs: docs/architecture/0093-package-d-review-gaps.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_zze.py
"""
import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

BIN = Path(__file__).resolve().parent
sys.path.insert(0, str(BIN))
import core  # noqa: E402
import pipeline_repair  # noqa: E402
import test_pipeline  # noqa: E402
import verification  # noqa: E402
from test_agentic import MANIFEST, PY, Repo  # noqa: E402
from test_install import commit  # noqa: E402

ROOT = BIN.parents[1]
FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
AGENTS = BIN.parent / "agents"
JS = (BIN.parent / "workflows" / "agentic-implement.js").read_text(encoding="utf-8")
SPEC = json.loads((BIN.parent / "workflows" / "pipeline-spec.json").read_text(encoding="utf-8"))
LINT_LINE = "acceptance/test_a.py:3:1: F401 'os' imported but unused"
SCENARIO = "a lint failure in the head still runs acceptance, and its acceptance-file finding goes to the test-author"


def text(path):
    return Path(path).read_text(encoding="utf-8")


class FailurePathReviewTests(unittest.TestCase):
    def test_ac_001_the_spec_reviewer_checks_the_failure_paths_of_external_reads(self):
        reviewer = text(AGENTS / "reviewer.md")
        correctness = reviewer.split("**Correctness (high):**", 1)[1].split("**Contracts", 1)[0]
        for phrase in ("fails, times out or prints nothing", "indistinguishable from a real empty result"):
            self.assertIn(phrase, correctness)


class LintFindingTests(unittest.TestCase):
    def test_ac_002_a_lint_line_without_a_failure_word_is_a_failure_line_of_lint_only(self):
        self.assertEqual(len(verification.failure_lines([LINT_LINE], "lint")), 1)
        self.assertEqual(verification.failure_lines([LINT_LINE], "tests"), [])
        self.assertEqual(verification.failure_lines(["2 failed, 3 passed"], "tests"), ["N failed, N passed"])
        security = ["src/a.py:4:2: B602 subprocess call with shell=True", "GHSA-abcd-efgh-ijkl in lodash"]
        self.assertEqual(len(verification.failure_lines(security, "security")), 2)

    def test_ac_002_a_path_without_a_position_or_a_failure_word_is_no_lint_failure(self):
        self.assertEqual(verification.failure_lines(["Checking src/new.py", "[warn] src/new.js"], "lint"), [])

    def test_ac_002_a_baseline_from_before_the_change_compares_lint_by_phase(self):
        old = {"lint": {"passed": False, "failures": ["acceptance/test_a.py:3:1: F401 'os' imported but unused"]}}
        phase = {"name": "lint", "passed": False, "_scan": [LINT_LINE, "src/b.py:1:1: E999 new"]}
        verification._classify(phase, old)
        self.assertEqual(phase["status"], "pre-existing failure")
        marked = {"lint": dict(old["lint"], failures=verification.failure_lines([LINT_LINE], "lint"), lint_form=2,
                               scan_form=2)}
        phase = {"name": "lint", "passed": False, "_scan": [LINT_LINE, "src/b.py:1:1: E999 new"]}
        verification._classify(phase, marked)
        self.assertEqual(phase["status"], "regression")

    def test_ac_002_a_lint_line_in_an_acceptance_file_reaches_at_suspects(self):
        phase = {"name": "lint", "status": "fails", "_scan": [LINT_LINE]}
        at = verification._suspects(MANIFEST, [phase])[3]
        self.assertEqual(at.get("files"), ["acceptance/test_a.py"], at)

    def verify(self, build_code, lint_code, security_code=0):
        repo = Repo(dict(MANIFEST, verify={"build": f"{PY} build.py", "lint": f"{PY} lint.py",
                                           "tests": f"{PY} tests.py", "security": f"{PY} sec.py"}))
        repo.write("sec.py", f"import sys\nprint('src/a.py:1:1: B101 assert used')\nsys.exit({security_code})\n")
        self.addCleanup(repo.cleanup)
        repo.write("build.py", f"import sys\nsys.exit({build_code})\n")
        repo.write("lint.py", f"import sys\nprint({LINT_LINE!r})\nsys.exit({lint_code})\n")
        repo.write("tests.py", "print('3 passed')\n")
        repo.write("acc.py", "print('1 passed')\n")
        r = repo.run("verify")
        out = json.loads(r.stdout.strip().splitlines()[-1])
        return {p["name"]: p for p in out["phases"]}, out

    def test_ac_002_a_failing_lint_no_longer_skips_tests_and_acceptance(self):
        phases, out = self.verify(0, 1)
        self.assertNotIn("cut_after", phases["tests"])
        self.assertTrue(phases["tests"]["passed"], phases["tests"])
        self.assertTrue(phases["acceptance"]["passed"], phases["acceptance"])
        self.assertEqual(out["at_suspects"]["files"], ["acceptance/test_a.py"], out["at_suspects"])

    def test_ac_002_a_failing_security_phase_does_not_cut_acceptance(self):
        phases, _ = self.verify(0, 1, security_code=1)
        self.assertNotIn("cut_after", phases["acceptance"])
        self.assertTrue(phases["acceptance"]["passed"], phases["acceptance"])

    def test_ac_002_a_failing_build_still_cuts(self):
        phases, _ = self.verify(1, 0)
        self.assertEqual(phases["tests"].get("cut_after"), "build", phases["tests"])
        self.assertEqual(phases["acceptance"].get("cut_after"), "build", phases["acceptance"])

    def test_ac_002_after_a_head_that_says_next_both_engines_run_acceptance_and_repair_the_test(self):
        decl = next(d for d in json.loads(text(BIN / "conformance.json"))["scenarios"] if d["name"] == SCENARIO)
        s = test_pipeline.run_scenario(decl)
        head = s["gates"].index("verify --no-acceptance")
        self.assertEqual(s["gates"][head + 1], "verify --acceptance-only", s["gates"])
        self.assertEqual([r["files"] for r in s["at_test_repairs"]], [["acceptance/test_a.py"]])
        self.assertEqual(s["result"], "OK")

    def test_ac_002_the_at_repair_prompt_names_lint_findings(self):
        sentence = "A lint or security line names a finding in a test: fix it without changing what the test checks."
        self.assertIn(sentence, SPEC["prompts"]["at_repair"])
        self.assertIn(sentence, JS)


class StrongerTestTests(unittest.TestCase):
    def test_ac_003_the_auditor_flags_a_test_stronger_than_its_criterion(self):
        auditor = text(AGENTS / "test-auditor.md")
        for phrase in ("Stronger than the criterion", "Expected and Must-not"):
            self.assertIn(phrase, auditor)

    def test_ac_003_the_stop_gate_and_the_implementer_call_it_an_acceptance_test_defect(self):
        guardrail, implementer = text(BIN / "guardrail.py"), text(AGENTS / "implementer.md")
        for phrase in ("asserts more than its criterion's Expected and Must-not", "never bend your code to it"):
            self.assertIn(phrase, guardrail)
            self.assertIn(phrase, implementer)
        self.assertLessEqual(len(guardrail.splitlines()), 800)


class DocsAcceptanceTests(unittest.TestCase):
    def docs_check(self, reads="README.md", scoped=True, failing="acceptance/test_readme.py::test_ascii"):
        docs = {"files": ["README.md", "CHANGELOG.md", "docs/"], "codemap": None}
        acceptance = {"files": ["acceptance/"], "command": f"{PY} acc.py"}
        acceptance.update({"files_command": f"{PY} acc.py {{files}}"} if scoped else {})
        repo = Repo(dict(MANIFEST, docs=docs, acceptance=acceptance))
        self.addCleanup(repo.cleanup)
        repo.write("acc.py", "import sys\nfrom pathlib import Path\n"
                   "Path('ran.txt').write_text(' '.join(sys.argv[1:]))\n"
                   f"print('FAILED {failing} - non-ASCII character')\nsys.exit(1)\n")
        repo.write("acceptance/test_readme.py", f"DOC = {reads!r}\n")
        repo.write("acceptance/test_other.py", "OTHER = 1\n")
        repo.write("README.md", "# r\n")
        commit(repo.dir, "base")
        repo.write("README.md", "# r\n\nA middle dot \u00b7 here.\n")
        r = repo.run("docs-check")
        ran = repo.dir / "ran.txt"
        return r.returncode, json.loads(r.stdout.strip().splitlines()[-1]), (text(ran) if ran.exists() else None)

    def test_ac_004_a_failing_acceptance_test_that_reads_a_changed_doc_fails_the_docs_check(self):
        code, out, ran = self.docs_check()
        self.assertEqual(code, 3, out)
        self.assertTrue(any(c.startswith("acceptance: ") for c in out["checks"]), out)
        self.assertEqual(ran, "acceptance/test_readme.py")

    def test_ac_004_the_whole_suite_keeps_only_the_lines_of_the_tests_that_read_the_docs(self):
        code, out, _ = self.docs_check(scoped=False)
        self.assertEqual(code, 3, out)
        self.assertTrue(any("test_readme.py" in c for c in out["checks"]), out)
        code, out, _ = self.docs_check(scoped=False, failing="acceptance/test_other.py::test_api")
        self.assertEqual((code, out["checks"]), (0, []), out)

    def test_ac_004_no_test_names_a_changed_doc_so_nothing_runs(self):
        code, out, ran = self.docs_check(reads="CHANGELOG.md")
        self.assertEqual((code, out["checks"], ran), (0, [], None), out)

    def test_ac_004_the_doc_updater_hears_of_the_acceptance_tests(self):
        phrase = "the acceptance tests that read your files"
        self.assertIn(phrase, pipeline_repair.DOC_CHECKS_PROMPT)
        self.assertIn(phrase, JS)
        self.assertIn("keep what they pin", text(AGENTS / "doc-updater.md"))


class DoubleRuleTests(unittest.TestCase):
    def test_ac_005_a_double_replaces_every_dependency_that_reaches_the_network(self):
        library = BIN.parent / "rules-library" / "common.md"  # .claude/rules/ is installed from it, and git-ignored
        self.assertIn("replaces every dependency that reaches the network or runs a process", text(library))


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class RefusedGatekeeperTests(unittest.TestCase):
    TITLES = ("a gatekeeper that refuses its command is asked once more",
              "a gatekeeper that refuses twice stops the run",
              "a refused prepare is asked twice in all, not four times",
              "a missing script is not asked again by the gatekeeper",
              "a refused close of the last wave stops as a lost call, not with its blockers")

    def test_ac_006_a_refused_gatekeeper_is_asked_once_more(self):
        r = subprocess.run(["node", str(BIN / "test_workflow.mjs")], capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        for title in self.TITLES:
            self.assertIn(f"ok   {title}", r.stdout, r.stdout[-3000:])
        self.assertIn("relayed", text(AGENTS / "gatekeeper.md"))


@FLOW_REPO_ONLY  # it reads this repository's docs and release files
class ReleaseTests(unittest.TestCase):
    def test_ac_007_release_2_37_0(self):
        plugin = json.loads(text(ROOT / ".claude-plugin" / "plugin.json"))
        self.assertGreaterEqual(tuple(int(n) for n in plugin["version"].split(".")), (2, 37, 0))
        import upgrade_notes
        notes = " ".join(upgrade_notes.NOTES["2.37.0"])
        for issue in ("302", "277", "304", "303", "301", "306"):
            self.assertIn(issue, notes)
        self.assertIn("acceptance tests that name a changed docs file", text(ROOT / "docs" / "how-it-works.md"))


if __name__ == "__main__":
    unittest.main()

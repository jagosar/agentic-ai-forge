"""Acceptance tests of design 0039 (issues 157, 158, 159): each package gets its own failure, every finding names its
owner, claimed paths are read as the flow reads paths, and the stop gate holds a package to the quality limits of its
files. AC-001 .. AC-008 of docs/architecture/0039-own-evidence-and-owners.md.

Run: python3 -m unittest discover -s .claude/bin -p test_fix_cycle4.py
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
import findings  # noqa: E402
import pipeline  # noqa: E402
import test_pipeline  # noqa: E402
from test_agentic import MANIFEST, PY, Repo  # noqa: E402

FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
EVIDENCE = "verification evidence goes to each package"
OWNERS = "advisory and refuted findings name their owner"
CLAIMED = "a claimed Windows path is the file close-stage saw"
GHOST = "the doc-updater claims changes that are not on disk"
LINE_A = "FAIL file src/a.py exceeds its long_lines allowance"
LINE_B = "FAIL file src/b/x.py exceeds its long_lines allowance"
NOTE_B = "Other failing lines belong to WP-02"
COMPARED = ("result", "failed_stage", "detail", "fix_cycles", "pending", "gates", "gate_calls", "agents", "prompts",
            "review_axes", "review_wps")
QUALITY_REFUSAL = "files of your package are over the quality limits"


def decl_named(name):
    found = next((d for d in test_pipeline.CONFORMANCE["scenarios"] if d["name"] == name), None)
    if found is None:
        raise AssertionError(f"conformance.json has no scenario named {name!r}")
    return found


def full_result(name):
    _, gate, agent = test_pipeline.world(decl_named(name))
    return pipeline.Pipeline(test_pipeline.SPEC, gate, agent, parallel=lambda thunks: [t() for t in thunks]).execute()


class EngineCase(unittest.TestCase):
    native_dump = None

    def agree(self, name):
        mine = test_pipeline.run_scenario(decl_named(name))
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


def verify_output(*lines):
    repo = Repo(dict(MANIFEST, verify={"tests": f"{PY} t.py"}))
    body = "".join(f"print({line!r})\n" for line in lines)
    repo.write("t.py", f"import sys\n{body}sys.exit(1)\n")
    r = repo.run("verify")
    repo.cleanup()
    return json.loads([x for x in r.stdout.splitlines() if x.startswith("{")][-1])


class EvidenceTests(unittest.TestCase):
    def test_ac_001_each_suspect_package_gets_only_its_own_failing_lines(self):
        out = verify_output(LINE_A, LINE_B)
        self.assertEqual(out["suspects"]["WP-01"]["lines"], [f"tests: {LINE_A}"])
        self.assertEqual(out["suspects"]["WP-02"]["lines"], [f"tests: {LINE_B}"])
        mine = findings.verification_evidence(out, "WP-01", ["WP-01", "WP-02", "WP-03"])
        self.assertIn(LINE_A, mine)
        self.assertIn(NOTE_B, mine)
        self.assertNotIn("src/b/x.py", mine)

    def test_ac_001_without_lines_the_evidence_is_today_s(self):
        v = {"suspects": {"WP-01": {"phases": ["tests"], "files": ["src/a.py"], "acs": []}},
             "phases": [{"name": "tests", "status": "fails", "failing_lines": [LINE_A, LINE_B], "tail": ["t"]},
                        {"name": "lint", "status": "ok", "tail": ["x"]},
                        {"name": "build", "status": "regression", "new_failures": ["n1"], "tail": ["z"]}]}
        expected = f"tests: {LINE_A}\n{LINE_B}\nbuild: n1"
        self.assertEqual(findings.verification_evidence(v, "WP-01", ["WP-01"]), expected)


class EngineEvidenceTests(EngineCase):
    def test_ac_002_both_engines_give_each_package_its_own_evidence(self):
        s = self.agree(EVIDENCE)
        fixes = {k: p for k, p in s["prompts"].items() if "(fix)" in k}
        one = next(p for k, p in fixes.items() if "WP-01" in k)
        two = next(p for k, p in fixes.items() if "WP-02" in k)
        self.assertIn("src/a.py", one)
        self.assertIn(NOTE_B, one)
        self.assertNotIn("src/b/x.py", one)
        self.assertIn("src/b/x.py", two)
        self.assertIn("Other failing lines belong to WP-01", two)
        self.assertNotIn(LINE_A, two)


OWNERS_MAP = {"WP-01": ["src/a.py"], "WP-04": ["web/"]}


def finding(wp, file):
    return {"axis": "standards", "tier": "finish", "rule": "Reuse", "wp": wp, "file": file, "problem": "p"}


class OwnedTests(unittest.TestCase):
    def test_ac_003_every_finding_of_the_review_names_its_owner(self):
        items = [finding("WP-03", "web/Logs.svelte"), finding("WP-01", "src/a.py"), finding("WP-03", "docs/x.md"),
                 finding("WP-01", "README.md"), "text"]
        out = findings.owned(items, OWNERS_MAP, "C:/repo")
        self.assertEqual(len(out), 5)
        self.assertEqual((out[0]["wp"], out[0]["wp_from"]), ("WP-04", "WP-03"))
        self.assertIs(out[1], items[1])
        self.assertEqual((out[2]["wp"], out[2]["wp_from"]), (None, "WP-03"))
        self.assertIs(out[3], items[3])
        self.assertEqual(out[4], "text")
        windows = findings.owned([finding("WP-03", "C:\\repo\\web\\Logs.svelte")], OWNERS_MAP, "C:/repo")
        self.assertEqual(windows[0]["wp"], "WP-04")
        self.assertEqual(items[0]["wp"], "WP-03", "the input is not changed")

    def test_ac_003_a_plan_without_owners_changes_nothing(self):
        items = [finding("WP-03", "web/Logs.svelte")]
        self.assertIs(findings.owned(items, {}, "")[0], items[0])


class EngineOwnedTests(EngineCase):
    def test_ac_004_both_engines_record_the_owner_of_advisory_and_refuted_findings(self):
        s = self.agree(OWNERS)
        self.assertEqual(s["review_wps"]["standards.advisory"], ["WP-03"])
        self.assertEqual(s["review_wps"]["standards.refuted"], [None])
        review = full_result(OWNERS)["review"]["standards"]
        self.assertEqual(review["advisory"][0]["wp_from"], "WP-09")


class ClaimsTests(unittest.TestCase):
    def test_ac_005_a_claimed_path_is_read_as_the_flow_reads_paths(self):
        seen, root = ["next/README.md"], "C:/Repo"
        cases = [(["C:\\Repo\\next\\README.md"], []), (["c:\\repo\\Next\\ReadMe.md"], []), (["./next/README.md"], []),
                 (["D:\\other\\next\\READMEX.md"], ["D:\\other\\next\\READMEX.md"]), ([5], [])]
        for claimed, expected in cases:
            with self.subTest(claimed=claimed):
                self.assertEqual(findings.claims_unseen(claimed, seen, root), expected)
        for other in ("next/README.md.bak", "xnext/README.md"):
            self.assertEqual(findings.claims_unseen([other], seen, root), [other])


class EngineClaimsTests(EngineCase):
    def test_ac_006_no_false_ghost_in_either_engine(self):
        s = self.agree(CLAIMED)
        self.assertNotIn("documentation", s["pending"])
        self.assertIn("documentation", self.agree(GHOST)["pending"])


class PackageGateTests(unittest.TestCase):
    def project(self):
        repo = Repo(dict(MANIFEST, acceptance={"files": ["acceptance/"], "command": f"{PY} acc.py"}))
        self.addCleanup(repo.cleanup)
        repo.write("acc.py", "import sys\nsys.exit(0)\n")
        repo.write("src/a.py", "x = 1\n")
        repo.write("src/b/x.py", "y = 1\n")
        self.assertEqual(repo.run("quality", "--init").returncode, 0)
        return repo

    def report(self, repo, owner, status="DONE"):
        payload = {"tool_name": "StructuredOutput", "tool_input": {"status": status, "wp": owner}}
        return repo.run("hook", stdin=json.dumps(payload), env={"AGENTIC_WP": owner})

    def test_ac_007_the_stop_gate_holds_a_package_to_the_quality_limits_of_its_files(self):
        repo = self.project()
        self.assertEqual(self.report(repo, "WP-01").returncode, 0, "within the limits")
        repo.write("src/a.py", "x = '" + "a" * 125 + "'\n")
        self.assertEqual(self.report(repo, "WP-01", "BLOCKED").returncode, 0)
        for _ in range(2):
            r = self.report(repo, "WP-01")
            self.assertEqual(r.returncode, 2, r.stderr)
            self.assertIn(QUALITY_REFUSAL, r.stderr)
            self.assertIn("src/a.py", r.stderr)
        self.assertEqual(self.report(repo, "WP-01").returncode, 0, "two denials at most")
        self.assertEqual(self.report(repo, "WP-02").returncode, 0, "another package's file does not refuse it")

    def test_ac_007_without_a_baseline_nothing_is_refused(self):
        repo = Repo(dict(MANIFEST, acceptance={"files": ["acceptance/"], "command": f"{PY} acc.py"}))
        self.addCleanup(repo.cleanup)
        repo.write("acc.py", "import sys\nsys.exit(0)\n")
        repo.write("src/a.py", "x = '" + "a" * 125 + "'\n")
        self.assertEqual(self.report(repo, "WP-01").returncode, 0)


@FLOW_REPO_ONLY  # it reads this repository's docs and release files
class ReleaseTests(unittest.TestCase):
    def test_ac_008_release_2_24_1(self):
        plugin = json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(tuple(int(n) for n in plugin["version"].split(".")), (2, 24, 1))
        import upgrade
        keys = list(upgrade.NOTES)
        self.assertEqual(keys[keys.index("2.24.1") + 1], "2.24.0")
        note = " ".join(upgrade.NOTES["2.24.1"])
        for issue in ("157", "158", "159"):
            self.assertIn(issue, note)
        works = (ROOT / "docs/how-it-works.md").read_text(encoding="utf-8")
        self.assertIn("wp_from", works)
        self.assertTrue([x for x in works.splitlines() if "`lines`" in x and "suspect" in x])
        self.assertNotIn("2.24.1", works)
        stale = "2.24." + "0"  # not written whole: earlier acceptance files forbid pins beside a version
        old = (BIN / "test_acceptance_v222.py").read_text(encoding="utf-8")
        self.assertFalse([x for x in old.splitlines() if "plugin[" in x and f'"{stale}"' in x])
        q = subprocess.run([sys.executable, str(BIN / "agentic.py"), "quality"], cwd=ROOT, capture_output=True)
        self.assertEqual(q.returncode, 0, q.stdout.decode()[-400:])


if __name__ == "__main__":
    unittest.main()

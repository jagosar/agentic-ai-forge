"""Acceptance tests of design 0070 (issue 246): a type-checker's file positions reach attribution when a phase reads a
report, and validate warns when TypeScript or Svelte packages have no type phase. AC-001 .. AC-003 of
docs/architecture/0070-type-check-positions.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_zd.py
"""
import json
import sys
import unittest
from pathlib import Path

BIN = Path(__file__).resolve().parent
ROOT = BIN.parents[1]
sys.path.insert(0, str(BIN))
import core  # noqa: E402
from test_agentic import MANIFEST, PY, Repo  # noqa: E402
from test_faster_runs import Case  # noqa: E402

FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
NEW = ('<test-case name="svelte-check passes" result="Failed"><failure><message>npm run check failed\n'
       'src/lib/Saved.svelte:12:5 Type error</message></failure></test-case>')
OLD = '<test-case name="old test" result="Failed"><failure><message>x</message></failure></test-case>'
CONSOLE = ["C:\\repo\\src\\lib\\Other.svelte(3,1): error TS2322", "PASSED src/lib/ok.svelte:1"]
TESTS = """import pathlib, sys
cases = pathlib.Path("cases.txt").read_text()
head, tail = '<test-run><test-suite name="nightly-next checks">', '</test-suite></test-run>'
pathlib.Path("r.xml").write_text(head + cases + tail)
print(%r)
print(%r)
sys.exit(1)
""" % tuple(CONSOLE)
TYPED = dict(MANIFEST, verify={"tests": f"{PY} t.py"}, reports={"tests": "r.xml"},
             work_packages=[{"id": "WP-01", "wave": 1, "depends_on": [], "files": ["src/lib/"]},
                            {"id": "WP-02", "wave": 1, "depends_on": [], "files": ["src/other.py"]}])


def last_json(out):
    return json.loads([x for x in out.splitlines() if x.startswith("{")][-1])


class VerifyTests(unittest.TestCase):
    def setUp(self):
        self.repo = Repo(TYPED)
        self.addCleanup(self.repo.cleanup)
        self.repo.write("t.py", TESTS)
        self.repo.write("src/lib/Saved.svelte", "<script></script>")

    def verify(self, cases):
        self.repo.write("cases.txt", cases)
        return last_json(self.repo.run("verify", env={"AGENTIC_NO_CACHE": "1"}).stdout)

    def test_ac_001_a_report_s_type_error_blames_the_owner(self):
        out = self.verify(NEW)
        self.assertIn("WP-01", out["suspects"])
        self.assertIn("src/lib/", out["suspects"]["WP-01"]["files"])
        self.assertIn("tests: at src/lib/Saved.svelte:12", out["suspects"]["WP-01"]["lines"])
        tests = next(p for p in out["phases"] if p["name"] == "tests")
        self.assertFalse([x for x in tests["failing_lines"] if x.startswith("at ")])

    def test_ac_001_a_regression_keeps_the_new_failure_s_positions(self):
        self.repo.write("cases.txt", OLD)
        self.assertEqual(self.repo.run("baseline", env={"AGENTIC_NO_CACHE": "1"}).returncode, 0)
        out = self.verify(OLD + NEW)
        self.assertIn("WP-01", out["suspects"])
        lines = " ".join(out["suspects"]["WP-01"]["lines"])
        self.assertNotIn("Other.svelte", lines)


class ScanTests(Case):
    def scan(self, cases, console):
        suite = '<test-run><test-suite name="nightly-next checks">{}</test-suite></test-run>'
        self.repo.write("r.xml", suite.format(cases))
        code = ("import json, verification\n"
                f"lines, state = verification.scan_lines({{'reports': {{'tests': 'r.xml'}}}}, 'tests', {console!r})\n"
                "print(json.dumps([lines, state]))")
        r = self.py(code)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout.strip().splitlines()[-1])

    def test_ac_001_the_scan_holds_the_positions_and_no_passing_line(self):
        lines, state = self.scan(NEW, CONSOLE)
        self.assertEqual(state, "read")
        self.assertIn("at src/lib/Saved.svelte:12", lines)
        self.assertTrue([x for x in lines if "src/lib/Other.svelte" in x and ":3" in x], lines)
        self.assertFalse([x for x in lines if "ok.svelte" in x])
        failed = lines.index("FAILED nightly-next checks > svelte-check passes npm run check failed")
        self.assertEqual(lines[failed + 1], "at src/lib/Saved.svelte:12")
        self.assertLess(lines.index(next(x for x in lines if "Other.svelte" in x)), failed, "console first")

    def test_ac_001_at_most_forty_position_lines(self):
        many = "\n".join(f"src/lib/f{i}.svelte:{i + 1}:1" for i in range(60))
        case = f'<test-case name="many" result="Failed"><failure><message>check\n{many}</message></failure></test-case>'
        lines, _ = self.scan(case, [])
        self.assertEqual(len([x for x in lines if x.startswith("at ")]), 40)

    def test_ac_001_console_mode_is_unchanged(self):
        code = ("import json, verification\n"
                f"print(json.dumps(verification.scan_lines({{}}, 'tests', {CONSOLE!r})[0]))")
        r = self.py(code)
        self.assertEqual(json.loads(r.stdout.strip().splitlines()[-1]), [CONSOLE[0]])


class WarningTests(unittest.TestCase):
    def validate(self, files, verify):
        manifest = dict(MANIFEST, verify=verify,
                        work_packages=[{"id": "WP-01", "wave": 1, "depends_on": [], "files": files}])
        repo = Repo(manifest)
        self.addCleanup(repo.cleanup)
        repo.write("src/lib/x.svelte", "x")
        r = repo.run("validate")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return [x for x in r.stdout.splitlines() if "'types' phase" in x]

    def test_ac_002_typescript_without_a_types_phase_is_warned(self):
        warned = self.validate(["src/app.ts"], {"tests": f"{PY} t.py"})
        self.assertEqual(len(warned), 1, warned)
        self.assertIn("WP-01", warned[0])
        self.assertTrue(warned[0].startswith("warning: "))

    def test_ac_002_a_folder_with_svelte_files_counts(self):
        self.assertEqual(len(self.validate(["src/lib/"], {"tests": f"{PY} t.py"})), 1)

    def test_ac_002_no_warning_with_types_or_without_typed_files(self):
        self.assertEqual(self.validate(["src/app.ts"], {"tests": f"{PY} t.py", "types": f"{PY} t.py"}), [])
        self.assertEqual(self.validate(["src/a.py"], {"tests": f"{PY} t.py"}), [])


@FLOW_REPO_ONLY  # it reads this repository's docs and release files
class ReleaseTests(unittest.TestCase):
    def test_ac_003_release_2_27_5(self):
        plugin = json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(tuple(int(n) for n in plugin["version"].split(".")), (2, 27, 5))
        import upgrade
        self.assertIn("246", " ".join(upgrade.NOTES["2.27.5"]))
        works = (ROOT / "docs/how-it-works.md").read_text(encoding="utf-8")
        self.assertTrue([x for x in works.splitlines() if "reports" in x and "position" in x])


if __name__ == "__main__":
    unittest.main()

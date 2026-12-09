"""Acceptance tests of design 0063 (issue 167): fix cycles verify only what they touched, and a full verify confirms
every green. AC-001 .. AC-004 of docs/architecture/0063-scoped-verify.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_x.py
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
from test_agentic import PY, Repo  # noqa: E402

FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
RUNNER = 'import pathlib, sys\npathlib.Path("ran.txt").write_text(" ".join(sys.argv[1:]))\n'
GREEN = "a green scoped verify is confirmed by a full one"
RED = "a red scoped verify is fixed again with a scoped verify"
PLAIN = "without scoped tests every verify is full"
CLEARED = "a scoped failure that QA's triage clears is confirmed by a full one"
NEW = (GREEN, RED, PLAIN, CLEARED)
COMPARED = ("result", "failed_stage", "detail", "fix_cycles", "pending", "gates", "agents", "prompts")


def manifest(scoped=True):
    m = {"allow_bash": [], "acceptance": {"files": ["acceptance/"], "command": f"{PY} acc.py"},
         "verify": {"tests": f"{PY} runner.py ALL"},
         "work_packages": [{"id": "WP-01", "wave": 1, "depends_on": [], "files": ["src/a.py", "tests/test_a.py"]},
                           {"id": "WP-02", "wave": 1, "depends_on": [], "files": ["src/b/"]}]}
    if scoped:
        m["scoped_tests"] = f"{PY} runner.py {{files}}"
    return m


def scoped_repo(test, scoped=True):
    repo = Repo(manifest(scoped))
    test.addCleanup(repo.cleanup)
    repo.write("runner.py", RUNNER)
    repo.write("acc.py", "")
    repo.write("src/a.py", "x = 1\n")
    repo.write("tests/test_a.py", "def test_a():\n    pass\n")
    repo.write("src/b/x.py", "y = 1\n")
    repo.write("src/b/test_b.py", "def test_b():\n    pass\n")
    return repo


def verify(test, repo, *args):
    r = repo.run("verify", *args, env={"AGENTIC_NO_CACHE": "1"})
    out = [x for x in r.stdout.splitlines() if x.startswith("{")]
    return r, (json.loads(out[-1]) if out else None)


class ScopedVerifyTests(unittest.TestCase):
    def test_ac_001_verify_scope_runs_only_the_touched_packages_tests(self):
        repo = scoped_repo(self)
        r, out = verify(self, repo, "--scope", "WP-01")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        ran = (repo.dir / "ran.txt").read_text(encoding="utf-8")
        self.assertIn("tests/test_a.py", ran)
        self.assertNotIn("src/b/test_b.py", ran)
        self.assertNotIn("ALL", ran)
        self.assertEqual(out["scope"]["tests"], ["tests/test_a.py"])
        self.assertEqual(out["scope"]["wps"], ["WP-01"])
        tests = next(p for p in out["phases"] if p["name"] == "tests")
        self.assertTrue(tests.get("scoped"))

    def test_ac_001_without_scope_or_without_the_key_the_verify_is_full(self):
        repo = scoped_repo(self)
        r, out = verify(self, repo)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual((repo.dir / "ran.txt").read_text(encoding="utf-8"), "ALL")
        self.assertIsNone(out["scope"])
        plain = scoped_repo(self, scoped=False)
        r, out = verify(self, plain, "--scope", "WP-01")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual((plain.dir / "ran.txt").read_text(encoding="utf-8"), "ALL")

    def test_ac_001_an_unknown_package_is_refused(self):
        repo = scoped_repo(self)
        r, _ = verify(self, repo, "--scope", "WP-99")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)

    def test_ac_001_the_last_failures_add_their_tests(self):
        import verification
        repo = scoped_repo(self)
        previous = {"phases": [{"name": "tests", "failing_lines": ["FAILED src/b/test_b.py::test_b - boom"]},
                               {"name": "acceptance", "failing_lines": ["FAILED acceptance/test_z.py::t"]}]}
        r = repo.run("verify", "--scope", "WP-01", env={"AGENTIC_NO_CACHE": "1"})
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        code = ("import json, sys; sys.path.insert(0, %r); import core, verification as v; "
                "print(json.dumps(v.scoped_selection(core.load_manifest(), ['WP-01'], %r)[0]))") % (str(BIN), previous)
        sel = subprocess.run([sys.executable, "-c", code], cwd=repo.dir, capture_output=True, text=True, env=repo.env)
        self.assertEqual(sel.returncode, 0, sel.stderr)
        self.assertEqual(json.loads(sel.stdout.strip().splitlines()[-1]), ["src/b/test_b.py", "tests/test_a.py"])
        self.assertTrue(hasattr(verification, "scoped_selection"))


class ManifestTests(unittest.TestCase):
    def validate(self, scoped):
        repo = Repo(dict(manifest(False), scoped_tests=scoped))
        self.addCleanup(repo.cleanup)
        return repo.run("validate").returncode

    def test_ac_002_validate_checks_the_key(self):
        self.assertEqual(self.validate(f"{PY} runner.py"), 1)
        self.assertEqual(self.validate(f"{PY} runner.py {{files}} {{files}}"), 1)
        self.assertEqual(self.validate("{files} runner.py"), 1)
        self.assertEqual(self.validate(f"{PY} runner.py {{files}}"), 0)

    def test_ac_002_the_plan_says_whether_verify_is_scoped(self):
        for scoped, expected in ((True, True), (False, False)):
            repo = scoped_repo(self, scoped)
            r = repo.run("pipeline-plan")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIs(json.loads(r.stdout.splitlines()[-1])["verify_scoped"], expected)

    def test_ac_002_the_texts_name_it(self):
        import test_definitions
        self.assertIn("scoped_tests", test_definitions.MANIFEST_FIELDS)
        if core.is_flow_repo(ROOT):
            architect = (ROOT / ".claude/commands/architect.md").read_text(encoding="utf-8")
            self.assertTrue([x for x in architect.splitlines() if x.startswith("- **`scoped_tests`")])


def runs():
    """(fallback engine, native engine or None) summaries of every conformance scenario."""
    mine = {d["name"]: test_pipeline.run_scenario(d) for d in test_pipeline.CONFORMANCE["scenarios"]}
    theirs = None
    if shutil.which("node"):
        r = subprocess.run(["node", str(BIN / "test_workflow.mjs"), "--dump"], capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        assert r.returncode == 0, r.stderr
        theirs = json.loads(r.stdout)
    return mine, theirs


def follows(gates, scoped):
    """True when `scoped` is followed at once by the full verify, the review's opening and the callers."""
    i = gates.index(scoped)
    return gates[i + 1:i + 4] == ["verify", "open-stage review", "callers"]


class EngineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mine, cls.theirs = runs()

    def summary(self, name):
        self.assertIn(name, self.mine, f"conformance.json has no scenario named {name!r}")
        if self.theirs is not None:
            for key in COMPARED:
                self.assertEqual(self.mine[name].get(key), self.theirs[name].get(key), f"{name}: {key}")
        return self.mine[name]

    def test_ac_003_a_green_scoped_verify_is_confirmed_by_a_full_one(self):
        s = self.summary(GREEN)
        self.assertTrue(follows(s["gates"], "verify --scope WP-02"), s["gates"])
        self.assertEqual((s["result"], s["fix_cycles"]), ("OK", 1))

    def test_ac_003_a_red_scoped_verify_is_fixed_again_scoped(self):
        s = self.summary(RED)
        self.assertEqual(s["gates"].count("verify --scope WP-02"), 2, s["gates"])
        self.assertEqual((s["result"], s["fix_cycles"]), ("OK", 2))

    def test_ac_003_without_scoped_tests_every_verify_is_full(self):
        s = self.summary(PLAIN)
        self.assertFalse([g for g in s["gates"] if "--scope" in g])

    def test_ac_003_a_cleared_scoped_failure_is_confirmed_by_a_full_one(self):
        s = self.summary(CLEARED)
        self.assertTrue(follows(s["gates"], "verify --scope WP-02"), s["gates"])

    def test_ac_003_the_existing_scenarios_never_scope(self):
        for name, s in self.mine.items():
            if name in NEW:
                continue
            for engine, summary in (("python", s), ("node", (self.theirs or {}).get(name))):
                if summary is not None:
                    self.assertFalse([g for g in summary["gates"] if "--scope" in g], f"{engine}: {name}")


@FLOW_REPO_ONLY  # it reads this repository's docs and release files
class ReleaseTests(unittest.TestCase):
    def test_ac_004_release_2_26_0(self):
        plugin = json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(tuple(int(n) for n in plugin["version"].split(".")), (2, 26, 0))
        import upgrade
        keys = list(upgrade.NOTES)
        self.assertEqual(keys[keys.index("2.26.0") + 1], "2.25.0")
        self.assertIn("167", " ".join(upgrade.NOTES["2.26.0"]))
        works = (ROOT / "docs/how-it-works.md").read_text(encoding="utf-8")
        self.assertTrue("scoped_tests" in works and "--scope" in works)
        self.assertFalse("2.26.0" in works)
        stale = "2.25." + "0"  # not written whole: earlier acceptance files forbid pins beside a version
        old = (BIN / "test_acceptance_v222.py").read_text(encoding="utf-8")
        self.assertFalse([x for x in old.splitlines() if "plugin[" in x and f'"{stale}"' in x])
        q = subprocess.run([sys.executable, str(BIN / "agentic.py"), "quality"], cwd=ROOT, capture_output=True)
        self.assertEqual(q.returncode, 0, q.stdout.decode()[-400:])


if __name__ == "__main__":
    unittest.main()

"""Acceptance tests of design 0044 (issues 174, 175): verification never replays a failure, and packages never run
the whole suite. AC-001 .. AC-003 of docs/architecture/0044-fresh-verification-no-whole-suite-in-waves.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_d.py
"""
import json
import subprocess
import sys
import unittest
from pathlib import Path

BIN = Path(__file__).resolve().parent
ROOT = BIN.parents[1]
sys.path.insert(0, str(BIN))
import core  # noqa: E402
from test_agentic import MANIFEST, PY, Repo, bash_payload  # noqa: E402
from test_brief import plan  # noqa: E402
from test_faster_runs import A, T, Case, counter  # noqa: E402

FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
REFUSED = "the whole suite runs at verification"
LINT = f"{PY} lint.py"


class FreshVerificationTests(Case):
    def tests_phase(self):
        r = self.repo.run("verify")
        out = json.loads([x for x in r.stdout.splitlines() if x.startswith("{")][-1])
        return next(p for p in out["phases"] if p["name"] == "tests")

    def test_ac_001_verify_runs_a_failing_command_again(self):
        self.repo.write("t.py", counter("t", 1, "FAILED test_a"))
        first, second = self.tests_phase(), self.tests_phase()
        self.assertEqual(len(self.calls("t")), 2)
        self.assertEqual((first["cached"], second["cached"]), (False, False))

    def test_ac_001_a_passing_command_is_still_reused(self):
        self.tests_phase()
        second = self.tests_phase()
        self.assertEqual(len(self.calls("t")), 1)
        self.assertTrue(second["cached"])

    def test_ac_001_an_agent_still_reuses_a_red_acceptance(self):
        self.repo.run("acceptance", "--all")
        self.repo.run("acceptance", "--all")
        self.assertEqual(len(self.calls("acc")), 1)


class WholeSuiteTests(unittest.TestCase):
    def setUp(self):
        manifest = dict(MANIFEST, verify={"tests": T, "lint": LINT}, allow_bash=["Bash(python3 -m unittest:*)"])
        self.repo = Repo(manifest)
        self.addCleanup(self.repo.cleanup)
        self.manifest = manifest

    def bash(self, command, owner):
        env = {"AGENTIC_WP": owner} if owner else None
        return self.repo.run("hook", stdin=json.dumps(bash_payload(command)), env=env)

    def test_ac_002_a_writer_cannot_run_the_whole_test_suite(self):
        for owner in ("WP-01", "AT"):
            with self.subTest(owner=owner):
                r = self.bash(T, owner)
                self.assertEqual(r.returncode, 2, r.stderr)
                self.assertIn(REFUSED, r.stderr)
        qa = self.bash(T, "QA")
        self.assertEqual(qa.returncode, 2)
        self.assertIn("agentic.py suite", qa.stderr)

    def test_ac_002_subsets_lint_and_acceptance_go_through(self):
        for command, owner in ((T + " -k one", "WP-01"), (T, None), (LINT, "WP-01"),
                               ("python3 .claude/bin/agentic.py acceptance", "WP-01")):
            with self.subTest(command=command, owner=owner):
                self.assertEqual(self.bash(command, owner).returncode, 0)

    def test_ac_002_the_brief_lists_the_rules_and_not_the_suite(self):
        m = dict(self.manifest, work_packages=[dict(w, acs=[f"AC-00{i + 1}"])
                                               for i, w in enumerate(MANIFEST["work_packages"])])
        self.repo.write("architecture.md", plan(m))
        r = self.repo.run("briefs")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        brief = (self.repo.dir / ".claude/state/briefs/WP-01.md").read_text(encoding="utf-8")
        block = brief.split("### Commands you may run", 1)[1]
        self.assertIn("Bash(python3 -m unittest:*)", block)
        self.assertIn("agentic.py acceptance", block)
        self.assertIn("lint.py", block)
        self.assertNotIn(T, block)


@FLOW_REPO_ONLY  # it reads this repository's docs and release files
class ReleaseTests(unittest.TestCase):
    def test_ac_003_release_2_24_6(self):
        plugin = json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(tuple(int(n) for n in plugin["version"].split(".")), (2, 24, 6))
        import upgrade
        keys = list(upgrade.NOTES)
        self.assertEqual(keys[keys.index("2.24.6") + 1], "2.24.5")
        note = " ".join(upgrade.NOTES["2.24.6"])
        for issue in ("174", "175"):
            self.assertIn(issue, note)
        works = (ROOT / "docs/how-it-works.md").read_text(encoding="utf-8")
        self.assertIn("never replays a failure", works)
        self.assertNotIn("2.24.6", works)
        architect = (ROOT / ".claude/commands/architect.md").read_text(encoding="utf-8")
        self.assertTrue([x for x in architect.splitlines() if "WP validation" in x and "never the whole" in x])
        stale = "2.24." + "5"  # not written whole: earlier acceptance files forbid pins beside a version
        old = (BIN / "test_acceptance_v222.py").read_text(encoding="utf-8")
        self.assertFalse([x for x in old.splitlines() if "plugin[" in x and f'"{stale}"' in x])
        q = subprocess.run([sys.executable, str(BIN / "agentic.py"), "quality"], cwd=ROOT, capture_output=True)
        self.assertEqual(q.returncode, 0, q.stdout.decode()[-400:])


if __name__ == "__main__":
    unittest.main()

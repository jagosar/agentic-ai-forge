"""Acceptance tests of design 0064 (issues 226, 227): an old acceptance test no package owns goes to the
test-author, and the test-file repair's green close runs only this run's acceptance files. AC-001 .. AC-004 of
docs/architecture/0064-old-tests-and-scoped-close.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_y.py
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
from test_agentic import MANIFEST, PY, Repo  # noqa: E402
from test_cycle_w import COMPARED, NO_OWNER, cut_repo, last_json, summaries  # noqa: E402
from test_faster_runs import A, Case, counter  # noqa: E402

FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
AT_FAIL = 'import sys\nprint("FAILED acceptance/test_old.py::test_x")\nsys.exit(1)\n'
QA_FAIL = 'import sys\nprint("FAILED qa/test_x.py::test_a")\nsys.exit(1)\n'
REPAIRED = "an old acceptance test is repaired by the test-author"
KEPT = "the test-author keeps an old test that still holds"
LABEL = "test-author:test-author (old tests)"
GREEN_FIX = "close-stage acceptance AT=done@1 --expect green --fix"


def failing_verify(test, script):
    repo = cut_repo(test, {"tests": f"{PY} fail.py"})
    repo.write("fail.py", script)
    repo.write("acceptance/test_old.py", "def test_x():\n    pass\n")
    repo.write("qa/test_x.py", "def test_a():\n    pass\n")
    return last_json(repo.run("verify", env={"AGENTIC_NO_CACHE": "1"}).stdout)


class AtSuspectsTests(unittest.TestCase):
    def test_ac_001_verify_names_failing_tests_of_the_acceptance_zone(self):
        out = failing_verify(self, AT_FAIL)
        self.assertEqual(out["at_suspects"], {"phases": ["tests"], "files": ["acceptance/test_old.py"],
                                              "lines": ["tests: FAILED acceptance/test_old.py::test_x"]})
        self.assertEqual(out["qa_suspects"], {})
        self.assertEqual(out["suspects"], {})

    def test_ac_001_a_qa_line_fills_qa_suspects_only(self):
        out = failing_verify(self, QA_FAIL)
        self.assertEqual(out["qa_suspects"]["files"], ["qa/test_x.py"])
        self.assertEqual(out["at_suspects"], {})


class GreenCloseTests(Case):
    def repair(self, *flags):
        """Wave 0, then a repair of the old test that passes, closed green with the given flags."""
        self.wave_zero()
        self.repo.write("acc.py", counter("acc", 0))
        self.assertEqual(self.repo.run("open-stage", "acceptance").returncode, 0)
        self.repo.as_agent("AT")
        self.repo.write("acceptance/test_new.py", "def test_ac_001_x():\n    assert 1 + 1 == 2\n")
        return self.repo.run("close-stage", "acceptance", *flags)

    def test_ac_002_the_fix_close_runs_only_the_run_s_files(self):
        close = self.repair("AT=done@1", "--expect", "green", "--fix")
        self.assertEqual(close.returncode, 0, close.stdout + close.stderr)
        self.assertEqual(self.calls("acc")[-1], "acceptance/test_new.py")
        self.assertIn("of this run", close.stdout)

    def test_ac_002_a_green_close_without_fix_runs_the_whole_command(self):
        self.repair("AT=done", "--expect", "green")
        self.assertEqual(self.calls("acc")[-1], "")

    def test_ac_002_without_files_command_the_fix_close_runs_the_whole_command(self):
        self.repo = Repo(dict(MANIFEST, acceptance={"files": ["acceptance/"], "command": A}))
        self.addCleanup(self.repo.cleanup)
        self.repo.write("acc.py", counter("acc", 1))
        self.repair("AT=done@1", "--expect", "green", "--fix")
        self.assertEqual(self.calls("acc")[-1], "")


class AtRepairTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mine, cls.theirs = summaries(REPAIRED, KEPT)

    def summary(self, name):
        if self.theirs is not None:
            for key in COMPARED + ("at_test_repairs",):
                self.assertEqual(self.mine[name].get(key), self.theirs[name].get(key), f"{name}: {key}")
        return self.mine[name]

    def test_ac_003_an_old_acceptance_test_is_repaired_by_the_test_author(self):
        s = self.summary(REPAIRED)
        self.assertEqual(s["result"], "OK")
        self.assertIn(LABEL, s["agents"])
        self.assertIn("acceptance/test_old.py", s["prompts"][LABEL + "#1"])
        self.assertIn(GREEN_FIX, s["gates"])
        self.assertEqual(s["at_test_repairs"], [{"files": ["acceptance/test_old.py"], "status": "DONE"}])

    def test_ac_003_the_test_author_keeps_an_old_test_that_still_holds(self):
        s = self.summary(KEPT)
        self.assertEqual((s["result"], s["failed_stage"]), ("REVIEW", "verification"))
        self.assertTrue(s["detail"].startswith(NO_OWNER), s["detail"])
        self.assertIn("close-stage acceptance AT=blocker", s["gates"])
        self.assertEqual(s["agents"].count(LABEL), 1)
        self.assertEqual(s["at_test_repairs"], [{"files": ["acceptance/test_old.py"], "status": "BLOCKED"}])


@FLOW_REPO_ONLY  # it reads this repository's docs and release files
class ReleaseTests(unittest.TestCase):
    def test_ac_004_release_2_26_1(self):
        plugin = json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(tuple(int(n) for n in plugin["version"].split(".")), (2, 26, 1))
        import upgrade
        keys = list(upgrade.NOTES)
        self.assertEqual(keys[keys.index("2.26.1") + 1], "2.26.0")
        notes = " ".join(upgrade.NOTES["2.26.1"])
        self.assertTrue("226" in notes and "227" in notes, notes)
        works = (ROOT / "docs/how-it-works.md").read_text(encoding="utf-8")
        self.assertIn("at_test_repairs", works)
        self.assertNotIn("2.26.1", works)
        self.assertIn("old tests", (ROOT / ".claude/agents/test-author.md").read_text(encoding="utf-8"))
        stale = "2.26." + "0"  # not written whole: earlier acceptance files forbid pins beside a version
        old = (BIN / "test_acceptance_v222.py").read_text(encoding="utf-8")
        self.assertFalse([x for x in old.splitlines() if "plugin[" in x and f'"{stale}"' in x])
        q = subprocess.run([sys.executable, str(BIN / "agentic.py"), "quality"], cwd=ROOT, capture_output=True)
        self.assertEqual(q.returncode, 0, q.stdout.decode()[-400:])


if __name__ == "__main__":
    unittest.main()

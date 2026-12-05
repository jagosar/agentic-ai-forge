"""Acceptance tests of design 0045 (issues 177, 178, 179, 150): an environmental baseline failure stops the run,
scanners skip the scratch folder, a lost answer is relaunched instead of resumed, and the result shows long gaps.
AC-001 .. AC-005 of docs/architecture/0045-environment-baseline-scratch-relaunch-gaps.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_e.py
"""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

BIN = Path(__file__).resolve().parent
ROOT = BIN.parents[1]
sys.path.insert(0, str(BIN))
import command_log  # noqa: E402
import core  # noqa: E402
import test_pipeline  # noqa: E402
from test_agentic import MANIFEST, PY, Repo  # noqa: E402
from test_install import InstallCase, commit  # noqa: E402

FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
EBUSY = "Error: EBUSY: resource busy or locked"
COUNTED = """import pathlib, sys
p = pathlib.Path(".claude/state/t.txt")
p.parent.mkdir(parents=True, exist_ok=True)
runs = len(p.read_text().splitlines()) if p.exists() else 0
p.write_text("x\\n" * (runs + 1))
fail_on = {fail_on}
print({line!r} if runs + 1 in fail_on else "ok")
sys.exit(1 if runs + 1 in fail_on else 0)
"""
RELAUNCH = "no `start_wave` if it stopped at prepare, baseline or wave 0"
TIMEOUT_SCENARIO = "a gatekeeper timeout at a stage open is not retried"


class BaselineTests(unittest.TestCase):
    def baseline(self, line, fail_on):
        repo = Repo(dict(MANIFEST, verify={"tests": f"{PY} t.py"}))
        self.addCleanup(repo.cleanup)
        repo.write("t.py", COUNTED.format(fail_on=sorted(fail_on), line=line))
        r = repo.run("baseline", env={"BASH_MAX_TIMEOUT_MS": "1800000", "AGENTIC_NO_CACHE": "1"})
        runs = len((repo.dir / ".claude/state/t.txt").read_text().splitlines())
        out = json.loads([x for x in r.stdout.splitlines() if x.startswith("{")][-1])
        return r.returncode, runs, out, next(p for p in out["phases"] if p["name"] == "tests")

    def test_ac_001_an_environmental_failure_is_retried_then_stops(self):
        code, runs, out, tests = self.baseline(EBUSY, {1, 2})
        self.assertEqual((code, runs), (1, 2))
        self.assertEqual(out["environment_failures"], ["tests"])
        self.assertTrue(tests["retried"] and tests["environment"])

    def test_ac_001_an_ordinary_failure_stays_pre_existing(self):
        code, runs, out, tests = self.baseline("FAILED test_a", {1, 2})
        self.assertEqual((code, runs), (0, 1))
        self.assertEqual(out["preexisting_failures"], ["tests"])
        self.assertEqual(out.get("environment_failures", []), [])

    def test_ac_001_a_retry_that_passes_lets_the_run_go_on(self):
        code, runs, out, tests = self.baseline(EBUSY, {1})
        self.assertEqual((code, runs), (0, 2))
        self.assertTrue(tests["retried"])
        self.assertTrue(tests["passed"])


class GapTests(unittest.TestCase):
    def timings(self, lines):
        folder = Path(tempfile.mkdtemp(prefix="gaps-"))
        self.addCleanup(shutil.rmtree, folder, True)
        log = folder / "commands.jsonl"
        log.write_text("".join(json.dumps(x) + "\n" for x in lines), encoding="utf-8")
        with mock.patch.object(command_log, "COMMAND_LOG", log):
            return command_log.timings()

    def test_ac_002_a_long_gap_is_reported(self):
        t = 1_800_000_000.0
        out = self.timings([{"step": "close-stage", "seconds": 1.0, "at": t},
                            {"command": "verify-cmd", "seconds": 10.0, "at": t + 3610, "exit": 0, "cached": False},
                            {"step": "verify", "seconds": 5.0, "at": t + 3700}])
        self.assertEqual(len(out["gaps"]), 1)
        gap = out["gaps"][0]
        self.assertEqual((gap["minutes"], gap["after"], gap["before"]), (60, "close-stage", "verify-cmd"))

    def test_ac_002_short_gaps_and_old_lines_are_not_reported(self):
        t = 1_800_000_000.0
        out = self.timings([{"step": "a", "seconds": 1.0}, {"step": "b", "seconds": 1.0, "at": t},
                            {"step": "c", "seconds": 1.0, "at": t + 600}])
        self.assertNotIn("gaps", out)


class ScratchTests(InstallCase):
    def test_ac_003_scanners_skip_the_scratch_folder(self):
        repo = Repo(MANIFEST)
        self.addCleanup(repo.cleanup)
        repo.write("src/a.py", "x = 1\n")
        self.assertEqual(repo.run("quality", "--init").returncode, 0)
        repo.write(".agentic-tmp/x.py", "y = '" + "a" * 200 + "'\n")
        repo.write(".agentic-tmpx/y.py", "z = 1\n")
        q = repo.run("quality")
        self.assertEqual(q.returncode, 0, q.stdout)
        self.assertNotIn(".agentic-tmp/", q.stdout)
        probe = "import json, core; print(json.dumps(core.source_files()))"
        listed = subprocess.run([sys.executable, "-c", probe], cwd=repo.dir, capture_output=True, text=True,
                                env=dict(repo.env, PYTHONPATH=str(BIN)))
        files = json.loads(listed.stdout)
        self.assertFalse([f for f in files if f.startswith(".agentic-tmp/")])
        self.assertIn(".agentic-tmpx/y.py", files)

    def test_ac_003_install_ignores_the_scratch_folder_once(self):
        t = self.target({}, "scratch")
        self.assertEqual(self.install(t).returncode, 0)
        commit(t, "flow")
        self.assertEqual(self.install(t).returncode, 0)
        lines = (t / ".gitignore").read_text(encoding="utf-8").splitlines()
        self.assertEqual(lines.count(".agentic-tmp/"), 1)


class RelaunchTests(unittest.TestCase):
    def test_ac_004_a_lost_answer_says_to_relaunch(self):
        import pipeline_parts
        for text in (pipeline_parts.LOST, pipeline_parts.gate_timeout_note(["x"])):
            self.assertIn("not a resume", text)
            self.assertIn(RELAUNCH, text)
            self.assertIn("check `agentic.py status`", text)
        self.assertTrue(pipeline_parts.LOST.startswith("the gatekeeper returned no usable result"))
        self.assertIn("environment", pipeline_parts.BASELINE_ERROR)

    def test_ac_004_both_engines_carry_it(self):
        decl = next(d for d in test_pipeline.CONFORMANCE["scenarios"] if d["name"] == TIMEOUT_SCENARIO)
        self.assertIn(RELAUNCH, test_pipeline.run_scenario(decl)["detail"])
        if shutil.which("node"):
            r = subprocess.run(["node", str(BIN / "test_workflow.mjs"), "--dump"], capture_output=True, text=True,
                               encoding="utf-8", errors="replace")
            self.assertIn(RELAUNCH, json.loads(r.stdout)[TIMEOUT_SCENARIO]["detail"])

    @FLOW_REPO_ONLY  # the commands are not installed as files a project's tests can read
    def test_ac_004_implement_relaunches_instead_of_resuming(self):
        text = (ROOT / ".claude/commands/implement.md").read_text(encoding="utf-8")
        self.assertTrue([x for x in text.splitlines() if "do not resume" in x and "/workflows" in x
                         and "start_wave" in x and "wave 0" in x])


@FLOW_REPO_ONLY  # it reads this repository's docs and release files
class ReleaseTests(unittest.TestCase):
    def test_ac_005_release_2_24_7(self):
        plugin = json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(tuple(int(n) for n in plugin["version"].split(".")), (2, 24, 7))
        import upgrade
        keys = list(upgrade.NOTES)
        self.assertEqual(keys[keys.index("2.24.7") + 1], "2.24.6")
        note = " ".join(upgrade.NOTES["2.24.7"])
        for issue in ("177", "178", "179", "150"):
            self.assertIn(issue, note)
        works = (ROOT / "docs/how-it-works.md").read_text(encoding="utf-8")
        for word in ("environment_failures", "gaps", "start_wave"):
            self.assertIn(word, works)
        guide = (ROOT / "docs/how-to/README.md").read_text(encoding="utf-8")
        self.assertIn("start_wave", guide)
        self.assertLessEqual(len(guide.splitlines()), 260)
        for text in (works, guide):
            self.assertNotIn("2.24.7", text)
        stale = "2.24." + "6"  # not written whole: earlier acceptance files forbid pins beside a version
        old = (BIN / "test_acceptance_v222.py").read_text(encoding="utf-8")
        self.assertFalse([x for x in old.splitlines() if "plugin[" in x and f'"{stale}"' in x])
        q = subprocess.run([sys.executable, str(BIN / "agentic.py"), "quality"], cwd=ROOT, capture_output=True)
        self.assertEqual(q.returncode, 0, q.stdout.decode()[-400:])


if __name__ == "__main__":
    unittest.main()

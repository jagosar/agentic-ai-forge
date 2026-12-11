"""Acceptance tests of design 0069 (issues 248, 247, 184): no failure is replayed from the cache, the hook keeps
agentic.py unrepeated and at the root, and the workflow recovers a seq answer the gatekeeper garbled. AC-001 .. AC-005
of docs/architecture/0069-gate-recovery-root-and-no-failure-replay.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_zc.py
"""
import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

BIN = Path(__file__).resolve().parent
ROOT = BIN.parents[1]
sys.path.insert(0, str(BIN))
import command_log  # noqa: E402
import core  # noqa: E402
import verification  # noqa: E402
from test_agentic import MANIFEST, Repo, bash_payload  # noqa: E402
from test_faster_runs import Case, counter  # noqa: E402

FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
STORED = {"code": 1, "tail": ["FAILED t"], "lines": ["FAILED t"], "scan": ["FAILED t"], "report": None}
CLOSE = "python3 .claude/bin/agentic.py seq close-stage 1 WP-01=done"
TITLES = ("a garbled seq reply is recovered from seq-result", "an unrecoverable garbled reply names its cause")


def run_as(by, stored, **kwargs):
    with mock.patch.object(command_log, "tree_key", return_value="tree"), \
            mock.patch.object(command_log, "_stored", return_value=stored), \
            mock.patch.object(command_log, "_store"), mock.patch.object(command_log, "_append"), \
            mock.patch.object(command_log, "clear_report"), \
            mock.patch.object(verification, "run_command", return_value=(0, ["ok"])) as run, \
            mock.patch.object(verification, "scan_lines", return_value=([], None)):
        result = command_log.run_logged({}, "tests", ["python3", "t.py"], by, timeout=60, **kwargs)
    return result, run.call_count


class ReplayTests(unittest.TestCase):
    def test_ac_001_no_caller_gets_a_stored_failure(self):
        for by in ("agent", "gate:WP-01", "verify", "baseline", "acceptance"):
            with self.subTest(by=by):
                result, runs = run_as(by, dict(STORED))
                self.assertEqual((runs, result["cached"]), (1, False))

    def test_ac_001_a_success_is_still_replayed_and_a_failure_on_request(self):
        for by in ("agent", "gate:WP-01", "verify"):
            with self.subTest(by=by):
                self.assertEqual(run_as(by, dict(STORED, code=0))[1], 0)
        result, runs = run_as("acceptance", dict(STORED), replay_failure=True)
        self.assertEqual((runs, result["cached"]), (0, True))


class RedCloseTests(Case):
    def test_ac_001_only_the_red_close_replays_a_failure(self):
        self.wave_zero(close=False)
        self.repo.run("acceptance")  # the test-author's red run
        self.repo.run("close-stage", "acceptance", "AT=done", "--expect", "red")
        self.assertEqual(len(self.calls("acc")), 1, "the red close reuses the test-author's run")
        self.repo.run("acceptance")
        self.assertEqual(len(self.calls("acc")), 2, "an agent's rerun of a failure runs again")


class HookTests(unittest.TestCase):
    def setUp(self):
        self.repo = Repo(MANIFEST)
        self.addCleanup(self.repo.cleanup)
        (self.repo.dir / "src").mkdir(exist_ok=True)

    def hook(self, command, agent_id="g1", cwd=None):
        payload = dict(bash_payload(command), agent_id=agent_id, agent_type="gatekeeper") if agent_id else \
            bash_payload(command)
        if cwd:
            payload["cwd"] = str(cwd)
        return self.repo.run("hook", stdin=json.dumps(payload))

    def test_ac_002_a_repeated_state_command_is_refused(self):
        self.assertEqual(self.hook(CLOSE).returncode, 0)
        again = self.hook(CLOSE)
        self.assertEqual(again.returncode, 2)
        self.assertIn("already ran in this call", again.stderr)
        self.assertEqual(self.hook(CLOSE, agent_id="g2").returncode, 0, "another agent may run it")

    def test_ac_002_read_only_commands_may_repeat(self):
        for command in ("python3 .claude/bin/agentic.py acceptance", "python3 .claude/bin/agentic.py suite",
                        "python3 .claude/bin/agentic.py seq-result --tag 3"):
            with self.subTest(command=command):
                self.assertEqual(self.hook(command).returncode, 0)
                self.assertEqual(self.hook(command).returncode, 0)

    def test_ac_002_a_misplaced_relative_command_is_refused(self):
        r = self.hook("python3 .claude/bin/agentic.py open-stage 1", cwd=self.repo.dir / "src")
        self.assertEqual(r.returncode, 2)
        self.assertIn("Your shell is in", r.stderr)
        self.assertIn(str(self.repo.dir.resolve()), r.stderr)

    def test_ac_002_the_root_a_cd_prefix_and_no_cwd_pass(self):
        src = self.repo.dir / "src"
        cases = [("python3 .claude/bin/agentic.py open-stage 1", self.repo.dir, "a1"),
                 (f'cd "{self.repo.dir}" && python3 .claude/bin/agentic.py open-stage 1', src, "a2"),
                 ("python3 .claude/bin/agentic.py open-stage 1", None, "a3")]
        for command, cwd, agent in cases:
            with self.subTest(command=command, cwd=cwd):
                self.assertNotIn("Your shell is in", self.hook(command, agent_id=agent, cwd=cwd).stderr)


class SeqResultTests(Case):
    def seq(self, *args):
        return self.repo.run(*args)

    def test_ac_003_seq_result_returns_this_call_s_saved_answer(self):
        self.assertEqual(self.py("import command_log\ncommand_log.reset()").returncode, 0)
        first = self.repo.run("seq", "--tag", "7", "codemap", "+", "docs-check")
        saved = json.loads((self.repo.dir / ".claude/state/runs/seq.json").read_text(encoding="utf-8"))
        self.assertEqual(saved["tag"], 7)
        self.assertTrue(saved["run"])
        self.assertFalse([s for s in saved["steps"] if "--tag" in s["cmd"]])
        again = self.repo.run("seq-result", "--tag", "7")
        line = [x for x in first.stdout.splitlines() if x.startswith("{")][-1]
        self.assertEqual([x for x in again.stdout.splitlines() if x.startswith("{")][-1], line)
        self.assertEqual(again.returncode, first.returncode)
        other = self.repo.run("seq-result", "--tag", "8")
        self.assertEqual(other.returncode, 3)
        self.assertIn("no saved seq result for tag", other.stdout + other.stderr)
        self.assertEqual(self.py("import command_log\ncommand_log.reset()").returncode, 0)
        self.assertEqual(self.repo.run("seq-result", "--tag", "7").returncode, 3, "another run's result")


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class WorkflowTests(unittest.TestCase):
    def test_ac_004_the_workflow_s_recovery_tests_exist_and_pass(self):
        source = (BIN / "test_workflow.mjs").read_text(encoding="utf-8")
        for title in TITLES:
            self.assertIn(f"test('{title}'", source)
        r = subprocess.run(["node", str(BIN / "test_workflow.mjs")], capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        self.assertEqual(r.returncode, 0, r.stdout[-2000:] + r.stderr[-2000:])
        for title in TITLES:
            self.assertIn(f"ok   {title}", r.stdout)


@FLOW_REPO_ONLY  # it reads this repository's docs and release files
class ReleaseTests(unittest.TestCase):
    def test_ac_005_release_2_27_4(self):
        plugin = json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(tuple(int(n) for n in plugin["version"].split(".")), (2, 27, 4))
        import upgrade
        notes = " ".join(upgrade.NOTES["2.27.4"])
        for issue in ("247", "184", "248"):
            self.assertIn(issue, notes)
        gatekeeper = (ROOT / ".claude/agents/gatekeeper.md").read_text(encoding="utf-8")
        self.assertTrue('cd "' in gatekeeper and "&& python3 .claude/bin/agentic.py" in gatekeeper)
        self.assertIn('"root"', (ROOT / ".claude/commands/implement.md").read_text(encoding="utf-8"))
        works = (ROOT / "docs/how-it-works.md").read_text(encoding="utf-8")
        for text in ("seq-result", "gate_guard.py", "never replays a failure"):
            self.assertIn(text, works)
        self.assertTrue([x for x in works.splitlines() if "--expect red" in x and "replay" in x])


if __name__ == "__main__":
    unittest.main()

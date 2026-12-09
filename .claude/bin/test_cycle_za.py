"""Acceptance tests of design 0066 (issues 231, 228): agents are told where to claim from and never run the flow in
the background, and validate warns when a suite nears its timeout. AC-001 .. AC-004 of
docs/architecture/0066-agent-cwd-background-and-suite-time.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_za.py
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
from test_agentic import MANIFEST, Repo, bash_payload  # noqa: E402
from test_release_claims import CLAIM, Case  # noqa: E402

FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
SUITE = "python3 .claude/bin/agentic.py suite"


def write_payload(path, agent_id, cwd=None):
    data = {"tool_name": "Write", "tool_input": {"file_path": path, "content": "x"}, "agent_id": agent_id,
            "agent_type": "implementer"}
    return dict(data, cwd=cwd) if cwd else data


class ClaimTests(Case):
    def hook(self, payload):
        return self.repo.run("hook", stdin=json.dumps(payload))

    def test_ac_001_an_absolute_windows_path_claims(self):
        self.assertEqual(self.as_agent(r"python3 C:\repo\.claude\bin\agentic.py claim QA", "q1").returncode, 0)
        self.assertEqual(self.claims(), {"q1": "QA"})
        quoted = self.as_agent(r'python3 "C:\my repo\.claude\bin\agentic.py" claim QA', "q2")
        self.assertEqual(quoted.returncode, 2)
        self.assertIn("was already claimed", quoted.stderr)

    def test_ac_001_the_refusal_names_the_shell_s_directory(self):
        r = self.hook(write_payload("src/a.py", "i1", "/elsewhere"))
        self.assertEqual(r.returncode, 2)
        self.assertIn("First of all, run", r.stderr)
        self.assertIn("Your shell is in /elsewhere", r.stderr)
        self.assertIn(str(self.repo.dir.resolve()), r.stderr)

    def test_ac_001_no_hint_inside_the_repo_or_without_a_cwd(self):
        for cwd in (str(self.repo.dir), None):
            with self.subTest(cwd=cwd):
                r = self.hook(write_payload("src/a.py", "i1", cwd))
                self.assertIn("First of all, run", r.stderr)
                self.assertNotIn("Your shell is in", r.stderr)


class BackgroundTests(Case):
    def background(self, command, agent_id="q1"):
        payload = dict(bash_payload(command), agent_id=agent_id, agent_type="qa") if agent_id else bash_payload(command)
        payload["tool_input"]["run_in_background"] = True
        return self.repo.run("hook", stdin=json.dumps(payload))

    def test_ac_002_a_flow_command_in_the_background_is_refused(self):
        self.assertEqual(self.as_agent(CLAIM + "QA", "q1").returncode, 0)
        r = self.background(SUITE)
        self.assertEqual(r.returncode, 2)
        self.assertIn("in the foreground", r.stderr)
        self.assertIn("run_in_background", r.stderr)

    def test_ac_002_the_same_command_in_the_foreground_passes(self):
        self.assertEqual(self.as_agent(CLAIM + "QA", "q1").returncode, 0)
        self.assertEqual(self.as_agent(SUITE, "q1").returncode, 0)

    def test_ac_002_the_main_thread_and_other_commands_pass(self):
        self.assertEqual(self.as_agent(CLAIM + "QA", "q1").returncode, 0)
        self.assertNotIn("in the foreground", self.background(SUITE, agent_id=None).stderr)
        for command in ("python3 server.py", "python3 server.py > .agentic-tmp/server.log 2>&1"):
            with self.subTest(command=command):
                self.assertNotIn("in the foreground", self.background(command).stderr)


class SuiteTimeTests(unittest.TestCase):
    def validate(self, lines):
        repo = Repo(MANIFEST)
        self.addCleanup(repo.cleanup)
        if lines is not None:
            log = repo.dir / ".claude/state/commands.jsonl"
            log.parent.mkdir(parents=True, exist_ok=True)
            log.write_text("".join(json.dumps(x) + "\n" for x in lines), encoding="utf-8")
        r = repo.run("validate")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return [x for x in r.stdout.splitlines() if " in the last run " in x]

    def test_ac_003_validate_warns_when_the_last_run_neared_the_limit(self):
        warned = self.validate([
            {"command": "python3 acc.py", "seconds": 850, "by": "verify", "cached": False},
            {"command": "python3 acc.py a.py", "seconds": 700, "by": "gate:WP-01", "cached": False},
            {"step": "verify", "seconds": 600},
            {"command": "python3 acc.py x", "seconds": None, "by": "raw:WP-01"},
            {"command": "python3 acc.py", "seconds": 0.0, "by": "agent", "cached": True},
            {"command": "python3 t.py", "seconds": 100, "by": "verify", "cached": False}])
        self.assertEqual(len(warned), 2, warned)
        self.assertTrue(warned[0].startswith(
            "warning: python3 acc.py took 850 s in the last run (verify), 94 % of its 900 s limit: "), warned)
        self.assertTrue(warned[1].startswith(
            "warning: python3 acc.py a.py took 700 s in the last run (gate:WP-01), 83 % of its 840 s limit"), warned)

    def test_ac_003_no_log_no_warning(self):
        self.assertEqual(self.validate(None), [])


@FLOW_REPO_ONLY  # it reads this repository's docs and release files
class ReleaseTests(unittest.TestCase):
    def test_ac_004_release_2_27_1(self):
        plugin = json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(tuple(int(n) for n in plugin["version"].split(".")), (2, 27, 1))
        import upgrade
        keys = list(upgrade.NOTES)
        self.assertEqual(keys[keys.index("2.27.1") + 1], "2.27.0")
        notes = " ".join(upgrade.NOTES["2.27.1"])
        self.assertTrue("231" in notes and "228" in notes, notes)
        works = (ROOT / "docs/how-it-works.md").read_text(encoding="utf-8")
        self.assertTrue("run_in_background" in works and "80 %" in works)
        self.assertNotIn("2.27.1", works)
        stale = "2.27." + "0"  # not written whole: earlier acceptance files forbid pins beside a version
        old = (BIN / "test_acceptance_v222.py").read_text(encoding="utf-8")
        self.assertFalse([x for x in old.splitlines() if "plugin[" in x and f'"{stale}"' in x])
        q = subprocess.run([sys.executable, str(BIN / "agentic.py"), "quality"], cwd=ROOT, capture_output=True)
        self.assertEqual(q.returncode, 0, q.stdout.decode()[-400:])


if __name__ == "__main__":
    unittest.main()

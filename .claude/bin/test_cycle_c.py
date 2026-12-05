"""Acceptance tests of design 0043 (issues 150, 161, 118): a timed-out gatekeeper call stops with its reason, status
names quiet agents, a resumed run frees the stopped agents' claims, and the implementer is told the commands it may run.
AC-001 .. AC-005 of docs/architecture/0043-gate-timeouts-quiet-agents-resume-commands.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_c.py
"""
import json
import os
import shutil
import subprocess
import sys
import time
import unittest
from pathlib import Path

BIN = Path(__file__).resolve().parent
ROOT = BIN.parents[1]
sys.path.insert(0, str(BIN))
import core  # noqa: E402
import test_pipeline  # noqa: E402
from test_agentic import MANIFEST, Repo, bash_payload  # noqa: E402
from test_brief import plan, plan_manifest  # noqa: E402

FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
TIMEOUT = "a gatekeeper timeout at a stage open is not retried"
NOTE = "timed out (exit 124) at open-stage acceptance and was not retried"
CLAIM = "python3 .claude/bin/agentic.py claim "


class EngineTests(unittest.TestCase):
    native_dump = None

    def agree(self, name):
        decl = next((d for d in test_pipeline.CONFORMANCE["scenarios"] if d["name"] == name), None)
        self.assertIsNotNone(decl, f"conformance.json has no scenario named {name!r}")
        mine = test_pipeline.run_scenario(decl)
        if not shutil.which("node"):
            return mine
        if EngineTests.native_dump is None:
            r = subprocess.run(["node", str(BIN / "test_workflow.mjs"), "--dump"], capture_output=True, text=True,
                               encoding="utf-8", errors="replace")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            EngineTests.native_dump = json.loads(r.stdout)
        for key in ("result", "failed_stage", "detail", "gates", "gate_calls", "gate_timeouts", "environment_retries"):
            self.assertEqual(mine.get(key), EngineTests.native_dump[name].get(key), f"{name}: {key}")
        return mine

    def test_ac_001_a_gatekeeper_timeout_is_not_retried_and_the_stop_names_it(self):
        s = self.agree(TIMEOUT)
        self.assertEqual((s["result"], s["failed_stage"]), ("REVIEW", "wave 0"))
        self.assertTrue(s["detail"].startswith("the acceptance stage could not be opened"), s["detail"])
        self.assertIn(NOTE, s["detail"])
        self.assertEqual(s["gate_timeouts"], ["open-stage acceptance"])
        self.assertEqual(s["gates"].count("open-stage acceptance"), 1)
        self.assertEqual(s["environment_retries"], [])

    def test_ac_001_no_note_without_a_timeout(self):
        from pipeline_parts import gate_timeout_note
        self.assertEqual(gate_timeout_note([]), "")
        self.assertIn("at prepare, open-stage 2", gate_timeout_note(["prepare", "open-stage 2"]))

    @unittest.skipUnless(shutil.which("node"), "needs Node")
    def test_ac_001_the_native_harness_checks_it(self):
        r = subprocess.run(["node", str(BIN / "test_workflow.mjs")], capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        self.assertEqual(r.returncode, 0, r.stdout[-2000:] + r.stderr[-2000:])
        self.assertIn("a gatekeeper timeout is not retried", r.stdout)


class QuietTests(unittest.TestCase):
    def setUp(self):
        self.repo = Repo(MANIFEST)
        self.addCleanup(self.repo.cleanup)
        payload = dict(bash_payload(CLAIM + "QA"), agent_id="a1", agent_type="qa")
        self.assertEqual(self.repo.run("hook", stdin=json.dumps(payload)).returncode, 0)

    def age(self, minutes):
        path = self.repo.dir / ".claude/state/hook-seen.json"
        seen = json.loads(path.read_text(encoding="utf-8"))
        seen["agents"]["a1"]["ts"] = time.time() - minutes * 60
        path.write_text(json.dumps(seen), encoding="utf-8")

    def test_ac_002_status_lists_an_agent_quiet_for_20_minutes(self):
        self.age(20)
        r = self.repo.run("status")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("## Quiet agents", r.stdout)
        line = next(x for x in r.stdout.splitlines() if x.startswith("- QA"))
        for word in ("a1", "20 min", "claim QA"):
            self.assertIn(word, line)

    def test_ac_002_a_recent_call_is_not_quiet(self):
        self.age(5)
        self.assertNotIn("## Quiet agents", self.repo.run("status").stdout)

    def test_ac_002_a_broken_heartbeat_does_not_break_status(self):
        (self.repo.dir / ".claude/state/hook-seen.json").write_text("{not json", encoding="utf-8")
        r = self.repo.run("status")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("## Quiet agents", r.stdout)


class ResumeTests(unittest.TestCase):
    def setUp(self):
        self.repo = Repo(MANIFEST)
        self.addCleanup(self.repo.cleanup)
        state = self.repo.dir / ".claude/state"
        state.mkdir(parents=True, exist_ok=True)
        (state / "claims.json").write_text(json.dumps({"i1": "WP-01", "q1": "QA"}), encoding="utf-8")

    def release_on_resume(self, start_wave):
        env = dict(self.repo.env, PYTHONPATH=str(BIN))
        return subprocess.run([sys.executable, "-c", f"import launch; launch.release_on_resume({start_wave!r})"],
                              cwd=self.repo.dir, env=env, capture_output=True, text=True, encoding="utf-8")

    def claims(self):
        return json.loads((self.repo.dir / ".claude/state/claims.json").read_text(encoding="utf-8") or "{}")

    def test_ac_003_resuming_frees_every_claim(self):
        r = self.release_on_resume(2)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Released WP-01 (agent i1).", r.stdout)
        self.assertEqual(self.claims(), {})

    def test_ac_003_a_fresh_run_frees_nothing(self):
        r = self.release_on_resume(None)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.claims(), {"i1": "WP-01", "q1": "QA"})

    def test_ac_003_no_agent_may_release_and_the_refusal_names_the_resume(self):
        payload = dict(bash_payload("python3 .claude/bin/agentic.py release QA"), agent_id="x1", agent_type="qa")
        r = self.repo.run("hook", stdin=json.dumps(payload))
        self.assertEqual(r.returncode, 2)
        self.assertIn("/implement when it resumes", r.stderr)

    @FLOW_REPO_ONLY  # the commands are not installed as files a project's tests can read
    def test_ac_003_implement_releases_before_a_resumed_launch(self):
        text = (ROOT / ".claude/commands/implement.md").read_text(encoding="utf-8")
        launch = text.split("# 2. Launch the workflow", 1)[1].split("\n# 3.", 1)[0]
        self.assertIn("python3 .claude/bin/agentic.py release", launch)
        self.assertIn("/workflows", launch)


class BriefTests(unittest.TestCase):
    def briefs(self, manifest):
        repo = Repo(manifest)
        self.addCleanup(repo.cleanup)
        repo.write("architecture.md", plan(manifest))
        r = repo.run("briefs")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return {n: (repo.dir / f".claude/state/briefs/{n}.md").read_text(encoding="utf-8") for n in ("WP-01", "AT")}

    def test_ac_004_a_package_brief_lists_the_commands_it_may_run(self):
        m = dict(plan_manifest(), verify={"tests": "python3 -m pytest -q"}, allow_bash=["Bash(python3 -m pytest:*)"])
        out = self.briefs(m)
        wp = out["WP-01"]
        self.assertIn("### Commands you may run", wp)
        self.assertNotIn("python3 -m pytest -q", wp.split("### Commands you may run", 1)[1], "design 0044")
        self.assertIn("Bash(python3 -m pytest:*)", wp)
        self.assertIn("agentic.py acceptance", wp.split("### Commands you may run", 1)[1])
        rules = wp.find("Rules")
        if rules != -1:
            self.assertLess(wp.index("### Commands you may run"), rules)
        self.assertNotIn("### Commands you may run", out["AT"])

    def test_ac_004_no_block_without_commands(self):
        m = {k: v for k, v in plan_manifest().items() if k not in ("verify", "allow_bash")}
        self.assertNotIn("### Commands you may run", self.briefs(m)["WP-01"])

    def test_ac_004_the_implementer_is_told(self):
        text = (BIN.parent / "agents/implementer.md").read_text(encoding="utf-8")
        self.assertIn("Commands you may run", text)


@FLOW_REPO_ONLY  # it reads this repository's docs and release files
class ReleaseTests(unittest.TestCase):
    def test_ac_005_release_2_24_5(self):
        plugin = json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(tuple(int(n) for n in plugin["version"].split(".")), (2, 24, 5))
        import upgrade
        keys = list(upgrade.NOTES)
        self.assertEqual(keys[keys.index("2.24.5") + 1], "2.24.4")
        note = " ".join(upgrade.NOTES["2.24.5"])
        for issue in ("150", "161", "118"):
            self.assertIn(issue, note)
        works = (ROOT / "docs/how-it-works.md").read_text(encoding="utf-8")
        for word in ("gate_timeouts", "Quiet agents", "auto mode"):
            self.assertIn(word, works)
        guide = (ROOT / "docs/how-to/README.md").read_text(encoding="utf-8")
        self.assertIn("Quiet agents", guide)
        self.assertIn("caffeinate", guide)
        self.assertLessEqual(len(guide.splitlines()), 260)
        for text in (works, guide):
            self.assertNotIn("2.24.5", text)
        stale = "2.24." + "4"  # not written whole: earlier acceptance files forbid pins beside a version
        old = (BIN / "test_acceptance_v222.py").read_text(encoding="utf-8")
        self.assertFalse([x for x in old.splitlines() if "plugin[" in x and f'"{stale}"' in x])
        q = subprocess.run([sys.executable, str(BIN / "agentic.py"), "quality"], cwd=ROOT, capture_output=True)
        self.assertEqual(q.returncode, 0, q.stdout.decode()[-400:])


if __name__ == "__main__":
    unittest.main()

"""Acceptance tests of design 0116 (issues 356 and 359): `status` shows the plan that is running, and an acceptance
failure that names no file goes to the test-author when the run wrote acceptance tests.
Docs: docs/architecture/0116-status-and-guards.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_zzz.py
"""
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

BIN = Path(__file__).resolve().parent
sys.path.insert(0, str(BIN))
import compat  # noqa: E402
import core  # noqa: E402
import pins_scan  # noqa: E402
import test_pipeline  # noqa: E402
import upgrade_notes  # noqa: E402
from test_agentic import MANIFEST, PY, Repo  # noqa: E402

ROOT = BIN.parents[1]
FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
GUARD = "FAILED test_guard - 1 file breaks the rule"
USAGE = {"label": "WP-01", "input": 1, "cache_read": 0, "cache_write": 0, "output": 2, "cost_usd": 0.5, "turns": 1}


class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.repo = Repo()
        self.addCleanup(self.repo.cleanup)
        self.arch = self.repo.dir / "architecture.md"
        self.ledger = self.repo.dir / ".claude/state/ledger.json"

    def cycle(self):
        """A cycle of the plan "# A": wave 1 closed, with a line of usage."""
        self.repo.run("open-stage", "1")
        self.repo.as_agent("WP-01")
        self.repo.run("close-stage", "1", "WP-01=done", "WP-02=done")
        self.use("WP-01")

    def use(self, label):
        path = self.repo.dir / ".claude/state/usage.jsonl"
        with path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(dict(USAGE, label=label)) + "\n")

    def read(self):
        return json.loads(self.ledger.read_text(encoding="utf-8"))

    def edit(self, old, new):
        self.arch.write_text(self.arch.read_text(encoding="utf-8").replace(old, new, 1), encoding="utf-8")

    def status(self):
        r = self.repo.run("status")
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def test_ac_013_another_plan_starts_with_nothing(self):
        self.cycle()
        self.assertIn("wave 1: OK", self.status())
        self.edit("# A\n", "# B\n")
        before = self.ledger.read_bytes()
        said = self.status()
        self.assertEqual(said.count("- (none)"), 2, said)
        self.assertNotIn("## Usage", said)
        self.assertEqual(self.ledger.read_bytes(), before, "looking changes nothing")
        self.repo.run("open-stage", "2")
        self.use("WP-03")
        said = self.status()
        self.assertIn("wave 2: in progress", said)
        self.assertNotIn("wave 1", said)
        self.assertNotIn("WP-01", said)
        self.assertIn("WP-03: in 1", said)

    def test_ac_013_an_amended_plan_keeps_everything(self):
        self.cycle()
        self.arch.write_text(self.arch.read_text(encoding="utf-8") + "\nAmended.\n", encoding="utf-8")
        self.repo.run("open-stage", "2")
        said = self.status()
        for part in ("wave 1: OK", "wave 2: in progress", "WP-01 (sonnet)", "WP-01: in 1"):
            self.assertIn(part, said)

    def test_ac_013_an_earlier_versions_ledger_is_taken_as_this_plans(self):
        self.cycle()
        data = self.read()
        self.assertEqual(data["_plan"], "# A")
        data.pop("_plan")
        self.ledger.write_text(json.dumps(data), encoding="utf-8")
        self.assertIn("wave 1: OK", self.status())
        self.repo.run("open-stage", "2")
        self.assertIn("wave 1: OK", self.status())
        self.assertEqual(self.read()["_plan"], "# A")

    def test_ac_013_no_plan_is_no_reason_to_forget(self):
        self.cycle()
        for text in (None, "", "\n# B\n"):
            with self.subTest(text=text):
                self.arch.unlink(missing_ok=True)
                if text is not None:
                    self.arch.write_text(text, encoding="utf-8")
                self.assertIn("wave 1: OK", self.status())

    def test_ac_013_usage_that_was_deleted_or_a_ledger_that_was(self):
        self.cycle()
        self.edit("# A\n", "# B\n")
        self.repo.run("open-stage", "2")
        (self.repo.dir / ".claude/state/usage.jsonl").unlink()
        self.assertNotIn("## Usage", self.status())
        self.use("WP-03")
        self.use("WP-04")
        self.ledger.write_text(json.dumps(dict(self.read(), _usage=9)), encoding="utf-8")
        self.assertIn("WP-03: in 1", self.status(), "fewer lines than the count: all are shown")
        self.ledger.unlink()
        self.repo.run("open-stage", "2")
        self.use("WP-05")
        said = self.status()
        self.assertIn("WP-05: in 1", said)
        self.assertNotIn("WP-03: in 1", said, "a new ledger starts with nothing before it")

    def test_ac_013_a_plan_that_comes_back_finds_its_entries(self):
        self.cycle()
        self.edit("# A\n", "# B\n")
        self.repo.run("open-stage", "2")
        self.repo.run("mark", "WP-02", "blocker")
        self.edit("# B\n", "# A\n")
        said = self.status()
        for part in ("wave 1: OK", "WP-01: in 1"):
            self.assertIn(part, said)
        self.assertNotIn("wave 2", said)
        self.assertEqual(self.repo.run("open-stage", "1", "--only", "WP-02").returncode, 0, "WP-01 is still done")
        self.assertEqual(self.read()["_previous"]["_plan"], "# B")
        self.assertNotIn("_previous", self.read()["_previous"], "one plan is set aside, not a chain")

    def test_ac_013_one_definition_of_the_title(self):
        self.assertIs(pins_scan.plan_title, core.plan_title)

    def test_ac_014_another_plans_done_is_no_answer(self):
        self.cycle()
        self.assertEqual(self.repo.run("open-stage", "1", "--only", "WP-02").returncode, 0, "done under this plan")
        self.edit("# A\n", "# B\n")
        r = self.repo.run("open-stage", "1", "--only", "WP-02")
        self.assertEqual(r.returncode, 3)
        self.assertIn("WP-01 of wave 1 is not run, not done", r.stdout)

    def left_running(self, **entry):
        """The plan "# B" over a ledger of "# A" whose WP-01 still runs."""
        self.repo.run("open-stage", "1")
        self.ledger.write_text(json.dumps(dict(self.read(), **{"WP-01": {"state": "running", **entry}})),
                               encoding="utf-8")
        self.edit("# A\n", "# B\n")

    def test_ac_014_stop_reaches_an_agent_of_the_earlier_plan(self):
        for wrote in (False, True):
            with self.subTest(wrote=wrote):
                proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"], start_new_session=True)
                self.addCleanup(lambda p=proc: (p.poll() is None and p.kill(), p.wait()))
                self.arch.write_text(self.arch.read_text(encoding="utf-8").replace("# B\n", "# A\n", 1),
                                     encoding="utf-8")
                self.left_running(pid=proc.pid, mark=compat.process_mark(proc.pid))
                if wrote:  # the new plan's first write keeps it within reach
                    self.repo.run("open-stage", "2")
                    self.assertNotIn("WP-01", self.status())
                self.assertIn("WP-01: stopped", self.repo.run("stop").stdout)
                self.assertIsNotNone(proc.wait(timeout=10))
                self.assertEqual(self.read()["WP-01"]["state"], "stopped", "an install is not refused any more")
                self.assertIn("No agents are running", self.repo.run("stop").stdout)
                self.assertNotIn("WP-01", self.status())

    def in_process(self):
        state = self.ledger.parent
        patched = mock.patch.multiple(core, ARCH=self.arch, LEDGER_JSON=self.ledger, STATE=state,
                                      LEDGER_MD=state / "ledger.md", USAGE=state / "usage.jsonl")
        patched.start()
        self.addCleanup(patched.stop)

    def test_ac_014_how_an_earlier_agent_ends_is_not_this_plans_answer(self):
        self.left_running(pid=1)
        self.in_process()
        core.ledger_end("WP-01", 1, state="done", pid=None)
        self.assertNotIn("WP-01", core.ledger_read())
        self.assertEqual(core.ledger_read(any_plan=True)["WP-01"]["state"], "done")
        core.ledger_update("WP-01", state="done")
        self.assertEqual(core.ledger_read()["WP-01"]["state"], "done", "this plan's own close counts")

    def test_ac_014_an_earlier_agent_that_ends_after_this_plan_took_its_id(self):
        self.left_running(pid=1)
        self.in_process()
        core.ledger_update("WP-01", state="running", pid=2)
        core.ledger_end("WP-01", 1, state="done", pid=None)
        entry = core.ledger_read()["WP-01"]
        self.assertEqual((entry["state"], entry["pid"]), ("running", 2))
        core.ledger_end("WP-01", 2, state="stopped")
        self.assertEqual((core.ledger_stopped("WP-01", 1), core.ledger_stopped("WP-01", 2)), (False, True))

    def test_ac_014_an_agent_that_could_not_start_hides_no_live_one(self):
        self.left_running(pid=None)
        self.in_process()
        for pid in (None, 1):  # a workflow's agent has no process
            with self.subTest(pid=pid):
                self.ledger.write_text(json.dumps({"_plan": "# A", "WP-01": {"state": "running", "pid": pid}}),
                                       encoding="utf-8")
                core.ledger_end("WP-01", core.NOT_STARTED, state="error", pid=None)
                entry = core.ledger_read(any_plan=True)["WP-01"]
                self.assertEqual((entry["state"], entry["pid"]), ("running", pid))
        core.ledger_end("WP-01", 1, state="done", pid=None)
        for jid in ("WP-01", "WP-02"):  # one that ended, and none
            core.ledger_end(jid, core.NOT_STARTED, state="error", pid=None)
            self.assertEqual(core.ledger_read()[jid]["state"], "error")

    def test_ac_014_a_wave_whose_agents_cannot_start(self):
        self.left_running(pid=1)
        self.repo.write("no-cli.txt", "not a program")
        r = self.repo.run("run-wave", "1", env={"AGENTIC_CLAUDE": str(self.repo.dir / "no-cli.txt")})
        self.assertEqual(r.returncode, 3, r.stderr)
        data = self.read()
        self.assertEqual((data["WP-01"]["state"], data["WP-01"]["pid"]), ("running", 1), "the earlier one is in reach")
        self.assertEqual(data["WP-02"]["state"], "error")

    def test_ac_014_stop_marks_a_workflows_agent_of_the_earlier_plan(self):
        self.left_running(pid=None)
        self.assertIn("WP-01: marked as stopped", self.repo.run("stop").stdout)
        self.assertEqual(self.read()["WP-01"]["state"], "stopped")
        self.assertIn("No agents are running", self.repo.run("stop").stdout)

    def test_ac_014_an_end_is_written_when_the_ledger_was_deleted(self):
        self.in_process()
        core.ledger_end("WP-01", 1, state="done", pid=None)
        self.assertEqual(core.ledger_read()["WP-01"]["state"], "done")

    def test_ac_014_a_released_claim_is_noted_only_on_an_entry_there_is(self):
        self.left_running(pid=1)
        claims = self.ledger.parent / "claims.json"
        release = [sys.executable, "-c", "import launch; launch.release_on_resume(1)"]
        for how in ("release", "resume"):
            with self.subTest(how=how):
                claims.write_text(json.dumps({"a1": "WP-01", "a2": "WP-02"}), encoding="utf-8")
                if how == "release":
                    r = self.repo.run("release", "WP-01", "WP-02")
                else:
                    r = subprocess.run(release, cwd=BIN, capture_output=True, text=True,
                                       env=dict(os.environ, CLAUDE_PROJECT_DIR=str(self.repo.dir)))
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertIn("Released WP-01", r.stdout)
                data = self.read()
                self.assertEqual((data["WP-01"]["state"], "WP-02" in data), ("running", False))
                self.assertIn("claim released", data["WP-01"]["note"])
                self.assertNotIn("WP-01", self.status())


class GuardTests(unittest.TestCase):
    def verify(self, line=GUARD, wrote=True, code=1, *args):
        manifest = json.loads(json.dumps(MANIFEST))
        if args:  # without scoped_tests a verify with --scope is a full one
            manifest["scoped_tests"] = f"{PY} -c pass {{files}}"
        manifest["acceptance"].update(command=f"{PY} acc.py", files_command=f"{PY} acc.py {{files}}")
        repo = Repo(manifest)
        self.addCleanup(repo.cleanup)
        repo.write("acc.py", f"import sys\nprint({line!r})\nsys.exit({code})\n")
        if wrote:
            repo.run("open-stage", "acceptance")
            repo.as_agent("AT")
            repo.write("acceptance/test_new.py")
            repo.run("close-stage", "acceptance", "AT=done", "--expect", "red")
        r = repo.run("verify", *args)
        return json.loads(r.stdout)

    def test_ac_015_the_files_of_the_run_are_asked_about(self):
        said = self.verify()
        self.assertEqual((said["ok"], said["suspects"]), (False, {}))
        found = said["at_suspects"]
        self.assertEqual((found["phases"], found["files"]), (["acceptance"], ["acceptance/test_new.py"]))
        self.assertEqual(found["lines"][0], f"acceptance: {GUARD}")
        self.assertIn("these lines name no file of a package", found["lines"][-1])

    def test_ac_015_a_failure_somebody_owns_is_theirs(self):
        self.assertEqual(self.verify("FAILED src/a.py broke")["at_suspects"], {})
        found = self.verify("FAILED acceptance/test_old.py::x")["at_suspects"]
        self.assertEqual(found["files"], ["acceptance/test_old.py"])

    def test_ac_015_nothing_is_guessed_without_a_reason(self):
        self.assertEqual(self.verify(wrote=False)["at_suspects"], {}, "the run wrote no acceptance file")
        self.assertEqual(self.verify("it ended")["at_suspects"], {}, "no failing line")
        self.assertEqual(self.verify("FAILED: PSSecurityException")["at_suspects"], {}, "it could not run")
        said = self.verify(GUARD, True, 1, "--scope", "WP-01")
        self.assertEqual((said["ok"], said["scope"]["wps"], said["at_suspects"]), (False, ["WP-01"], {}))

    def test_ac_015_the_rule_beside_the_command(self):
        import stage
        import verification
        ask = verification.run_tests_suspected
        failed = {"name": "acceptance", "status": "fails", "failing_lines": [GUARD]}
        with mock.patch.object(stage, "run_files", lambda manifest: ["acceptance/test_new.py"]):
            self.assertTrue(ask({}, [failed]))
            skipped = {"name": "acceptance", "skipped": True, "cut_after": "tests"}
            for phase in (dict(failed, status="ok"), dict(failed, name="tests"), dict(failed, timed_out=True),
                          dict(failed, failing_lines=[]), skipped):
                with self.subTest(phase=phase):
                    self.assertEqual(ask({}, [phase]), {})

    def test_ac_015_the_runs(self):
        decls = {d["name"]: d for d in json.loads((BIN / "conformance.json").read_text(encoding="utf-8"))["scenarios"]}
        s = test_pipeline.run_scenario(decls["a guard over every test file is asked of the test-author"])
        self.assertEqual((s["result"], len(s["at_test_repairs"])), ("OK", 1))
        prompt = s["prompts"]["test-author:test-author (old tests)#1"]
        self.assertIn("these lines name no file of a package", prompt)
        self.assertIn("When a line says that the files are the ones this run wrote", prompt)


@FLOW_REPO_ONLY
class ReleaseTests(unittest.TestCase):
    def test_ac_016_the_notes_and_the_guide(self):
        notes = upgrade_notes.NOTES["2.46.2"]
        for issue in ("#355", "#358", "#356", "#359"):
            self.assertTrue(any(n.startswith("fix: ") and issue in n for n in notes), issue)
        self.assertFalse([n for n in notes if n.startswith("feat")])
        guide = (ROOT / "docs/how-it-works.md").read_text(encoding="utf-8")
        ledger = next(x for x in guide.splitlines() if x.startswith("- **Ledger:**"))
        self.assertIn("another title", ledger)
        self.assertIn("names no file", next(x for x in guide.splitlines() if "`at_suspects`" in x))


if __name__ == "__main__":
    unittest.main()

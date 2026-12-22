"""Acceptance tests of design 0098 (packages H and G of #244): the receipt lists every file a run changed (issue 329),
the run's own tests do not make its criteria look reused (330), one run for the callers that ask while it is going and
a warning for a slow acceptance suite with no files_command (328), and the measure of what a cache across runs would
save (250).
Docs: docs/architecture/0098-packages-h-g.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_zzj.py
"""
import contextlib
import io
import json
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

BIN = Path(__file__).resolve().parent
sys.path.insert(0, str(BIN))
import command_log  # noqa: E402
import compat  # noqa: E402
import core  # noqa: E402
import receipt  # noqa: E402
import stage  # noqa: E402
import verification  # noqa: E402
from test_agentic import MANIFEST, Repo  # noqa: E402
from test_install import commit  # noqa: E402

ROOT = BIN.parents[1]
FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
WAIT_S = 20  # a test that hangs fails here instead
RED = (1, ["FAILED t"])


class ReceiptTests(unittest.TestCase):
    RESULT = {"stages": [{"stage": "wave 0", "check": "AT: 1 file(s) changed: acceptance/test_a.py\nRESULT: OK"},
                         {"stage": "wave 1", "check": "WP-01: 0 file(s) changed\n"
                                                      "WP-02: 3 file(s) changed: c.py, a.py, b.py"},
                         {"stage": "wave 1 (fix)", "check": "WP-02: 1 file(s) changed: b.py\nRESULT: OK"},
                         {"stage": "documentation", "check": "DOCS: 1 file(s) changed: README.md"},
                         {"stage": "wave 2", "check": None}, "not a stage"],
              "work_packages": {"WP-01": {"files": ["claimed.py"]}, "WP-02": {"files": ["b.py"]}}}

    def test_ac_001_the_files_are_those_every_close_saw(self):
        changed = receipt.build_receipt(self.RESULT)["changed"]
        self.assertEqual(changed, {"AT": ["acceptance/test_a.py"], "DOCS": ["README.md"],
                                   "WP-02": ["a.py", "b.py", "c.py"]})

    def test_ac_001_a_package_no_close_names_gives_its_report_with_relative_paths(self):
        files = [str(core.ROOT / "src" / "x.py"), "./src/y.py", "src\\z.py"]
        got = receipt.build_receipt({"work_packages": {"WP-09": {"files": files}, "WP-10": None}})["changed"]
        self.assertEqual(got, {"WP-09": ["src/x.py", "src/y.py", "src/z.py"]})

    def test_ac_001_it_says_what_it_cannot_list(self):
        see = "; until the commit, `git status` shows them"
        cut = {"stages": [{"stage": "wave 1", "check": "[truncated]\nWP-02: 1 file(s) changed: b.py"}]}
        for more, said in (({"qa": {"status": "PASS"}},
                            "- QA: its files are not in the record" + see),
                           ({"qa": None, "qa_test_repairs": [{"files": ["qa/a.py"]}]}, "- QA: its files are not in"),
                           ({"at_test_repairs": [{"files": ["a"]}]},
                            "- AT: its repair of old tests is not in the record" + see),
                           ({"failed_stage": "wave 2"},
                            "- the run stopped at wave 2: files of that stage may be missing" + see),
                           (cut, "- the output of a stage was cut: files may be missing" + see)):
            with self.subTest(said=said):
                self.assertIn(said, receipt.render_receipt(receipt.build_receipt({**self.RESULT, **more})))
                self.assertNotIn(said, receipt.render_receipt(receipt.build_receipt(self.RESULT)))


    def test_ac_001_a_file_outside_every_zone_is_listed(self):
        check = ("WP-01: 0 file(s) changed\nOUTSIDE OWNERSHIP (no owner of this stage owns these files):\n"
                 "  notes.txt\nRESULT: REVIEW")
        got = receipt.build_receipt({"stages": [{"check": check}], "work_packages": {"WP-01": {"files": ["x.py"]}}})
        self.assertEqual(got["changed"], {"outside any zone": ["notes.txt"]})

    def test_ac_001_a_sentence_alone_is_not_none(self):
        lines = receipt.render_receipt(receipt.build_receipt({"qa": {"status": "PASS"}})).splitlines()
        body = lines[lines.index("## Changed") + 1:lines.index("## Verified")]
        self.assertEqual([x[:5] for x in body if x], ["- QA:"])


class OwnTestsTests(unittest.TestCase):
    PLAN = "- AC-001 · x\n"
    TEST = "def test_ac_001_x():\n    assert 1 == 1\n"

    def setUp(self):
        self.repo = Repo(MANIFEST)
        self.addCleanup(self.repo.cleanup)
        arch = self.repo.dir / "architecture.md"
        arch.write_text(arch.read_text(encoding="utf-8") + self.PLAN, encoding="utf-8")

    def after_a_run_that_wrote(self, *files):
        """What a run leaves, also after a relaunch: the acceptance files it recorded, and no RUN_FILES of its own."""
        code = ("import sys\nsys.path.insert(0, %r)\nimport stage\nstage.write_run_files(sys.argv[1:])\n"
                "stage.write_run_files([])") % str(BIN)  # the second: a relaunch opens the acceptance stage again
        subprocess.run([sys.executable, "-c", code, *files], cwd=self.repo.dir, env=self.repo.env, check=True)
        (self.repo.dir / ".claude/state/acceptance-files.json").unlink()

    def warned(self):
        r = self.repo.run("validate")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return "AC-001 already appear" in r.stdout

    def test_ac_002_the_runs_own_tests_are_left_out_until_they_are_committed(self):
        commit(self.repo.dir, "base")
        self.repo.write("acceptance/test_x.py", self.TEST)
        self.assertTrue(self.warned(), "no run recorded it")
        self.after_a_run_that_wrote("acceptance/test_x.py")
        self.assertFalse(self.warned())
        commit(self.repo.dir, "the cycle")
        self.assertTrue(self.warned(), "for the next plan it is an old test")

    def test_ac_002_the_uncommitted_tests_of_an_earlier_plan_still_warn(self):
        commit(self.repo.dir, "base")
        self.repo.write("acceptance/test_x.py", self.TEST)
        self.after_a_run_that_wrote("acceptance/test_x.py")
        arch = self.repo.dir / "architecture.md"
        arch.write_text(arch.read_text(encoding="utf-8").replace("# A\n", "# Another plan\n", 1), encoding="utf-8")
        self.assertTrue(self.warned())

    def test_ac_002_the_tests_of_qa_and_of_the_packages_are_the_runs_own_too(self):
        commit(self.repo.dir, "base")
        self.repo.run("snapshot", "qa")
        self.repo.write("qa/test_flow.py", self.TEST)
        self.assertTrue(self.warned())
        self.repo.run("check-wave", "qa")
        self.assertFalse(self.warned())

    def test_ac_002_an_old_test_the_run_changed_counts_as_it_was(self):
        self.repo.write("acceptance/test_old.py", self.TEST.replace("001", "007"))
        commit(self.repo.dir, "base")
        self.repo.write("acceptance/test_old.py", self.TEST)
        self.after_a_run_that_wrote("acceptance/test_old.py")
        self.assertFalse(self.warned(), "AC-001 is new in it")
        self.repo.write("acceptance/test_old.py", self.TEST.replace("001", "007"))
        commit(self.repo.dir, "again")
        arch = self.repo.dir / "architecture.md"
        arch.write_text(arch.read_text(encoding="utf-8") + "- AC-007 · y\n", encoding="utf-8")
        self.assertIn("AC-007 already appear", self.repo.run("validate").stdout)


class LogCase(unittest.TestCase):
    """command_log over a state folder of its own, with a fixed tree and a fake command."""

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="share-"))
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        self.tree, self.runs, self.answers = "tree", [], {}
        self.took = 2.0  # the seconds each run says it took
        self.started, self.release = threading.Event(), threading.Event()
        self.release.set()
        state = {"STATE": self.dir / ".claude/state", "COMMAND_LOG": self.dir / ".claude/state/commands.jsonl",
                 "CACHE_DIR": self.dir / ".claude/state/cache", "RUN_ID": self.dir / ".claude/state/run-id"}
        patches = [mock.patch.object(command_log, k, v) for k, v in state.items() if hasattr(command_log, k)]
        if hasattr(command_log, "PASSED_BEFORE"):
            before = self.dir / ".claude/state/passed-before.json"
            patches.append(mock.patch.object(command_log, "PASSED_BEFORE", before))
        patches += [mock.patch.object(command_log, "tree_key", lambda: self.tree),
                    mock.patch.object(command_log, "timeout_for", lambda spent: 60),
                    mock.patch.object(verification, "run_command", self.fake),
                    mock.patch.dict("os.environ", {"AGENTIC_NO_CACHE": ""})]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def fake(self, cmd, timeout=None, scan=None):
        n = len(self.runs)
        self.runs.append(timeout)
        self.started.set()
        self.assertTrue(self.release.wait(WAIT_S))
        code, lines = self.answers.get(n, RED)
        scan.extend(lines)
        verification.last_seconds = self.took
        return code, lines

    def ask(self, by, timeout=None, cmd="suite"):
        return command_log.run_logged({}, "acceptance", cmd, by, timeout)

    def log(self):
        return [json.loads(x) for x in command_log.COMMAND_LOG.read_text(encoding="utf-8").splitlines()]

    def together(self, *callers, during=lambda: None):
        """Each caller's result: the others ask while the first one runs, which ends once they all wait."""
        out, real, waiting = {}, compat.locked_within, threading.Semaphore(0)
        self.started.clear()
        self.release.clear()

        @contextlib.contextmanager
        def seen(fh, seconds):
            with real(fh, 0) as free:
                if free:
                    yield True
                    return
            if seconds:
                waiting.release()
            with real(fh, seconds) as got:
                yield got

        def start(n, by):
            thread = threading.Thread(target=lambda: out.update({n: self.ask(by)}))
            thread.start()
            return thread

        with mock.patch.object(compat, "locked_within", seen):
            threads = [start(0, callers[0])]
            self.assertTrue(self.started.wait(WAIT_S))
            for n, by in enumerate(callers[1:], 1):
                threads.append(start(n, by))
                self.assertTrue(waiting.acquire(timeout=WAIT_S), "the caller never waited")
            during()
            self.release.set()
            for thread in threads:
                thread.join(WAIT_S)
        return [out[n] for n in range(len(callers))]


class SharedRunTests(LogCase):
    def test_ac_003_a_second_caller_takes_the_result_of_the_run_already_going(self):
        one, two = self.together("verify", "agent")  # whoever started it
        self.assertEqual(len(self.runs), 1, "the command ran once")
        self.assertEqual((one["code"], two["code"], two["scan"]), (1, 1, one["scan"]))
        self.assertEqual((one["cached"], two["cached"]), (False, True))
        self.assertIsInstance(two["waited"], float)
        self.assertNotIn("ended", two)
        self.assertEqual([x.get("shared", False) for x in self.log()], [False, True])

    def test_ac_003_a_tree_that_changes_under_the_run_does_not_queue_the_callers(self):
        def edit():
            self.tree = "changed"

        results = self.together("agent", "agent", "agent", during=edit)
        self.assertEqual((len(self.runs), [r["code"] for r in results]), (1, [1, 1, 1]))
        self.assertEqual([r["cached"] for r in results], [False, True, True])
        self.assertEqual(list(command_log.CACHE_DIR.glob("*.json")), [], "no later caller may reuse it")

    def test_ac_003_a_failure_that_ended_before_the_caller_asked_is_run_again(self):
        self.ask("agent")
        self.ask("agent")
        self.assertEqual(len(self.runs), 2)
        self.ask("verify")
        self.ask("gate:WP-01")
        self.assertEqual(len(self.runs), 4, "who gets the lock at once runs, whatever the last run left")

    def test_ac_003_a_run_that_was_cut_is_not_shared(self):
        self.answers = {0: (124, ["timed out"])}
        one, two = self.together("agent", "agent")
        self.assertEqual((one["code"], two["code"], len(self.runs)), (124, 1, 2))
        self.assertTrue(1 <= self.runs[1] <= self.runs[0], "the time it waited comes from its own limit")
        self.assertFalse(two["cached"])

    def test_ac_003_after_a_cut_one_waiter_runs_and_the_others_share_it(self):
        self.answers = {0: (124, ["timed out"])}
        results = self.together("agent", "agent", "agent")
        self.assertEqual(len(self.runs), 2)
        self.assertEqual(sorted(r["code"] for r in results), [1, 1, 124])
        self.assertEqual(sum(r["cached"] for r in results), 1)

    def test_ac_003_a_run_that_starts_meanwhile_breaks_nothing(self):
        results = self.together("agent", "agent", during=command_log.reset)
        self.assertEqual([r["code"] for r in results], [1, 1])

    def test_ac_003_a_pass_stored_while_it_waited_is_replayed(self):
        self.answers = {0: (0, ["ok"])}
        real = command_log._stored

        def no_last(path):
            return None if path.suffix == ".last" else real(path)

        with mock.patch.object(command_log, "_stored", no_last):
            results = self.together("agent", "agent")
        self.assertEqual((len(self.runs), [r["code"] for r in results]), (1, [0, 0]))
        self.assertTrue("waited" in results[1] and self.log()[-1]["shared"])

    def lock_entry(self):
        """The lock of the entry `ask` uses, held until the test ends."""
        self.ask("agent")
        entry = next(command_log.CACHE_DIR.glob("*.json"))
        fh = open(entry.with_suffix(".lock"), "a+", encoding="utf-8")
        self.addCleanup(fh.close)
        held = compat.locked(fh)
        held.__enter__()
        self.addCleanup(held.__exit__, None, None, None)
        self.runs.clear()

    def test_ac_003_a_wait_longer_than_the_callers_time_is_a_timeout(self):
        self.lock_entry()
        out = self.ask("agent", timeout=1)
        self.assertEqual((out["code"], out["tail"], self.runs), (124, [command_log.WAITED_OUT], []))
        self.assertTrue(self.log()[-1]["shared"])

    def test_ac_003_an_agent_stops_waiting_while_its_own_run_still_fits(self):
        self.took = 1.0
        self.lock_entry()  # a run that hangs: the suite took 1 s before
        out = self.ask("agent", timeout=2)
        self.assertEqual((out["code"], out["cached"], self.runs), (1, False, [1]))

    def test_ac_003_a_verification_and_a_stop_gate_never_wait(self):
        self.lock_entry()
        for n, by in enumerate(("verify", "gate:WP-01"), 1):
            out = self.ask(by, timeout=50)
            self.assertEqual((out["code"], out["cached"], self.runs), (1, False, [50] * n))

    def test_ac_003_a_lock_that_cannot_be_taken_costs_only_the_sharing(self):
        with mock.patch.object(compat, "locked_within", side_effect=OSError("no locks here")):
            self.assertEqual((self.ask("agent")["code"], len(self.runs)), (1, 1))

    def test_ac_003_a_dead_process_leaves_no_lock(self):
        path = self.dir / "x.lock"
        code = ("import sys, time\nsys.path.insert(0, %r)\nimport compat\nfh = open(%r, 'a+')\n"
                "with compat.locked(fh):\n    print('held', flush=True)\n    time.sleep(60)\n") % (str(BIN), str(path))
        proc = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True)
        try:
            self.assertEqual(proc.stdout.readline().strip(), "held")
            with open(path, "a+", encoding="utf-8") as fh:
                with compat.locked_within(fh, 0) as got:
                    self.assertFalse(got)
                proc.kill()
                proc.wait(WAIT_S)
                with compat.locked_within(fh, WAIT_S) as got:
                    self.assertTrue(got)
        finally:
            proc.kill()
            proc.wait(WAIT_S)
            proc.stdout.close()

    def test_ac_003_the_agent_is_told_it_was_shared(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            stage.show_run("suite", {"code": 0, "cached": True, "waited": 12.3, "seconds": 0.0, "scan": [], "tail": []})
        self.assertIn("(shared with a run already going, waited 12.3 s)", out.getvalue())

    def test_ac_003_timings_count_the_shared_runs(self):
        self.together("agent", "agent")
        shared = command_log.timings()["shared"]
        self.assertEqual(shared["runs"], 1)
        self.assertGreaterEqual(shared["waited"], 0)


class RerunWarningTests(LogCase):
    MANIFEST = {"acceptance": {"files": ["acceptance/"], "command": "pytest  acceptance -q"}}

    def warn(self, rows, manifest=None):
        command_log.STATE.mkdir(parents=True, exist_ok=True)
        base = {"command": "pytest acceptance -q", "tree": "t", "exit": 1, "cached": False, "by": "agent"}
        command_log.COMMAND_LOG.write_text("".join(json.dumps({**base, **r}) + "\n" for r in rows), encoding="utf-8")
        return command_log.rerun_warnings(manifest or self.MANIFEST)

    def test_ac_004_reruns_of_the_whole_suite_without_files_command_warn(self):
        rows = [{"seconds": 250}, {"seconds": 250}, {"seconds": 250, "by": "gate:WP-01"}]
        found = self.warn(rows)
        self.assertEqual(len(found), 1, found)
        for part in ("3 times", "750 s", "acceptance.files_command"):
            self.assertIn(part, found[0])
        scoped = {"acceptance": {**self.MANIFEST["acceptance"], "files_command": "pytest {files} -q"}}
        self.assertEqual(self.warn(rows, scoped), [])
        self.assertEqual(self.warn(rows, {"work_packages": []}), [], "no acceptance command")

    def test_ac_004_little_or_other_work_does_not(self):
        for rows in ([{"seconds": 300}, {"seconds": 299}], [{"seconds": 900}], [],
                     [{"seconds": 400, "cached": True}] * 2, [{"seconds": 400, "by": "verify"}] * 2,
                     [{"seconds": 400, "command": "pytest acceptance/test_a.py -q"}] * 2,
                     [{"seconds": None, "by": "raw:QA"}] * 2):
            with self.subTest(rows=rows):
                self.assertEqual(self.warn(rows), [])

    def test_ac_004_validate_prints_it(self):
        repo = Repo(MANIFEST)
        self.addCleanup(repo.cleanup)
        row = {"command": MANIFEST["acceptance"]["command"], "tree": "t", "exit": 1, "cached": False, "by": "agent",
               "seconds": 400}
        repo.write(".claude/state/commands.jsonl", (json.dumps(row) + "\n") * 2)
        r = repo.run("validate")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("ran the whole acceptance command 2 times", r.stdout)


class PassedBeforeTests(LogCase):
    def test_ac_005_a_command_an_earlier_run_passed_runs_again_and_is_counted(self):
        self.answers = {n: (0, ["ok"]) for n in range(9)}
        self.ask("verify")
        self.assertNotIn("passed_before", command_log.timings(), "no earlier run")
        command_log.reset()
        self.ask("verify")
        self.assertEqual(len(self.runs), 2, "nothing is reused across runs")
        self.assertEqual(command_log.timings()["passed_before"], {"runs": 1, "seconds": 2.0, "failed_now": 0})
        command_log.reset()
        self.tree = "another"
        self.ask("verify")
        self.assertEqual(command_log.timings()["passed_before"], {"runs": 0, "seconds": 0.0, "failed_now": 0})
        command_log.reset()
        self.tree = "tree"
        self.answers = {}
        self.ask("baseline")
        self.assertEqual(command_log.timings()["passed_before"], {"runs": 1, "seconds": 2.0, "failed_now": 1})
        command_log.reset()
        self.answers = {len(self.runs): (124, ["timed out"])}
        self.ask("verify")
        self.assertEqual(command_log.timings()["passed_before"]["failed_now"], 0, "a timeout says nothing")

    def test_ac_005_only_verification_counts_and_a_failure_is_not_a_pass(self):
        self.ask("verify")
        command_log.reset()
        self.ask("verify")
        self.assertEqual(command_log.timings().get("passed_before", {"runs": 0})["runs"], 0)
        self.answers = {n: (0, ["ok"]) for n in range(9)}
        self.tree = "two"
        self.ask("agent")
        command_log.reset()
        self.ask("agent")
        self.assertEqual(command_log.timings()["passed_before"]["runs"], 0, "an agent's run is not a verify phase")

    def test_ac_005_a_broken_file_reads_as_empty(self):
        command_log.STATE.mkdir(parents=True, exist_ok=True)
        for body in ("not json", "[1]", '{"x": 3}'):
            with self.subTest(body=body):
                command_log.PASSED_BEFORE.write_text(body, encoding="utf-8")
                self.ask("verify")
                self.assertEqual(command_log.timings()["passed_before"]["runs"], 0)
                command_log.reset()


class ReleaseTests(unittest.TestCase):
    @FLOW_REPO_ONLY  # it reads this repository's release files
    def test_ac_006_release_2_42_0(self):
        import upgrade
        plugin = json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(upgrade.version_key(plugin["version"]), (2, 42, 0))
        self.assertEqual(upgrade.bump_problems("2.42.0", "2.41.0", upgrade.NOTES["2.42.0"]), [])
        notes = " ".join(upgrade.NOTES["2.42.0"])
        for issue in ("#329", "#330", "#328", "#250"):
            self.assertIn(issue, notes)


if __name__ == "__main__":
    unittest.main()

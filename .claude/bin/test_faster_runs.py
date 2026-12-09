"""Acceptance tests of design 0037: a run stops repeating the whole suite. AC-001 .. AC-012 of
docs/architecture/0037-faster-runs.md.

Run: python3 -m unittest discover -s .claude/bin -p test_faster_runs.py
Every command is a small script in a temporary repo; its counter lives in .claude/state/, outside the tree key.
"""
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

BIN = Path(__file__).resolve().parent
ROOT = BIN.parents[1]
sys.path.insert(0, str(BIN))
import core  # noqa: E402
import test_pipeline  # noqa: E402
import testutil  # noqa: E402
from test_agentic import MANIFEST, PY, Repo, bash_payload, report_payload  # noqa: E402

FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
POSIX_ONLY = unittest.skipIf(sys.platform == "win32", "the scenario needs a POSIX process group")
A, T = f"{PY} acc.py", f"{PY} t.py"
ACCEPTANCE = {"files": ["acceptance/"], "command": A, "files_command": A + " {files}"}
SCOPED = dict(MANIFEST, acceptance=ACCEPTANCE, verify={"tests": T})
ENDED = "the command ended, but a process it started kept its output open; it was ended"
AGENT_CMD = "python3 .claude/bin/agentic.py acceptance"
SUITE_CMD = "python3 .claude/bin/agentic.py suite"
FAILED = "FAILED acceptance/test_new.py::test_ac_001_x - src/a.py and src/b/x.py broke"
COUNTER = """import pathlib, sys
p = pathlib.Path(".claude/state/{name}.txt")
p.parent.mkdir(parents=True, exist_ok=True)
with p.open("a", encoding="utf-8") as fh:
    fh.write(" ".join(sys.argv[1:]) + "\\n")
{extra}
print({line!r})
sys.exit({code})
"""


def counter(name, code, line="ok", extra=""):
    return COUNTER.format(name=name, code=code, line=line, extra=extra)


class Case(unittest.TestCase):
    manifest = SCOPED

    def setUp(self):
        self.repo = Repo(self.manifest)
        self.addCleanup(self.repo.cleanup)
        self.repo.write("acc.py", counter("acc", 1, FAILED))
        self.repo.write("t.py", counter("t", 0))

    def calls(self, name):
        path = self.repo.dir / f".claude/state/{name}.txt"
        return path.read_text(encoding="utf-8").splitlines() if path.exists() else []

    def log(self):
        path = self.repo.dir / ".claude/state/commands.jsonl"
        lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
        return [json.loads(x) for x in lines if x.strip()]

    def commands(self):
        return [x for x in self.log() if "command" in x]

    def py(self, code):
        """Runs code against the temporary repo, with the flow's modules importable."""
        return subprocess.run([sys.executable, "-c", f"import sys; sys.path.insert(0, {str(BIN)!r})\n{code}"],
                              cwd=self.repo.dir, env=self.repo.env, capture_output=True, text=True, encoding="utf-8",
                              errors="replace")

    def wave_zero(self, close=True):
        """The acceptance stage with one old file, one new and one created and deleted."""
        self.repo.write("acceptance/test_old.py")
        self.assertEqual(self.repo.run("open-stage", "acceptance").returncode, 0)
        self.repo.as_agent("AT")
        self.repo.write("acceptance/test_new.py")
        self.repo.write("acceptance/test_gone.py")
        (self.repo.dir / "acceptance/test_gone.py").unlink()
        if close:
            return self.repo.run("close-stage", "acceptance", "AT=done", "--expect", "red")
        return None

    def report(self, wp):
        return self.repo.run("hook", stdin=json.dumps(report_payload("DONE", wp)), env={"AGENTIC_WP": wp})

    def bash(self, command, owner=None):
        return self.repo.run("hook", stdin=json.dumps(bash_payload(command)),
                             env={"AGENTIC_WP": owner} if owner else None)


class CacheTests(Case):
    def verify_tests(self):
        r = self.repo.run("verify")
        out = json.loads([x for x in r.stdout.splitlines() if x.startswith("{")][-1])
        return next(p for p in out["phases"] if p["name"] == "tests")

    def test_ac_001_a_command_is_not_run_twice_on_the_same_tree(self):
        self.repo.write("t.py", counter("t", 0, "ok test_a"))
        first, second = self.verify_tests(), self.verify_tests()
        self.assertEqual(len(self.calls("t")), 1)
        self.assertEqual((second["cached"], second["seconds"]), (True, 0.0))
        self.assertEqual((first["cached"], first["exit"], first["tail"]), (False, second["exit"], second["tail"]))
        self.repo.write("src/a.py", "changed")
        self.verify_tests()
        self.assertEqual(len(self.calls("t")), 2)
        mine = [x for x in self.commands() if x["command"].endswith("t.py")]
        self.assertEqual([x["cached"] for x in mine], [False, True, False])
        self.assertTrue(all(x["by"] == "verify" for x in mine), mine)
        self.repo.write("t.py", counter("t", 1, "FAILED test_a"))  # design 0044: verify never replays a failure
        self.verify_tests()
        self.assertFalse(self.verify_tests()["cached"])
        self.assertEqual(len(self.calls("t")), 4)

    def test_ac_001_a_command_that_could_not_run_is_not_stored(self):
        repo = Repo(dict(SCOPED, verify={"tests": "no-such-program-xyz"}))
        self.addCleanup(repo.cleanup)
        repo.run("verify")
        repo.run("verify")
        path = repo.dir / ".claude/state/commands.jsonl"
        mine = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if "no-such-program" in x]
        self.assertEqual([(x["exit"], x["cached"]) for x in mine], [(127, False), (127, False)])

    def test_ac_001_a_tree_that_changed_during_the_command_is_not_stored(self):
        grow = "with open('data.txt', 'a') as fh:\n    fh.write('x')"
        self.repo.write("data.txt", "")
        self.repo.write("t.py", counter("t", 0, extra=grow))
        self.verify_tests()
        (self.repo.dir / "data.txt").write_text("", encoding="utf-8")
        self.verify_tests()
        self.assertEqual(len(self.calls("t")), 2)

    def test_ac_001_the_cache_can_be_turned_off(self):
        self.repo.env["AGENTIC_NO_CACHE"] = "1"
        self.verify_tests()
        self.assertFalse(self.verify_tests()["cached"])
        self.assertEqual(len(self.calls("t")), 2)
        self.assertEqual(len([x for x in self.commands() if x["command"].endswith("t.py")]), 2)


class OrphanTests(Case):
    def run_command(self, script, timeout):
        code = ("import json, time, verification\nlines = []\nstart = time.time()\n"
                f"code, tail = verification.run_command({script!r}, timeout={timeout}, scan=lines)\n"
                "print(json.dumps({'code': code, 'tail': tail, 'lines': lines, 'took': time.time() - start}))")
        r = self.py(code)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout.strip().splitlines()[-1])

    @POSIX_ONLY
    def test_ac_002_a_child_that_keeps_the_output_open_does_not_cost_the_timeout(self):
        marker = Path(tempfile.mkdtemp(prefix="orphan-")) / "marker"
        self.addCleanup(shutil.rmtree, marker.parent, True)
        child = f"import time, pathlib; time.sleep(8); pathlib.Path({str(marker)!r}).write_text('x')"
        self.repo.write("parent.py", "import subprocess, sys\n"
                        f"subprocess.Popen([sys.executable, '-c', {child!r}])\n"
                        "print('done', flush=True)\nsys.exit(3)\n")
        out = self.run_command(f"{PY} parent.py", 60)
        self.assertEqual(out["code"], 3)
        self.assertLess(out["took"], 20)
        self.assertEqual(out["tail"][-1], ENDED)
        self.assertIn("done", out["lines"])
        time.sleep(9)
        self.assertFalse(marker.exists(), "the leftover process was not ended")

    def test_ac_002_a_command_that_exceeds_the_timeout_is_still_124(self):
        self.repo.write("slow.py", "import time\ntime.sleep(60)\n")
        out = self.run_command(f"{PY} slow.py", 1)
        self.assertEqual((out["code"], out["tail"]), (124, ["timed out after 1 s"]))
        self.assertLess(out["took"], 20)


class ManifestTests(unittest.TestCase):
    NEEDS = "acceptance: 'files_command' needs {files} exactly once, as an argument of its own."
    CASES = [(7, "acceptance: 'files_command' must be the acceptance command with {files} where the test files go."),
             (A, NEEDS), (A + " {files} {files}", NEEDS), (A + " --path={files}", NEEDS),
             ("{files} acc.py", "acceptance: 'files_command' cannot start with {files}."),
             ("python3 {files}", "acceptance: 'files_command' is too broad: the program and its script must be "
                                 "fixed before {files} (e.g. python3 -m pytest {files}).")]

    def validate(self, acceptance):
        repo = Repo(dict(MANIFEST, acceptance=acceptance))
        self.addCleanup(repo.cleanup)
        r = repo.run("validate")
        return r.returncode, r.stdout + r.stderr

    def test_ac_003_files_command_is_validated(self):
        self.assertEqual(self.validate(dict(ACCEPTANCE, files_command=A + " {files} -q"))[0], 0)
        self.assertEqual(self.validate({"files": ["acceptance/"], "command": A})[0], 0)
        for value, message in self.CASES:
            with self.subTest(value=value):
                code, out = self.validate(dict(ACCEPTANCE, files_command=value))
                self.assertNotEqual(code, 0)
                self.assertIn(message, out)
                self.assertEqual(out.count("files_command"), 1, out)


class ScopedCloseTests(Case):
    def stored(self):
        return json.loads((self.repo.dir / ".claude/state/acceptance-files.json").read_text(encoding="utf-8"))

    def test_ac_004_the_close_of_wave_zero_runs_only_the_run_s_files(self):
        self.wave_zero(close=False)
        early = self.repo.run("acceptance")
        self.assertEqual(self.calls("acc"), ["acceptance/test_new.py"], early.stdout + early.stderr)
        close = self.repo.run("close-stage", "acceptance", "AT=done", "--expect", "red")
        self.assertEqual(self.calls("acc"), ["acceptance/test_new.py"], "the close replays the agent's run")
        self.assertIn("RED", close.stdout)
        self.assertIn("(1 acceptance file(s) of this run)", close.stdout)
        plan = hashlib.sha256((self.repo.dir / "architecture.md").read_bytes()).hexdigest()
        self.assertEqual(self.stored(), {"plan": plan, "files": ["acceptance/test_new.py"]})

    def test_ac_004_without_the_field_the_whole_command_runs(self):
        self.repo = Repo(dict(MANIFEST, acceptance={"files": ["acceptance/"], "command": A}))
        self.addCleanup(self.repo.cleanup)
        self.repo.write("acc.py", counter("acc", 1, FAILED))
        close = self.wave_zero()
        self.assertEqual(self.calls("acc"), [""])
        self.assertIn("RED", close.stdout)
        self.assertNotIn("of this run", close.stdout)

    def test_ac_004_a_repair_adds_to_the_list(self):
        self.wave_zero()
        self.assertEqual(self.repo.run("open-stage", "acceptance").returncode, 0)
        self.repo.as_agent("AT")
        self.repo.write("acceptance/test_two.py")
        self.repo.run("close-stage", "acceptance", "AT=done")
        self.assertEqual(self.stored()["files"], ["acceptance/test_new.py", "acceptance/test_two.py"])
        self.repo.run("acceptance")
        self.assertEqual(self.calls("acc")[-1], "acceptance/test_new.py acceptance/test_two.py")


class GateTests(Case):
    def test_ac_005_the_gate_runs_the_run_s_files_and_the_whole_command_for_another_plan(self):
        self.wave_zero()
        self.assertEqual(len(self.calls("acc")), 1)
        replayed = self.report("WP-01")
        self.assertEqual(replayed.returncode, 2, replayed.stderr)
        self.assertEqual(len(self.calls("acc")), 1, "the same tree: the denial is replayed")
        self.assertIn(f"Run `{AGENT_CMD}`", replayed.stderr)
        self.repo.write("src/a.py", "v2")
        self.assertEqual(self.report("WP-01").returncode, 2)
        self.assertEqual(self.calls("acc"), ["acceptance/test_new.py"] * 2)
        arch = self.repo.dir / "architecture.md"
        arch.write_text(arch.read_text(encoding="utf-8") + "\nA line more.\n", encoding="utf-8")
        self.assertEqual(self.report("WP-02").returncode, 2)
        self.assertEqual(self.calls("acc")[-1], "", "another plan: the whole command")
        self.assertEqual({x["by"] for x in self.commands()}, {"acceptance", "gate:WP-01", "gate:WP-02"})


class AgentCommandTests(Case):
    def test_ac_006_agents_run_acceptance_and_the_suite_through_agentic(self):
        self.wave_zero(close=False)
        first = self.repo.run("acceptance")
        self.assertEqual(first.returncode, 1, first.stdout + first.stderr)
        self.assertIn("exit 1", first.stdout)
        self.assertIn(FAILED, first.stdout)
        self.assertIn("Scope: 1 acceptance file(s) of this run", first.stdout)
        second = self.repo.run("acceptance")
        self.assertIn("(reused)", second.stdout)
        self.assertEqual(self.calls("acc"), ["acceptance/test_new.py"])
        ledger = (self.repo.dir / ".claude/state/ledger.json").read_text(encoding="utf-8")
        self.assertNotIn("acceptance (", ledger)
        whole = self.repo.run("acceptance", "--all")
        self.assertEqual((whole.returncode, self.calls("acc")[-1]), (1, ""))
        self.assertNotIn("Scope:", whole.stdout)
        self.repo.run("verify")
        counts = (len(self.calls("acc")), len(self.calls("t")))
        self.assertEqual(counts, (3, 1), "verify runs the failing acceptance command again (design 0044)")
        suite = self.repo.run("suite")
        self.assertEqual((len(self.calls("acc")), len(self.calls("t"))), counts)
        self.assertEqual((suite.stdout.count("(reused)"), suite.returncode), (2, 1), suite.stdout)

    def test_ac_006_acceptance_with_expect_is_unchanged(self):
        r = self.repo.run("acceptance", "--expect", "red")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("ACCEPTANCE: RED", r.stdout)
        self.assertEqual(self.repo.run("acceptance", "--expect", "green").returncode, 3)
        self.assertNotEqual(self.repo.run("acceptance", "--expect").returncode, 0)


class RedirectTests(Case):
    def test_ac_007_the_hook_sends_an_agent_to_the_right_command(self):
        for owner in ("WP-01", "AT"):
            for command in (A, A + " 2>&1 | tail -5", AGENT_CMD + " --all"):
                with self.subTest(owner=owner, command=command):
                    r = self.bash(command, owner)
                    self.assertEqual(r.returncode, 2, r.stderr)
                    self.assertIn(f"`{AGENT_CMD}`", r.stderr)
        for command in (A, T):
            r = self.bash(command, "QA")
            self.assertEqual(r.returncode, 2, r.stderr)
            self.assertIn(f"`{SUITE_CMD}`", r.stderr)
        self.assertEqual(self.log(), [], "a refused command is not logged")
        refused = self.bash(T, "WP-01")  # design 0044: a writer never runs the whole test suite
        self.assertEqual(refused.returncode, 2, refused.stderr)
        self.assertIn("the whole suite runs at verification", refused.stderr)
        self.assertEqual(self.commands(), [])
        for command, owner in ((A + " -k one", "WP-01"), (A, None), (AGENT_CMD, "WP-01"), (SUITE_CMD, "QA")):
            with self.subTest(command=command, owner=owner):
                self.assertEqual(self.bash(command, owner).returncode, 0)
        self.assertEqual(len(self.commands()), 0)

    def test_ac_007_an_unreadable_manifest_refuses_nothing(self):
        repo = Repo(raw_manifest="{")
        self.addCleanup(repo.cleanup)
        r = repo.run("hook", stdin=json.dumps(bash_payload(A)), env={"AGENTIC_WP": "WP-01"})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse((repo.dir / ".claude/state/commands.jsonl").exists())


class TimingsTests(Case):
    def saved(self):
        path = self.repo.dir / ".claude/state/runs/workflow-result.json"
        return json.loads(path.read_text(encoding="utf-8"))

    def test_ac_008_the_result_says_where_the_time_went(self):
        self.repo.run("verify")  # before the run: pipeline-plan drops it
        self.assertEqual(self.repo.run("pipeline-plan").returncode, 0)
        for step in ("baseline", "verify", "verify"):
            self.repo.run(step)
        raw = self.py("import command_log, compat\n"
                      f"command_log.log_raw(compat.split({T!r}), 'QA')")
        self.assertEqual(raw.returncode, 0, raw.stderr)
        r = self.repo.run("save-result", stdin=json.dumps({"result": "OK"}))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        timings = self.saved()["timings"]
        steps = {s["step"]: s for s in timings["steps"]}
        self.assertEqual((steps["verify"]["runs"], steps["baseline"]["runs"]), (2, 1))
        tests = next(c for c in timings["commands"] if c["command"].endswith("t.py"))
        self.assertEqual((tests["runs"], tests["repeats"]), (2, 1), tests)
        self.assertGreaterEqual(tests["cached"], 1)
        numbers = [timings["seconds"]] + [s["seconds"] for s in timings["steps"]]
        numbers += [c["seconds"] for c in timings["commands"]]
        self.assertTrue(all(isinstance(n, (int, float)) and n >= 0 for n in numbers), numbers)
        self.assertGreater(timings["seconds"], 0)

    def test_ac_008_a_missing_or_unreadable_log_is_the_empty_shape(self):
        empty = {"seconds": 0.0, "steps": [], "commands": []}
        for content in (None, "not json\n{\n"):
            with self.subTest(content=content):
                log = self.repo.dir / ".claude/state/commands.jsonl"
                log.unlink(missing_ok=True)
                if content:
                    self.repo.write(".claude/state/commands.jsonl", content)
                r = self.repo.run("save-result", stdin=json.dumps({"result": "OK"}))
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertEqual(self.saved()["timings"], empty)

    def test_ac_008_the_fallback_s_result_has_timings_too(self):
        repo = Repo(test_pipeline.E2E_MANIFEST)
        self.addCleanup(repo.cleanup)
        logs, bindir = tempfile.mkdtemp(prefix="fake-logs-"), tempfile.mkdtemp(prefix="fake-claude-")
        self.addCleanup(shutil.rmtree, logs, True)
        self.addCleanup(shutil.rmtree, bindir, True)
        repo.env.update(AGENTIC_CLAUDE=testutil.install_fake_claude(bindir), FAKE_LOG_DIR=logs, FAKE_WRITE="1",
                        FAKE_MODE="nousage")
        repo.write("acc.py", "import os, sys\nsys.exit(0 if all(os.path.exists(p) for p in "
                             "('src/a.py', 'src/b/x.py', 'src/c.py')) else 1)\n")
        subprocess.run(["git", "add", "-A"], cwd=repo.dir, check=True)
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init"], cwd=repo.dir,
                       check=True)
        r = repo.run("run-pipeline")
        result = json.loads((repo.dir / ".claude/state/runs/workflow-result.json").read_text(encoding="utf-8"))
        timings = result["timings"]
        self.assertIn("verify", {s["step"] for s in timings["steps"]}, r.stdout)
        self.assertTrue(timings["commands"], timings)
        self.assertGreater(timings["seconds"], 0)


def suite_steps(gates):
    steps = [c for g in gates for c in (g[4:] if g.startswith("seq ") else g).split(" + ")]
    return (sum(c == "verify" for c in steps), sum(c == "baseline" for c in steps),
            sum("--expect" in c for c in steps))


class SuiteStepTests(unittest.TestCase):
    def check(self, runs):
        self.assertGreaterEqual(len(runs), 90)
        for name, run in runs.items():
            with self.subTest(scenario=name):
                verify, baseline, expect = suite_steps(run["gates"])
                # designs 0062 and 0064: a QA or acceptance test repair verifies once more, at most once per run
                repairs = len(run.get("qa_test_repairs") or []) + len(run.get("at_test_repairs") or [])
                self.assertLessEqual(verify, 1 + run["fix_cycles"] + repairs)
                self.assertLessEqual(baseline, 1)
                self.assertLessEqual(expect, 2)

    def test_ac_009_the_fallback_engine_s_whole_suite_steps_are_pinned(self):
        self.check({d["name"]: test_pipeline.run_scenario(d) for d in test_pipeline.CONFORMANCE["scenarios"]})

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_ac_009_the_native_engine_s_whole_suite_steps_are_pinned(self):
        r = subprocess.run(["node", str(BIN / "test_workflow.mjs"), "--dump"], capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.check(json.loads(r.stdout))

    def test_ac_009_the_count_reads_grouped_steps(self):
        gates = ["seq baseline + open-stage acceptance", "close-stage acceptance AT=done --expect red", "verify",
                 "verify + open-stage review + callers"]
        self.assertEqual(suite_steps(gates), (2, 1, 1))


class TextTests(unittest.TestCase):
    def lines(self, rel):
        return (ROOT / rel).read_text(encoding="utf-8").splitlines()

    def test_ac_010_the_agents_are_told(self):
        implementer, author = self.lines(".claude/agents/implementer.md"), self.lines(".claude/agents/test-author.md")
        for text in (implementer, author):
            self.assertTrue([x for x in text if AGENT_CMD in x])
        self.assertFalse([x for x in implementer if "run its `command`" in x])
        self.assertFalse([x for x in author if "Run the acceptance command" in x or "`acceptance.command`" in x])
        qa = self.lines(".claude/agents/qa.md")
        recheck = qa[qa.index("# Re-check"):qa.index("# Severity anchors")]
        self.assertTrue([x for x in qa[:qa.index("# Re-check")] if SUITE_CMD in x])
        self.assertTrue([x for x in recheck if SUITE_CMD in x])
        self.assertFalse([x for x in qa if "Baseline" in x and "Run the full suite" in x])

    @FLOW_REPO_ONLY  # the commands are not installed as files a project's tests can read
    def test_ac_010_the_commands_are_told(self):
        architect = self.lines(".claude/commands/architect.md")
        self.assertTrue([x for x in architect if "files_command" in x and "{files}" in x])
        timings = [x for x in self.lines(".claude/commands/implement.md") if "`timings`" in x]
        self.assertEqual(len(timings), 1)
        self.assertIn("repeats", timings[0])


class FallbackToolsTests(unittest.TestCase):
    def test_ac_011_the_fallback_s_agents_may_run_the_new_commands(self):
        import launch
        self.assertEqual(sorted(launch.flow_tools()), sorted([
            "Bash(python3 .claude/bin/agentic.py claim:*)", f"Bash({AGENT_CMD})", f"Bash({AGENT_CMD}:*)",
            f"Bash({SUITE_CMD})"]))
        tools = launch.pipeline_tools(SCOPED, "implementer")
        self.assertIn(f"Bash({A}:*)", tools)
        self.assertIn(f"Bash({A})", tools)


@FLOW_REPO_ONLY  # it reads this repository's docs and release files
class ReleaseTests(unittest.TestCase):
    def test_ac_012_release_2_23_0(self):
        plugin = json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(tuple(int(n) for n in plugin["version"].split(".")), (2, 23, 0))
        import upgrade
        keys = list(upgrade.NOTES)
        self.assertEqual(keys[keys.index("2.23.0") + 1], "2.22.4")
        self.assertTrue(any("files_command" in n for n in upgrade.NOTES["2.23.0"]))
        works = (ROOT / "docs/how-it-works.md").read_text(encoding="utf-8")
        for word in ("files_command", "timings", "agentic.py suite"):
            self.assertIn(word, works)
        self.assertNotIn("2.23.0", works)
        stale = "2.22." + "4"  # not written whole: earlier acceptance files forbid pins beside a version
        old = (BIN / "test_acceptance_v222.py").read_text(encoding="utf-8")
        self.assertFalse([x for x in old.splitlines() if "plugin[" in x and f'"{stale}"' in x])
        q = subprocess.run([sys.executable, str(BIN / "agentic.py"), "quality"], cwd=ROOT, capture_output=True)
        self.assertEqual(q.returncode, 0, q.stdout.decode()[-400:])


if __name__ == "__main__":
    unittest.main()

"""Acceptance tests of design 0123 (issues 379 and 250): `suite` runs only the test files that changed since a whole
green, and a baseline takes a recent green of an earlier run. AC-013 to AC-018 of
docs/architecture/0123-reused-greens.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_zzzg.py
"""
import json
import subprocess
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

BIN = Path(__file__).resolve().parent
sys.path.insert(0, str(BIN))
import command_log  # noqa: E402
import core  # noqa: E402
import installer  # noqa: E402
import reuse  # noqa: E402
import upgrade_notes  # noqa: E402
from test_agentic import MANIFEST, PY, Repo  # noqa: E402
from test_cycle_zzk import run  # noqa: E402

ROOT = BIN.parents[1]
FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
# A runner of test files that writes down how it was called: whole with no file. It fails on a file that holds RED, and
# takes no file that holds SKIP. `extra` in ignored/red makes the whole run red.
RUNNER = """import pathlib, sys
name, files = sys.argv[1], sys.argv[2:]
with open("ignored/calls.txt", "a") as fh:
    print(name, *files, file=fh)
zone = {"tests": ("tests", "qa"), "acceptance": ("acceptance",)}[name]
found = files or [p.as_posix() for z in zone for p in pathlib.Path(z).rglob("*") if p.is_file()]
texts = [pathlib.Path(f).read_text() for f in found]
texts = [t for t in texts if "SKIP" not in t]
if not files and pathlib.Path("ignored/red").exists():
    texts.append("RED")
red = sum("RED" in t for t in texts)
if not files and pathlib.Path("ignored/red").exists() and pathlib.Path("ignored/red").read_text() == "shot.log":
    pathlib.Path("shot.log").write_text("what a red run leaves")
print(f"\\x1b[32m{len(texts) - red} passed\\x1b[0m" if not red else f"{red} failed")
sys.exit(bool(red))
"""
TESTS, ACCEPTANCE = f"{PY} runner.py tests", f"{PY} runner.py acceptance"
PLAN = {**MANIFEST, "ignore": [], "verify": {"tests": TESTS}, "scoped_tests": f"{TESTS} {{files}}",
        "acceptance": {"files": ["acceptance/"], "command": ACCEPTANCE, "files_command": f"{ACCEPTANCE} {{files}}"}}
WHOLE = ["tests", "acceptance"]
OF_QA = ["tests"]  # what a change of QA's zone alone repeats, since design 0125


class ReuseCase(unittest.TestCase):
    plan = PLAN

    def setUp(self):
        self.repo = Repo(self.plan)
        self.addCleanup(self.repo.cleanup)
        files = {"runner.py": RUNNER, ".gitignore": "ignored/\n.claude/state/\n__pycache__/\n", "ignored/x": "",
                 "src/a.py": "a = 1\n", "tests/test_old.py": "old", "acceptance/test_a.py": "a",
                 "acceptance/test_b.py": "b", "qa/data.json": "{}", "acceptance/helpers.py": "h"}
        for path, text in files.items():
            self.repo.write(path, text)
        self.repo.run("pipeline-plan")

    def calls(self):
        """The runner's calls since the last time this was asked."""
        path = self.repo.dir / "ignored/calls.txt"
        found = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
        path.unlink(missing_ok=True)
        return found

    def verify(self):
        r = self.repo.run("verify")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return self.calls()

    def suite(self, env=None):
        r = self.repo.run("suite", env=env)
        return r.returncode, self.calls(), r.stdout

    def timings(self):
        state = self.repo.dir / ".claude/state"
        with mock.patch.multiple(command_log, COMMAND_LOG=state / "commands.jsonl", PASSED_BEFORE=state / "none"):
            return command_log.timings()

    def edit_plan(self, **changes):
        body = json.dumps({**self.plan, **changes}, indent=2)
        self.repo.write("architecture.md", f"# A\n\n```json wp-manifest\n{body}\n```\n")


class SuiteTests(ReuseCase):
    def setUp(self):
        super().setUp()
        self.assertEqual(self.verify(), WHOLE)

    def test_ac_013_only_the_changed_tests_run(self):
        self.assertEqual(self.suite()[:2], (0, []), "the same tree replays, as before")
        self.repo.write("qa/test_new.py", "new")
        self.repo.write("acceptance/test_a.py", "a, repaired")
        code, calls, out = self.suite()
        self.assertEqual((code, calls), (0, ["tests qa/test_new.py", "acceptance acceptance/test_a.py"]), out)
        self.assertEqual(out.count("reused: a whole green of this run; 1 changed test file(s) ran"), 2, out)
        self.assertEqual(self.timings()["partial"], {"runs": 2, "files": 2})

    def test_ac_013_a_command_with_nothing_changed_runs_nothing(self):
        self.repo.write("qa/test_new.py", "new")
        code, calls, out = self.suite()
        self.assertEqual((code, calls), (0, ["tests qa/test_new.py"]), out)
        self.assertEqual(self.timings()["partial"], {"runs": 2, "files": 1})

    def test_ac_013_a_second_change_is_compared_with_the_whole_run(self):
        self.repo.write("qa/test_new.py", "new")
        self.suite()
        self.repo.write("qa/test_more.py", "more")
        self.assertEqual(self.suite()[:2], (0, ["tests qa/test_more.py", "tests qa/test_new.py"]))

    def test_ac_014_any_other_change_runs_the_whole(self):
        for path, text in (("src/a.py", "a = 2\n"), ("qa/data.json", "[]"), ("acceptance/helpers.py", "h2"),
                           ("qa/test_helpers.py", "x"), ("qa/fixtures/test_sample.py", "x"),
                           ("acceptance/conftest.py", "x"), ("tests/test_old.py", "older"),
                           ("qa/a_test.go", "package a"), ("qa/notes.md", "x"), ("qa/test_data.json", "{}"),
                           ("qa/OrderTests.cs", "x"), ("qa/order_spec.rb", "x")):
            with self.subTest(path=path):
                self.repo.write(path, text)
                self.repo.write("qa/test_new.py", path)
                self.assertEqual(self.suite()[:2], (0, OF_QA if path.startswith("qa/") else WHOLE))
                self.assertEqual(self.suite()[:2], (0, []))

    def test_ac_014_a_test_that_another_one_names(self):
        self.repo.write("acceptance/test_b.py", "from test_a import x")
        self.assertEqual(self.suite()[1], ["acceptance acceptance/test_b.py"])
        self.repo.run("verify")
        self.calls()
        self.repo.write("acceptance/test_a.py", "x = 1")
        self.assertEqual(self.suite()[1], WHOLE)

    def test_ac_014_a_test_that_another_file_names_or_has_its_name(self):
        self.repo.write("lib/test_new.py")
        self.repo.write("Shop/All.ps1", ". ./checkout.tests.ps1")
        (self.repo.dir / "Shop/Wide.ps1").write_bytes(". ./Refund.Tests.ps1".encode("utf-16"))
        self.assertEqual(self.verify(), WHOLE)
        for path in ("acceptance/Checkout.Tests.ps1", "acceptance/Refund.Tests.ps1"):
            self.repo.write(path, "x")
            self.assertEqual(self.suite()[1], WHOLE, path)
        self.repo.write("qa/test_new.py", "new")
        self.assertEqual(self.suite()[1], OF_QA)

    def test_ac_014_a_runner_whose_output_counts_nothing(self):
        for text, partial in (("Tests Passed: 3, Failed: 0", True), ("Tests Passed: 0, Failed: 0", False),
                              ("BUILD SUCCESSFUL", False)):
            self.repo.write("runner.py", RUNNER.replace('print(f"\\x1b', f'print("{text}" or f"\\x1b'))
            self.assertEqual(self.verify(), WHOLE)
            self.repo.write("qa/test_new.py", text)
            self.assertEqual(self.suite()[1], ["tests qa/test_new.py"] if partial else OF_QA, text)

    def test_ac_014_a_partial_that_leaves_no_time_for_the_whole(self):
        for path in (self.repo.dir / ".claude/state/cache").glob("*.green"):
            kept = json.loads(path.read_text(encoding="utf-8"))
            path.write_text(json.dumps({**kept, "seconds": 10 ** 6}), encoding="utf-8")
        self.repo.write("qa/test_new.py", "RED")
        code, calls, out = self.suite()
        self.assertEqual((code, calls), (1, ["tests qa/test_new.py"]))
        self.assertIn("agentic.py suite` again", out)
        self.assertEqual(self.suite()[:2], (1, WHOLE), "forget_green took both greens")

    def test_ac_014_a_report_with_no_test_counts_nothing(self):
        case = '<test-case name="a" result="Success" success="True"/>'
        for body, ran in ((case, True), ("", False)):
            text = f'<test-results><test-suite name="Pester"><results>{body}</results></test-suite></test-results>'
            self.repo.write("ignored/r.xml", text)
            with mock.patch.object(reuse, "ROOT", self.repo.dir):
                self.assertEqual(reuse.tests_ran({"reports": {"tests": "ignored/r.xml"}}, "tests", ["done"]), ran)

    def test_ac_014_changed_tests_already_seen_red_together(self):
        self.repo.write("acceptance/test_a.py", "RED")
        self.assertEqual(self.repo.run("snapshot", "acceptance").returncode, 0)
        self.repo.run("close-stage", "acceptance", "AT=done", "--expect", "green", "--fix")  # runs the run's files
        self.repo.write("acceptance/test_a.py", "green now")
        self.calls()
        self.assertEqual(self.suite()[:2], (0, WHOLE))

    def test_ac_014_many_changed_files(self):
        for n in range(10):
            self.repo.write(f"qa/test_n{n:02}.py", "new")
        self.assertEqual(self.suite()[:2], (0, [f"tests qa/test_n{n:02}.py" for n in range(10)]))
        self.repo.write("qa/test_n10.py", "new")
        self.assertEqual(self.suite()[:2], (0, OF_QA))

    def test_ac_014_a_deleted_test(self):
        (self.repo.dir / "acceptance/test_a.py").unlink()
        self.assertEqual(self.suite()[:2], (0, WHOLE))

    def test_ac_014_a_changed_test_that_is_red_or_that_nobody_takes(self):
        self.repo.write("qa/test_new.py", "RED")
        code, calls, _ = self.suite()
        self.assertEqual((code, calls), (1, ["tests qa/test_new.py", *OF_QA]))
        self.repo.write("qa/test_new.py", "SKIP")
        code, calls, _ = self.suite()
        self.assertEqual((code, calls), (0, OF_QA), "the red run took the green away")
        self.repo.write("qa/test_new.py", "SKIP again")
        self.assertEqual(self.suite()[:2], (0, ["tests qa/test_new.py", *OF_QA]))

    def test_ac_014_a_whole_run_that_ended_red_since(self):
        self.repo.write("ignored/red")
        self.repo.write("qa/test_new.py", "new")
        self.repo.run("verify")
        self.calls()
        self.assertEqual(self.suite()[:2], (1, OF_QA), "the acceptance was cut, so its green stands")

    def test_ac_014_with_no_files_command_or_no_green(self):
        self.repo.write("qa/test_new.py", "new")
        for gone in ("scoped_tests", "acceptance"):
            plan = {k: v for k, v in PLAN.items() if k != gone}
            if gone == "acceptance":
                plan["acceptance"] = {k: v for k, v in PLAN["acceptance"].items() if k != "files_command"}
            self.repo.write("acceptance/test_a.py", gone)
            self.plan = plan
            self.edit_plan()
            self.assertEqual(self.suite()[:2], (0, WHOLE), gone)
        self.repo.write("qa/test_more.py", "more")
        self.assertEqual(self.suite({"AGENTIC_NO_CACHE": "1"})[:2], (0, WHOLE))
        self.plan = PLAN
        self.edit_plan()
        self.repo.run("pipeline-plan")
        self.assertEqual(self.suite()[:2], (0, WHOLE), "a new run has no green")

    def test_ac_015_a_red_security_phase_is_reported(self):
        self.repo.write("scan.py", "print('src/a.py: found a secret')\nraise SystemExit(1)\n")
        self.plan = {**PLAN, "verify": {"security": f"{PY} scan.py", "tests": TESTS}}
        self.edit_plan()
        r = self.repo.run("verify")
        phases = {p["name"]: p for p in json.loads(r.stdout.splitlines()[-1])["phases"]}
        self.assertEqual((r.returncode, phases["security"]["passed"]), (3, False), r.stderr)

    def test_ac_015_a_verification_after_a_partial_runs_whole(self):
        self.repo.write("qa/test_new.py", "new")
        self.suite()
        self.assertEqual(self.verify(), OF_QA)
        self.assertEqual(self.verify(), [], "a whole green of this run on the same tree, as before")


    def test_ac_018_the_last_close_of_qa_says_what_is_owed(self):
        def close(*flags):
            self.repo.run("open-stage", "qa")
            r = self.repo.run("close-stage", "qa", "QA=pass", *flags)
            return r.returncode, reuse.SUITE_OWED in r.stdout, "RESULT: OK" in r.stdout
        self.assertEqual(close("--end"), (0, False, True), "no partial suite")
        self.repo.write("qa/test_new.py", "new")
        self.suite()
        self.assertEqual(close(), (0, False, True), "a fix cycle follows")
        self.assertEqual(close("--end"), (3, True, True))
        self.verify()
        self.assertEqual(close("--end"), (0, False, True), "a whole green on these files")
        self.repo.write("qa/test_more.py", "more")
        self.assertEqual(close("--end"), (3, True, True), "a change after it")


class EngineTests(unittest.TestCase):
    def run_both(self, name):
        """The fallback's run; test_pipeline and test_workflow.mjs hold both engines to the same scenarios."""
        return run("partial suite: " + name)

    def test_ac_018_the_whole_suite_runs_before_ok(self):
        s = self.run_both("the whole suite runs once after QA")
        i = s["gates"].index("close-stage qa QA=pass --end")
        self.assertEqual(s["gates"][i + 1:], [g for g in s["gates"][i + 1:] if not g.startswith("close-stage qa")])
        whole = [g for g in s["gates"][i + 1:] if g.startswith("verify")]
        self.assertEqual((s["result"], whole), ("OK", ["verify --no-acceptance", "verify --acceptance-only"]))
        self.assertEqual(s["gates"].count("open-stage docs"), 1)
        self.assertGreater(s["gates"].index("open-stage docs"), s["gates"].index(whole[1], i))

    def test_ac_018_a_red_whole_suite_never_ends_ok_by_itself(self):
        s = self.run_both("a whole suite that fails goes to a fix cycle")
        self.assertEqual((s["result"], s["fix_cycles"]), ("OK", 1), s["detail"])
        s = self.run_both("a whole suite that nobody owns stops the run")
        self.assertEqual((s["result"], s["failed_stage"]), ("REVIEW", "verification"))


class BuildTests(ReuseCase):
    plan = {**PLAN, "acceptance": {**PLAN["acceptance"], "build": {"outputs": ["ignored/dist/"], "sources": ["src/"]}}}

    def test_ac_014_another_build_output(self):
        self.repo.write("ignored/dist/x.js", "1")
        self.assertEqual(self.verify(), WHOLE)
        self.repo.write("qa/test_new.py", "new")
        self.repo.write("ignored/dist/x.js", "22")
        self.assertEqual(self.suite()[:2], (0, WHOLE))


class BaselineTests(ReuseCase):
    def setUp(self):
        super().setUp()
        self.verify()
        self.passed = self.repo.dir / ".claude/state/passed"

    def new_run(self, env=None):
        """The baseline of a run that starts now, with another plan, archived as /architect does."""
        self.edit_plan(allow_bash=[f"Bash({PY} runner.py:*)"])
        self.repo.write("docs/architecture/0002-b.md", str(time.time()))
        r = self.repo.run("pipeline-plan")
        self.assertEqual(r.returncode, 0, r.stderr)
        r = self.repo.run("baseline", env=env)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        phase = next(p for p in json.loads(r.stdout.splitlines()[-1])["phases"] if p["name"] == "tests")
        return self.calls(), phase

    def age(self, change):
        for path in self.passed.glob("*.json"):
            data = json.loads(path.read_text(encoding="utf-8"))
            path.write_text(json.dumps({**data, "at": change(data["at"])}), encoding="utf-8")

    def test_ac_016_a_recent_green_of_an_earlier_run(self):
        calls, phase = self.new_run()
        self.assertEqual((calls, phase["passed"], phase["cached"]), ([], True, True))
        self.assertIn("reused: an earlier run passed this on the same files", phase["tail"][0])
        self.assertEqual(self.timings()["earlier"]["runs"], 1)
        self.assertGreater(self.timings()["earlier"]["seconds"], 0)

    def test_ac_015_the_verification_after_it_runs(self):
        self.assertEqual(self.new_run()[0], [])
        self.assertEqual(self.verify(), WHOLE)

    def test_ac_016_using_a_pass_does_not_make_it_younger(self):
        self.age(lambda at: at - 23 * 3600)
        before = sorted(p.read_text(encoding="utf-8") for p in self.passed.glob("*.json"))
        self.assertEqual(self.new_run()[0], [])
        self.assertEqual(sorted(p.read_text(encoding="utf-8") for p in self.passed.glob("*.json")), before)

    def test_ac_016_a_red_run_takes_the_pass_away(self):
        self.repo.write("ignored/red")
        self.repo.write("runner.py", RUNNER + "\n")
        (self.repo.dir / "ignored/red").unlink()
        self.verify()
        self.repo.write("ignored/red", "shot.log")
        self.repo.run("verify", env={"AGENTIC_NO_CACHE": "1"})
        self.assertTrue((self.repo.dir / "shot.log").exists())
        for left in ("ignored/red", "shot.log"):
            (self.repo.dir / left).unlink()
        self.calls()
        self.assertEqual(self.new_run()[0], ["tests"])

    def test_ac_016_a_red_part_takes_the_pass_of_the_whole_away(self):
        self.repo.write("tests/test_a.py", "a")
        self.repo.run("verify")
        self.repo.write("runner.py", RUNNER.replace("red = sum(", "red = bool(files) + sum("))
        self.verify()
        self.assertEqual(self.repo.run("verify", "--scope", "WP-01").returncode, 3)
        self.calls()
        self.assertEqual(self.new_run()[0], ["tests"])

    def test_ac_016_a_linter_reads_the_plan_too(self):
        self.plan = {**PLAN, "verify": {"lint": f"{PY} runner.py acceptance", "tests": TESTS}}
        self.new_run()
        self.assertEqual(self.new_run()[0], ["acceptance"])

    def test_ac_016_the_build_always_runs(self):
        self.plan = {**PLAN, "verify": {"build": f"{PY} runner.py acceptance", "tests": TESTS}}
        self.assertEqual(self.new_run()[0], ["acceptance"])
        self.assertEqual(self.new_run()[0], ["acceptance"])

    def test_ac_016_not_once_a_phase_failed(self):
        self.plan = {**PLAN, "verify": {"build": f"{PY} runner.py acceptance", "tests": TESTS}}
        self.repo.write("ignored/red")
        self.assertEqual(self.new_run()[0], ["acceptance", "tests"])

    def test_ac_016_not_with_a_repository_inside(self):
        self.repo.write("lib/a.py")
        for args in (["init", "-q"], ["add", "."], ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "x"]):
            subprocess.run(["git", *args], cwd=self.repo.dir / "lib", check=True)
        self.assertEqual(self.new_run()[0], ["tests"])
        self.assertEqual(self.new_run()[0], ["tests"])

    def test_ac_016_the_new_module_is_installed(self):
        self.assertIn("reuse", installer.INSTALL_BIN.split())

    def test_ac_016_what_is_no_recent_green(self):
        for name, change in (("old", lambda at: at - 25 * 3600), ("to come", lambda at: at + 3600),
                             ("odd", lambda at: "x")):
            with self.subTest(name):
                self.age(change)
                self.assertEqual(self.new_run()[0], ["tests"])
        for path in self.passed.glob("*.json"):
            path.write_text("[", encoding="utf-8")
        self.assertEqual(self.new_run()[0], ["tests"])
        self.assertEqual(self.new_run()[0], [], "a baseline's own green counts too")
        self.assertEqual(self.new_run({"AGENTIC_NO_CACHE": "1"})[0], ["tests"])
        self.repo.write("src/a.py", "a = 3\n")
        self.assertEqual(self.new_run()[0], ["tests"])
        self.repo.write("tests/test_old.py", "RED")
        self.repo.run("verify")
        self.calls()
        self.assertEqual(self.new_run()[0], ["tests"], "a red one is never kept")


@FLOW_REPO_ONLY
class ReleaseTests(unittest.TestCase):
    def test_ac_017_the_release(self):
        notes = upgrade_notes.NOTES["2.48.0"]
        for issue in ("#379", "#250"):
            self.assertTrue(any(n.startswith("feat:") and issue in n for n in notes), issue)
        self.assertIn("2.15.0", upgrade_notes.NOTES)
        guide = (ROOT / "docs/how-it-works.md").read_text(encoding="utf-8")
        for text in ("only the changed test files", "24 hours", "`close-stage qa ... --end`"):
            self.assertIn(text, guide)
        self.assertIn("only those test files run", (ROOT / ".claude/agents/qa.md").read_text(encoding="utf-8"))
        self.assertIn("`partial`", (ROOT / ".claude/commands/implement.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()

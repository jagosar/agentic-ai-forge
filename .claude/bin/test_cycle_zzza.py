"""Acceptance tests of design 0117 (issues 361 and 362): a test of an earlier cycle that nobody owns gets one narrow
repair, and a verification that stops the run says everything that fails.
Docs: docs/architecture/0117-old-tests-and-the-rest.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_zzza.py
"""
import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

BIN = Path(__file__).resolve().parent
sys.path.insert(0, str(BIN))
import core  # noqa: E402
import feedback  # noqa: E402
import run_history  # noqa: E402
import test_pipeline  # noqa: E402
import upgrade_notes  # noqa: E402
from test_agentic import MANIFEST, PY, Repo  # noqa: E402

ROOT = BIN.parents[1]
FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
OLD = "pages/pages_test.py"
NO_OWNER = "a verification phase fails and no work package owns the failure (see verification)"
NOBODY = "; tests of an earlier cycle that nobody owns in this plan: " + OLD


def commit(repo):
    for args in (["add", "-A"], ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "c"]):
        subprocess.run(["git", *args], cwd=repo.dir, check=True, capture_output=True)


class World(unittest.TestCase):
    def repo(self, files=(OLD,), acceptance=True, **verify):
        """A committed repository whose verify commands print the text of `<phase>.txt` and fail when it has any."""
        manifest = json.loads(json.dumps(MANIFEST))
        say = f"{PY} say.py"
        manifest["verify"] = verify or {"tests": f"{say} tests"}
        manifest["acceptance"]["command"] = f"{say} acceptance"
        if not acceptance:
            manifest.pop("acceptance")
        repo = Repo(manifest)
        self.addCleanup(repo.cleanup)
        repo.write("say.py", "import pathlib, sys\nname = sys.argv[1]\nlog = pathlib.Path('.agentic-tmp/ran.txt')\n"
                             "log.parent.mkdir(exist_ok=True)\nlog.open('a').write(name + '\\n')\n"
                             "p = pathlib.Path('.agentic-tmp', name + '.txt')\n"
                             "t = p.read_text() if p.exists() else ''\n"
                             "print(t)\nsys.exit(1 if t else 0)\n")
        for rel in files:
            repo.write(rel, "x = 1\n")
        commit(repo)
        return repo

    def says(self, repo, **texts):
        for name, text in texts.items():
            repo.write(f".agentic-tmp/{name}.txt", text)
        repo.write("src/a.py", json.dumps(texts))  # another tree: no stored result is reused

    def verify(self, repo, *args):
        r = repo.run("verify", *args)
        self.assertTrue(r.stdout.strip().startswith("{"), r.stdout + r.stderr)
        return json.loads(r.stdout)

    def ran(self, repo):
        path = repo.dir / ".agentic-tmp/ran.txt"
        names = path.read_text(encoding="utf-8").split() if path.exists() else []
        path.unlink(missing_ok=True)
        return names


class NamedTests(World):
    def named(self, text, files=(OLD,), before="", change=None):
        repo = self.repo(files)
        if before:
            self.says(repo, tests=before)
        repo.run("baseline")
        if change:
            change(repo)
        self.says(repo, tests=text)
        return self.verify(repo)["at_suspects"]

    def test_ac_013_a_path_in_any_form(self):
        for text in (f"FAILED {OLD}::test_count", f"FAILED ./{OLD}::test_count - 20 != 21",
                     "FAILED pages\\pages_test.py::test_count", "FAILED pages_test.py::test_count"):
            with self.subTest(text=text):
                found = self.named(text)
                self.assertEqual((found["files"], found["old"], found["phases"]), ([OLD], [OLD], ["tests"]))
                self.assertTrue(found["lines"][0].startswith("tests: FAILED"), found["lines"])

    def test_ac_013_the_console_gives_the_file_and_the_failing_line_the_package(self):
        text = "    pages_test.py:12: got 21, want 20\nFAIL example.com/shop/pages"
        self.assertEqual(self.named(text)["old"], [OLD])
        both = (OLD, "other/pages_test.py")
        self.assertEqual(self.named(text, files=both)["old"], [OLD], "the folder of the package path")
        self.assertEqual(self.named(text.replace("shop/pages", "shop"), files=both), {}, "either could be meant")

    def test_ac_013_the_console_counts_only_over_a_baseline_that_passed(self):
        text = "    pages_test.py:12: got 21, want 20\nFAIL example.com/shop/pages"
        self.assertEqual(self.named(text + "\nFAIL new", before=text), {})

    def test_ac_013_whose_it_is_not(self):
        def new_file(repo):
            repo.write("pages/new_test.py")
        self.assertEqual(self.named("FAILED pages/new_test.py::x", change=new_file), {}, "not in HEAD")
        self.assertEqual(self.named("FAILED pages/model.py: bad", files=(OLD, "pages/model.py")), {}, "no test")
        self.assertEqual(self.named("FAILED .claude/bin/test_x.py", files=(OLD, ".claude/bin/test_x.py")), {})
        for rel in ("tests/test_a.py", "qa/test_q.py", "acceptance/test_q.py"):
            with self.subTest(rel=rel):
                self.assertNotIn("old", self.named(f"FAILED {rel}::x", files=(OLD, rel)))

    def test_ac_013_many_at_once_are_a_broken_change(self):
        files = [f"pages/p{i}_test.py" for i in range(6)]
        self.assertEqual(self.named("\n".join(f"FAILED {f}::x" for f in files[:5]), files=files)["old"], files[:5])
        self.assertEqual(self.named("\n".join(f"FAILED {f}::x" for f in files), files=files), {})

    def test_ac_013_every_failing_line_counts_not_the_first_ten(self):
        files = [f"pages/p{i}_test.py" for i in range(8)]
        text = "\n".join(f"FAILED {f}::x{n}" for f in files for n in range(4))
        self.assertEqual(self.named(text, files=files), {})

    def test_ac_013_a_python_trace_and_not_a_warning(self):
        trace = 'FAIL: test_count (pages_test.T.test_count)\n  File "{}/pages/pages_test.py", line 12, in test_count'
        repo = self.repo()
        repo.run("baseline")
        self.says(repo, tests=trace.format(repo.dir.resolve().as_posix()) + "\n" + "more\n" * 12)
        self.assertEqual(self.verify(repo)["at_suspects"]["old"], [OLD])
        self.assertEqual(self.named(f"{OLD}:12: DeprecationWarning: x\nFAILED something"), {})

    @unittest.skipIf(sys.platform == "win32", "a symbolic link needs a privilege there; the trace test covers it")
    def test_ac_013_a_root_behind_a_link(self):
        repo = self.repo()
        link = repo.dir.with_name(repo.dir.name + "-link")
        link.symlink_to(repo.dir)
        self.addCleanup(link.unlink)
        env = {"CLAUDE_PROJECT_DIR": str(link)}
        repo.run("baseline", env=env)
        real = f"{repo.dir.resolve().as_posix()}/{OLD}"
        self.says(repo, tests=f'FAIL: test_count\n  File "{real}", line 12, in test_count')
        self.assertEqual(json.loads(repo.run("verify", env=env).stdout)["at_suspects"].get("old"), [OLD])

    def test_ac_013_a_report_whose_cases_give_only_a_position(self):
        manifest = json.loads(json.dumps(MANIFEST))
        manifest["acceptance"]["command"] = f"{PY} acc.py"
        manifest["reports"] = {"acceptance": "acc.xml"}
        repo = Repo(manifest)
        self.addCleanup(repo.cleanup)
        repo.write(OLD, "x = 1\n")
        xml = ('<testsuite><testcase classname="pages.pages_test" name="test_count"><failure message="assert 21 == 20">'
               f'{OLD}:12: AssertionError</failure></testcase></testsuite>')
        repo.write("acc.py", f"import pathlib, sys\npathlib.Path('acc.xml').write_text({xml!r})\nsys.exit(1)\n")
        commit(repo)
        self.assertEqual(self.verify(repo)["at_suspects"].get("old"), [OLD])

    def test_ac_013_an_old_guard_may_fail_because_of_a_file_of_this_run(self):
        repo = self.repo()
        repo.run("open-stage", "acceptance")
        repo.as_agent("AT")
        repo.write("acceptance/test_new.py")
        self.says(repo, acceptance=f"FAILED {OLD}::test_rule")
        repo.run("close-stage", "acceptance", "AT=done", "--expect", "red")
        found = self.verify(repo)["at_suspects"]
        self.assertEqual((found["old"], found["files"]), ([OLD], [OLD, "acceptance/test_new.py"]))
        self.assertIn("are the ones this run wrote", found["lines"][-1])

    def test_ac_013_the_acceptance_phase_too(self):
        repo = self.repo()
        self.says(repo, acceptance=f"FAILED {OLD}::test_count")
        found = self.verify(repo)["at_suspects"]
        self.assertEqual((found["phases"], found["old"]), (["acceptance"], [OLD]))


class ZoneTests(World):
    def opened(self):
        repo = self.repo((OLD, "pages/other_test.py"))
        repo.run("baseline")
        self.says(repo, tests=f"FAILED {OLD}::test_count")
        self.verify(repo)
        self.assertEqual(repo.run("open-stage", "acceptance", "--old").returncode, 0)
        return repo

    def write(self, repo, rel, text="def test_a():\n    assert 21 == 21\n"):
        payload = {"tool_name": "Write", "tool_input": {"file_path": str(repo.dir / rel), "content": text}}
        return repo.hook(payload, wp="AT")

    def test_ac_014_that_file_and_no_other_until_the_close(self):
        repo = self.opened()
        self.assertEqual(self.write(repo, OLD), 0)
        self.assertEqual(self.write(repo, "acceptance/test_mine.py"), 0, "its zone stays")
        self.assertNotEqual(self.write(repo, "pages/other_test.py"), 0)
        self.assertNotEqual(self.write(repo, OLD, "import pytest\n@pytest.mark.skip\ndef test_a():\n    assert 1\n"), 0)
        repo.write(OLD, "x = 2\n")
        r = repo.run("close-stage", "acceptance", "AT=done@1", "--fix")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn(f"AT: 1 file(s) changed: {OLD}", r.stdout)
        self.assertNotEqual(self.write(repo, OLD), 0, "closed")
        self.assertNotIn(OLD, (repo.dir / ".claude/state/run-files.json").read_text(encoding="utf-8")
                         if (repo.dir / ".claude/state/run-files.json").exists() else "")

    def test_ac_014_the_quality_limits_hold_for_it(self):
        import verification
        with mock.patch.object(verification, "quality_state", lambda: {"x": 1}), \
                mock.patch.object(verification, "quality_files", lambda state: [OLD, "pages/other_test.py"]), \
                mock.patch.object(verification, "quality_module") as q, \
                mock.patch("old_tests.opened", lambda: [OLD]):
            q.return_value.check.return_value = {"violations": [], "details": []}
            verification.zone_quality_lines(MANIFEST, "AT")
            self.assertEqual(q.return_value.measure.call_args[0][1], [OLD])

    def test_ac_014_another_opening_closes_it(self):
        for args in (["acceptance"], ["1"], ["qa"]):
            with self.subTest(args=args):
                repo = self.opened()
                repo.run("open-stage", *args)
                self.assertNotEqual(self.write(repo, OLD), 0)

    def test_ac_014_a_record_left_open_blocks_no_plan(self):
        repo = self.opened()
        arch = repo.dir / "architecture.md"
        text = arch.read_text(encoding="utf-8").replace('"src/c.py"', f'"src/c.py", "{OLD}"')
        arch.write_text(text, encoding="utf-8")
        r = repo.run("validate")
        self.assertIn("Manifest valid", r.stdout, r.stderr)
        self.assertNotEqual(self.write(repo, OLD), 0, "it is a package's now")
        repo = self.opened()
        self.assertEqual(repo.run("pipeline-plan").returncode, 0)
        self.assertNotEqual(self.write(repo, OLD), 0, "a new run starts with nothing open")
        repo = self.opened()
        fake = repo.dir / "no-cli.txt"
        fake.write_text("not a program", encoding="utf-8")
        repo.run("run-acceptance", env={"AGENTIC_CLAUDE": str(fake)})
        self.assertNotEqual(self.write(repo, OLD), 0, "nor does a one-off stage")

    def test_ac_014_nothing_to_open(self):
        repo = self.repo()
        r = repo.run("open-stage", "acceptance", "--old")
        self.assertEqual(r.returncode, 3)
        self.assertIn("names no test of an earlier cycle", r.stdout)
        self.says(repo, tests="FAILED src/a.py")
        self.verify(repo)
        self.assertEqual(repo.run("open-stage", "acceptance", "--old").returncode, 3)


def run(name):
    decls = {d["name"]: d for d in json.loads((BIN / "conformance.json").read_text(encoding="utf-8"))["scenarios"]}
    return test_pipeline.run_scenario(decls[name])


class RepairTests(unittest.TestCase):
    def test_ac_015_the_repair_and_what_a_person_looks_at(self):
        s = run("a test of an earlier cycle that nobody owns is repaired by the test-author")
        self.assertEqual((s["result"], s["pending"]), ("OK", ["changed test"]))
        self.assertEqual(s["changed_tests"][0][:2], [OLD, "test-author"])
        self.assertEqual(s["at_test_repairs"], [{"files": [OLD], "status": "DONE", "old": [OLD]}])
        self.assertIn("open-stage acceptance --old", s["gates"])
        prompt = s["prompts"]["test-author:test-author (old tests)#1"]
        self.assertIn(f'"old":["{OLD}"]', prompt)
        self.assertIn('The files in "old" are tests of an earlier cycle', prompt)

    def test_ac_015_the_verification_judges_it_and_not_the_close(self):
        s = run("a repaired test of an earlier cycle does not wait for an acceptance failure of a package")
        self.assertIn("close-stage acceptance AT=done@1 --fix", s["gates"])
        self.assertEqual((s["result"], s["fix_cycles"], len(s["at_test_repairs"])), ("OK", 1, 1))

    def test_ac_015_the_test_author_keeps_it(self):
        s = run("the test-author keeps a test of an earlier cycle and the stop lists the rest")
        self.assertEqual((s["result"], s["pending"]), ("REVIEW", []))
        self.assertEqual(s["detail"], NO_OWNER + NOBODY + "; also failing after tests: acceptance")
        self.assertEqual(s["at_test_repairs"][0]["blocker"], "the plan does not change the count")
        s = run("a test of an earlier cycle that was changed and then given up is listed too")
        self.assertEqual((s["result"], s["pending"], s["changed_tests"][0][0]), ("REVIEW", ["changed test"], OLD))

    def test_ac_015_the_repair_of_its_own_zone_is_as_before(self):
        s = run("an old acceptance test is repaired by the test-author")
        self.assertIn("close-stage acceptance AT=done@1 --expect green --fix", s["gates"])
        self.assertNotIn("open-stage acceptance --old", s["gates"])
        self.assertEqual(s["changed_tests"], [])


class RestTests(World):
    def phases(self, **texts):
        repo = self.repo(**{n: f"{PY} say.py {n}" for n in ("build", "types", "tests")})
        repo.run("baseline")
        self.says(repo, **texts)
        self.verify(repo)
        self.ran(repo)
        return repo

    def test_ac_016_what_was_left_out_runs_once(self):
        repo = self.phases(types="lib/x.py:3: error: bad", tests=f"FAILED {OLD}::x", acceptance="FAILED acceptance/t")
        kept = (repo.dir / ".claude/state/runs/verify.json").read_bytes()
        ledger = (repo.dir / ".claude/state/ledger.json").read_bytes()
        r = repo.run("verify", "--rest")
        said = json.loads(r.stdout)
        self.assertEqual((r.returncode, said["ok"]), (3, False))
        self.assertEqual(said["note"], "; also failing after types: tests, acceptance")
        self.assertEqual([p["name"] for p in said["phases"]], ["tests", "acceptance"])
        self.assertEqual(said["phases"][0]["failing_lines"], [f"FAILED {OLD}::x"])
        self.assertEqual(self.ran(repo), ["tests", "acceptance"])
        self.assertEqual((repo.dir / ".claude/state/runs/verify.json").read_bytes(), kept)
        self.assertEqual((repo.dir / ".claude/state/ledger.json").read_bytes(), ledger)

    def test_ac_016_the_rest_that_passes_says_so(self):
        repo = self.phases(types="lib/x.py:3: error: bad")
        r = repo.run("verify", "--rest")
        self.assertEqual((r.returncode, json.loads(r.stdout)["note"]), (0, "; the phases after types pass"))

    def test_ac_016_what_did_not_run_is_no_pass(self):
        repo = self.repo(acceptance=False)
        repo.run("baseline")
        self.says(repo, tests="FAILED x")
        self.verify(repo)
        self.assertEqual(json.loads(repo.run("verify", "--rest").stdout)["note"], "")
        repo = self.repo(types=f"{PY} say.py types", tests=f"{PY} say.py tests")
        self.says(repo, tests="FAILED before")
        repo.run("baseline")
        self.says(repo, types="error: bad", tests="FAILED before")
        self.verify(repo)
        said = json.loads(repo.run("verify", "--rest").stdout)
        self.assertEqual(said["note"], "; the phases after types pass but for what failed before the run (tests)")

    def test_ac_016_nothing_after_a_build_or_when_nothing_was_cut(self):
        repo = self.phases(build="error: no", tests="FAILED x")
        said = json.loads(repo.run("verify", "--rest").stdout)
        self.assertEqual((said["phases"], said["note"]), ([], "; the phases after build were not run: they need it"))
        self.assertEqual(self.ran(repo), [])
        repo = self.phases()
        self.assertEqual(json.loads(repo.run("verify", "--rest").stdout)["note"], "")
        self.assertEqual(self.ran(repo), [])

    def test_ac_016_nothing_after_a_phase_cut_by_time(self):
        repo = self.phases(types="lib/x.py:3: error: bad")
        path = repo.dir / ".claude/state/runs/verify.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        next(p for p in data["phases"] if p["name"] == "types")["timed_out"] = True
        path.write_text(json.dumps(data), encoding="utf-8")
        self.assertEqual(json.loads(repo.run("verify", "--rest").stdout)["note"], "")
        self.assertEqual(self.ran(repo), [])

    def test_ac_016_the_stop_says_everything(self):
        s = run("a failure nobody owns stops the run with everything that fails")
        self.assertEqual(s["detail"], NO_OWNER + "; also failing after types: tests, acceptance")
        self.assertEqual([p["name"] for p in s["verification_rest"]], ["tests", "acceptance"])
        self.assertEqual(run_history.stop_code(s), "no-owner")
        self.assertEqual(s["gates"].count("verify --rest"), 1)
        s = run("a verification at the fix limit lists the phases it left out")
        self.assertEqual(s["result"], "REVIEW")
        self.assertEqual(s["detail"], (NOBODY + "; also failing after tests: acceptance")[2:])
        self.assertEqual(len(s["verification_rest"]), 1)

    def test_ac_016_no_answer_is_said(self):
        s = run("the phases left out that give no answer are said in the stop")
        self.assertEqual(s["detail"], NO_OWNER + "; the phases after the first red one could not be run")
        self.assertIsNone(s["verification_rest"])

    def test_ac_016_not_when_nothing_was_cut_or_the_run_goes_on(self):
        for name in ("verification fails with no owner", "an old acceptance test is repaired by the test-author",
                     "a repaired test of an earlier cycle does not wait for an acceptance failure of a package"):
            with self.subTest(name=name):
                self.assertNotIn("verify --rest", run(name)["gates"])


class LiteralTests(unittest.TestCase):
    def test_ac_017_a_short_value_is_written_with_its_context(self):
        manifest = json.loads(json.dumps(MANIFEST))
        manifest["pins"] = {"literals": ["20"], "untouched": []}
        repo = Repo(manifest)
        self.addCleanup(repo.cleanup)
        r = repo.run("validate")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("at least 3 characters. Write a shorter value with its context", r.stdout + r.stderr)
        self.assertIn("toHaveLength(20)", (ROOT / ".claude/commands/architect.md").read_text(encoding="utf-8"))


@FLOW_REPO_ONLY
class ReleaseTests(unittest.TestCase):
    def test_ac_018_the_notes_and_the_guide(self):
        notes = upgrade_notes.NOTES["2.46.3"]
        for issue in ("#361", "#362"):
            self.assertTrue(any(n.startswith("fix: ") and issue in n for n in notes), issue)
        self.assertFalse([n for n in notes if n.startswith("feat")])
        self.assertIn("changed test", feedback.PENDING)
        for rel in ("docs/how-it-works.md", ".claude/commands/implement.md"):
            text = (ROOT / rel).read_text(encoding="utf-8")
            for word in ("verification_rest", "changed test"):
                self.assertIn(word, text, rel)


if __name__ == "__main__":
    unittest.main()

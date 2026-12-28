"""Acceptance tests of design 0125 (issues 387 and 384): a whole green stays good when all that changed since is what
its command does not read. AC-013 to AC-017 of docs/architecture/0125-kept-greens.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_zzzi.py
"""
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

BIN = Path(__file__).resolve().parent
sys.path.insert(0, str(BIN))
import core  # noqa: E402
import installer  # noqa: E402
import kept_green  # noqa: E402
import upgrade_notes  # noqa: E402
from test_agentic import PY  # noqa: E402
from test_cycle_zzzg import PLAN as BEFORE, RUNNER, TESTS, ReuseCase  # noqa: E402

ROOT = BIN.parents[1]
FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
REUSED = "reused: a whole green of this run"
OWED = "WHOLE SUITE OWED"
LINT = "open('ignored/calls.txt', 'a').write('lint\\n')\n"
DOCUMENTS = {"files": ["docs/guide.md", "manual/"], "read_by": ["acceptance/test_docs.py", "tests/test_manual.py"]}
READERS = ["tests tests/test_manual.py", "acceptance acceptance/test_docs.py"]


# The runner of test_cycle_zzzg, told the folder it runs: it takes every file of it, and does not name QA's.
FOLDER_RUNNER = RUNNER.replace("sys.argv[2:]\n", "[f for f in sys.argv[2:] if pathlib.Path(f).is_file()]\n") \
    .replace("print(name, *files, file=fh)", "print(name, *sys.argv[2:], file=fh)").replace('"qa"', '"q" + "a"')
ACCEPTANCE = f"{PY} runner.py acceptance"
PLAN = {**BEFORE, "acceptance": {**BEFORE["acceptance"], "command": f"{ACCEPTANCE} acceptance/"}}
WHOLE = ["tests", "acceptance acceptance/"]


def without(plan, *keys):
    return {k: v for k, v in plan.items() if k not in keys}


def acceptance(command):
    return {**PLAN, "acceptance": {"files": ["acceptance/"], "command": command}}


class KeptCase(ReuseCase):
    plan = PLAN

    def setUp(self):
        super().setUp()
        self.repo.write("runner.py", FOLDER_RUNNER)


class KeptTests(KeptCase):
    def start(self, plan=PLAN):
        self.edit_plan(**plan)
        self.verify()

    def end(self):
        self.repo.run("claim", "QA")
        self.repo.run("open-stage", "qa")
        return self.repo.run("close-stage", "qa", "QA=pass", "--end")

    def test_ac_013_a_file_of_qa_does_not_repeat_the_acceptance(self):
        for path in ("qa/a_test.go", "qa/more.json", "qa/notes.md"):
            with self.subTest(path):
                self.start()
                self.repo.write(path, "new")
                code, calls, out = self.suite()
                self.assertEqual((code, calls), (0, ["tests"]), out)
                self.assertIn(REUSED, out)
                self.assertNotIn(OWED, self.end().stdout)
                self.assertEqual(self.verify(), [])
        self.assertGreaterEqual(self.timings()["kept"]["runs"], 3)

    def test_ac_013_with_no_scoped_tests(self):
        self.edit_plan()
        body = json.dumps(without(PLAN, "scoped_tests"), indent=2)
        self.repo.write("architecture.md", f"# A\n\n```json wp-manifest\n{body}\n```\n")
        self.verify()
        self.repo.write("qa/test_new.py", "new")
        self.assertEqual(self.suite()[:2], (0, ["tests"]))

    def test_ac_013_the_whole_owed_after_a_partial_leaves_the_acceptance(self):
        self.start()
        self.repo.write("qa/test_new.py", "new")
        self.assertEqual(self.suite()[:2], (0, ["tests qa/test_new.py"]))
        self.assertIn(OWED, self.end().stdout)
        self.assertEqual(self.verify(), ["tests"])
        self.assertNotIn(OWED, self.end().stdout)

    def test_ac_013_a_red_test_of_qa_is_seen(self):
        self.start()
        self.repo.write("qa/a_test.go", "RED")
        self.assertEqual(self.suite()[:2], (1, ["tests"]))

    def test_ac_014_another_change_runs_the_acceptance(self):
        for path in ("src/a.py", "acceptance/test_a.py", "acceptance/helpers.py", "shared/data.json"):
            with self.subTest(path):
                self.start()
                self.repo.write("qa/a_test.go", path)
                self.repo.write(path, f"changed for {path}")
                self.assertEqual(self.suite()[1], WHOLE)

    def test_ac_014_a_path_that_may_be_read(self):
        for path in ("qa/acceptance_more.json", "qa/AcceptanceFlow.json", "qa/acceptance/x.json"):
            with self.subTest(path):
                self.start()
                self.repo.write(path, "the command's word may be a pattern")
                code, calls, out = self.suite()
                self.assertEqual(calls, WHOLE)
                self.assertIn(f"The acceptance runs again for files of QA's zone: its command may take {path}", out)

    def test_ac_014_a_file_that_may_use_qa(self):
        for path, text in (("acceptance/test_b.py", 'open("qa/data.json")'), ("acceptance/test_b.py", "d = 'qa'"),
                           ("acceptance/test_b.py", "../qa/data.json"), ("acceptance/test_b.py", "require('../qa')"),
                           ("acceptance/test_b.py", "from qa.helpers import x"), ("conftest.py", "from qa import x"),
                           ("conftest.py", "pytest_plugins = ['qa.fixtures']"), ("package.json", '["./qa/setup.js"]'),
                           ("Start.ps1", ". .\\qa\\Start.ps1"),
                           ("tests/test_old.py", "from tests.qa import x"), ("tests/test_old.py", "from ..qa import x"),
                           ("pytest.ini", "pythonpath = src qa"), ("run.sh", 'pytest "$1" qa'),
                           (".mocharc.yml", "require: qa/setup.js"), (".rspec", "--require ./qa/helper"),
                           ("phpunit.xml", 'bootstrap="QA/start.php"'), ("package-lock.json", '{"qa": {}}')):
            with self.subTest(path=path, text=text):
                self.repo.write(path, text)
                self.start()
                self.repo.write("qa/more.json", path + text)
                code, calls, out = self.suite()
                self.assertEqual(calls, WHOLE)
                self.assertIn(f"{path} names QA's folder", out)
                self.repo.write(path, "nothing")

    def test_ac_014_a_command_that_does_not_name_its_zone(self):
        zones = {"acceptance/": "qa/", "tests/acceptance/": "tests/qa/"}
        yes = ("python3 -m pytest acceptance -q", "python3 -m pytest -q acceptance", "go test -v ./acceptance/...",
               "python3 -m unittest discover -s acceptance -p test_*.py",
               "uv run pytest acceptance", "npx vitest run acceptance", "node node_modules/.bin/jest acceptance",
               "py -3 -m pytest acceptance", "vendor/bin/phpunit acceptance", "npx jest acceptance --ci",
               "python3 run.py acceptance/", "pytest acceptance/test_a.py::test_x",
               "pwsh -File r.ps1 -Path acceptance/")
        no = ("python3 -m pytest", "python3 -m pytest .", "go test ./...", "python3 -m pytest acceptance qa",
              "python3 -m pytest -m acceptance", "python3 -m pytest -k acceptance", "make acceptance",
              "npm run acceptance", "npm test -- acceptance/", "npx vitest run --config acceptance/vitest.config.ts",
              "python3 -m pytest --ignore=acceptance/old", "npx jest -c qa/jest.js acceptance",
              "hatch run test acceptance/", "python3 -m tox -- acceptance/", "./run acceptance/",
              "py -3 -m tox -- acceptance/", "python3 -u -m nox -- acceptance/", "node --run test -- acceptance/",
              "cargo xtask acceptance/", "docker compose run acceptance pytest", "npm run jest -- acceptance",
              "make pytest acceptance", "python3 -m pytest acceptance -p qa.fixtures",
              "python3 -m unittest acceptance/test_a.py qa.test_b", "npx jest acceptance */*.spec.js",
              "npx mocha acceptance", "npx playwright test acceptance", "npx jest acceptance/**/*.spec.js",
              "node node_modules/mocha/bin/mocha.js acceptance/", "npx jest acceptance flows|smoke",
              "python3 run.py -s acceptance/settings.json", "qa/bin/pytest acceptance", "pytest acceptance/..",
              "pytest acceptance /srv/repo",
              "python3 qa/run.py acceptance/", "node -r ./qa/setup.js run.js acceptance/",
              "dotnet test acceptance/A.csproj",
              "python3 -m pytest acceptance ../more", "")
        for at, qa in zones.items():
            for command in yes + no:
                command = command.replace("acceptance", at.rstrip("/")) if at != "acceptance/" else command
                command = command.replace("qa", qa.rstrip("/")) if at != "acceptance/" else command
                manifest = {"acceptance": {"files": [at], "command": command}, "qa": {"files": [qa]}}
                with self.subTest(command):
                    self.assertEqual(kept_green.names_its_zone(manifest),
                                     command.replace("tests/", "") in yes)
        for at, command in (("tests/acceptance/", "pytest tests"), ("tests/", "pytest tests/a"),
                            ("acceptance/", "python3 run.py acceptance")):
            manifest = {"acceptance": {"files": [at], "command": command}, "qa": {"files": ["tests/qa/"]}}
            self.assertFalse(kept_green.names_its_zone(manifest), command)

    def test_ac_014_what_does_not_use_qa(self):
        for path, text in ((".github/workflows/ci.yml", "run: pytest qa"), ("README.md", "qa/"), (".gitignore", None),
                           ("src/b.py", "# QA-team, aqa, qa_mode")):
            self.repo.write(path, text or "ignored/\n.claude/state/\n__pycache__/\nqa/tmp/\n")
        self.start()
        (self.repo.dir / "logo.gif").write_bytes(b"GIF\0 qa \xff")
        self.repo.write("yarn.lock", "integrity sha512-a+qa/b sha512-c/qa+d")
        self.verify()
        self.repo.write("qa/more.json", "x")
        self.assertEqual(self.suite()[1], ["tests"])

    def test_ac_014_a_word_of_the_command_that_the_file_matches(self):
        plan = {"acceptance": {"files": ["acceptance/"], "command": "npx jest acceptance smoke"}}
        self.assertEqual(kept_green.why_repeated(plan, {"qa/smoke/a.test.ts"}, []),
                         "its command may take qa/smoke/a.test.ts")

    def test_ac_014_a_subcommand_is_only_of_its_runner(self):
        plan = {"acceptance": {"files": ["acceptance/"], "command": "npx jest test acceptance"}}
        self.assertIsNotNone(kept_green.why_repeated(plan, {"qa/login.test.js"}, []))

    def test_ac_014_the_script_of_the_command_is_always_read(self):
        script = ".github/scripts/run.py"
        self.repo.write(script, "open('qa/data.json')")
        plan = {"acceptance": {"files": ["acceptance/"], "command": f"python3 {script} acceptance/"}}
        with mock.patch.object(kept_green, "ROOT", self.repo.dir):
            self.assertEqual(kept_green.why_repeated(plan, {"qa/data.json"}, [script]), f"{script} names QA's folder")

    def test_ac_014_a_zone_that_is_a_file(self):
        plan = {"acceptance": {"files": ["tests/a/"], "command": "pytest tests/a"},
                "qa": {"files": ["tests/qa/", "tests/conftest.py"]}}
        self.assertIn("tests/conftest.py is in no folder", kept_green.why_repeated(plan, {"tests/conftest.py"}, []))
        self.assertIsNone(kept_green.why_repeated(plan, {"tests/qa/test_x.py"}, []))

    def test_ac_014_a_mock_that_jest_gives_to_all(self):
        plan = {"acceptance": {"files": ["acceptance/"], "command": "npx jest acceptance"}}
        self.assertIn("jest may give", kept_green.why_repeated(plan, {"qa/__mocks__/axios.js"}, []))

    def test_ac_014_the_folder_of_the_repository_has_the_word(self):
        plan = {"acceptance": {"files": ["acceptance/"], "command": "npx jest acceptance"}}
        with mock.patch.object(kept_green, "ROOT", Path("/srv/acceptance-portal")):
            self.assertEqual(kept_green.why_repeated(plan, {"qa/x.js"}, []), "its command may take qa/x.js")

    def test_ac_014_a_red_test_of_qa_keeps_the_acceptance_green(self):
        self.start()
        for path in (self.repo.dir / ".claude/state/cache").glob("*.green"):
            kept = json.loads(path.read_text(encoding="utf-8"))
            path.write_text(json.dumps({**kept, "seconds": 10 ** 6}), encoding="utf-8")
        self.repo.write("qa/test_new.py", "RED")
        self.assertEqual(self.suite()[:2], (1, ["tests qa/test_new.py"]), "no time for the whole tests")
        self.assertEqual(self.suite()[:2], (1, ["tests"]))

    def test_ac_014_a_file_that_has_just_gone(self):
        with mock.patch.object(kept_green, "ROOT", self.repo.dir):
            why = kept_green.why_repeated(self.plan, {"qa/x.json"}, ["src/gone.py"])
        self.assertEqual(why, "src/gone.py names QA's folder")

    def test_ac_014_a_command_with_no_path_repeats_it(self):
        self.start({**PLAN, "acceptance": {**PLAN["acceptance"], "command": ACCEPTANCE}})
        self.repo.write("qa/more.json", "x")
        code, calls, out = self.suite()
        self.assertEqual(calls, ["tests", "acceptance"])
        self.assertIn("does not name a path of its own zone", out)

    def test_ac_014_no_green_to_stand_on(self):
        self.start()
        self.repo.write("ignored/red", "x")
        self.repo.write("src/a.py", "a = 3")
        self.assertEqual(self.suite()[0], 1)
        (self.repo.dir / "ignored/red").unlink()
        self.repo.write("src/a.py", "a = 1\n")
        self.repo.write("qa/more.json", "x")
        self.calls()
        self.assertEqual(self.suite()[1], WHOLE)

    def test_ac_014_the_stored_result_is_gone_or_the_cache_is_off(self):
        self.start()
        self.repo.write("qa/more.json", "x")
        self.assertEqual(self.suite(env={"AGENTIC_NO_CACHE": "1"})[1], WHOLE)
        self.repo.write("qa/more.json", "y")
        for path in (self.repo.dir / ".claude/state/cache").glob("*.json"):
            path.unlink()
        self.assertEqual(self.suite()[1], WHOLE)

    def test_ac_014_another_build_output(self):
        self.repo.write("dist/app.js", "one")
        self.repo.write(".gitignore", "ignored/\n.claude/state/\n__pycache__/\ndist/\n")
        self.start({**PLAN, "acceptance": {**PLAN["acceptance"], "build": {"outputs": ["dist/"], "sources": ["src/"]}}})
        self.repo.write("qa/more.json", "x")
        self.repo.write("dist/app.js", "another one, longer")
        self.assertIn(WHOLE[1], self.suite()[1])


class DocumentTests(KeptCase):
    plan = {**PLAN, "verify": {**PLAN["verify"], "lint": f"{PY} lint.py"}, "documents": DOCUMENTS}

    def setUp(self):
        super().setUp()
        for path, text in {"lint.py": LINT, "docs/guide.md": "guide", "manual/one.md": "one", "manual/two.md": "two",
                           "acceptance/test_docs.py": "reads docs/guide.md", "tests/test_manual.py": "m"}.items():
            self.repo.write(path, text)
        self.verify()

    def outcome(self):
        r = self.repo.run("verify")
        return r.returncode, self.calls()

    def test_ac_015_only_the_readers_run(self):
        self.repo.write("docs/guide.md", "changed")
        self.assertEqual(self.outcome(), (0, ["lint", *READERS]))
        self.repo.write("manual/three.md", "new")
        (self.repo.dir / "manual/two.md").unlink()
        self.assertEqual(self.outcome(), (0, ["lint", *READERS]), "compared with the last whole run")
        self.assertEqual(self.outcome(), (0, []), "the same tree replays")
        self.assertGreaterEqual(self.timings()["kept"]["runs"], 4)

    def test_ac_015_with_a_file_of_qa_beside_it(self):
        self.repo.write("docs/guide.md", "changed")
        self.repo.write("qa/more.json", "x")
        self.assertEqual(self.outcome(), (0, ["lint", "tests", READERS[1]]))

    def test_ac_015_suite_knows_it_too(self):
        self.repo.write("docs/guide.md", "changed")
        self.assertEqual(self.suite()[:2], (0, READERS))

    def test_ac_015_a_reader_that_counts_no_test(self):
        self.repo.write("tests/test_manual.py", "SKIP")
        self.verify_quietly()
        self.repo.write("docs/guide.md", "changed")
        self.assertEqual(self.outcome(), (0, ["lint", READERS[0], "tests", READERS[1]]))

    def test_ac_015_a_whole_that_would_not_fit_after_the_readers(self):
        for path in (self.repo.dir / ".claude/state/cache").glob("*.green"):
            kept = json.loads(path.read_text(encoding="utf-8"))
            path.write_text(json.dumps({**kept, "seconds": 10 ** 6}), encoding="utf-8")
        self.repo.write("docs/guide.md", "changed")
        self.assertEqual(self.outcome(), (0, ["lint", *WHOLE]))

    def test_ac_015_a_reader_that_is_the_whole_command(self):
        command = f"{ACCEPTANCE} acceptance/test_docs.py"
        self.edit_plan(acceptance={**PLAN["acceptance"], "command": command}, documents=DOCUMENTS)
        self.verify_quietly()
        self.repo.write("docs/guide.md", "changed")
        self.assertEqual(self.outcome(), (0, ["lint", READERS[0], READERS[1]]))

    def verify_quietly(self):
        self.repo.run("verify")
        self.calls()

    def test_ac_015_a_reader_that_fails_for_the_document(self):
        runner = (self.repo.dir / "runner.py").read_text(encoding="utf-8")
        reads = "texts += [pathlib.Path('docs', 'guide' + '.md').read_text()] if name == 'acceptance' else []\n"
        self.repo.write("runner.py", runner.replace("red = sum", reads + "red = sum"))
        self.verify_quietly()
        self.repo.write("docs/guide.md", "RED")
        code, calls = self.outcome()
        self.assertEqual((code, calls[-2:]), (3, [READERS[1], WHOLE[1]]))

    def test_ac_015_a_missing_reader(self):
        (self.repo.dir / "tests/test_manual.py").unlink()
        self.verify_quietly()
        self.repo.write("docs/guide.md", "changed")
        self.assertEqual(self.outcome(), (0, ["lint", "tests", READERS[1]]))

    def test_ac_015_a_file_that_names_it_and_is_not_listed(self):
        for path in ("tests/test_old.py", "src/a.py", "qa/data.json", "src/Guide.Tests.ps1", "src/guide.astro"):
            self.repo.write(path, (self.repo.dir / path).read_text() if (self.repo.dir / path).exists() else "x")
            with self.subTest(path):
                before = (self.repo.dir / path).read_text(encoding="utf-8")
                self.repo.write(path, "open('../docs/Guide.md')")
                self.verify_quietly()
                self.repo.write("docs/guide.md", f"changed for {path}")
                self.assertEqual(self.outcome(), (0, ["lint", *WHOLE]))
                self.repo.write(path, before)

    def test_ac_015_a_command_that_reads_it(self):
        for more in ("docs/api/guide.md", "docs", "./docs/", "docs/api", ".", "--doctest-glob=*.md"):
            with self.subTest(more):
                plan = {**self.plan, "verify": {"tests": f"{TESTS} {more}"},
                        "documents": {**DOCUMENTS, "files": ["docs/"]}}
                self.assertEqual(kept_green.spared(plan, "tests", {"docs/api/guide.md"}, []), (set(), set()))
        self.assertEqual(kept_green.spared(self.plan, "tests", {"docs/guide.md"}, []), (set(), {"docs/guide.md"}))

    def test_ac_015_a_runner_told_their_kind(self):
        self.repo.write("pytest.ini", "addopts = --doctest-glob=*.md")
        self.verify_quietly()
        self.repo.write("docs/guide.md", "changed")
        self.assertEqual(self.outcome(), (0, ["lint", *WHOLE]))

    def test_ac_015_what_is_no_declared_document(self):
        for path in ("manual/data.json", "docs/other.md", "src/a.py"):
            with self.subTest(path):
                self.verify_quietly()
                self.repo.write("docs/guide.md", f"changed for {path}")
                self.repo.write(path, f"changed for {path}")
                self.assertEqual(self.outcome(), (0, ["lint", *WHOLE]))

    def test_ac_015_with_no_documents(self):
        body = json.dumps(without(self.plan, "documents"), indent=2)
        self.repo.write("architecture.md", f"# A\n\n```json wp-manifest\n{body}\n```\n")
        self.verify_quietly()
        self.repo.write("docs/guide.md", "changed")
        self.assertEqual(self.outcome(), (0, ["lint", *WHOLE]))


class ManifestTests(KeptCase):
    def validate(self, documents, plan=PLAN):
        body = json.dumps({**plan, "documents": documents}, indent=2)
        self.repo.write("architecture.md", f"# A\n\n```json wp-manifest\n{body}\n```\n")
        return self.repo.run("validate")

    def test_ac_016_the_errors(self):
        good = {"files": ["docs/guide.md"], "read_by": []}
        bad = ([], {}, {"files": ["docs/guide.md"]}, {**good, "files": []}, {**good, "files": "docs/guide.md"},
               {**good, "files": ["../guide.md"]}, {**good, "files": ["requirements.txt"]},
               {**good, "files": ["src/a.py"]}, {**good, "files": ["qa/notes.md"]}, {**good, "files": ["acceptance/"]},
               {**good, "read_by": "tests/test_old.py"}, {**good, "read_by": ["/tests/test_old.py"]},
               {**good, "read_by": ["tests/"]}, {**good, "more": 1})
        for documents in bad:
            with self.subTest(documents=documents):
                r = self.validate(documents)
                self.assertEqual(r.returncode, 1, r.stdout)
                self.assertRegex(r.stderr, r"(?m)^\s+documents: ")

    def test_ac_016_a_zone_of_another_shape(self):
        r = self.validate({"files": ["docs/guide.md"], "read_by": []},
                          {**PLAN, "acceptance": {**PLAN["acceptance"], "files": "acceptance/"}})
        self.assertEqual(r.returncode, 1)
        self.assertNotIn("Traceback", r.stderr)

    def test_ac_016_a_reader_needs_a_command(self):
        for path, plan in (("tests/test_old.py", without(PLAN, "scoped_tests")),
                           ("acceptance/test_a.py", acceptance(f"{ACCEPTANCE} acceptance/")),
                           ("tests/test_old.py", {**PLAN, "verify": {"lint": f"{PY} lint.py"}})):
            with self.subTest(path):
                r = self.validate({"files": ["docs/guide.md"], "read_by": [path]}, plan)
                self.assertIn(path, r.stderr)
                self.assertEqual(self.validate({"files": ["docs/guide.md"], "read_by": [path]}).returncode, 0)

    def test_ac_016_the_module_is_installed(self):
        self.assertIn("kept_green", installer.INSTALL_BIN.split())

    def test_ac_016_a_test_that_names_one(self):
        self.repo.write("docs/guide.md", "x")
        self.repo.write("tests/test_old.py", "read('docs/guide.md')")
        r = self.validate({"files": ["docs/"], "read_by": []})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertRegex(r.stdout, r"warning: documents: .*tests/test_old\.py")
        r = self.validate({"files": ["docs/"], "read_by": ["tests/test_old.py"]})
        self.assertNotIn("documents:", r.stdout + r.stderr)


@FLOW_REPO_ONLY
class ReleaseTests(unittest.TestCase):
    def test_ac_017_the_release(self):
        notes = upgrade_notes.NOTES["2.50.0"]
        for issue in ("#387", "#384"):
            self.assertTrue(any(n.startswith("feat: ") and issue in n for n in notes), issue)
        for path, text in ((".claude/commands/architect.md", "**`documents`"), ("docs/how-it-works.md", "`documents`"),
                           (".claude/commands/implement.md", "`kept`"),
                           (".claude/agents/qa.md", "do not repeat the acceptance")):
            self.assertIn(text, (ROOT / path).read_text(encoding="utf-8"), path)


if __name__ == "__main__":
    unittest.main()

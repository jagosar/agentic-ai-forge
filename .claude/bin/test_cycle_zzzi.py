"""Acceptance tests of design 0125 (issues 387 and 384): a whole green stays good when all that changed since is what
its command does not read. AC-013 to AC-017 of docs/architecture/0125-kept-greens.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_zzzi.py
"""
import json
import sys
import unittest
from pathlib import Path

BIN = Path(__file__).resolve().parent
sys.path.insert(0, str(BIN))
import core  # noqa: E402
import installer  # noqa: E402
import upgrade_notes  # noqa: E402
from test_agentic import PY  # noqa: E402
from test_cycle_zzzg import ACCEPTANCE, PLAN, WHOLE, ReuseCase  # noqa: E402

ROOT = BIN.parents[1]
FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
REUSED = "reused: a whole green of this run"
OWED = "WHOLE SUITE OWED"
LINT = "open('ignored/calls.txt', 'a').write('lint\\n')\n"
DOCUMENTS = {"files": ["docs/guide.md", "manual/"], "read_by": ["acceptance/test_docs.py", "tests/test_manual.py"]}
READERS = ["tests tests/test_manual.py", "acceptance acceptance/test_docs.py"]


def without(plan, *keys):
    return {k: v for k, v in plan.items() if k not in keys}


def acceptance(command):
    return {**PLAN, "acceptance": {"files": ["acceptance/"], "command": command}}


class KeptTests(ReuseCase):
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
        for path in ("qa/acceptance_more.json", "qa/acceptance/x.json"):
            with self.subTest(path):
                self.start()
                self.repo.write(path, "the command's word may be a pattern")
                self.assertEqual(self.suite()[1], WHOLE)
        for text in ('open("qa/data.json")', "folder = 'qa'", "../qa/data.json"):
            with self.subTest(text):
                self.repo.write("acceptance/test_b.py", text)
                self.start()
                self.repo.write("qa/more.json", text)
                self.assertEqual(self.suite()[1], WHOLE)

    def test_ac_014_a_command_that_does_not_name_its_zone(self):
        for more in ("", " .", " ./...", " qa/data.json"):
            command = f"{PY} runner.py acceptance"
            zone = "acceptance/" if more else "checks/"
            with self.subTest(more):
                self.repo.write("checks/test_c.py", "c")
                self.repo.write("runner.py", self.lenient())
                self.start({**PLAN, "acceptance": {"files": [zone], "command": command + more}})
                self.repo.write("qa/more.json", f"for {more}")
                self.assertIn("acceptance" + more, self.suite()[1])

    def lenient(self):
        """The runner, which takes any folder as if it had no argument."""
        text = (self.repo.dir / "runner.py").read_text(encoding="utf-8")
        return text.replace("sys.argv[2:]\n", "[f for f in sys.argv[2:] if pathlib.Path(f).is_file()]\n") \
            .replace("print(name, *files, file=fh)", "print(name, *sys.argv[2:], file=fh)")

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
        self.assertIn("acceptance", self.suite()[1])


class DocumentTests(ReuseCase):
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

    def test_ac_015_a_reader_that_does_not_pass(self):
        self.repo.write("docs/guide.md", "changed")
        self.repo.write("ignored/red", "x")
        for text in ("RED", "SKIP"):
            with self.subTest(text):
                self.repo.write("tests/test_manual.py", text)
                self.verify_quietly()
                self.repo.write("docs/guide.md", f"changed for {text}")
                code, calls = self.outcome()
                self.assertIn("tests", calls)
                self.assertNotEqual(code, 0)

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
        self.assertEqual((code, calls[-2:]), (3, [READERS[1], "acceptance"]))

    def test_ac_015_a_missing_reader(self):
        (self.repo.dir / "tests/test_manual.py").unlink()
        self.verify_quietly()
        self.repo.write("docs/guide.md", "changed")
        self.assertEqual(self.outcome(), (0, ["lint", "tests", READERS[1]]))

    def test_ac_015_a_file_that_names_it_and_is_not_listed(self):
        for path in ("tests/test_old.py", "src/a.py", "qa/data.json"):
            with self.subTest(path):
                before = (self.repo.dir / path).read_text(encoding="utf-8")
                self.repo.write(path, "open('../docs/Guide.md')")
                self.verify_quietly()
                self.repo.write("docs/guide.md", f"changed for {path}")
                self.assertEqual(self.outcome(), (0, ["lint", *WHOLE]))
                self.repo.write(path, before)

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


class ManifestTests(ReuseCase):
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

    def test_ac_016_a_reader_needs_a_command(self):
        for path, plan in (("tests/test_old.py", without(PLAN, "scoped_tests")),
                           ("acceptance/test_a.py", acceptance(ACCEPTANCE))):
            with self.subTest(path):
                r = self.validate({"files": ["docs/guide.md"], "read_by": [path]}, plan)
                self.assertIn(path, r.stderr)
                self.assertEqual(self.validate({"files": ["docs/guide.md"], "read_by": [path]}).returncode, 0)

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
        self.assertIn("kept_green", installer.INSTALL_BIN.split())
        for path, text in ((".claude/commands/architect.md", "**`documents`"), ("docs/how-it-works.md", "`documents`"),
                           (".claude/commands/implement.md", "`kept`"),
                           (".claude/agents/qa.md", "do not repeat the acceptance")):
            self.assertIn(text, (ROOT / path).read_text(encoding="utf-8"), path)


if __name__ == "__main__":
    unittest.main()

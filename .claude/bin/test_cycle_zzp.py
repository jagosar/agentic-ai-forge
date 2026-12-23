"""Acceptance tests of design 0105 (issues 347 and 348): a failure that names a file in another form of its path finds
its owner, and the review diffs start at the commit the run began from.
Docs: docs/architecture/0105-path-forms.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_zzp.py
"""
import inspect
import time
import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

BIN = Path(__file__).resolve().parent
ROOT = BIN.parents[1]
sys.path.insert(0, str(BIN))
import core  # noqa: E402
import installer  # noqa: E402
import scoping  # noqa: E402
import stage  # noqa: E402
import upgrade_notes  # noqa: E402
import verification  # noqa: E402
from test_agentic import MANIFEST, PY, Repo  # noqa: E402

try:
    import path_forms
    import run_base
except ImportError:  # before the design is implemented: every test that needs them fails, none errors at import
    path_forms = run_base = None

FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
GIT = ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid"]
INDEX = ".claude/state/runs/review/index.json"
NAV, MARK = "next/web/src/ui/SideNav.svelte", "next/web/src/ui/AppMark.svelte"
WEB = {"work_packages": [{"id": "WP-04", "wave": 1, "depends_on": [], "files": [MARK]},
                         {"id": "WP-06", "wave": 1, "depends_on": [], "files": [NAV]}]}
FILES = [NAV, MARK, "next/web/index.ts", "index.ts", "api/src/x.ts", "packages/x/src/a.ts", "one/lib/dup.ts",
         "two/lib/dup.ts", "next/web/src/routes/+page.svelte"]
FAIL = ("print('src\\\\ui\\\\SideNav.svelte:12:3 Error: Type string is not assignable')\n"
        "print('  Error: imported from ./AppMark.svelte')\nraise SystemExit(1)\n")


def whole(text, owned=(), files=FILES):
    return path_forms.whole(text, owned, files)


class WholeTests(unittest.TestCase):
    def test_ac_001_a_path_from_a_subfolder_becomes_whole(self):
        self.assertEqual(whole("src\\ui\\SideNav.svelte:12:3 Error"), f"{NAV}:12:3 Error")
        self.assertEqual(whole("imported from ./AppMark.svelte"), f"imported from {MARK}")
        self.assertEqual(whole("see ../api/src/x.ts(4)"), "see api/src/x.ts(4)")
        self.assertEqual(whole("src/routes/+page.svelte:1"), "next/web/src/routes/+page.svelte:1")

    def test_ac_001_a_whole_path_with_a_blank_in_a_folder_is_left_alone(self):
        files = ["src/My Component/index.tsx", "lib/Component/index.tsx"]
        line = "src/My Component/index.tsx(3,1): error TS2322"
        self.assertEqual(whole(line, files=files), line)
        self.assertEqual(whole(line, owned=["src/My Component/"], files=["lib/Component/index.tsx"]), line)
        self.assertEqual(whole("in Component/index.tsx", files=files), "in lib/Component/index.tsx")

    def test_ac_001_another_file_or_folder_of_that_name_does_not_stop_the_resolution(self):
        files = ["conftest.py", "backend/tests/conftest.py", "services/app/src/handlers/x.py", "web/src/a.ts",
                 "web/test/a.test.ts"]
        self.assertEqual(whole("ERROR tests/conftest.py:12: boom", files=files),
                         "ERROR backend/tests/conftest.py:12: boom", "the root's conftest.py is another file")
        self.assertEqual(whole("app/src/handlers/x.py:10: error", owned=["src/"], files=files),
                         "services/app/src/handlers/x.py:10: error", "src/ is owned, and is not where this path starts")
        self.assertEqual(whole("in web/src/a.ts: FAIL test/a.test.ts", owned=["web/src/"], files=files),
                         "in web/src/a.ts: FAIL web/test/a.test.ts")

    def test_ac_001_an_import_is_read_from_the_file_its_line_names(self):
        files = ["src/app.ts", "src/util/x.ts", "lib/config.json", "lib/x.ts", "src/ui/nav.ts", "src/ui/mark.ts"]
        broken = "error TS2307: Cannot find module './config.json' imported from src/app.ts"
        self.assertEqual(whole(broken, files=files), broken, "the import is broken beside src/app.ts: nobody else's")
        self.assertEqual(whole("src/ui/nav.ts(3,1): cannot resolve './mark.ts'", files=files),
                         "src/ui/nav.ts(3,1): cannot resolve 'src/ui/mark.ts'")
        self.assertEqual(whole("src/ui/nav.ts: imports ../util/x.ts", files=files),
                         "src/ui/nav.ts: imports src/util/x.ts")
        self.assertEqual(whole("src/app.ts: imports ../../x.ts", files=files), "src/app.ts: imports ../../x.ts")
        self.assertEqual(whole("imported from ./config.json", files=files), "imported from lib/config.json",
                         "with no file on its line, the one file that ends with it")

    def test_ac_002_what_is_no_path_is_left_as_the_tool_wrote_it(self):
        line = "src/ui/SideNav.svelte:12:3 Error: expected 7 // 2 == 4, see https://example.invalid/doc"
        self.assertEqual(whole(line), "next/web/" + line)
        self.assertEqual(whole("C:\\\\repo\\\\x"), "C:/repo/x")

    def test_ac_002_a_long_run_of_dots_stays_fast(self):
        started = time.monotonic()
        for text in ("../" * 20000 + "zz", "a/" * 20000 + "zz", "./" * 20000 + "x.ts", "x." * 20000):
            path_forms.whole(text, (), FILES)
        self.assertLess(time.monotonic() - started, 5)

    def test_ac_001_what_names_nobody_stays_as_it_was(self):
        for text in ("lib/dup.ts:3 error",  # two files end with it
                     "at ./index.ts:3",  # index.ts and next/web/index.ts
                     "error in AppMark.svelte",  # a bare name with no ./ before it
                     "/usr/lib/node/src/ui/SideNav.svelte:1",  # absolute, outside the repository
                     "missing/src/nothing.ts"):
            with self.subTest(text=text):
                self.assertEqual(whole(text), text)

    def test_ac_001_an_owned_file_that_is_not_written_keeps_its_owner(self):
        self.assertEqual(whole("Cannot find src/a.ts", owned=["src/a.ts"]), "Cannot find src/a.ts")
        self.assertEqual(whole("Cannot find src/new/b.ts", owned=["src/new/"]), "Cannot find src/new/b.ts")
        self.assertEqual(whole("Cannot find src/a.ts"), "Cannot find packages/x/src/a.ts", "nobody owns src/a.ts")

    def test_ac_002_quoted_dotted_and_rooted_forms(self):
        root = core.ROOT.as_posix()
        self.assertEqual(whole('{"file": "next\\\\web\\\\src\\\\ui\\\\SideNav.svelte"}'), f'{{"file": "{NAV}"}}')
        self.assertEqual(whole(f"./{NAV}:3"), f"{NAV}:3")
        self.assertEqual(whole(f"{root}/{NAV}:3"), f"{NAV}:3")
        self.assertEqual(whole(f"{root.swapcase()}/{NAV}:3"), f"{NAV}:3", "the root's letters in another case")
        self.assertEqual(whole(f"{NAV}:3 and api/src/x.ts"), f"{NAV}:3 and api/src/x.ts", "whole paths stay")

    def test_ac_002_no_list_of_files_does_not_raise(self):
        with mock.patch.object(path_forms, "_repo_index", side_effect=OSError("no git")):
            self.assertEqual(path_forms.whole("./src/a.py:3", ["src/a.py"]), "src/a.py:3")
        self.assertEqual(whole("src\\ui\\x.ts", files=[]), "src/ui/x.ts")

    def test_ac_002_the_owned_patterns_are_those_of_packages_and_zones(self):
        found = path_forms.owned(dict(MANIFEST, qa={"files": ["checks/"]}))
        for pattern in ("src/a.py", "src/b/", "acceptance/", "checks/"):
            self.assertIn(pattern, found)


class ReaderTests(unittest.TestCase):
    """The four readers of a failure's text, in this process, against a list of files of their own."""

    def setUp(self):
        # The index, not the list: it is kept for the process, and an earlier test may have filled it.
        index = path_forms._by_name(FILES + ["qa/sub/test_q.py", "acceptance/t.py"])
        patcher = mock.patch.object(path_forms, "_repo_index", lambda: index)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_ac_002_attribute_reads_every_form(self):
        for line in ("src\\ui\\SideNav.svelte:12:3 Error", '{"file": "next\\\\web\\\\src\\\\ui\\\\SideNav.svelte"}',
                     f"./{NAV}:3", f"{core.ROOT.as_posix().swapcase()}/{NAV}:3"):
            with self.subTest(line=line):
                self.assertEqual(list(verification.attribute(WEB, [line])), ["WP-06"])
        self.assertEqual(verification.attribute(WEB, ["lib/dup.ts:3", "error in AppMark.svelte"]), {})
        plain = {"work_packages": [{"id": "WP-01", "files": ["src/a.py"]}, {"id": "WP-02", "files": ["util.py"]}]}
        self.assertEqual(list(verification.attribute(plain, ["./src/a.py:3: AssertionError"])), ["WP-01"])
        self.assertEqual(verification.attribute(plain, ["error in lib/util.py"]), {}, "lib/util.py is not util.py")

    def test_ac_003_the_stop_gate_finds_the_packages_own_lines(self):
        lines = ["FAILED test_x", "src/ui/SideNav.svelte:12:3 Error", "other"]
        own = stage.own_failure(WEB, "WP-06", lines)
        self.assertEqual(own, [f"{NAV}:12:3 Error"])
        self.assertEqual(stage.own_failure(WEB, "WP-04", lines), [])
        kept = f"{NAV}: expected 'lib/dup.ts' at http://localhost:8080/api, got 'src/routes/+page.svelte'"
        self.assertEqual(stage.own_failure(WEB, "WP-06", [kept]), [kept], "a line with the whole path is not rewritten")

    def test_ac_003_a_zone_gets_its_file(self):
        found = {}
        verification.zone_lines(found, "tests", ["FAILED sub/test_q.py::test_one - Error"], ["qa/"],
                                path_forms.owned(dict(WEB, qa={"files": ["qa/"]})))
        self.assertEqual(found.get("files"), ["qa/sub/test_q.py"])
        self.assertEqual(found.get("lines"), ["tests: FAILED qa/sub/test_q.py::test_one - Error"])

    def test_ac_003_a_line_that_names_the_whole_path_is_kept_as_the_tool_wrote_it(self):
        found = {}
        line = "qa/sub/test_q.py: W605 error: invalid escape sequence '\\d' see https://example.invalid/rules"
        verification.zone_lines(found, "lint", [line], ["qa/"], ["qa/"])
        self.assertEqual(found.get("lines"), ["lint: " + line])

    def test_ac_003_a_lint_line_from_a_subfolder_reaches_its_side_repair(self):
        import pipeline_parts
        found = {}
        verification.zone_lines(found, "lint", ["sub\\\\test_q.py:3:1: E501 line too long"], ["qa/"], ["qa/"])
        self.assertEqual(pipeline_parts.side_findings(found), {
            "files": ["qa/sub/test_q.py"], "lines": ["lint: qa/sub/test_q.py: E501 line too long"]})

    def test_ac_003_no_reader_keeps_its_own_copy(self):
        for function in (verification.attribute, verification.zone_lines, stage.own_failure,
                         scoping.scoped_selection):
            with self.subTest(function=function.__name__):
                source = inspect.getsource(function)
                self.assertIn("path_forms.whole(", source)
                self.assertNotIn("ROOT.as_posix()", source)


class VerifyTests(unittest.TestCase):
    def setUp(self):
        self.repo = Repo(dict(WEB, allow_bash=[], verify={"types": f"{PY} fail.py"}))
        self.addCleanup(self.repo.cleanup)
        for path in (NAV, MARK):
            self.repo.write(path, "<script></script>\n")

    def test_ac_001_verify_names_both_packages(self):
        self.repo.write("fail.py", FAIL)
        data = json.loads(self.repo.run("verify").stdout)
        suspects = data["suspects"]
        self.assertEqual(sorted(suspects), ["WP-04", "WP-06"], data)
        self.assertEqual(suspects["WP-06"]["files"], [NAV])
        self.assertTrue(any("SideNav" in x for x in suspects["WP-06"]["lines"]))
        self.assertTrue(any("AppMark" in x for x in suspects["WP-04"]["lines"]))

    def test_ac_001_a_file_moved_without_staging_counts_once(self):
        subprocess.run(["git", "add", "-A"], cwd=self.repo.dir, check=True)
        self.repo.write("old/src/ui/SideNav.svelte", "<script></script>\n")
        subprocess.run(["git", "add", "-A"], cwd=self.repo.dir, check=True)
        (self.repo.dir / "old/src/ui/SideNav.svelte").unlink()  # moved away: the index still lists it
        self.repo.write("fail.py", "print('src/ui/SideNav.svelte:12:3 Error: Type')\nraise SystemExit(1)\n")
        self.assertEqual(list(json.loads(self.repo.run("verify").stdout)["suspects"]), ["WP-06"])

    def test_ac_001_a_path_two_files_end_with_names_nobody(self):
        self.repo.write("other/src/ui/SideNav.svelte", "<script></script>\n")
        self.repo.write("fail.py", "print('src/ui/SideNav.svelte:12:3 Error: Type')\nraise SystemExit(1)\n")
        self.assertEqual(json.loads(self.repo.run("verify").stdout)["suspects"], {})


class ReviewDiffTests(unittest.TestCase):
    def setUp(self):
        self.repo = Repo(MANIFEST)
        self.addCleanup(self.repo.cleanup)
        self.repo.write("src/a.py", "a = 1\n")
        self.repo.write("src/c.py", "c = 1\n")
        self.commit("base")

    def commit(self, message):
        subprocess.run(["git", "add", "-A"], cwd=self.repo.dir, check=True)
        subprocess.run(GIT + ["commit", "-qm", message], cwd=self.repo.dir, check=True)

    def head(self):
        return subprocess.run(["git", "rev-parse", "HEAD"], cwd=self.repo.dir, capture_output=True, text=True,
                              check=True).stdout.strip()

    def base(self):
        return json.loads((self.repo.dir / ".claude/state/run-base.json").read_text(encoding="utf-8"))

    def opened(self):
        self.assertEqual(self.repo.run("open-stage", "review").returncode, 0)
        return {e["wp"]: (self.repo.dir / e["path"]).read_text(encoding="utf-8")
                for e in json.loads((self.repo.dir / INDEX).read_text(encoding="utf-8"))}

    def work(self):
        """A package's change committed, another's left in the working tree."""
        self.repo.write("src/a.py", "a = 2  # committed work\n")
        self.commit("wave 1")
        self.repo.write("src/c.py", "c = 2  # not committed\n")

    def test_ac_004_committed_work_is_in_the_diffs(self):
        first = self.head()
        self.assertEqual(self.repo.run("baseline").returncode, 0)
        self.assertEqual(self.base(), {"commit": first, "title": "# A"})
        self.work()
        diffs = self.opened()
        self.assertEqual(sorted(diffs), ["WP-01", "WP-03"])
        self.assertIn("committed work", diffs["WP-01"])
        self.assertEqual(json.loads(self.repo.run("open-stage", "review").stdout)["diffs_base"], first)

    def test_ac_004_without_a_base_the_diff_is_against_head(self):
        self.work()
        self.assertEqual(sorted(self.opened()), ["WP-03"])
        self.assertEqual(json.loads(self.repo.run("open-stage", "review").stdout)["diffs_base"], "HEAD")

    def test_ac_002_many_lines_stay_fast(self):
        files = [f"pkg{n}/src/mod{n % 50}/file{n}.ts" for n in range(50_000)]
        started = time.monotonic()
        for n in range(2000):
            path_forms.whole(f"src/mod{n % 50}/file{n}.ts:3 error and src/mod1/none.ts", (), None if n else files)
        self.assertLess(time.monotonic() - started, 5)

    def test_ac_004_another_plans_base_is_not_used(self):
        self.repo.run("baseline")
        self.work()
        plan = self.repo.dir / "architecture.md"
        plan.write_text(plan.read_text(encoding="utf-8").replace("# A", "# B", 1), encoding="utf-8")
        self.assertEqual(sorted(self.opened()), ["WP-03"])

    def test_ac_004_a_base_that_is_no_ancestor_or_is_gone_is_not_used(self):
        self.repo.run("baseline")
        self.work()
        path = self.repo.dir / ".claude/state/run-base.json"
        for commit in ("0" * 40, "not a commit", None):
            with self.subTest(commit=commit):
                path.write_text(json.dumps({"commit": commit, "title": "# A"}), encoding="utf-8")
                self.assertEqual(sorted(self.opened()), ["WP-03"])
        path.write_text("[not json", encoding="utf-8")
        self.assertEqual(sorted(self.opened()), ["WP-03"])
        other = subprocess.run(GIT + ["commit-tree", "HEAD^{tree}", "-m", "no parent"], cwd=self.repo.dir,
                               capture_output=True, text=True, check=True).stdout.strip()
        path.write_text(json.dumps({"commit": other, "title": "# A"}), encoding="utf-8")
        self.assertNotEqual(other, self.head())
        self.assertNotIn("WP-01", self.opened())

    def test_ac_004_a_merge_after_the_base_is_not_shown_as_the_packages_work(self):
        self.repo.run("baseline")
        main = subprocess.run(["git", "symbolic-ref", "--short", "HEAD"], cwd=self.repo.dir, capture_output=True,
                              text=True, check=True).stdout.strip()
        subprocess.run(["git", "checkout", "-q", "-b", "other"], cwd=self.repo.dir, check=True)
        self.repo.write("src/a.py", "a = 3  # another feature's change\n")
        self.commit("another feature")
        subprocess.run(["git", "checkout", "-q", main], cwd=self.repo.dir, check=True)
        subprocess.run(GIT + ["merge", "-q", "--no-ff", "-m", "merge other", "other"], cwd=self.repo.dir, check=True)
        self.repo.write("src/c.py", "c = 2  # not committed\n")
        diffs = self.opened()
        self.assertEqual(sorted(diffs), ["WP-03"], "the merged change is nobody's work of this run")
        self.assertEqual(json.loads(self.repo.run("open-stage", "review").stdout)["diffs_base"], "HEAD")

    def test_ac_001_an_unmerged_file_counts_once(self):
        path_forms.repo_files.cache_clear()
        listed = b"web/src/a.ts\0web/src/a.ts\0web/src/a.ts\0web/b.ts\0"
        done = mock.Mock(stdout=listed)
        with mock.patch.object(path_forms.subprocess, "run", side_effect=[mock.Mock(stdout=b""), done]):
            self.assertEqual(path_forms.repo_files(), ("web/src/a.ts", "web/b.ts"))
        path_forms.repo_files.cache_clear()

    def test_ac_004_a_new_baseline_moves_the_base(self):
        self.repo.run("baseline")
        self.repo.write("src/a.py", "a = 2  # committed work\n")
        self.commit("wave 1")
        self.repo.run("baseline")
        self.assertEqual(self.base()["commit"], self.head())
        self.assertEqual(self.opened(), {})

    def test_ac_004_no_commit_yet_leaves_no_base(self):
        repo = Repo(MANIFEST)
        self.addCleanup(repo.cleanup)
        (repo.dir / ".claude/state").mkdir(parents=True, exist_ok=True)
        (repo.dir / ".claude/state/run-base.json").write_text("{}", encoding="utf-8")
        repo.run("baseline")
        self.assertFalse((repo.dir / ".claude/state/run-base.json").exists())


@FLOW_REPO_ONLY  # they read this repository's release files
class ReleaseTests(unittest.TestCase):
    def test_ac_005_the_new_modules_are_installed(self):
        for name in ("path_forms", "run_base", "upgrade_notes_old"):
            self.assertIn(name, installer.INSTALL_BIN.split())

    def test_ac_005_the_notes_are_all_there(self):
        import upgrade_notes_old
        old = ["1.1.0", "1.1.4", "2.3.0", "2.4.0", "2.4.1", "2.5.0", "2.6.0", "2.6.1", "2.7.0", "2.7.1", "2.8.0",
               "2.8.1", "2.9.0", "2.10.0", "2.11.0"]
        self.assertEqual(list(upgrade_notes_old.OLD), old)
        keys = list(upgrade_notes.NOTES)
        self.assertEqual(keys[:len(old)], old)
        self.assertEqual(keys[-3:], ["2.2.0", "2.1.0", "2.0.0"])
        self.assertIn("2.45.1", keys)
        self.assertEqual(len(upgrade_notes.NOTES["1.1.4"]), 9)
        self.assertTrue(upgrade_notes.NOTES["1.1.0"][0].startswith("Agents answer with the launcher's JSON schema"))
        self.assertTrue(upgrade_notes.NOTES["2.11.0"][-1].endswith("."))
        text = (BIN / "upgrade_notes.py").read_text(encoding="utf-8")
        self.assertLessEqual(len(text.splitlines()), 700)
        self.assertIn("\nNOTES = {\n", text)
        long = [n for n, line in enumerate((BIN / "upgrade_notes_old.py").read_text(encoding="utf-8").splitlines(), 1)
                if len(line) > 120]
        self.assertEqual(long, [])

    def test_ac_005_the_notes_of_this_lot(self):
        notes = upgrade_notes.NOTES["2.46.0"]
        for issue in ("#347", "#348"):
            self.assertTrue(any(n.startswith("fix: ") and issue in n for n in notes), issue)
        plugin = json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))
        self.assertEqual(plugin["version"], "2.46.0")

    def test_ac_005_the_glossary_says_it(self):
        text = (ROOT / "docs/how-it-works.md").read_text(encoding="utf-8")
        diffs = next(x for x in text.splitlines() if x.startswith("- **Review diffs:**"))
        self.assertIn("the commit the run began from", diffs)
        self.assertIn("runs/review/index.json", diffs)
        acs = next(x for x in text.splitlines() if x.startswith("- **`acs`:**"))
        self.assertIn("relative to the folder the tool ran in", acs)


if __name__ == "__main__":
    unittest.main()

"""Acceptance tests of design 0078 (issue 249, lot 257): open-stage review writes one diff file per package, the
reviewers read those files and report what they read, both engines record it and the receipt shows what went unread.
AC-001 .. AC-004 of docs/architecture/0078-review-diffs.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_zl.py
"""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

BIN = Path(__file__).resolve().parent
ROOT = BIN.parents[1]
sys.path.insert(0, str(BIN))
import core  # noqa: E402
import receipt  # noqa: E402
import test_cycle_c  # noqa: E402
from test_agentic import MANIFEST, Repo  # noqa: E402

FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
INDEX = ".claude/state/runs/review/index.json"
SCENARIO = "the reviewers' diff reads are recorded"
GIT = ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid"]


class DiffTests(unittest.TestCase):
    def setUp(self):
        self.repo = Repo(MANIFEST)
        self.addCleanup(self.repo.cleanup)
        self.repo.write("src/a.py", "a = 1\n")
        self.repo.write("src/c.py", "c = 1\n")
        subprocess.run(["git", "add", "-A"], cwd=self.repo.dir, check=True)
        subprocess.run(GIT + ["commit", "-qm", "base"], cwd=self.repo.dir, check=True)

    def index(self):
        return json.loads((self.repo.dir / INDEX).read_text(encoding="utf-8"))

    def test_ac_001_one_diff_per_changed_package_new_files_included(self):
        self.repo.write("src/a.py", "a = 2  # changed\n")  # another size: git's racy stat check
        self.repo.write("src/b/x.py", "x = 1\n")
        self.assertEqual(self.repo.run("open-stage", "review").returncode, 0)
        entries = {e["wp"]: e for e in self.index()}
        self.assertEqual(sorted(entries), ["WP-01", "WP-02"])
        one = (self.repo.dir / entries["WP-01"]["path"]).read_text(encoding="utf-8")
        two = (self.repo.dir / entries["WP-02"]["path"]).read_text(encoding="utf-8")
        self.assertIn("src/a.py", one)
        self.assertIn("src/b/x.py", two)
        self.assertEqual(entries["WP-01"]["lines"], len(one.splitlines()))

    def test_ac_001_an_earlier_diff_is_not_kept(self):
        self.repo.write("src/a.py", "a = 2  # changed\n")  # another size: git's racy stat check
        self.repo.run("open-stage", "review")
        subprocess.run(["git", "checkout", "-q", "--", "src/a.py"], cwd=self.repo.dir, check=True)
        self.repo.write("src/c.py", "c = 2  # changed\n")  # another size: git's racy stat check
        self.repo.run("open-stage", "review")
        self.assertEqual([e["wp"] for e in self.index()], ["WP-03"])
        self.assertFalse((self.repo.dir / ".claude/state/runs/review/WP-01.diff").exists())


class ReceiptTests(unittest.TestCase):
    def setUp(self):
        self.state = Path(tempfile.mkdtemp(prefix="review-diffs-"))
        self.addCleanup(shutil.rmtree, self.state, True)
        patcher = mock.patch.object(receipt, "STATE", self.state)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_ac_002_the_unread_diffs_per_axis(self):
        (self.state / "runs/review").mkdir(parents=True)
        one, two = ".claude/state/runs/review/WP-01.diff", ".claude/state/runs/review/WP-02.diff"
        (self.state / "runs/review/index.json").write_text(json.dumps(
            [{"wp": "WP-01", "path": one, "lines": 3}, {"wp": "WP-02", "path": two, "lines": 4}]), encoding="utf-8")
        result = {"review": {"diffs_read": {"spec": [one], "standards": [one, two]}}}
        self.assertEqual(receipt.build_receipt(result)["risks"]["review_unread"], {"spec": [two]})

    def test_ac_002_no_index_or_no_review_is_empty(self):
        self.assertEqual(receipt.build_receipt({})["risks"]["review_unread"], {})
        self.assertEqual(receipt.build_receipt({"review": "x"})["risks"]["review_unread"], {})

    def test_ac_002_a_scoped_re_review_is_not_read_as_unread(self):
        (self.state / "runs/review").mkdir(parents=True)
        (self.state / "runs/review/index.json").write_text(json.dumps([{"wp": "WP-01", "path": "a", "lines": 1}]),
                                                           encoding="utf-8")
        result = {"review": {"scoped": True, "callers": 0}}  # a re-review's record, without diffs_read
        self.assertEqual(receipt.build_receipt(result)["risks"]["review_unread"], {})


class EnginesTests(unittest.TestCase):
    agree = test_cycle_c.EngineTests.agree

    def test_ac_003_both_engines_record_what_the_reviewers_read(self):
        s = self.agree(SCENARIO)
        self.assertEqual(s["review_diffs_read"], {"spec": ["a.diff"], "standards": []})
        if test_cycle_c.EngineTests.native_dump is not None:
            self.assertEqual(test_cycle_c.EngineTests.native_dump[SCENARIO]["review_diffs_read"],
                             s["review_diffs_read"])

    def test_ac_003_the_reviewers_are_told_to_read_the_files(self):
        for name in ("reviewer", "standards-reviewer"):
            step = [x for x in (ROOT / f".claude/agents/{name}.md").read_text(encoding="utf-8").splitlines()
                    if x.startswith("2.")]
            with self.subTest(agent=name):
                self.assertTrue(step and INDEX in step[0] and "diffs_read" in step[0], step)
        spec = json.loads((ROOT / ".claude/workflows/pipeline-spec.json").read_text(encoding="utf-8"))
        for name in ("reviewer", "standards-reviewer"):
            schema = spec["schemas"][name]
            self.assertIn("diffs_read", schema["properties"])
            self.assertNotIn("diffs_read", schema["required"])


@FLOW_REPO_ONLY  # it reads this repository's docs and release notes
class DocsTests(unittest.TestCase):
    def test_ac_004_docs_and_note(self):
        self.assertIn("runs/review/index.json", (ROOT / "docs/how-it-works.md").read_text(encoding="utf-8"))
        import upgrade
        notes = " ".join(upgrade.NOTES["2.28.0"])
        self.assertTrue(all(n in notes for n in ("249", "239", "240", "241", "242", "252", "255", "256")), notes)


if __name__ == "__main__":
    unittest.main()

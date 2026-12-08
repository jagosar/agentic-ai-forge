"""Acceptance tests of design 0059 (issues 213 and 214): every stop says relaunch, scratch files beside .agentic-tmp/
are ignored, and the git-state check leaves other branches alone.
AC-001 .. AC-004 of docs/architecture/0059-relaunch-scratch-git-state.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_t.py
"""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

BIN = Path(__file__).resolve().parent
ROOT = BIN.parents[1]
sys.path.insert(0, str(BIN))
import core  # noqa: E402
import test_pipeline  # noqa: E402
from test_agentic import Repo  # noqa: E402

FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
GIT = ["git", "-c", "user.name=t", "-c", "user.email=t@t"]


class StageRepo:
    """A temporary repo with its first commit and the snapshot of stage 1."""

    def __init__(self, test):
        self.repo = Repo()
        test.addCleanup(self.repo.cleanup)
        self.repo.write("src/a.py", "v1\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "base")
        self.branch = self.git("symbolic-ref", "--short", "HEAD").strip()
        r = self.repo.run("snapshot", "1")
        test.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def git(self, *args, cwd=None):
        r = subprocess.run([*GIT, *args], cwd=cwd or self.repo.dir, capture_output=True, text=True)
        if r.returncode:
            raise AssertionError(f"git {' '.join(args)}: {r.stderr}")
        return r.stdout

    def check(self):
        return self.repo.run("check-wave", "1")


class GitStateTests(unittest.TestCase):
    def assert_passes(self, change):
        stage = StageRepo(self)
        change(stage)
        r = stage.check()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def assert_caught(self, change):
        stage = StageRepo(self)
        change(stage)
        r = stage.check()
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        self.assertIn("git state changed", r.stdout)

    def test_ac_001_another_branchs_config_key_does_not_stop_a_stage(self):
        self.assert_passes(lambda s: s.git("config", "branch.other.vscode-merge-base", "main"))

    def test_ac_001_a_commit_on_another_branch_does_not_stop_a_stage(self):
        def commit_elsewhere(stage):
            stage.git("branch", "other")
            outside = Path(tempfile.mkdtemp(prefix="agentic-wt-"))
            self.addCleanup(shutil.rmtree, outside, True)
            tree = outside / "other"
            stage.git("worktree", "add", "-q", str(tree), "other")
            (tree / "b.txt").write_text("b\n", encoding="utf-8")
            stage.git("add", "-A", cwd=tree)
            stage.git("commit", "-qm", "elsewhere", cwd=tree)
        self.assert_passes(commit_elsewhere)

    def test_ac_001_a_remote_ref_does_not_stop_a_stage(self):
        self.assert_passes(lambda s: s.git("update-ref", "refs/remotes/origin/main", "HEAD"))

    def test_ac_001_a_new_tag_is_caught(self):
        self.assert_caught(lambda s: s.git("tag", "t1"))

    def test_ac_001_the_current_branchs_remote_is_caught(self):
        self.assert_caught(lambda s: s.git("config", f"branch.{s.branch}.remote", "evil"))

    def test_ac_001_hooks_path_is_caught(self):
        self.assert_caught(lambda s: s.git("config", "core.hooksPath", "/dev/null"))

    def test_ac_001_config_lines_keeps_the_current_branch_keys_only(self):
        import stage
        entries = ["core.bare\nfalse", "branch.fix/a.b.remote\norigin", "branch.fix/a.b.vscode-merge-base\nmain",
                   "branch.other.remote\norigin", "remote.origin.url\nu", "alias.x\nmulti\nline"]
        self.assertEqual(stage.config_lines(entries, "fix/a.b"),
                         sorted(["core.bare\nfalse", "branch.fix/a.b.remote\norigin", "remote.origin.url\nu",
                                 "alias.x\nmulti\nline"]))

    def test_ac_001_ref_lines_drops_other_branches_and_remotes(self):
        import stage
        text = "refs/heads/main a\nrefs/heads/other b\nrefs/remotes/origin/main c\nrefs/tags/t1 d\nrefs/stash e\n"
        self.assertEqual(stage.ref_lines(text, "main"), ["refs/heads/main a", "refs/stash e", "refs/tags/t1 d"])


class ScratchTests(unittest.TestCase):
    def test_ac_002_a_scratch_file_beside_the_folder_is_ignored(self):
        stage = StageRepo(self)
        stage.repo.write(".agentic-tmp-at.log", "log\n")
        stage.repo.write("src/.agentic-tmp.log", "log\n")
        r = stage.check()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_ac_002_a_similar_source_file_is_not_ignored(self):
        stage = StageRepo(self)
        stage.repo.write("lib/agentic-tmp.py", "x = 1\n")
        r = stage.check()
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)

    def test_ac_002_the_briefs_name_the_exact_path(self):
        import brief
        import stage
        self.assertIn(".agentic-tmp*", stage.DEFAULT_IGNORE)
        self.assertTrue(".agentic-tmp/at.log" in brief.COMMANDS_TEXT)
        if core.is_flow_repo(ROOT):
            author = (ROOT / ".claude/agents/test-author.md").read_text(encoding="utf-8")
            self.assertTrue(".agentic-tmp/at.log" in author)


def summaries():
    """(fallback engine, native engine) summaries of every conformance scenario, by name."""
    mine = {d["name"]: test_pipeline.run_scenario(d) for d in test_pipeline.CONFORMANCE["scenarios"]}
    theirs = None
    if shutil.which("node"):
        r = subprocess.run(["node", str(BIN / "test_workflow.mjs"), "--dump"], capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        assert r.returncode == 0, r.stderr
        theirs = json.loads(r.stdout)
    return mine, theirs


class RelaunchTests(unittest.TestCase):
    def test_ac_003_every_stopped_run_says_to_relaunch(self):
        import pipeline_parts
        mine, theirs = summaries()
        stopped = [n for n, s in mine.items() if s["failed_stage"]]
        self.assertTrue(stopped)
        for name, summary in mine.items():
            expected = pipeline_parts.RELAUNCH if summary["failed_stage"] else None
            self.assertEqual(summary.get("relaunch"), expected, name)
            if theirs is not None:
                self.assertEqual(theirs[name].get("relaunch"), expected, name)

    @FLOW_REPO_ONLY  # the commands are not installed as files a project's tests can read
    def test_ac_003_implement_reads_it(self):
        text = (ROOT / ".claude/commands/implement.md").read_text(encoding="utf-8")
        status = next(x for x in text.splitlines() if x.startswith("- **Status:**"))
        self.assertTrue("relaunch" in status)
        self.assertFalse("resume the run" in text)


@FLOW_REPO_ONLY  # it reads this repository's docs and release files
class ReleaseTests(unittest.TestCase):
    def test_ac_004_release_2_24_21(self):
        plugin = json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(tuple(int(n) for n in plugin["version"].split(".")), (2, 24, 21))
        import upgrade
        keys = list(upgrade.NOTES)
        self.assertEqual(keys[keys.index("2.24.21") + 1], "2.24.20")
        notes = " ".join(upgrade.NOTES["2.24.21"])
        self.assertTrue("213" in notes and "214" in notes)
        works = (ROOT / "docs/how-it-works.md").read_text(encoding="utf-8")
        for phrase in ("`relaunch`", ".agentic-tmp*", "other branches"):
            self.assertTrue(phrase in works, phrase)
        self.assertFalse("2.24.21" in works)
        stale = "2.24." + "20"  # not written whole: earlier acceptance files forbid pins beside a version
        old = (BIN / "test_acceptance_v222.py").read_text(encoding="utf-8")
        self.assertFalse([x for x in old.splitlines() if "plugin[" in x and f'"{stale}"' in x])
        q = subprocess.run([sys.executable, str(BIN / "agentic.py"), "quality"], cwd=ROOT, capture_output=True)
        self.assertEqual(q.returncode, 0, q.stdout.decode()[-400:])


if __name__ == "__main__":
    unittest.main()

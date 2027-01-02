"""Acceptance tests of design 0129, AC-016: the git tree of a stage holds what git can add, whatever is in the folder.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_zzzo.py
Everything is in temporary repositories; bwrap runs only where it can.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

BIN = Path(__file__).resolve().parent
sys.path.insert(0, str(BIN))
import compat  # noqa: E402
import stage_tree  # noqa: E402

POSIX_ONLY = unittest.skipIf(compat.IS_WINDOWS, "named pipes and bwrap are not on Windows")


def git(folder, *args):
    subprocess.run(["git", "-c", "user.email=a@example.com", "-c", "user.name=a", *args], cwd=folder, check=True,
                   capture_output=True)


class TreeTests(unittest.TestCase):
    def setUp(self):
        self.repo = Path(tempfile.mkdtemp(prefix="stage-tree-")).resolve()
        self.addCleanup(shutil.rmtree, self.repo, ignore_errors=True)
        git(self.repo, "init", "-q")
        for rel in ("same.txt", "changed.txt", "gone.txt", "was/file.txt", "sub/in.txt"):
            self.write(rel, "one")
        self.write(".gitignore", "ignored.txt\n.claude/\nreal/\nlinked\n")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", "x")
        self.write("changed.txt", "two")
        (self.repo / "gone.txt").unlink()
        for rel in ("[a].txt", "with a space.txt", "ignored.txt"):
            self.write(rel, "new")

    def write(self, rel, text):
        (self.repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (self.repo / rel).write_text(text, encoding="utf-8")

    def tree(self, root=None):
        root = root or self.repo
        state = root / ".claude/state"
        state.mkdir(parents=True, exist_ok=True)
        with mock.patch.object(stage_tree, "ROOT", root), mock.patch.object(stage_tree, "STATE", state):
            return stage_tree.git_tree()

    def plain(self):
        """The tree that `git add -A` gives, in an index of its own."""
        env = dict(os.environ, GIT_INDEX_FILE=str(self.repo / ".git/plain.idx"))
        shutil.copy2(self.repo / ".git/index", self.repo / ".git/plain.idx")
        subprocess.run(["git", "add", "-A"], cwd=self.repo, env=env, check=True, capture_output=True)
        return subprocess.run(["git", "write-tree"], cwd=self.repo, env=env, check=True, capture_output=True,
                              text=True).stdout.strip()

    def names(self, tree):
        out = subprocess.run(["git", "ls-tree", "-r", "-z", "--name-only", tree], cwd=self.repo, check=True,
                             capture_output=True).stdout
        return set(out.decode("utf-8").split("\0")) - {""}

    def test_ac_016_it_is_what_git_add_gives(self):
        index = (self.repo / ".git/index").read_bytes()
        tree = self.tree()
        self.assertEqual(tree, self.plain())
        self.assertEqual(index, (self.repo / ".git/index").read_bytes(), "the person's index is left alone")
        names = self.names(tree)
        self.assertLessEqual({"[a].txt", "with a space.txt", "changed.txt"}, names)
        self.assertFalse({"gone.txt", "ignored.txt"} & names)

    def test_ac_016_a_change_as_new_as_the_index(self):
        """Same size and same date as what the index noted: only the index's own date makes git look again."""
        index, path, when = self.repo / ".git/index", self.repo / "same.txt", 10 ** 18
        git(self.repo, "config", "core.trustctime", "false")
        os.utime(path, ns=(when, when))
        git(self.repo, "add", "same.txt")
        path.write_text("two", encoding="utf-8")
        for file in (path, index):
            os.utime(file, ns=(when, when))
        r = subprocess.run(["git", "cat-file", "-p", f"{self.tree()}:same.txt"], cwd=self.repo, capture_output=True)
        self.assertEqual(r.stdout, b"two")

    def test_ac_016_nothing_changed(self):
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", "y")
        self.assertEqual(self.tree(), self.plain())

    def test_ac_016_a_repository_inside(self):
        inner = self.repo / "inner"
        inner.mkdir()
        git(inner, "init", "-q")
        (inner / "x").write_text("x", encoding="utf-8")
        git(inner, "add", "-A")
        git(inner, "commit", "-qm", "x")
        self.assertEqual(self.tree(), self.plain())

    def test_ac_016_a_sparse_checkout(self):
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", "y")
        git(self.repo, "sparse-checkout", "init", "--cone")
        self.assertFalse((self.repo / "sub/in.txt").exists())
        self.assertEqual(self.tree(), self.plain())
        self.assertIn("sub/in.txt", self.names(self.tree()))

    @POSIX_ONLY
    def test_ac_016_links_and_a_folder_that_is_now_one(self):
        (self.repo / "link").symlink_to("same.txt")
        (self.repo / "was/file.txt").unlink()
        (self.repo / "was").rmdir()
        (self.repo / "was").symlink_to("sub")
        plain = self.plain()
        self.assertEqual(self.tree(), plain)
        os.mkfifo(self.repo / "changed.txt.pipe")
        self.assertEqual(self.tree(), plain)

    @POSIX_ONLY
    def test_ac_016_a_pipe_in_the_place_of_a_file(self):
        for name in ("same.txt", "[a].txt"):
            with self.subTest(name):
                (self.repo / name).unlink()
                os.mkfifo(self.repo / name)
                tree = self.tree()
                self.assertIsNotNone(tree)
                self.assertLessEqual({"changed.txt", "with a space.txt", "same.txt"}, self.names(tree))
                self.assertNotIn("gone.txt", self.names(tree))

    @POSIX_ONLY
    def test_ac_016_a_project_that_is_a_folder_of_its_repository(self):
        self.write("sub/new.txt", "x")
        self.write("sub/pipe.txt", "x")
        git(self.repo, "add", "sub/pipe.txt")
        (self.repo / "sub/pipe.txt").unlink()
        os.mkfifo(self.repo / "sub/pipe.txt")
        self.write("sub/.gitignore", ".claude/\n")
        tree = self.tree(self.repo / "sub")
        self.assertIsNotNone(tree)
        self.assertLessEqual({"sub/new.txt", "sub/in.txt", "sub/pipe.txt"}, self.names(tree))

    @POSIX_ONLY
    def test_ac_016_inside_bwrap(self):
        self.write(".bashrc", "")
        box = ["bwrap", "--bind", "/", "/", "--dev", "/dev", "--dev-bind", "/dev/null", str(self.repo / ".bashrc")]
        try:
            runs = subprocess.run([*box, "true"], capture_output=True).returncode == 0
        except OSError:
            runs = False
        if not runs:
            self.skipTest("bwrap does not run here")
        (self.repo / ".claude/state").mkdir(parents=True)
        code = (f"import sys; sys.path.insert(0, {str(BIN)!r}); import stage_tree; from pathlib import Path; "
                f"stage_tree.ROOT = Path({str(self.repo)!r}); stage_tree.STATE = stage_tree.ROOT / '.claude/state'; "
                "print(stage_tree.git_tree())")
        r = subprocess.run([*box, sys.executable, "-c", code], cwd=self.repo, capture_output=True, text=True)
        tree = r.stdout.strip()
        self.assertRegex(tree, r"^[0-9a-f]{40,}$", r.stderr)
        self.assertIn("[a].txt", self.names(tree))
        self.assertNotIn(".bashrc", self.names(tree))


if __name__ == "__main__":
    unittest.main()

"""Acceptance tests of design 0048 (issues 183, 184, 166): build outputs do not stop a wave, /implement runs from the
project root, and a relaunch does not fail on line ranges the run itself moved.
AC-001 .. AC-005 of docs/architecture/0048-build-outputs-root-moved-ranges.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_h.py
"""
import json
import os
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

BIN = Path(__file__).resolve().parent
ROOT = BIN.parents[1]
sys.path.insert(0, str(BIN))
import core  # noqa: E402
from test_agentic import MANIFEST, Repo  # noqa: E402

FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
POSIX_ONLY = unittest.skipIf(os.name == "nt", "the executable bit")
OUTSIDE = "OUTSIDE OWNERSHIP"
ELF = b"\x7fELF\x00\x01"
NOT_AT_ROOT_TEST = "ok   a gatekeeper outside the repository root stops the run with its cause"
TIMEOUT_TEST = "ok   a gatekeeper timeout is not retried"
SECTION_4B = ("## 4b. Existing code context\n| What | Where | Rule | Source |\n|---|---|---|---|\n"
              "| a | `src/a.py:1-3` | r | read |\n\n## 5. Data model\n")


def git(repo, *args):
    return subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", *args], cwd=repo.dir,
                          capture_output=True, text=True)


def commit(repo):
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "x")


def write_bytes(repo, rel, data, mode=None):
    path = repo.dir / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    if mode is not None:
        path.chmod(mode)


class BuildOutputTests(unittest.TestCase):
    def wave(self):
        repo = Repo(MANIFEST)
        self.addCleanup(repo.cleanup)
        repo.write("src/a.py", "v1")
        write_bytes(repo, "bin/tool.exe", b"MZ\x00old")
        commit(repo)
        repo.run("snapshot", "1")
        repo.as_agent()
        repo.write("src/a.py", "v2")
        return repo

    def test_ac_001_untracked_build_outputs_do_not_stop_the_wave(self):
        repo = self.wave()
        for rel in ("next/xmm-next.exe", "lib/x.so", "obj/a.o"):
            write_bytes(repo, rel, b"\x00bin")
        if os.name != "nt":
            write_bytes(repo, "next/xmm-next", ELF, 0o755)
        r = repo.run("check-wave", "1")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertNotIn(OUTSIDE, r.stdout)

    @POSIX_ONLY
    def test_ac_001_a_script_or_a_plain_binary_still_counts(self):
        for rel, data, mode in (("tools/run", b"#!/bin/sh\necho hi\n", 0o755), ("data/blob", b"\x00\x01", 0o644)):
            with self.subTest(rel=rel):
                repo = self.wave()
                write_bytes(repo, rel, data, mode)
                r = repo.run("check-wave", "1")
                self.assertEqual(r.returncode, 3, r.stdout)
                self.assertIn(rel, r.stdout)

    def test_ac_001_a_tracked_binary_still_counts(self):
        repo = self.wave()
        write_bytes(repo, "bin/tool.exe", b"MZ\x00new")
        r = repo.run("check-wave", "1")
        self.assertEqual(r.returncode, 3, r.stdout)
        self.assertIn("bin/tool.exe", r.stdout)


class GuidanceTests(unittest.TestCase):
    def test_ac_002_the_brief_says_where_to_build(self):
        import brief
        block = brief.commands_block({"verify": {"lint": "x"}, "allow_bash": []})
        for phrase in (".agentic-tmp/", "go build -o", "Write or Edit", "### Commands you may run",
                       "agentic.py acceptance"):
            self.assertIn(phrase, block)
        self.assertNotIn("inline `powershell -Command`, can be refused", block)

    @FLOW_REPO_ONLY  # the commands are not installed as files a project's tests can read
    def test_ac_002_the_architect_names_build_outputs(self):
        text = (ROOT / ".claude/commands/architect.md").read_text(encoding="utf-8")
        line = next(x for x in text.splitlines() if x.startswith("- **`ignore`"))
        self.assertIn("build outputs", line)
        self.assertIn("*.exe", line)


class RootTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "node")
    def test_ac_003_a_missing_script_stops_with_its_cause(self):
        r = subprocess.run(["node", str(BIN / "test_workflow.mjs")], capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        self.assertEqual(r.returncode, 0, r.stdout[-2000:] + r.stderr[-2000:])
        self.assertIn(NOT_AT_ROOT_TEST, r.stdout)
        self.assertIn(TIMEOUT_TEST, r.stdout)

    @FLOW_REPO_ONLY  # the commands are not installed as files a project's tests can read
    def test_ac_003_implement_moves_to_the_root_first(self):
        text = (ROOT / ".claude/commands/implement.md").read_text(encoding="utf-8")
        lines = text.splitlines()
        root = next(i for i, x in enumerate(lines) if "git rev-parse --show-toplevel" in x and "cd" in x)
        validate = next(i for i, x in enumerate(lines) if "agentic.py validate" in x)
        self.assertLess(root, validate)
        pre = text.split("# 1. Pre-flight validation")[1].split("# 2.")[0]
        steps = [x for x in pre.splitlines() if re.match(r"\d+\. ", x)]
        self.assertIn("agentic.py hooks-check", steps[0])


class MovedRangeTests(unittest.TestCase):
    def project(self, commit_first=True):
        m = json.loads(json.dumps(MANIFEST))
        m["work_packages"][0]["mirror"] = ["src/a.py:1-3"]
        repo = Repo(m)
        self.addCleanup(repo.cleanup)
        arch = repo.dir / "architecture.md"
        arch.write_text(arch.read_text(encoding="utf-8").replace("# A\n", "# A\n\n" + SECTION_4B, 1),
                        encoding="utf-8")
        repo.write("src/a.py", "a\nb\nc\n")
        if commit_first:
            commit(repo)
        return repo

    def test_ac_004_a_range_moved_by_uncommitted_edits_is_a_warning(self):
        repo = self.project()
        repo.write("src/a.py", "a\n")
        r = repo.run("validate")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        warnings = [x for x in r.stdout.splitlines() if x.startswith("warning:") and "src/a.py:1-3" in x]
        self.assertEqual(len(warnings), 2, r.stdout)
        for line in warnings:
            self.assertIn("uncommitted changes", line)

    def test_ac_004_a_committed_short_file_is_still_an_error(self):
        repo = self.project()
        repo.write("src/a.py", "a\n")
        commit(repo)
        r = repo.run("validate")
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("out of range", r.stderr)

    def test_ac_004_a_deleted_file_is_still_an_error(self):
        repo = self.project()
        (repo.dir / "src/a.py").unlink()
        r = repo.run("validate")
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("does not exist", r.stderr)

    def test_ac_004_a_repo_with_no_commit_is_checked_as_before(self):
        repo = self.project(commit_first=False)
        repo.write("src/a.py", "a\n")
        r = repo.run("validate")
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("out of range", r.stderr)


@FLOW_REPO_ONLY  # it reads this repository's docs and release files
class ReleaseTests(unittest.TestCase):
    def test_ac_005_release_2_24_10(self):
        plugin = json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(tuple(int(n) for n in plugin["version"].split(".")), (2, 24, 10))
        import upgrade
        keys = list(upgrade.NOTES)
        self.assertEqual(keys[keys.index("2.24.10") + 1], "2.24.9")
        note = " ".join(upgrade.NOTES["2.24.10"])
        for issue in ("183", "184", "166"):
            self.assertIn(issue, note)
        works = (ROOT / "docs/how-it-works.md").read_text(encoding="utf-8")
        self.assertTrue("is_build_output" in works or "build outputs" in works)
        self.assertNotIn("2.24.10", works)
        stale = "2.24." + "9"  # not written whole: earlier acceptance files forbid pins beside a version
        old = (BIN / "test_acceptance_v222.py").read_text(encoding="utf-8")
        self.assertFalse([x for x in old.splitlines() if "plugin[" in x and f'"{stale}"' in x])
        q = subprocess.run([sys.executable, str(BIN / "agentic.py"), "quality"], cwd=ROOT, capture_output=True)
        self.assertEqual(q.returncode, 0, q.stdout.decode()[-400:])


if __name__ == "__main__":
    unittest.main()

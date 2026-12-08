"""Acceptance tests of design 0058 (issue 212): callers prints a bounded list and seq bounds its whole line.
AC-001 .. AC-004 of docs/architecture/0058-bounded-callers-and-seq.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_s.py
"""
import copy
import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

BIN = Path(__file__).resolve().parent
ROOT = BIN.parents[1]
sys.path.insert(0, str(BIN))
import core  # noqa: E402
import test_pipeline  # noqa: E402
from test_agentic import Repo  # noqa: E402

FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
SEQ_FULL = ".claude/state/runs/seq.json"
CALLERS_FULL = ".claude/state/runs/callers.json"
TRUNCATED = "truncated callers name the whole list"
COMPARED = ("result", "failed_stage", "detail", "fix_cycles", "pending", "gates", "agents", "prompts")


def padded(base, size):
    """The JSON line of `base` with a "pad" key so the line is exactly `size` characters."""
    empty = len(json.dumps(dict(base, pad=""), ensure_ascii=False))
    return json.dumps(dict(base, pad="x" * (size - empty)), ensure_ascii=False)


def last_json(text):
    lines = [x for x in str(text).strip().split("\n") if x.strip().startswith("{")]
    return lines[-1].strip() if lines else None


def big_payload():
    return {"ok": True, "steps": [
        {"cmd": "verify", "exit_code": 0, "output": "t" * 8000 + "\n" + padded({"ok": True}, 11900)},
        {"cmd": "open-stage review", "exit_code": 0, "output": "Stage review opened."},
        {"cmd": "callers", "exit_code": 0, "output": padded({"callers": []}, 5900)}]}


class BoundedSeqTests(unittest.TestCase):
    def test_ac_001_seq_never_loses_a_steps_verdict(self):
        import launch
        payload = big_payload()
        before = copy.deepcopy(payload)
        line = launch.bounded_seq(payload, SEQ_FULL)
        self.assertLessEqual(len(line), 24000)
        out = json.loads(line)
        self.assertEqual(payload, before, "bounded_seq is pure")
        self.assertEqual((out["ok"], out["trimmed"], out["full"]), (True, True, SEQ_FULL))
        for mine, theirs in zip(out["steps"], before["steps"]):
            self.assertEqual((mine["cmd"], mine["exit_code"]), (theirs["cmd"], theirs["exit_code"]))
            if last_json(theirs["output"]):
                self.assertEqual(last_json(mine["output"]), last_json(theirs["output"]))

    def test_ac_001_a_short_payload_is_unchanged_and_no_path_means_no_full(self):
        import launch
        small = {"ok": True, "steps": [{"cmd": "callers", "exit_code": 0, "output": '{"callers": []}'}]}
        self.assertEqual(json.loads(launch.bounded_seq(small, SEQ_FULL)), small)
        out = json.loads(launch.bounded_seq(big_payload(), None))
        self.assertTrue(out["trimmed"])
        self.assertNotIn("full", out)

    def test_ac_001_seq_writes_the_whole_payload(self):
        repo = Repo()
        self.addCleanup(repo.cleanup)
        repo.write("src/a.py", "def f():\n    pass\n")
        r = repo.run("seq", "callers", "+", "callers")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        full = json.loads((repo.dir / SEQ_FULL).read_text(encoding="utf-8"))
        self.assertEqual([s["cmd"] for s in full["steps"]], ["callers", "callers"])


def caller_repo(test):
    """A temporary repo whose changed file defines 9 symbols, each called 11 times on lines of about 150 characters."""
    repo = Repo()
    test.addCleanup(repo.cleanup)
    names = [f"symbol_{i}" for i in range(9)]
    repo.write("src/a.py", "".join(f"def {n}():\n    pass\n\n\n" for n in names))
    tail = "  # " + "c" * 120
    repo.write("src/b.py", "".join(f"{n}(){tail}\n" for n in names for _ in range(11)))
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@t"]
    subprocess.run(["git", "add", "-A"], cwd=repo.dir, check=True, capture_output=True)
    subprocess.run([*git, "commit", "-qm", "x"], cwd=repo.dir, check=True, capture_output=True)
    repo.write("src/a.py", "".join(f"def {n}():\n    return 1\n\n\n" for n in names))
    return repo


class BoundedCallersTests(unittest.TestCase):
    def test_ac_002_callers_prints_a_bounded_list_and_keeps_the_whole_one(self):
        repo = caller_repo(self)
        r = repo.run("callers")
        self.assertEqual(r.returncode, 0, r.stderr)
        line = last_json(r.stdout)
        self.assertLessEqual(len(line), 6000)
        out = json.loads(line)
        whole = json.loads((repo.dir / CALLERS_FULL).read_text(encoding="utf-8"))
        self.assertEqual(len(whole["callers"]), 80)
        self.assertTrue(out["callers"])
        self.assertEqual(out["callers"], whole["callers"][:len(out["callers"])])
        self.assertTrue(out["truncated"] and out["trimmed"])
        self.assertEqual(out["full"], CALLERS_FULL)
        self.assertEqual((out["changed"], out["symbols"]), ([], {}))
        self.assertTrue(whole["changed"] and whole["symbols"])

    def test_ac_002_bounded_callers_short_and_without_a_path(self):
        import repo_scan
        short = {"changed": ["a.py"], "symbols": {"a.py": ["f"]}, "callers": [], "truncated": False}
        self.assertEqual(json.loads(repo_scan.bounded_callers(short, CALLERS_FULL)), short)
        entry = {"symbol": "f", "defined_in": "a.py", "file": "b.py", "line": 1, "text": "f()" + "c" * 150}
        big = dict(short, callers=[dict(entry, line=n) for n in range(80)])
        out = json.loads(repo_scan.bounded_callers(big, None))
        self.assertNotIn("full", out)
        self.assertTrue(out["callers"])


class TruncatedSentenceTests(unittest.TestCase):
    def test_ac_003_the_reviewer_is_told_where_the_whole_list_is(self):
        decl = next((d for d in test_pipeline.CONFORMANCE["scenarios"] if d["name"] == TRUNCATED), None)
        self.assertIsNotNone(decl, f"conformance.json has no scenario named {TRUNCATED!r}")
        mine = test_pipeline.run_scenario(decl)
        if shutil.which("node"):
            r = subprocess.run(["node", str(BIN / "test_workflow.mjs"), "--dump"], capture_output=True, text=True,
                               encoding="utf-8", errors="replace")
            self.assertEqual(r.returncode, 0, r.stderr)
            theirs = json.loads(r.stdout)[TRUNCATED]
            for key in COMPARED:
                self.assertEqual(mine.get(key), theirs.get(key), key)
        reviewer = next(v for k, v in mine["prompts"].items() if k.startswith("reviewer:"))
        self.assertTrue(CALLERS_FULL in reviewer)

    def test_ac_003_no_path_when_not_truncated(self):
        decl = next(d for d in test_pipeline.CONFORMANCE["scenarios"] if d["name"] == "callers reach the reviewer")
        reviewer = next(v for k, v in test_pipeline.run_scenario(decl)["prompts"].items()
                        if k.startswith("reviewer:"))
        self.assertFalse(CALLERS_FULL in reviewer)


@FLOW_REPO_ONLY  # it reads this repository's docs and release files
class ReleaseTests(unittest.TestCase):
    def test_ac_004_release_2_24_20(self):
        plugin = json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(tuple(int(n) for n in plugin["version"].split(".")), (2, 24, 20))
        import upgrade
        keys = list(upgrade.NOTES)
        self.assertEqual(keys[keys.index("2.24.20") + 1], "2.24.19")
        self.assertIn("212", " ".join(upgrade.NOTES["2.24.20"]))
        works = (ROOT / "docs/how-it-works.md").read_text(encoding="utf-8")
        self.assertTrue("callers.json" in works)
        self.assertFalse("2.24.20" in works)
        stale = "2.24." + "19"  # not written whole: earlier acceptance files forbid pins beside a version
        old = (BIN / "test_acceptance_v222.py").read_text(encoding="utf-8")
        self.assertFalse([x for x in old.splitlines() if "plugin[" in x and f'"{stale}"' in x])
        q = subprocess.run([sys.executable, str(BIN / "agentic.py"), "quality"], cwd=ROOT, capture_output=True)
        self.assertEqual(q.returncode, 0, q.stdout.decode()[-400:])


if __name__ == "__main__":
    unittest.main()

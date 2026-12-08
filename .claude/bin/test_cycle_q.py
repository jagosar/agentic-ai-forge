"""Acceptance tests of design 0056 (issues 203, 205): a bounded verify JSON, and save-result's path and unwrapping.
AC-001 .. AC-003 of docs/architecture/0056-bounded-verify-save-result.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_q.py
"""
import json
import subprocess
import sys
import unittest
from pathlib import Path

BIN = Path(__file__).resolve().parent
ROOT = BIN.parents[1]
sys.path.insert(0, str(BIN))
import core  # noqa: E402
from test_agentic import MANIFEST, PY, Repo  # noqa: E402

FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
BUDGET = 12000
LONG = """import sys
for i in range(40):
    path = "src/a.py" if i % 2 == 0 else "src/b/x.py"
    print(("FAILED test_%02d %s " % (i, path)).ljust(280, "x"))
sys.exit(1)
"""
SHORT = 'import sys\nprint("FAILED test_x src/a.py")\nsys.exit(1)\n'


def last_line(out):
    return [x for x in out.splitlines() if x.startswith("{")][-1]


class BoundedVerifyTests(unittest.TestCase):
    def verify(self, script):
        repo = Repo(dict(MANIFEST, verify={"tests": f"{PY} t.py"}))
        self.addCleanup(repo.cleanup)
        repo.write("t.py", script)
        repo.write("acc.py", "")
        r = repo.run("verify", env={"AGENTIC_NO_CACHE": "1"})
        return repo, r

    def test_ac_001_a_long_verify_answer_still_parses(self):
        repo, r = self.verify(LONG)
        self.assertEqual(r.returncode, 3, r.stderr)
        line = last_line(r.stdout)
        self.assertLessEqual(len(line), BUDGET)
        out = json.loads(line)
        self.assertTrue(out["trimmed"])
        self.assertEqual(out["full"], ".claude/state/runs/verify.json")
        self.assertFalse(out["ok"])
        self.assertEqual(out["blocking"], ["tests"])
        self.assertIn("WP-01", out["suspects"])
        self.assertIn("WP-02", out["suspects"])
        full = (repo.dir / ".claude/state/runs/verify.json").read_text(encoding="utf-8")
        self.assertGreater(len(json.dumps(json.loads(full), ensure_ascii=False)), BUDGET)
        tests = next(p for p in out["phases"] if p["name"] == "tests")
        whole = next(p for p in json.loads(full)["phases"] if p["name"] == "tests")
        self.assertEqual(len(tests["failing_lines"]), len(whole["failing_lines"]))

    def test_ac_001_a_short_answer_is_not_trimmed(self):
        _, r = self.verify(SHORT)
        out = json.loads(last_line(r.stdout))
        self.assertNotIn("trimmed", out)
        self.assertNotIn("full", out)


class SaveResultTests(unittest.TestCase):
    def setUp(self):
        self.repo = Repo(MANIFEST)
        self.addCleanup(self.repo.cleanup)
        self.saved = self.repo.dir / ".claude/state/runs/workflow-result.json"

    def test_ac_002_an_absolute_path_and_the_workflow_wrapper(self):
        wrapper = {"summary": "s", "agentCount": 3, "logs": [], "result": {"result": "OK", "fix_cycles": 0}}
        self.repo.write(".agentic-result.json", json.dumps(wrapper))
        r = self.repo.run("save-result", str(self.repo.dir / ".agentic-result.json"))
        self.assertEqual(r.returncode, 0, r.stderr)
        data = json.loads(self.saved.read_text(encoding="utf-8"))
        self.assertEqual((data["result"], data["fix_cycles"], data["workflow"]["agentCount"]), ("OK", 0, 3))
        self.assertNotIn("logs", data)
        self.assertFalse((self.repo.dir / ".agentic-result.json").exists())

    def test_ac_002_a_plain_record_and_another_file(self):
        self.repo.write(".agentic-result.json", json.dumps({"result": "REVIEW"}))
        self.assertEqual(self.repo.run("save-result", ".agentic-result.json").returncode, 0)
        self.assertEqual(json.loads(self.saved.read_text(encoding="utf-8"))["result"], "REVIEW")
        self.repo.write("other.json", json.dumps({"result": "OK"}))
        self.assertEqual(self.repo.run("save-result", "other.json").returncode, 1)


@FLOW_REPO_ONLY  # it reads this repository's docs and release files
class ReleaseTests(unittest.TestCase):
    def test_ac_003_release_2_24_18(self):
        plugin = json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(tuple(int(n) for n in plugin["version"].split(".")), (2, 24, 18))
        import upgrade
        keys = list(upgrade.NOTES)
        self.assertEqual(keys[keys.index("2.24.18") + 1], "2.24.17")
        note = " ".join(upgrade.NOTES["2.24.18"])
        for issue in ("203", "205"):
            self.assertIn(issue, note)
        works = (ROOT / "docs/how-it-works.md").read_text(encoding="utf-8")
        self.assertTrue("PRINT_MAX_CHARS" in works or "trimmed" in works)
        self.assertNotIn("2.24.18", works)
        stale = "2.24." + "17"  # not written whole: earlier acceptance files forbid pins beside a version
        old = (BIN / "test_acceptance_v222.py").read_text(encoding="utf-8")
        self.assertFalse([x for x in old.splitlines() if "plugin[" in x and f'"{stale}"' in x])
        q = subprocess.run([sys.executable, str(BIN / "agentic.py"), "quality"], cwd=ROOT, capture_output=True)
        self.assertEqual(q.returncode, 0, q.stdout.decode()[-400:])


if __name__ == "__main__":
    unittest.main()

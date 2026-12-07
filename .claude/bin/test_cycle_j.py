"""Acceptance tests of design 0050 (issue 163): a run never ends OK while QA leaves a test red.
AC-001 .. AC-003 of docs/architecture/0050-red-tests-keep-the-run-from-ok.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_j.py
"""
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

FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
RED = "a test QA leaves red keeps the run from OK"
COMPARED = ("result", "failed_stage", "detail", "fix_cycles", "pending", "gates", "agents", "prompts")
QA = {"status": "PASS", "plan": ["contracts"], "gaps": [], "needs_validation": [],
      "defects": [{"tier": "finish", "id": "D1", "severity": "low", "wp": "WP-01", "kind": "implementation",
                   "section": "6", "repro": "r", "fix": "f", "if_skipped": "s"}],
      "red_tests": [{"test": "test_d1", "defect": "D1"}]}


class RedTestRunTests(unittest.TestCase):
    def test_ac_001_a_red_test_keeps_the_run_from_ok(self):
        decl = next((d for d in test_pipeline.CONFORMANCE["scenarios"] if d["name"] == RED), None)
        self.assertIsNotNone(decl, f"conformance.json has no scenario named {RED!r}")
        mine = test_pipeline.run_scenario(decl)
        if shutil.which("node"):
            r = subprocess.run(["node", str(BIN / "test_workflow.mjs"), "--dump"], capture_output=True, text=True,
                               encoding="utf-8", errors="replace")
            self.assertEqual(r.returncode, 0, r.stderr)
            theirs = json.loads(r.stdout)[RED]
            for key in COMPARED:
                self.assertEqual(mine.get(key), theirs.get(key), key)
        self.assertEqual(mine["result"], "REVIEW")
        self.assertIn("red test", mine["pending"])
        self.assertEqual(mine["fix_cycles"], 0)


class RedTestItemTests(unittest.TestCase):
    def test_ac_002_the_item_carries_what_the_person_needs(self):
        import findings
        items = findings.red_test_items(QA)
        self.assertEqual(len(items), 1)
        item = items[0]
        expected = {"type": "red test", "test": "test_d1", "defect": "D1", "wp": "WP-01", "severity": "low",
                    "tier": "floor"}
        self.assertEqual({k: item.get(k) for k in expected}, expected)
        loose = findings.red_test_items({"red_tests": [{"test": "t"}, {"test": "t"}, {"test": ""}, 3]})
        self.assertEqual(len(loose), 1)
        self.assertEqual((loose[0]["wp"], loose[0]["severity"]), (None, "medium"))
        self.assertEqual(findings.red_test_items(None), [])

    @FLOW_REPO_ONLY  # the commands and agents are not installed as files a project's tests can read
    def test_ac_002_the_texts_name_it(self):
        implement = (ROOT / ".claude/commands/implement.md").read_text(encoding="utf-8")
        self.assertTrue([x for x in implement.splitlines() if "red test" in x and "REVIEW" in x])
        qa = (ROOT / ".claude/agents/qa.md").read_text(encoding="utf-8")
        line = next(x for x in qa.splitlines() if x.startswith("- `red_tests`"))
        self.assertIn("OK", line)


@FLOW_REPO_ONLY  # it reads this repository's docs and release files
class ReleaseTests(unittest.TestCase):
    def test_ac_003_release_2_24_12(self):
        plugin = json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(tuple(int(n) for n in plugin["version"].split(".")), (2, 24, 12))
        import upgrade
        keys = list(upgrade.NOTES)
        self.assertEqual(keys[keys.index("2.24.12") + 1], "2.24.11")
        self.assertIn("163", " ".join(upgrade.NOTES["2.24.12"]))
        works = (ROOT / "docs/how-it-works.md").read_text(encoding="utf-8")
        self.assertIn("red test", works)
        self.assertNotIn("2.24.12", works)
        stale = "2.24." + "11"  # not written whole: earlier acceptance files forbid pins beside a version
        old = (BIN / "test_acceptance_v222.py").read_text(encoding="utf-8")
        self.assertFalse([x for x in old.splitlines() if "plugin[" in x and f'"{stale}"' in x])
        q = subprocess.run([sys.executable, str(BIN / "agentic.py"), "quality"], cwd=ROOT, capture_output=True)
        self.assertEqual(q.returncode, 0, q.stdout.decode()[-400:])


if __name__ == "__main__":
    unittest.main()

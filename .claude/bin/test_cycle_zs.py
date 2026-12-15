"""Acceptance tests of design 0085 (issue 267, lot 270): save-result reads the Workflow task's output file itself, as
UTF-8, finds the run's result JSON in it and leaves the file in place, so no launcher step prints the raw output.
AC-001 .. AC-003 of docs/architecture/0085-save-result-from.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_zs.py
"""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

BIN = Path(__file__).resolve().parent
ROOT = BIN.parents[1]
sys.path.insert(0, str(BIN))
import core  # noqa: E402
from test_agentic import MANIFEST, Repo  # noqa: E402

FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
RESULT = {"summary": "done ✓", "agentCount": 7, "logs": ["│ wave 1 ✓"], "result": {"result": "OK", "detail": "│ ✓"}}
SAVED = ".claude/state/runs/workflow-result.json"


class FromTests(unittest.TestCase):
    def setUp(self):
        self.repo = Repo(MANIFEST)
        self.addCleanup(self.repo.cleanup)
        self.tmp = Path(tempfile.mkdtemp(prefix="task-output-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def save(self, text, env=None):
        path = self.tmp / "task.output"
        path.write_bytes(text.encode("utf-8"))
        return path, self.repo.run("save-result", "--from", str(path),
                                   env=dict({"PYTHONIOENCODING": "cp1252"}, **(env or {})))

    def test_ac_001_the_result_is_found_among_other_lines(self):
        text = ("Workflow finished │ 7 agents ✓\n" + json.dumps(RESULT, ensure_ascii=False, indent=2)
                + '\n{"result": "a log line, not the run"}\nbye ✓\n')
        path, r = self.save(text)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("Workflow finished", r.stdout + r.stderr)
        saved = json.loads((self.repo.dir / SAVED).read_text(encoding="utf-8"))
        self.assertEqual((saved["result"], saved["detail"]), ("OK", "│ ✓"))
        self.assertTrue(path.exists(), "the task's own file is left in place")

    def test_ac_001_a_pure_json_file_works_too(self):
        _, r = self.save(json.dumps(RESULT, ensure_ascii=False))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("result: OK", r.stdout)

    def test_ac_002_no_result_in_the_file_fails_with_a_reason(self):
        _, r = self.save("nothing here ✓\n{\"other\": 1}\n")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("no run result", r.stderr)
        self.assertFalse((self.repo.dir / SAVED).exists())

    def test_ac_002_from_and_a_file_together_are_refused(self):
        r = self.repo.run("save-result", ".agentic-result.json", "--from", "x")
        self.assertEqual(r.returncode, 1)


@FLOW_REPO_ONLY  # it reads this repository's prompts and release notes
class DocsTests(unittest.TestCase):
    def test_ac_003_the_launcher_uses_it(self):
        implement = (ROOT / ".claude/commands/implement.md").read_text(encoding="utf-8")
        self.assertIn("save-result --from", implement)
        import upgrade
        self.assertIn("267", " ".join(upgrade.NOTES["2.29.2"]))


if __name__ == "__main__":
    unittest.main()

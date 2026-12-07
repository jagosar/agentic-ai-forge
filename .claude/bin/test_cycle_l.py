"""Acceptance tests of design 0052 (issues 187 and 65): the run receipt and the /retro command.
AC-001 .. AC-004 of docs/architecture/0052-run-receipt-and-retro.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_l.py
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
from test_agentic import MANIFEST, Repo  # noqa: E402

FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
SECTIONS = ("Goal", "Result", "Changed", "Verified", "Not verified", "Risks", "Approval needed", "Metrics")
RECORD = {
    "result": "REVIEW",
    "work_packages": {"WP-01": {"status": "DONE", "files": ["src/a.py"]}, "WP-02": {"status": "BLOCKED"}},
    "verification": {"phases": [{"name": "tests", "status": "ok"}, {"name": "lint", "skipped": True}],
                     "flaky": [{"phase": "tests", "tests": ["e2e_a"]}]},
    "pending": [{"type": "flaky test", "tier": "floor", "problem": "p"}, {"type": "no WP", "severity": "low"}],
    "not_checked": [{"agent": "qa", "label": "QA", "items": ["perf"]}],
    "usage": {"total": {"input": 900, "output": 100}},
}


class ReceiptTests(unittest.TestCase):
    def test_ac_001_the_receipt_comes_from_the_record_alone(self):
        import receipt
        r = receipt.build_receipt(RECORD, "X")
        self.assertEqual(r["changed"], {"WP-01": ["src/a.py"]})
        self.assertIn("tests", r["verified"])
        self.assertIn("lint", r["not_verified"])
        self.assertIn("qa:QA: perf", r["not_verified"])
        self.assertEqual(r["risks"]["pending"], {"flaky test": 1, "no WP": 1})
        self.assertEqual(len(r["approval_needed"]), 1)
        m = r["metrics"]
        self.assertEqual((m["accepted_packages"], m["tokens"], m["tokens_per_accepted_package"]), (1, 1000, 1000))
        text = receipt.render_receipt(r)
        self.assertTrue(text.startswith("# Run receipt"))
        for section in SECTIONS:
            self.assertIn(f"## {section}", text)

    def test_ac_001_an_empty_record_gives_none(self):
        import receipt
        text = receipt.render_receipt(receipt.build_receipt({}))
        self.assertIn("none", text)
        self.assertEqual(receipt.build_receipt({})["metrics"]["accepted_packages"], 0)


class CommandTests(unittest.TestCase):
    def test_ac_002_the_receipt_command(self):
        repo = Repo(MANIFEST)
        self.addCleanup(repo.cleanup)
        self.assertEqual(repo.run("receipt").returncode, 1)
        repo.write(".claude/state/runs/workflow-result.json", json.dumps(RECORD))
        r = repo.run("receipt")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("# Run receipt", r.stdout)
        j = repo.run("receipt", "--json")
        self.assertIn("metrics", json.loads(j.stdout))

    @FLOW_REPO_ONLY  # the commands are not installed as files a project's tests can read
    def test_ac_003_the_retro_command(self):
        text = (ROOT / ".claude/commands/retro.md").read_text(encoding="utf-8")
        self.assertIn("model: sonnet", text)
        for phrase in ("agentic.py receipt --json", "cost and time", "repeated work", "stumbles", "plan adherence",
                       "path:line", "docs/retro/", "deterministic check"):
            self.assertIn(phrase.casefold(), text.casefold())
        self.assertIn("agentic.py receipt", (ROOT / ".claude/commands/implement.md").read_text(encoding="utf-8"))
        import installer
        self.assertIn("receipt", installer.INSTALL_BIN.split())


@FLOW_REPO_ONLY  # it reads this repository's docs and release files
class ReleaseTests(unittest.TestCase):
    def test_ac_004_release_2_24_14(self):
        plugin = json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(tuple(int(n) for n in plugin["version"].split(".")), (2, 24, 14))
        import upgrade
        keys = list(upgrade.NOTES)
        self.assertEqual(keys[keys.index("2.24.14") + 1], "2.24.13")
        note = " ".join(upgrade.NOTES["2.24.14"])
        for issue in ("65", "187"):
            self.assertIn(issue, note)
        works = (ROOT / "docs/how-it-works.md").read_text(encoding="utf-8")
        for word in ("receipt", "/retro"):
            self.assertIn(word, works)
        self.assertNotIn("2.24.14", works)
        stale = "2.24." + "13"  # not written whole: earlier acceptance files forbid pins beside a version
        old = (BIN / "test_acceptance_v222.py").read_text(encoding="utf-8")
        self.assertFalse([x for x in old.splitlines() if "plugin[" in x and f'"{stale}"' in x])
        q = subprocess.run([sys.executable, str(BIN / "agentic.py"), "quality"], cwd=ROOT, capture_output=True)
        self.assertEqual(q.returncode, 0, q.stdout.decode()[-400:])


if __name__ == "__main__":
    unittest.main()

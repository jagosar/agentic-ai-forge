"""Acceptance tests of design 0054 (issue 67): shortcut markers and a debt ledger.
AC-001 .. AC-003 of docs/architecture/0054-shortcut-markers-debt-ledger.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_n.py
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
WORD = "short" + "cut:"  # built from parts, so this file holds no marker of its own
GOOD = f"# {WORD} loads the whole file, stream it past 10 MB\n"
BAD = f"// {WORD} later\n"
REFUSED = "a shortcut marker without its limit and when to upgrade"


class LedgerTests(unittest.TestCase):
    def repo(self, files):
        repo = Repo(MANIFEST)
        self.addCleanup(repo.cleanup)
        for rel, text in files.items():
            repo.write(rel, text)
        subprocess.run(["git", "add", "-A"], cwd=repo.dir, check=True)
        return repo

    def test_ac_001_the_ledger_lists_and_reports(self):
        repo = self.repo({"src/a.py": GOOD, "src/b.js": BAD, "README.md": GOOD})
        r = repo.run("debt", "--json")
        self.assertEqual(r.returncode, 3, r.stderr)
        out = json.loads(r.stdout)
        self.assertEqual([(m["path"], m["line"], m["limit"]) for m in out["shortcuts"]],
                         [("src/a.py", 1, "loads the whole file")])
        self.assertEqual([(m["path"], m["line"]) for m in out["malformed"]], [("src/b.js", 1)])

    def test_ac_001_a_clean_ledger_exits_0(self):
        repo = self.repo({"src/a.py": GOOD})
        r = repo.run("debt")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("# Debt ledger", r.stdout)


class StageTests(unittest.TestCase):
    def test_ac_002_a_new_malformed_marker_is_refused(self):
        self.assertIn(REFUSED, core.shortcut_problems("src/a.py", "", f"# {WORD} later\n"))
        self.assertEqual(core.shortcut_problems("src/a.py", "", GOOD), [])
        self.assertEqual(core.shortcut_problems("src/a.py", "", f'x = "{WORD} x"\n'), [])


@FLOW_REPO_ONLY  # it reads this repository's docs and release files
class ReleaseTests(unittest.TestCase):
    def test_ac_003_release_2_24_16(self):
        plugin = json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(tuple(int(n) for n in plugin["version"].split(".")), (2, 24, 16))
        import upgrade
        keys = list(upgrade.NOTES)
        self.assertEqual(keys[keys.index("2.24.16") + 1], "2.24.15")
        self.assertIn("67", " ".join(upgrade.NOTES["2.24.16"]))
        self.assertIn("debt", (ROOT / "docs/how-it-works.md").read_text(encoding="utf-8"))
        self.assertIn(WORD, (ROOT / ".claude/agents/implementer.md").read_text(encoding="utf-8"))
        import installer
        self.assertIn("debt", installer.INSTALL_BIN.split())
        q = subprocess.run([sys.executable, str(BIN / "agentic.py"), "quality"], cwd=ROOT, capture_output=True)
        self.assertEqual(q.returncode, 0, q.stdout.decode()[-400:])


if __name__ == "__main__":
    unittest.main()

"""Acceptance tests of design 0053 (issues 62, 61, 63): reproduce first, scan for conflicts, design twice.
AC-001 .. AC-003 of docs/architecture/0053-reproduce-conflicts-design-twice.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_m.py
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
PHRASES = ("Reproduction:", "conflict scan", "designed twice")


class WarningTests(unittest.TestCase):
    def validate(self, head):
        repo = Repo(MANIFEST)
        self.addCleanup(repo.cleanup)
        arch = repo.dir / "architecture.md"
        arch.write_text(arch.read_text(encoding="utf-8").replace("# A\n", "# A\n" + head + "\n", 1), encoding="utf-8")
        r = repo.run("validate")
        self.assertEqual(r.returncode, 0, r.stderr)
        return [x for x in r.stdout.splitlines() if x.startswith("warning:")]

    def test_ac_001_validate_warns_on_the_three_shapes(self):
        warnings = " ".join(self.validate("Type: fix · Size: large"))
        for phrase in PHRASES:
            self.assertIn(phrase.casefold(), warnings.casefold())

    def test_ac_001_a_plan_with_all_three_gets_none(self):
        head = ("Type: fix · Size: large\n\nReproduction: `pytest -k x` fails with E\n\n"
                "Contract A was designed twice.\n\n## Annex A · Conflict scan\n")
        warnings = " ".join(self.validate(head)).casefold()
        for phrase in PHRASES:
            self.assertNotIn(phrase.casefold(), warnings)


class TextTests(unittest.TestCase):
    @FLOW_REPO_ONLY  # the commands are not installed as files a project's tests can read
    def test_ac_002_the_architect_is_told(self):
        text = (ROOT / ".claude/commands/architect.md").read_text(encoding="utf-8")
        for phrase in ("Reproduction:", "falsifiable", "Conflict scan", "designed twice"):
            self.assertIn(phrase, text)


@FLOW_REPO_ONLY  # it reads this repository's docs and release files
class ReleaseTests(unittest.TestCase):
    def test_ac_003_release_2_24_15(self):
        plugin = json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(tuple(int(n) for n in plugin["version"].split(".")), (2, 24, 15))
        import upgrade
        keys = list(upgrade.NOTES)
        self.assertEqual(keys[keys.index("2.24.15") + 1], "2.24.14")
        note = " ".join(upgrade.NOTES["2.24.15"])
        for issue in ("61", "62", "63"):
            self.assertIn(issue, note)
        self.assertIn("Conflict scan", (ROOT / "docs/how-it-works.md").read_text(encoding="utf-8"))
        q = subprocess.run([sys.executable, str(BIN / "agentic.py"), "quality"], cwd=ROOT, capture_output=True)
        self.assertEqual(q.returncode, 0, q.stdout.decode()[-400:])


if __name__ == "__main__":
    unittest.main()

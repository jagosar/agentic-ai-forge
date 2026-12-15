"""Acceptance tests of design 0082 (issue 262, lot 270): the acceptance repair of a wave blocked only by its acceptance
tests runs once per wave, not once per run, and the test-author fixes only the tests the blockers name. AC-001 and
AC-002 of docs/architecture/0082-repair-per-wave.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_zp.py
"""
import json
import sys
import unittest
from pathlib import Path

BIN = Path(__file__).resolve().parent
ROOT = BIN.parents[1]
sys.path.insert(0, str(BIN))
import core  # noqa: E402
import test_cycle_c  # noqa: E402

FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
ONCE_PER_WAVE = "the acceptance repair runs once per wave"
ONLY = "Fix only the tests these blockers name"


class EnginesTests(unittest.TestCase):
    agree = test_cycle_c.EngineTests.agree

    def test_ac_001_each_wave_gets_its_repair(self):
        s = self.agree(ONCE_PER_WAVE)
        repairs = [a for a in s["agents"] if a == "test-author:test-author (repair)"]
        self.assertEqual(len(repairs), 2, s["agents"])
        self.assertEqual(s["failed_stage"], "wave 2", "a second block in the same wave still stops")

    def test_ac_001_the_repair_is_scoped_to_the_blockers_tests(self):
        spec = json.loads((ROOT / ".claude/workflows/pipeline-spec.json").read_text(encoding="utf-8"))
        self.assertIn(ONLY, spec["prompts"]["test_author_repair"])
        self.assertIn(ONLY, (ROOT / ".claude/workflows/agentic-implement.js").read_text(encoding="utf-8"))


@FLOW_REPO_ONLY  # it reads this repository's docs and release notes
class DocsTests(unittest.TestCase):
    def test_ac_002_docs_and_note(self):
        works = (ROOT / "docs/how-it-works.md").read_text(encoding="utf-8")
        line = [x for x in works.splitlines() if x.startswith("- **Acceptance repair (`acceptance_repairs`):**")]
        self.assertTrue(line and "once per wave" in line[0].lower(), line)
        implement = (ROOT / ".claude/commands/implement.md").read_text(encoding="utf-8")
        self.assertIn("At most one per wave", implement)
        import upgrade
        self.assertIn("262", " ".join(upgrade.NOTES["2.29.0"]))


if __name__ == "__main__":
    unittest.main()

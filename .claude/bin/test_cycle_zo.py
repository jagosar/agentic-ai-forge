"""Acceptance tests of design 0081 (issue 263, lot 270): the pins scan skips the tests that are not in HEAD, such as
the acceptance tests a relaunched cycle's wave 0 wrote. AC-001 and AC-002 of docs/architecture/0081-pins-new-tests.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_zo.py
"""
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
GIT = ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid"]
READS = 'TEXT = open("docs/guide.md").read()\n'


class NewTestsTests(unittest.TestCase):
    def setUp(self):
        wp = {"id": "WP-01", "wave": 1, "depends_on": [], "files": ["docs/guide.md"]}
        self.repo = Repo(dict(MANIFEST, work_packages=[wp], flow_version="2.29.0"))
        self.addCleanup(self.repo.cleanup)
        self.repo.write("docs/guide.md", "# Guide\n")

    def commit(self):
        subprocess.run(["git", "add", "-A"], cwd=self.repo.dir, check=True)
        subprocess.run(GIT + ["commit", "-qm", "base"], cwd=self.repo.dir, check=True)

    def test_ac_001_a_test_new_in_this_cycle_is_not_a_pin(self):
        self.commit()
        self.repo.write("acceptance/test_ac_001.py", READS)
        r = self.repo.run("validate")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("pins:", r.stdout + r.stderr)

    def test_ac_001_a_test_in_head_still_is(self):
        self.repo.write("tests/test_docs.py", READS)
        self.commit()
        r = self.repo.run("validate")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("pins: tests/test_docs.py names docs/guide.md", r.stderr)


@FLOW_REPO_ONLY  # it reads this repository's release notes
class NotesTests(unittest.TestCase):
    def test_ac_002_the_note(self):
        import upgrade
        self.assertIn("263", " ".join(upgrade.NOTES["2.29.0"]))


if __name__ == "__main__":
    unittest.main()

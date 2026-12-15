"""Acceptance tests of design 0086 (issue 266, lot 270): validate warns when a package owns one new test file and
mirrors a file over the line limit, which it may port whole. AC-004 of docs/architecture/0086-lot-270-rest.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_zu.py
"""
import sys
import unittest
from pathlib import Path

BIN = Path(__file__).resolve().parent
sys.path.insert(0, str(BIN))
from test_agentic import MANIFEST, Repo  # noqa: E402

PORT = "owns one new test file"


def warnings(test, files, mirror_lines):
    wp = {"id": "WP-01", "wave": 1, "depends_on": [], "files": files, "mirror": ["legacy/test_old.py"]}
    repo = Repo(dict(MANIFEST, work_packages=[wp]))
    test.addCleanup(repo.cleanup)
    repo.write("legacy/test_old.py", "x = 1\n" * mirror_lines)
    r = repo.run("validate")
    test.assertEqual(r.returncode, 0, r.stdout + r.stderr)
    return [x for x in r.stdout.splitlines() if PORT in x]


class PortTests(unittest.TestCase):
    def test_ac_004_one_new_test_file_mirroring_a_long_file_warns(self):
        found = warnings(self, ["tests/test_new.py"], 900)
        self.assertEqual(len(found), 1, found)
        self.assertIn("legacy/test_old.py (900 lines, over the 800-line limit)", found[0])

    def test_ac_004_a_short_mirror_or_several_files_do_not(self):
        self.assertEqual(warnings(self, ["tests/test_new.py"], 100), [])
        self.assertEqual(warnings(self, ["tests/test_new.py", "tests/test_new2.py"], 900), [])
        self.assertEqual(warnings(self, ["src/new.py"], 900), [], "not a test file")


if __name__ == "__main__":
    unittest.main()

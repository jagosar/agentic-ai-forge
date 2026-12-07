"""Unit tests of the moved-range rule of design 0048 (issue 166): range_state, mirror_errors, provenance_problems and
moved_mirror_warnings with an injected set of dirty files."""
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import manifest_check  # noqa: E402

TABLE = ("## 4b. Context\n| What | Where | Source |\n|---|---|---|\n| a | `src/a.py:1-3` | read |\n\n"
         "## 5. Data\n")
WP = {"id": "WP-01", "mirror": ["src/a.py:1-3"]}


class MovedRangeTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="moved-ranges-"))
        self.addCleanup(shutil.rmtree, self.root, True)
        (self.root / "src").mkdir()
        (self.root / "src/a.py").write_text("a\n", encoding="utf-8")
        patcher = mock.patch.object(manifest_check, "ROOT", self.root)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_range_state(self):
        dirty = {"src/a.py"}
        self.assertEqual(manifest_check.range_state("src/a.py", "1", "1", set()), "ok")
        self.assertEqual(manifest_check.range_state("src/a.py", None, None, set()), "ok")
        self.assertEqual(manifest_check.range_state("src/a.py", "1", "3", dirty), "moved")
        self.assertEqual(manifest_check.range_state("src/a.py", "1", "3", set()), "out")
        self.assertEqual(manifest_check.range_state("src/b.py", "1", "1", {"src/b.py"}), "missing")
        self.assertEqual(manifest_check.range_state("../x.py", "1", "1", set()), "missing")

    def test_a_moved_mirror_is_no_error_but_a_warning(self):
        self.assertEqual(manifest_check.mirror_errors(WP, dirty={"src/a.py"}), [])
        self.assertTrue(manifest_check.mirror_errors(WP))
        warnings = manifest_check.moved_mirror_warnings({"work_packages": [WP]}, {"src/a.py"})
        self.assertEqual(len(warnings), 1)
        self.assertIn("uncommitted changes", warnings[0])
        self.assertEqual(manifest_check.moved_mirror_warnings({"work_packages": [WP]}, set()), [])

    def test_a_moved_4b_reference_is_a_warning(self):
        errors, warnings = manifest_check.provenance_problems(TABLE, dirty={"src/a.py"})
        self.assertEqual(errors, [])
        self.assertEqual(len(warnings), 1)
        self.assertIn("src/a.py:1-3", warnings[0])
        errors, warnings = manifest_check.provenance_problems(TABLE, dirty=set())
        self.assertEqual(errors, ["section 4b, row 1: src/a.py:1-3 does not exist or is out of range"])
        self.assertEqual(warnings, [])

    def test_no_reference_check_runs_no_git(self):
        with mock.patch.object(manifest_check, "dirty_files", side_effect=AssertionError("git ran")):
            self.assertEqual(manifest_check.provenance_problems(TABLE, references=False), ([], []))
            self.assertEqual(manifest_check.validate({"work_packages": []}, references=False)[:1],
                             ["The manifest has no work_packages."])


if __name__ == "__main__":
    unittest.main()

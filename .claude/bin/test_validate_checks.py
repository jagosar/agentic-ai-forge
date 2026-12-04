"""Unit tests of design 0042's validate checks: references only in validate, and reused criterion numbers."""
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import manifest_check  # noqa: E402
from core import AC_MENTION_RE  # noqa: E402

WP = {"id": "WP-01", "wave": 1, "files": ["src/a.py"]}


class MirrorReferenceTests(unittest.TestCase):
    def test_without_references_a_missing_file_or_range_is_not_looked_up(self):
        wp = dict(WP, mirror=["no/such/file.py:1-999"])
        self.assertTrue(manifest_check.mirror_errors(wp))
        self.assertEqual(manifest_check.mirror_errors(wp, references=False), [])

    def test_without_references_a_path_leaving_the_repo_is_still_refused(self):
        for ref in ("../outside.py", "/etc/passwd:1"):
            with self.subTest(ref=ref):
                self.assertTrue(manifest_check.mirror_errors(dict(WP, mirror=[ref]), references=False))

    def test_without_references_a_malformed_reference_is_still_refused(self):
        self.assertTrue(manifest_check.mirror_errors(dict(WP, mirror=["src/a.py:x"]), references=False))


class ProvenanceTests(unittest.TestCase):
    TABLE = ("## 4b. Existing code context\n| What | Where | Rule | Source |\n|---|---|---|---|\n"
             "| a | `nowhere/x.py:1-9` | r | read |\n\n## 5. Data model\n")

    def test_a_read_row_is_looked_up_only_with_references(self):
        self.assertTrue(manifest_check.provenance_problems(self.TABLE)[0])
        self.assertEqual(manifest_check.provenance_problems(self.TABLE, references=False)[0], [])

    def test_a_read_row_without_a_reference_is_refused_either_way(self):
        table = self.TABLE.replace("`nowhere/x.py:1-9`", "nowhere")
        self.assertTrue(manifest_check.provenance_problems(table, references=False)[0])


class ReusedCriteriaTests(unittest.TestCase):
    MANIFEST = {"work_packages": [dict(WP, acs=["AC-003"])]}

    def warn(self, numbers, text="- AC-001 · x\n"):
        with mock.patch.object(manifest_check, "test_numbers", return_value=numbers):
            return manifest_check.reused_criteria(self.MANIFEST, text)

    def test_no_text_no_warning(self):
        self.assertEqual(manifest_check.reused_criteria(self.MANIFEST, ""), [])

    def test_a_reused_number_from_the_text_or_the_acs_is_named_with_the_first_free_one(self):
        out = self.warn({"AC-001": ["t1.py"], "AC-003": ["t2.py"], "AC-011": ["t3.py"]})
        self.assertEqual(len(out), 1)
        self.assertIn("AC-001, AC-003 already appear", out[0])
        self.assertIn("from AC-012", out[0])

    def test_at_most_three_files_are_named(self):
        out = self.warn({"AC-001": ["a.py", "b.py", "c.py", "d.py", "e.py"]})
        self.assertIn("a.py, b.py, c.py and 2 more", out[0])

    def test_no_shared_number_no_warning(self):
        self.assertEqual(self.warn({"AC-009": ["t.py"]}), [])

    def test_the_mention_pattern_reads_test_names_and_labels(self):
        text = "test_ac_012_x AC-7 ac 3 0x7fAC30 MAC-5"
        self.assertEqual(sorted(int(n) for n in AC_MENTION_RE.findall(text)), [3, 7, 12])


if __name__ == "__main__":
    unittest.main()

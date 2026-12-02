"""Unit cases of design 0039's shared functions: a package's own evidence, a finding's owner, a claimed path.

Run: python3 -m unittest discover -s .claude/bin -p test_fix_157_159.py
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import findings  # noqa: E402

VERIFY = {"suspects": {"WP-01": {"phases": ["tests"], "lines": ["tests: a fails", "lint: a lint"]},
                       "WP-02": {"phases": ["tests"], "lines": ["tests: b fails"]},
                       "ZONE": {"phases": ["tests"]}},
          "phases": [{"name": "tests", "status": "fails", "failing_lines": ["a fails", "b fails"]}]}


class EvidenceTests(unittest.TestCase):
    def test_only_lines_of_phases_still_suspected_are_kept(self):
        text = findings.verification_evidence(VERIFY, "WP-01", ["WP-01", "WP-02"])
        self.assertEqual(text, "tests: a fails\nOther failing lines belong to WP-02: leave their files alone.")

    def test_a_suspect_outside_the_plan_is_not_named(self):
        text = findings.verification_evidence(VERIFY, "WP-02", ["WP-02"])
        self.assertEqual(text, "tests: b fails")

    def test_the_note_survives_the_length_cut(self):
        v = {"suspects": {"WP-01": {"phases": ["t"], "lines": ["t: " + "x" * 3000]}, "WP-02": {"phases": ["t"]}},
             "phases": []}
        text = findings.verification_evidence(v, "WP-01", ["WP-01", "WP-02"])
        self.assertEqual(len(text), findings.EVIDENCE_MAX_CHARS)
        self.assertTrue(text.endswith("leave their files alone."))

    def test_odd_input_falls_back_to_an_empty_evidence(self):
        self.assertEqual(findings.verification_evidence(None, "WP-01", []), "")


class OwnedTests(unittest.TestCase):
    def test_the_first_owned_path_of_several_wins(self):
        f = {"wp": "WP-09", "file": "docs/x.md, src/b/y.py"}
        out = findings.owned([f], {"WP-01": ["src/a.py"], "WP-02": ["src/b/"]}, "")
        self.assertEqual((out[0]["wp"], out[0]["wp_from"]), ("WP-02", "WP-09"))


class ClaimsTests(unittest.TestCase):
    def test_a_claim_in_a_subfolder_of_another_root_is_still_seen_by_its_end(self):
        self.assertEqual(findings.claims_unseen(["/other/clone/next/README.md"], ["next/README.md"], "C:/repo"), [])

    def test_nothing_seen_leaves_every_claim(self):
        self.assertEqual(findings.claims_unseen(["a.md", None], [], ""), ["a.md"])


if __name__ == "__main__":
    unittest.main()

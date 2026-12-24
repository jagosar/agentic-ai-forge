"""Acceptance tests of design 0072 (issue 242; lot 257): validate scans the tests for every non-code file and declared
literal the plan changes, and refuses a hit no package owns and nobody declared. AC-001 .. AC-004 of
docs/architecture/0072-pins-scan.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_zf.py
"""
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

BIN = Path(__file__).resolve().parent
ROOT = BIN.parents[1]
sys.path.insert(0, str(BIN))
import core  # noqa: E402
from test_agentic import MANIFEST, Repo  # noqa: E402

FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
FILES = ["docs/guide.md", "src/app.py", "src/views/a.py", "tests/test_docs.py", "tests/test_other.py",
         "tests/test_nav.py", "tests/test_app.py", "package.json", "web/package.json", "tests/test_web.py"]


def manifest(**extra):
    wp = {"id": "WP-01", "wave": 1, "depends_on": [], "files": ["docs/guide.md", "src/app.py", "src/views/",
                                                                "package.json"]}
    return dict(MANIFEST, work_packages=[wp], **extra)


class HitTests(unittest.TestCase):
    def setUp(self):
        import pins_scan
        self.ps = pins_scan

    def hits(self, texts, files=FILES, **extra):
        return {(h["test"], h["names"], h["wp"]) for h in self.ps.pin_hits(manifest(**extra), texts, files)}

    def test_ac_001_a_test_naming_a_changed_file_by_path(self):
        found = self.hits({"tests/test_docs.py": 'open("docs/guide.md")'})
        self.assertEqual(found, {("tests/test_docs.py", "docs/guide.md", "WP-01")})

    def test_ac_001_a_unique_bare_name_counts_and_a_shared_one_does_not(self):
        texts = {"tests/test_other.py": 'name = "guide.md"'}
        self.assertEqual(self.hits(texts), {("tests/test_other.py", "docs/guide.md", "WP-01")})
        self.assertEqual(self.hits(texts, files=FILES + ["notes/guide.md"]), set())

    def test_ac_001_a_declared_literal(self):
        found = self.hits({"tests/test_nav.py": "assert label == 'Catalog (42)'"},
                          pins={"literals": ["Catalog (42)"]})
        self.assertEqual(found, {("tests/test_nav.py", "Catalog (42)", None)})

    def test_ac_001_code_files_and_folders_are_not_scanned(self):
        self.assertEqual(self.hits({"tests/test_app.py": "src/app.py src/views/ src/views/a.py"}), set())

    def test_ac_001_boundaries(self):
        self.assertEqual(self.hits({"tests/test_other.py": "myguide.md guide.md5"}), set())
        self.assertEqual(self.hits({"tests/test_web.py": 'read("web/package.json")'}), set())

    def test_ac_001_a_path_named_once_is_one_hit(self):
        self.assertEqual(len(self.ps.pin_hits(manifest(), {"tests/test_docs.py": "docs/guide.md"}, FILES)), 1)

    def test_ac_001_the_changed_file_is_never_a_test(self):
        self.assertNotIn("docs/guide.md", self.ps.test_files(manifest(), FILES))
        self.assertIn("tests/test_docs.py", self.ps.test_files(manifest(), FILES))

    def test_ac_001_nothing_to_scan_lists_no_file(self):
        wp = {"id": "WP-01", "wave": 1, "depends_on": [], "files": ["src/app.py"]}
        only_code = dict(MANIFEST, work_packages=[wp])
        with mock.patch.object(self.ps, "source_files", side_effect=AssertionError("listed files")):
            self.assertEqual(self.ps.pin_hits(only_code), [])


SHORT = ("pins.literals[0]: a string of at least 3 characters. Write a shorter value with its context, such as "
         "`toHaveLength(20)`.")


class ShapeTests(unittest.TestCase):
    CASES = [([], 'pins: must be {"literals": [...], "untouched": [...]}.'),
             ({"other": 1}, 'pins: must be {"literals": [...], "untouched": [...]}.'),
             ({"literals": ["ab"]}, SHORT),
             ({"literals": [3]}, SHORT),
             ({"untouched": [{"file": "x"}]}, 'pins.untouched[0]: {"file", "reason"}, both non-empty strings.'),
             ({"untouched": ["x"]}, 'pins.untouched[0]: {"file", "reason"}, both non-empty strings.')]

    def test_ac_003_the_shape_of_pins(self):
        import pins_scan
        for pins, message in self.CASES:
            with self.subTest(pins=pins):
                errors = pins_scan.pins_shape_errors(dict(MANIFEST, pins=pins))
                self.assertEqual(errors.count(message), 1, errors)
                self.assertEqual(len(errors), 1, errors)
        good = {"literals": ["Catalog (42)"], "untouched": [{"file": "a.py", "reason": "it pins the new value"}]}
        self.assertEqual(pins_scan.pins_shape_errors(dict(MANIFEST, pins=good)), [])
        self.assertEqual(pins_scan.pins_shape_errors(dict(MANIFEST)), [])


class ValidateTests(unittest.TestCase):
    def validate(self, wp_files, test_path="tests/test_docs.py", **extra):
        wp = {"id": "WP-01", "wave": 1, "depends_on": [], "files": wp_files}
        # design 0079: a plan written with the pins rule (an older one, or one with no version, only warns)
        repo = Repo(dict(MANIFEST, work_packages=[wp], flow_version="2.28.0", **extra))
        self.addCleanup(repo.cleanup)
        repo.write("docs/guide.md", "# Guide\n")
        repo.write(test_path, 'TEXT = open("docs/guide.md").read()\n')
        r = repo.run("validate")
        return r.returncode, r.stdout + r.stderr

    def test_ac_002_an_unassigned_hit_is_refused(self):
        code, out = self.validate(["docs/guide.md"])
        self.assertEqual(code, 1, out)
        self.assertIn("pins: tests/test_docs.py names docs/guide.md (changed by WP-01)", out)

    def test_ac_002_an_owned_or_declared_hit_passes(self):
        self.assertEqual(self.validate(["docs/guide.md", "tests/test_docs.py"])[0], 0)
        declared = {"untouched": [{"file": "tests/test_docs.py", "reason": "it pins the new title"}]}
        self.assertEqual(self.validate(["docs/guide.md"], pins=declared)[0], 0)

    def test_ac_002_an_acceptance_test_is_a_hit_too(self):
        code, out = self.validate(["docs/guide.md"], test_path="acceptance/test_docs.py")
        self.assertEqual(code, 1, out)
        self.assertIn("pins: acceptance/test_docs.py names docs/guide.md", out)

    def test_ac_002_no_scan_without_references(self):
        import manifest_check
        wp = {"id": "WP-01", "wave": 1, "depends_on": [], "files": ["docs/guide.md"]}
        with mock.patch("pins_scan.pin_hits", side_effect=AssertionError("scanned")):
            errors = manifest_check.validate(dict(MANIFEST, work_packages=[wp]), references=False)
        self.assertFalse([e for e in errors if e.startswith("pins:")])


@FLOW_REPO_ONLY  # it reads this repository's docs and release files
class DocsTests(unittest.TestCase):
    def test_ac_004_docs(self):
        architect = (ROOT / ".claude/commands/architect.md").read_text(encoding="utf-8").splitlines()
        self.assertTrue([x for x in architect if "`pins`" in x and "literals" in x and "untouched" in x])
        self.assertTrue([x for x in architect if "grep" in x and "validate" in x])
        reviewer = (ROOT / ".claude/agents/plan-reviewer.md").read_text(encoding="utf-8").splitlines()
        check = [x for x in reviewer if x.startswith("15.")]
        self.assertTrue(check and "pins:" in check[0] and "grep" in check[0], check)
        works = (ROOT / "docs/how-it-works.md").read_text(encoding="utf-8")
        self.assertIn("pins.literals", works)
        self.assertIn("history.jsonl", works)
        import upgrade
        notes = " ".join(upgrade.NOTES["2.28.0"])
        self.assertTrue(all(n in notes for n in ("242", "255", "256")), notes)
        self.assertTrue(json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))["version"])


if __name__ == "__main__":
    unittest.main()

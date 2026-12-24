"""Acceptance tests of design 0087 (issue 277, lot P0 of #244): lint and security findings go by file path only, so one
in an acceptance file is the zone's, not the package whose criterion number its name carries; test, build and type
failures still go by criterion. AC-001 and AC-002 of docs/architecture/0087-p0-attribution-finished-plans.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_zx.py
"""
import sys
import unittest
from pathlib import Path
from unittest import mock

BIN = Path(__file__).resolve().parent
sys.path.insert(0, str(BIN))
import security_scan  # noqa: E402
import verification  # noqa: E402
from test_agentic import MANIFEST  # noqa: E402

PLAN = dict(MANIFEST, acceptance={"files": ["acceptance/"], "command": "x"}, work_packages=[
    {"id": "WP-01", "wave": 1, "depends_on": [], "files": ["src/a.py"], "acs": ["AC-001"]},
    {"id": "WP-03", "wave": 2, "depends_on": [], "files": ["src/c.py"], "acs": ["AC-003"]}])


def suspects(name, lines):
    known = (set(), set(), ["src/a.py", "src/c.py", "acceptance/"], [])  # what the plan on disk would give (0118)
    with mock.patch.object(security_scan, "_known_files", lambda: known):
        found, _, _, at = verification._suspects(PLAN, [{"name": name, "status": "fails", "_scan": list(lines)}])
    return found, at


class AttributionTests(unittest.TestCase):
    def test_ac_001_a_lint_or_security_finding_in_an_acceptance_file_is_the_zone_s(self):
        for phase, line in (("security", "[acceptance/vehicle_ac003_test.go:45] - G104: Errors unhandled"),
                            ("lint", "acceptance/vehicle_ac003_test.go:30:2: SA2002 race in a test")):
            with self.subTest(phase=phase):
                found, at = suspects(phase, [line])
                self.assertEqual(found, {}, "no package owns an acceptance file")
        _, at = suspects("security", ["[acceptance/vehicle_ac003_test.go:45] - G104: Errors unhandled"])
        self.assertEqual(at.get("files"), ["acceptance/vehicle_ac003_test.go"])

    def test_ac_001_test_and_type_failures_still_go_to_the_criterion_s_package(self):
        for phase, line in (("tests", "FAILED acceptance/test_vehicle.py::test_ac_003_saves - assert 1 == 2"),
                            ("acceptance", "    vehicle_ac003_test.go:30: want 1 got 2"),
                            ("types", "acceptance/ac003.spec.ts(4,10): error TS2305: no exported member 'create'")):
            with self.subTest(phase=phase):
                found, _ = suspects(phase, [line])
                self.assertEqual(list(found), ["WP-03"])

    def test_ac_002_lint_and_security_go_by_path_only(self):
        found, _ = suspects("lint", ["src/c.py:3:1: E501 line too long (test_ac_001)"])
        self.assertEqual(list(found), ["WP-03"], "the path decides, not the AC-001 in the message")
        found, _ = suspects("security", ["test_ac_001 flagged, no file"])
        self.assertEqual(found, {})

if __name__ == "__main__":
    unittest.main()

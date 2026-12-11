"""Unit tests of verification.retry_flaky and manifest_check.retry_errors (design 0051, issue 168)."""
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import manifest_check  # noqa: E402
import verification  # noqa: E402

REPORT = '<testsuite><testcase name="{a}"><failure/></testcase><testcase name="{b}"><failure/></testcase></testsuite>'
FAILED = {"name": "tests", "passed": False, "report": "read"}
RETRY = {"pattern": "^e2e_", "command": "runner {tests} --once"}


class RetryFlakyTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="flaky-retry-"))
        self.addCleanup(shutil.rmtree, self.root, True)
        patcher = mock.patch.object(verification, "ROOT", self.root)
        patcher.start()
        self.addCleanup(patcher.stop)

    def manifest(self, a="e2e_a", b="e2e_b", retry=RETRY):
        (self.root / "junit.xml").write_text(REPORT.format(a=a, b=b), encoding="utf-8")
        return {"reports": {"tests": "junit.xml"}, "retry": retry}

    def retry(self, manifest, phase=FAILED, code=0):
        with mock.patch.object(verification, "run_command", return_value=(code, ["tail"])) as run:
            out = verification.retry_flaky(manifest, dict(phase), time.monotonic())
        return out, run

    def test_every_matching_name_is_rerun_once_in_place_of_the_token(self):
        out, run = self.retry(self.manifest())
        self.assertEqual(run.call_args[0][0], ["runner", "e2e_a", "e2e_b", "--once"])
        self.assertTrue(out["passed"])
        self.assertEqual(out["flaky"], ["e2e_a", "e2e_b"])

    def test_a_failing_retry_is_recorded_and_stays_failed(self):
        out, _ = self.retry(self.manifest(), code=1)
        self.assertFalse(out["passed"])
        self.assertNotIn("flaky", out)
        self.assertEqual(out["retry"]["exit"], 1)

    def test_no_retry_when_it_does_not_apply(self):
        cases = [({"b": "unit_b"}, FAILED), ({"retry": None}, FAILED),
                 ({"retry": {"pattern": "(", "command": "x {tests}"}}, FAILED),
                 ({}, dict(FAILED, report="unread")), ({}, dict(FAILED, passed=True))]
        for fields, phase in cases:
            with self.subTest(fields=fields, phase=phase):
                out, run = self.retry(self.manifest(**fields), phase)
                run.assert_not_called()
                self.assertEqual(out, phase)


class RetryErrorsTests(unittest.TestCase):
    def test_the_field_is_checked(self):
        reports = {"tests": "junit.xml"}
        self.assertEqual(manifest_check.retry_errors({}), [])
        self.assertEqual(manifest_check.retry_errors({"reports": reports, "retry": RETRY}), [])
        self.assertTrue(manifest_check.retry_errors({"reports": reports, "retry": "x"}))
        self.assertTrue(manifest_check.retry_errors({"reports": {"other": "a.xml"}, "retry": RETRY}))
        self.assertEqual(manifest_check.retry_errors({"reports": {"acceptance": "a.xml"}, "retry": RETRY}), [],
                         "design 0076: acceptance's report serves a retry too")


if __name__ == "__main__":
    unittest.main()

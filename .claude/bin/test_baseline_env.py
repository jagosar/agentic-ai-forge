"""Unit tests of design 0045's baseline retry: which failures the environment caused."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import command_log  # noqa: E402
import verification  # noqa: E402


def phase(passed=False, exit_code=1, tail=(), scan=()):
    return {"name": "tests", "passed": passed, "exit": exit_code, "tail": list(tail), "_scan": list(scan)}


class EnvironmentFailedTests(unittest.TestCase):
    def test_the_environment_signs(self):
        for line in ("Error: EBUSY: resource busy or locked", "EACCES: permission denied", "EPERM operation",
                     "The process cannot access the file because it is being used by another process",
                     "Device or resource busy"):
            with self.subTest(line=line):
                self.assertTrue(verification.environment_failed(phase(tail=[line])))
        self.assertTrue(verification.environment_failed(phase(scan=["ebusy"])), "case does not matter")

    def test_a_timeout_counts_unless_no_time_was_left(self):
        self.assertTrue(verification.environment_failed(phase(exit_code=124, tail=["timed out after 900 s"])))
        self.assertFalse(verification.environment_failed(phase(exit_code=124, tail=[command_log.NO_TIME_LEFT])))

    def test_ordinary_failures_and_passes_do_not(self):
        self.assertFalse(verification.environment_failed(phase(tail=["FAILED test_a - assert 1 == 2"])))
        self.assertFalse(verification.environment_failed(phase(passed=True, exit_code=0, tail=["EBUSY"])))
        self.assertFalse(verification.environment_failed(phase(tail=["NOEBUSYX"])), "whole words only")

    def test_only_verify_phases_with_a_command_are_retried(self):
        quality = dict(phase(tail=["EBUSY"]), name="quality")
        self.assertEqual(verification.retry_environment({"verify": {}}, [quality], 0.0), [quality])


if __name__ == "__main__":
    unittest.main()

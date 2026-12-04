"""Unit tests of the time limits of design 0042 (command_log.command_timeout_s, bash_limit_ms, budget_s, timeout_for,
timeout_warnings, run_logged's early stop)."""
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import command_log  # noqa: E402


def config(**values):
    return mock.patch.object(command_log, "load_config", return_value=values)


class CommandTimeoutTests(unittest.TestCase):
    def test_the_default_is_900_seconds(self):
        with config():
            self.assertEqual(command_log.command_timeout_s(), 900)

    def test_a_configured_value_is_used(self):
        with config(command_timeout_s=1500):
            self.assertEqual(command_log.command_timeout_s(), 1500)

    def test_a_bad_value_ends_the_command(self):
        for value in (0, -5, "900", 1.5, True, None):
            with self.subTest(value=value), config(command_timeout_s=value), self.assertRaises(SystemExit):
                command_log.command_timeout_s()


class BashLimitTests(unittest.TestCase):
    def limit(self, env_value):
        env = {k: v for k, v in os.environ.items() if k != "BASH_MAX_TIMEOUT_MS"}
        if env_value is not None:
            env["BASH_MAX_TIMEOUT_MS"] = env_value
        with mock.patch.dict(os.environ, env, clear=True):
            return command_log.bash_limit_ms()

    def test_the_environment_wins(self):
        self.assertEqual(self.limit("3600000"), 3600000)

    def test_a_value_that_is_not_a_positive_number_is_skipped(self):
        with mock.patch.object(command_log, "SETTINGS_FILES", ()):
            for value in ("abc", "0", "", "-1", None):
                with self.subTest(value=value):
                    self.assertEqual(self.limit(value), command_log.DEFAULT_BASH_LIMIT_MS)

    def test_positive_ms_reads_ints_and_digit_strings_only(self):
        cases = [(1800000, 1800000), ("1800000", 1800000), (" 60000 ", 60000), (True, None), (0, None),
                 ("1e6", None), (1.5, None)]
        for value, expected in cases:
            with self.subTest(value=value):
                self.assertEqual(command_log._positive_ms(value), expected)


class BudgetTests(unittest.TestCase):
    def test_the_budget_keeps_the_margin_and_never_drops_below_one(self):
        with mock.patch.object(command_log, "bash_limit_ms", return_value=1800000):
            self.assertEqual(command_log.budget_s(), 1740)
        with mock.patch.object(command_log, "bash_limit_ms", return_value=30000):
            self.assertEqual(command_log.budget_s(), 1)

    def test_a_command_gets_the_smaller_of_its_limit_and_the_time_left(self):
        with mock.patch.object(command_log, "bash_limit_ms", return_value=1800000), config(command_timeout_s=900):
            self.assertEqual(command_log.timeout_for(0), 900)
            self.assertEqual(command_log.timeout_for(1000.7), 740)
            self.assertLessEqual(command_log.timeout_for(2000), 0)

    def test_the_warning_appears_only_when_the_limit_does_not_fit(self):
        with mock.patch.object(command_log, "bash_limit_ms", return_value=1800000):
            with config(command_timeout_s=900):
                self.assertEqual(command_log.timeout_warnings(), [])
            with config(command_timeout_s=3000):
                warning = command_log.timeout_warnings()
                self.assertEqual(len(warning), 1)
                self.assertIn("BASH_MAX_TIMEOUT_MS", warning[0])
                self.assertIn("1740 s", warning[0])


class RunLoggedTests(unittest.TestCase):
    def test_no_time_left_answers_124_without_running(self):
        with mock.patch("verification.run_command") as run:
            r = command_log.run_logged({}, "tests", ["python3", "-c", "pass"], "verify", timeout=0)
        run.assert_not_called()
        self.assertEqual((r["code"], r["tail"], r["cached"]), (124, [command_log.NO_TIME_LEFT], False))


if __name__ == "__main__":
    unittest.main()

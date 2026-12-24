"""Unit tests of command_log and of the scoped acceptance command (design 0037): the parts that need no repository.

Run: python3 -m unittest discover -s .claude/bin -p test_command_log.py
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import command_log  # noqa: E402
import verification  # noqa: E402


def line(command, tree, cached=False, seconds=1.0):
    return {"command": command, "tree": tree, "seconds": seconds, "exit": 0, "cached": cached, "by": "verify"}


class TimingsTests(unittest.TestCase):
    def timings(self, lines):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        log = Path(folder.name) / "commands.jsonl"
        log.write_text("\n".join(x if isinstance(x, str) else json.dumps(x) for x in lines), encoding="utf-8")
        with mock.patch.object(command_log, "COMMAND_LOG", log):
            return command_log.timings()

    def test_repeats_count_executions_beyond_the_first_on_one_tree(self):
        out = self.timings([line("t", "a"), line("t", "a", cached=True, seconds=0.0), line("t", "a"), line("t", "b"),
                            line("t", None), line("t", None), dict(line("t", "a"), seconds=None, by="raw:QA")])
        self.assertEqual(out["commands"], [{"command": "t", "runs": 6, "cached": 1, "seconds": 5.0, "repeats": 2,
                                            "callers": {"verify": 5, "raw:QA": 1}}])

    def test_steps_and_commands_are_sorted_by_seconds_and_bad_lines_are_skipped(self):
        out = self.timings([{"step": "verify", "seconds": 2.5}, "not json", "[1]", {"step": "baseline", "seconds": 4},
                            {"step": "verify", "seconds": 2}, line("slow", "a", seconds=9), line("fast", "a"),
                            {"neither": 1}])
        self.assertEqual(out["steps"], [{"step": "verify", "runs": 2, "seconds": 4.5},
                                        {"step": "baseline", "runs": 1, "seconds": 4.0}])
        self.assertEqual([c["command"] for c in out["commands"]], ["slow", "fast"])
        self.assertEqual(out["seconds"], 8.5)

    def test_a_result_is_keyed_by_its_report_key_too(self):
        one, other = command_log._entry("tests", ["x"], "tree"), command_log._entry("lint", ["x"], "tree")
        self.assertNotEqual(one, other)
        self.assertEqual(one, command_log._entry("tests", ["x"], "tree"))


class ScopedCommandTests(unittest.TestCase):
    def argv(self, template, files):
        return verification.acceptance_argv({"acceptance": {"command": "x", "files_command": template}}, files)

    def test_the_files_replace_the_token_as_arguments_of_their_own(self):
        self.assertEqual(self.argv("run {files} -q", ["a b.py", "c.py"]), ["run", "a b.py", "c.py", "-q"])

    def test_no_template_or_no_files_is_the_whole_command(self):
        self.assertIsNone(self.argv("run {files}", []))
        self.assertIsNone(verification.acceptance_argv({"acceptance": {"command": "x"}}, ["a.py"]))
        self.assertIsNone(verification.acceptance_argv({}, ["a.py"]))


class FreshReplayTests(unittest.TestCase):
    """Designs 0044 and 0069: no caller is replayed a stored failure unless it asks (the red close); a success is."""
    STORED = {"code": 1, "tail": ["FAILED t"], "lines": ["FAILED t"], "scan": ["FAILED t"], "report": None}

    def run_as(self, by, stored):
        from unittest import mock
        import verification
        with mock.patch.object(command_log, "tree_key", return_value="tree"), \
                mock.patch.object(command_log, "_stored", return_value=stored), \
                mock.patch.object(command_log, "_store"), mock.patch.object(command_log, "_append"), \
                mock.patch.object(command_log, "clear_report"), \
                mock.patch.object(verification, "run_command", return_value=(0, ["ok"])) as run, \
                mock.patch.object(verification, "scan_lines", return_value=([], None)):
            result = command_log.run_logged({}, "tests", ["python3", "t.py"], by, timeout=60)
        return result, run.call_count

    def test_no_caller_is_replayed_a_stored_failure(self):
        for by in ("verify", "baseline", "agent", "gate:WP-01"):
            with self.subTest(by=by):
                result, runs = self.run_as(by, dict(self.STORED))
                self.assertEqual((runs, result["cached"], result["code"]), (1, False, 0))

    def test_passing_results_are_replayed_to_every_caller(self):
        for by in ("agent", "gate:WP-01", "verify"):
            with self.subTest(by=by):
                result, runs = self.run_as(by, dict(self.STORED, code=0))
                self.assertEqual((runs, result["cached"]), (0, True))


if __name__ == "__main__":
    unittest.main()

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
        self.assertEqual(out["commands"], [{"command": "t", "runs": 6, "cached": 1, "seconds": 5.0, "repeats": 2}])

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


if __name__ == "__main__":
    unittest.main()

"""Unit tests of inline_code (design 0047, issue 180): the labels of Annex A, the exemptions and exact_commands."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import manifest_check  # noqa: E402
from inline_code import exact_commands, inline_program, words  # noqa: E402
from test_cycle_g import ALLOWED, REFUSED  # noqa: E402


class InlineProgramTests(unittest.TestCase):
    def test_every_refused_row_gives_its_label(self):
        for command, label in REFUSED:
            with self.subTest(command=command):
                self.assertEqual(inline_program(command), label)

    def test_every_allowed_row_gives_none(self):
        for command in ALLOWED:
            with self.subTest(command=command):
                self.assertIsNone(inline_program(command))

    def test_an_exempt_segment_is_skipped_but_not_the_next(self):
        exempt = [words("node -e 1")]
        self.assertIsNone(inline_program("node -e 1 2>&1 | tail -n 5", exempt))
        self.assertEqual(inline_program("node -e 1; ruby -e 2", exempt), "ruby -e")

    def test_the_inner_command_of_a_shell_is_compared_with_the_exemptions(self):
        self.assertIsNone(inline_program("bash -c 'node -e 1'", [words("node -e 1")]))

    def test_information_flags_do_not_hide_an_inline_flag(self):
        self.assertEqual(inline_program("python3 -v -c 1"), "python3 -c")
        self.assertIsNone(inline_program("perl -v"))

    def test_value_flags_take_their_value(self):
        self.assertEqual(inline_program("python3 -W ignore -c 1"), "python3 -c")
        self.assertEqual(inline_program("bash -o pipefail -c 'php -r 1'"), "php -r")

    def test_an_unclosed_quote_never_raises(self):
        self.assertIsNone(inline_program("echo 'unclosed"))
        self.assertIsNone(inline_program(""))


class ExactCommandsTests(unittest.TestCase):
    def test_every_kind_of_exact_command(self):
        manifest = {
            "acceptance": {"command": "python3 acc.py", "files_command": "python3 {files}"},
            "verify": {"lint": "pwsh -Command Lint 2>&1", "tests": "a && b"},
            "allow_bash": ["Bash(node -e 1)", "Bash(python3 -m unittest:*)"],
            "qa": {"allow_bash": ["Bash(ruby -e 2)"]},
            "work_packages": [],
        }
        found = exact_commands(manifest)
        for expected in (["python3", "acc.py"], ["pwsh", "-Command", "Lint"], ["a"], ["b"], ["node", "-e", "1"],
                         ["ruby", "-e", "2"]):
            with self.subTest(expected=expected):
                self.assertIn(expected, found)
        self.assertNotIn(["python3", "{files}"], found)
        self.assertFalse([w for w in found if w[:2] == ["python3", "-m"]])

    def test_a_manifest_that_is_not_a_dict(self):
        self.assertEqual(exact_commands(None), [])


class MoveTests(unittest.TestCase):
    def test_manifest_check_keeps_the_moved_names(self):
        import inline_code
        for name in ("words", "runs_code", "is_code_flag", "CODE_SHELLS", "FILE_FLAGS"):
            with self.subTest(name=name):
                self.assertIs(getattr(manifest_check, name), getattr(inline_code, name))


if __name__ == "__main__":
    unittest.main()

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

    def test_the_code_review_cases(self):
        cases = {
            'for f in docs/*.md; do sed -i "s/a/b/" "$f"; done': "sed -i",
            "if true; then python3 -c 1; fi": "python3 -c",
            "{ python3 -c 1; }": "python3 -c",
            "! python3 -c 1": "python3 -c",
            "timeout -k 2 5 python3 -c 1": "python3 -c",
            "timeout -s KILL 5 python3 -c 1": "python3 -c",
            "env -u X python3 -c 1": "python3 -c",
            "env -C qa python3 -c 1": "python3 -c",
            "exec -a foo python3 -c 1": "python3 -c",
            "sed 2>/dev/null -i s/a/b/ f": "sed -i",
            "2>/dev/null python3 -c 1": "python3 -c",
            "python3 < /dev/null -c 1": "python3 -c",
            "ruby -we 1": "ruby -e",
            "ruby -i.bak -pe 's/a/b/' f": "ruby -i",
            'python3 -c"import os" arg': "python3 -c",
            "python3 -Sc1 x": "python3 -c",
            "grep -l x README.md | xargs sed -i s/a/b/": "sed -i",
            "uv run python -c 1": "python -c",
            "poetry run python3 -c 1": "python3 -c",
            "nice -n 5 python3 -c 1": "python3 -c",
            "bash -euo pipefail -c 'python3 -c 1'": "python3 -c",
            "gawk -i inplace '{print}' f": "gawk -i",
            "fish -c 'node -e 1'": "node -e",
        }
        for command, label in cases.items():
            with self.subTest(command=command):
                self.assertEqual(inline_program(command), label)
        for command in ("node --test", "node --test --test-reporter=dot", "python3 -VV", "pwsh x.ps1",
                        "python3 -Wonce x.py", "uv run pytest -q"):
            with self.subTest(command=command):
                self.assertIsNone(inline_program(command))

    def test_extra_words_after_a_redirection_break_the_exemption(self):
        exempt = [words("pwsh -Command Lint")]
        self.assertIsNone(inline_program("pwsh -Command Lint 2>/dev/null", exempt))
        self.assertEqual(inline_program("pwsh -Command Lint 2>/dev/null '; Set-Content f x'", exempt), "pwsh -Command")

    def test_a_malformed_allow_bash_gives_no_exemption_and_no_error(self):
        self.assertEqual(exact_commands({"allow_bash": 5, "work_packages": []}), [])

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

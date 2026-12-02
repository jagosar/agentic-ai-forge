"""Unit tests of outputs.py (design 0038): the text of a call, what is long, and which lines are shown.

Run: python3 -m unittest discover -s .claude/bin -p test_outputs.py
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import outputs  # noqa: E402


class TextTests(unittest.TestCase):
    def test_stderr_follows_a_mark_only_when_it_has_text(self):
        self.assertEqual(outputs.text_of("a\n", "  \n"), "a")
        self.assertEqual(outputs.text_of("a\n\n", "b\n"), "a\n--- stderr ---\nb")
        self.assertEqual(outputs.text_of("", None), "")

    def test_long_is_over_the_lines_or_the_characters(self):
        self.assertFalse(outputs.is_long("\n".join(["x"] * outputs.OUTPUT_MAX_LINES)))
        self.assertTrue(outputs.is_long("\n".join(["x"] * (outputs.OUTPUT_MAX_LINES + 1))))
        self.assertFalse(outputs.is_long("x" * outputs.OUTPUT_MAX_CHARS))
        self.assertTrue(outputs.is_long("x" * (outputs.OUTPUT_MAX_CHARS + 1)))


class ShownTests(unittest.TestCase):
    def test_a_failing_line_in_the_tail_is_shown_once(self):
        lines = [f"l{i}" for i in range(30)] + ["FAILED last"]
        shown = outputs.shown_lines(lines)
        self.assertEqual(shown.count("FAILED last"), 1)
        self.assertEqual(len(shown), outputs.TAIL_SHOWN)

    def test_only_the_first_failing_lines_are_kept(self):
        lines = [f"error {i}" for i in range(100)] + [f"ok {i}" for i in range(30)]
        shown = outputs.shown_lines(lines)
        self.assertEqual(shown[:2], ["error 0", "error 1"])
        self.assertEqual(len(shown), outputs.FAILING_SHOWN + outputs.TAIL_SHOWN)


class OwnerTests(unittest.TestCase):
    def test_the_fallback_owner_wins_and_a_bad_name_is_no_owner(self):
        root = Path("/nonexistent-root")
        self.assertEqual(outputs.owner_of({}, {"AGENTIC_WP": "WP-03"}, root), "WP-03")
        self.assertIsNone(outputs.owner_of({}, {"AGENTIC_WP": "a/b"}, root))
        self.assertIsNone(outputs.owner_of({"agent_id": "x"}, {}, root))


if __name__ == "__main__":
    unittest.main()

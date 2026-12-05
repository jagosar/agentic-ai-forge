"""Unit tests of brief.commands_block (design 0043): a package's brief ends with the commands it may run."""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import brief  # noqa: E402
from test_brief import plan, plan_manifest  # noqa: E402


class CommandsBlockTests(unittest.TestCase):
    def test_no_commands_no_block(self):
        self.assertEqual(brief.commands_block({}), "")

    def test_the_block_lists_the_rules_and_the_non_test_commands(self):
        self.assertEqual(brief.commands_block({"verify": {"tests": "npm test"}}), "", "design 0044: no test suite")
        block = brief.commands_block({"verify": {"tests": "npm test", "lint": "npx eslint ."}})
        self.assertIn("### Commands you may run", block)
        listed = json.loads(block.split("```json\n", 1)[1].split("\n```", 1)[0])
        self.assertEqual(listed, {"verify": {"lint": "npx eslint ."}, "allow_bash": []})

    def test_the_slice_itself_carries_no_block(self):
        m = dict(plan_manifest(), verify={"tests": "x"}, allow_bash=["Bash(x:*)"])
        text, sliced = brief.slice_architecture(plan(m), "WP-01", m)
        self.assertTrue(sliced)
        self.assertNotIn("### Commands you may run", text, "write_briefs adds it, outside the brief's word count")


if __name__ == "__main__":
    unittest.main()

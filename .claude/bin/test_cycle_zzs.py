"""Acceptance tests of design 0108 (issue 352): /retro proposes five changes at most, each with a recorded cost and a
cause that is still there, and prefers removing to checking, checking to linking and linking to instructing.
Docs: docs/architecture/0108-retro-bar.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_zzs.py
"""
import re
import sys
import unittest
from pathlib import Path

BIN = Path(__file__).resolve().parent
sys.path.insert(0, str(BIN))
import core  # noqa: E402

ROOT = BIN.parents[1]
FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")


def read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


@FLOW_REPO_ONLY  # the commands are not installed as files a project's tests can read
class RetroTests(unittest.TestCase):
    def setUp(self):
        self.text = read(".claude/commands/retro.md")
        self.report = self.text.split("# 3. The report")[1]

    def test_ac_001_the_bar_and_the_limit(self):
        for phrase in ("**Proposals, five at most.**", "**Recorded cost:**", "No figure, no proposal.",
                       "**Still happening:**", "Order them by cost and keep five."):
            self.assertIn(phrase, self.report)
        still = next(x for x in self.report.splitlines() if "**Still happening:**" in x)
        self.assertIn("`path:line`", still)
        self.assertIn("as they are now", still)
        self.assertNotIn("agentic.py", still, "no command says what is fixed: a path of today shows it")
        self.assertNotIn("For each mechanical mistake", self.text)

    def test_ac_001_the_exception_is_narrow(self):
        line = next(x for x in self.report.splitlines() if "rare and severe" in x)
        for phrase in ("lost work", "a wrong result that was accepted", "without a cost figure", "beyond the five",
                       "never when its cause is gone", "A stop is not that exception"):
            self.assertIn(phrase, line)

    def test_ac_001_the_analysts_say_where_the_cause_is_today(self):
        returned = next(x for x in self.text.splitlines() if x.startswith("Each analyst returns"))
        self.assertIn("where its cause is today (`path:line`", returned)
        self.assertIn("or says that it is already fixed", returned)

    def test_ac_001_the_analysts_may_read_the_flows_own_files(self):
        evidence = next(x for x in self.text.splitlines() if "Nothing else is evidence" in x)
        self.assertIn("the flow's own files under `.claude/`", evidence)

    def test_ac_002_the_remedies_in_their_order(self):
        found = re.findall(r"(?m)^ {3}(\d)\. \*\*(\w+):\*\*", self.report)
        self.assertEqual(found, [("1", "Remove"), ("2", "Check"), ("3", "Link"), ("4", "Instruct")])
        self.assertIn("take the first remedy that works, in this order, and say why the ones before it do not",
                      self.report)
        check = next(x for x in self.report.splitlines() if "**Check:**" in x)
        self.assertIn("where it would live and what it would refuse", check)
        self.assertIn("deterministic check", check)
        instruct = next(x for x in self.report.splitlines() if "**Instruct:**" in x)
        self.assertIn("only when none of the others works", instruct)

    def test_ac_003_what_is_not_proposed_is_said(self):
        items = re.findall(r"(?m)^(\d)\. ", self.report)
        self.assertEqual(items, ["1", "2", "3", "4", "5"])
        self.assertRegex(self.report, r"(?m)^4\. \*\*Not proposed:\*\* .*one line each with the reason")
        self.assertRegex(self.report, r"(?m)^5\. What you could not check, and why\.")
        self.assertTrue(self.text.rstrip().endswith(
            "End by telling the person the report's path and its proposals, the most costly first."))
        self.assertNotIn("the three most valuable", self.text)

    def test_ac_004_the_description(self):
        description = next(x for x in self.text.splitlines() if x.startswith("description: "))[13:]
        self.assertIn("at most five changes to propose", description)
        self.assertNotIn(": ", description, "an unquoted YAML value cannot hold a colon and a blank")
        self.assertIn("model: sonnet", self.text)

    def test_ac_004_the_texts_around_it(self):
        entry = next(x for x in read("docs/how-it-works.md").splitlines() if x.startswith("- **Run receipt and"))
        row = next(x for x in read("README.md").splitlines() if x.startswith("| `/retro` |"))
        for text in (entry, row):
            self.assertIn("five", text)
            self.assertNotRegex(text, r"\b\d+\.\d+\.\d+\b")
        for word in ("remove", "check", "link", "instruct"):
            self.assertIn(word, entry.casefold())
        routine = read("docs/how-to/nightly-routine.md")
        self.assertNotIn("proposed check", routine)
        self.assertNotIn("proposed deterministic", routine)
        self.assertEqual(routine.count("proposal"), 3)
        import upgrade_notes
        self.assertTrue(any(n.startswith("feat: ") and "/retro" in n for n in upgrade_notes.NOTES["2.46.0"]))


if __name__ == "__main__":
    unittest.main()

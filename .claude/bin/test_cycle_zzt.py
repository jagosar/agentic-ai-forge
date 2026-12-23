"""Acceptance tests of design 0109 (issue 352, lot 7): the documents say each thing once. The environment guides
point to the hub, onboarding names no repository, the tree tells no role, and section 2 of how-it-works keeps the
story while its glossary keeps the detail.
Docs: docs/architecture/0109-documents-once.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_zzt.py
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
HOW = ROOT / "docs/how-to"
ENV = ("terminal", "desktop", "vscode", "jetbrains", "web-ios")
CYCLE = "](README.md#the-working-cycle)"
STORY_WORDS = 900
ENTRIES_BEFORE = 69


def read(path):
    return Path(path).read_text(encoding="utf-8")


def section(text, start, end):
    return text.split(start, 1)[1].split(end, 1)[0]


@FLOW_REPO_ONLY  # they read this repository's guides
class GuideTests(unittest.TestCase):
    def test_ac_001_the_environment_guides_point_to_the_hub(self):
        for name in ENV:
            text = read(HOW / f"{name}.md")
            build, deliver = section(text, "## 3. Build", "## 4."), text.split("## 4. Review and deliver")[1]
            with self.subTest(guide=name):
                self.assertNotIn("The report lists each package", text)
                self.assertNotIn("It also lists the stop gate denials", text)
                self.assertNotIn("If a package ends", text)
                self.assertIn("What the report lists, and what each status means, is in [the working cycle" + CYCLE,
                              build)
                stopped = next(x for x in deliver.splitlines() if x.startswith("- If a stage stops"))
                self.assertIn("/implement <wave>", stopped)
                self.assertIn(CYCLE, stopped)

    def test_ac_001_the_hub_tells_it(self):
        hub = read(HOW / "README.md")
        cycle = section(hub, "## The working cycle", "### Two ways to run")
        for term in ("`DONE`", "`DONE_WITH_CONCERNS`", "`NEEDS_CONTEXT`", "`BLOCKED`", "`not_checked`",
                     "`gate_denials`"):
            self.assertIn(term, cycle)
        stopped = next(x for x in cycle.splitlines() if x.startswith("If a stage stops"))
        for term in ("`BLOCKED`", "`NEEDS_CONTEXT` a second time", "a broken acceptance test", "`/architect`",
                     "`/implement <wave>`"):
            self.assertIn(term, stopped)
        self.assertLessEqual(len(hub.splitlines()), 260)

    def test_ac_002_onboarding_names_no_repository(self):
        text = read(HOW / "onboarding.md")
        heads = re.findall(r"(?m)^## (.+)$", text)
        self.assertEqual(heads, ["A. A repo without the flow", "B. A repo with an older flow",
                                 "When something goes wrong"])
        for word in ("islet", "finanzas", "jagosar/", "GNOME", "focus.ts"):
            self.assertNotIn(word, text)
        self.assertNotRegex(text, r"\b20\d\d-\d\d-\d\d\b", "no dated run")
        self.assertNotRegex(text, r"\b\d+\.\d+\.\d+\b", "no version, in a code block either")
        for mark in ("<old>", "<new>", "<N>", "<repo>"):
            self.assertIn(mark, text)
        self.assertIn("agentic-flow <old> -> <new> -> <repo>", text)
        self.assertIn("upgrade notes:", text)
        self.assertLessEqual(len(text.splitlines()), 160)

    def test_ac_002_everything_links_the_new_anchors(self):
        gitlab = read(HOW / "gitlab.md")
        self.assertIn("(onboarding.md#a-a-repo-without-the-flow)", gitlab)
        self.assertIn("(onboarding.md#b-a-repo-with-an-older-flow)", gitlab)
        for path in [*HOW.glob("*.md"), ROOT / "README.md", ROOT / "docs/how-it-works.md"]:
            with self.subTest(file=path.name):
                text = read(path)
                self.assertNotRegex(text, r"onboarding\.md#[\w-]*(islet|finanzas)")
                self.assertNotIn("whose outputs are real", text)
        row = next(x for x in read(HOW / "README.md").splitlines() if "](onboarding.md)" in x and x.startswith("|"))
        self.assertNotIn("real examples", row)
        self.assertIn("**Tested** on a new repo and on one with an older flow", row)


@FLOW_REPO_ONLY  # they read this repository's how-it-works
class HowItWorksTests(unittest.TestCase):
    def setUp(self):
        self.text = read(ROOT / "docs/how-it-works.md")
        self.glossary = self.text.split("## 8. Glossary")[1]

    def terms(self):
        """The glossary's terms, as a paragraph names them: no backticks, nothing in parentheses, no case."""
        found = re.findall(r"(?m)^- \*\*(.+?):\*\*", self.glossary)
        return {re.sub(r"\s*\([^)]*\)", "", t).replace("`", "").strip().casefold() for t in found}

    def test_ac_003_the_tree_names_the_agents_and_tells_no_role(self):
        tree = self.text[self.text.index("```\n.claude/\n"):].split("\n```")[0]
        agents = section(tree, "├── agents/", "├── skills/")
        for path in sorted((ROOT / ".claude/agents").glob("*.md")):
            self.assertIn(path.name, agents)
        for role in ("read-only", "wave 0", "exploratory", "one work package", "living documentation",
                     "the Spec axis"):
            self.assertNotIn(role, agents)
        self.assertIn("README › What's inside", agents)
        self.assertLessEqual(len([x for x in agents.splitlines() if x.strip()]), 5)

    def test_ac_004_no_anecdote(self):
        for name in ("ShowBalloonTip", "go build", "tools/go/bin/go"):
            self.assertNotIn(name, self.text)
        for rule in ("an executable binary with no extension", "reads the source and looks for",
                     "a toolchain the repository carries"):
            self.assertIn(rule, self.text)
        self.assertIn(".golangci.yml", self.text, "what the code can read is not an anecdote")

    def test_ac_005_section_2_tells_the_story(self):
        part = section(self.text, "## 2. One run, step by step", "\n## 3.")
        story = part[part.rindex("```\n") + 4:]
        self.assertLessEqual(len(story.split()), STORY_WORDS)
        self.assertEqual(story.count("<img "), 2, "the two screenshots stay")
        named = re.findall(r"\*Glossary: ([^*]+?)\.?\*", story)
        self.assertGreaterEqual(len(named), 4)
        terms = self.terms()
        for names in named:
            for name in names.split(","):
                with self.subTest(name=name.strip()):
                    self.assertIn(name.strip().casefold(), terms)

    def test_ac_005_the_glossary_keeps_its_entries(self):
        lines = [x for x in self.glossary.splitlines() if x.strip()]
        entries = [x for x in lines if x.startswith("- **")]
        self.assertGreaterEqual(len(entries), ENTRIES_BEFORE)
        self.assertEqual([x for x in lines[1:] if not x.startswith("- **")], [], "an entry is one line")
        for start in ("- **Stop gate:**", "- **Fix attempt:**", "- **Feedback report:**", "- **Review diffs:**",
                      "- **Living documentation", "- **Flaky browser tests", "- **`acs`:**"):
            self.assertTrue(any(x.startswith(start) for x in entries), start)
        first = next(i for i, x in enumerate(self.text.splitlines()) if "agentic.py feedback" in x)
        self.assertTrue(self.text.splitlines()[first].startswith("- **Feedback report:**"))

    def test_ac_005_the_pairs_stay_on_one_line(self):
        lines = self.text.splitlines()
        self.assertTrue(any("--expect red" in x and "replay" in x for x in lines))
        self.assertTrue(any("`lines`" in x and "suspect" in x for x in lines))


if __name__ == "__main__":
    unittest.main()

"""Acceptance tests of design 0100: the texts of the flow agree with the code, ask for no status their schema refuses,
carry no project's or tool's name, and say what each agent does and cannot do.
Docs: docs/architecture/0100-agnostic-texts.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_zzl.py
"""
import json
import re
import sys
import unittest
from pathlib import Path

BIN = Path(__file__).resolve().parent
sys.path.insert(0, str(BIN))
import core  # noqa: E402

ROOT = BIN.parents[1]
FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
AGENTS = sorted((ROOT / ".claude/agents").glob("*.md"))
COMMANDS = sorted((ROOT / ".claude/commands").glob("*.md"))
COMMON = ROOT / ".claude/rules-library/common.md"

# Each prompt's schema; None when that schema has no status.
PROMPT_SCHEMA = {
    "implement": "implementer", "implement_full": "implementer", "fix": "implementer", "fix_retry": "implementer",
    "test_author": "test-author", "test_author_revision": "test-author", "test_author_repair": "test-author",
    "test_author_findings": "test-author", "test_author_amended": "test-author", "at_repair": "test-author",
    "test_auditor": "test-auditor", "reviewer": "reviewer", "standards_reviewer": "standards-reviewer",
    "re_review": "re-review", "verifier": None, "qa": "qa", "qa_recheck": "qa", "qa_repair": "qa",
    "doc_updater": "doc-updater",
}
ELSEWHERE = {("qa", "DONE")}  # it names the state of the packages, not its own status

# Names of a tool, a language or an incident: what a general text says must hold without them.
NAMES = [r"\bpytest\b", r"\bunittest\b", r"\bjest\b", r"\bvitest\b", r"\bmocha\b", r"\bPester\b", r"\bPowerShell\b",
         r"\bPlaywright\b", r"\bSelenium\b", r"\bJUnit\b", r"\bNUnit\b", r"\bruff\b", r"\bmypy\b", r"\beslint\b",
         r"\btsc\b", r"\bgolangci", r"\bcargo\b", r"\bgradle\b", r"\bmaven\b", r"\bnpm\b", r"\bpip\b", r"\bDjango\b",
         r"\badb\b", r"\bssh\b", r"\bWinForms\b", r"\bImportError\b", r"\bxfail\b", r"\bexcept:", r"\btempfile\b",
         r"__init__", r"\.toBe\(", r"\bassert True\b", r"`None`", r"--vm\b", r"\bget-state\b", r"\btools/go\b",
         r"\bc11\.xml\b", r"not in roster"]
ALLOWED = {}  # {(file name, matched text): why it stays}


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


def spec():
    return json.loads(read(".claude/workflows/pipeline-spec.json"))


def schema_statuses(data):
    """{schema name: its status values}, for the schemas that have one."""
    found = {name: s.get("properties", {}).get("status", {}).get("enum") for name, s in data["schemas"].items()}
    return {name: set(values) for name, values in found.items() if values}


def refused(name, text, statuses):
    """The status words of a text that the schema `name` does not admit."""
    every = set().union(*statuses.values())
    words = {w for w in re.findall(r"\b[A-Z][A-Z_]+\b", text) if w in every}
    return sorted(w for w in words - statuses[name] if (name, w) not in ELSEWHERE)


def names_in(name, text):
    hits = [m.group(0) for pattern in NAMES for m in re.finditer(pattern, text, re.I)]
    return [h for h in hits if (name, h) not in ALLOWED]


def description(path):
    return next(x for x in path.read_text(encoding="utf-8").splitlines() if x.startswith("description: "))[13:]


class StatusTests(unittest.TestCase):
    def test_ac_002_no_agent_is_told_to_answer_a_status_its_schema_refuses(self):
        statuses = schema_statuses(spec())
        for path in AGENTS:
            if path.stem in statuses:
                with self.subTest(agent=path.stem):
                    self.assertEqual(refused(path.stem, path.read_text(encoding="utf-8"), statuses), [])

    def test_ac_002_no_prompt_asks_for_a_status_its_schema_refuses(self):
        data = spec()
        statuses = schema_statuses(data)
        self.assertEqual(set(data["prompts"]), set(PROMPT_SCHEMA), "map a new prompt to its schema")
        for key, name in PROMPT_SCHEMA.items():
            if name:
                with self.subTest(prompt=key):
                    self.assertEqual(refused(name, data["prompts"][key], statuses), [])

    def test_ac_002_the_check_sees_a_refused_status(self):
        statuses = schema_statuses(spec())
        self.assertEqual(refused("test-author", "report `BLOCKED` with the behaviour", statuses), ["BLOCKED"])
        self.assertEqual(refused("test-author", "return `BLOCKER`", statuses), [])


class NameTests(unittest.TestCase):
    def test_ac_003_general_texts_carry_no_name(self):
        for path in [*AGENTS, COMMON]:
            with self.subTest(file=path.name):
                self.assertEqual(names_in(path.name, path.read_text(encoding="utf-8")), [])

    def test_ac_003_a_planted_name_is_found(self):
        for text in ("a subprocess, ssh, adb", "run pytest first", "`ImportError`", "it forbids any `--vm`"):
            with self.subTest(text=text):
                self.assertTrue(names_in("x.md", text))

    def test_ac_003_no_prompt_cites_an_internal_design(self):
        for path in [*AGENTS, *COMMANDS, COMMON]:
            with self.subTest(file=path.name):
                self.assertNotRegex(path.read_text(encoding="utf-8"), r"\bdesign 0\d{3}\b")

    def test_ac_003_the_general_rules_stay_beside_the_examples(self):
        for file, phrases in {
            "reviewer.md": ["swallowed errors", "fails, times out or prints nothing", "a device"],
            "test-auditor.md": ["it passes by construction", "a constant", "expected-to-fail", "one active record"],
            "test-author.md": ["9. **Stop what a test starts.**", "10. **Tools as production code finds them,**"],
            "plan-reviewer.md": ["Is any essential file without an owner"],
            "qa.md": ["go under `.agentic-tmp/`"],
        }.items():
            for phrase in phrases:
                with self.subTest(file=file, phrase=phrase):
                    self.assertIn(phrase, read(f".claude/agents/{file}"))


class DescriptionTests(unittest.TestCase):
    def test_ac_004_no_description_breaks_its_yaml(self):
        for path in [*AGENTS, *COMMANDS]:
            with self.subTest(file=path.name):
                self.assertNotIn(": ", description(path), "an unquoted YAML value cannot hold a colon and a space")

    def test_ac_004_each_agent_says_what_it_cannot_do(self):
        for stem, limit in {
            "plan-reviewer": "Read-only", "test-author": "Implements nothing", "test-auditor": "Read-only",
            "implementer": "cannot change the acceptance tests", "reviewer": "belong to standards-reviewer",
            "standards-reviewer": "belong to reviewer", "verifier": "the finding stands",
            "qa": "never fixes production code", "doc-updater": "Writes only in the plan's docs zone",
            "gatekeeper": "Decides and edits nothing",
        }.items():
            with self.subTest(agent=stem):
                self.assertIn(limit, description(ROOT / f".claude/agents/{stem}.md"))

    def test_ac_004_the_workflow_and_its_command_say_the_same(self):
        meta = re.search(r"description: '([^']+)'", read(".claude/workflows/agentic-implement.js")).group(1)
        self.assertTrue(description(ROOT / ".claude/commands/implement.md").startswith(meta), meta)
        self.assertIn("by an agent that does not implement", meta)

    @FLOW_REPO_ONLY  # a project has its own README and no plugin files
    def test_ac_004_the_tool_says_its_guarantee_and_its_cost(self):
        plugin = json.loads(read(".claude-plugin/plugin.json"))["description"]
        for phrase in ("a separate agent writes the acceptance tests first", "You approve the plan and the commit"):
            self.assertIn(phrase, plugin)
        self.assertIn("tests the implementers cannot edit", read(".claude-plugin/marketplace.json"))
        opening = read("README.md").split("## What you get")[0]
        self.assertIn("cannot edit", opening)
        self.assertIn("just ask", opening)
        for text in (plugin, opening):
            self.assertNotRegex(text, r"(?i)\b(any|every|all) (programming )?languages?\b")


class RuleTests(unittest.TestCase):
    def test_ac_005_both_lessons_are_in_the_common_rules(self):
        text = COMMON.read_text(encoding="utf-8")
        errors = text.split("## Errors and inputs")[1].split("\n## ")[0]
        self.assertIn("**No answer is not an empty answer.**", errors)
        self.assertIn("A quiet tool that exits 0 passed.", errors, "a linter with nothing to say is not a failure")
        self.assertIn("names the file that must change", text.split("## Before saying DONE")[1])

    def test_ac_005_the_fix_of_both_reviewers_names_files(self):
        for name in ("reviewer", "standards-reviewer"):
            with self.subTest(agent=name):
                parts = next(x for x in read(f".claude/agents/{name}.md").splitlines() if "has four parts" in x)
                self.assertRegex(parts, r"`fix` \([^)]*whole path[^)]*\)")

    def test_ac_001_the_precedence_names_the_projects_own_rules(self):
        for name in ("implementer", "standards-reviewer"):
            line = next(x for x in read(f".claude/agents/{name}.md").splitlines() if "this order wins" in x)
            self.assertRegex(line, r"the existing code, the project's own rules", name)

    def test_ac_001_an_agent_without_bash_is_not_told_to_run_a_command(self):
        for path in AGENTS:
            text = path.read_text(encoding="utf-8")
            tools = next(x for x in text.splitlines() if x.startswith("tools:"))
            if "Bash" not in tools:
                with self.subTest(agent=path.stem):
                    self.assertNotIn("python3 .claude/bin/agentic.py", text)

    def test_ac_001_the_verifier_judges_what_blocks_from_either_reviewer(self):
        self.assertIn("from either reviewer", read(".claude/agents/verifier.md"))
        self.assertNotIn("from the reviewer", spec()["prompts"]["verifier"])


@FLOW_REPO_ONLY  # they read this repository's guides and release files
class DocTests(unittest.TestCase):
    def test_ac_001_the_gatekeeper_calls_are_those_of_the_test(self):
        tested = re.search(r"needs (\d+) gatekeeper calls", read(".claude/bin/test_workflow.mjs")).group(1)
        self.assertEqual(re.findall(r"(\d+) gatekeeper calls", read("docs/how-it-works.md")), [tested])

    def test_ac_001_the_tree_names_every_command_agent_and_skill(self):
        text = read("docs/how-it-works.md")
        tree = text[text.index("```\n.claude/\n"):].split("\n```")[0]
        names = [p.name for p in [*AGENTS, *COMMANDS]] + [p.parent.name for p in ROOT.glob(".claude/skills/*/SKILL.md")]
        self.assertEqual([n for n in names if n not in tree], [])

    def test_ac_001_no_stale_word_is_left(self):
        docs = [ROOT / "README.md", ROOT / "docs/how-it-works.md", *(ROOT / "docs/how-to").glob("*.md")]
        for path in [*AGENTS, *COMMANDS, *docs]:
            with self.subTest(file=path.name):
                text = path.read_text(encoding="utf-8")
                self.assertNotIn("REVISAR", text)
                self.assertNotIn("serious finding", text)
                self.assertNotIn("Nobody has run a full", text)

    def test_ac_001_the_repair_of_old_tests_says_blocker(self):
        bullet = next(x for x in read(".claude/commands/implement.md").splitlines() if "`at_test_repairs`" in x)
        self.assertIn("`BLOCKER`", bullet)
        self.assertNotIn("`BLOCKED`", bullet)
        self.assertIn("otherwise answers `BLOCKER`", read("docs/how-it-works.md"))

    def test_ac_006_where_a_lesson_goes(self):
        guide = read("docs/how-to/plugin.md")
        part = guide.split("### Where a lesson goes")[1].split("\n#")[0]
        for home in ("common.md", "language", "doctor", "plan"):
            self.assertIn(home, part)
        self.assertRegex(next(x for x in guide.splitlines() if "**Copies the flow**" in x), "skills")

    def test_ac_006_release_2_43_0(self):
        import upgrade
        self.assertEqual(upgrade.bump_problems("2.43.0", "2.42.0", upgrade.NOTES["2.43.0"]), [])


if __name__ == "__main__":
    unittest.main()

"""Acceptance tests of design 0110 (issue 352, lot 8): /architect labels its example and leaves each tool's form to its
language's rules, and /implement presents the result in fewer words, with every name it held.
Docs: docs/architecture/0110-large-prompts.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_zzu.py
"""
import json
import re
import sys
import unittest
from pathlib import Path

BIN = Path(__file__).resolve().parent
sys.path.insert(0, str(BIN))
import core  # noqa: E402
import test_lean  # noqa: E402

ROOT = BIN.parents[1]
FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
REPORT_BYTES = 11000  # it had 11682; see the plan's decision on why not 9000
LARGE_BEFORE = 48610  # the bytes of /architect and /implement together before this lot
TOOL_NAMES = ("pytest", "Pester", "playwright", "junitxml", "NUnitXml", "tools/go", "pyproject.toml", "tsconfig.json")
# Every name between backticks that section 3 of /implement held before this lot: CI has no history to ask.
NAMES = json.loads((BIN / "test_cycle_zzu.names.json").read_text(encoding="utf-8")) \
    if (BIN / "test_cycle_zzu.names.json").is_file() else []


def read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


@FLOW_REPO_ONLY  # the commands are not installed as files a project's tests can read
class ArchitectTests(unittest.TestCase):
    def setUp(self):
        self.text = read(".claude/commands/architect.md")
        start = self.text.index("    ```json wp-manifest")
        end = self.text.index("    ```\n", start + 10) + 8
        self.example, self.rest = self.text[start:end], self.text[:start] + self.text[end:]

    def test_ac_001_the_example_is_labelled(self):
        before = self.text[:self.text.index("    ```json wp-manifest")].rstrip().splitlines()[-1]
        self.assertIn("carries the exact label `json wp-manifest`", before)
        self.assertIn("This one is an example, of a Python project: yours names your own languages, commands and "
                      "files.", before)
        self.assertIn("pytest", self.example, "the example stays a real one")

    def test_ac_001_the_fields_name_no_tool(self):
        for name in TOOL_NAMES:
            with self.subTest(name=name):
                self.assertNotIn(name.casefold(), self.rest.casefold())
        holding = [x for x in self.rest.splitlines() if "-File" in x]
        self.assertEqual(len(holding), 1)
        self.assertTrue(holding[0].startswith("- **`allow_bash`:**"))

    def test_ac_001_the_forms_come_from_the_languages_rules(self):
        fields = self.text.split("The manifest's fields:")[1]
        first = fields.strip().splitlines()[0]
        for phrase in ("the Common commands of your language's rules file", ".claude/rules-library/<language>.md",
                       "otherwise write it from the runner's own documentation and say so in section 10"):
            self.assertIn(phrase, first)

    def test_ac_001_no_rule_of_a_field_is_lost(self):
        def line(field):
            return next(x for x in self.text.splitlines() if x.startswith(f"- **`{field}`"))
        self.assertIn("the same command with `{files}` as an argument of its own, where test files go",
                      line("acceptance.files_command"))
        self.assertIn("the tests command with `{files}` as an argument of its own", line("scoped_tests"))
        self.assertIn("`{tests}` is a word of its own", line("retry"))
        self.assertIn('"<your runner> {tests}"', line("retry"))
        self.assertIn("JUnit and NUnit 2/3 are read", line("reports"))
        self.assertIn("*.exe", line("ignore"))
        self.assertIn("are ignored by default", line("ignore"))
        self.assertIn("which can only be allowed exactly", line("allow_bash"))
        self.assertIn("the compiler's or the package's settings", line("config_edit"))
        toolchain = next(x for x in self.text.splitlines() if x.startswith("- **A toolchain the repository carries**"))
        for word in ("section 3", "by its path", "allow_bash"):
            self.assertIn(word, toolchain)

    def test_ac_002_the_packs_hold_the_forms(self):
        python = read(".claude/rules-library/python.md")
        self.assertIn("| tests on some files | `python3 -m pytest -q {files}` |", python)
        self.assertIn("| report | `--junitxml=<path>` on the tests command |", python)
        self.assertIn("| retry | `npx playwright test {tests}`, when the project uses that runner |",
                      read(".claude/rules-library/typescript.md"))
        powershell = read(".claude/rules-library/powershell.md")
        for form in ("-OutputFormat NUnitXml", "-File build/Invoke-Tests.ps1", "Bash(powershell -NoProfile"):
            self.assertIn(form, powershell)
        for pack in (python, read(".claude/rules-library/typescript.md")):
            self.assertRegex(pack, r"\| build \|.*\n\| types \|.*\n\| lint \|.*\n\| tests \|")


@FLOW_REPO_ONLY
class ImplementTests(unittest.TestCase):
    def setUp(self):
        self.text = read(".claude/commands/implement.md")
        self.report = self.text[self.text.index("# 3. Present the result"):self.text.index("# 4. Fallback mode")]

    def test_ac_003_the_presentation_is_shorter(self):
        self.assertLessEqual(len(self.report.encode("utf-8")), REPORT_BYTES)

    def test_ac_003_every_name_is_still_there(self):
        self.assertGreaterEqual(len(NAMES), 100, "the list of names is kept beside this test")
        self.assertEqual([name for name in NAMES if name not in self.report], [])

    def test_ac_003_what_must_not_go(self):
        for phrase in ("agentic.py receipt` and show its output first", "agentic.py feedback --offer",
                       "**wait for the user's approval**", "save-result --from", "`/retro`", "agentic.py stats"):
            self.assertIn(phrase, self.report)
        offer = next(x for x in self.report.splitlines() if "feedback --offer" in x)
        for phrase in ("ASK:", "AskUserQuestion", "exited 0", "Never open the link", "nobody is there"):
            self.assertIn(phrase, offer)


@FLOW_REPO_ONLY
class BudgetTests(unittest.TestCase):
    def test_ac_006_the_two_large_prompts_are_smaller_and_the_budget_is_what_is_measured(self):
        budget = json.loads(read(".claude/flow-budget.json"))
        self.assertEqual(budget["prompt_bytes"], test_lean.prompt_bytes(ROOT))
        self.assertIn("0110", budget["why"])
        large = sum(len(read(f".claude/commands/{name}.md").encode("utf-8")) for name in ("architect", "implement"))
        self.assertLess(large, LARGE_BEFORE)

    def test_ac_006_the_note(self):
        import upgrade_notes
        note = next((n for n in upgrade_notes.NOTES["2.46.0"] if "/architect" in n and "/implement" in n), "")
        self.assertTrue(note.startswith("feat: "), note)
        self.assertRegex(note, r"customised .* keeps? (its|the) old text")


if __name__ == "__main__":
    unittest.main()

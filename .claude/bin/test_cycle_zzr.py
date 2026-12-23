"""Acceptance tests of design 0107 (issue 352): the sections the judges' prompts share come from one source,
.claude/shared/judges.md, and a script writes them into the agents and says when a copy differs.
Docs: docs/architecture/0107-shared-judge-texts.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_zzr.py
"""
import contextlib
import importlib.util
import io
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

BIN = Path(__file__).resolve().parent
sys.path.insert(0, str(BIN))
import core  # noqa: E402
import installer  # noqa: E402

ROOT = BIN.parents[1]
FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
SHARED = ROOT / ".claude/shared"
ANCHORS, NEEDS, SPLIT, AGAIN = "# Severity anchors", "# Needs validation", "# A review split by package", "# Re-review"
ONE = "<!-- section: a, b -->\n# One\n\ncommon\n"


def script():
    """The script, loaded by its path: it lives outside .claude/bin, and a project does not have it."""
    spec = importlib.util.spec_from_file_location("shared_texts", SHARED / "shared_texts.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@FLOW_REPO_ONLY  # the source and the script are the flow's own: a project gets the agents already written
class SharedTextTests(unittest.TestCase):
    def setUp(self):
        self.st = script()
        self.tmp = Path(tempfile.mkdtemp(prefix="shared-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def copy(self):
        """The module pointed at a copy of the source and of the agents."""
        shutil.copytree(ROOT / ".claude/agents", self.tmp / "agents")
        shutil.copy(SHARED / "judges.md", self.tmp / "judges.md")
        for name, value in (("SOURCE", self.tmp / "judges.md"), ("AGENTS", self.tmp / "agents")):
            patcher = mock.patch.object(self.st, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        return self.tmp / "agents"

    def main(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = self.st.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def by_heading(self):
        text = (SHARED / "judges.md").read_text(encoding="utf-8")
        return {s["heading"]: s for s in self.st.sections(text)}

    def test_ac_001_every_agent_is_what_the_source_says(self):
        self.assertEqual(self.st.differences(), [])
        self.assertEqual(self.main("--check")[0], 0)
        self.assertEqual(sorted(self.by_heading()), sorted([ANCHORS, NEEDS, SPLIT, AGAIN]))

    def test_ac_001_neither_the_source_nor_the_script_is_installed_or_imported(self):
        self.assertEqual([g for g in installer.INSTALL_GLOBS if "shared" in g], [])
        self.assertFalse((BIN / "shared_texts.py").exists())
        for name in ("test_cycle_zzr.py", "test_definitions.py"):
            text = (BIN / name).read_text(encoding="utf-8")
            self.assertNotRegex(text, r"(?m)^\s*(import shared_" r"texts|from shared_" r"texts import)", name)

    def test_ac_002_a_copy_that_drifts_is_found_and_repaired(self):
        agents = self.copy()
        qa, before = agents / "qa.md", (agents / "qa.md").read_text(encoding="utf-8")
        others = {p.name: p.read_bytes() for p in agents.glob("*.md") if p.name != "qa.md"}
        self.assertIn("limited blast radius", before)
        qa.write_text(before.replace("limited blast radius", "small blast radius", 1), encoding="utf-8")
        self.assertEqual(self.st.differences(), [("qa", ANCHORS)])
        code, out, _ = self.main("--check")
        self.assertEqual(code, 3)
        self.assertIn("qa: # Severity anchors differs", out)
        self.assertEqual(self.st.write(), ["qa"])
        self.assertEqual(qa.read_text(encoding="utf-8"), before)
        self.assertEqual(self.st.differences(), [])
        self.assertEqual(self.st.write(), [], "a second run changes nothing")
        self.assertEqual({p.name: p.read_bytes() for p in agents.glob("*.md") if p.name != "qa.md"}, others)

    def test_ac_002_an_edit_of_the_source_reaches_every_agent_of_the_section(self):
        agents = self.copy()
        source = self.tmp / "judges.md"
        source.write_text(source.read_text(encoding="utf-8").replace("Give one verdict per fingerprint",
                                                                     "Give exactly one verdict per fingerprint"),
                          encoding="utf-8")
        self.assertEqual(self.st.differences(), [("reviewer", AGAIN), ("standards-reviewer", AGAIN)])
        code, out, _ = self.main()
        self.assertEqual((code, out.strip()), (0, "written: reviewer, standards-reviewer"))
        for name in ("reviewer", "standards-reviewer"):
            text = (agents / f"{name}.md").read_text(encoding="utf-8")
            self.assertIn("Give exactly one verdict per fingerprint", text)
            self.assertIn("\n\n# Report (final answer, under 400 words)\n", text, "the blank line before the heading")
        self.assertEqual(self.main()[1].strip(), "every agent already agrees with the source")

    def test_ac_003_what_differs_between_agents_is_in_the_source(self):
        found = self.by_heading()

        def text(heading, agent):
            return self.st.rendered(found[heading], agent)
        tier = "Every defect also carries a `tier`"
        self.assertIn(tier, text(ANCHORS, "qa"))
        self.assertNotIn(tier, text(ANCHORS, "reviewer"))
        self.assertTrue(text(ANCHORS, "qa").startswith(text(ANCHORS, "reviewer").rstrip("\n")))
        self.assertIn("not in `findings`:", text(NEEDS, "reviewer"))
        self.assertIn("not in `defects`:", text(NEEDS, "qa"))
        more = " Read any other file you need to judge them.\n"
        self.assertTrue(text(SPLIT, "reviewer").endswith("Other calls cover the rest." + more))
        self.assertTrue(text(SPLIT, "standards-reviewer").endswith("Other calls cover the rest.\n"))
        self.assertEqual(text(AGAIN, "reviewer"), text(AGAIN, "standards-reviewer"))
        for heading, section in found.items():
            for agent in section["agents"]:
                with self.subTest(heading=heading, agent=agent):
                    shown = text(heading, agent)
                    self.assertTrue(shown.startswith(heading + "\n") and shown.endswith("\n"))
                    self.assertFalse(shown.endswith("\n\n"))
                    self.assertNotIn("<!--", shown)
                    self.assertNotRegex(shown, r"\{\w+\}")

    def test_ac_003_the_parts_of_a_section(self):
        source = ('head\n<!-- section: a(x="1"), b(x="") -->\n# One\n\ncommon {x}.\n<!-- only: b -->\n\nfor b\n'
                  "<!-- all -->\n\nfor both\n\n\n" + ONE.replace("# One", "# Two"))
        one, two = self.st.sections(source)
        self.assertEqual(self.st.rendered(one, "a"), "# One\n\ncommon 1.\n\nfor both\n")
        self.assertEqual(self.st.rendered(one, "b"), "# One\n\ncommon .\n\nfor b\n\nfor both\n")
        self.assertEqual((two["heading"], sorted(two["agents"])), ("# Two", ["a", "b"]))
        body = "intro\n\n# One\n\nold text\n\nmore old\n\n# Next (one)\n\nkept\n"
        self.assertEqual(self.st.applied(one, "a", body),
                         "intro\n\n# One\n\ncommon 1.\n\nfor both\n\n# Next (one)\n\nkept\n")
        self.assertEqual(self.st.applied(one, "a", "# One\n\nold\n"), "# One\n\ncommon 1.\n\nfor both\n")

    def test_ac_004_a_source_that_cannot_be_used_says_why(self):
        bad = {"no heading": "<!-- section: a -->\ntext\n", "names no agent": "<!-- section:  -->\n# One\n",
               "does not": "<!-- section: a -->\n# One\n<!-- only: z -->\nx\n",
               "cannot be read": '<!-- section: a(x=1) -->\n# One\n',
               "second line": "<!-- section: a -->\n# One\n\n```\n# a comment\n```\n"}
        for why, source in bad.items():
            with self.subTest(why=why), self.assertRaises(self.st.SourceError):
                self.st.sections(source)
        (one,) = self.st.sections('<!-- section: a(x="1"), b -->\n# One\n\n{x} {y}\n')
        for agent in ("a", "b"):
            with self.assertRaisesRegex(self.st.SourceError, "gives no value"):
                self.st.rendered(one, agent)

    def test_ac_004_an_agent_without_its_heading_stops_everything(self):
        agents = self.copy()
        standards = agents / "standards-reviewer.md"
        text = standards.read_text(encoding="utf-8")
        cases = {"0 times": text.replace(AGAIN + "\n", "# Review again\n", 1), "2 times": text + "\n" + AGAIN + "\n"}
        (agents / "qa.md").write_text((agents / "qa.md").read_text(encoding="utf-8").replace(
            "limited blast radius", "small blast radius", 1), encoding="utf-8")
        drifted = (agents / "qa.md").read_bytes()
        for why, broken in cases.items():
            with self.subTest(why=why):
                standards.write_text(broken, encoding="utf-8")
                with self.assertRaisesRegex(self.st.SourceError, why):
                    self.st.differences()
                with self.assertRaises(self.st.SourceError):
                    self.st.write()
                self.assertEqual((agents / "qa.md").read_bytes(), drifted, "nothing is written")
                code, _, err = self.main("--check")
                self.assertEqual(code, 1)
                self.assertIn("standards-reviewer", err)
        standards.write_text(text, encoding="utf-8")
        (self.tmp / "judges.md").unlink()
        self.assertEqual(self.main()[0], 1)
        self.assertEqual(self.main("--nonsense")[0], 1)

    def test_ac_005_the_glossary_names_the_source(self):
        text = (ROOT / "docs/how-it-works.md").read_text(encoding="utf-8")
        entry = next(x for x in text.splitlines() if x.startswith("- **Shared judge texts:**"))
        for phrase in (".claude/shared/judges.md", "shared_texts.py", "--check"):
            self.assertIn(phrase, entry)
        self.assertIn("shared/", text[text.index("```\n.claude/\n"):].split("\n```")[0])
        definitions = (BIN / "test_definitions.py").read_text(encoding="utf-8")
        self.assertNotRegex(definitions, r'for name in \("reviewer", "qa"\):\n\s+body = .*\n\s+for phrase in \("# Sev')


if __name__ == "__main__":
    unittest.main()

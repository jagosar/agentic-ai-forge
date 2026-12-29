"""Acceptance tests of design 0126 (issue 388): a finding that only changes layout opens no fix cycle and goes along
with another fix of its package, and the fixer is told what the re-review found still open. AC-013 to AC-017 of
docs/architecture/0126-layout-findings.md. The scenarios are in conformance.json, where test_pipeline.py holds both
engines to the same answer.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_zzzj.py
"""
import json
import sys
import unittest
from pathlib import Path

BIN = Path(__file__).resolve().parent
sys.path.insert(0, str(BIN))
import core  # noqa: E402
import findings  # noqa: E402
import launch  # noqa: E402
import owner_change  # noqa: E402
import pipeline_parts  # noqa: E402
import upgrade_notes  # noqa: E402
from test_cycle_zzk import run  # noqa: E402

ROOT = BIN.parents[1]
FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
SPEC = json.loads((ROOT / ".claude/workflows/pipeline-spec.json").read_text(encoding="utf-8"))
BLOCKING = ("critical", "high")
FIX = "implementer:WP-02 (fix)"
LEFT = "src/a.py:9 still has one space"
NOTE = "Layout only: correct it along with the others. It is never a reason to answer BLOCKED."


def layout(name):
    return run("layout: " + name)


def fixes(s):
    return [a for a in s["agents"] if "(fix)" in a]


def finding(**more):
    return {"tier": "reflex", "layout": True, "file": "src/a.ts", "rule": "Indentation follows the code", **more}


class LayoutTests(unittest.TestCase):
    def test_ac_013_a_layout_finding_opens_no_cycle(self):
        for name in ("a layout finding opens no cycle", "a layout finding of no package opens no cycle"):
            with self.subTest(name):
                s = layout(name)
                self.assertEqual((s["result"], s["fix_cycles"], s["pending"]), ("OK", 0, ["layout"]), s["detail"])
                self.assertFalse([a for a in s["agents"] if a.startswith("verifier")])
                self.assertFalse([g for g in s["gates"] if g.startswith("mechanical")])

    def test_ac_013_a_new_finding_with_the_mark_does_not_block(self):
        s = layout("a new finding of a re-review with the mark opens no cycle")
        self.assertEqual((s["result"], s["fix_cycles"], s["pending"]), ("OK", 1, ["new finding"]), s["detail"])

    def test_ac_014_it_goes_along_with_another_fix(self):
        s = layout("it goes along with another fix of its package")
        self.assertEqual((s["result"], s["fix_cycles"], s["pending"], fixes(s)), ("OK", 1, [], [FIX]), s["detail"])
        prompt = s["prompts"][FIX + "#1"]
        self.assertIn("STANDARDS-PROBLEM", prompt)
        self.assertIn("LAYOUT-PROBLEM", prompt)
        self.assertIn(NOTE, prompt)
        self.assertEqual([(x["fix_cycle"], x["wp"], x["problem"]) for x in s["layout_sent"]],
                         [(1, "WP-02", "LAYOUT-PROBLEM")])

    def test_ac_014_it_waits_when_its_package_is_not_fixed(self):
        s = layout("it waits when only another package is fixed")
        self.assertEqual((s["result"], s["pending"], fixes(s)), ("OK", ["layout"], ["implementer:WP-01 (fix)"]))
        self.assertEqual(s["layout_sent"], [])

    def test_ac_014_it_stays_listed_when_its_package_does_not_finish(self):
        s = layout("a package that does not finish keeps it listed")
        self.assertIn("LAYOUT-PROBLEM", s["prompts"][FIX + "#1"])
        self.assertEqual((s["layout_sent"], s["pending"].count("layout")), ([], 1))

    def test_ac_014_it_stays_listed_when_the_cycle_stops_before_its_package(self):
        s = layout("a cycle that stops before its package keeps it listed")
        self.assertEqual((s["result"], s["failed_stage"]), ("REVIEW", "fix wave 1"), s["detail"])
        self.assertNotIn("implementer:WP-03 (fix)", s["agents"])
        self.assertEqual((s["layout_sent"], s["pending"].count("layout")), ([], 1))

    def test_ac_014_it_stays_listed_when_its_files_are_of_two_packages(self):
        s = layout("a finding on files of two packages stays listed")
        self.assertEqual((s["result"], s["fix_cycles"], s["layout_sent"], s["pending"]), ("OK", 1, [], ["layout"]))
        self.assertNotIn("LAYOUT-PROBLEM", s["prompts"][FIX + "#1"])

    def test_ac_014_a_path_with_its_line_is_its_packages(self):
        engine = type("E", (owner_change.OwnerMixin,), {})()
        engine.plan = {"owners": {"WP-02": ["src/b/"]}, "root": ""}
        engine.layout_pending = [finding(wp="WP-02", file=f, fingerprint=f) for f in ("./src/b/x.ts:12", "src/c.ts")]
        self.assertEqual([x["file"] for x in engine.layout_for({"WP-02": []})["WP-02"]], ["./src/b/x.ts:12"])

    def test_ac_014_the_manual_fix_takes_it_only_beside_another(self):
        spec = {"constants": {"blocking": list(BLOCKING)}}
        grave = {"wp": "WP-02", "tier": "reflex", "rule": "No magic numbers", "file": "src/a.ts"}
        for found, expected in (([finding(wp="WP-02")], 0), ([grave, finding(wp="WP-02")], 2)):
            reports = {"STANDARDS": (found, None)}
            self.assertEqual(len(launch.fix_defects(spec, "WP-02", reports=reports)), expected)

    def test_ac_014_a_fix_for_qa_runs_as_without_it(self):
        mine, alone = layout("it goes along with a fix for QA"), layout("a fix for QA alone runs the same")
        self.assertIn("LAYOUT-PROBLEM", mine["prompts"][FIX + "#1"])
        for key in ("result", "fix_cycles", "agent_calls", "qa_passes", "gates"):
            self.assertEqual(mine[key], alone[key], key)

    def test_ac_014_the_budget_is_as_without_it(self):
        s = layout("the exact budget goes on")
        self.assertEqual((s["result"], s["failed_stage"], s["fix_cycles"]), ("OK", None, 1), s["detail"])
        s = layout("a budget one call short stops as without it")
        self.assertEqual((s["result"], s["failed_stage"]), ("REVIEW", "budget"))

    def test_ac_014_it_takes_no_attempt(self):
        s = layout("a minor defect beside a layout finding takes no attempt")
        self.assertEqual((s["result"], s["fix_cycles"], fixes(s)), ("OK", 2, [FIX, FIX]), s["detail"])
        self.assertIn("LAYOUT-PROBLEM", s["prompts"][FIX + "#1"])


class RuleTests(unittest.TestCase):
    def test_ac_015_what_is_layout(self):
        cases = (
            ({"rule": "no line over 120 characters", "file": "src/a.py"}, False),
            ({"rule": "no line over 120 characters", "file": "README.md"}, True),
            ({"rule": "no line over 120 characters", "file": "README.md, src/a.py"}, False),
            ({"rule": "no line over 120 characters", "file": "docs/a.md:12"}, True),
            ({"rule": "functions of at most 60 lines"}, False),
            ({"rule": "files of at most 800 lines"}, False),
            ({}, True),
            ({"rule": None, "problem": "a line wider than 120 characters"}, False),
            ({"rule": "Files end with a newline"}, True),
            ({"rule": None, "problem": "missing newline at the end"}, True),
            ({"axis": "spec"}, False),
            ({"file": "src/a.py"}, False), ({"file": "ci/deploy.yaml"}, False), ({"file": "Makefile"}, False),
            ({"file": "build/rules.mk"}, False), ({"file": "docs/a.md, src/b.py"}, False),
            ({"file": "views/index.pug"}, False), ({"file": "tools/BUILD"}, False), ({"file": "Makefile.in"}, False),
            ({"layout": False}, False), ({"layout": "true"}, False), ({"layout": None}, False),
            ({"tier": "floor"}, False), ({"tier": "finish"}, False),
        )
        for more, expected in cases:
            item = finding(**more)
            with self.subTest(more=more):
                self.assertEqual(findings.is_layout(item), expected)
                if item["tier"] == "reflex":
                    self.assertEqual(findings.blocks(item, BLOCKING), not expected)
                    self.assertEqual(findings.mechanical_kind(item, BLOCKING) is None, expected or
                                     findings.mechanical_kind({**item, "layout": False}, BLOCKING) is None)

    def test_ac_015_a_width_in_code_blocks_in_both_engines(self):
        s = layout("a width over the limit in code still blocks")
        self.assertEqual((s["fix_cycles"], s["layout_sent"]), (1, []))
        s = layout("a width over the limit in a document is layout")
        self.assertEqual((s["fix_cycles"], s["pending"]), (0, ["layout"]))


class OpenTests(unittest.TestCase):
    def test_ac_016_the_fixer_is_told_what_is_left(self):
        s = layout("the fixer is told what is left")
        self.assertEqual((s["result"], s["fix_cycles"]), ("OK", 2), s["detail"])
        self.assertNotIn("\"still_open\":", s["prompts"][FIX + "#1"])
        self.assertIn(f'"still_open":"{LEFT}"', s["prompts"][FIX + "#2"])
        self.assertIn(f'"still_open":"{LEFT}"', s["prompts"]["standards-reviewer:standards-reviewer (re-review)#2"])

    def test_ac_016_with_nothing_said_the_finding_stays_as_it_was(self):
        for name in ("an empty evidence leaves the finding as it was", "no verdict leaves the finding as it was"):
            with self.subTest(name):
                s = layout(name)
                self.assertEqual(s["fix_cycles"], 2)
                self.assertNotIn("\"still_open\":", s["prompts"][FIX + "#2"])

    def test_ac_016_left_open_keeps_the_fingerprint(self):
        f = {"fingerprint": "F1", "problem": "p"}
        said = {"F1": {"verdict": "NOT_ADDRESSED", "evidence": LEFT}}
        self.assertEqual(pipeline_parts.left_open(f, said), {**f, "still_open": LEFT})
        self.assertEqual(findings.fingerprint(pipeline_parts.left_open(f, said)), findings.fingerprint(f))
        for told in ({}, {"F1": {"evidence": " "}}, {"F1": {"evidence": None}}, {"F2": said["F1"]}):
            self.assertIs(pipeline_parts.left_open(f, told), f)

    def test_ac_016_the_prompts_ask_for_every_place(self):
        said = "For NOT_ADDRESSED, list in evidence every place that is still wrong: the next fix gets that list."
        self.assertIn(said, SPEC["prompts"]["re_review"])
        self.assertIn('"still_open" is what the last fix left.', SPEC["prompts"]["fix"])
        for schema, path in (("standards-reviewer", ("findings",)), ("re-review", ("new_findings",))):
            items = SPEC["schemas"][schema]["properties"][path[0]]["items"]["properties"]
            self.assertEqual(items["layout"], {"type": "boolean"}, schema)


@FLOW_REPO_ONLY
class ReleaseTests(unittest.TestCase):
    def test_ac_017_the_release(self):
        self.assertTrue(any(n.startswith("feat: ") and "#388" in n for n in upgrade_notes.NOTES["2.51.0"]))
        for path, text in ((".claude/agents/standards-reviewer.md", "`layout`"), ("docs/how-it-works.md", "`layout`"),
                           (".claude/commands/implement.md", "`layout_sent`")):
            self.assertIn(text, (ROOT / path).read_text(encoding="utf-8"), path)


if __name__ == "__main__":
    unittest.main()

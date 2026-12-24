"""Acceptance tests of design 0115 (issues 355 and 358): a finding nobody can fix goes to a person instead of stopping
the fix wave, and a wave with another blocker still gets its acceptance tests repaired.
Docs: docs/architecture/0115-blocked-fixes.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_zzy.py
"""
import json
import sys
import unittest
from pathlib import Path

BIN = Path(__file__).resolve().parent
sys.path.insert(0, str(BIN))
import core  # noqa: E402
import feedback  # noqa: E402
import pipeline_parts as parts  # noqa: E402
import run_history  # noqa: E402
import test_pipeline  # noqa: E402
from findings import split_by_owner, with_fingerprints  # noqa: E402

ROOT = BIN.parents[1]
FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
OWNERS = {"WP-01": ["src/a.py"], "WP-02": ["src/b/"], "WP-03": ["src/c.py"]}
REASON = "it needs ui/shared.js, of no package"
WAVE_STOP = "the wave ended with blockers, missing reports or writes outside ownership"


def run(name):
    decl = next(d for d in json.loads((BIN / "conformance.json").read_text(encoding="utf-8"))["scenarios"]
                if d["name"] == name)
    return test_pipeline.run_scenario(decl)


def report(status, **blocker):
    return {"status": status, "blocker": blocker or None}


class OwnerTests(unittest.TestCase):
    def split(self, file="ui/shared.js", evidence="e", fix="f", wp="WP-01", owners=None, root=""):
        [item] = with_fingerprints([{"axis": "spec", "tier": "floor", "rule": "", "wp": wp, "file": file,
                                     "problem": "P", "evidence": evidence, "fix": fix}])
        return item, split_by_owner([item], OWNERS if owners is None else owners, root)

    def test_ac_013_a_finding_that_names_no_packages_file_has_no_owner(self):
        for evidence, fix in (("ui/shared.js:7", "one constant in ui/shared.js"), ("", ""), ("lib/z.py", "lib/z.py")):
            with self.subTest(fix=fix):
                item, out = self.split(evidence=evidence, fix=fix)
                self.assertEqual(out, [{**item, "wp": None, "wp_from": "WP-01"}])

    def test_ac_013_what_may_be_a_packages_stays_with_the_reviewers(self):
        for case in ({"file": "src/a.py:12"}, {"file": "./src/a.py"}, {"file": "a.py"}, {"file": "a.py:3-9"},
                     {"file": "src/a.py:12:5"}, {"file": "src/b"}, {"file": "src"},
                     {"file": "x.py"}, {"file": "b/x.py"}, {"file": "b/c/x.py:4"}, {"file": "package.json"},
                     {"file": "/other/src/a.py"},
                     {"file": "C:/other/x.py"}, {"file": None}, {"file": ""},
                     {"owners": {}}, {"evidence": "src/a.py:7 changed total()", "fix": "change ui/shared.js"},
                     {"fix": "change src/a.py"}, {"fix": "change ./src/a.py"}, {"evidence": "a.py:7 changed total()"},
                      {"file": "ui/shared.js, src/b/x.py", "wp": "WP-02"}):
            with self.subTest(case=case):
                wp = case.get("wp", "WP-01")
                self.assertEqual([f["wp"] for f in self.split(**case)[1]], [wp])

    def test_ac_014_the_package_the_fix_names_gets_it(self):
        item, [out] = self.split(fix="export it from src/c.py")
        self.assertEqual((out["wp"], out["wp_from"], out["file"]), ("WP-03", "WP-01", "ui/shared.js"))
        self.assertEqual(out["scope"], ["src/c.py", "ui/shared.js"])
        self.assertEqual([f["wp"] for f in self.split(fix="src/b/x.py and src/c.py")[1]], ["WP-02", "WP-03"])

    def test_ac_014_a_finding_with_no_package_stays_for_the_repair_of_the_test_files(self):
        for wp in (None, "AT", "WP-99"):
            with self.subTest(wp=wp):
                out = self.split(file="acceptance/test_x.py", fix="change src/a.py", wp=wp)[1]
                self.assertEqual([(f["wp"], f["file"]) for f in out],
                                 [(wp, "acceptance/test_x.py"), ("WP-01", "src/a.py")])
                self.assertIs(self.split(wp=wp)[1][0]["wp"], wp)

    def test_ac_013_the_runs(self):
        s = run("a finding that names no package's file goes to a person")
        self.assertEqual((s["result"], s["pending"], s["fix_cycles"]), ("REVIEW", ["no WP"], 0))
        s = run("a finding on a caller nobody owns goes to the package that broke it")
        self.assertIn("implementer:WP-01 (fix)", s["agents"])
        s = run("a finding on a listed caller stays with its package though it names no file of it")
        self.assertIn("implementer:WP-01 (fix)", s["agents"])
        s = run("a finding on a file nobody owns goes to the package its fix names")
        self.assertEqual([a for a in s["agents"] if a.endswith("(fix)")], ["implementer:WP-03 (fix)"])
        s = run("a finding of a package on an acceptance file is repaired by the test-author")
        self.assertEqual((s["result"], s["fix_cycles"], len(s["test_file_repairs"])), ("OK", 0, 1))


class StuckTests(unittest.TestCase):
    def test_ac_015_the_rule(self):
        def stuck(rep, closed=()):
            return parts.stuck_fixes(["WP-01"], [rep], closed)
        blocked = report("BLOCKED", missing="m", section="4", **{"in": "design"})
        self.assertEqual(stuck(blocked), {"WP-01": "m"})
        self.assertEqual(stuck(report("BLOCKED", missing="m", section="4")), {"WP-01": "m"}, "no `in`")
        self.assertEqual(stuck(blocked, ["WP-01"]), {})
        for rep in (None, report("DONE"), report("NEEDS_CONTEXT"), report("BLOCKED"),
                    {"status": "BLOCKED", "blocker": "x"}, report("BLOCKED", missing="  "),
                    report("BLOCKED", missing="m", **{"in": "acceptance"}),
                    report("BLOCKED", missing="m", **{"in": "flaky"})):
            with self.subTest(rep=rep):
                self.assertEqual(stuck(rep), {})

    def test_ac_015_the_later_waves_and_the_judges_follow(self):
        s = run("a blocked package does not stop the later fix waves")
        self.assertEqual((s["result"], s["failed_stage"], s["fix_cycles"]), ("REVIEW", None, 1))
        self.assertIn("implementer:WP-03 (fix)", s["agents"])
        self.assertEqual(s["blocked_fixes"], [["WP-01", "src/a.py", REASON]])
        self.assertEqual(s["agents"].count("implementer:WP-01 (fix)"), 1)
        self.assertEqual(len(s["qa_passes"]), 2)
        prompt = s["prompts"]["standards-reviewer:standards-reviewer (re-review)#1"]
        self.assertIn("runs/WP-01.fix-1.diff", prompt)
        self.assertNotIn("WP-01.fix-2.diff", prompt, "it was launched once")

    def test_ac_015_what_the_reviewer_closes_is_not_pending(self):
        s = run("a blocked package whose findings the reviewer closes leaves nothing pending")
        self.assertEqual((s["result"], s["pending"]), ("OK", []))

    def test_ac_015_a_defect_only_the_repair_of_qas_tests_saw_is_kept(self):
        s = run("a defect QA finds while it repairs its tests is kept for a blocked package")
        self.assertEqual((s["result"], s["pending"], len(s["qa_test_repairs"])), ("REVIEW", ["blocked fix"], 1))
        self.assertEqual(s["blocked_fixes"], [["WP-01", "src/a.py", REASON]])
        s = run("a defect QA repeats after it repaired its tests is listed once")
        self.assertEqual((s["result"], s["pending"]), ("REVIEW", ["blocked fix"]))

    def test_ac_015_a_defect_of_that_repair_is_kept_when_it_blocks_its_package_first(self):
        s = run("a defect QA finds while it repairs its tests is kept when its package is blocked for the first time")
        self.assertEqual((s["result"], s["pending"], len(s["qa_test_repairs"])), ("REVIEW", ["blocked fix"], 1))
        self.assertEqual(s["blocked_fixes"], [["WP-01", "src/a.py", REASON]])

    def test_ac_015_a_block_that_a_passed_verification_settled_is_over(self):
        s = run("a package blocked only by a verification that passed since takes a later fix")
        self.assertEqual((s["result"], s["pending"], s["blocked_fixes"]), ("OK", [], []))
        self.assertEqual(s["agents"].count("implementer:WP-01 (fix)"), 2)

    def test_ac_015_a_cut_list_of_callers_leaves_the_finding_with_its_package(self):
        s = run("a finding on a file outside a cut list of callers stays with its package")
        self.assertEqual((s["result"], s["pending"]), ("OK", []))
        self.assertIn("implementer:WP-01 (fix)", s["agents"])

    def test_ac_015_a_verification_that_fails_on_it_ends_the_run_with_everything_listed(self):
        s = run("a verification that fails on a blocked package ends the run with its findings")
        self.assertEqual((s["result"], s["pending"]), ("REVIEW", ["blocked fix"] * 2))
        self.assertEqual(s["agents"].count("implementer:WP-01 (fix)"), 1)

    def test_ac_015_it_is_not_launched_again_and_a_failure_fixed_since_goes(self):
        s = run("a blocked package is not launched again while another one is fixed")
        self.assertEqual((s["agents"].count("implementer:WP-01 (fix)"), s["fix_cycles"]), (1, 2))
        self.assertEqual(s["blocked_fixes"], [["WP-01", "src/a.py", REASON]], "once, and without the verification's")

    def test_ac_015_a_later_stop_lists_no_failure_that_passed_since(self):
        s = run("a stop after the verification passed does not list what an earlier one said of a blocked package")
        self.assertEqual((s["result"], s["failed_stage"]), ("REVIEW", "review"))
        self.assertEqual((s["pending"], s["blocked_fixes"]), (["blocked fix"], [["WP-01", "src/a.py", REASON]]))

    def test_ac_015_no_reason_or_no_context_stops_as_before(self):
        for name in ("a blocked fix with no reason stops the run", "needs context in a fix wave is a blocker"):
            with self.subTest(name=name):
                self.assertTrue(str(run(name)["failed_stage"]).startswith("fix wave"))


class RepairTests(unittest.TestCase):
    ACC = report("BLOCKED", missing="m", section="8", **{"in": "acceptance"})

    def test_ac_016_the_rule(self):
        done, design = report("DONE"), report("BLOCKED", missing="m", **{"in": "design"})
        ids = ["WP-03", "WP-02", "WP-01"]
        self.assertEqual(parts.repairable(ids, [self.ACC, done, self.ACC]), (["WP-01", "WP-03"], []))
        self.assertEqual(parts.repairable(ids, [design, report("NEEDS_CONTEXT"), self.ACC]),
                         (["WP-01"], ["WP-02", "WP-03"]))
        self.assertEqual(parts.repairable(ids, [None, done, self.ACC]), ([], []), "no report")
        self.assertEqual(parts.repairable(ids, [design, done, done]), ([], []))
        self.assertTrue(parts.still_open(ids, [design, done, None]).endswith(": WP-01 (no report), WP-03 (design)"))
        self.assertIn("WP-02 (NEEDS_CONTEXT)", parts.still_open(ids, [done, report("NEEDS_CONTEXT"), done]))

    def test_ac_016_the_tests_are_repaired_and_the_wave_stops(self):
        s = run("a design blocker beside an acceptance blocker: the tests are repaired and the wave stops")
        self.assertEqual((s["result"], s["failed_stage"]), ("REVIEW", "wave 1"))
        self.assertTrue(s["detail"].startswith(WAVE_STOP + "; the acceptance tests were repaired"), s["detail"])
        self.assertTrue(s["detail"].endswith("WP-01 (BLOCKED)"), s["detail"])
        self.assertEqual(run_history.stop_code(s), "wave-blocked")
        self.assertEqual([r["wps"] for r in s["acceptance_repairs"]], [["WP-02"]])
        self.assertEqual((s["agents"].count("implementer:WP-02"), s["agents"].count("implementer:WP-01")), (2, 1))
        self.assertEqual([g for g in s["gates"] if "stage 1" in g][2:],
                         ["open-stage 1 --only WP-01,WP-02", "close-stage 1 WP-02=done WP-01=blocker"])
        self.assertFalse([g for g in s["gates"] if g.startswith("open-stage 2 ")])

    def test_ac_016_the_budget_and_a_write_outside(self):
        s = run("a repair beside another blocker needs no budget for the rest of the run")
        self.assertEqual(len(s["acceptance_repairs"]), 1)
        for name in ("a write outside ownership in a repair beside another blocker is named",
                     "a repair beside another blocker whose close refuses the stage keeps the general sentence"):
            with self.subTest(name=name):
                self.assertEqual(run(name)["detail"], WAVE_STOP)

    def test_ac_016_no_repair_after_a_close_that_refused_the_stage(self):
        s = run("no repair beside another blocker after a close that refused the stage")
        self.assertEqual((s["detail"], s["acceptance_repairs"]), (WAVE_STOP, []))

    def test_ac_016_the_reopened_stage_is_one_the_gate_accepts(self):
        from test_agentic import Repo
        repo = Repo()
        self.addCleanup(repo.cleanup)
        repo.run("open-stage", "1")
        repo.as_agent("WP-01")
        repo.run("close-stage", "1", "WP-01=blocker", "WP-02=blocker")
        r = repo.run("open-stage", "1", "--only", "WP-01,WP-02")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        repo.as_agent("WP-02")
        r = repo.run("close-stage", "1", "WP-02=done", "WP-01=blocker")
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        self.assertNotIn("no state given", r.stdout)


@FLOW_REPO_ONLY
class TextTests(unittest.TestCase):
    def test_ac_017_the_texts_say_it(self):
        self.assertIn("blocked fix", feedback.PENDING)
        command = (ROOT / ".claude/commands/implement.md").read_text(encoding="utf-8")
        guide = (ROOT / "docs/how-it-works.md").read_text(encoding="utf-8").splitlines()
        self.assertIn("blocked fix", command.lower())
        handed = next(x for x in guide if x.startswith("- **Handed over"))
        self.assertNotIn("stops the run when it is blocked again", handed)
        self.assertTrue([x for x in guide if x.startswith("- **Blocked fix (`blocked fix`):**")])


if __name__ == "__main__":
    unittest.main()

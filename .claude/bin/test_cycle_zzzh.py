"""Acceptance tests of design 0124 (issues 377 and 378): a package blocked by a file of a finished one gets it changed
and resumes, and red tests no longer skip the whole verification a run owes. AC-013 to AC-017 of
docs/architecture/0124-hand-to-owner.md. The scenarios are in conformance.json, where test_pipeline.py holds both
engines to the same answer.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_zzzh.py
"""
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

BIN = Path(__file__).resolve().parent
sys.path.insert(0, str(BIN))
import core  # noqa: E402
import installer  # noqa: E402
import owner_change  # noqa: E402
import pipeline_parts  # noqa: E402
import run_history  # noqa: E402
import seq_short  # noqa: E402
import stop_reasons  # noqa: E402
import upgrade_notes  # noqa: E402
from test_agentic import MANIFEST, Repo  # noqa: E402
from test_cycle_zzk import run  # noqa: E402

ROOT = BIN.parents[1]
FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
ASKED = "src/a.py must export split()"
STOPPED = "the wave ended with blockers, missing reports or writes outside ownership"
UNTIL = "scoped until final: "
FIXED = "implementer:WP-02 (fix)"  # the defect that left the whole verification owed
FULL = ["verify --no-acceptance", "verify --acceptance-only"]


def handed(name, before=""):
    return run(before + "change in another package: " + name)


def red(name, before=""):
    return run(before + "red tests: " + name)


def fixes(s):
    return [a for a in s["agents"] if "(fix)" in a]


class WaveTests(unittest.TestCase):
    def test_ac_013_the_owner_changes_it_and_the_package_resumes(self):
        s = handed("the owner of an earlier wave makes it")
        self.assertEqual((s["result"], s["fix_cycles"], fixes(s)), ("OK", 1, ["implementer:WP-01 (fix)"]), s["detail"])
        self.assertIn(ASKED, s["prompts"]["implementer:WP-01 (fix)#1"])
        self.assertNotIn('blocker.in "package"', s["prompts"]["implementer:WP-01 (fix)#1"])
        self.assertIn('blocker.in "package"', s["prompts"]["implementer:WP-03#1"])
        i = s["gates"].index("open-stage 2 --only WP-03")
        self.assertEqual(s["gates"][i - 2:i + 2], ["open-stage 1", "close-stage 1 WP-01=done@1 --fix",
                                                   "open-stage 2 --only WP-03", "close-stage 2 WP-03=done"])
        self.assertEqual([g for g in s["gates"] if g.startswith("verify")], FULL, "nothing verified between the waves")
        self.assertEqual([(h["wp"], h["to"], h["wave"], h["blocker"]["missing"]) for h in s["handed_over"]],
                         [("WP-03", ["WP-01"], 2, ASKED)])

    def test_ac_013_the_check_between_waves_judges_the_change(self):
        s = handed("the check between waves judges it")
        gates = s["gates"]
        i = gates.index("close-stage 1 WP-01=done@1 --fix")
        self.assertEqual(gates[i + 1:i + 3], ["after-wave 1", "open-stage 2 --only WP-03"])
        self.assertEqual(s["result"], "OK", s["detail"])
        s = handed("a change that breaks the closed wave is fixed before the package resumes")
        self.assertEqual((s["result"], s["fix_cycles"]), ("OK", 2), s["detail"])
        self.assertEqual([g for g in s["gates"] if g.startswith("after-wave")], ["after-wave 1"] * 3)

    def test_ac_013_a_sibling_of_the_same_wave_that_is_done(self):
        s = handed("a done sibling of the same wave makes it")
        self.assertEqual((s["result"], fixes(s)), ("OK", ["implementer:WP-01 (fix)"]), s["detail"])
        self.assertIn("open-stage 1 --only WP-02", s["gates"])
        self.assertEqual(s["agents"].count("implementer:WP-01"), 1, "not implemented again")

    def test_ac_013_the_first_verification_after_the_waves_is_whole(self):
        s = handed("scoped until final, the first verification is whole", UNTIL)
        self.assertEqual([g for g in s["gates"] if g.startswith("verify")][:2], FULL)

    def test_ac_013_what_the_owner_did_is_no_failed_attempt(self):
        s = handed("a later fix of the owner is its first attempt")
        self.assertEqual((s["result"], s["fix_cycles"]), ("OK", 2), s["detail"])
        self.assertNotIn("This is attempt", s["prompts"]["implementer:WP-01 (fix)#2"])
        s = handed("an owner whose acceptance tests were repaired made it")
        self.assertEqual((s["result"], len(s["acceptance_repairs"])), ("OK", 1), s["detail"])
        self.assertEqual(handed("a path written with a dot finds its owner")["result"], "OK")
        s = handed("an owner that claims a flaky test keeps its fix limit")
        self.assertEqual((s["result"], s["fix_cycles"]), ("REVIEW", 1), s["detail"])
        self.assertIn("fix limit reached", s["pending"])

    def test_ac_014_a_sibling_s_fix_does_not_close_the_wave_of_the_one_that_waits(self):
        repo = Repo(MANIFEST)
        self.addCleanup(repo.cleanup)
        repo.run("open-stage", "1")
        repo.run("close-stage", "1", "WP-01=done", "WP-02=blocker")

        def wave():
            return json.loads((repo.dir / ".claude/state/ledger.json").read_text(encoding="utf-8"))["_stages"]["1"]
        for state, closed in (("WP-01=done@1", "REVIEW"), ("WP-02=done@1", "OK")):
            repo.run("open-stage", "1")
            r = repo.run("close-stage", "1", state, "--fix")
            self.assertIn("RESULT: OK", r.stdout, r.stdout + r.stderr)
            self.assertTrue(wave().startswith(closed), wave())

    def test_ac_013_the_builder_that_waits_keeps_its_output_closed(self):
        import build_output
        manifest = {"acceptance": {"build": {"by": "WP-02", "outputs": ["dist/"], "sources": ["src/"]}},
                    "work_packages": [{"id": "WP-01", "wave": 1}, {"id": "WP-02", "wave": 1}]}
        for state, writes in (("blocker", 0), ("done", 1)):
            with mock.patch.object(core, "ledger_read", lambda: {"WP-02": {"state": state}}), \
                    mock.patch.object(build_output, "_write") as write:
                build_output.wave_closed(manifest, "1")
                self.assertEqual(write.call_count, writes, state)

    def test_ac_014_a_blocker_that_nobody_can_settle_stops(self):
        nobody = "; WP-03 asks for a change in a file of no finished package"
        for name, detail in (("a defect of the plan stops the run", ""), ("a file nobody owns stops the run", nobody),
                             ("a file of its own stops the run", nobody),
                             ("no fix left for the owner stops the run",
                              "; WP-03 asks for a change in src/a.py, of WP-01"),
                             ("a write outside the zone stops the run", "")):
            with self.subTest(name):
                s = handed(name)
                self.assertEqual((s["result"], s["failed_stage"], s["detail"]), ("REVIEW", "wave 2", STOPPED + detail))
                self.assertEqual((fixes(s), s["handed_over"]), ([], []))
                self.assertEqual(run_history.stop_code(s), "wave-blocked")

    def test_ac_014_a_package_of_a_later_wave_or_another_blocker(self):
        s = handed("a file of a later wave stops the run")
        self.assertEqual((s["failed_stage"], fixes(s)), ("wave 1", []))
        self.assertTrue(s["detail"].endswith("; WP-02 asks for a change in a file of no finished package"), s["detail"])
        s = handed("another package blocked by something else stops the run")
        self.assertEqual((s["failed_stage"], fixes(s)), ("wave 1", []))
        self.assertNotIn("WP-01 asks", s["detail"])

    def test_ac_014_an_owner_that_does_not_make_it(self):
        s = handed("an owner that is blocked stops the run")
        self.assertEqual((s["result"], s["failed_stage"], s["fix_cycles"]), ("REVIEW", "wave 2", 1))
        self.assertEqual(s["detail"], f"{STOPPED}; WP-01 did not make the change WP-03 asked for")
        self.assertNotIn("open-stage 2 --only WP-03", s["gates"])

    def test_ac_014_a_package_blocked_again(self):
        s = handed("a package blocked again stops the run")
        self.assertEqual((s["result"], s["failed_stage"], s["fix_cycles"]), ("REVIEW", "wave 2", 1))
        self.assertTrue(s["detail"].startswith(STOPPED), s["detail"])
        self.assertEqual(fixes(s), ["implementer:WP-01 (fix)"])

    def test_ac_013_the_budget_counts_what_is_still_to_run(self):
        s = handed("the exact budget goes on")
        self.assertEqual(s["result"], "OK", s["detail"])
        s = handed("a budget one call short stops the run")
        self.assertEqual((s["result"], s["failed_stage"]), ("REVIEW", "budget"))

    def test_ac_014_the_feedback_report_takes_the_word(self):
        self.assertIn("package", stop_reasons.SAID)
        self.assertIn("owner_change", installer.INSTALL_BIN.split())

    def test_ac_014_the_owners_of_a_text(self):
        plan = {"owners": {"WP-01": ["src/a.py"], "WP-02": ["src/b/"], "WP-03": ["src/c.py"]}, "root": "/r",
                "wave_of": {"WP-01": 1, "WP-02": 2, "WP-03": 2}}

        def owners(text, wp="WP-03", **reports):
            asks = {"status": "BLOCKED", "blocker": {"in": "package", "missing": text}}
            return owner_change.finished_owners(wp, 2, {**reports, wp: asks}, plan)
        self.assertEqual(owners("/r/SRC/a.py and src/c.py"), {"WP-01": ["src/a.py"]})
        self.assertEqual(owners("src/a.py and src/b/x.py"), {}, "WP-02 has no report")
        asks = {"WP-03": {"status": "BLOCKED", "blocker": {"in": "package", "missing": "src/b/x.py"}}}
        self.assertEqual(owner_change.finished_owners("WP-03", 2, asks, plan, before=["WP-02"]), {"WP-02": ["src/b/"]})
        self.assertEqual(owners("src/a.py, src/b/x.py", **{"WP-02": {"status": "DONE"}}),
                         {"WP-01": ["src/a.py"], "WP-02": ["src/b/"]})
        for odd in (None, {}, {"status": "BLOCKED"}, {"status": "BLOCKED", "blocker": "x"},
                    {"status": "BLOCKED", "blocker": {"in": "package", "missing": " "}},
                    {"status": "DONE", "blocker": {"in": "package", "missing": "x"}}):
            self.assertFalse(owner_change.asks_package(odd), odd)


class RedTests(unittest.TestCase):
    def test_ac_015_a_minor_defect_with_a_red_test_is_fixed(self):
        s = red("a minor defect goes to its package")
        self.assertEqual((s["result"], fixes(s)), ("OK", ["implementer:WP-02 (fix)"]), s["detail"])

    def test_ac_015_only_once(self):
        s = red("a minor defect still red after its fix is left to a person")
        self.assertEqual((s["result"], fixes(s)), ("REVIEW", ["implementer:WP-02 (fix)"]))
        self.assertIn("red test", s["pending"])

    def test_ac_015_a_package_that_cannot_fix_it_says_why_and_takes_others(self):
        s = red("a package says why it cannot fix a minor defect")
        self.assertEqual((s["result"], fixes(s)), ("REVIEW", [FIXED]))
        self.assertEqual([b[2] for b in s["blocked_fixes"]], ["src/x.py must change, and nobody owns it"])
        s = red("a package that could not fix a minor defect still fixes a serious one")
        self.assertEqual((s["result"], fixes(s), s["blocked_fixes"]), ("OK", [FIXED] * 2, []), s["detail"])

    def test_ac_015_it_takes_no_attempt_from_a_serious_one(self):
        s = red("a minor defect takes no attempt from a serious one")
        self.assertEqual((s["result"], fixes(s)), ("OK", [FIXED] * 2), s["detail"])
        self.assertNotIn("This is attempt", s["prompts"]["implementer:WP-02 (fix)#2"])

    def test_ac_015_a_fix_that_fails_does_not_stop_the_run(self):
        s = red("a package whose fix of a minor defect lacks context does not stop the run")
        self.assertEqual((s["result"], s["failed_stage"], fixes(s)), ("REVIEW", None, [FIXED]), s["detail"])
        self.assertEqual([b[2] for b in s["blocked_fixes"]], ["its fix gave NEEDS_CONTEXT"])
        self.assertEqual(pipeline_parts.wave_states(["WP-01", "WP-02"], [None, None], {}, ["WP-01"]),
                         ["WP-01=done@1", "WP-02=error@1"])

    def test_ac_015_new_names_do_not_start_more_cycles(self):
        s = red("a minor defect with another name gets no second fix")
        self.assertEqual((s["result"], s["failed_stage"], fixes(s)), ("REVIEW", None, [FIXED]), s["detail"])

    def test_ac_015_the_short_answer_says_that_the_tests_were_read(self):
        self.assertIn("report", seq_short.KEPT)

    def test_ac_015_the_others_get_no_fix(self):
        for name in ("a design defect gets no fix", "a minor defect with no red test gets no fix",
                     "a minor defect with no report of the tests gets no fix",
                     "a minor defect of no package gets no fix", "a minor defect does not break the budget"):
            with self.subTest(name):
                s = red(name)
                self.assertEqual(fixes(s), [])
                self.assertNotEqual(s["failed_stage"], "budget")

    def test_ac_016_the_whole_verification_owed_runs(self):
        s = red("the whole verification owed runs and passes", UNTIL)
        i = max(n for n, g in enumerate(s["gates"]) if g.startswith("close-stage qa"))
        self.assertEqual(s["gates"][i:], ["close-stage qa QA=pass --end", *FULL])
        self.assertEqual((s["result"], s["failed_stage"], s["detail"]), ("REVIEW", None, None))

    def test_ac_016_it_fails_only_on_the_red_test(self):
        s = red("the whole verification fails only on them", UNTIL)
        self.assertEqual((s["result"], s["failed_stage"]), ("REVIEW", None))
        self.assertEqual(s["gates"][-2:], ["verify --no-acceptance", "verify --rest"], "and QA does not run again")
        self.assertEqual([k["line"] for k in s["qa_known_failures"]], ["FAILED qa/test_d2.py::test_d2"])
        self.assertNotIn("no full verification", s["detail"] or "")
        self.assertIn("acceptance passes", s["detail"])

    def test_ac_016_with_no_report_it_ends_and_says_so(self):
        s = red("with no report nobody can tell what else fails", UNTIL)
        self.assertEqual((s["result"], s["failed_stage"], fixes(s)), ("REVIEW", None, [FIXED]))
        self.assertEqual(s["agents"].count("qa:qa (test repair)"), 0)
        self.assertIn("no full verification", s["detail"])

    def test_ac_016_another_phase_or_no_answer(self):
        s = red("another phase that fails goes to its package", UNTIL)
        self.assertEqual(fixes(s), ["implementer:WP-01 (fix)", FIXED])
        s = red("a whole verification that gives no answer stops the run", UNTIL)
        self.assertEqual((s["result"], s["failed_stage"]), ("REVIEW", "verification"))

    def test_ac_016_what_they_cut_is_looked_at_too(self):
        for name, whole in (("what they cut fails too", False), ("what they cut passes", True),
                            ("what they cut is lost", False),
                            ("the build that fails on them runs nothing else", False)):
            with self.subTest(name):
                s = red(name, UNTIL)
                self.assertEqual((s["result"], s["failed_stage"], fixes(s)), ("REVIEW", None, [FIXED]))
                self.assertEqual("no full verification" in s["detail"], not whole, s["detail"])

    def test_ac_016_it_runs_out_of_time(self):
        s = red("the whole verification runs out of time after them", UNTIL)
        self.assertEqual((s["result"], s["failed_stage"], s["verifications"]["full"]), ("REVIEW", None, 2))
        self.assertIn("no full verification", s["detail"])

    def test_ac_016_it_fails_on_something_else(self):
        s = red("the whole verification fails on a package too", UNTIL)
        self.assertEqual((s["result"], fixes(s)), ("REVIEW", ["implementer:WP-01 (fix)", "implementer:WP-02 (fix)"]))

    def test_ac_016_not_when_something_else_holds_the_run(self):
        s = red("another open item does not pay for it", UNTIL)
        self.assertEqual(s["verifications"]["full"], 1)
        self.assertIn("no full verification", s["detail"])


@FLOW_REPO_ONLY
class ReleaseTests(unittest.TestCase):
    def test_ac_017_the_release(self):
        notes = upgrade_notes.NOTES["2.49.0"]
        self.assertTrue(any(n.startswith("feat:") and "#377" in n for n in notes))
        self.assertTrue(any(n.startswith("fix:") and "#378" in n for n in notes))
        for path in ("docs/how-it-works.md", ".claude/agents/implementer.md"):
            self.assertIn('`in: "package"`', (ROOT / path).read_text(encoding="utf-8"), path)


if __name__ == "__main__":
    unittest.main()

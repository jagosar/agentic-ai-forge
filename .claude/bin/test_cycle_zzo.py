"""Acceptance tests of design 0104: a wrong acceptance test no longer stops a fix wave (issue 338), and the receipt
counts the verifications that ran (issue 339).
Docs: docs/architecture/0104-fix-wave-tests.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_zzo.py
"""
import json
import sys
import unittest
from pathlib import Path

BIN = Path(__file__).resolve().parent
sys.path.insert(0, str(BIN))
import core  # noqa: E402
import pipeline_parts  # noqa: E402
import receipt  # noqa: E402
import run_history  # noqa: E402
import test_pipeline  # noqa: E402

ROOT = BIN.parents[1]
FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
REPAIR = "test-author:test-author (repair)"
FIX_STOPPED = "the fix ended with blockers or writes outside ownership"
NOT_REPAIRED = "the test-author could not repair the acceptance tests"
OPEN = "open-stage acceptance"


def run(name, **changes):
    decl = next(d for d in json.loads((BIN / "conformance.json").read_text(encoding="utf-8"))["scenarios"]
                if d["name"] == name)
    return test_pipeline.run_scenario({**decl, **changes})


def entry(wave, wps, cycle, status="DONE"):
    return {"wave": wave, "wps": wps, "test_author": status, "fix_cycle": cycle}


class RepairTests(unittest.TestCase):
    def test_ac_001_the_test_is_repaired_and_the_run_goes_on(self):
        s = run("a fix wave blocked by the acceptance tests is repaired")
        self.assertEqual((s["result"], s["failed_stage"], s["fix_cycles"]), ("OK", None, 1), s["detail"])
        self.assertEqual(s["acceptance_repairs"], [entry(1, ["WP-02"], 1)])
        self.assertEqual(s["agents"].count("implementer:WP-02 (fix)"), 1, "the package does not run again")
        self.assertTrue([a for a in s["agents"] if a.startswith("qa")])
        gates = s["gates"]
        closed = gates.index("close-stage 1 WP-02=done@1 --fix")
        after = gates[closed + 1:]
        self.assertEqual(after[0:2], [OPEN, "close-stage acceptance AT=done"])
        self.assertTrue(after[2].startswith("verify"), after)

    def test_ac_001_two_waves_one_call_after_the_last(self):
        s = run("two packages of two waves of a fix cycle are repaired in one call")
        self.assertEqual((s["result"], s["acceptance_repairs"]), ("OK", [entry(2, ["WP-02", "WP-03"], 1)]), s["detail"])
        self.assertEqual(s["agents"].count(REPAIR), 1)
        last = s["gates"].index("close-stage 2 WP-03=done@1 --fix")
        self.assertEqual((s["gates"].count(OPEN), s["gates"][last + 1:].count(OPEN)), (2, 1), "wave 0's, and this one")
        prompt = next(p for k, p in s["prompts"].items() if k.startswith(REPAIR))
        self.assertTrue("dies in its double" in prompt and "another address" in prompt, prompt)

    def test_ac_001_a_test_repaired_after_the_review_goes_to_a_person(self):
        """The re-review and QA read the packages' diffs, not the test-author's: nobody would judge that change."""
        decl = "a split part blocked by the acceptance tests goes on"
        self.assertEqual((run(decl)["result"], run(decl)["pending"]), ("OK", ["needs validation"]))
        item = pipeline_parts.repaired_item("WP-01")
        self.assertEqual((item["type"], item["wp"], "severity" in item), ("needs validation", "WP-01", False))
        native = (ROOT / ".claude/workflows/agentic-implement.js").read_text(encoding="utf-8")
        for key in ("kind", "claim", "fact", "how_to_check"):
            self.assertIn(f"{key}: '{item[key]}'", native)
        before = run("a fix wave blocked by the acceptance tests is repaired")
        self.assertEqual(before["pending"], [], "the full review comes after this repair")

    def test_ac_001_a_split_part_goes_on(self):
        s = run("a split part blocked by the acceptance tests goes on")
        self.assertEqual((s["result"], s["handed_over"]), ("OK", []), s["detail"])
        self.assertEqual(s["acceptance_repairs"], [entry(2, ["WP-01"], 1)])

    def test_ac_002_what_is_not_covered_stops_with_no_call(self):
        for name, stage in (("a repair in a fix cycle that does not fit the budget stops", "fix wave 1"),
                            ("a package waits for its tests while a later wave of the cycle stops", "fix wave 2"),
                            ("writes outside ownership in a fix wave are never repaired", "fix wave 1")):
            with self.subTest(name=name):
                s = run(name)
                self.assertEqual((s["result"], s["failed_stage"]), ("REVIEW", stage))
                self.assertTrue(s["detail"].startswith(FIX_STOPPED), s["detail"])
                self.assertEqual((s["acceptance_repairs"], s["agents"].count(REPAIR)), ([], 0))

    def test_ac_002_the_budget_at_its_edge(self):
        name = "a repair in a fix cycle at the exact budget goes on"
        s = run(name)
        self.assertEqual((s["result"], s["agent_calls"]), ("OK", 11), s["detail"])
        short = run(name, plan={"max_agent_calls": 10})
        self.assertEqual((short["result"], short["failed_stage"]), ("REVIEW", "fix wave 2"))
        self.assertLessEqual(short["agent_calls"], 10)

    def test_ac_002_a_repair_that_fails_stops_the_run(self):
        for name, status in (("a test-author that cannot repair in a fix cycle stops the run", "BLOCKER"),
                             ("a repair in a fix cycle whose close fails stops the run", "DONE")):
            with self.subTest(name=name):
                s = run(name)
                self.assertEqual((s["result"], s["failed_stage"], s["detail"]), ("REVIEW", "fix wave 1", NOT_REPAIRED))
                self.assertEqual(s["acceptance_repairs"], [entry(1, ["WP-02"], 1, status)])
        self.assertEqual(run_history.stop_code({"result": "REVIEW", "failed_stage": "fix wave 1",
                                                "detail": NOT_REPAIRED}), "acceptance-not-repaired")

    def test_ac_002_each_cycle_has_its_repair_and_the_cap_ends_them(self):
        s = run("a second fix cycle blocked by the acceptance tests has its own repair")
        self.assertEqual((s["result"], [r["fix_cycle"] for r in s["acceptance_repairs"]]), ("OK", [1, 2]), s["detail"])
        s = run("fixes that never leave the acceptance tests end at the cap")
        self.assertEqual((s["result"], s["fix_cycles"], len(s["acceptance_repairs"])), ("REVIEW", 2, 2))

    def test_ac_002_an_implement_wave_does_not_change(self):
        s = run("a wave blocked by the acceptance tests is repaired and resumed")
        self.assertEqual(s["acceptance_repairs"], [{"wave": 1, "wps": ["WP-02"], "test_author": "DONE"}])
        self.assertEqual(s["agents"].count("implementer:WP-02"), 2)


class ReceiptTests(unittest.TestCase):
    def count(self, **record):
        return receipt.build_receipt(record)["metrics"]["verifications"]

    def test_ac_003_the_count_is_the_engines(self):
        def ran(full, scoped):
            return {"mode": "full", "full": full, "scoped": scoped}
        self.assertEqual(self.count(verifications=ran(1, 0), verification_failures=[{}]), 1)
        self.assertEqual(self.count(verifications=ran(1, 1), verification_failures=[{}]), 2)
        self.assertEqual(self.count(verifications=ran(0, 0)), 0)
        self.assertEqual(self.count(verification_failures=[{}, {}]), 3, "a record with no count")
        self.assertEqual(self.count(verifications="odd"), 1)

    def test_ac_003_a_run_that_stops_in_its_fix_made_one(self):
        s = run("a repair in a fix cycle that does not fit the budget stops")
        self.assertEqual(self.count(verifications=s["verifications"], verification_failures=[{}]), 1)


@FLOW_REPO_ONLY  # it reads this repository's docs and release files
class ReleaseTests(unittest.TestCase):
    def test_ac_004_the_texts_and_the_release(self):
        import upgrade
        bullet = next(x for x in (ROOT / ".claude/commands/implement.md").read_text(encoding="utf-8").splitlines()
                      if "`acceptance_repairs`" in x)
        works = next(x for x in (ROOT / "docs/how-it-works.md").read_text(encoding="utf-8").splitlines()
                     if x.startswith("- **Acceptance repair (`acceptance_repairs`):**"))
        for text in (bullet, works):
            self.assertIn("`fix_cycle`", text)
            self.assertNotIn("never in a fix wave", text)
        notes = upgrade.NOTES["2.45.1"]
        self.assertEqual(upgrade.bump_problems("2.45.1", "2.45.0", notes), [])
        self.assertTrue("#338" in " ".join(notes) and "#339" in " ".join(notes))


if __name__ == "__main__":
    unittest.main()

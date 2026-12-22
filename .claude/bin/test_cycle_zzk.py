"""Acceptance tests of design 0099 (package I of #244): a blocked part of a split finding is handed over (issue
332) and the cost of the review is recorded (334).
Docs: docs/architecture/0099-split-parts.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_zzk.py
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
import test_pipeline  # noqa: E402
from findings import split_by_owner, with_fingerprints  # noqa: E402

ROOT = BIN.parents[1]
FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
OWNERS = {"WP-01": ["src/a.py"], "WP-02": ["src/b/"], "WP-03": ["src/c.py"]}


def run(name):
    decl = next(d for d in json.loads((BIN / "conformance.json").read_text(encoding="utf-8"))["scenarios"]
                if d["name"] == name)
    return test_pipeline.run_scenario(decl)


class SplitTests(unittest.TestCase):
    def split(self, evidence, fix, file="src/a.py", wp="WP-01"):
        finding = {"axis": "spec", "tier": "floor", "rule": "", "wp": wp, "file": file, "problem": "P",
                   "evidence": evidence, "fix": fix}
        return [f["wp"] for f in split_by_owner(with_fingerprints([finding]), OWNERS, "")]

    def test_ac_001_the_files_the_fix_names_decide_and_not_those_of_the_evidence(self):
        self.assertEqual(self.split("entry() in src/b/goback.py finds nothing", "change src/a.py"), ["WP-01"])
        self.assertEqual(self.split("see src/b/goback.py", "change src/c.py too"), ["WP-01", "WP-03"])

    def test_ac_001_a_fix_that_names_no_file_leaves_it_to_the_evidence(self):
        for fix in ("one named constant", "", "change other/x.py"):
            with self.subTest(fix=fix):
                self.assertEqual(self.split("src/a.py:3 and src/c.py:7", fix), ["WP-01", "WP-03"])

    def test_ac_001_a_path_of_file_always_gives_its_part(self):
        self.assertEqual(self.split("e", "change src/a.py", file="src/a.py, src/c.py"), ["WP-01", "WP-03"])

    def test_ac_001_the_engines_give_no_part_either(self):
        s = run("a fix that names its file gives no part to what the evidence mentions")
        self.assertEqual([a for a in s["agents"] if a.endswith("(fix)")], ["implementer:WP-03 (fix)"])


class HandOverTests(unittest.TestCase):
    def test_ac_002_a_blocked_part_goes_to_its_sibling_of_a_later_wave(self):
        s = run("a blocked split part is handed over to its sibling")
        self.assertEqual((s["result"], s["fix_cycles"]), ("OK", 1), s["detail"])
        self.assertIn("implementer:WP-03 (fix)", s["agents"])
        [record] = s["handed_over"]
        self.assertEqual((record["wp"], record["to"], record["fix_cycle"]), ("WP-01", ["WP-03"], 1))
        self.assertEqual(record["blocker"]["missing"], "the fix is in src/c.py")
        self.assertEqual(len(record["findings"]), 1)
        self.assertIn("close-stage 1 WP-01=done@1 --fix", " ".join(s["gates"]))

    def test_ac_002_only_the_reviewer_closes_the_part(self):
        s = run("a handed over part the reviewer keeps open stops the run")
        self.assertEqual((s["result"], s["failed_stage"], s["fix_cycles"]), ("REVIEW", "fix wave 1", 2), s["detail"])
        self.assertEqual(len(s["handed_over"]), 1, "alone, it has no sibling")

    def test_ac_002_what_is_not_a_part_with_a_sibling_stops_the_run_as_before(self):
        for name, stage in (("a blocked split part whose sibling is blocked too stops the run", "fix wave 2"),
                            ("a split part blocked by the acceptance tests stops the run", "fix wave 1"),
                            ("a blocked package with a defect of its own is not handed over", "fix wave 1")):
            with self.subTest(name=name):
                s = run(name)
                self.assertEqual((s["result"], s["failed_stage"]), ("REVIEW", stage))

    def test_ac_002_the_rule(self):
        original, part = {"fingerprint": "F1"}, {"fingerprint": "F2", "split_from": "F1"}
        other = {"fingerprint": "F3", "split_from": "F1"}
        blocked = {"status": "BLOCKED", "blocker": {"in": "code"}}
        flaky = {"status": "BLOCKED", "blocker": {"in": "flaky", "options": ["x3: passed"]}}
        done = {"status": "DONE"}
        by = {"WP-01": [part], "WP-02": [other], "WP-03": [original]}

        def ask(wps, reports, gone=(), defects=by):
            return pipeline_parts.handed_over(defects, wps, reports, set(gone))
        self.assertEqual(ask(["WP-01"], [blocked]), {"WP-01": ["WP-02"]})
        self.assertEqual(ask(["WP-01", "WP-02"], [blocked, done]), {"WP-01": ["WP-02"]})
        self.assertEqual(ask(["WP-01", "WP-02"], [blocked, blocked]), {"WP-01": ["WP-03"], "WP-02": ["WP-03"]})
        self.assertEqual(ask(["WP-02"], [blocked], gone=["WP-01"]), {"WP-02": ["WP-03"]})
        self.assertEqual(ask(["WP-03"], [blocked], gone=["WP-01"]), {}, "the original is not a part")
        for report in (None, done, flaky, {"status": "NEEDS_CONTEXT"}, {"status": "BLOCKED", "blocker": None}):
            with self.subTest(report=report):
                wanted = {"WP-01": ["WP-02"]} if report == {"status": "BLOCKED", "blocker": None} else {}
                self.assertEqual(ask(["WP-01"], [report]), wanted)
        mixed = {"WP-01": [part, {"fingerprint": "F9"}], "WP-03": [original]}
        self.assertEqual(ask(["WP-01"], [blocked], defects=mixed), {}, "one defect is its own")
        self.assertEqual(ask(["WP-01"], [blocked], defects={"WP-01": [part]}), {}, "no sibling in this cycle")


class ReviewCostTests(unittest.TestCase):
    def test_ac_003_the_groups_and_the_calls_are_recorded(self):
        s = run("a review of six packages is split in two groups")
        self.assertEqual(s["review_cost"], {"groups": [{"wps": 4, "lines": 400}, {"wps": 2, "lines": 200}], "calls": 4})

    def test_ac_003_verifiers_and_re_reviews_count(self):
        s = run("a blocked split part is handed over to its sibling")
        asked = [a for a in s["agents"] if a.split(":")[0] in ("reviewer", "standards-reviewer", "verifier")]
        self.assertGreater(len(asked), 2)
        self.assertEqual(s["review_cost"]["calls"], len(asked))

    def test_ac_003_the_receipt_shows_it(self):
        cost = {"groups": [{"wps": 4, "lines": 400}, {"wps": 2, "lines": 200}], "calls": 9}
        metrics = receipt.build_receipt({"review_cost": cost})["metrics"]
        self.assertEqual((metrics["review_groups"], metrics["review_group_lines"], metrics["review_calls"]),
                         (2, [400, 200], 9))
        self.assertIsNone(receipt.build_receipt({})["metrics"]["review_groups"])

    def test_ac_002_the_receipt_names_what_was_handed_over(self):
        record = [{"wp": "WP-01", "to": ["WP-03"]}]
        self.assertEqual(receipt.build_receipt({"handed_over": record})["risks"]["handed_over"], record)


class ReleaseTests(unittest.TestCase):
    @FLOW_REPO_ONLY  # it reads this repository's release files
    def test_ac_004_the_notes_name_the_issues(self):
        import upgrade
        self.assertEqual(upgrade.bump_problems("2.42.0", "2.41.0", upgrade.NOTES["2.42.0"]), [])
        for issue in ("#332", "#334"):
            self.assertIn(issue, " ".join(upgrade.NOTES["2.42.0"]))


if __name__ == "__main__":
    unittest.main()

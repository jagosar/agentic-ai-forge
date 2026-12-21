"""Acceptance tests of design 0095 (package E of #244): the acceptance and QA test repairs run next to the package fix
cycle (issue 315), a large review is split into groups of packages on both axes (issue 317), a docs skip records its
reason (issue 316), and the failure-path check leaves a trace (issue 318). Docs: docs/architecture/0095-package-e.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_zzg.py
"""
import json
import re
import sys
import unittest
from pathlib import Path

BIN = Path(__file__).resolve().parent
sys.path.insert(0, str(BIN))
import core  # noqa: E402
import findings  # noqa: E402
import lint_scan  # noqa: E402
import pipeline_parts  # noqa: E402
import pipeline_repair  # noqa: E402
import test_pipeline  # noqa: E402
from test_agentic import MANIFEST, Repo  # noqa: E402
from test_install import commit  # noqa: E402

ROOT = BIN.parents[1]
FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
SPEC = json.loads((BIN.parent / "workflows" / "pipeline-spec.json").read_text(encoding="utf-8"))
JS = (BIN.parent / "workflows" / "agentic-implement.js").read_text(encoding="utf-8")
BLOCKING = ("critical", "high")


def text(path):
    return Path(path).read_text(encoding="utf-8")


def run(name):
    decl = next(d for d in json.loads(text(BIN / "conformance.json"))["scenarios"] if d["name"] == name)
    return test_pipeline.run_scenario(decl)


def entries(*lines):
    return [{"wp": f"WP-{n:02d}", "path": f"r/WP-{n:02d}.diff", "lines": x} for n, x in enumerate(lines, 1)]


class SideRepairTests(unittest.TestCase):
    def test_ac_001_an_acceptance_finding_beside_a_package_defect_goes_to_the_test_author(self):
        s = run("an acceptance-file finding beside a package defect goes to the test-author in the same fix")
        gates = s["gates"]
        close = gates.index("close-stage acceptance AT=done@1 --fix")
        prompt = s["prompts"]["test-author:test-author (lint repair)#1"]
        self.assertIn("Lint or security findings", prompt)
        self.assertIn("F401", prompt)
        self.assertNotIn("test_ac_001", prompt)
        fix_wave = next(i for i, g in enumerate(gates) if g.startswith("close-stage 1 ") and "--fix" in g)
        self.assertLess(close, fix_wave, gates)
        self.assertIn("test-author:test-author (lint repair)", s["agents"])
        self.assertEqual([r["files"] for r in s["at_test_repairs"]], [["acceptance/test_a.py"]])
        self.assertEqual((s["fix_cycles"], s["result"]), (1, "OK"))
        between = gates[close:fix_wave]
        self.assertFalse([g for g in between if g.startswith("verify")], gates)

    def test_ac_001_a_failing_acceptance_test_beside_a_package_defect_waits_for_the_fix(self):
        s = run("a failing acceptance test beside a package defect waits for the fix")
        gates = s["gates"]
        fix_wave = next(i for i, g in enumerate(gates) if g.startswith("close-stage 1 ") and "--fix" in g)
        old = gates.index("close-stage acceptance AT=done@1 --expect green --fix")
        self.assertLess(fix_wave, old, gates)
        self.assertEqual((len(s["at_test_repairs"]), s["result"]), (1, "OK"))

    def test_ac_001_the_side_repair_runs_once_per_run(self):
        s = run("the side repair of acceptance tests runs once per run")
        self.assertEqual((len(s["at_test_repairs"]), s["fix_cycles"], s["result"]), (1, 2, "OK"))

    def test_ac_001_a_side_repair_never_starves_the_fix_cycle(self):
        s = run("a side repair that would starve the fix cycle is skipped")
        self.assertEqual((s["at_test_repairs"], s["fix_cycles"], s["result"]), ([], 1, "OK"))

    def test_ac_001_a_lint_finding_in_a_qa_test_beside_a_package_defect_goes_to_qa(self):
        s = run("a QA-test finding beside a package defect goes to QA in the same fix")
        self.assertIn("qa:qa (lint repair)", s["agents"])
        self.assertEqual([r["files"] for r in s["qa_test_repairs"]], [["qa/test_x.py"]])
        self.assertEqual((s["fix_cycles"], s["result"]), (1, "OK"))

    def test_ac_001_a_missing_symbol_or_a_failing_test_is_no_side_finding(self):
        files = ["acceptance/a_test.go"]
        for line in ("lint: acceptance/a_test.go:3:2: undefined: pkg.ParseLink (typecheck)",
                     "tests: FAILED acceptance/a_test.go::TestX", "lint: src/a.go:1:1: G304 file inclusion"):
            with self.subTest(line=line):
                self.assertIsNone(pipeline_parts.side_findings({"files": files, "lines": [line]}))
        self.assertIsNone(pipeline_parts.side_findings(None))
        self.assertIn(lint_scan.MISSING_SYMBOL_RE.pattern.split("|")[-1].rstrip(")\\b"), JS)
        for word in re.findall(r"[A-Z]+\d+|[a-z]+(?: [a-z]+)+", lint_scan.MISSING_SYMBOL_RE.pattern):
            self.assertIn(word, JS)

    def test_ac_001_a_close_that_refuses_the_changes_is_seen_whatever_the_agent_reports(self):
        for output in ("OUTSIDE OWNERSHIP (no owner):\n  src/a.py", "CONTENT NOT ALLOWED: a secret"):
            self.assertTrue(pipeline_parts.close_refused(output))
        self.assertFalse(pipeline_parts.close_refused("AT: blocker"))


class GroupedReviewTests(unittest.TestCase):
    def test_ac_002_review_groups_close_at_four_packages_or_1500_lines(self):
        self.assertEqual([len(g) for g in pipeline_parts.review_groups(entries(*[100] * 6))], [4, 2])
        groups = pipeline_parts.review_groups(entries(1000, 600, 2000, 10))
        self.assertEqual([[e["lines"] for e in g] for g in groups], [[1000], [600], [2000], [10]])
        self.assertEqual(pipeline_parts.review_groups([]), [[]])
        one = pipeline_parts.review_groups(entries(10, 10))
        self.assertEqual(pipeline_parts.group_suffix(one, one[0]), "")

    def test_ac_002_a_tight_budget_joins_groups_and_the_first_one_takes_the_unowned_files(self):
        joined = pipeline_parts.review_groups(entries(1000, 1000, 1000, 1000), 2)
        self.assertEqual([[e["wp"] for e in g] for g in joined], [["WP-01", "WP-02"], ["WP-03", "WP-04"]])
        self.assertIn("belong to no package", pipeline_parts.group_suffix(joined, joined[0]))
        self.assertNotIn("belong to no package", pipeline_parts.group_suffix(joined, joined[1]))

    def test_ac_002_merge_reviews_keeps_every_group_s_findings(self):
        a = {"status": "PASS", "findings": [{"wp": "WP-01"}], "diffs_read": ["a"], "needs_validation": []}
        b = {"status": "FAIL", "findings": [{"wp": "WP-05"}], "diffs_read": ["b"], "failure_paths": [{"read": "ssh"}]}
        merged = pipeline_parts.merge_reviews([a, b])
        self.assertEqual(([f["wp"] for f in merged["findings"]], merged["diffs_read"], merged["status"]),
                         (["WP-01", "WP-05"], ["a", "b"], "FAIL"))
        self.assertEqual(merged["failure_paths"], [{"read": "ssh"}])

    def test_ac_002_a_review_of_six_packages_runs_two_groups_per_axis(self):
        s = run("a review of six packages is split in two groups")
        for label in ("reviewer:reviewer (group 1)", "reviewer:reviewer (group 2)",
                      "standards-reviewer:standards-reviewer (group 1)",
                      "standards-reviewer:standards-reviewer (group 2)"):
            self.assertIn(label, s["agents"])
        second = s["prompts"]["reviewer:reviewer (group 2)#1"]
        self.assertIn('["WP-05","WP-06"]', second)
        self.assertNotIn("WP-01", second)
        plain = run("happy path")
        self.assertIn("reviewer:reviewer", plain["agents"])
        self.assertNotIn("review only", plain["prompts"]["reviewer:reviewer#1"])


    def test_ac_002_a_group_re_reads_only_its_own_diffs_and_every_concern_is_shown_once(self):
        s = run("a grouped review re-reads only its group's diffs")
        self.assertIn("the retry loop may spin", s["prompts"]["reviewer:reviewer (group 1)#1"])
        self.assertNotIn("the retry loop may spin", s["prompts"]["reviewer:reviewer (group 2)#1"])
        again = [k for k in s["prompts"] if "(unread diffs)" in k]
        self.assertEqual(again, ["reviewer:reviewer (group 2) (unread diffs)#1"])
        self.assertIn("WP-07.diff", s["prompts"][again[0]])
        self.assertNotIn("WP-02.diff", s["prompts"][again[0]])

    def test_ac_002_the_budget_counts_the_groups(self):
        self.assertEqual([pipeline_parts.review_calls(n) for n in (1, 3, 4, 5, 13)], [2, 2, 2, 4, 8])

    def test_ac_002_the_shared_templates_gain_no_placeholder(self):
        for name in ("reviewer", "standards_reviewer"):
            self.assertNotIn("{group}", SPEC["prompts"][name])


class DocsSkipTests(unittest.TestCase):
    def test_ac_003_the_skip_reason_names_what_blocks(self):
        unread = [{"type": "review unread", "severity": "high"}]
        self.assertEqual(findings.docs_skip_reason([], "PASS", unread, BLOCKING), "blocking pending: review unread")
        self.assertEqual(findings.docs_skip_reason([], "BLOCKER", [], BLOCKING), "QA blocker")
        self.assertIsNone(findings.docs_skip_reason([], "PASS", [], BLOCKING))

    def test_ac_003_a_run_held_by_review_coverage_records_why_docs_did_not_run(self):
        s = run("docs skipped on review coverage record why")
        self.assertEqual((s["result"], s["docs_skipped"]), ("REVIEW", "blocking pending: review unread"))
        self.assertNotIn("doc-updater:doc-updater", s["agents"])


class FailurePathTests(unittest.TestCase):
    def test_ac_004_the_review_index_counts_reads_from_outside_the_process(self):
        repo = Repo(MANIFEST)
        self.addCleanup(repo.cleanup)
        repo.write("src/a.py", "a = 1\n")
        commit(repo.dir, "base")
        repo.write("src/a.py", "import subprocess\nout = subprocess.run(['ssh', 'x'])\n")
        r = repo.run("open-stage", "review")
        diffs = json.loads(r.stdout.strip().splitlines()[-1])["diffs"]
        self.assertEqual([(d["wp"], d["reads"]) for d in diffs], [("WP-01", 1)])

    def test_ac_004_no_verdict_on_external_reads_is_a_non_blocking_item(self):
        one, two = [{"wp": "WP-01", "reads": 2}], [{"wp": "WP-05", "reads": 10}]
        item = pipeline_parts.failure_path_item([one], [{"findings": []}])
        self.assertEqual((item["type"], item["reads"]), ("failure paths not recorded", 2))
        self.assertNotIn("severity", item)
        verdict = {"failure_paths": [{"read": "ssh", "verdict": "shows an error", "file": "src/a.py"}]}
        self.assertIsNone(pipeline_parts.failure_path_item([one], [verdict]))
        silent = pipeline_parts.failure_path_item([one, two], [verdict, {"failure_paths": []}])
        self.assertEqual(silent["reads"], 10, "one group's verdicts do not hide another's missing ones")
        self.assertIsNone(pipeline_parts.failure_path_item([[{"wp": "WP-01", "lines": 9}]], [{}]))
        self.assertIn("failure_paths", pipeline_repair.UNREAD_KEYS)
        s = run("failure paths not recorded")
        self.assertEqual((s["result"], s["pending"]), ("OK", ["failure paths not recorded"]))

    def test_ac_004_the_reviewer_returns_failure_paths(self):
        self.assertIn("failure_paths", text(BIN.parent / "agents" / "reviewer.md"))
        schema = SPEC["schemas"]["reviewer"]
        self.assertIn("failure_paths", schema["properties"])
        self.assertNotIn("failure_paths", schema["required"])
        self.assertIn("failure_paths", JS)


@FLOW_REPO_ONLY  # it reads this repository's docs and release files
class ReleaseTests(unittest.TestCase):
    def test_ac_005_release_2_39_0(self):
        plugin = json.loads(text(ROOT / ".claude-plugin" / "plugin.json"))
        self.assertGreaterEqual(tuple(int(n) for n in plugin["version"].split(".")), (2, 39, 0))
        import upgrade_notes
        notes = " ".join(upgrade_notes.NOTES["2.39.0"])
        for issue in ("315", "317", "316", "318"):
            self.assertIn(issue, notes)
        implement = text(BIN.parent / "commands" / "implement.md")
        for phrase in ("docs.skipped", "review.failure_paths"):
            self.assertIn(phrase, implement)


if __name__ == "__main__":
    unittest.main()

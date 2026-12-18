"""Acceptance tests of design 0094 (package D of #244, second part): a repo path named anywhere in the failure text of a
test no package owns reaches attribution (issue 310), each implementer's concern needs a verdict with evidence from
the Spec reviewer or goes to a person (issue 311), and the review's reads are presented (issue 307).
Docs: docs/architecture/0094-package-d-concerns.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_zzf.py
"""
import json
import sys
import unittest
from pathlib import Path

BIN = Path(__file__).resolve().parent
sys.path.insert(0, str(BIN))
import core  # noqa: E402
import pipeline_parts  # noqa: E402
import reports  # noqa: E402
import test_pipeline  # noqa: E402
import verification  # noqa: E402
from test_agentic import MANIFEST, PY, Repo  # noqa: E402

ROOT = BIN.parents[1]
FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
SPEC = json.loads((BIN.parent / "workflows" / "pipeline-spec.json").read_text(encoding="utf-8"))
JS = (BIN.parent / "workflows" / "agentic-implement.js").read_text(encoding="utf-8")
OWNED = "next/internal/e2e/ported/c51g3/a_test.go"
MESSAGE = f"=== RUN TestAC1598EveryServer\n  {OWNED} fails on an unmatched route"
NO_VERDICT = "a concern without a verdict goes to a person"


def text(path):
    return Path(path).read_text(encoding="utf-8")


def junit(name, message):
    esc = message.replace("&", "&amp;").replace("<", "&lt;").replace('"', "&quot;").replace("\n", "&#10;")
    return (f'<testsuite name="s" tests="1" failures="1"><testcase classname="e2e" name="{name}">'
            f'<failure message="{esc}">trace</failure></testcase></testsuite>\n')


def scenario(name):
    return next(d for d in json.loads(text(BIN / "conformance.json"))["scenarios"] if d["name"] == name)


class UnownedFailureTests(unittest.TestCase):
    def test_ac_001_paths_in_finds_a_path_named_without_a_position(self):
        tail = "; see C:\\repo\\next\\b.go:12, next/c.go:7, https://x.io/a.html and README"
        found = reports.paths_in(MESSAGE + tail)
        self.assertEqual(found, [OWNED])
        sentence = reports.paths_in("route check failed in next/internal/a_test.go.")
        self.assertEqual(sentence, ["next/internal/a_test.go"])

    def test_ac_001_a_path_with_a_failure_word_is_no_failure_line(self):
        self.assertEqual(verification.failure_lines(["at pkg/errors/handler_test.go", "at internal/fail/a.go:3"]), [])
        self.assertEqual(len(verification.failure_lines(["at Object.<anonymous> (x.js:1:2) error"])), 1)

    def verify(self, test_name):
        wps = [{"id": "WP-01", "wave": 1, "depends_on": [], "files": ["src/a.py"], "acs": ["AC-001"]},
               {"id": "WP-07", "wave": 1, "depends_on": [], "files": ["next/internal/e2e/ported/c51g3/"]}]
        manifest = dict(MANIFEST, work_packages=wps, verify={"tests": f"{PY} tests.py"},
                        reports={"tests": "report.xml"})
        repo = Repo(manifest)
        self.addCleanup(repo.cleanup)
        repo.write("tests.py", f"import sys\nopen('report.xml', 'w').write({junit(test_name, MESSAGE)!r})\n"
                   "print('1 failed')\nsys.exit(1)\n")
        repo.write("acc.py", "print('1 passed')\n")
        r = repo.run("verify")
        return json.loads(r.stdout.strip().splitlines()[-1])["suspects"]

    def test_ac_001_bare_paths_share_the_position_budget(self):
        many = "\n".join(f"next/internal/e2e/ported/c51g3/f{n}_test.go" for n in range(60))
        tests = [{"name": "AC-1598 EveryServer", "message": "x"}]
        lines = verification.with_positions(tests, {"AC-1598 EveryServer": reports.paths_in(many)}, [])
        self.assertEqual(len([x for x in lines if x.startswith("at ")]), verification.MAX_POSITION_LINES)

    def test_ac_001_a_repo_wide_check_names_the_package_that_owns_its_files(self):
        self.assertEqual(list(self.verify("AC-1598 EveryServer")), ["WP-07"])

    def test_ac_001_an_owned_test_gets_no_bare_paths(self):
        self.assertEqual(list(self.verify("AC-001 Thing")), ["WP-01"])


class ConcernVerdictTests(unittest.TestCase):
    PENDING = [pipeline_parts.concern_item("WP-01", "the loop may spin"),
               pipeline_parts.concern_item("WP-02", "79 rows may be wrong"),
               {"type": "needs validation", "source": "WP-02", "wp": "WP-02", "kind": "tests not run"},
               pipeline_parts.concern_item("WP-03", "the parser may drop a field")]

    def test_ac_002_concerns_get_ids_in_order(self):
        ids = pipeline_parts.concern_ids(self.PENDING)
        self.assertEqual([(c["id"], c["wp"]) for c in ids], [("C1", "WP-01"), ("C2", "WP-02"), ("C3", "WP-03")])

    def test_ac_002_a_concern_without_a_verdict_with_evidence_goes_to_a_person(self):
        verdicts = [{"id": "C1", "verdict": "confirmed", "evidence": "src/a.py:3"},
                    {"id": "C2", "verdict": "dismissed", "evidence": "src/a.py:12 bounds it"},
                    {"id": "C3", "verdict": "dismissed", "evidence": " "}]
        out = pipeline_parts.concern_verdicts(self.PENDING, verdicts, [{"wp": "WP-01", "problem": "spins"}])
        self.assertEqual([(p["type"], p.get("verdict")) for p in out],
                         [("concern", "confirmed"), ("concern", "dismissed"), ("needs validation", None),
                          ("needs validation", None)])
        self.assertEqual(out[2], self.PENDING[2])
        person = out[3]
        self.assertEqual((person["kind"], person["claim"], person["problem"], person["wp"], person["source"]),
                         ("concern", "the parser may drop a field", "the parser may drop a field", "WP-03", "reviewer"))
        self.assertNotIn("severity", person)
        self.assertEqual(len(pipeline_parts.concern_verdicts(self.PENDING, None)), 4)
        unbacked = pipeline_parts.concern_verdicts(self.PENDING, verdicts[:1])  # confirmed with no finding on WP-01
        self.assertEqual(unbacked[0]["type"], "needs validation")

    def test_ac_002_a_dollar_sign_in_a_concern_reaches_the_js_prompt_intact(self):
        self.assertIn("CONCERNS_PROMPT.replace('%s', () => ids)", JS)

    def test_ac_002_both_engines_send_unsettled_concerns_to_a_person(self):
        s = test_pipeline.run_scenario(scenario(NO_VERDICT))
        self.assertEqual((s["result"], s["pending"]), ("OK", ["needs validation"]))
        kept = test_pipeline.run_scenario(scenario("concerns go to pending and to the reviewer"))
        self.assertEqual(kept["pending"], ["concern"])
        prompt = kept["prompts"]["reviewer:reviewer#1"]
        self.assertIn('"id":"C1"', prompt)
        self.assertIn("concern_verdicts", prompt)

    def test_ac_002_the_reviewer_returns_concern_verdicts(self):
        self.assertIn("concern_verdicts", text(BIN.parent / "agents" / "reviewer.md"))
        schema = SPEC["schemas"]["reviewer"]
        self.assertIn("concern_verdicts", schema["properties"])
        self.assertNotIn("concern_verdicts", schema["required"])
        self.assertIn("concern_verdicts", JS)


@FLOW_REPO_ONLY  # it reads this repository's docs and release files
class PresentationTests(unittest.TestCase):
    def test_ac_003_the_review_s_reads_are_presented(self):
        implement = text(BIN.parent / "commands" / "implement.md")
        for phrase in ("review.diffs_read", "review unread", "concern_verdicts"):
            self.assertIn(phrase, implement)
        self.assertIn("review.diffs_read", text(ROOT / "docs" / "how-it-works.md"))

    def test_ac_004_release_2_38_0(self):
        plugin = json.loads(text(ROOT / ".claude-plugin" / "plugin.json"))
        self.assertGreaterEqual(tuple(int(n) for n in plugin["version"].split(".")), (2, 38, 0))
        import upgrade_notes
        notes = " ".join(upgrade_notes.NOTES["2.38.0"])
        for issue in ("310", "311", "307"):
            self.assertIn(issue, notes)


if __name__ == "__main__":
    unittest.main()

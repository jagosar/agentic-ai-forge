"""Acceptance tests of design 0086 (issue 269, lot 270): each QA gap carries the evidence QA checked, and the receipt
lists the gaps without it as unverified. AC-006 and AC-007 of docs/architecture/0086-lot-270-rest.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_zw.py
"""
import json
import sys
import unittest
from pathlib import Path

BIN = Path(__file__).resolve().parent
ROOT = BIN.parents[1]
sys.path.insert(0, str(BIN))
import core  # noqa: E402
import receipt  # noqa: E402

FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")


class GapTests(unittest.TestCase):
    def test_ac_006_gaps_without_evidence_are_unverified(self):
        qa = {"gaps": [{"gap": "the browser criteria run only with Chrome", "evidence": "build/run.ps1:12"},
                       {"gap": "Go-only mode skips the browser tests", "evidence": None},
                       {"gap": "no load test", "evidence": "  "}, "an old string gap"]}
        unverified = receipt.build_receipt({"qa": qa})["risks"]["qa_gaps_unverified"]
        self.assertEqual(unverified, ["Go-only mode skips the browser tests", "no load test", "an old string gap"])
        self.assertEqual(receipt.build_receipt({})["risks"]["qa_gaps_unverified"], [])

    def test_ac_006_the_schema_asks_for_evidence(self):
        spec = json.loads((ROOT / ".claude/workflows/pipeline-spec.json").read_text(encoding="utf-8"))
        item = spec["schemas"]["qa"]["properties"]["gaps"]["items"]
        self.assertEqual(sorted(item["required"]), ["evidence", "gap"])


@FLOW_REPO_ONLY  # it reads this repository's prompts, docs and release notes
class DocsTests(unittest.TestCase):
    def test_ac_007_prompts_docs_and_notes(self):
        qa = (ROOT / ".claude/agents/qa.md").read_text(encoding="utf-8")
        self.assertTrue([x for x in qa.splitlines() if x.startswith("- `gaps`:") and "unverified" in x])
        works = (ROOT / "docs/how-it-works.md").read_text(encoding="utf-8")
        for text in ("verify.lint", "agentic.py usage --run", "qa_gaps_unverified", "owns one new test file"):
            with self.subTest(text=text):
                self.assertIn(text, works)
        import upgrade
        notes = " ".join(upgrade.NOTES["2.30.0"])
        self.assertTrue(all(n in notes for n in ("264", "266", "268", "269")), notes)


if __name__ == "__main__":
    unittest.main()

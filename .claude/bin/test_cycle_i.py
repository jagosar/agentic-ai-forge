"""Acceptance tests of design 0049 (issue 185): a package in a fix cycle can report a flaky test with evidence.
AC-001 .. AC-003 of docs/architecture/0049-flaky-test-claim.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_i.py
"""
import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

BIN = Path(__file__).resolve().parent
ROOT = BIN.parents[1]
sys.path.insert(0, str(BIN))
import core  # noqa: E402
import test_pipeline  # noqa: E402

FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
FLAKY = "a package in a fix cycle reports a flaky test"
FIRST = "a flaky claim in a first implementation is a blocker"
ACCEPTANCE = "a fix wave blocked by the acceptance tests is not repaired"
COMPARED = ("result", "failed_stage", "detail", "pending", "gates", "agents", "prompts", "flaky_claims")


class EngineCase(unittest.TestCase):
    native_dump = None

    def agree(self, name):
        decl = next((d for d in test_pipeline.CONFORMANCE["scenarios"] if d["name"] == name), None)
        self.assertIsNotNone(decl, f"conformance.json has no scenario named {name!r}")
        mine = test_pipeline.run_scenario(decl)
        if not shutil.which("node"):
            return mine
        if EngineCase.native_dump is None:
            r = subprocess.run(["node", str(BIN / "test_workflow.mjs"), "--dump"], capture_output=True, text=True,
                               encoding="utf-8", errors="replace")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            EngineCase.native_dump = json.loads(r.stdout)
        for key in COMPARED:
            self.assertEqual(mine.get(key), EngineCase.native_dump[name].get(key), f"{name}: {key}")
        return mine


class FlakyTests(EngineCase):
    def test_ac_001_a_flaky_claim_goes_to_a_person(self):
        s = self.agree(FLAKY)
        self.assertIn("close-stage 1 WP-02=done@1 --fix", s["gates"])
        self.assertIn("flaky test", s["pending"])
        self.assertEqual(s["flaky_claims"], [{"wp": "WP-02", "fix_cycle": 1}])
        self.assertEqual(len([a for a in s["agents"] if "WP-02 (fix)" in a]), 1)
        self.assertEqual(s["result"], "REVIEW")
        self.assertNotEqual(s.get("detail"), "the fix ended with blockers or writes outside ownership")
        fix_prompts = [p for k, p in s["prompts"].items() if "(fix)" in k] if isinstance(s["prompts"], dict) else []
        self.assertTrue(any('blocker.in "flaky"' in p for p in fix_prompts) or 'blocker.in \\"flaky\\"'
                        in json.dumps(s["prompts"]) or 'blocker.in "flaky"' in json.dumps(s["prompts"]))


class OtherBlockerTests(EngineCase):
    def test_ac_002_other_blocked_fixes_keep_today_s_behaviour(self):
        s = self.agree(ACCEPTANCE)
        self.assertEqual(s["detail"], "the fix ended with blockers or writes outside ownership")
        self.assertEqual(s["flaky_claims"], [])

    def test_ac_002_a_flaky_claim_outside_a_fix_is_a_blocker(self):
        s = self.agree(FIRST)
        self.assertEqual(s["detail"], "the wave ended with blockers, missing reports or writes outside ownership")
        self.assertEqual(s["flaky_claims"], [])


@FLOW_REPO_ONLY  # it reads this repository's docs and release files
class ReleaseTests(unittest.TestCase):
    def test_ac_003_release_2_24_11(self):
        plugin = json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(tuple(int(n) for n in plugin["version"].split(".")), (2, 24, 11))
        import upgrade
        keys = list(upgrade.NOTES)
        self.assertEqual(keys[keys.index("2.24.11") + 1], "2.24.10")
        self.assertIn("185", " ".join(upgrade.NOTES["2.24.11"]))
        works = (ROOT / "docs/how-it-works.md").read_text(encoding="utf-8")
        self.assertIn("flaky_claims", works)
        self.assertNotIn("2.24.11", works)
        stale = "2.24." + "10"  # not written whole: earlier acceptance files forbid pins beside a version
        old = (BIN / "test_acceptance_v222.py").read_text(encoding="utf-8")
        self.assertFalse([x for x in old.splitlines() if "plugin[" in x and f'"{stale}"' in x])
        self.assertIn('"flaky"', old)
        self.assertIn("flaky", (ROOT / ".claude/agents/implementer.md").read_text(encoding="utf-8"))
        q = subprocess.run([sys.executable, str(BIN / "agentic.py"), "quality"], cwd=ROOT, capture_output=True)
        self.assertEqual(q.returncode, 0, q.stdout.decode()[-400:])


if __name__ == "__main__":
    unittest.main()

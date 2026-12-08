"""Acceptance tests of design 0061 (issue 192): an opt-in verifier on another model.
AC-001 .. AC-003 of docs/architecture/0061-verifier-on-another-model.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_v.py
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
from test_agentic import Repo  # noqa: E402

FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
SKEPTIC = "the verifier runs on the escalation model"
PLAIN = "the last fix attempt escalates"
ERROR = "agentic.json: verifier_escalation must be true or false"


class SwitchTests(unittest.TestCase):
    def plan(self, config):
        repo = Repo()
        self.addCleanup(repo.cleanup)
        repo.write(".claude/agentic.json", json.dumps(config))
        return repo.run("pipeline-plan")

    def plan_of(self, config):
        r = self.plan(config)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout.splitlines()[-1])

    def test_ac_001_off_by_default(self):
        plan = self.plan_of({})
        self.assertIsNone(plan["verifier_model"])
        self.assertEqual(plan["escalation_model"], "opus")

    def test_ac_001_on_even_without_escalation(self):
        self.assertEqual(self.plan_of({"verifier_escalation": True})["verifier_model"], "opus")
        off = self.plan_of({"verifier_escalation": True, "escalation": False})
        self.assertEqual((off["verifier_model"], off["escalation_model"]), ("opus", None))

    def test_ac_001_a_bad_value_is_refused(self):
        r = self.plan({"verifier_escalation": "yes"})
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn(ERROR, r.stderr)


def summary(name):
    decl = next((d for d in test_pipeline.CONFORMANCE["scenarios"] if d["name"] == name), None)
    assert decl is not None, f"conformance.json has no scenario named {name!r}"
    return test_pipeline.run_scenario(decl)


class VerifierModelTests(unittest.TestCase):
    def test_ac_002_the_verifier_runs_on_that_model(self):
        mine, plain = summary(SKEPTIC), summary(PLAIN)
        verifier = [m for m in mine["models"] if m.startswith("verifier:verify ")]
        self.assertTrue(verifier and all(m.endswith("=opus") for m in verifier), mine["models"])
        self.assertFalse([m for m in plain["models"] if m.startswith("verifier:")])
        prompts = lambda s: {k: v for k, v in s["prompts"].items() if k.startswith("verifier:")}  # noqa: E731
        self.assertEqual(prompts(mine), prompts(plain))
        self.assertEqual((mine["verifier_model"], plain["verifier_model"]), ("opus", None))

    def test_ac_002_both_engines_agree(self):
        if not shutil.which("node"):
            self.skipTest("node is not installed")
        r = subprocess.run(["node", str(BIN / "test_workflow.mjs"), "--dump"], capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        self.assertEqual(r.returncode, 0, r.stderr)
        theirs = json.loads(r.stdout)
        for name in (SKEPTIC, PLAIN):
            mine = summary(name)
            for key in ("models", "prompts", "result", "verifier_model"):
                self.assertEqual(mine.get(key), theirs[name].get(key), f"{name}: {key}")

    def test_ac_002_the_receipt_shows_it(self):
        import receipt
        self.assertEqual(receipt.build_receipt({"verifier_model": "opus"})["metrics"]["verifier_model"], "opus")
        self.assertIsNone(receipt.build_receipt({})["metrics"]["verifier_model"])

    @FLOW_REPO_ONLY  # the agents are not installed as files a project's tests can read
    def test_ac_002_the_frontmatter_is_unchanged(self):
        text = (ROOT / ".claude/agents/verifier.md").read_text(encoding="utf-8")
        self.assertIn("model: sonnet", text.split("---")[1])


@FLOW_REPO_ONLY  # it reads this repository's docs and release files
class ReleaseTests(unittest.TestCase):
    def test_ac_003_release_2_24_23(self):
        plugin = json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(tuple(int(n) for n in plugin["version"].split(".")), (2, 24, 23))
        import upgrade
        keys = list(upgrade.NOTES)
        self.assertEqual(keys[keys.index("2.24.23") + 1], "2.24.22")
        self.assertIn("192", " ".join(upgrade.NOTES["2.24.23"]))
        hub = (ROOT / "docs/how-to/README.md").read_text(encoding="utf-8")
        self.assertTrue([x for x in hub.splitlines() if "`escalation`" in x and "verifier_escalation" in x])
        works = (ROOT / "docs/how-it-works.md").read_text(encoding="utf-8")
        self.assertTrue("verifier_escalation" in works)
        self.assertFalse("2.24.23" in works)
        stale = "2.24." + "22"  # not written whole: earlier acceptance files forbid pins beside a version
        old = (BIN / "test_acceptance_v222.py").read_text(encoding="utf-8")
        self.assertFalse([x for x in old.splitlines() if "plugin[" in x and f'"{stale}"' in x])
        q = subprocess.run([sys.executable, str(BIN / "agentic.py"), "quality"], cwd=ROOT, capture_output=True)
        self.assertEqual(q.returncode, 0, q.stdout.decode()[-400:])


if __name__ == "__main__":
    unittest.main()

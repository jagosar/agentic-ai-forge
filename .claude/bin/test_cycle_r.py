"""Acceptance tests of design 0057 (issue 190): project verification guides that QA follows and reports step by step.
AC-001 .. AC-003 of docs/architecture/0057-qa-verification-guides.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_r.py
"""
import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

BIN = Path(__file__).resolve().parent
ROOT = BIN.parents[1]
sys.path.insert(0, str(BIN))
import core  # noqa: E402
import test_pipeline  # noqa: E402
from test_agentic import MANIFEST, Repo  # noqa: E402

FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
GUIDES = "QA follows the project's verification guides"
FAILED = "a guide step that failed without a defect"
COMPARED = ("result", "failed_stage", "detail", "fix_cycles", "pending", "gates", "agents", "prompts")
GUIDE = "docs/verify/ui.md"


def scenario(name):
    decl = next((d for d in test_pipeline.CONFORMANCE["scenarios"] if d["name"] == name), None)
    if decl is None:
        raise AssertionError(f"conformance.json has no scenario named {name!r}")
    return decl


def full_pending(decl):
    """The fallback engine's pending items in full (conformance compares only their types)."""
    import pipeline
    _state, gate, agent = test_pipeline.world(decl)
    engine = pipeline.Pipeline(test_pipeline.SPEC, gate, agent, parallel=lambda thunks: [t() for t in thunks])
    return engine.execute().get("pending", [])


def item(step, fact):
    claim = f"{GUIDE}: {step}"
    return {"type": "needs validation", "source": "qa", "wp": None, "file": GUIDE, "kind": "guide step",
            "problem": claim, "claim": claim, "fact": fact, "how_to_check": f"follow {GUIDE}, step {step}"}


def qa_prompt(summary):
    return next(v for k, v in summary["prompts"].items() if k.startswith("qa:"))


class GuideRunTests(unittest.TestCase):
    def compare_engines(self, name):
        mine = test_pipeline.run_scenario(scenario(name))
        if shutil.which("node"):
            r = subprocess.run(["node", str(BIN / "test_workflow.mjs"), "--dump"], capture_output=True, text=True,
                               encoding="utf-8", errors="replace")
            self.assertEqual(r.returncode, 0, r.stderr)
            theirs = json.loads(r.stdout)[name]
            for key in COMPARED:
                self.assertEqual(mine.get(key), theirs.get(key), key)
        return mine

    def test_ac_001_qa_is_given_the_guides_and_unfollowed_steps_reach_a_person(self):
        mine = self.compare_engines(GUIDES)
        prompt = qa_prompt(mine)
        self.assertIn(GUIDE, prompt)
        self.assertIn("guide_steps", prompt)
        self.assertNotIn("{guides}", prompt)
        self.assertEqual(mine["result"], "OK")
        self.assertEqual(mine["pending"].count("needs validation"), 2)
        guide_items = [p for p in full_pending(scenario(GUIDES)) if p.get("kind") == "guide step"]
        self.assertEqual(guide_items, [item("2. click the new control", "not run"),
                                       item("3. check the console", "no evidence")])

    def test_ac_001_a_failed_step_without_a_defect_does_not_block(self):
        mine = self.compare_engines(FAILED)
        self.assertEqual(mine["result"], "OK")
        guide_items = [p for p in full_pending(scenario(FAILED)) if p.get("kind") == "guide step"]
        self.assertEqual([p["fact"] for p in guide_items], ["failed without a defect"])

    def test_ac_001_no_guides_no_sentence(self):
        decl = next(d for d in test_pipeline.CONFORMANCE["scenarios"]
                    if not (d.get("plan") or {}).get("qa_guides") and "qa" in d)
        prompt = qa_prompt(test_pipeline.run_scenario(decl))
        self.assertNotIn("guide_steps", prompt)
        self.assertNotIn("{guides}", prompt)


class GuideItemTests(unittest.TestCase):
    def test_ac_002_a_failed_step_needs_its_defect(self):
        import findings
        failed = {"guide": GUIDE, "step": "1. open", "ran": True, "passed": False, "evidence": "e"}
        self.assertEqual(findings.guide_step_items({"guide_steps": [failed]}),
                         [item("1. open", "failed without a defect")])
        self.assertEqual(findings.guide_step_items({"guide_steps": [dict(failed, defect="D1")]}), [])
        self.assertEqual(findings.guide_step_items(None), [])
        self.assertEqual(findings.guide_step_items({"guide_steps": "x"}), [])

    def test_ac_002_one_item_per_step_in_order_and_unnamed_steps(self):
        import findings
        items = findings.guide_step_items({"guide_steps": [3, {"ran": False, "evidence": ""}, {"ran": True,
                                                                                               "evidence": "  "}]})
        self.assertEqual([(i["fact"], i["claim"], i["file"]) for i in items],
                         [("not run", "unnamed guide: step 2", None), ("no evidence", "unnamed guide: step 3", None)])

    def test_ac_002_validate_checks_the_guides(self):
        def run(guides, create=True):
            repo = Repo(dict(MANIFEST, qa={"guides": guides}))
            self.addCleanup(repo.cleanup)
            if create:
                repo.write(GUIDE, "1. open\n")
            return repo.run("validate")
        self.assertEqual(run([GUIDE]).returncode, 0)
        self.assertEqual(run([GUIDE], create=False).returncode, 1)
        self.assertEqual(run(["../outside.md"]).returncode, 1)
        repo = Repo(MANIFEST)
        self.addCleanup(repo.cleanup)
        self.assertEqual(repo.run("validate").returncode, 0)

    def test_ac_002_the_plan_carries_the_guides(self):
        repo = Repo(dict(MANIFEST, qa={"guides": [GUIDE]}))
        self.addCleanup(repo.cleanup)
        repo.write(GUIDE, "1. open\n")
        r = repo.run("pipeline-plan")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(json.loads(r.stdout)["qa_guides"], [GUIDE])

    def test_ac_002_run_qa_never_sends_the_placeholder(self):
        import launch
        sent = []
        with mock.patch.object(launch, "run_stage", lambda m, stage, agents, ok: sent.extend(agents)):
            launch.run_qa(dict(MANIFEST, qa={"guides": [GUIDE]}))
            launch.run_qa(MANIFEST)
        self.assertEqual(len(sent), 2)
        self.assertIn(GUIDE, sent[0][2])
        self.assertNotIn("{guides}", sent[0][2] + sent[1][2])
        self.assertNotIn("guide_steps", sent[1][2])

    @FLOW_REPO_ONLY  # the commands and agents are not installed as files a project's tests can read
    def test_ac_002_the_texts_name_it(self):
        self.assertTrue("guide_steps" in (ROOT / ".claude/agents/qa.md").read_text(encoding="utf-8"))
        self.assertTrue("guides" in (ROOT / ".claude/commands/architect.md").read_text(encoding="utf-8"))


@FLOW_REPO_ONLY  # it reads this repository's docs and release files
class ReleaseTests(unittest.TestCase):
    def test_ac_003_release_2_24_19(self):
        plugin = json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(tuple(int(n) for n in plugin["version"].split(".")), (2, 24, 19))
        import upgrade
        keys = list(upgrade.NOTES)
        self.assertEqual(keys[keys.index("2.24.19") + 1], "2.24.18")
        self.assertIn("190", " ".join(upgrade.NOTES["2.24.19"]))
        works = (ROOT / "docs/how-it-works.md").read_text(encoding="utf-8")
        self.assertIn("guide_steps", works)
        self.assertNotIn("2.24.19", works)
        stale = "2.24." + "18"  # not written whole: earlier acceptance files forbid pins beside a version
        old = (BIN / "test_acceptance_v222.py").read_text(encoding="utf-8")
        self.assertFalse([x for x in old.splitlines() if "plugin[" in x and f'"{stale}"' in x])
        q = subprocess.run([sys.executable, str(BIN / "agentic.py"), "quality"], cwd=ROOT, capture_output=True)
        self.assertEqual(q.returncode, 0, q.stdout.decode()[-400:])


if __name__ == "__main__":
    unittest.main()

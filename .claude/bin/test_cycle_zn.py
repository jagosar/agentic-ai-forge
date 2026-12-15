"""Acceptance tests of design 0080 (issue 261, lot 270): verify's acceptance phase gets a gatekeeper call of its own,
a phase cut by the shared Bash budget says so, and validate warns when verify's other phases crowd one call. AC-001 ..
AC-004 of docs/architecture/0080-verify-acceptance-call.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_zn.py
"""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

BIN = Path(__file__).resolve().parent
ROOT = BIN.parents[1]
sys.path.insert(0, str(BIN))
import command_log  # noqa: E402
import core  # noqa: E402
import test_cycle_c  # noqa: E402
import verification  # noqa: E402
from test_agentic import MANIFEST, PY, Repo  # noqa: E402

FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
COUNT = """import pathlib, sys
p = pathlib.Path(".claude/state/{name}.count")
p.parent.mkdir(parents=True, exist_ok=True)
p.write_text(str(int(p.read_text() or 0) + 1) if p.exists() else "1")
sys.exit({code})
"""
NOCACHE = {"AGENTIC_NO_CACHE": "1"}
SCENARIO = "verification runs acceptance in a call of its own"


def ran(result):
    """The phases that ran: not-applicable phases have no command."""
    return [p["name"] for p in result["phases"] if "passed" in p]


def last_json(out):
    return json.loads([x for x in out.splitlines() if x.startswith("{")][-1])


class PartsTests(unittest.TestCase):
    def project(self, tests_code=0):
        repo = Repo(dict(MANIFEST, verify={"tests": f"{PY} t.py"}))
        self.addCleanup(repo.cleanup)
        repo.write("t.py", COUNT.format(name="tests", code=tests_code))
        repo.write("acc.py", COUNT.format(name="acc", code=0))
        return repo

    def count(self, repo, name):
        path = repo.dir / f".claude/state/{name}.count"
        return int(path.read_text()) if path.exists() else 0

    def test_ac_001_the_head_leaves_acceptance_to_the_next_call(self):
        repo = self.project()
        r = repo.run("verify", "--no-acceptance", env=NOCACHE)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        head = last_json(r.stdout)
        self.assertEqual(head.get("acceptance"), "next")
        self.assertNotIn("acceptance", [p["name"] for p in head["phases"]])
        self.assertTrue((repo.dir / ".claude/state/verify-head.json").exists())
        self.assertEqual(self.count(repo, "acc"), 0)
        r = repo.run("verify", "--acceptance-only", env=NOCACHE)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        full = last_json(r.stdout)
        self.assertTrue(full["ok"])
        self.assertEqual(ran(full), ["tests", "acceptance"])
        self.assertEqual((self.count(repo, "tests"), self.count(repo, "acc")), (1, 1), "tests ran once, in the head")

    def test_ac_001_a_failing_head_cuts_acceptance(self):
        repo = self.project(tests_code=1)
        r = repo.run("verify", "--no-acceptance", env=NOCACHE)
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        acc = [p for p in last_json(r.stdout)["phases"] if p["name"] == "acceptance"]
        self.assertTrue(acc and acc[0].get("skipped") and acc[0].get("cut_after") == "tests", acc)

    def test_ac_001_plain_verify_is_unchanged(self):
        repo = self.project()
        r = repo.run("verify", env=NOCACHE)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(ran(last_json(r.stdout)), ["tests", "acceptance"])
        self.assertNotIn("acceptance", last_json(r.stdout))


class BudgetTests(unittest.TestCase):
    def test_ac_002_a_phase_cut_by_the_shared_budget_says_so(self):
        with mock.patch.object(command_log, "command_timeout_s", return_value=900):
            self.assertTrue(verification.timed({"name": "tests"}, 124, 300).get("budget_shared"))
            self.assertNotIn("budget_shared", verification.timed({"name": "tests"}, 124, 900))
            self.assertNotIn("budget_shared", verification.timed({"name": "tests"}, 0, 300))

    def test_ac_002_validate_warns_when_the_phases_crowd_one_call(self):
        tmp = Path(tempfile.mkdtemp(prefix="share-"))
        self.addCleanup(shutil.rmtree, tmp, True)
        log = tmp / "commands.jsonl"
        lines = [{"command": "python3 build.py", "seconds": 500, "by": "verify"},
                 {"command": "python3 t.py", "seconds": 500, "by": "verify"},
                 {"command": "python3 acc.py", "seconds": 900, "by": "verify"}]
        log.write_text("".join(json.dumps(x) + "\n" for x in lines), encoding="utf-8")
        manifest = dict(MANIFEST, acceptance={"files": ["acceptance/"], "command": "python3 acc.py"})
        with mock.patch.object(command_log, "COMMAND_LOG", log), \
                mock.patch.object(command_log, "budget_s", return_value=1000):
            found = command_log.verify_share_warnings(manifest)
            self.assertEqual(len(found), 1, found)
            self.assertIn("1000 s", found[0])
            self.assertIn("BASH_MAX_TIMEOUT_MS", found[0])
        with mock.patch.object(command_log, "COMMAND_LOG", log), \
                mock.patch.object(command_log, "budget_s", return_value=2000):
            self.assertEqual(command_log.verify_share_warnings(manifest), [], "acceptance is not counted")


class EnginesTests(unittest.TestCase):
    agree = test_cycle_c.EngineTests.agree

    def test_ac_003_both_engines_verify_in_two_calls(self):
        s = self.agree(SCENARIO)
        gates = s["gates"]
        self.assertIn("verify --no-acceptance", gates)
        self.assertLess(gates.index("verify --no-acceptance"), gates.index("verify --acceptance-only"))

    def test_ac_003_the_stop_names_a_shared_budget(self):
        import pipeline_parts
        v = {"phases": [{"name": "tests", "timed_out": True, "timeout_s": 300, "budget_shared": True}]}
        self.assertIn("tests after 300 s, Bash budget shared", pipeline_parts.verification_stop_detail(v, []))
        js = (ROOT / ".claude/workflows/agentic-implement.js").read_text(encoding="utf-8")
        self.assertIn("Bash budget shared", js)


@FLOW_REPO_ONLY  # it reads this repository's docs and release notes
class DocsTests(unittest.TestCase):
    def test_ac_004_docs_and_release(self):
        import upgrade
        self.assertIn("--acceptance-only", (ROOT / "docs/how-it-works.md").read_text(encoding="utf-8"))
        self.assertIn("261", " ".join(upgrade.NOTES["2.29.0"]))
        version = json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))["version"]
        self.assertGreaterEqual(upgrade.version_key(version), (2, 29, 0))


if __name__ == "__main__":
    unittest.main()

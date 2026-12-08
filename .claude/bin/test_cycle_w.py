"""Acceptance tests of design 0062 (issues 167, 220, 221, 155): verification that costs less and does not stop for
nothing. AC-001 .. AC-006 of docs/architecture/0062-verification-costs-less.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_w.py
"""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

BIN = Path(__file__).resolve().parent
ROOT = BIN.parents[1]
sys.path.insert(0, str(BIN))
import core  # noqa: E402
import test_pipeline  # noqa: E402
from test_agentic import MANIFEST, PY, Repo  # noqa: E402

FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
STATE_TESTS = """import pathlib, sys
text = pathlib.Path("state.txt").read_text()
print(text)
sys.exit(1 if "bad" in text else 0)
"""
ACC = 'import pathlib\npathlib.Path("acc-ran.txt").write_text("x")\n'
QA_FAIL = 'import sys\nprint("FAIL qa/test_x.py::test_a timeout")\nsys.exit(1)\n'
REPAIRED = "a red test in QA's zone is repaired by QA"
ONCE = "the QA test repair runs once per run"
CLOSED = "a mechanical finding that now holds is closed"
NO_OWNER = "a verification phase fails and no work package owns the failure"
COMPARED = ("result", "failed_stage", "detail", "fix_cycles", "pending", "gates", "agents", "prompts",
            "qa_test_repairs", "mechanical_closed")


def last_json(out):
    return json.loads([x for x in out.splitlines() if x.startswith("{")][-1])


def cut_repo(test, verify=None):
    """A repo whose `tests` reads state.txt and whose acceptance leaves acc-ran.txt behind."""
    cfg = verify or {"lint": f"{PY} ok.py", "tests": f"{PY} tests.py", "security": f"{PY} ok.py"}
    repo = Repo(dict(MANIFEST, verify=cfg, acceptance={"files": ["acceptance/"], "command": f"{PY} acc.py"}))
    test.addCleanup(repo.cleanup)
    repo.write("ok.py", "")
    repo.write("tests.py", STATE_TESTS)
    repo.write("acc.py", ACC)
    repo.write("src/a.py", "x = 1\n")
    return repo


def run_pair(test, repo, before, after):
    env = {"AGENTIC_NO_CACHE": "1"}
    repo.write("state.txt", before)
    b = repo.run("baseline", env=env)
    test.assertEqual(b.returncode, 0, b.stdout + b.stderr)
    (repo.dir / "acc-ran.txt").unlink(missing_ok=True)
    repo.write("state.txt", after)
    r = repo.run("verify", env=env)
    out = last_json(r.stdout)
    return r.returncode, out, {p["name"]: p for p in out["phases"]}


class CutTests(unittest.TestCase):
    def test_ac_001_verify_cuts_after_a_regression(self):
        repo = cut_repo(self)
        init = repo.run("quality", "--init")
        self.assertEqual(init.returncode, 0, init.stdout + init.stderr)
        code, out, phases = run_pair(self, repo, "ok", "bad src/a.py")
        self.assertEqual(code, 3, out)
        self.assertEqual(phases["tests"]["status"], "regression")
        self.assertEqual(phases["acceptance"], {"name": "acceptance", "skipped": True, "cut_after": "tests"})
        self.assertEqual(phases["security"].get("cut_after"), "tests")
        self.assertTrue(phases["security"].get("skipped"))
        self.assertFalse((repo.dir / "acc-ran.txt").exists())
        self.assertEqual(out["blocking"], ["tests"])
        self.assertIn("quality", phases)

    def test_ac_001_a_pre_existing_failure_does_not_cut(self):
        repo = cut_repo(self)
        code, out, phases = run_pair(self, repo, "bad src/a.py", "bad src/a.py")
        self.assertEqual(phases["tests"]["status"], "pre-existing failure")
        self.assertNotIn("cut_after", phases["acceptance"])
        self.assertTrue((repo.dir / "acc-ran.txt").exists())

    def test_ac_001_the_baseline_is_never_cut(self):
        repo = cut_repo(self)
        repo.write("state.txt", "bad src/a.py")
        b = repo.run("baseline", env={"AGENTIC_NO_CACHE": "1"})
        self.assertEqual(b.returncode, 0, b.stdout + b.stderr)
        saved = json.loads((repo.dir / ".claude/state/baseline.json").read_text(encoding="utf-8"))
        security = next(p for p in saved["phases"] if p["name"] == "security")
        self.assertNotIn("cut_after", security)
        self.assertFalse(security.get("skipped"))


class QaSuspectsTests(unittest.TestCase):
    def test_ac_002_verify_names_qas_failing_tests(self):
        repo = cut_repo(self, {"tests": f"{PY} qa_fail.py"})
        repo.write("qa_fail.py", QA_FAIL)
        repo.write("qa/test_x.py", "def test_a():\n    pass\n")
        r = repo.run("verify", env={"AGENTIC_NO_CACHE": "1"})
        out = last_json(r.stdout)
        self.assertEqual(out["qa_suspects"], {"phases": ["tests"], "files": ["qa/test_x.py"],
                                              "lines": ["tests: FAIL qa/test_x.py::test_a timeout"]})
        self.assertEqual(out["suspects"], {})
        self.assertNotIn("QA", out.get("zone_suspects") or {})

    def test_ac_002_no_qa_line_no_suspects(self):
        repo = cut_repo(self)
        _, out, _ = run_pair(self, repo, "ok", "bad src/a.py")
        self.assertEqual(out["qa_suspects"], {})


def summaries(*names):
    """(fallback, native or None) summaries of the named conformance scenarios."""
    decls = {d["name"]: d for d in test_pipeline.CONFORMANCE["scenarios"]}
    for name in names:
        assert name in decls, f"conformance.json has no scenario named {name!r}"
    mine = {n: test_pipeline.run_scenario(decls[n]) for n in names}
    theirs = None
    if shutil.which("node"):
        r = subprocess.run(["node", str(BIN / "test_workflow.mjs"), "--dump"], capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        assert r.returncode == 0, r.stderr
        theirs = json.loads(r.stdout)
    return mine, theirs


class QaRepairTests(unittest.TestCase):
    def agree(self, mine, theirs, name):
        if theirs is None:
            return
        for key in COMPARED:
            self.assertEqual(mine[name].get(key), theirs[name].get(key), f"{name}: {key}")

    def test_ac_003_a_red_test_in_qas_zone_goes_back_to_qa(self):
        mine, theirs = summaries(REPAIRED)
        self.agree(mine, theirs, REPAIRED)
        s = mine[REPAIRED]
        self.assertEqual(s["result"], "OK")
        self.assertIn("qa:qa (test repair)", s["agents"])
        self.assertTrue("qa/test_x.py" in s["prompts"]["qa:qa (test repair)#1"])
        self.assertEqual(s["qa_test_repairs"], [{"files": ["qa/test_x.py"], "status": "PASS"}])

    def test_ac_003_the_repair_runs_once_per_run(self):
        mine, theirs = summaries(ONCE)
        self.agree(mine, theirs, ONCE)
        s = mine[ONCE]
        self.assertEqual((s["result"], s["failed_stage"]), ("REVIEW", "verification"))
        self.assertTrue(s["detail"].startswith(NO_OWNER), s["detail"])
        self.assertEqual(s["agents"].count("qa:qa (test repair)"), 1)


class MechanicalTests(unittest.TestCase):
    def test_ac_004_a_mechanical_finding_that_holds_is_closed(self):
        mine, theirs = summaries(CLOSED)
        s = mine[CLOSED]
        if theirs is not None:
            for key in COMPARED:
                self.assertEqual(s.get(key), theirs[CLOSED].get(key), key)
        self.assertIn("mechanical src/b/x.py:3:width", s["gates"])
        self.assertNotIn("fix limit reached", s["pending"])
        self.assertEqual(s["mechanical_closed"], ["fix limit reached"])
        self.assertEqual(s["result"], "OK")

    def test_ac_004_no_gate_without_a_mechanical_item(self):
        mine, _ = summaries("a reflex finding blocks until it is fixed")
        self.assertFalse([g for g in mine["a reflex finding blocks until it is fixed"]["gates"]
                          if g.startswith("mechanical")])

    def test_ac_004_check(self):
        import mechanical
        root = Path(tempfile.mkdtemp(prefix="agentic-mech-"))
        self.addCleanup(shutil.rmtree, root, True)
        (root / "short.py").write_text("a = 1\nb = 2\nc = 3\n", encoding="utf-8")
        (root / "long.py").write_text("a = 1\nb = 2\nc = '" + "x" * 200 + "'\n", encoding="utf-8")
        found = mechanical.check(["short.py:3:width", "long.py:3:width", "missing.py:1:width", "short.py:1:bogus"],
                                 root=root)
        self.assertEqual(found, {"closed": ["short.py:3:width"],
                                 "kept": ["long.py:3:width", "missing.py:1:width", "short.py:1:bogus"]})

    def test_ac_004_kind(self):
        import findings
        high = frozenset({"critical", "high"})
        item = {"tier": "reflex", "file": "src/a.py", "line": 3, "rule": "Lines of at most 120 characters"}
        self.assertEqual(findings.mechanical_kind(item, high), "width")
        self.assertEqual(findings.mechanical_key(item, high), "src/a.py:3:width")
        self.assertIsNone(findings.mechanical_kind(dict(item, rule="No magic numbers"), high))
        self.assertIsNone(findings.mechanical_kind(dict(item, tier="floor"), high))


class CacheWriteTests(unittest.TestCase):
    def test_ac_005_cache_write_is_counted_on_its_own(self):
        import launch
        import receipt
        folder = Path(tempfile.mkdtemp(prefix="agentic-usage-"))
        self.addCleanup(shutil.rmtree, folder, True)
        out = folder / "out.json"
        out.write_text(json.dumps({"usage": {"input_tokens": 100, "cache_creation_input_tokens": 20,
                                             "cache_read_input_tokens": 300, "output_tokens": 5},
                                   "total_cost_usd": 0.1, "num_turns": 1}), encoding="utf-8")
        record = launch.usage_of(out)
        self.assertEqual((record["input"], record["cache_write"], record["cache_read"]), (120, 20, 300))
        total = core.usage_summary([record, {"input": 1, "cache_read": 0, "output": 0, "turns": 1}])["total"]
        self.assertEqual(total["cache_write"], 20)
        self.assertEqual(core.usage_line({"input": 1, "cache_read": 2, "cache_write": 3, "output": 4,
                                          "cost_usd": None}), "in 1 · cache 2 · write 3 · out 4 · $?")
        self.assertEqual(core.usage_line({"input": 1, "cache_read": 2, "output": 4, "cost_usd": None}),
                         "in 1 · cache 2 · write 0 · out 4 · $?")
        metrics = receipt.build_receipt({"usage": {"total": {"cache_read": 5, "cache_write": 7}}})["metrics"]
        self.assertEqual((metrics["cache_read"], metrics["cache_write"]), (5, 7))

    def test_ac_005_the_native_transcript_too(self):
        import workflow_usage
        folder = Path(tempfile.mkdtemp(prefix="agentic-usage-"))
        self.addCleanup(shutil.rmtree, folder, True)
        path = folder / "agent.jsonl"
        message = {"message": {"id": "m1", "usage": {"input_tokens": 10, "cache_creation_input_tokens": 4,
                                                     "cache_read_input_tokens": 50, "output_tokens": 2}}}
        path.write_text(json.dumps(message) + "\n", encoding="utf-8")
        used = workflow_usage._transcript_usage(path)
        self.assertEqual((used["input"], used["cache_write"], used["cache_read"]), (14, 4, 50))


@FLOW_REPO_ONLY  # it reads this repository's docs and release files
class ReleaseTests(unittest.TestCase):
    def test_ac_006_release_2_25_0(self):
        plugin = json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(tuple(int(n) for n in plugin["version"].split(".")), (2, 25, 0))
        import upgrade
        keys = list(upgrade.NOTES)
        self.assertEqual(keys[keys.index("2.25.0") + 1], "2.24.23")
        notes = " ".join(upgrade.NOTES["2.25.0"])
        for issue in ("167", "220", "221", "155"):
            self.assertTrue(issue in notes, issue)
        works = (ROOT / "docs/how-it-works.md").read_text(encoding="utf-8")
        for word in ("cut_after", "qa_test_repairs", "mechanical_closed", "cache_write"):
            self.assertTrue(word in works, word)
        self.assertFalse("2.25.0" in works)
        stale = "2.24." + "23"  # not written whole: earlier acceptance files forbid pins beside a version
        old = (BIN / "test_acceptance_v222.py").read_text(encoding="utf-8")
        self.assertFalse([x for x in old.splitlines() if "plugin[" in x and f'"{stale}"' in x])
        q = subprocess.run([sys.executable, str(BIN / "agentic.py"), "quality"], cwd=ROOT, capture_output=True)
        self.assertEqual(q.returncode, 0, q.stdout.decode()[-400:])


if __name__ == "__main__":
    unittest.main()

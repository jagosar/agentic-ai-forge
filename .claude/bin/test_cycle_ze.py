"""Acceptance tests of design 0071 (issues 255, 256; lot 257): every run records its flow version, its run id and the
class of its stop, and `agentic.py stats` reports the first-run OK rate. AC-001 .. AC-006 of
docs/architecture/0071-run-history-and-stats.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_ze.py
"""
import json
import sys
import unittest
from pathlib import Path

BIN = Path(__file__).resolve().parent
ROOT = BIN.parents[1]
sys.path.insert(0, str(BIN))
import core  # noqa: E402
from test_agentic import MANIFEST, Repo  # noqa: E402
from test_faster_runs import Case  # noqa: E402

FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
NO_OWNER = "a verification phase fails and no work package owns the failure (see verification)"
HISTORY = [
    {"at": "2026-12-01T01:00:00Z", "plan": "A", "result": "REVIEW", "stop_class": "project", "flow_version": "2.27.4"},
    {"at": "2026-12-01T02:00:00Z", "plan": "A", "result": "OK", "stop_class": None, "flow_version": "2.27.4"},
    {"at": "2026-12-02T01:00:00Z", "plan": "B", "result": "OK", "stop_class": None, "flow_version": "2.28.0"},
    {"at": "2026-12-03T01:00:00Z", "plan": "C", "result": "REVIEW", "stop_class": "environment",
     "flow_version": "2.28.0"},
]
EXPECTED = {"runs": 4, "plans": 3, "first_run_ok": 1, "first_run_ok_rate": 0.33,
            "stops": {"project": 1, "environment": 1}}
PYTHON_TEXTS = ("pipeline.py", "pipeline_parts.py", "pipeline_repair.py", "owner_change.py", "findings.py")
FALLBACK_ONLY = ("the run was stopped with `agentic.py stop`",)
NATIVE_ONLY = ("the gatekeeper could not find .claude/bin/agentic.py",)


def history_text():
    return [json.dumps(x) for x in HISTORY] + ["not json"]


class StopClassTests(unittest.TestCase):
    def setUp(self):
        import run_history
        self.rh = run_history

    def test_ac_001_the_table_and_its_fallbacks(self):
        self.assertIsNone(self.rh.stop_class({"result": "OK"}))
        self.assertEqual(self.rh.stop_class({"result": "REVIEW", "failed_stage": None}), "project")
        for words, cls, _ in self.rh.STOP_TABLE:
            with self.subTest(words=words):
                self.assertEqual(self.rh.stop_class({"result": "REVIEW", "failed_stage": "x",
                                                     "detail": words + " and more"}), cls)
        for detail in ("something new", "", None):
            result = {"result": "REVIEW", "failed_stage": "x", "detail": detail}
            self.assertEqual(self.rh.stop_class(result), "unknown")
        self.assertEqual(self.rh.stop_class("not a dict"), "unknown")

    def test_ac_001_known_stops(self):
        cases = {NO_OWNER: "project", "the gatekeeper returned no usable result (x)": "environment",
                 "verification timed out (tests after 900 s): raise": "environment",
                 "files changed during the review stage": "flow"}
        for detail, cls in cases.items():
            self.assertEqual(self.rh.stop_class({"result": "REVIEW", "failed_stage": "v", "detail": detail}), cls)
        qa = {"result": "REVIEW", "detail": "QA did not run: the environment refused its commands"}
        self.assertEqual(self.rh.stop_class(qa), "environment", "the table first, even with no failed_stage")

    def test_ac_001_a_word_in_the_middle_does_not_classify(self):
        detail = "note: " + NO_OWNER
        self.assertEqual(self.rh.stop_class({"result": "REVIEW", "failed_stage": "v", "detail": detail}), "unknown")

    def test_ac_001_every_row_is_a_text_the_engines_use(self):
        native = (ROOT / ".claude/workflows/agentic-implement.js").read_text(encoding="utf-8").replace("\\'", "'")
        python = "".join((BIN / name).read_text(encoding="utf-8") for name in PYTHON_TEXTS)
        for words, _, _ in self.rh.STOP_TABLE:
            with self.subTest(words=words):
                if words not in FALLBACK_ONLY:
                    self.assertIn(words, native)
                if words not in NATIVE_ONLY:
                    self.assertIn(words, python)


class StatsTests(unittest.TestCase):
    def test_ac_003_the_first_run_ok_rate(self):
        import run_history
        out = run_history.stats(history_text())
        for key, value in EXPECTED.items():
            self.assertEqual(out[key], value, key)
        self.assertEqual(out["by_version"]["2.28.0"], {"runs": 2, "ok": 1, "stops": {"environment": 1}})
        empty = run_history.stats([])
        self.assertEqual((empty["runs"], empty["first_run_ok_rate"]), (0, None))


class SaveResultTests(Case):
    def save(self, *args):
        self.repo.write(".agentic-result.json", json.dumps({"result": "REVIEW", "failed_stage": "verification",
                                                             "detail": NO_OWNER, "fix_cycles": 1}))
        return self.repo.run("save-result", ".agentic-result.json", *args)

    def saved(self):
        return json.loads((self.repo.dir / ".claude/state/runs/workflow-result.json").read_text(encoding="utf-8"))

    def history(self):
        path = self.repo.dir / ".claude/state/runs/history.jsonl"
        return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]

    def test_ac_002_save_result_stamps_and_records(self):
        r = self.save("--run", "wf_test-1")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        version = self.py("import installer\nprint(installer.flow_version())").stdout.strip().splitlines()[-1]
        saved = self.saved()
        got = (saved["flow_version"], saved["run_id"], saved["stop_class"])
        self.assertEqual(got, (version, "wf_test-1", "project"))
        line = self.history()[-1]
        self.assertEqual((line["run_id"], line["stop_class"], line["fix_cycles"]), ("wf_test-1", "project", 1))
        self.assertTrue(line["plan"])
        self.assertTrue(r.stdout.strip().endswith("[stop: project]"), r.stdout)

    def test_ac_002_without_run_the_flow_s_run_id(self):
        run_id = self.py("import command_log\ncommand_log.reset()\nprint(command_log.run_id())").stdout.split()[-1]
        self.save()
        self.assertEqual(self.saved()["run_id"], run_id)

    def test_ac_002_an_unwritable_history_does_not_fail(self):
        (self.repo.dir / ".claude/state/runs/history.jsonl").mkdir(parents=True)
        self.assertEqual(self.save("--run", "wf_x").returncode, 0)

    def test_ac_002_the_fallback_stamps_and_records(self):
        source = (BIN / "launch.py").read_text(encoding="utf-8")
        self.assertIn("run_history.stamp(", source)
        self.assertIn("run_history.record(", source)


class ReceiptTests(unittest.TestCase):
    def test_ac_004_the_receipt_shows_the_version_and_the_class(self):
        import receipt
        text = receipt.render_receipt(receipt.build_receipt({"result": "REVIEW", "flow_version": "2.28.0",
                                                             "stop_class": "project"}))
        result = text.split("## Result")[1].split("## ")[0]
        self.assertIn("flow_version: 2.28.0", result)
        self.assertIn("stop_class: project", result)
        self.assertEqual(receipt.SECTIONS, ("Goal", "Result", "Changed", "Verified", "Not verified", "Risks",
                                            "Approval needed", "Metrics"))


class StatsCommandTests(unittest.TestCase):
    def test_ac_006_the_stats_command(self):
        repo = Repo(MANIFEST)
        self.addCleanup(repo.cleanup)
        empty = json.loads(repo.run("stats").stdout.strip().splitlines()[-1])
        self.assertEqual((empty["runs"], empty["first_run_ok_rate"]), (0, None))
        repo.write(".claude/state/runs/history.jsonl", "\n".join(history_text()) + "\n")
        r = repo.run("stats")
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout.strip().splitlines()[-1])
        for key, value in EXPECTED.items():
            self.assertEqual(out[key], value, key)


@FLOW_REPO_ONLY  # it reads this repository's docs and release files
class ReleaseTests(unittest.TestCase):
    def test_ac_005_docs_and_2_28_0(self):
        plugin = json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(tuple(int(n) for n in plugin["version"].split(".")), (2, 28, 0))
        import upgrade
        notes = " ".join(upgrade.NOTES["2.28.0"])
        self.assertTrue("255" in notes and "256" in notes, notes)
        implement = (ROOT / ".claude/commands/implement.md").read_text(encoding="utf-8")
        self.assertTrue("stop_class" in implement and "agentic.py stats" in implement)
        works = (ROOT / "docs/how-it-works.md").read_text(encoding="utf-8")
        self.assertTrue("history.jsonl" in works and "first_run_ok_rate" in works)


if __name__ == "__main__":
    unittest.main()

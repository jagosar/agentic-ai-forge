"""Acceptance tests of design 0086 (issue 268, lot 270): in workflow mode the per-agent usage goes to usage.jsonl,
through save-result --run, or `agentic.py usage --run` for a run stopped without a result; stats sums it per run.
AC-005 of docs/architecture/0086-lot-270-rest.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_zv.py
"""
import json
import sys
import unittest
from pathlib import Path

BIN = Path(__file__).resolve().parent
sys.path.insert(0, str(BIN))
from test_agentic import MANIFEST, Repo  # noqa: E402
from test_native_usage import RUN, config_dir  # noqa: E402

USAGE = ".claude/state/usage.jsonl"


class UsageTests(unittest.TestCase):
    def setUp(self):
        self.repo = Repo(MANIFEST)
        self.addCleanup(self.repo.cleanup)
        self.config = config_dir(self)
        self.env = {"CLAUDE_CONFIG_DIR": str(self.config)}

    def lines(self):
        path = self.repo.dir / USAGE
        return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []

    def test_ac_005_save_result_records_each_agent(self):
        (self.repo.dir / ".agentic-result.json").write_text(json.dumps({"result": "OK"}), encoding="utf-8")
        r = self.repo.run("save-result", ".agentic-result.json", "--run", RUN, env=self.env)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        lines = self.lines()
        self.assertEqual([(x["run"], x["id"]) for x in lines], [(RUN, "AT"), (RUN, "WP-02")])

    def test_ac_005_a_stopped_run_is_recorded_once(self):
        for _ in range(2):
            r = self.repo.run("usage", "--run", RUN, env=self.env)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(len(self.lines()), 2, "the same run is not recorded twice")
        stats = json.loads(self.repo.run("stats").stdout)
        self.assertEqual(stats["usage_by_run"][RUN]["output"], 950)

    def test_ac_005_a_damaged_usage_file_never_costs_the_result(self):
        (self.repo.dir / USAGE).parent.mkdir(parents=True, exist_ok=True)
        (self.repo.dir / USAGE).write_text("not json\n", encoding="utf-8")
        (self.repo.dir / ".agentic-result.json").write_text(json.dumps({"result": "OK"}), encoding="utf-8")
        r = self.repo.run("save-result", ".agentic-result.json", "--run", RUN, env=self.env)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue((self.repo.dir / ".claude/state/runs/workflow-result.json").exists())
        self.assertEqual(self.repo.run("stats").returncode, 0)

    def test_ac_005_an_unknown_run_fails_with_the_reason(self):
        r = self.repo.run("usage", "--run", "wf_nothing", env=self.env)
        self.assertEqual(r.returncode, 1)
        self.assertIn("no record of that run was found", r.stderr)


if __name__ == "__main__":
    unittest.main()

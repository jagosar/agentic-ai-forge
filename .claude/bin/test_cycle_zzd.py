"""Acceptance tests of design 0092 (package C of #244): the run history keeps each stop's detail and every run's full
result (issue 296), validate warns about a package validation command that covers other waves' files (issue 292),
`plan-round` gives the plan reviewer the previous round's diff (issue 293), and only sessions that write count in
sessions-check (issue 294). Docs: docs/architecture/0092-package-c-records.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_zzd.py
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

BIN = Path(__file__).resolve().parent
sys.path.insert(0, str(BIN))
import feedback  # noqa: E402
import run_history  # noqa: E402
from test_agentic import Repo  # noqa: E402
from test_cycle_u import plan  # noqa: E402


class HistoryTests(unittest.TestCase):
    def setUp(self):
        tmp = Path(tempfile.mkdtemp(prefix="history-"))
        self.addCleanup(lambda: __import__("shutil").rmtree(tmp, ignore_errors=True))
        self.history, self.results = tmp / "history.jsonl", tmp / "results"
        for module, name, value in ((run_history, "HISTORY", self.history), (run_history, "RESULTS", self.results),
                                    (feedback, "FEEDBACK", tmp / "feedback"),
                                    (feedback, "LAST_RUN", tmp / "last.json")):
            patcher = mock.patch.object(module, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def record(self, run_id, detail="lint: acceptance/x_test.go:3: SA1000", failed="verification"):
        run_history.record({"run_id": run_id, "result": "REVIEW", "failed_stage": failed, "detail": detail,
                            "stop_class": "project", "fix_cycles": 0})

    def test_ac_001_each_history_line_keeps_the_stop_s_detail_cut_to_a_sane_length(self):
        self.record("wf_a", "x" * 5000)
        line = json.loads(self.history.read_text(encoding="utf-8").splitlines()[-1])
        self.assertEqual(line["failed_stage"], "verification")
        self.assertEqual(len(line["detail"]), run_history.DETAIL_MAX)

    def test_ac_001_every_run_s_full_result_is_kept_by_run_id(self):
        self.record("wf_ae09567c-2a3")
        kept = json.loads((self.results / "wf_ae09567c-2a3.json").read_text(encoding="utf-8"))
        self.assertEqual(kept["detail"], "lint: acceptance/x_test.go:3: SA1000")

    def test_ac_001_only_the_newest_results_are_kept_and_odd_ids_are_safe(self):
        for n in range(run_history.RESULTS_KEPT + 3):
            self.record(f"wf_{n:03d}")
        self.assertEqual(len(list(self.results.glob("*.json"))), run_history.RESULTS_KEPT)
        self.record("../../escape")
        self.assertFalse((self.results.parent.parent / "escape.json").exists())


class ValidationScopeTests(unittest.TestCase):
    def warnings(self, validation):
        repo = Repo()
        self.addCleanup(repo.cleanup)
        (repo.dir / "architecture.md").write_text(plan("", wp_extra=f"\n- Validation: {validation}"), encoding="utf-8")
        r = repo.run("validate")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return [x for x in r.stdout.splitlines() if "covers the whole" in x]

    def test_ac_002_a_whole_module_validation_command_warns(self):
        for command in ("go vet ./...", "golangci-lint run", "npx tsc --noEmit", "npx eslint .", "ruff check .",
                        "cargo clippy", "flake8 .", "mypy .", "pylint .", "npx prettier --check .",
                        "npx tsc -p tsconfig.json", "golangci-lint run --timeout 5m", "ruff check . --fix",
                        "npx eslint . --ext .ts", "mypy . && pytest tests/test_c.py"):
            with self.subTest(command=command):
                found = self.warnings(f"`{command}` and `python3 -m unittest tests.test_c`")
                self.assertEqual(len(found), 1, found)
                self.assertIn(f"WP-03's validation command `{command}` covers the whole", found[0])

    def test_ac_002_scoped_commands_do_not(self):
        for command in ("go vet ./internal/c/...", "golangci-lint run ./internal/c/...", "npx eslint src/c.ts",
                        "ruff check src/c.py", "python3 -m unittest tests.test_c", "npx tsc --noEmit -p packages/c",
                        "cargo clippy --package c", "cargo check -p c", "npx tsc --noEmit src/c.ts"):
            with self.subTest(command=command):
                self.assertEqual(self.warnings(f"`{command}`"), [])


class PlanRoundTests(unittest.TestCase):
    def setUp(self):
        self.repo = Repo()
        self.addCleanup(self.repo.cleanup)
        self.arch = self.repo.dir / "architecture.md"

    def round(self, *args):
        r = self.repo.run("plan-round", *args)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return json.loads(r.stdout.strip().splitlines()[-1])

    def test_ac_003_round_2_gets_the_diff_of_round_1_s_fixes(self):
        self.assertEqual(self.round(), {"round": 1, "diff": None, "changed_lines": 0})
        self.arch.write_text(self.arch.read_text(encoding="utf-8") + "\nA fix sentence added in round 1.\n",
                             encoding="utf-8")
        second = self.round()
        self.assertEqual((second["round"], second["changed_lines"]), (2, 2))
        diff = (self.repo.dir / second["diff"]).read_text(encoding="utf-8")
        self.assertIn("+A fix sentence added in round 1.", diff)
        self.assertEqual(self.round()["changed_lines"], 0, "nothing changed since round 2")

    def test_ac_003_a_new_plan_or_reset_starts_at_round_1(self):
        self.round()
        self.round()
        self.arch.write_text("# Architecture: another design\n", encoding="utf-8")
        self.assertEqual(self.round()["round"], 1)
        self.round()
        self.assertEqual(self.round("--reset")["round"], 1)

    def test_ac_003_a_missing_or_broken_counter_starts_again(self):
        self.round()
        counter = self.repo.dir / ".claude/state/plan-review/round.json"
        for broken in ("{", "[]", None):
            with self.subTest(counter=broken):
                counter.unlink(missing_ok=True) if broken is None else counter.write_text(broken, encoding="utf-8")
                self.assertEqual(self.round()["round"], 1)

    def test_ac_003_the_architect_and_the_reviewer_use_the_round_s_diff(self):
        agents = BIN.parent
        architect = (agents / "commands" / "architect.md").read_text(encoding="utf-8")
        reviewer = (agents / "agents" / "plan-reviewer.md").read_text(encoding="utf-8")
        self.assertIn("agentic.py plan-round", architect)
        self.assertIn("the edits since the last round are in", architect)
        self.assertIn("check the edited sentences first", reviewer)


SEEN = ".claude/state/hook-seen.json"


class WritingSessionTests(unittest.TestCase):
    def sessions_after(self, payload):
        repo = Repo()
        self.addCleanup(repo.cleanup)
        repo.hook(dict(payload, session_id="s-other"))
        seen = repo.dir / SEEN
        return json.loads(seen.read_text(encoding="utf-8")).get("sessions", {}) if seen.exists() else {}

    def test_ac_004_a_session_that_writes_in_the_repo_counts(self):
        for payload in ({"tool_name": "Bash", "tool_input": {"command": "echo x > notes.txt"}},
                        {"tool_name": "Bash", "tool_input": {"command": "git commit -m wip"}},
                        {"tool_name": "Bash", "tool_input": {"command": "sed -i 's/a/b/' src/a.py"}},
                        {"tool_name": "Bash", "tool_input": {"command": "rm -rf build"}},
                        {"tool_name": "Bash", "tool_input": {"command": "gh pr checkout 12"}},
                        {"tool_name": "Bash", "tool_input": {"command": "npm install"}},
                        {"tool_name": "Bash", "tool_input": {"command": "git status && make"}},
                        {"tool_name": "Write", "tool_input": {"file_path": "notes.md", "content": "x"}},
                        {"tool_name": "Edit", "tool_input": {"file_path": "src/a.py", "old_string": "a",
                                                             "new_string": "b"}}):
            with self.subTest(tool=payload["tool_name"], cmd=payload["tool_input"].get("command")):
                self.assertIn("s-other", self.sessions_after(payload))

    def test_ac_004_a_session_that_only_reads_or_writes_outside_does_not(self):
        for payload in ({"tool_name": "Bash", "tool_input": {"command": "git status && ls -la"}},
                        {"tool_name": "Bash", "tool_input": {"command": "git branch -a; git remote -v"}},
                        {"tool_name": "Bash", "tool_input": {"command": "git stash list | head"}},
                        {"tool_name": "Bash", "tool_input": {"command": "git log --oneline -5 && cat README.md"}},
                        {"tool_name": "Bash", "tool_input": {"command": "python3 .claude/bin/agentic.py status"}},
                        {"tool_name": "Bash", "tool_input": {"command": "find . -name '*.py' | wc -l"}},
                        {"tool_name": "Read", "tool_input": {"file_path": "README.md"}},
                        {"tool_name": "Grep", "tool_input": {"pattern": "x"}},
                        {"tool_name": "Bash", "tool_input": {"command": "echo x > /tmp/scratch.txt"}},
                        {"tool_name": "Write", "tool_input": {"file_path": "/tmp/notes.md", "content": "x"}},
                        {"tool_name": "Write", "tool_input": {"file_path": 7, "content": "x"}}):
            with self.subTest(tool=payload["tool_name"], cmd=payload["tool_input"].get("command")):
                self.assertNotIn("s-other", self.sessions_after(payload))


if __name__ == "__main__":
    unittest.main()

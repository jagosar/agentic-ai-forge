"""Unit tests of idle.py (design 0043): the agents of a run that have made no tool call for a while."""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import idle  # noqa: E402

NOW = 1_800_000_000.0


class QuietAgentsTests(unittest.TestCase):
    def setUp(self):
        self.state = Path(tempfile.mkdtemp(prefix="idle-"))
        self.addCleanup(shutil.rmtree, self.state, True)

    def write(self, name, data):
        (self.state / name).write_text(json.dumps(data) if not isinstance(data, str) else data, encoding="utf-8")

    def seen(self, **agents):
        self.write("hook-seen.json", {"ts": NOW, "agents": agents})

    def test_a_claimed_agent_quiet_for_the_threshold_is_listed(self):
        self.write("claims.json", {"a1": "WP-01", "a2": "QA"})
        self.seen(a1={"ts": NOW - idle.IDLE_AFTER_S, "tool": "Bash", "command": "pytest -q"},
                  a2={"ts": NOW - 60, "tool": "Read", "command": ""})
        out = idle.quiet_agents(self.state, NOW)
        self.assertEqual([(q["id"], q["agent"], q["idle_s"]) for q in out], [("WP-01", "a1", idle.IDLE_AFTER_S)])

    def test_the_oldest_comes_first(self):
        self.write("claims.json", {"a1": "WP-01", "a2": "WP-02"})
        self.seen(a1={"ts": NOW - 1000, "tool": "Bash"}, a2={"ts": NOW - 5000, "tool": "Bash"})
        self.assertEqual([q["id"] for q in idle.quiet_agents(self.state, NOW)], ["WP-02", "WP-01"])

    def test_a_running_ledger_entry_counts_for_the_fallback(self):
        self.write("ledger.json", {"_stages": {}, "WP-03": {"state": "running"}, "WP-04": {"state": "done"}})
        self.seen(**{"WP-03": {"ts": NOW - 2000, "tool": "Bash"}, "WP-04": {"ts": NOW - 2000, "tool": "Bash"}})
        self.assertEqual([q["id"] for q in idle.quiet_agents(self.state, NOW)], ["WP-03"])

    def test_an_agent_with_no_claim_is_not_listed(self):
        self.seen(a9={"ts": NOW - 5000, "tool": "Bash"})
        self.assertEqual(idle.quiet_agents(self.state, NOW), [])

    def test_missing_or_malformed_files_show_nothing(self):
        self.assertEqual(idle.quiet_agents(self.state, NOW), [])
        self.write("claims.json", {"a1": "WP-01"})
        self.write("hook-seen.json", "{broken")
        self.assertEqual(idle.quiet_agents(self.state, NOW), [])
        self.write("hook-seen.json", {"agents": {"a1": {"ts": "yesterday"}}})
        self.assertEqual(idle.quiet_agents(self.state, NOW), [])


class DescribeTests(unittest.TestCase):
    def test_minutes_hours_and_the_last_command(self):
        line = idle.describe({"id": "WP-01", "agent": "a1", "idle_s": 3720, "tool": "Bash", "command": "pytest -q"})
        self.assertTrue(line.startswith("WP-01 (agent a1): no tool call for 1 h 02 min; last: Bash `pytest -q`"), line)
        short = idle.describe({"id": "QA", "agent": "QA", "idle_s": 1200, "tool": "Read", "command": ""})
        self.assertTrue(short.startswith("QA: no tool call for 20 min; last: Read;"), short)


if __name__ == "__main__":
    unittest.main()

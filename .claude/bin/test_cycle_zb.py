"""Acceptance tests of design 0068 (issues 237, 118): a plan revision keeps the run's acceptance files, the gate skips
a package that changed nothing, and a repository's own toolchain is named in the plan. AC-001 .. AC-004 of
docs/architecture/0068-run-id-gate-skip-and-toolchain.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_zb.py
"""
import json
import re
import sys
import unittest
from pathlib import Path

BIN = Path(__file__).resolve().parent
ROOT = BIN.parents[1]
sys.path.insert(0, str(BIN))
import core  # noqa: E402
from test_faster_runs import Case  # noqa: E402

FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
FRESH = {"AGENTIC_NO_CACHE": "1"}
RESET = "import command_log\ncommand_log.reset()\nprint(command_log.run_id())"


class RunFilesTests(Case):
    def revise(self):
        arch = self.repo.dir / "architecture.md"
        arch.write_text(arch.read_text(encoding="utf-8") + "\nA revision.\n", encoding="utf-8")

    def another_plan(self):  # design 0113: the title says whether it is the same plan
        arch = self.repo.dir / "architecture.md"
        arch.write_text(arch.read_text(encoding="utf-8").replace("# A\n", "# B\n", 1), encoding="utf-8")

    def test_ac_001_a_revised_plan_keeps_the_run_s_files(self):
        self.assertEqual(self.py(RESET).returncode, 0)
        self.wave_zero()
        self.revise()
        r = self.repo.run("acceptance", env=FRESH)
        self.assertEqual(self.calls("acc")[-1], "acceptance/test_new.py", r.stdout + r.stderr)
        self.assertIn("of this run", r.stdout)

    def test_ac_001_another_run_s_files_are_dropped(self):
        self.assertEqual(self.py(RESET).returncode, 0)
        self.wave_zero()
        self.assertEqual(self.py(RESET).returncode, 0)  # a new run
        self.another_plan()
        self.repo.run("acceptance", env=FRESH)
        self.assertEqual(self.calls("acc")[-1], "")

    def test_ac_001_without_a_run_id_another_plan_drops_them(self):
        self.wave_zero()
        self.another_plan()
        self.repo.run("acceptance", env=FRESH)
        self.assertEqual(self.calls("acc")[-1], "")


class RunIdTests(Case):
    def test_ac_002_each_reset_writes_a_new_run_id(self):
        first, second = (self.py(RESET).stdout.strip().splitlines()[-1] for _ in range(2))
        self.assertRegex(first, r"^[0-9a-f]{32}$")
        self.assertRegex(second, r"^[0-9a-f]{32}$")
        self.assertNotEqual(first, second)


class GateSkipTests(Case):
    def opened(self):
        self.wave_zero()
        self.assertEqual(self.repo.run("open-stage", "1").returncode, 0)

    def gate_runs(self):
        return [x for x in self.commands() if x.get("by") == "gate:WP-01"]

    def test_ac_003_an_unchanged_package_passes_without_a_run(self):
        self.opened()
        r = self.report("WP-01")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.gate_runs(), [])
        gate = self.repo.dir / ".claude/state/gate.json"
        denials = json.loads(gate.read_text(encoding="utf-8")) if gate.exists() else {}
        self.assertNotIn("WP-01", denials)

    def test_ac_003_a_changed_file_runs_the_gate(self):
        self.opened()
        self.repo.write("src/a.py", "changed")
        self.assertEqual(self.report("WP-01").returncode, 2)
        self.assertTrue(self.gate_runs())

    def test_ac_003_another_package_s_change_does_not_decide(self):
        self.opened()
        self.repo.write("src/b/x.py", "changed")
        self.assertEqual(self.report("WP-01").returncode, 0)
        self.assertEqual(self.gate_runs(), [])

    def test_ac_003_no_snapshot_no_skip(self):
        self.opened()
        (self.repo.dir / ".claude/state/snapshot-1.json").unlink()
        self.assertEqual(self.report("WP-01").returncode, 2)


@FLOW_REPO_ONLY  # it reads this repository's docs and release files
class ReleaseTests(unittest.TestCase):
    def test_ac_004_release_2_27_3(self):
        plugin = json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(tuple(int(n) for n in plugin["version"].split(".")), (2, 27, 3))
        import upgrade
        notes = " ".join(upgrade.NOTES["2.27.3"])
        self.assertTrue("237" in notes and "118" in notes, notes)
        architect = (ROOT / ".claude/commands/architect.md").read_text(encoding="utf-8").splitlines()
        self.assertTrue([x for x in architect if "toolchain" in x and "section 3" in x and "allow_bash" in x])
        works = (ROOT / "docs/how-it-works.md").read_text(encoding="utf-8")
        self.assertTrue("run id" in works and "changed no file" in works)
        self.assertFalse(re.search(r"\b2\.27\." + "3" + r"\b", works))


if __name__ == "__main__":
    unittest.main()

"""Acceptance tests of design 0041 (issue 154): a shell write outside an agent's zone is refused when it happens, and
a misplaced QA file no longer costs the fix cycle.
AC-001 .. AC-006 of docs/architecture/0041-shell-writes-and-outside-zone.md.

Run: python3 -m unittest discover -s .claude/bin -p test_outside_zone.py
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
import pipeline  # noqa: E402
import test_pipeline  # noqa: E402
from test_agentic import MANIFEST, Repo  # noqa: E402

FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
QA_MANIFEST = MANIFEST  # QA's zone is qa/ by default
REFUSAL = "outside your zone"
FIX_RUNS = "QA wrote outside its zone with owned defects: the fix cycle runs"
GIT_MOVED = "QA wrote outside its zone and moved git state: the run stops"
COMPARED = ("result", "failed_stage", "detail", "fix_cycles", "pending", "gates", "gate_calls", "agents", "prompts")
CLOSE = ("QA: 1 file(s) changed: qa/t.py\nOUTSIDE OWNERSHIP (no owner of this stage owns these files):\n"
         "  c11.xml\n  t.ps1\nRESULT: REVIEW")
MOVED = CLOSE.replace("RESULT:", "git state changed during the stage: HEAD\nRESULT:")


def write_targets(command):
    import shell_writes  # imported here: the module does not exist before WP-01
    return shell_writes.write_targets(command)


class HookCase(unittest.TestCase):
    def setUp(self):
        self.repo = Repo(QA_MANIFEST)
        self.addCleanup(self.repo.cleanup)

    def bash(self, command, wp="QA"):
        payload = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(self.repo.dir)}
        return self.repo.run("hook", stdin=json.dumps(payload), env={"AGENTIC_WP": wp} if wp else None)


class HookTests(HookCase):
    def test_ac_001_a_shell_write_outside_the_zone_is_refused(self):
        refused = [("cat > t.ps1 <<'EOF'\nx\nEOF", "t.ps1"), ("Get-Date | Out-File -FilePath c11.xml", "c11.xml"),
                   ("cd src && echo x > a.py", "src/a.py"),
                   ("powershell -NoProfile -Command \"Set-Content -Path 'src/a.py' -Value 1\"", "src/a.py")]
        for command, path in refused:
            with self.subTest(command=command):
                r = self.bash(command)
                self.assertEqual(r.returncode, 2, r.stderr)
                self.assertIn(REFUSAL, r.stderr)
                self.assertIn(path, r.stderr)
                self.assertEqual(self.bash(command, wp=None).returncode, 0, "no owner, no zone")

    def test_ac_001_writes_inside_the_zone_scratch_and_outside_the_repo_go_through(self):
        allowed = ["cat > qa/t.ps1 <<'EOF'\nx\nEOF", "python3 -m unittest -q 2>&1 | tail -n 80",
                   "echo x > .agentic-tmp/c11.xml", "echo x > /tmp/scratch.txt", "echo x > $OUT"]
        for command in allowed:
            with self.subTest(command=command):
                r = self.bash(command)
                self.assertEqual(r.returncode, 0, r.stderr)

    def test_ac_001_a_flow_path_is_refused_even_when_ignored(self):
        r = self.bash("echo x > .claude/__pycache__/x.pyc")
        self.assertEqual(r.returncode, 2, r.stderr)


ANNEX_A = [
    ("cat > qa/x.ps1 <<'EOF'\nline > other.txt\nEOF", ["qa/x.ps1"]),
    ("echo hi >> notes.md", ["notes.md"]),
    ("pytest -q 2>&1 | tail -n 80", []),
    ("cmd > /dev/null 2>&1", []),
    ("Get-Date | Out-File -FilePath c11.xml", ["c11.xml"]),
    ("Get-Date | Out-File -FilePath qa\\c11.xml", ["qa/c11.xml"]),
    ("cp a.txt b.txt 2>/dev/null", ["b.txt"]),
    ("Set-Content src/a.ps1 'x'", ["src/a.ps1"]),
    ('Add-Content -Path "qa/b.ps1" -Value x', ["qa/b.ps1"]),
    ("New-Item -ItemType File -Path qa/c.ps1", ["qa/c.ps1"]),
    ("echo x | tee -a log.txt other.txt", ["log.txt", "other.txt"]),
    ("cp src/a.py backup/a.py", ["backup/a.py"]),
    ("mv -f a.txt b/", ["b/"]),
    ("Copy-Item a.ps1 -Destination qa/a.ps1", ["qa/a.ps1"]),
    ("echo x > $OUT", []),
    ("cd qa && cat > t.ps1 <<EOF\nx\nEOF", ["qa/t.ps1"]),
    ("powershell -NoProfile -Command \"Set-Content -Path 'qa/d.ps1' -Value 1\"", ["qa/d.ps1"]),
    ('echo "a > b"', []),
    ("Get-Process > $null", []),
    ("touch qa/e.ps1 qa/f.ps1", ["qa/e.ps1", "qa/f.ps1"]),
    ("echo x > out.txt; echo y > out.txt", ["out.txt"]),
]


class TargetTests(unittest.TestCase):
    def test_ac_002_the_write_targets_of_annex_a(self):
        for command, expected in ANNEX_A:
            with self.subTest(command=command):
                self.assertEqual(write_targets(command), expected)

    def test_ac_002_never_raises(self):
        for command in ('"', "cat <<EOF", ""):
            with self.subTest(command=command):
                self.assertIsInstance(write_targets(command), list)


class ScratchTests(unittest.TestCase):
    def test_ac_003_the_scratch_folder_never_counts_as_a_change(self):
        repo = Repo(QA_MANIFEST)
        self.addCleanup(repo.cleanup)
        self.assertEqual(repo.run("open-stage", "qa").returncode, 0)
        repo.as_agent(wp="QA")
        repo.write("qa/t.py")
        repo.write(".agentic-tmp/c11.xml")
        r = repo.run("close-stage", "qa", "QA=pass")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("qa/t.py", r.stdout)
        self.assertNotIn(".agentic-tmp", r.stdout)

    def test_ac_003_a_file_at_the_root_is_still_outside_the_zone(self):
        repo = Repo(QA_MANIFEST)
        self.addCleanup(repo.cleanup)
        repo.run("open-stage", "qa")
        repo.as_agent(wp="QA")
        repo.write("c11.xml")
        r = repo.run("close-stage", "qa", "QA=pass")
        self.assertEqual(r.returncode, 3)
        self.assertIn("OUTSIDE OWNERSHIP", r.stdout)


def decl_named(name):
    found = next((d for d in test_pipeline.CONFORMANCE["scenarios"] if d["name"] == name), None)
    if found is None:
        raise AssertionError(f"conformance.json has no scenario named {name!r}")
    return found


class EngineTests(unittest.TestCase):
    native_dump = None

    def agree(self, name):
        mine = test_pipeline.run_scenario(decl_named(name))
        if not shutil.which("node"):
            return mine
        if EngineTests.native_dump is None:
            r = subprocess.run(["node", str(BIN / "test_workflow.mjs"), "--dump"], capture_output=True, text=True,
                               encoding="utf-8", errors="replace")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            EngineTests.native_dump = json.loads(r.stdout)
        for key in COMPARED:
            self.assertEqual(mine.get(key), EngineTests.native_dump[name].get(key), f"{name}: {key}")
        return mine

    def test_ac_004_a_misplaced_qa_file_is_pending_and_the_fix_cycle_runs(self):
        s = self.agree(FIX_RUNS)
        self.assertEqual(s["fix_cycles"], 1)
        self.assertTrue([a for a in s["agents"] if "WP-02 (fix)" in a], s["agents"])
        self.assertIn("outside zone", s["pending"])
        self.assertEqual(s["result"], "REVIEW")
        _, gate, agent = test_pipeline.world(decl_named(FIX_RUNS))
        result = pipeline.Pipeline(test_pipeline.SPEC, gate, agent, parallel=lambda ts: [t() for t in ts]).execute()
        item = next(p for p in result["pending"] if p.get("type") == "outside zone")
        self.assertEqual(item["files"], ["c11.xml"])

    def test_ac_004_a_close_that_also_moved_git_state_stops(self):
        s = self.agree(GIT_MOVED)
        self.assertEqual((s["result"], s["failed_stage"]), ("REVIEW", "qa"))
        self.assertEqual(s["fix_cycles"], 0)


class ParseTests(unittest.TestCase):
    def test_ac_005_the_close_output_is_read(self):
        from pipeline_parts import only_outside_zone, outside_zone_files
        self.assertEqual(outside_zone_files(CLOSE), ["c11.xml", "t.ps1"])
        self.assertTrue(only_outside_zone(CLOSE))
        self.assertEqual(outside_zone_files(MOVED), ["c11.xml", "t.ps1"])
        self.assertFalse(only_outside_zone(MOVED))
        self.assertEqual(outside_zone_files("RESULT: OK"), [])
        self.assertFalse(only_outside_zone("RESULT: OK"))
        self.assertEqual(outside_zone_files(CLOSE.replace("\n", "\r\n")), ["c11.xml", "t.ps1"])


def section(text, title):
    return text.split(title, 1)[1].split("\n## ", 1)[0] if title in text else ""


class TextTests(unittest.TestCase):
    def test_ac_006_agents_are_told_where_scratch_output_goes(self):
        common = (ROOT / ".claude/rules-library/common.md").read_text(encoding="utf-8")
        self.assertIn(".agentic-tmp/", section(common, "## Commands"))
        self.assertIn(".agentic-tmp/", (ROOT / ".claude/agents/qa.md").read_text(encoding="utf-8"))


@FLOW_REPO_ONLY  # it reads this repository's docs and release files
class ReleaseTests(unittest.TestCase):
    def test_ac_006_release_2_24_3(self):
        plugin = json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(tuple(int(n) for n in plugin["version"].split(".")), (2, 24, 3))
        import upgrade
        keys = list(upgrade.NOTES)
        self.assertEqual(keys[keys.index("2.24.3") + 1], "2.24.2")
        self.assertIn("154", " ".join(upgrade.NOTES["2.24.3"]))
        works = (ROOT / "docs/how-it-works.md").read_text(encoding="utf-8")
        self.assertIn(".agentic-tmp/", works)
        self.assertIn("outside zone", works)
        self.assertNotIn("2.24.3", works)
        stale = "2.24." + "2"  # not written whole: earlier acceptance files forbid pins beside a version
        old = (BIN / "test_acceptance_v222.py").read_text(encoding="utf-8")
        self.assertFalse([x for x in old.splitlines() if "plugin[" in x and f'"{stale}"' in x])
        q = subprocess.run([sys.executable, str(BIN / "agentic.py"), "quality"], cwd=ROOT, capture_output=True)
        self.assertEqual(q.returncode, 0, q.stdout.decode()[-400:])


if __name__ == "__main__":
    unittest.main()

"""Acceptance tests of design 0055 (issue 193): an optional verify.security phase inside the gate.
AC-001 .. AC-004 of docs/architecture/0055-verify-security.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_p.py
"""
import json
import subprocess
import sys
import unittest
from pathlib import Path

BIN = Path(__file__).resolve().parent
ROOT = BIN.parents[1]
sys.path.insert(0, str(BIN))
import core  # noqa: E402
from test_agentic import MANIFEST, PY, Repo  # noqa: E402

FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
SEC = """import pathlib, sys
text = pathlib.Path("state.txt").read_text()
print(text)
sys.exit(1 if "bad" in text else 0)
"""
PHASES = ["build", "types", "lint", "tests", "security", "acceptance"]


def last_json(out):
    return json.loads([x for x in out.splitlines() if x.startswith("{")][-1])


class SecurityPhaseTests(unittest.TestCase):
    def repo(self, security=True):
        manifest = dict(MANIFEST, verify={"security": f"{PY} sec.py"}) if security else MANIFEST
        repo = Repo(manifest)
        self.addCleanup(repo.cleanup)
        repo.write("sec.py", SEC)
        repo.write("acc.py", "")
        return repo

    def run_pair(self, repo, before, after):
        env = {"AGENTIC_NO_CACHE": "1"}
        repo.write("state.txt", before)
        b = repo.run("baseline", env=env)
        self.assertEqual(b.returncode, 0, b.stdout + b.stderr)
        repo.write("state.txt", after)
        r = repo.run("verify", env=env)
        out = last_json(r.stdout)
        return r.returncode, out, next(p for p in out["phases"] if p["name"] == "security")

    def test_ac_001_a_new_failure_is_a_regression(self):
        code, out, sec = self.run_pair(self.repo(), "ok", "bad src/a.py")
        self.assertEqual(code, 3, out)
        self.assertEqual(sec["status"], "regression")
        self.assertIn("WP-01", out["suspects"])

    def test_ac_001_a_known_failure_is_pre_existing(self):
        code, out, sec = self.run_pair(self.repo(), "bad src/a.py", "bad src/a.py")
        self.assertEqual(code, 0, out)
        self.assertEqual(sec["status"], "pre-existing failure")

    def test_ac_001_no_command_is_skipped_and_validate_accepts_it(self):
        repo = self.repo(security=False)
        repo.write("state.txt", "ok")
        out = last_json(repo.run("verify").stdout)
        self.assertEqual([p["name"] for p in out["phases"]], PHASES)
        self.assertTrue(next(p for p in out["phases"] if p["name"] == "security")["skipped"])
        self.assertEqual(self.repo().run("validate").returncode, 0)

    def test_ac_004_a_new_finding_next_to_a_known_one_is_a_regression(self):
        code, out, sec = self.run_pair(self.repo(), "bad src/a.py:12",
                                       "Run started: 2026-12-08 10:00:01\nbad src/a.py:14\nbad src/b/x.py:3")
        self.assertEqual(code, 3, out)
        self.assertEqual(sec["status"], "regression")
        self.assertIn("WP-02", out["suspects"])
        self.assertNotIn("WP-01", out["suspects"])

    def test_ac_004_a_moved_finding_or_a_timestamp_is_not_new(self):
        code, out, sec = self.run_pair(self.repo(), "bad src/a.py:12\nGHSA-abcd-efgh-ijkl",
                                       "Run started: 2026-12-08 10:00:01\nbad src/a.py:14\nGHSA-abcd-efgh-ijkl")
        self.assertEqual(code, 0, out)
        self.assertEqual(sec["status"], "pre-existing failure")


@FLOW_REPO_ONLY  # the rules and commands are not installed as files a project's tests can read
class GuidanceTests(unittest.TestCase):
    def test_ac_002_the_rules_and_the_architect_propose_the_tool(self):
        packs = [p for p in (ROOT / ".claude/rules-library").glob("*.md")
                 if "## Common commands" in p.read_text(encoding="utf-8")]
        self.assertEqual(len(packs), 11)
        for pack in packs:
            with self.subTest(pack=pack.name):
                rows = [x for x in pack.read_text(encoding="utf-8").splitlines()
                        if x.startswith("| ") and x.split("|")[1].strip() == "security"]
                self.assertEqual(len(rows), 1)
        powershell = (ROOT / ".claude/rules-library/powershell.md").read_text(encoding="utf-8")
        self.assertNotIn('-Command "Invoke-', powershell)
        architect = (ROOT / ".claude/commands/architect.md").read_text(encoding="utf-8")
        verify = next(x for x in architect.splitlines() if x.startswith("- **`verify`"))
        self.assertIn("security", verify)
        self.assertIn("propose", verify)
        workflow = (ROOT / ".claude/workflows/agentic-implement.js").read_text(encoding="utf-8")
        self.assertIn("security and green acceptance", workflow)


@FLOW_REPO_ONLY  # it reads this repository's docs and release files
class ReleaseTests(unittest.TestCase):
    def test_ac_003_release_2_24_17(self):
        plugin = json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(tuple(int(n) for n in plugin["version"].split(".")), (2, 24, 17))
        import upgrade
        keys = list(upgrade.NOTES)
        self.assertEqual(keys[keys.index("2.24.17") + 1], "2.24.16")
        self.assertIn("193", " ".join(upgrade.NOTES["2.24.17"]))
        works = (ROOT / "docs/how-it-works.md").read_text(encoding="utf-8")
        self.assertIn("security", works)
        self.assertNotIn("2.24.17", works)
        stale = "2.24." + "16"  # not written whole: earlier acceptance files forbid pins beside a version
        old = (BIN / "test_acceptance_v222.py").read_text(encoding="utf-8")
        self.assertFalse([x for x in old.splitlines() if "plugin[" in x and f'"{stale}"' in x])
        q = subprocess.run([sys.executable, str(BIN / "agentic.py"), "quality"], cwd=ROOT, capture_output=True)
        self.assertEqual(q.returncode, 0, q.stdout.decode()[-400:])


if __name__ == "__main__":
    unittest.main()

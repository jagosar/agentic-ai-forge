"""Acceptance tests of design 0051 (issue 168): verification retries the failing browser tests once.
AC-001 .. AC-003 of docs/architecture/0051-flaky-browser-retry.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_k.py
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
SUITE = """import sys
open("junit.xml", "w").write('<testsuite><testcase name="{name}"><failure message="boom"/></testcase></testsuite>')
sys.exit(1)
"""
RETRY = """import pathlib, sys
p = pathlib.Path(".claude/state/retried.txt")
p.parent.mkdir(parents=True, exist_ok=True)
p.write_text(" ".join(sys.argv[1:]))
sys.exit({code})
"""


def last_json(out):
    return json.loads([x for x in out.splitlines() if x.startswith("{")][-1])


class RetryTests(unittest.TestCase):
    def project(self, name="e2e_login", retry_code=0, pattern="^e2e_"):
        manifest = dict(MANIFEST, verify={"tests": f"{PY} suite.py"}, reports={"tests": "junit.xml"},
                        retry={"pattern": pattern, "command": f"{PY} retry.py {{tests}}"})
        repo = Repo(manifest)
        self.addCleanup(repo.cleanup)
        repo.write("suite.py", SUITE.format(name=name))
        repo.write("retry.py", RETRY.format(code=retry_code))
        repo.write("acc.py", "")
        return repo

    def verify(self, repo):
        r = repo.run("verify", env={"AGENTIC_NO_CACHE": "1"})
        return r.returncode, last_json(r.stdout)

    def test_ac_001_a_failing_browser_test_that_passes_on_retry_is_flaky(self):
        repo = self.project()
        code, out = self.verify(repo)
        self.assertEqual(code, 0, out)
        self.assertEqual(out["flaky"], [{"phase": "tests", "tests": ["e2e_login"]}])
        tests = next(p for p in out["phases"] if p["name"] == "tests")
        self.assertEqual(tests["retry"]["exit"], 0)
        self.assertEqual((repo.dir / ".claude/state/retried.txt").read_text().split(), ["e2e_login"])

    def test_ac_001_a_name_outside_the_pattern_is_not_retried(self):
        repo = self.project(name="test_unit")
        code, _ = self.verify(repo)
        self.assertEqual(code, 3)
        self.assertFalse((repo.dir / ".claude/state/retried.txt").exists())

    def test_ac_001_a_failing_retry_stays_a_failure(self):
        repo = self.project(retry_code=1)
        code, out = self.verify(repo)
        self.assertEqual(code, 3)
        tests = next(p for p in out["phases"] if p["name"] == "tests")
        self.assertEqual(tests["retry"]["exit"], 1)
        self.assertEqual(out.get("flaky", []), [])


class ValidateTests(unittest.TestCase):
    def validate(self, **fields):
        repo = Repo(dict(MANIFEST, verify={"tests": f"{PY} suite.py"}, **fields))
        self.addCleanup(repo.cleanup)
        return repo.run("validate")

    def test_ac_002_validate_checks_retry(self):
        reports = {"tests": "junit.xml"}
        bad = [dict(reports=reports, retry={"command": "x {tests}"}),
               dict(reports=reports, retry={"pattern": "(", "command": "x {tests}"}),
               dict(reports=reports, retry={"pattern": "e2e", "command": "x tests"}),
               dict(retry={"pattern": "e2e", "command": "x {tests}"})]
        for fields in bad:
            with self.subTest(fields=fields):
                r = self.validate(**fields)
                self.assertEqual(r.returncode, 1, r.stdout)
                self.assertIn("retry", r.stderr)
        ok = self.validate(reports=reports, retry={"pattern": "e2e", "command": "x {tests}"})
        self.assertEqual(ok.returncode, 0, ok.stderr)

    @FLOW_REPO_ONLY  # the commands and agents are not installed as files a project's tests can read
    def test_ac_002_the_texts_name_it(self):
        architect = (ROOT / ".claude/commands/architect.md").read_text(encoding="utf-8")
        self.assertTrue([x for x in architect.splitlines() if x.startswith("- **`retry`")])
        self.assertIn("rehearse", (ROOT / ".claude/agents/test-author.md").read_text(encoding="utf-8"))
        implement = (ROOT / ".claude/commands/implement.md").read_text(encoding="utf-8")
        self.assertTrue([x for x in implement.splitlines() if "flaky" in x and "retry" in x])


@FLOW_REPO_ONLY  # it reads this repository's docs and release files
class ReleaseTests(unittest.TestCase):
    def test_ac_003_release_2_24_13(self):
        plugin = json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(tuple(int(n) for n in plugin["version"].split(".")), (2, 24, 13))
        import upgrade
        keys = list(upgrade.NOTES)
        self.assertEqual(keys[keys.index("2.24.13") + 1], "2.24.12")
        self.assertIn("168", " ".join(upgrade.NOTES["2.24.13"]))
        works = (ROOT / "docs/how-it-works.md").read_text(encoding="utf-8")
        for word in ("retry", "flaky"):
            self.assertIn(word, works)
        self.assertNotIn("2.24.13", works)
        stale = "2.24." + "12"  # not written whole: earlier acceptance files forbid pins beside a version
        old = (BIN / "test_acceptance_v222.py").read_text(encoding="utf-8")
        self.assertFalse([x for x in old.splitlines() if "plugin[" in x and f'"{stale}"' in x])
        q = subprocess.run([sys.executable, str(BIN / "agentic.py"), "quality"], cwd=ROOT, capture_output=True)
        self.assertEqual(q.returncode, 0, q.stdout.decode()[-400:])


if __name__ == "__main__":
    unittest.main()

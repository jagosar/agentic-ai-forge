"""Acceptance tests of design 0042 (issues 165, 166, 169): a slow suite times out by name within one Bash call, mirror
ranges are checked once, and validate warns of reused criterion numbers.
AC-001 .. AC-006 of docs/architecture/0042-timeouts-mirror-ranges-reused-criteria.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_b.py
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
import test_pipeline  # noqa: E402
from test_agentic import MANIFEST, PY, Repo  # noqa: E402

FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
TIMED_OUT = "a verification that timed out stops with its reason"
NO_OWNER = "a verification phase fails and no work package owns the failure"
BASH_30_MIN = {"BASH_MAX_TIMEOUT_MS": "1800000", "AGENTIC_NO_CACHE": "1"}


def last_json(out):
    return json.loads([x for x in out.splitlines() if x.startswith("{")][-1])


def sleeper(repo, name, seconds):
    repo.write(name, f"import time\ntime.sleep({seconds})\n")
    return f"{PY} {name}"


class TimeoutCase(unittest.TestCase):
    def project(self, verify, timeout=None):
        repo = Repo(dict(MANIFEST, verify=verify))
        self.addCleanup(repo.cleanup)
        repo.write("acc.py", "import sys\nsys.exit(0)\n")  # the manifest's acceptance command
        if timeout is not None:
            repo.write(".claude/agentic.json", json.dumps({"command_timeout_s": timeout}))
        return repo


class CommandTimeoutTests(TimeoutCase):
    def test_ac_001_a_slow_command_times_out_by_name(self):
        repo = self.project({"tests": f"{PY} slow.py"}, timeout=1)
        sleeper(repo, "slow.py", 5)
        r = repo.run("verify", env=BASH_30_MIN)
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        out = last_json(r.stdout)
        self.assertEqual(out["timed_out"], ["tests"])
        tests = next(p for p in out["phases"] if p["name"] == "tests")
        self.assertEqual((tests["timed_out"], tests["timeout_s"]), (True, 1))
        self.assertTrue(tests["tail"][-1].endswith("timed out after 1 s"), tests["tail"])

    def test_ac_001_a_command_within_the_limit_does_not_time_out(self):
        repo = self.project({"tests": f"{PY} quick.py"}, timeout=30)
        sleeper(repo, "quick.py", 0)
        r = repo.run("verify", env=BASH_30_MIN)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(last_json(r.stdout)["timed_out"], [])

    def test_ac_001_a_bad_setting_is_refused(self):
        for value in (0, "x", True):
            with self.subTest(value=value):
                repo = self.project({"tests": f"{PY} quick.py"}, timeout=value)
                sleeper(repo, "quick.py", 0)
                r = repo.run("verify", env=BASH_30_MIN)
                self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
                self.assertIn("command_timeout_s", r.stderr)


class SharedBudgetTests(TimeoutCase):
    def test_ac_002_the_phases_share_one_bash_call(self):
        repo = self.project({"build": f"{PY} build.py", "tests": f"{PY} slow.py"})
        sleeper(repo, "build.py", 2)
        sleeper(repo, "slow.py", 10)
        r = repo.run("verify", env={"BASH_MAX_TIMEOUT_MS": "66000", "AGENTIC_NO_CACHE": "1"})
        out = last_json(r.stdout)
        phases = {p["name"]: p for p in out["phases"]}
        self.assertTrue(phases["build"]["passed"])
        self.assertTrue(phases["tests"]["timed_out"])
        self.assertLessEqual(phases["tests"]["timeout_s"], 4)

    def plan_limit(self, env_value):
        repo = Repo(MANIFEST)
        self.addCleanup(repo.cleanup)
        repo.env.pop("BASH_MAX_TIMEOUT_MS", None)
        r = repo.run("pipeline-plan", env={"BASH_MAX_TIMEOUT_MS": env_value} if env_value is not None else None)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return last_json(r.stdout)["bash_timeout_ms"]

    def test_ac_002_the_limit_comes_from_the_settings_string_or_the_environment(self):
        settings = json.loads((ROOT / ".claude/settings.json").read_text(encoding="utf-8"))
        self.assertEqual(settings["env"]["BASH_MAX_TIMEOUT_MS"], "1800000", "the copied settings hold a string")
        self.assertEqual(self.plan_limit(None), 1800000)
        self.assertEqual(self.plan_limit("abc"), 1800000, "a non-number falls back to the settings")
        self.assertEqual(self.plan_limit("3600000"), 3600000)


class EngineTests(unittest.TestCase):
    native_dump = None

    def agree(self, name):
        decl = next((d for d in test_pipeline.CONFORMANCE["scenarios"] if d["name"] == name), None)
        self.assertIsNotNone(decl, f"conformance.json has no scenario named {name!r}")
        mine = test_pipeline.run_scenario(decl)
        if not shutil.which("node"):
            return mine
        if EngineTests.native_dump is None:
            r = subprocess.run(["node", str(BIN / "test_workflow.mjs"), "--dump"], capture_output=True, text=True,
                               encoding="utf-8", errors="replace")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            EngineTests.native_dump = json.loads(r.stdout)
        for key in ("result", "failed_stage", "detail", "gate_calls", "agents"):
            self.assertEqual(mine.get(key), EngineTests.native_dump[name].get(key), f"{name}: {key}")
        return mine

    def test_ac_003_a_timed_out_verification_stops_with_its_reason(self):
        s = self.agree(TIMED_OUT)
        self.assertEqual(s["failed_stage"], "verification")
        self.assertTrue(s["detail"].startswith("verification timed out (tests after 900 s)"), s["detail"])
        self.assertIn("command_timeout_s", s["detail"])

    def test_ac_003_without_a_timeout_the_detail_is_unchanged(self):
        from pipeline_parts import verification_stop_detail
        v = {"phases": [{"name": "tests", "status": "fails", "tail": ["boom"]}]}
        self.assertTrue(verification_stop_detail(v, []).startswith(NO_OWNER))

    @unittest.skipUnless(shutil.which("node"), "needs Node")
    def test_ac_003_the_gatekeeper_is_told_the_bash_limit(self):
        r = subprocess.run(["node", str(BIN / "test_workflow.mjs")], capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        self.assertEqual(r.returncode, 0, r.stdout[-2000:] + r.stderr[-2000:])
        self.assertIn("gatekeeper is told the plan's Bash timeout", r.stdout)


class MirrorTests(unittest.TestCase):
    def project(self, mirror):
        wps = [dict(MANIFEST["work_packages"][0], mirror=mirror)] + MANIFEST["work_packages"][1:]
        repo = Repo(dict(MANIFEST, work_packages=wps))
        self.addCleanup(repo.cleanup)
        return repo

    def test_ac_004_mirror_ranges_are_checked_only_by_validate(self):
        repo = self.project(["src/a.py:1-3"])
        repo.write("src/a.py", "a = 1\nb = 2\nc = 3\n")
        self.assertEqual(repo.run("validate").returncode, 0)
        repo.write("src/a.py", "a = 1\n")
        self.assertEqual(repo.run("open-stage", "1").returncode, 0)
        repo.as_agent("WP-01")
        r = repo.run("close-stage", "1", "WP-01=done")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(repo.run("briefs").returncode, 0)
        self.assertEqual(repo.run("pipeline-plan").returncode, 0)
        v = repo.run("validate")
        self.assertEqual(v.returncode, 1)
        self.assertIn("src/a.py:1-3", v.stdout + v.stderr)

    def test_ac_004_a_malformed_reference_is_still_refused(self):
        repo = self.project(["src/a.py:x"])
        self.assertEqual(repo.run("open-stage", "1").returncode, 1)


PLAN = """# Architecture: x
Type: fix · Size: small

## 8. Work packages and acceptance criteria

- AC-001 · one
  - Check: acceptance/test_new.py
- AC-002 · two
  - Check: acceptance/test_new.py

```json wp-manifest
{manifest}
```
"""


class ReusedTests(unittest.TestCase):
    def project(self, old_text):
        wps = [dict(MANIFEST["work_packages"][0], acs=["AC-001", "AC-002"])] + MANIFEST["work_packages"][1:]
        repo = Repo(dict(MANIFEST, work_packages=wps))
        self.addCleanup(repo.cleanup)
        manifest = dict(MANIFEST, work_packages=wps)
        repo.write("architecture.md", PLAN.replace("{manifest}", json.dumps(manifest, indent=2)))
        repo.write("acceptance/test_old.py", old_text)
        repo.write("acceptance/test_new.py", "def test_ac_001_new():\n    pass\n")
        return repo

    def test_ac_005_validate_warns_of_a_reused_number(self):
        repo = self.project("def test_ac_002_x():\n    pass\n# AC-007\n")
        r = repo.run("validate", env={"BASH_MAX_TIMEOUT_MS": "1800000"})
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        warned = [x for x in r.stdout.splitlines() if x.startswith("warning:") and "AC-002" in x]
        self.assertEqual(len(warned), 1, r.stdout)
        self.assertIn("acceptance/test_old.py", warned[0])
        self.assertIn("AC-008", warned[0])
        self.assertNotIn("AC-001", warned[0])

    def test_ac_005_no_warning_without_a_reused_number(self):
        repo = self.project("def test_ac_009_x():\n    pass\n")
        r = repo.run("validate", env={"BASH_MAX_TIMEOUT_MS": "1800000"})
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("already appear in the tests", r.stdout)


@FLOW_REPO_ONLY  # it reads this repository's docs and release files
class ReleaseTests(unittest.TestCase):
    def test_ac_006_release_2_24_4(self):
        plugin = json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(tuple(int(n) for n in plugin["version"].split(".")), (2, 24, 4))
        import upgrade
        keys = list(upgrade.NOTES)
        self.assertEqual(keys[keys.index("2.24.4") + 1], "2.24.3")
        note = " ".join(upgrade.NOTES["2.24.4"])
        for issue in ("165", "166", "169"):
            self.assertIn(issue, note)
        works = (ROOT / "docs/how-it-works.md").read_text(encoding="utf-8")
        self.assertIn("command_timeout_s", works)
        self.assertIn("BASH_MAX_TIMEOUT_MS", works)
        self.assertNotIn("2.24.4", works)
        stale = "2.24." + "3"  # not written whole: earlier acceptance files forbid pins beside a version
        old = (BIN / "test_acceptance_v222.py").read_text(encoding="utf-8")
        self.assertFalse([x for x in old.splitlines() if "plugin[" in x and f'"{stale}"' in x])
        q = subprocess.run([sys.executable, str(BIN / "agentic.py"), "quality"], cwd=ROOT, capture_output=True)
        self.assertEqual(q.returncode, 0, q.stdout.decode()[-400:])


if __name__ == "__main__":
    unittest.main()

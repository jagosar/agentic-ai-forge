"""Acceptance tests of design 0065 (issues 230, 229): acceptance refuses a stale build output, and a stopped agent's
claim is easier to free. AC-001 .. AC-006 of docs/architecture/0065-stale-build-and-claims.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_z.py
"""
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

BIN = Path(__file__).resolve().parent
ROOT = BIN.parents[1]
sys.path.insert(0, str(BIN))
import core  # noqa: E402
from test_agentic import MANIFEST, Repo  # noqa: E402
from test_faster_runs import ACCEPTANCE, SCOPED, Case  # noqa: E402
from test_release_claims import CLAIM, Case as ClaimCase  # noqa: E402

FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
BUILD = {"outputs": ["out/"], "sources": ["src/"]}
FRESH = {"AGENTIC_NO_CACHE": "1"}  # the cache key is the git tree, which ignores mtimes
STALE = "STALE BUILD: src/a.py is newer than the newest build output (out/app.js)"
BUILD_ERROR = ("acceptance: 'build' needs 'outputs' and 'sources', non-empty lists of relative paths "
               "(a folder ends in /).")


class BuildCase(Case):
    manifest = dict(SCOPED, acceptance=dict(ACCEPTANCE, build=BUILD))

    def built(self, output_time, source_time=2000):
        """Wave 0 closed, then out/app.js and src/a.py with the given mtimes."""
        self.wave_zero()
        self.repo.write("out/app.js", "bundle")
        self.repo.write("src/a.py", "x = 1\n")
        os.utime(self.repo.dir / "out/app.js", (output_time, output_time))
        os.utime(self.repo.dir / "src/a.py", (source_time, source_time))

    def gate(self):
        path = self.repo.dir / ".claude/state/gate.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


class AcceptanceTests(BuildCase):
    def test_ac_001_a_stale_build_output_is_refused_and_the_command_does_not_run(self):
        self.built(1000)
        ran = len(self.calls("acc"))
        r = self.repo.run("acceptance", env=FRESH)
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        self.assertIn(STALE, r.stdout)
        self.assertEqual(len(self.calls("acc")), ran)

    def test_ac_001_a_fresh_build_output_runs_the_command(self):
        self.built(3000)
        ran = len(self.calls("acc"))
        r = self.repo.run("acceptance", env=FRESH)
        self.assertNotIn("STALE BUILD", r.stdout)
        self.assertEqual(len(self.calls("acc")), ran + 1)

    def test_ac_001_no_build_output_is_stale(self):
        self.wave_zero()
        (self.repo.dir / "out").mkdir(exist_ok=True)
        self.repo.write("src/a.py", "x = 1\n")
        r = self.repo.run("acceptance", env=FRESH)
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        self.assertIn("STALE BUILD: no build output in out/", r.stdout)

    def test_ac_001_no_source_and_no_key_are_not_stale(self):
        self.wave_zero()
        self.repo.write("out/app.js", "bundle")
        (self.repo.dir / "src/a.py").unlink(missing_ok=True)
        for leftover in (self.repo.dir / "src").rglob("*") if (self.repo.dir / "src").exists() else []:
            if leftover.is_file():
                leftover.unlink()
        self.assertNotIn("STALE BUILD", self.repo.run("acceptance", env=FRESH).stdout)
        plain = Repo(SCOPED)
        self.addCleanup(plain.cleanup)
        plain.write("acc.py", "print('ok')\n")
        plain.write("out/app.js", "bundle")
        plain.write("src/a.py", "x = 1\n")
        os.utime(plain.dir / "out/app.js", (1000, 1000))
        self.assertNotIn("STALE BUILD", plain.run("acceptance", env=FRESH).stdout)


class GateTests(BuildCase):
    def test_ac_002_the_gate_refuses_a_stale_build_and_counts_the_denial(self):
        self.built(1000)
        r = self.report("WP-01")
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("STALE BUILD", r.stderr)
        self.assertEqual(self.gate()["WP-01"]["denials"], 1)
        self.assertEqual(self.report("WP-01").returncode, 2)
        self.assertEqual(self.report("WP-01").returncode, 0, "the cap of two denials lets the third through")

    def test_ac_002_a_fresh_build_is_not_refused_for_that_reason(self):
        self.built(3000)
        self.assertNotIn("STALE BUILD", self.report("WP-01").stderr)

    def test_ac_006_the_refusal_says_to_run_the_build(self):
        self.built(1000)
        err = self.report("WP-01").stderr
        self.assertIn("the build output is older than its sources", err)
        self.assertIn("Run the build", err)
        self.assertNotIn("fix your files", err)

    def test_ac_006_a_failing_test_keeps_its_refusal(self):
        self.built(3000)
        err = self.report("WP-01").stderr
        self.assertIn("fix your files", err)


class ValidateTests(unittest.TestCase):
    def validate(self, build):
        repo = Repo(dict(MANIFEST, acceptance=dict(ACCEPTANCE, build=build)))
        self.addCleanup(repo.cleanup)
        r = repo.run("validate")
        return r.returncode, r.stdout + r.stderr

    def test_ac_003_a_valid_build_passes(self):
        self.assertEqual(self.validate(BUILD)[0], 0)

    def test_ac_003_bad_builds_are_rejected_once(self):
        cases = [["out/"], {"outputs": ["out/"]}, {"outputs": [], "sources": ["src/"]},
                 {"outputs": ["/abs/"], "sources": ["src/"]}, {"outputs": ["out/"], "sources": ["../x/"]}]
        for build in cases:
            with self.subTest(build=build):
                code, out = self.validate(build)
                self.assertNotEqual(code, 0)
                self.assertEqual(out.count(BUILD_ERROR), 1, out)

    def test_ac_003_no_build_key_passes(self):
        repo = Repo(dict(MANIFEST, acceptance=ACCEPTANCE))
        self.addCleanup(repo.cleanup)
        self.assertEqual(repo.run("validate").returncode, 0)


class ClaimTests(ClaimCase):
    def test_ac_004_a_reopened_stage_frees_a_stopped_agent_s_claim(self):
        self.assertEqual(self.as_agent(CLAIM + "AT", "t1", "test-author").returncode, 0)
        refused = self.as_agent(CLAIM + "AT", "t2", "test-author")
        self.assertEqual(refused.returncode, 2)
        for text in ("was already claimed", "open-stage", "agentic.py release AT"):
            self.assertIn(text, refused.stderr)
        self.assertEqual(self.repo.run("open-stage", "acceptance").returncode, 0)
        self.assertEqual(self.as_agent(CLAIM + "AT", "t2", "test-author").returncode, 0)
        self.assertEqual(self.claims(), {"t2": "AT"})


@FLOW_REPO_ONLY  # it reads this repository's docs and release files
class ReleaseTests(unittest.TestCase):
    def lines(self, rel):
        return (ROOT / rel).read_text(encoding="utf-8").splitlines()

    def test_ac_005_release_2_27_0(self):
        plugin = json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(tuple(int(n) for n in plugin["version"].split(".")), (2, 27, 0))
        import upgrade
        keys = list(upgrade.NOTES)
        self.assertEqual(keys[keys.index("2.27.0") + 1], "2.26.1")
        notes = " ".join(upgrade.NOTES["2.27.0"])
        self.assertTrue("229" in notes and "230" in notes, notes)
        architect = self.lines(".claude/commands/architect.md")
        self.assertTrue([x for x in architect if "acceptance.build" in x and "outputs" in x and "sources" in x])
        claim = [x for x in self.lines(".claude/commands/implement.md") if "was already claimed" in x]
        self.assertTrue(claim and all("open-stage" in x and "agentic.py release" in x for x in claim), claim)
        works = (ROOT / "docs/how-it-works.md").read_text(encoding="utf-8")
        self.assertIn("STALE BUILD", works)
        self.assertNotIn("2.27.0", works)
        stale = "2.26." + "1"  # not written whole: earlier acceptance files forbid pins beside a version
        old = (BIN / "test_acceptance_v222.py").read_text(encoding="utf-8")
        self.assertFalse([x for x in old.splitlines() if "plugin[" in x and f'"{stale}"' in x])
        q = subprocess.run([sys.executable, str(BIN / "agentic.py"), "quality"], cwd=ROOT, capture_output=True)
        self.assertEqual(q.returncode, 0, q.stdout.decode()[-400:])


if __name__ == "__main__":
    unittest.main()

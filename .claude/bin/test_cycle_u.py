"""Acceptance tests of design 0060 (issues 204 and 206): validate warns about criteria a package cannot pass in its
wave, and the docs run when only reflex findings are left.
AC-001 .. AC-003 of docs/architecture/0060-wave-reach-and-reflex-docs.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_u.py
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
from test_agentic import MANIFEST, Repo  # noqa: E402

FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
REFLEX = "reflex findings at the fix limit still get documentation"
FLOOR = "a floor finding at the fix limit gets no documentation"
COMPARED = ("result", "failed_stage", "detail", "fix_cycles", "pending", "gates", "agents", "prompts")
WARNING = "AC-001 (WP-01, wave 1) names src/c.py, a file of WP-03 in wave 2"


def plan(criterion_line, wp_extra="", waves=None):
    """architecture.md with a section 8 holding AC-001 (owned by WP-01) and the manifest."""
    manifest = json.loads(json.dumps(MANIFEST))
    manifest["work_packages"][0]["acs"] = ["AC-001"]
    for wp in manifest["work_packages"]:
        wp["wave"] = (waves or {}).get(wp["id"], wp["wave"])
        if wp["wave"] == 1:
            wp["depends_on"] = []
    return ("# Architecture: t\nType: feature · Size: small\n\n## 8. Work packages and acceptance criteria\n\n"
            "### Acceptance criteria\n\n- AC-001 · t\n" + criterion_line + "\n  - WP: WP-01\n\n"
            "### Work packages\n\n#### WP-01 · a\n\n- Files: `src/a.py`.\n\n#### WP-03 · c\n\n- Files: `src/c.py`."
            + wp_extra + "\n\n```json wp-manifest\n" + json.dumps(manifest, indent=2) + "\n```\n")


class WaveReachTests(unittest.TestCase):
    def validate(self, text):
        repo = Repo()
        self.addCleanup(repo.cleanup)
        (repo.dir / "architecture.md").write_text(text, encoding="utf-8")
        r = repo.run("validate")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return r.stdout

    def test_ac_001_a_criterion_naming_a_later_waves_file_is_warned(self):
        out = self.validate(plan("  - Check: reads `src/c.py`"))
        self.assertTrue([x for x in out.splitlines() if x.startswith("warning: " + WARNING)], out)

    def test_ac_001_its_own_file_or_the_same_wave_gives_nothing(self):
        self.assertNotIn("names src/", self.validate(plan("  - Check: reads `src/a.py:1-3`")))
        same = plan("  - Check: reads `src/c.py`", waves={"WP-03": 1})
        self.assertNotIn("names src/", self.validate(same))

    def test_ac_001_a_path_only_in_a_work_package_block_gives_nothing(self):
        self.assertNotIn("names src/", self.validate(plan("  - Check: reads nothing", " It reads `src/c.py`.")))

    def test_ac_001_the_pure_function(self):
        import manifest_check
        manifest = json.loads(json.dumps(MANIFEST))
        manifest["work_packages"][0]["acs"] = ["AC-001"]
        found = manifest_check.wave_reach_warnings(manifest, plan("  - Check: reads `src/c.py`"))
        self.assertEqual(len(found), 1)
        self.assertTrue(found[0].startswith(WARNING))
        self.assertEqual(manifest_check.wave_reach_warnings(manifest, ""), [])


def both(name):
    decl = next((d for d in test_pipeline.CONFORMANCE["scenarios"] if d["name"] == name), None)
    assert decl is not None, f"conformance.json has no scenario named {name!r}"
    mine = test_pipeline.run_scenario(decl)
    if shutil.which("node"):
        r = subprocess.run(["node", str(BIN / "test_workflow.mjs"), "--dump"], capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        assert r.returncode == 0, r.stderr
        theirs = json.loads(r.stdout)[name]
        for key in COMPARED:
            assert mine.get(key) == theirs.get(key), key
    return mine


class ReflexDocsTests(unittest.TestCase):
    def test_ac_002_only_reflex_findings_left_still_get_documentation(self):
        mine = both(REFLEX)
        self.assertEqual(mine["result"], "REVIEW")
        self.assertIn("doc-updater:doc-updater", mine["agents"])
        self.assertIn("fix limit reached", mine["pending"])

    def test_ac_002_a_floor_finding_left_gets_none(self):
        mine = both(FLOOR)
        self.assertEqual(mine["result"], "REVIEW")
        self.assertNotIn("doc-updater:doc-updater", mine["agents"])

    def test_ac_002_docs_safe(self):
        import findings
        high = frozenset({"critical", "high"})
        reflex = {"type": "fix limit reached", "tier": "reflex", "severity": "low"}
        floor = {"type": "design", "tier": "floor", "severity": "high"}
        self.assertTrue(findings.docs_safe([reflex], "PASS", [reflex], high))
        self.assertFalse(findings.docs_safe([reflex], "PASS", [reflex, floor], high))
        self.assertFalse(findings.docs_safe([reflex], "BLOCKER", [reflex], high))
        self.assertFalse(findings.docs_safe([floor], "PASS", [reflex], high))


@FLOW_REPO_ONLY  # it reads this repository's docs and release files
class ReleaseTests(unittest.TestCase):
    def test_ac_003_release_2_24_22(self):
        plugin = json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(tuple(int(n) for n in plugin["version"].split(".")), (2, 24, 22))
        import upgrade
        keys = list(upgrade.NOTES)
        self.assertEqual(keys[keys.index("2.24.22") + 1], "2.24.21")
        notes = " ".join(upgrade.NOTES["2.24.22"])
        self.assertTrue("204" in notes and "206" in notes)
        works = (ROOT / "docs/how-it-works.md").read_text(encoding="utf-8")
        self.assertTrue([x for x in works.splitlines() if "reflex" in x and "doc-updater" in x])
        self.assertFalse("2.24.22" in works)
        architect = (ROOT / ".claude/commands/architect.md").read_text(encoding="utf-8")
        own = architect.split("## 4. Self-validation", 1)[1].split("\n## ", 1)[0]
        self.assertTrue("later wave" in own)
        implement = (ROOT / ".claude/commands/implement.md").read_text(encoding="utf-8")
        self.assertTrue([x for x in implement.splitlines() if x.startswith("- **Documentation") and "reflex" in x])
        stale = "2.24." + "21"  # not written whole: earlier acceptance files forbid pins beside a version
        old = (BIN / "test_acceptance_v222.py").read_text(encoding="utf-8")
        self.assertFalse([x for x in old.splitlines() if "plugin[" in x and f'"{stale}"' in x])
        q = subprocess.run([sys.executable, str(BIN / "agentic.py"), "quality"], cwd=ROOT, capture_output=True)
        self.assertEqual(q.returncode, 0, q.stdout.decode()[-400:])


if __name__ == "__main__":
    unittest.main()

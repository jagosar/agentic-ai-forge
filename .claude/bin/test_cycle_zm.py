"""Acceptance tests of design 0079 (issue 259): a plan records the flow version that wrote it, and a validate rule newer
than the plan (the pins scan of 2.28.0) only warns. AC-001 .. AC-004 of docs/architecture/0079-plan-flow-version.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_zm.py
"""
import json
import sys
import unittest
from pathlib import Path

BIN = Path(__file__).resolve().parent
ROOT = BIN.parents[1]
sys.path.insert(0, str(BIN))
import core  # noqa: E402
from test_agentic import MANIFEST, Repo  # noqa: E402

FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
HIT = "pins: tests/test_docs.py names docs/guide.md"
OLDER = "written before 2.28.0"
NO_VERSION = "has no flow_version"


def validate(test, **extra):
    wp = {"id": "WP-01", "wave": 1, "depends_on": [], "files": ["docs/guide.md"]}
    repo = Repo(dict(MANIFEST, work_packages=[wp], **extra))
    test.addCleanup(repo.cleanup)
    repo.write("docs/guide.md", "# Guide\n")
    repo.write("tests/test_docs.py", 'TEXT = open("docs/guide.md").read()\n')
    r = repo.run("validate")
    return r.returncode, r.stdout, r.stderr


class OlderPlanTests(unittest.TestCase):
    def test_ac_001_a_plan_without_flow_version_warns(self):
        code, out, err = validate(self)
        self.assertEqual(code, 0, out + err)
        warnings = [x for x in out.splitlines() if x.startswith("warning: ")]
        self.assertTrue([x for x in warnings if HIT in x and OLDER in x], out)
        self.assertTrue([x for x in warnings if NO_VERSION in x], out)

    def test_ac_001_an_older_flow_version_warns(self):
        code, out, err = validate(self, flow_version="2.27.5")
        self.assertEqual(code, 0, out + err)
        self.assertTrue([x for x in out.splitlines() if x.startswith("warning: ") and HIT in x], out)
        self.assertNotIn(NO_VERSION, out)


class NewerPlanTests(unittest.TestCase):
    def test_ac_002_a_plan_written_with_the_rule_keeps_the_error(self):
        for version in ("2.28.0", "2.28.1"):
            with self.subTest(version=version):
                code, out, err = validate(self, flow_version=version)
                self.assertEqual(code, 1, out + err)
                self.assertIn(HIT, err)
                self.assertNotIn(NO_VERSION, out + err)

    def test_ac_002_a_flow_version_that_is_not_a_version_is_an_error(self):
        code, out, err = validate(self, flow_version="next")
        self.assertEqual(code, 1, out + err)
        self.assertIn("flow_version: must be a version", err)


class StackTests(unittest.TestCase):
    def test_ac_003_stack_prints_the_flow_version(self):
        repo = Repo(MANIFEST)
        self.addCleanup(repo.cleanup)
        import installer
        out = json.loads(repo.run("stack").stdout.strip().splitlines()[-1])
        self.assertEqual(out["flow_version"], installer.flow_version())
        self.assertIn("plan_rules", installer.INSTALL_BIN.split())


@FLOW_REPO_ONLY  # it reads this repository's prompts and release notes
class DocsTests(unittest.TestCase):
    def test_ac_003_the_architect_writes_it(self):
        architect = (ROOT / ".claude/commands/architect.md").read_text(encoding="utf-8").splitlines()
        self.assertTrue([x for x in architect if x.startswith("- **`flow_version`")])
        self.assertTrue([x for x in architect if "agentic.py stack" in x and "flow_version" in x])

    def test_ac_004_release_2_28_1(self):
        import upgrade
        version = json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))["version"]
        self.assertGreaterEqual(upgrade.version_key(version), (2, 28, 1))
        note = " ".join(upgrade.NOTES["2.28.1"])
        self.assertTrue("259" in note and "flow_version" in note, note)
        older = " ".join(upgrade.NOTES["2.28.0"])
        self.assertTrue(all(n in older for n in ("239", "240", "241", "242", "249", "252", "255", "256")), older)


if __name__ == "__main__":
    unittest.main()

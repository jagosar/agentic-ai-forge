"""Acceptance tests of design 0083 (issue 265, lot 270): a criterion that reads a file of a later wave is a validate
error, unless the plan declares in `reach` how its test tolerates the missing file; a plan written before 2.29.0 keeps
the warning. AC-001 .. AC-003 of docs/architecture/0083-wave-reach-error.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_zq.py
"""
import json
import sys
import unittest
from pathlib import Path

BIN = Path(__file__).resolve().parent
ROOT = BIN.parents[1]
sys.path.insert(0, str(BIN))
import core  # noqa: E402
import manifest_check  # noqa: E402
from test_agentic import MANIFEST, Repo  # noqa: E402
from test_cycle_u import WARNING, plan  # noqa: E402

FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
READS = "  - Check: reads `src/c.py`"
DECLARED = {"ac": "AC-001", "file": "src/c.py", "reason": "the test skips until wave 2 writes src/c.py"}


def with_fields(text, **fields):
    extra = "".join(f'"{k}": {json.dumps(v)}, ' for k, v in fields.items())
    return text.replace('"allow_bash"', extra + '"allow_bash"', 1)


def validate(test, text):
    repo = Repo()
    test.addCleanup(repo.cleanup)
    (repo.dir / "architecture.md").write_text(text, encoding="utf-8")
    r = repo.run("validate")
    return r.returncode, r.stdout, r.stderr


class ReachTests(unittest.TestCase):
    def test_ac_001_a_new_plan_gets_an_error(self):
        code, out, err = validate(self, with_fields(plan(READS), flow_version="2.29.0"))
        self.assertEqual(code, 1, out + err)
        self.assertIn(WARNING, err)
        self.assertIn("reach", err)

    def test_ac_001_a_declared_reach_passes(self):
        code, out, err = validate(self, with_fields(plan(READS), flow_version="2.29.0", reach=[DECLARED]))
        self.assertEqual(code, 0, out + err)
        self.assertNotIn(WARNING, out + err)

    def test_ac_001_an_older_plan_keeps_the_warning(self):
        for fields in ({"flow_version": "2.28.1"}, {}):
            with self.subTest(fields=fields):
                code, out, err = validate(self, with_fields(plan(READS), **fields))
                self.assertEqual(code, 0, out + err)
                self.assertTrue([x for x in out.splitlines() if x.startswith("warning: " + WARNING)], out)


class ShapeTests(unittest.TestCase):
    def test_ac_002_the_shape_of_reach(self):
        ok = dict(MANIFEST, reach=[DECLARED])
        self.assertFalse([e for e in manifest_check.validate(ok, references=False) if e.startswith("reach")])
        for bad in ("x", [{"ac": "AC-001", "file": "src/c.py"}], [{"ac": "", "file": "f", "reason": "r"}]):
            with self.subTest(reach=bad):
                errors = manifest_check.validate(dict(MANIFEST, reach=bad), references=False)
                self.assertEqual(len([e for e in errors if e.startswith("reach")]), 1, errors)


@FLOW_REPO_ONLY  # it reads this repository's prompts and release notes
class DocsTests(unittest.TestCase):
    def test_ac_003_docs_and_note(self):
        architect = (ROOT / ".claude/commands/architect.md").read_text(encoding="utf-8").splitlines()
        self.assertTrue([x for x in architect if x.startswith("- **`reach`")])
        import upgrade
        notes = " ".join(upgrade.NOTES["2.29.0"])
        self.assertTrue(all(n in notes for n in ("261", "262", "263", "265")), notes)
        rule = [x for x in architect if x.startswith("8. **Wave reach:**")]
        self.assertTrue(rule and "reach" in rule[0] and "refuses" in rule[0], rule)


if __name__ == "__main__":
    unittest.main()

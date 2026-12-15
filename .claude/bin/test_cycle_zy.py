"""Acceptance tests of design 0087 (issue 276, lot P0 of #244): `validate --finished` checks a plan whose cycle already
ran. Its shape still fails; what points at the tree the cycle changed (mirrors, ranges) only warns, and the installer's
post-install check uses it. AC-003 .. AC-005 of docs/architecture/0087-p0-attribution-finished-plans.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_zy.py
"""
import json
import sys
import unittest
from pathlib import Path

BIN = Path(__file__).resolve().parent
sys.path.insert(0, str(BIN))
from test_agentic import MANIFEST  # noqa: E402
from test_agentic import Repo  # noqa: E402
from test_cycle_u import WARNING, plan  # noqa: E402
from test_cycle_zq import READS, with_fields  # noqa: E402
from test_install import InstallCase  # noqa: E402


FOURB = """
## 4b. Existing code context

| What | Where | Pattern | Source |
|---|---|---|---|
| Gone | `src/gone.py:1-5` | x | {source} |
"""


def packages(**wp1):
    first = dict(MANIFEST["work_packages"][0], **wp1)
    return dict(MANIFEST, work_packages=[first, *MANIFEST["work_packages"][1:]])


class FinishedTests(unittest.TestCase):
    def repo(self, manifest, files=None):
        repo = Repo(manifest)
        self.addCleanup(repo.cleanup)
        for rel, text in (files or {}).items():
            repo.write(rel, text)
        return repo

    def test_ac_003_a_mirror_the_cycle_deleted_fails_validate_and_warns_when_finished(self):
        repo = self.repo(packages(mirror=["src/gone.py:1-5"]))
        self.assertEqual(repo.run("validate").returncode, 1)
        r = repo.run("validate", "--finished")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("Manifest valid.", r.stdout)
        self.assertTrue(any(x.startswith("warning: finished plan: ") and "src/gone.py" in x
                            for x in r.stdout.splitlines()), r.stdout)

    def test_ac_003_a_range_past_a_shortened_file_only_warns_when_finished(self):
        repo = self.repo(packages(mirror=["src/short.py:10-40"]), {"src/short.py": "a = 1\n"})
        self.assertEqual(repo.run("validate").returncode, 1)
        r = repo.run("validate", "--finished")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("finished plan: ", r.stdout)

    def test_ac_003_a_4b_row_at_a_deleted_file_only_warns_when_finished(self):
        repo = self.repo(MANIFEST)
        arch = repo.dir / "architecture.md"
        arch.write_text(arch.read_text(encoding="utf-8") + FOURB.format(source="read"), encoding="utf-8")
        self.assertEqual(repo.run("validate").returncode, 1)
        r = repo.run("validate", "--finished")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(any("finished plan: " in x and "src/gone.py" in x for x in r.stdout.splitlines()), r.stdout)

    def test_ac_003_an_undeclared_wave_reach_only_warns_when_finished(self):
        repo = self.repo(MANIFEST)
        (repo.dir / "architecture.md").write_text(with_fields(plan(READS), flow_version="2.29.0"), encoding="utf-8")
        self.assertEqual(repo.run("validate").returncode, 1)
        r = repo.run("validate", "--finished")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        found = [x for x in r.stdout.splitlines() if x.startswith("warning: finished plan: ") and WARNING in x]
        self.assertTrue(found, r.stdout)

    def test_ac_004_a_4b_row_without_its_source_still_fails_when_finished(self):
        repo = self.repo(MANIFEST)
        arch = repo.dir / "architecture.md"
        arch.write_text(arch.read_text(encoding="utf-8") + FOURB.format(source="guessed"), encoding="utf-8")
        self.assertEqual(repo.run("validate", "--finished").returncode, 1)

    def test_ac_004_a_shape_error_still_fails_when_finished(self):
        wps = [dict(w) for w in MANIFEST["work_packages"]]
        wps[1]["files"] = ["src/a.py"]  # overlaps WP-01
        r = self.repo(dict(MANIFEST, work_packages=wps)).run("validate", "--finished")
        self.assertEqual(r.returncode, 1, r.stdout)

    def test_ac_004_an_unknown_option_is_refused(self):
        r = self.repo(MANIFEST).run("validate", "--done")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("validate [--finished]", r.stdout + r.stderr)



class InstallerTests(InstallCase):
    def test_ac_005_the_installer_validates_the_installed_plan_as_finished(self):
        wp = {"id": "WP-01", "wave": 1, "files": ["src/a.py"], "mirror": ["src/gone.py:1-5"]}
        plan_text = "```json wp-manifest\n" + json.dumps({"work_packages": [wp]}) + "\n```\n"
        r = self.install(self.target({"architecture.md": plan_text}, "finished-plan"))
        self.assertIn("validate: OK (1 finished-plan warning: WP-01: mirror points to a file that does not exist: "
                      "src/gone.py)", r.stdout, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()

"""Acceptance tests of design 0075 (issue 240, lot 257): validate warns when two packages of one wave own files of
the same compilation unit, and the implementer lists a sibling's compile error in not_checked. AC-001 .. AC-003 of
docs/architecture/0075-shared-units.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_zi.py
"""
import sys
import unittest
from pathlib import Path

BIN = Path(__file__).resolve().parent
ROOT = BIN.parents[1]
sys.path.insert(0, str(BIN))
import core  # noqa: E402
from test_agentic import MANIFEST, Repo  # noqa: E402

FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
SHARED = "own files of the same"


def plan(first, second, second_wave=1):
    packages = [{"id": "WP-01", "wave": 1, "depends_on": [], "files": first},
                {"id": "WP-02", "wave": second_wave, "depends_on": [], "files": second},
                {"id": "WP-03", "wave": 2, "depends_on": [], "files": ["src/c.py"]}]
    return dict(MANIFEST, work_packages=packages)


class UnitsCase(unittest.TestCase):
    def validate(self, manifest, files=()):
        repo = Repo(manifest)
        self.addCleanup(repo.cleanup)
        for rel in files:
            repo.write(rel, "x\n")
        r = repo.run("validate")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return [line for line in r.stdout.splitlines() if SHARED in line]


class GoTests(UnitsCase):
    def test_ac_001_one_go_package_in_one_wave_is_warned_once(self):
        found = self.validate(plan(["svc/a.go"], ["svc/b.go"]))
        self.assertEqual(found, ["warning: wave 1: WP-01, WP-02 own files of the same Go package (svc/): a compile "
                                 "error in one blocks the others' checks; merge them or put them in different waves"])

    def test_ac_001_another_wave_or_another_folder_is_not_warned(self):
        self.assertEqual(self.validate(plan(["svc/a.go"], ["svc/b.go"], second_wave=2)), [])
        self.assertEqual(self.validate(plan(["svc/a.go"], ["other/b.go"])), [])
        self.assertEqual(self.validate(plan(["svc/a.go", "svc/b.go"], ["src/b.py"])), [], "one package is no share")


class MarkerTests(UnitsCase):
    def test_ac_002_a_typescript_project_comes_from_its_tsconfig(self):
        manifest = plan(["web/src/a.ts"], ["web/lib/"])
        found = self.validate(manifest, ["web/tsconfig.json", "web/lib/x.svelte"])
        self.assertEqual(len(found), 1, found)
        self.assertIn("WP-01, WP-02 own files of the same TypeScript project (web/)", found[0])
        self.assertEqual(self.validate(manifest, ["web/lib/x.svelte"]), [], "no tsconfig, no project")

    def test_ac_002_rust_and_csharp_units(self):
        found = self.validate(plan(["crate/src/a.rs"], ["crate/src/b.rs"]), ["crate/Cargo.toml"])
        self.assertEqual(len(found), 1, found)
        self.assertIn("Rust crate (crate/)", found[0])
        found = self.validate(plan(["app/A.cs"], ["app/B.cs"]), ["app/App.csproj"])
        self.assertEqual(len(found), 1, found)
        self.assertIn("C# project (app/)", found[0])

    def test_ac_002_a_folder_without_such_files_does_not_count(self):
        self.assertEqual(self.validate(plan(["web/src/a.ts"], ["web/docs/"]), ["web/tsconfig.json",
                                                                                  "web/docs/readme.md"]), [])


@FLOW_REPO_ONLY  # it reads this repository's brief, docs and release notes
class DocsTests(unittest.TestCase):
    def test_ac_003_brief_docs_installer_and_note(self):
        step = [x for x in (ROOT / ".claude/agents/implementer.md").read_text(encoding="utf-8").splitlines()
                if x.startswith("6. Run your WP")]
        self.assertTrue(step and all(w in step[0] for w in ("sibling", "not_checked", "BLOCKED")), step)
        self.assertIn("compilation unit", (ROOT / "docs/how-it-works.md").read_text(encoding="utf-8"))
        import installer
        import upgrade
        self.assertIn("units_scan", installer.INSTALL_BIN.split())
        notes = " ".join(upgrade.NOTES["2.28.0"])
        self.assertTrue(all(n in notes for n in ("240", "242", "252", "255", "256")), notes)


if __name__ == "__main__":
    unittest.main()

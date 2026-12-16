"""Acceptance tests of design 0089 (issue 278, P1 of #244): validate warns when a test file runs the repository's own
toolchain (a repo-relative program the manifest's commands call, such as tools/go/bin/go) by its fixed path, which
exists on one system and not on CI's; the test-author's brief says to resolve tools as production code does.
AC-001 .. AC-002 of docs/architecture/0089-toolchain-in-tests.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_zza.py
"""
import sys
import unittest
from pathlib import Path

BIN = Path(__file__).resolve().parent
sys.path.insert(0, str(BIN))
from test_agentic import MANIFEST, Repo  # noqa: E402

GO = "tools/go/bin/go"
WARNING = "run the repository's toolchain tools/go/bin/go by its path"


def manifest(command=f"{GO} test ./..."):
    return dict(MANIFEST, verify={"tests": command}, allow_bash=["Bash(python3 -m unittest:*)", f"Bash({GO} test:*)"])


class ToolchainTests(unittest.TestCase):
    def warnings(self, plan, files):
        repo = Repo(plan)
        self.addCleanup(repo.cleanup)
        for rel, text in files.items():
            repo.write(rel, text)
        r = repo.run("validate")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return [x for x in r.stdout.splitlines() if "toolchain" in x]

    def test_ac_001_a_test_naming_the_toolchain_path_warns(self):
        cases = {"svc/gen_test.go": f'cmd := exec.Command("{GO}", "run", ".")\n',
                 "svc/join_test.go": 'exec.Command(filepath.Join(root, "tools", "go", "bin", "go"), "vet")\n'}
        for rel, text in cases.items():
            with self.subTest(rel=rel):
                found = self.warnings(manifest(), {GO: "#!/bin/sh\n", rel: text})
                self.assertEqual(len(found), 1, found)
                self.assertIn(rel, found[0])
                self.assertIn(WARNING, found[0])

    def test_ac_001_a_windows_toolchain_with_its_extension_warns_under_the_manifest_s_name(self):
        for ext in (".exe", ".cmd", ".bat"):
            with self.subTest(ext=ext):
                found = self.warnings(manifest(), {GO + ext: "MZ", "svc/gen_test.go": f'exec.Command("{GO}{ext}")\n'})
                self.assertEqual(len(found), 1, found)
                self.assertIn(WARNING, found[0])

    def test_ac_001_path_tools_code_files_and_missing_toolchains_do_not(self):
        quiet = (
            (manifest("go test ./..."), {"svc/gen_test.go": 'exec.Command("go", "run")\n'}),
            (manifest(), {GO: "#!/bin/sh\n", "svc/gen.go": f'const tool = "{GO}"\n'}),
            (manifest(), {"svc/gen_test.go": f'exec.Command("{GO}")\n'}),  # no such file: not the repo's toolchain
        )
        for plan, files in quiet:
            with self.subTest(files=sorted(files)):
                self.assertEqual(self.warnings(plan, files), [])


class BriefTests(unittest.TestCase):
    def test_ac_002_the_test_author_resolves_tools_as_production_code_does(self):
        text = (BIN.parent / "agents" / "test-author.md").read_text(encoding="utf-8")
        self.assertIn("never by a fixed repo-relative path", text)
        for rule in range(1, 10):
            self.assertIn(f"\n{rule}. **", text, f"rule {rule} is kept")


if __name__ == "__main__":
    unittest.main()

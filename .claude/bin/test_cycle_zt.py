"""Acceptance tests of design 0086 (issue 264, lot 270): validate warns when the repository has a linter's config and
verify has no lint phase, and names the linter command its CI runs. AC-001 .. AC-003 of
docs/architecture/0086-lot-270-rest.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_zt.py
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
CI = """lint:
  script:
    - golangci-lint run --new-from-merge-base=origin/main ./...
"""


def warnings(test, files, verify=None):
    repo = Repo(dict(MANIFEST, **({"verify": verify} if verify else {})))
    test.addCleanup(repo.cleanup)
    for rel, text in files.items():
        repo.write(rel, text)
    r = repo.run("validate")
    test.assertEqual(r.returncode, 0, r.stdout + r.stderr)
    return [x for x in r.stdout.splitlines() if "no 'lint' phase" in x]


class LintTests(unittest.TestCase):
    def test_ac_001_a_linter_config_without_a_lint_phase_warns(self):
        found = warnings(self, {"svc/.golangci.yml": "run: {}\n"})
        self.assertEqual(len(found), 1, found)
        self.assertIn("svc/.golangci.yml", found[0])

    def test_ac_001_the_ci_command_is_named(self):
        found = warnings(self, {".golangci.yml": "run: {}\n", ".gitlab-ci.yml": CI})
        self.assertEqual(len(found), 1, found)
        self.assertIn("golangci-lint run --new-from-merge-base=origin/main ./...", found[0])
        self.assertIn(".gitlab-ci.yml", found[0])

    def test_ac_002_no_warning_with_a_lint_phase_or_no_config(self):
        self.assertEqual(warnings(self, {".golangci.yml": "run: {}\n"}, verify={"lint": "golangci-lint run ./..."}), [])
        self.assertEqual(warnings(self, {"README.md": "# x\n"}), [])

    def test_ac_002_other_linters(self):
        for rel in ("eslint.config.js", ".eslintrc.json", "ruff.toml", ".rubocop.yml", ".swiftlint.yml"):
            with self.subTest(config=rel):
                self.assertEqual(len(warnings(self, {rel: "x\n"})), 1)


@FLOW_REPO_ONLY  # it reads this repository's release notes
class NotesTests(unittest.TestCase):
    def test_ac_003_the_note(self):
        import upgrade
        self.assertIn("264", " ".join(upgrade.NOTES["2.30.0"]))


if __name__ == "__main__":
    unittest.main()

"""Acceptance tests of design 0090 (package A of #244): the review's diff reads are never cut and an unread diff never
ends a run OK (issue 249), the acceptance files are linted at the wave-0 close (issue 277), and the doc-updater's files
pass lint and quality after the docs stage (issue 290). Docs: docs/architecture/0090-package-a-trust.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_zzb.py
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

BIN = Path(__file__).resolve().parent
sys.path.insert(0, str(BIN))
import outputs  # noqa: E402
from test_agentic import MANIFEST, PY, Repo  # noqa: E402
from test_install import commit  # noqa: E402

LONG = "\n".join(f"+line {n}" for n in range(outputs.OUTPUT_MAX_LINES * 3))


def bash_answer(command, owner):
    payload = {"tool_name": "Bash", "hook_event_name": outputs.CUT_EVENT, "tool_input": {"command": command},
               "tool_response": {"stdout": LONG, "stderr": ""}}
    with tempfile.TemporaryDirectory() as root:
        return outputs.trim(payload, {"AGENTIC_WP": owner}, Path(root))


class ReviewReadsTests(unittest.TestCase):
    def test_ac_001_a_reviewer_s_diff_read_is_never_cut(self):
        for command in ("git diff HEAD -- src/a.py", "git show --stat HEAD", "cat .claude/state/runs/review/WP-01.diff",
                        "git --no-pager diff --no-color", "git -C sub diff HEAD"):
            with self.subTest(command=command):
                self.assertIsNone(bash_answer(command, "REVIEW"))

    def test_ac_001_other_long_outputs_and_other_owners_are_still_cut(self):
        for command, owner in (("python3 -m pytest -q", "REVIEW"), ("git diff HEAD", "WP-01"),
                               ("cat src/a.py", "REVIEW"), ("git diff && python3 -m pytest", "REVIEW"),
                               ("git diff; cat big.log", "REVIEW"), ("git diff | tee out.txt", "REVIEW"),
                               ("git diff HEAD\ncat big.log", "REVIEW"), ("git diff > out.txt", "REVIEW")):
            with self.subTest(command=command, owner=owner):
                answer = bash_answer(command, owner)
                self.assertIsNotNone(answer)
                self.assertIn("output cut", json.dumps(answer))


class ReviewIndexTests(unittest.TestCase):
    def test_ac_002_open_stage_review_returns_the_package_diffs_to_read(self):
        repo = Repo()
        self.addCleanup(repo.cleanup)
        repo.write("src/a.py", "a = 1\n")
        commit(repo.dir, "base")
        repo.write("src/a.py", "a = 2  # another size: git sees the change in the same second (racy git)\n")
        r = repo.run("open-stage", "review")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        diffs = json.loads(r.stdout.strip().splitlines()[-1])["diffs"]
        self.assertEqual([(d["wp"], d["path"]) for d in diffs], [("WP-01", ".claude/state/runs/review/WP-01.diff")])

    def test_ac_002_other_stages_print_no_diffs(self):
        repo = Repo()
        self.addCleanup(repo.cleanup)
        r = repo.run("open-stage", "acceptance")
        self.assertNotIn("diffs", json.loads(r.stdout.strip().splitlines()[-1]))


LINT_OUT = ("./acceptance/test_x.py:3:1: E501 line too long (130 > 120)\n"
            "acceptance/test_x.py:7:1: F821 undefined name 'make_vehicle'\n"
            "acceptance/test_y.go:4:2: typecheck: undefined: pkg.NewThing\n"
            "acceptance/test_old.py:1:1: E501 line too long (125 > 120)\n"
            "src/a.py:9:5: F841 local variable 'x' is assigned to but never used\n")


class AcceptanceLintTests(unittest.TestCase):
    def at_lint(self, code, out=LINT_OUT):
        repo = Repo(dict(MANIFEST, verify={"lint": f"{PY} lint.py"}))
        self.addCleanup(repo.cleanup)
        repo.write("lint.py", f"import sys\nsys.stdout.write({out!r})\nsys.exit({code})\n")
        repo.write("acceptance/test_old.py", "old = 1\n")
        commit(repo.dir, "an earlier plan's acceptance test")
        repo.write("acceptance/test_x.py", "x = 1\n")
        repo.write("acceptance/test_y.go", "package y\n")
        r = repo.run("at-lint")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return json.loads(r.stdout.strip().splitlines()[-1])["findings"]

    def test_ac_003_lint_lines_in_this_run_s_acceptance_files_come_back_as_floor_findings(self):
        found = self.at_lint(1)
        self.assertEqual([(f["wp"], f["file"], f["tier"]) for f in found], [("AT", "acceptance/test_x.py", "floor")])
        self.assertTrue(found[0]["problem"].startswith("lint: acceptance/test_x.py:3:1: E501"), found)

    def test_ac_003_missing_symbols_and_old_acceptance_files_are_left_out(self):
        problems = " ".join(f["problem"] for f in self.at_lint(1))
        for left_out in ("F821", "typecheck", "test_old.py", "src/a.py"):
            self.assertNotIn(left_out, problems)

    def test_ac_003_a_passing_lint_or_no_lint_phase_finds_nothing(self):
        self.assertEqual(self.at_lint(0), [])
        repo = Repo(MANIFEST)
        self.addCleanup(repo.cleanup)
        r = repo.run("at-lint")
        self.assertEqual(json.loads(r.stdout.strip().splitlines()[-1])["findings"], [])


DOC_LINT = ("./CHANGELOG.md:3:1: non-ASCII character U+2014\nREADME.md:1:1: non-ASCII character U+00E9\n"
            "docs/CODEMAP.md:40:1: MD013 line too long\n")


class DocChecksTests(unittest.TestCase):
    def docs_check(self, verify=None, change=True):
        docs = {"files": ["README.md", "CHANGELOG.md", "docs/"], "codemap": "docs/CODEMAP.md"}
        repo = Repo(dict(MANIFEST, docs=docs, **({"verify": verify} if verify else {})))
        self.addCleanup(repo.cleanup)
        repo.write("lint.py", f"import sys\nsys.stdout.write({DOC_LINT!r})\nsys.exit(1)\n")
        repo.write("README.md", "# r\n")
        repo.write("CHANGELOG.md", "# c\n")
        commit(repo.dir, "base")
        if change:
            repo.write("CHANGELOG.md", "# c\n\n- new\n")
            repo.write("docs/CODEMAP.md", "# map, regenerated by agentic.py codemap\n")
        r = repo.run("docs-check")
        return r.returncode, json.loads(r.stdout.strip().splitlines()[-1])

    def test_ac_004_lint_lines_on_the_doc_updater_s_files_fail_the_docs_check(self):
        code, out = self.docs_check({"lint": f"{PY} lint.py"})
        self.assertEqual(code, 3, out)
        self.assertEqual(out["checks"], ["lint: CHANGELOG.md:3:1: non-ASCII character U+2014"])

    def test_ac_004_unchanged_docs_or_no_lint_phase_pass(self):
        for verify, change in (({"lint": f"{PY} lint.py"}, False), (None, True)):
            with self.subTest(verify=verify, change=change):
                code, out = self.docs_check(verify, change)
                self.assertEqual((code, out["checks"]), (0, []), out)


if __name__ == "__main__":
    unittest.main()

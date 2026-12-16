"""Acceptance tests of design 0088 (lot P1 of #244): validate checks that the 6.N sections a package cites exist (issue
280), prints ready-to-paste reach entries (issue 281) and warns when a criterion names a file no package owns (issue
284), and more of the lot. AC-001 .. AC-007 of docs/architecture/0088-lot-p1-244.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_zz.py
"""
import json
import subprocess
import sys
import unittest
from pathlib import Path

BIN = Path(__file__).resolve().parent
sys.path.insert(0, str(BIN))
from test_agentic import MANIFEST, PY, Repo, bash_payload  # noqa: E402
from test_cycle_u import plan  # noqa: E402
from test_cycle_zq import READS, with_fields  # noqa: E402
from test_install import InstallCase, commit  # noqa: E402
from test_worktree_hook import (  # noqa: E402
    WorktreeCase, add_worktree, agent, claim_call, main_call, temp_dir, write_call)

SECTION_6 = "## 6. Contracts\n\n### 6.1 Api\n\nx\n\n### 6.2 Store\n\ny\n\n## 8."


def with_section_6(text, cites, version="2.32.0"):
    text = text.replace("## 8.", SECTION_6, 1).replace("- Files: `src/c.py`.", "- Files: `src/c.py`. " + cites, 1)
    return with_fields(text, flow_version=version)


class Validate(unittest.TestCase):
    def run_validate(self, text, files=None, *args):
        repo = Repo()
        self.addCleanup(repo.cleanup)
        (repo.dir / "architecture.md").write_text(text, encoding="utf-8")
        for rel in files or []:
            repo.write(rel, "x = 1\n")
        return repo.run("validate", *args)


class SectionTests(Validate):
    def test_ac_001_a_package_citing_a_missing_6_n_fails(self):
        r = self.run_validate(with_section_6(plan(""), "Implements section 6.7 and 6.2."))
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("WP-03 cites section 6.7, which architecture.md has no '### 6.7' heading for", r.stderr)
        self.assertNotIn("6.2,", r.stderr)

    def test_ac_001_existing_sections_and_versions_pass(self):
        cites = "Implements sections 6.1 and 6.2 (§6.2). Python 3.9, Svelte 5.1, agentic-flow 2.31.0."
        r = self.run_validate(with_section_6(plan(""), cites))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("cites section", r.stdout)

    def test_ac_001_external_citations_fences_and_later_notes_do_not_count(self):
        cites = "Token refresh per section 6.4 of RFC 6749, and § 3.1 of the vendor guide.\n\n```\n### 6.9 x\n```"
        text = with_section_6(plan(""), cites).replace("```json wp-manifest", "### Notes\n\nSee section 9.3.\n\n"
                                                       "```json wp-manifest", 1)
        r = self.run_validate(text)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        r = self.run_validate(with_section_6(plan(""), "Implements 6.9.\n\n```\n### 6.9 in a fence\n```"))
        self.assertIn("WP-03 cites section 6.9", r.stderr, "a heading inside a fence is not a heading")

    def test_ac_001_an_older_plan_only_warns(self):
        r = self.run_validate(with_section_6(plan(""), "Implements 6.7.", version="2.31.0"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("warning: WP-03 cites section 6.7", r.stdout)

    def test_ac_001_a_finished_plan_only_warns(self):
        r = self.run_validate(with_section_6(plan(""), "Implements 6.7."), None, "--finished")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("warning: finished plan: WP-03 cites section 6.7", r.stdout)


class ReachEntryTests(Validate):
    def test_ac_002_the_reach_error_prints_an_entry_to_paste(self):
        r = self.run_validate(with_fields(plan(READS), flow_version="2.29.0"))
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        line = next(x for x in r.stderr.splitlines() if x.strip().startswith('"reach":'))
        entries = json.loads("{" + line.strip() + "}")["reach"]
        self.assertEqual([(e["ac"], e["file"]) for e in entries], [("AC-001", "src/c.py")])
        self.assertEqual(entries[0]["reason"], "<write how its test tolerates src/c.py missing until wave 2>")

    def test_ac_002_an_older_plan_keeps_its_bracketed_reason(self):
        old = {"ac": "AC-001", "file": "src/c.py", "reason": "<the test skips until wave 2>"}
        r = self.run_validate(with_fields(plan(READS), flow_version="2.31.0", reach=[old]))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_ac_002_a_pasted_placeholder_reason_is_refused(self):
        pasted = {"ac": "AC-001", "file": "src/c.py", "reason": "<write how its test tolerates src/c.py>"}
        r = self.run_validate(with_fields(plan(READS), flow_version="2.32.0", reach=[pasted]))
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("reach: write the reason of AC-001", r.stderr)


class UnownedFileTests(Validate):
    def test_ac_003_a_criterion_naming_an_unowned_file_warns(self):
        r = self.run_validate(plan("  - Expected: `src/orphan.py` returns 1"), ["src/orphan.py"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("warning: AC-001 names src/orphan.py, a file no package owns", r.stdout)

    def test_ac_003_owned_zone_ignored_and_missing_files_do_not(self):
        line = "  - Expected: `src/a.py`, `acceptance/test_x.py`, `dist/app.js` and `src/new.py:3` hold"
        r = self.run_validate(plan(line), ["src/a.py", "acceptance/test_x.py", "dist/app.js"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("no package owns", r.stdout)


BUILD = f"{PY} build.py"


class BuilderTests(unittest.TestCase):
    def setUp(self):
        build = {"outputs": ["dist/"], "sources": ["src/"], "by": "WP-02"}
        self.repo = Repo(dict(MANIFEST, verify={"build": BUILD}, acceptance=dict(MANIFEST["acceptance"], build=build)))
        self.addCleanup(self.repo.cleanup)

    def bash(self, command, owner):
        return self.repo.run("hook", stdin=json.dumps(bash_payload(command)), env={"AGENTIC_WP": owner})

    def test_ac_005_a_peer_of_the_builder_cannot_build(self):
        r = self.bash(BUILD, "WP-01")  # wave 1, as the builder WP-02
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("WP-02 builds the acceptance output (acceptance.build.by)", r.stderr)

    def test_ac_005_the_builder_a_later_wave_and_other_commands_pass(self):
        self.assertEqual(self.bash(BUILD, "WP-02").returncode, 0)
        self.assertEqual(self.bash(BUILD, "WP-03").returncode, 0, "wave 2 rebuilds a stale output")
        self.assertEqual(self.bash(f"{PY} -m unittest tests.test_a", "WP-01").returncode, 0)


class SiblingWorktreeTests(WorktreeCase):
    def test_ac_006_a_write_in_a_sibling_worktree_says_where_to_start_the_session(self):
        self.assertEqual(self.native(main_call(self.repo)).returncode, 0)
        self.assertEqual(self.native(agent(claim_call(self.repo))).returncode, 0)
        sibling = add_worktree(self.repo, temp_dir(self, "wt-out-") / "sibling", "s")
        r = self.native(agent(write_call(sibling / "src/a.py", self.repo)))
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("you cannot write outside the repo", r.stderr)
        self.assertIn(f"is in the git worktree {sibling.resolve()}", r.stderr)
        self.assertIn("start the session there", r.stderr)

    def test_ac_006_a_path_outside_every_worktree_gets_no_hint(self):
        self.assertEqual(self.native(main_call(self.repo)).returncode, 0)
        self.assertEqual(self.native(agent(claim_call(self.repo))).returncode, 0)
        r = self.native(agent(write_call(Path(self.repo).parent / "elsewhere.py", self.repo)))
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertNotIn("git worktree", r.stderr)


class UpdateTests(InstallCase):
    def update(self, target, *flags):
        script = self.src / ".claude/bin/agentic.py"
        return subprocess.run([sys.executable, str(script), "update", str(target), *flags], capture_output=True,
                              text=True, env=self.env, encoding="utf-8", errors="replace")

    def commits(self, target):
        log = subprocess.run(["git", "rev-list", "--count", "HEAD"], cwd=target, capture_output=True, text=True)
        return log.stdout.strip()

    def test_ac_007_update_installs_checks_and_never_commits(self):
        wp = {"id": "WP-01", "wave": 1, "files": ["main.py"], "mirror": ["gone.py:1-5"]}
        plan_text = "```json wp-manifest\n" + json.dumps({"work_packages": [wp]}) + "\n```\n"
        target = self.target({"architecture.md": plan_text})
        before = self.commits(target)
        r = self.update(target)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        lines = r.stdout.splitlines()
        self.assertIn("update: validate --finished: OK (1 finished-plan warning)", lines)
        self.assertIn("update: quality: OK", lines)
        self.assertEqual(lines[-1], "UPDATE: OK (nothing committed)")
        self.assertEqual(self.commits(target), before)

    def test_ac_007_the_checks_run_with_the_new_flow_even_when_the_target_kept_an_edited_entry(self):
        target = self.target({})
        self.assertEqual(self.update(target).returncode, 0)
        entry = target / ".claude/bin/agentic.py"
        entry.write_text("import sys\nsys.exit(9)\n", encoding="utf-8")
        commit(target, "the flow, with an edited entry")
        r = self.update(target)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("update: quality: OK", r.stdout.splitlines())

    def test_ac_007_a_failed_check_fails_the_update(self):
        bad = "```json wp-manifest\n" + json.dumps({"work_packages": []}) + "\n```\n"
        r = self.update(self.target({"architecture.md": bad}))
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertTrue(r.stdout.splitlines()[-1].startswith("UPDATE: FAILED: validate --finished"), r.stdout)

    def test_ac_007_no_plan_skips_validate_and_bad_flags_are_refused(self):
        r = self.update(self.target({}))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("update: validate --finished: skipped (no architecture.md)", r.stdout.splitlines())
        refused = self.update(self.tmp, "--force")
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("update [DIR] [--allow-dirty]", refused.stdout + refused.stderr)


class ArchitectTests(unittest.TestCase):
    def test_ac_004_the_architect_fills_reach(self):
        text = (BIN.parent / "commands" / "architect.md").read_text(encoding="utf-8")
        self.assertIn("reach", text)
        self.assertIn("ready-to-paste", text)


if __name__ == "__main__":
    unittest.main()

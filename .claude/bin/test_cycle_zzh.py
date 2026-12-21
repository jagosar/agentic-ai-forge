"""Acceptance tests of design 0096 (issue 322): the flow's releases follow a written SemVer criterion. Each note starts
with fix:, feat: or breaking:, and `agentic.py version-check` fails when plugin.json is not exactly the next version for
the strongest one. Docs: docs/architecture/0096-semver-check.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_zzh.py
"""
import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

BIN = Path(__file__).resolve().parent
sys.path.insert(0, str(BIN))
import core  # noqa: E402
import upgrade  # noqa: E402
from test_release import Copy  # noqa: E402

ROOT = BIN.parents[1]
FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
LAST = "2.41.0"
FIX, FEAT, BREAKING = "fix: the output is UTF-8", "feat: a new command", "breaking: wave-plan was removed"


class BumpTests(unittest.TestCase):
    def test_ac_001_the_exact_next_version_of_the_strongest_prefix_passes(self):
        for version, notes in (("2.41.1", [FIX]), ("2.42.0", [FIX, FEAT]), ("3.0.0", [FEAT, BREAKING, FIX])):
            with self.subTest(version=version):
                self.assertEqual(upgrade.bump_problems(version, LAST, notes), [])

    def test_ac_001_a_bump_that_does_not_match_fails_and_names_the_expected_version(self):
        for version, notes, expected in (("2.41.1", [FIX, FEAT], "2.42.0"), ("2.42.0", [BREAKING], "3.0.0"),
                                         ("2.42.0", [FIX], "2.41.1"), ("2.43.0", [FEAT], "2.42.0"),
                                         ("2.41.2", [FIX], "2.41.1"), ("2.41.1-rc1", [FIX], "2.41.1")):
            with self.subTest(version=version, notes=notes):
                problems = upgrade.bump_problems(version, LAST, notes)
                self.assertEqual(len(problems), 1, problems)
                self.assertIn(f"must be {expected}", problems[0])
                strongest = max((n.split(":")[0] for n in notes), key=("fix", "feat", "breaking").index)
                for named in (version, LAST, strongest + ":"):
                    self.assertIn(named, problems[0])

    def test_ac_001_a_note_without_a_prefix_fails(self):
        for note in ("a new command", "Fix: capital", "fix:", "fix: ", "fixes: x", "fix the encoding"):
            with self.subTest(note=note):
                problems = upgrade.bump_problems("2.41.1", LAST, [FIX, note])
                self.assertEqual(len(problems), 1, problems)
                self.assertIn("fix:, feat: or breaking:", problems[0])

    def test_ac_001_a_version_that_is_not_newer_than_the_last_one_fails_even_below_the_start(self):
        for version in ("2.4.2", "2.40.1", LAST, "2.41.0-hotfix"):
            with self.subTest(version=version):
                problems = upgrade.bump_problems(version, LAST, [FIX])
                self.assertEqual(problems, [f"{version} is not newer than {LAST}, the last published version"])

    def test_ac_001_a_long_note_is_cut_to_60_characters(self):
        problem = upgrade.bump_problems("2.41.1", LAST, ["x" * 61])[0]
        self.assertIn("x" * 60, problem)
        self.assertNotIn("x" * 61, problem)

    def test_ac_001_a_version_without_notes_fails(self):
        for notes in ([], None):
            self.assertEqual(len(upgrade.bump_problems("2.41.1", LAST, notes)), 1)

    def test_ac_001_the_versions_up_to_the_one_that_introduces_it_are_not_judged(self):
        self.assertEqual(upgrade.BUMP_SINCE, "2.40.0")
        for version in (upgrade.BUMP_SINCE, "2.38.0"):
            self.assertEqual(upgrade.bump_problems(version, "2.30.0", ["no prefix"]), [])


class VersionCheckTests(unittest.TestCase):
    def check(self, version, tags, notes, *args):
        """version-check in a copy of the flow at `version`, with those tags and only those NOTES."""
        repo = Copy(version)
        self.addCleanup(shutil.rmtree, repo.dir, ignore_errors=True)
        (repo.dir / ".claude/bin/upgrade_notes.py").write_text(f"NOTES = {notes!r}\n", encoding="utf-8")
        for tag in tags:
            repo.git("tag", upgrade.TAG_PREFIX + tag)
        before = repo.git("status", "--porcelain").stdout
        r = repo.run("version-check", *args, env={"PYTHONDONTWRITEBYTECODE": "1"})
        self.assertEqual(repo.git("status", "--porcelain").stdout, before, "it writes nothing")
        lines = r.stdout.strip().splitlines()
        return r, json.loads(lines[-1]) if lines else None

    def test_ac_002_the_pending_release_is_judged_against_the_newest_tag(self):
        for version, code in (("2.42.0", 0), ("2.41.1", 3)):
            with self.subTest(version=version):
                r, out = self.check(version, ["2.9.0", LAST], {version: [FEAT]})
                self.assertEqual((r.returncode, out["ok"], out["last"], out["pending"]), (code, code == 0, LAST, True))
                self.assertEqual(len(out["problems"]), 1 if code else 0)

    def test_ac_002_a_published_version_has_nothing_to_judge(self):
        r, out = self.check(LAST, [LAST], {LAST: ["published without a prefix"]})
        self.assertEqual((r.returncode, out["pending"], out["problems"]), (0, False, []))

    def test_ac_002_notes_for_a_version_that_was_not_bumped_fail(self):
        r, out = self.check(LAST, [LAST], {LAST: [FIX], "2.42.0": [FEAT]})
        self.assertEqual(r.returncode, 3, out)
        self.assertIn("2.42.0", out["problems"][0])
        r, out = self.check("2.41.1", [LAST], {"2.41.1": [FIX], "2.42.0": [FEAT]})
        self.assertEqual((r.returncode, len(out["problems"]), out["pending"]), (3, 1, True), out)
        r, out = self.check("2.38.0", ["2.38.0"], {"2.38.0": ["x"], "2.39.0": ["not bound"]})
        self.assertEqual((r.returncode, out["problems"]), (0, []))

    def test_ac_002_it_judges_its_own_repository_whatever_the_project_variable_says(self):
        repo, other = Copy(LAST), Copy(LAST)
        for copy in (repo, other):
            self.addCleanup(shutil.rmtree, copy.dir, ignore_errors=True)
        r = repo.run("version-check", env={"CLAUDE_PROJECT_DIR": str(other.dir)})
        self.assertIn("version-check:", r.stderr)  # no tags: it got as far as its own check
        self.assertNotIn("CLAUDE_PROJECT_DIR names", r.stderr)

    def test_ac_002_without_the_published_versions_it_does_not_guess(self):
        r, out = self.check("2.42.0", [], {"2.42.0": [FEAT]})
        self.assertEqual((r.returncode, out), (1, None))
        self.assertIn("version-check:", r.stderr)

    def test_ac_002_a_manifest_without_a_version_is_refused(self):
        r, out = self.check("dev", [LAST], {})
        self.assertEqual((r.returncode, out), (1, None))
        self.assertIn("version-check:", r.stderr)

    def test_ac_002_a_shallow_clone_is_refused_even_with_a_tag(self):
        repo = Copy("2.42.0")
        self.addCleanup(shutil.rmtree, repo.dir, ignore_errors=True)
        repo.write(agent="B")
        repo.commit()
        repo.git("tag", upgrade.TAG_PREFIX + "2.9.0")
        clone = repo.dir / "clone"
        repo.git("clone", "-q", "--depth", "1", repo.dir.as_uri(), str(clone))
        r = subprocess.run([sys.executable, str(clone / ".claude/bin/agentic.py"), "version-check"], cwd=clone,
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        self.assertEqual((r.returncode, r.stdout), (1, ""))
        self.assertIn("version-check: needs the full git history", r.stderr)

    def test_ac_002_an_argument_is_refused(self):
        r, out = self.check(LAST, [LAST], {}, "--fix")
        self.assertEqual((r.returncode, out), (1, None))
        self.assertIn("Uso: version-check", r.stderr)


@FLOW_REPO_ONLY  # it reads this repository's docs and release files
class ReleaseTests(unittest.TestCase):
    def test_ac_004_the_criterion_is_in_the_maintainers_guide(self):
        guide = (ROOT / "docs/how-to/plugin.md").read_text(encoding="utf-8")
        section = guide.split("## Publish a version (maintainers)", 1)[1].split("\n## ", 1)[0]
        for phrase in ("**MAJOR**", "**MINOR**", "**PATCH**", "`fix:`", "`feat:`", "`breaking:`", "RULES_SINCE",
                       "agentic.py version-check", "upgrade_notes.py", "one release a day",
                       "blocks a consumer repository", "needs a manual step"):
            self.assertIn(phrase, section)

    def test_ac_004_the_release_that_introduces_it_follows_it(self):
        plugin = json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(upgrade.version_key(plugin["version"]), (2, 40, 0))
        kinds = {note.split(":")[0] for note in upgrade.NOTES["2.40.0"]}
        self.assertLessEqual(kinds, {"fix", "feat"})
        self.assertIn("feat", kinds)
        self.assertIn("322", " ".join(upgrade.NOTES["2.40.0"]))


if __name__ == "__main__":
    unittest.main()

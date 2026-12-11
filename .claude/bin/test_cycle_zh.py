"""Acceptance tests of design 0074 (issue 252, lot 257): acceptance.build.by names the package that builds what
acceptance reads; a stale build holds only that package and later waves, and its line names the builder. AC-001 ..
AC-004 of docs/architecture/0074-build-by.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_zh.py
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
from test_cycle_z import BUILD, FRESH, STALE, BuildCase  # noqa: E402
from test_faster_runs import ACCEPTANCE, SCOPED  # noqa: E402

FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
BY_ERROR = "acceptance: 'build.by' must name a work package of this manifest."
NO_BY = "acceptance.build has no 'by'"


def by(builder):
    return dict(SCOPED, acceptance=dict(ACCEPTANCE, build=dict(BUILD, by=builder)))


class ByLaterWave(BuildCase):
    manifest = by("WP-03")

    def test_ac_001_an_earlier_wave_is_let_through_without_running_acceptance(self):
        self.built(1000)
        ran = len(self.calls("acc"))
        r = self.report("WP-01")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("STALE BUILD", r.stderr)
        self.assertNotIn("WP-01", self.gate())
        self.assertEqual(len(self.calls("acc")), ran)

    def test_ac_002_the_builder_is_held_and_named(self):
        self.built(1000)
        r = self.report("WP-03")
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn(f"{STALE}; WP-03 builds it in wave 2", r.stderr)

    def test_ac_002_the_agent_command_names_the_builder(self):
        self.built(1000)
        r = self.repo.run("acceptance", env=FRESH)
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        self.assertIn(f"{STALE}; WP-03 builds it in wave 2", r.stdout)


class ByEarlierWave(BuildCase):
    manifest = by("WP-01")

    def test_ac_002_a_peer_of_the_builder_passes_and_a_later_wave_is_held(self):
        self.built(1000)
        r = self.report("WP-02")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("STALE BUILD", r.stderr)
        r = self.report("WP-03")
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("WP-01 builds it in wave 1", r.stderr)


class ValidateTests(unittest.TestCase):
    def validate(self, build):
        repo = Repo(dict(MANIFEST, acceptance=dict(ACCEPTANCE, build=build)))
        self.addCleanup(repo.cleanup)
        r = repo.run("validate")
        return r.returncode, r.stdout + r.stderr

    def test_ac_003_an_unknown_builder_is_rejected(self):
        code, out = self.validate(dict(BUILD, by="WP-09"))
        self.assertNotEqual(code, 0)
        self.assertEqual(out.count(BY_ERROR), 1, out)

    def test_ac_003_a_known_builder_passes_without_the_warning(self):
        code, out = self.validate(dict(BUILD, by="WP-03"))
        self.assertEqual(code, 0, out)
        self.assertNotIn(NO_BY, out)

    def test_ac_003_no_builder_passes_with_one_warning(self):
        code, out = self.validate(BUILD)
        self.assertEqual(code, 0, out)
        self.assertEqual(out.count(NO_BY), 1, out)


@FLOW_REPO_ONLY  # it reads this repository's docs and release notes
class DocsTests(unittest.TestCase):
    def test_ac_004_docs_and_note(self):
        architect = (ROOT / ".claude/commands/architect.md").read_text(encoding="utf-8").splitlines()
        self.assertTrue([x for x in architect if "`acceptance.build`" in x and '"by"' in x])
        self.assertIn("acceptance.build.by", (ROOT / "docs/how-it-works.md").read_text(encoding="utf-8"))
        import upgrade
        notes = " ".join(upgrade.NOTES["2.28.0"])
        self.assertTrue(all(n in notes for n in ("252", "242", "255", "256")), notes)


if __name__ == "__main__":
    unittest.main()

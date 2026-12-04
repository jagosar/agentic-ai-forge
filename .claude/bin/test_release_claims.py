"""Acceptance tests of design 0040 (issues 161, 162): a person can free a stopped agent's claim, and the agents are
told to stop what their tests start. AC-001 .. AC-005 of docs/architecture/0040-release-claims-and-background-tests.md.

Run: python3 -m unittest discover -s .claude/bin -p test_release_claims.py
"""
import json
import subprocess
import sys
import unittest
from pathlib import Path

BIN = Path(__file__).resolve().parent
ROOT = BIN.parents[1]
sys.path.insert(0, str(BIN))
import core  # noqa: E402
from test_agentic import MANIFEST, Repo, bash_payload  # noqa: E402

FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
CLAIM = "python3 .claude/bin/agentic.py claim "
RELEASE = "python3 .claude/bin/agentic.py release"
PERSON = "freeing a claim is for the main thread"


class Case(unittest.TestCase):
    def setUp(self):
        self.repo = Repo(MANIFEST)
        self.addCleanup(self.repo.cleanup)

    def as_agent(self, command, agent_id, agent_type="qa", env=None):
        payload = dict(bash_payload(command), agent_id=agent_id, agent_type=agent_type) if agent_id else \
            bash_payload(command)
        return self.repo.run("hook", stdin=json.dumps(payload), env=env)

    def claims(self):
        path = self.repo.dir / ".claude/state/claims.json"
        return json.loads(path.read_text(encoding="utf-8") or "{}") if path.exists() else {}


class ReleaseTests(Case):
    def test_ac_001_a_person_frees_a_stopped_agent_s_claim_and_the_new_agent_claims(self):
        self.assertEqual(self.as_agent(CLAIM + "WP-01", "i1", "implementer").returncode, 0)
        self.assertEqual(self.as_agent(CLAIM + "QA", "q1").returncode, 0)
        refused = self.as_agent(CLAIM + "QA", "q2")
        self.assertEqual(refused.returncode, 2)
        self.assertIn("was already claimed", refused.stderr)
        self.assertIn("agentic.py release QA", refused.stderr)
        r = self.repo.run("release", "QA")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("Released QA (agent q1).", r.stdout)
        self.assertEqual(self.as_agent(CLAIM + "QA", "q2").returncode, 0)
        self.assertEqual(self.claims(), {"i1": "WP-01", "q2": "QA"})

    def test_ac_002_release_without_an_id_frees_every_claim_and_refuses_an_unknown_one(self):
        empty = self.repo.run("release")
        self.assertEqual((empty.returncode, empty.stdout.strip()), (0, "Nothing to release."), empty.stderr)
        for agent_id, zone, kind in (("a", "WP-01", "implementer"), ("b", "WP-02", "implementer"), ("c", "QA", "qa")):
            self.assertEqual(self.as_agent(CLAIM + zone, agent_id, kind).returncode, 0)
        every = self.repo.run("release")
        self.assertEqual(every.returncode, 0, every.stderr)
        self.assertEqual(every.stdout.count("Released "), 3)
        self.assertEqual(self.claims(), {})
        self.assertIn("Nothing to release.", self.repo.run("release").stdout)
        unknown = self.repo.run("release", "WP-99")
        self.assertEqual(unknown.returncode, 1)
        self.assertIn("WP-99 does not exist in the manifest.", unknown.stdout + unknown.stderr)


class GuardTests(Case):
    def test_ac_003_no_agent_can_run_release(self):
        refused = [(RELEASE + " QA", "x1", None), (RELEASE + " QA", None, {"AGENTIC_WP": "WP-01"}),
                   ("cd x && agentic.py release", "x1", None),
                   ('python3 ".claude/bin/agentic.py" release QA', "x1", None),
                   ("python3 .claude\\bin\\agentic.py release", "x1", None)]
        for command, agent_id, env in refused:
            with self.subTest(command=command, agent_id=agent_id):
                r = self.as_agent(command, agent_id, env=env)
                self.assertEqual(r.returncode, 2, r.stderr)
                self.assertIn(PERSON, r.stderr)
        self.assertEqual(self.as_agent(RELEASE + " QA", None).returncode, 0, "the main thread may")
        allowed = [CLAIM + "QA", "python3 .claude/bin/agentic.py status",
                   "python3 .claude/bin/agentic.py release-notes",
                   "echo release", 'grep -rn "agentic.py release" .']
        for command in allowed:
            with self.subTest(command=command):
                self.assertEqual(self.as_agent(command, "y1").returncode, 0)


def section(text, title):
    return text.split(title, 1)[1].split("\n## ", 1)[0] if title in text else ""


class TextTests(unittest.TestCase):
    def lines(self, rel):
        return (ROOT / rel).read_text(encoding="utf-8").splitlines()

    def test_ac_004_the_agents_are_told_to_stop_what_their_tests_start(self):
        common = (ROOT / ".claude/rules-library/common.md").read_text(encoding="utf-8")
        tests, commands = section(common, "## Tests"), section(common, "## Commands")
        self.assertTrue([x for x in tests.splitlines() if "background" in x and "cleanup" in x])
        self.assertTrue([x for x in commands.splitlines() if "background" in x and "timeout" in x])
        pinned = [x for x in commands.splitlines() if "-q" in x and "tail -n 80" in x and ".claude/state/outputs/" in x]
        self.assertTrue(pinned, "the Commands line design 0038 pins stays")
        self.assertIn("## Before saying DONE", common)
        for agent in ("qa.md", "test-author.md"):
            told = [x for x in self.lines(f".claude/agents/{agent}") if "background" in x and "stop" in x]
            self.assertTrue(told, agent)

    @FLOW_REPO_ONLY  # the commands are not installed as files a project's tests can read
    def test_ac_004_implement_says_how_to_free_a_claim(self):
        self.assertTrue([x for x in self.lines(".claude/commands/implement.md") if "agentic.py release" in x])


@FLOW_REPO_ONLY  # it reads this repository's docs and release files
class ReleaseFileTests(unittest.TestCase):
    def test_ac_005_release_2_24_2(self):
        plugin = json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(tuple(int(n) for n in plugin["version"].split(".")), (2, 24, 2))
        import upgrade
        keys = list(upgrade.NOTES)
        self.assertEqual(keys[keys.index("2.24.2") + 1], "2.24.1")
        note = " ".join(upgrade.NOTES["2.24.2"])
        for word in ("agentic.py release", "161", "162"):
            self.assertIn(word, note)
        works = (ROOT / "docs/how-it-works.md").read_text(encoding="utf-8")
        self.assertIn("agentic.py release", works)
        self.assertNotIn("2.24.2", works)
        stale = "2.24." + "1"  # not written whole: earlier acceptance files forbid pins beside a version
        old = (BIN / "test_acceptance_v222.py").read_text(encoding="utf-8")
        self.assertFalse([x for x in old.splitlines() if "plugin[" in x and f'"{stale}"' in x])
        q = subprocess.run([sys.executable, str(BIN / "agentic.py"), "quality"], cwd=ROOT, capture_output=True)
        self.assertEqual(q.returncode, 0, q.stdout.decode()[-400:])


if __name__ == "__main__":
    unittest.main()

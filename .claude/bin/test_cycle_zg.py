"""Acceptance tests of design 0073 (lot 257): the hook's root check follows a cd anywhere before agentic.py, resolved
from the agent's directory, and never reads a cd inside quotes, a heredoc or a subshell. AC-001 and AC-002 of
docs/architecture/0073-gate-guard-cd.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_zg.py
"""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

BIN = Path(__file__).resolve().parent
ROOT = BIN.parents[1]
sys.path.insert(0, str(BIN))
import core  # noqa: E402
from test_agentic import MANIFEST, Repo, bash_payload  # noqa: E402

FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
REFUSED = "Your shell is in"
QUALITY = "python3 .claude/bin/agentic.py quality"


class HookTests(unittest.TestCase):
    def setUp(self):
        self.repo = Repo(MANIFEST)
        self.addCleanup(self.repo.cleanup)
        (self.repo.dir / "src/deep").mkdir(parents=True, exist_ok=True)

    def hook(self, command, cwd):
        payload = dict(bash_payload(command), cwd=str(cwd))
        return self.repo.run("hook", stdin=json.dumps(payload))

    def assert_passes(self, command, cwd):
        r = self.hook(command, cwd)
        self.assertNotIn(REFUSED, r.stderr, command)
        self.assertEqual(r.returncode, 0, (command, r.stderr))

    def test_ac_001_a_cd_to_the_root_is_followed_from_the_agent_directory(self):
        src = self.repo.dir / "src"
        for command in ("cd .. && python3 .claude/bin/agentic.py open-stage 1",
                        f"python3 - <<'EOF'\nprint(1)\nEOF\ncd .. && {QUALITY}",
                        f'cd /tmp; cd "{self.repo.dir}" && {QUALITY}',
                        f"cat > f <<EOF\nEOF\ncd .. && {QUALITY}"):  # an empty heredoc does not hide the cd
            with self.subTest(command=command):
                self.assert_passes(command, src)

    def test_ac_001_an_unknown_target_does_not_block(self):
        for command in (f'cd "$ROOT" && {QUALITY}', f"cd -P /tmp && {QUALITY}", f"cd && {QUALITY}",
                        f"cd ~/x && {QUALITY}"):
            with self.subTest(command=command):
                self.assert_passes(command, self.repo.dir / "src")

    def test_ac_001_a_cd_in_quotes_a_subshell_or_a_heredoc_is_not_followed(self):
        for command in (f'echo "a; cd x" && {QUALITY}', f"(make; cd /tmp); {QUALITY}", f"ls | cd /tmp && {QUALITY}",
                        f"cat > f <<'EOF'\ncd /tmp\nEOF\n{QUALITY}"):
            with self.subTest(command=command):
                self.assert_passes(command, self.repo.dir)

    def test_ac_001_a_cd_to_a_wrong_directory_is_refused(self):
        r = self.hook("cd .. && python3 .claude/bin/agentic.py open-stage 1", self.repo.dir / "src/deep")
        self.assertEqual(r.returncode, 2)
        self.assertIn(f"{REFUSED} {(self.repo.dir / 'src').resolve()},", r.stderr)
        other = Path(tempfile.mkdtemp(prefix="not-the-root-"))  # absolute on every system (/tmp is not on Windows)
        self.addCleanup(shutil.rmtree, other, True)
        r = self.hook(f'cd "{other.as_posix()}" && {QUALITY}', self.repo.dir)
        self.assertEqual(r.returncode, 2)
        self.assertIn(f"{REFUSED} {other.resolve()},", r.stderr)
        self.assertIn(f'cd "{self.repo.dir.resolve()}" && {QUALITY}`', r.stderr)
        r = self.hook(f'cd "{other.as_posix()}/a~1" && {QUALITY}', self.repo.dir)
        self.assertEqual(r.returncode, 2, "a ~ inside a name (a Windows short name) is not the home directory")

    def test_ac_001_today_refusal_and_words_holding_cd(self):
        r = self.hook("python3 .claude/bin/agentic.py open-stage 1", self.repo.dir / "src")
        self.assertEqual(r.returncode, 2)
        self.assertIn(REFUSED, r.stderr)
        r = self.hook(f"abcd .. && {QUALITY}", self.repo.dir / "src")
        self.assertIn(REFUSED, r.stderr, "abcd is not a cd")
        self.assert_passes(f"cd\n{QUALITY}", self.repo.dir / "src")  # a bare cd goes to $HOME: unknown


@FLOW_REPO_ONLY  # it reads this repository's release notes
class NotesTests(unittest.TestCase):
    def test_ac_002_the_note(self):
        import upgrade
        notes = " ".join(upgrade.NOTES["2.28.0"])
        self.assertTrue(all(n in notes for n in ("gate_guard", "cd", "242", "255", "256")), notes)


if __name__ == "__main__":
    unittest.main()

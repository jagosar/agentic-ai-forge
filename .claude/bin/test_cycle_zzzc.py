"""Acceptance tests of design 0119 (issue 367): a command that waits for input nobody gives is refused before it runs,
and `status` marks the agent that is stuck. AC-013 to AC-016 of docs/architecture/0119-open-stdin.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_zzzc.py
"""
import json
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

BIN = Path(__file__).resolve().parent
sys.path.insert(0, str(BIN))
import core  # noqa: E402
import idle  # noqa: E402
import installer  # noqa: E402
import open_stdin  # noqa: E402
import upgrade_notes  # noqa: E402
from test_agentic import MANIFEST, Repo  # noqa: E402

ROOT = BIN.parents[1]
FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
HEREDOC = "cat > src/a.py <<'EOF'\nSECRET_BODY = 1\ncat\nEOF\n"
FILLER = HEREDOC + "cat > src/a.py 2>/dev/null; true"
CLAIM = "python3 .claude/bin/agentic.py claim WP-01"


class HookTests(unittest.TestCase):
    def setUp(self):
        self.repo = Repo(MANIFEST)
        self.addCleanup(self.repo.cleanup)

    def bash(self, command, agent="a1", kind="implementer"):
        payload = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(self.repo.dir)}
        if agent:
            payload.update(agent_id=agent, agent_type=kind)
        return self.repo.run("hook", stdin=json.dumps(payload))

    def test_ac_013_a_command_that_would_wait_is_refused(self):
        self.assertEqual(self.bash(CLAIM).returncode, 0)
        for command, program in ((FILLER, "cat"), ("tee src/a.py", "tee"), ("cat -", "cat")):
            with self.subTest(command=command):
                r = self.bash(command)
                self.assertEqual(r.returncode, 2, r.stdout)
                self.assertIn(f"`{program}`", r.stderr)
                self.assertIn("time limit", r.stderr)
                self.assertNotIn("SECRET_BODY", r.stderr)
        self.assertEqual(self.bash(HEREDOC).returncode, 0, "the heredoc alone runs")

    def test_ac_013_the_main_thread_is_not_judged(self):
        self.assertEqual(self.bash("cat -", agent=None).returncode, 0)

        self.assertEqual(self.bash("cat -", agent="a2", kind="Explore").returncode, 0, "nor one with no zone")

    def test_ac_013_what_waits(self):
        for command in (FILLER, "cat", "cat -", "cat a.txt -", "timeout 9 cat", "A=1 cat", "true && cat > src/a.py",
                        "cat /dev/stdin", "false || cat", "ls | wc -l; cat", "/bin/cat -n", "tr a b", "sort -u",
                        "cat > a 2>&1", "cat > a <<!\nx\n!\ncat", "echo '|'; cat", "wc -l\ntrue"):
            with self.subTest(command=command):
                self.assertIsNotNone(open_stdin.waiting_program(command))


class InputTests(unittest.TestCase):
    def test_ac_014_what_has_its_input(self):
        for command in (
                "cat a.txt", "ls | cat", "ls |\ncat", "ls | \\\n  sort | \\\n  head", "sort \\\n a.txt", "ls |& tee a",
                "ls |\n\n  # sorted\n  sort", "cat < a", "cat <<< x", HEREDOC, "cat <<A - <<B\ncat\nA\ncat\nB\n",
                "while read x; do cat; done < a", "ls | while read x; do cat; done", "ls | (read a; cat; true)",
                "{ cat; true; } < a", "if true; then cat; fi < a", "f() {\ncat\n}\nls | f",
                "case a in a) cat;; esac < b", "exec < a; cat", "echo 'x; cat'", 'echo "a\ncat\nb"', "head -n 5",
                "cat --help", "sort --files0-from=a", "sort -t - -k 2 a.txt", "if cat; then true; fi < a",
                "xargs -a list cat", "ls | xargs cat",
                "git commit -m \"$(cat <<'EOF'\nfix: x\n\ncat\nEOF\n)\"", "x=$(ls | cat; true)", "x=`ls; cat`",
                "echo 'open", "", "tail -f log", "cat $FILES", "grep x a | tee b", "cat <(ls)", "mycat", "echo cat",
                "f() { read h; sort; }\nls | f", "foo() { a; sort -u; }; foo < x", "f(){ a; cat; }; f < x",
                "while read l; do case $l in a) echo;; esac; cat; done < f", "for x in a; do { echo; }; cat; done < f",
                "if read a; cat; then x; fi < f", "while read a; sort; do x; done < f",
                "cat > x.md <<'EOF'\n  cat <<EOF\n  EOF\nsort\nEOF\n", "./tools/sort", "scripts/tail", "cat -- -n.txt",
                "python3 a.py \"$(cat <<'EOF'\nsay \"a\nsort\nb\"\nEOF\n)\"", 'echo "$(echo "a\nsort\n")"',
                "cat > a.txt <<!\nsort\n!\n", "cat > a <<@@\ncat\n@@\n", "echo $'it\\'s\ncat\n'", "cat a\r\n",
                "# cat\nls", "ls # it's\ncat a", "cat <<-EOF > a\n\tcat\n\tEOF\n", "cat > a << \"E-1\"\ncat\nE-1\n"):
            with self.subTest(command=command):
                self.assertIsNone(open_stdin.waiting_program(command))

    def test_ac_014_a_long_or_odd_command_costs_nothing(self):
        started = time.monotonic()
        for command in ("a" * 100000, "a;" * 50000, "'" * 99999, "(" * 100000, "\\\n" * 50000, "<<" * 50000, None, 3):
            open_stdin.waiting_program(command)
        self.assertLess(time.monotonic() - started, 5)


class StatusTests(unittest.TestCase):
    def setUp(self):
        self.repo = Repo(MANIFEST)
        self.addCleanup(self.repo.cleanup)
        self.assertEqual(self.repo.run("open-stage", "1").returncode, 0)
        self.assertEqual(self.call("Bash", command=CLAIM).returncode, 0)

    def call(self, tool, **tinput):
        return self.repo.run("hook", stdin=json.dumps({
            "tool_name": tool, "tool_input": tinput, "agent_id": "a1", "agent_type": "implementer",
            "cwd": str(self.repo.dir)}))

    def status(self, minutes):
        """The running line of WP-01 and the whole text, with the agent's last call that old."""
        text = self.status_text(minutes)
        return next(x for x in text.splitlines() if x.startswith("- [running]") and "WP-01" in x), text

    def status_text(self, minutes):
        path = self.repo.dir / ".claude/state/hook-seen.json"
        seen = json.loads(path.read_text(encoding="utf-8"))
        seen["agents"]["a1"]["ts"] = time.time() - minutes * 60
        path.write_text(json.dumps(seen), encoding="utf-8")
        return self.repo.run("status").stdout

    def test_ac_015_the_agent_s_own_line_says_it(self):
        self.call("Bash", command=HEREDOC)
        line, text = self.status(20)
        self.assertIn("quiet for 20 min", line)
        self.assertIn("cat > src/a.py <<'EOF' SECRET_BODY = 1", line)
        self.assertIn("## Quiet agents", text)
        self.assertNotIn("quiet for", self.status(5)[0])
        self.repo.run("mark", "WP-01", "done")
        path = self.repo.dir / ".claude/state/ledger.md"
        self.status_text(20)
        self.assertNotIn("quiet for", path.read_text(encoding="utf-8"), "it ended")

    def test_ac_015_an_agent_that_reported_is_not_quiet(self):
        self.call("StructuredOutput", status="BLOCKED")
        line, text = self.status(20)
        self.assertNotIn("quiet for", line)
        self.assertNotIn("## Quiet agents", text)

    def test_ac_015_the_fallback_s_record_may_be_of_the_attempt_before(self):
        old = {"ts": 0, "tool": "StructuredOutput", "command": ""}
        for claims, listed in (({"a1": "WP-01"}, False), ({}, True)):
            files = {"claims.json": claims, "ledger.json": {"WP-01": {"state": "running"}},
                     "hook-seen.json": {"agents": {"a1": old, "WP-01": old} if not claims else {"a1": old}}}
            with mock.patch.object(idle, "_read", lambda path, files=files: files[path.name]):
                self.assertEqual(bool(idle.quiet_agents(Path("state"), 5000)), listed)

    def test_ac_015_the_mark_is_short(self):
        said = idle.mark({"id": "WP-01", "agent": "a", "idle_s": 1200, "tool": "Bash", "command": "x" * 300})
        self.assertLess(len(said), 130)
        self.assertIn("…", said)
        self.assertEqual(idle.mark({"id": "WP-01", "agent": "a", "idle_s": 1200, "tool": "Read", "command": ""}),
                         "quiet for 20 min, last: Read")


@FLOW_REPO_ONLY
class ReleaseTests(unittest.TestCase):
    def test_ac_016_the_notes_the_rule_and_the_guide(self):
        notes = upgrade_notes.NOTES["2.46.5"]
        self.assertTrue(any(n.startswith("fix: ") and "#367" in n for n in notes))
        self.assertFalse([n for n in notes if n.startswith("feat")])
        self.assertIn("open_stdin", installer.INSTALL_BIN.split())
        self.assertIn("2.13.0", upgrade_notes.NOTES)
        for path, words in ((".claude/rules-library/common.md", ("cat > file; true", "time limit")),
                            ("docs/how-it-works.md", ("open_stdin.py", "quiet for")),
                            (".claude/commands/implement.md", ("names quiet agents",))):
            text = (ROOT / path).read_text(encoding="utf-8")
            for word in words:
                self.assertIn(word, text, path)


if __name__ == "__main__":
    unittest.main()

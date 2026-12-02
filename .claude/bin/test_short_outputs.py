"""Acceptance tests of design 0038: long command outputs stay out of the agents' context. AC-001 .. AC-008 of
docs/architecture/0038-short-outputs.md.

Run: python3 -m unittest discover -s .claude/bin -p test_short_outputs.py
The hook runs on payloads built here, in temporary roots; nothing runs a real Claude Code.
"""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

BIN = Path(__file__).resolve().parent
ROOT = BIN.parents[1]
sys.path.insert(0, str(BIN))
import core  # noqa: E402
from test_agentic import Repo  # noqa: E402

FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
OUTPUTS = ".claude/state/outputs"
HOOK = "python3 \"$CLAUDE_PROJECT_DIR/.claude/bin/outputs.py\" || true"


def outputs_module():
    import outputs
    return outputs


def numbered(count, failing=()):
    return "\n".join(f"line {i} FAILED" if i in failing else f"line {i}" for i in range(1, count + 1)) + "\n"


def post(stdout, stderr="", agent_id="ag1", command="pytest -q", event="PostToolUse", interrupted=False):
    payload = {"hook_event_name": event, "tool_name": "Bash", "tool_input": {"command": command},
               "tool_response": {"stdout": stdout, "stderr": stderr, "interrupted": interrupted, "isImage": False}}
    if agent_id:
        payload.update(agent_id=agent_id, agent_type="implementer")
    return payload


class RootCase(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="outputs-")).resolve()
        self.addCleanup(shutil.rmtree, self.root, True)
        self.state = self.root / ".claude" / "state"
        self.state.mkdir(parents=True)
        self.claim("ag1", "WP-01")

    def claim(self, agent_id, owner):
        path = self.state / "claims.json"
        claims = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        path.write_text(json.dumps(dict(claims, **{agent_id: owner})), encoding="utf-8")

    def trim(self, payload, env=None):
        return outputs_module().trim(payload, env or {}, self.root)

    def log(self):
        path = self.state / "commands.jsonl"
        lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
        return [json.loads(x) for x in lines if '"output"' in x]

    def files(self):
        folder = self.root / OUTPUTS
        return sorted(p.name for p in folder.iterdir()) if folder.exists() else []


class CutTests(RootCase):
    def test_ac_001_a_long_output_is_cut_to_its_failing_lines_and_its_end(self):
        out = self.trim(post(numbered(200, failing=(50, 120, 150)), "ERROR: boom\n"))
        spec = out["hookSpecificOutput"]
        self.assertEqual(spec["hookEventName"], "PostToolUse")
        new = spec["updatedToolOutput"]
        self.assertEqual((new["stderr"], new["interrupted"], new["isImage"]), ("", False, False))
        shown = new["stdout"].split("\n")
        self.assertTrue(shown[0].startswith("[agentic] output cut: 202 lines,"), shown[0])
        self.assertIn(f"{OUTPUTS}/WP-01-1.txt", shown[0])
        tail = [f"line {i}" for i in range(183, 201)] + ["--- stderr ---", "ERROR: boom"]
        self.assertEqual(shown[1:], ["line 50 FAILED", "line 120 FAILED", "line 150 FAILED"] + tail)
        self.assertEqual(len(shown), 24)
        whole = (self.root / OUTPUTS / "WP-01-1.txt").read_text(encoding="utf-8")
        self.assertEqual(whole, numbered(200, failing=(50, 120, 150)).rstrip("\n") + "\n--- stderr ---\nERROR: boom")
        [line] = self.log()
        got = (line["output"], line["event"], line["cut"], line["lines"])
        self.assertEqual(got, ("WP-01", "PostToolUse", True, 202))
        self.assertEqual((line["chars"], line["kept_chars"]), (len(whole), len(new["stdout"])))
        self.trim(post(numbered(100)))
        self.assertEqual(self.files(), ["WP-01-1.txt", "WP-01-2.txt"])

    def test_ac_001_what_is_not_cut(self):
        self.claim("ag2", "../x")
        cases = [post(numbered(80)), post("x" * 8000), post(numbered(200), agent_id=None),
                 post(numbered(200), agent_id="unclaimed"), post(numbered(200), agent_id="ag2"),
                 post(numbered(200), command="python3 .claude/bin/agentic.py verify"),
                 dict(post(numbered(200)), tool_name="Read")]
        for payload in cases:
            with self.subTest(payload=str(payload)[:120]):
                self.assertIsNone(self.trim(payload))
        self.assertEqual((self.files(), self.log()), ([], []))


class FallbackTests(RootCase):
    def test_ac_002_fallback_agents_long_lines_and_the_file_cap(self):
        self.assertIsNotNone(self.trim(post(numbered(100), agent_id=None), {"AGENTIC_WP": "QA"}))
        self.assertEqual(self.files(), ["QA-1.txt"])
        out = self.trim(post("y" * 20000, agent_id=None), {"AGENTIC_WP": "QA"})
        shown = out["hookSpecificOutput"]["updatedToolOutput"]["stdout"].split("\n")
        self.assertTrue(all(len(x) <= 300 for x in shown[1:]), [len(x) for x in shown])
        for _ in range(55):
            self.trim(post(numbered(100), agent_id=None), {"AGENTIC_WP": "QA"})
        names = self.files()
        self.assertEqual(len(names), 50)
        self.assertIn("QA-57.txt", names)
        self.assertFalse({f"QA-{i}.txt" for i in range(1, 8)} & set(names))

    def test_ac_002_a_name_another_agent_took_is_never_overwritten(self):
        self.claim("r1", "REVIEW")
        folder = self.root / OUTPUTS
        folder.mkdir(parents=True)
        for name in ("REVIEW-1.txt", "REVIEW-2.txt"):
            (folder / name).write_text("theirs", encoding="utf-8")
        out = self.trim(post(numbered(100), agent_id="r1"))
        self.assertIn("REVIEW-3.txt", out["hookSpecificOutput"]["updatedToolOutput"]["stdout"])
        self.assertEqual([(folder / n).read_text(encoding="utf-8") for n in ("REVIEW-1.txt", "REVIEW-2.txt")],
                         ["theirs", "theirs"])

    def test_ac_002_odd_payloads_are_ignored(self):
        for payload in (None, "x", [], dict(post(numbered(200)), tool_response=[1]),
                        dict(post(numbered(200)), tool_response={"stderr": "x"})):
            with self.subTest(payload=str(payload)[:80]):
                self.assertIsNone(self.trim(payload))


class FailureTests(RootCase):
    def test_ac_003_a_long_failure_is_counted_not_cut(self):
        self.claim("ag1", "WP-02")
        text = numbered(150)
        by_error = {"hook_event_name": "PostToolUseFailure", "tool_name": "Bash", "agent_id": "ag1",
                    "tool_input": {"command": "pytest"}, "error": text}
        by_response = dict(by_error, tool_response=text)
        del by_response["error"]
        short = dict(by_error, error="one line")
        for payload in (by_error, by_response, short):
            self.assertIsNone(self.trim(payload))
        self.assertEqual(self.files(), [])
        self.assertEqual([(x["output"], x["event"], x["lines"], x["cut"]) for x in self.log()],
                         [("WP-02", "PostToolUseFailure", 150, False)] * 2)


class ScriptTests(RootCase):
    def run_hook(self, stdin, env=None):
        import os
        environ = dict(os.environ, CLAUDE_PROJECT_DIR=str(self.root), **(env or {}))
        environ.pop("AGENTIC_WP", None) if not env else None
        return subprocess.run([sys.executable, str(BIN / "outputs.py")], input=stdin, capture_output=True, text=True,
                              encoding="utf-8", env=environ)

    def test_ac_004_the_hook_never_stops_a_call(self):
        for stdin in ("not json", "{}"):
            r = self.run_hook(stdin)
            self.assertEqual((r.returncode, r.stdout), (0, ""), r.stderr)
        r = self.run_hook(json.dumps(post(numbered(100))))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout)["hookSpecificOutput"]["hookEventName"], "PostToolUse")


class TimingsTests(unittest.TestCase):
    def test_ac_005_the_run_s_timings_count_the_cuts(self):
        repo = Repo()
        self.addCleanup(repo.cleanup)
        self.assertEqual(repo.run("pipeline-plan").returncode, 0)
        calls = [("WP-01", post(numbered(100), agent_id=None)), ("WP-01", post(numbered(300), agent_id=None)),
                 ("WP-02", {"hook_event_name": "PostToolUseFailure", "tool_name": "Bash",
                            "tool_input": {"command": "pytest"}, "error": numbered(120)})]
        for owner, payload in calls:
            r = subprocess.run([sys.executable, str(BIN / "outputs.py")], input=json.dumps(payload), cwd=repo.dir,
                               capture_output=True, text=True, encoding="utf-8",
                               env=dict(repo.env, AGENTIC_WP=owner))
            self.assertEqual(r.returncode, 0, r.stderr)
        log = [json.loads(x) for x in (repo.dir / ".claude/state/commands.jsonl").read_text(encoding="utf-8")
               .splitlines() if '"output"' in x]
        saved = sum(x["chars"] - x["kept_chars"] for x in log if x["cut"])
        r = repo.run("save-result", stdin=json.dumps({"result": "OK"}))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        result = json.loads((repo.dir / ".claude/state/runs/workflow-result.json").read_text(encoding="utf-8"))
        self.assertEqual(result["timings"]["outputs"],
                         [{"owner": "WP-01", "cut": 2, "not_cut": 0, "chars_saved": saved},
                          {"owner": "WP-02", "cut": 0, "not_cut": 1, "chars_saved": 0}])
        self.assertEqual(set(result["timings"]), {"seconds", "steps", "commands", "outputs"})
        self.assertEqual(repo.run("pipeline-plan").returncode, 0)
        self.assertFalse((repo.dir / OUTPUTS).exists())


class InstallTests(unittest.TestCase):
    def entries(self, settings, event):
        return [(e.get("matcher"), h["command"]) for e in settings.get("hooks", {}).get(event, [])
                for h in e.get("hooks", []) if "outputs.py" in h.get("command", "")]

    def test_ac_006_the_flow_s_settings_declare_the_hook_once(self):
        settings = json.loads((ROOT / ".claude/settings.json").read_text(encoding="utf-8"))
        for event in ("PostToolUse", "PostToolUseFailure"):
            self.assertEqual(self.entries(settings, event), [("Bash", HOOK)], event)
            waiting = [h for e in settings["hooks"][event] for h in e["hooks"] if "waiting.py" in h["command"]]
            self.assertEqual(len(waiting), 1)

    def test_ac_006_install_adds_it_once_and_keeps_the_project_s_own(self):
        target = Path(tempfile.mkdtemp(prefix="outputs-install-"))
        self.addCleanup(shutil.rmtree, target, True)
        mine = {"matcher": "Edit", "hooks": [{"type": "command", "command": "echo mine"}]}
        subprocess.run(["git", "init", "-q"], cwd=target, check=True)
        (target / ".claude").mkdir()
        (target / ".claude/settings.json").write_text(json.dumps({"hooks": {"PostToolUse": [mine]}}), encoding="utf-8")
        for _ in range(2):
            r = subprocess.run([sys.executable, str(BIN / "agentic.py"), "install", str(target)], capture_output=True,
                               text=True, encoding="utf-8")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        settings = json.loads((target / ".claude/settings.json").read_text(encoding="utf-8"))
        for event in ("PostToolUse", "PostToolUseFailure"):
            self.assertEqual(self.entries(settings, event), [("Bash", HOOK)], event)
        self.assertIn(mine, settings["hooks"]["PostToolUse"])
        self.assertTrue((target / ".claude/bin/outputs.py").is_file())


class TextTests(unittest.TestCase):
    def test_ac_007_the_agents_are_told(self):
        library = (ROOT / ".claude/rules-library/common.md").read_text(encoding="utf-8")
        installed = ROOT / ".claude/rules/agentic/common.md"  # rules-sync's copy, git-ignored: absent in a clone
        if installed.is_file():
            self.assertEqual(library, installed.read_text(encoding="utf-8"))
        section = library.split("## Commands", 1)[1].split("\n## ", 1)[0] if "## Commands" in library else ""
        self.assertTrue([x for x in section.splitlines() if "-q" in x and "tail -n 80" in x and OUTPUTS + "/" in x])
        self.assertIn("## Before saying DONE", library)
        self.assertLess(library.index("## Commands"), library.index("## Before saying DONE"))

    @FLOW_REPO_ONLY  # the commands are not installed as files a project's tests can read
    def test_ac_007_implement_presents_the_cuts(self):
        lines = [x for x in (ROOT / ".claude/commands/implement.md").read_text(encoding="utf-8").splitlines()
                 if "`timings`" in x]
        self.assertEqual(len(lines), 1)
        for word in ("outputs", "chars_saved", "repeats"):
            self.assertIn(word, lines[0])


@FLOW_REPO_ONLY  # it reads this repository's docs and release files
class ReleaseTests(unittest.TestCase):
    def test_ac_008_release_2_24_0(self):
        plugin = json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(tuple(int(n) for n in plugin["version"].split(".")), (2, 24, 0))
        import upgrade
        keys = list(upgrade.NOTES)
        self.assertEqual(keys[keys.index("2.24.0") + 1], "2.23.0")
        self.assertTrue(any(OUTPUTS + "/" in n for n in upgrade.NOTES["2.24.0"]))
        works = (ROOT / "docs/how-it-works.md").read_text(encoding="utf-8")
        for word in ("outputs.py", "chars_saved"):
            self.assertIn(word, works)
        self.assertNotIn("2.24.0", works)
        stale = "2.23." + "0"  # not written whole: earlier acceptance files forbid pins beside a version
        old = (BIN / "test_acceptance_v222.py").read_text(encoding="utf-8")
        self.assertFalse([x for x in old.splitlines() if "plugin[" in x and f'"{stale}"' in x])
        q = subprocess.run([sys.executable, str(BIN / "agentic.py"), "quality"], cwd=ROOT, capture_output=True)
        self.assertEqual(q.returncode, 0, q.stdout.decode()[-400:])


if __name__ == "__main__":
    unittest.main()

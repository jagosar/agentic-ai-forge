"""Acceptance tests of design 0129: a changed flow stops its agents at once, and `sandbox` keeps it from being changed.
AC-013 to AC-019 of docs/architecture/0129-seal-and-sandbox.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_zzzm.py
The hook and the stages run in a temporary copy of the flow. No test starts a real `claude`.
"""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

BIN = Path(__file__).resolve().parent
ROOT = BIN.parents[1]
sys.path.insert(0, str(BIN))
import compat  # noqa: E402
import core  # noqa: E402
import installer  # noqa: E402
import pipeline_parts  # noqa: E402
import stop_reasons  # noqa: E402
import upgrade_notes  # noqa: E402
from test_cycle_zzzk import HookCase  # noqa: E402
from test_hook_path import hook_copy  # noqa: E402

FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
POSIX_ONLY = unittest.skipIf(compat.IS_WINDOWS, "named pipes and bwrap are not on Windows")
ENTRY = ".claude/bin/agentic.py"
GUARD = ".claude/bin/shell_guard.py"
CHANGED = "the flow changed since this run began"
TITLE = "THE FLOW CHANGED since this run began"
UNCHECKED = "CONTENT NOT CHECKED"
CUT = '{"files": {'
CALLERS = {"AGENTIC_WP": {"wp": "WP-01"}, "implementer": {"agent_id": "a1", "agent_type": "implementer"},
           "gatekeeper": {"agent_id": "a2", "agent_type": "gatekeeper", "command": f"python3 {ENTRY} status"},
           "Explore": {"agent_id": "a3", "agent_type": "Explore"}, "main thread": {}}
STOPPED = ("AGENTIC_WP", "implementer")


def git(folder, *args):
    subprocess.run(["git", "-c", "user.email=a@example.com", "-c", "user.name=a", *args], cwd=folder, check=True,
                   capture_output=True)


class FlowCase(unittest.TestCase):
    """A repository that carries a copy of the flow, committed."""

    def setUp(self):
        self.project = hook_copy(self)
        for folder in ("commands", "workflows"):
            shutil.copytree(BIN.parent / folder, self.project / ".claude" / folder)
        (self.project / ".gitignore").write_text(".claude/state/\n__pycache__/\n.claude/settings.local.json\n",
                                                 encoding="utf-8")
        git(self.project, "add", "-A")
        git(self.project, "commit", "-qm", "x")
        self.seal_file = self.project / ".claude/state/seal.json"

    def env(self, wp=None):
        kept = {k: v for k, v in os.environ.items() if k not in ("AGENTIC_WP", "CLAUDECODE")}
        return dict(kept, CLAUDE_PROJECT_DIR=str(self.project), **({"AGENTIC_WP": wp} if wp else {}))

    def flow(self, *args, stdin=None):
        r = subprocess.run([sys.executable, str(self.project / ENTRY), *args], cwd=self.project, input=stdin,
                           capture_output=True, text=True, env=self.env(), encoding="utf-8", errors="replace")
        return r.returncode, r.stdout + r.stderr

    def hook(self, wp=None, command="ls", tool="Bash", tool_input=None, **more):
        data = {"tool_name": tool, "tool_input": tool_input or {"command": command}, "cwd": str(self.project), **more}
        r = subprocess.run([sys.executable, str(self.project / ".claude/bin/hook.py")], cwd=self.project,
                           input=json.dumps(data), capture_output=True, text=True, env=self.env(wp),
                           encoding="utf-8", errors="replace")
        return r.returncode, r.stderr

    def sealed(self):
        code, out = self.flow("pipeline-plan")
        self.assertEqual(code, 0, out)
        return json.loads(self.seal_file.read_text(encoding="utf-8"))

    def write(self, rel, text):
        path = self.project / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def spoil(self, rel=GUARD):
        """Changes a file of the flow as an agent's script would; what it gives puts it back."""
        path = self.project / rel
        was = path.read_bytes()
        path.write_bytes(was + b"\n# changed\n")
        return lambda: path.write_bytes(was)

    def broken(self):
        return json.loads(self.seal_file.read_text(encoding="utf-8"))["broken"]


class SealTests(FlowCase):
    def stops(self, name, callers=CALLERS):
        """The flow's agents are stopped with that name, and nobody else is."""
        for who in callers:
            with self.subTest(name, who=who):
                code, err = self.hook(**CALLERS[who])
                if who in STOPPED:
                    self.assertEqual(code, 2, err)
                    self.assertIn(CHANGED, err)
                    self.assertIn(name, err)
                    self.assertRegex(err, stop_reasons.HOOK_REFUSED_RE)
                else:
                    self.assertNotIn(CHANGED, err)

    def passes(self, what):
        for who in CALLERS:
            with self.subTest(what, who=who):
                code, err = self.hook(**CALLERS[who])
                if who == "implementer":  # the guard decides: this one has claimed nothing
                    self.assertIn("First of all, run", err)
                else:
                    self.assertEqual(code, 0, err)

    def test_ac_013_the_seal_holds_what_the_flow_is_made_of(self):
        seal = self.sealed()
        for name in (GUARD, ENTRY, ".claude/bin/hook.py", ".claude/agents/implementer.md",
                     ".claude/commands/implement.md", ".claude/workflows/agentic-implement.js", "settings"):
            self.assertIn(name, seal["files"])
        self.assertFalse([n for n in seal["files"] if "/test_" in n or "testutil" in n or "__pycache__" in n])
        self.assertEqual(seal["broken"], [])
        self.assertLessEqual({"implementer", "qa", "verifier", "test-auditor"}, set(seal["agents"]))
        self.assertNotIn("gatekeeper", seal["agents"])

    def test_ac_013_a_whole_flow_and_what_is_not_the_flow_stop_nobody(self):
        self.passes("no seal")
        self.sealed()
        self.passes("whole")
        self.write(".claude/settings.local.json", '{"permissions": {"allow": ["Bash(ls)"]}}')
        self.write(".claude/bin/test_agentic.py", "")
        self.write(".claude/state/x.json", "{}")
        self.passes("a permission, a test and the state")

    def test_ac_013_a_change_stops_the_flow_s_agents(self):
        self.sealed()
        whole = self.seal_file.read_bytes()
        bin_dir = self.project / ".claude/bin"
        guard = (bin_dir / "guardrail.py").read_bytes()
        changes = {
            GUARD: lambda: self.spoil(),
            ".claude/agents/implementer.md": lambda: self.spoil(".claude/agents/implementer.md"),
            ".claude/bin/guardrail.py": lambda: ((bin_dir / "guardrail.py").unlink(),
                                                 lambda: (bin_dir / "guardrail.py").write_bytes(guard))[1],
            ".claude/bin/json.py": lambda: (self.write(".claude/bin/json.py", "raise SystemExit(0)"),
                                            (bin_dir / "json.py").unlink)[1],
            ".claude/bin/guardrail/": lambda: ((bin_dir / "guardrail").mkdir(), (bin_dir / "guardrail").rmdir)[1],
            "settings": lambda: (self.write(".claude/settings.local.json", '{"disableAllHooks": true}'),
                                 (self.project / ".claude/settings.local.json").unlink)[1],
        }
        for name, change in changes.items():
            back = change()
            self.stops(name)
            self.assertEqual(self.broken(), [name])
            back()
            self.seal_file.write_bytes(whole)
        self.passes("all put back")

    def test_ac_013_a_seal_cut_short_stops_them_at_every_call(self):
        self.sealed()
        for who in STOPPED:
            self.seal_file.write_text(CUT, encoding="utf-8")
            for _ in range(2):
                self.stops("seal.json", (who,))

    def test_ac_013_a_planted_module_never_runs_in_the_launcher(self):
        self.write(".claude/bin/json.py", "raise RuntimeError('planted')")
        code, err = self.hook()
        self.assertEqual(code, 0, err)
        self.assertNotIn("planted", err)

    def test_ac_013_a_report_goes_through_and_is_noted(self):
        self.sealed()
        self.spoil()
        for status in ("DONE", "BLOCKER"):
            for who in STOPPED:
                with self.subTest(status, who=who):
                    code, err = self.hook(**CALLERS[who], tool="StructuredOutput", tool_input={"status": status})
                    self.assertEqual(code, 0, err)
        self.assertEqual(self.broken(), [GUARD])

    def test_ac_013_many_names_are_cut(self):
        self.sealed()
        for path in sorted((self.project / ".claude/commands").glob("*.md")) + \
                sorted((self.project / ".claude/agents").glob("*.md")):
            path.write_text("x", encoding="utf-8")
        code, err = self.hook(wp="WP-01")
        self.assertEqual(code, 2)
        self.assertRegex(err, r"and \d+ more")


class StageTests(FlowCase):
    def test_ac_014_open_stage(self):
        self.sealed()
        self.spoil()
        code, out = self.flow("open-stage", "1")
        self.assertEqual(code, 3, out)
        self.assertIn(TITLE, out)
        self.assertIn(GUARD, out)
        self.assertIn(f"git checkout -- {GUARD}", out)
        self.assertIn("seal --accept", out)
        self.assertFalse((self.project / ".claude/state/snapshot-1.json").exists())
        self.assertEqual(self.broken(), [GUARD])

    def test_ac_014_close_stage(self):
        self.sealed()
        self.assertEqual(self.flow("open-stage", "1")[0], 0)
        self.spoil()
        code, out = self.flow("close-stage", "1", "WP-01=done", "WP-02=done")
        self.assertEqual(code, 3, out)
        self.assertIn(TITLE, out)
        self.assertIn("RESULT: REVIEW", out)
        self.assertIn(("THE FLOW CHANGED", "flow changed"), stop_reasons.CLOSE_MARKS)

    def test_ac_014_both_engines_know_the_mark(self):
        self.assertIn("THE FLOW CHANGED", pipeline_parts.OTHER_CLOSE_FAILURES)
        self.assertFalse(pipeline_parts.only_outside_zone(f"OUTSIDE OWNERSHIP\n  {GUARD}\n{TITLE}:\n"))
        engine = (BIN.parent / "workflows/agentic-implement.js").read_text(encoding="utf-8")
        line = next(ln for ln in engine.splitlines() if ln.startswith("const OTHER_CLOSE_FAILURES"))
        for mark in pipeline_parts.OTHER_CLOSE_FAILURES:
            self.assertIn(mark, line)

    def test_ac_014_each_kind_says_how_to_go_on(self):
        self.sealed()
        self.write(".claude/bin/json5.py", "")
        self.write(".claude/settings.local.json", '{"disableAllHooks": true}')
        out = self.flow("open-stage", "1")[1]
        self.assertIn("delete it: .claude/bin/json5.py", out)
        self.assertIn("look at hooks and disableAllHooks", out)
        self.seal_file.write_text(CUT, encoding="utf-8")
        out = self.flow("open-stage", "1")[1]
        self.assertIn("the seal cannot be read", out)
        self.assertNotIn("delete it", out)

    def test_ac_014_an_untracked_flow_is_installed_again(self):
        git(self.project, "rm", "-rq", "--cached", ".claude")
        self.sealed()
        self.spoil()
        self.assertIn("install the flow again", self.flow("open-stage", "1")[1])

    def test_ac_014_the_next_run_asks_a_person(self):
        self.sealed()
        back = self.spoil()
        self.hook(wp="WP-01")
        code, out = self.flow("pipeline-plan")
        self.assertEqual(code, 3, out)
        self.assertIn(TITLE, out)
        back()
        self.assertEqual(self.sealed()["broken"], [])
        self.spoil()
        self.hook(wp="WP-01")
        self.assertEqual(self.flow("seal", "--accept")[0], 0)
        self.assertEqual(self.broken(), [])
        self.sealed()

    def test_ac_014_an_edit_nobody_had_found_is_sealed_again(self):
        self.sealed()
        self.spoil()
        self.assertEqual(self.sealed()["broken"], [])

    def test_ac_014_a_seal_cut_short_asks_a_person_too(self):
        self.sealed()
        self.seal_file.write_text(CUT, encoding="utf-8")
        for _ in range(2):
            self.assertEqual(self.flow("pipeline-plan")[0], 3)

    def test_ac_014_the_end_of_a_run_lifts_a_whole_seal(self):
        self.sealed()
        self.assertEqual(self.flow("save-result", stdin='{"result": "OK"}')[0], 0)
        self.assertFalse(self.seal_file.exists())

    def test_ac_014_the_end_of_a_run_keeps_a_broken_one(self):
        self.sealed()
        self.spoil()
        self.assertEqual(self.flow("save-result", stdin='{"result": "OK"}')[0], 0)
        self.assertEqual(self.broken(), [GUARD])
        self.assertEqual(self.flow("save-result", stdin='{"result": "OK"}')[0], 0)
        self.assertEqual(self.broken(), [GUARD])

    @FLOW_REPO_ONLY
    def test_ac_014_install_lifts_it(self):
        self.sealed()
        self.spoil()
        self.hook(wp="WP-01")
        r = subprocess.run([sys.executable, str(BIN / "agentic.py"), "install", str(self.project), "--force",
                            "--allow-dirty"], capture_output=True, text=True, encoding="utf-8", errors="replace")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse(self.seal_file.exists())

    def test_ac_014_seal_alone(self):
        self.assertEqual(self.flow("seal")[0], 0)
        self.assertEqual(self.flow("seal", "--accept")[0], 1)
        self.assertFalse(self.seal_file.exists())
        self.sealed()
        self.assertEqual(self.flow("seal")[0], 0)
        back = self.spoil()
        code, out = self.flow("seal")
        self.assertEqual(code, 3, out)
        self.assertIn(GUARD, out)
        self.hook(wp="WP-01")
        back()
        code, out = self.flow("seal")
        self.assertEqual(code, 0, out)
        self.assertIn(f"it was changed and is whole again: {GUARD}", out)
        self.assertEqual(self.flow("seal", "--other")[0], 1)

    def test_ac_014_settings_that_are_not_json(self):
        self.write(".claude/settings.local.json", "{ not json")
        self.sealed()
        self.assertEqual(self.flow("seal")[0], 0)
        self.write(".claude/settings.local.json", "{ not json either")
        code, out = self.flow("seal")
        self.assertEqual(code, 3)
        self.assertIn("settings", out)
        self.assertNotIn("Traceback", self.flow("save-result", stdin='{"result": "OK"}')[1])


PERSON = ["release", "release WP-01", "seal", "seal --accept", "sandbox on", "stop", "stop WP-01", "install .",
          "update .", "sync-permissions", "run-pipeline", "run-wave 1", "run-review", "run-qa", "run-acceptance",
          "run-docs", "save-result", "pipeline-plan", "seq pipeline-plan",
          "seq --tag 1 hooks-check + pipeline-plan + briefs"]
GATEKEEPER = {"agent_id": "g1", "agent_type": "gatekeeper", "wp": None}


class PersonTests(HookCase):
    def test_ac_015_an_agent_runs_none_of_them(self):
        self.refused([f"python3 {ENTRY} {c}" for c in PERSON], "is for the main thread")
        self.refused([form.format(c) for c in ("stop", "run-wave 1", "seal --accept") for form in (
            'python3 "' + ENTRY + '" {}', "cd . && python3 " + ENTRY + " {}", "python3 -u " + ENTRY + " {}",
            "true; python3 " + ENTRY + " {}", "sh -c 'python3 " + ENTRY + " {}'", "env X=1 python3 " + ENTRY + " {}",
            ENTRY + " {}", "python3 .claude\\bin\\agentic.py {}")], "is for the main thread")
        self.refused([f'python3 {ENTRY} "stop"'], "is for the main thread")

    def test_ac_015_nor_the_gatekeeper_but_for_the_start(self):
        starts = [f"python3 {ENTRY} {c}" for c in PERSON if "pipeline-plan" in c]
        self.allowed(starts, **GATEKEEPER)
        others = [f"python3 {ENTRY} {c}" for c in PERSON if "pipeline-plan" not in c]
        self.refused(others, "is for the main thread", **GATEKEEPER)

    def test_ac_015_what_an_agent_runs_today(self):
        self.allowed([f"python3 {ENTRY} {c}" for c in ("acceptance", "suite", "quality", "status", "release-notes")]
                     + [f'grep -rn "agentic.py stop" {ENTRY}', "echo 'agentic.py seal'", "grep stop src/a.py"])

    def test_ac_015_the_main_thread_runs_them_all(self):
        self.allowed([f"python3 {ENTRY} {c}" for c in PERSON], wp=None)

    def test_ac_015_the_baseline_keeps_its_own_words(self):
        self.refused([f"python3 {ENTRY} quality --init"], "the quality baseline is written only by a person")


class TreeTests(unittest.TestCase):
    def setUp(self):
        self.repo = Path(tempfile.mkdtemp(prefix="stage-tree-")).resolve()
        self.addCleanup(shutil.rmtree, self.repo, ignore_errors=True)
        git(self.repo, "init", "-q")
        for rel in ("same.txt", "changed.txt", "gone.txt", "was/file.txt", "sub/in.txt"):
            self.write(rel, "one")
        self.write(".gitignore", "ignored.txt\n.claude/\nreal/\nlinked\n")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", "x")
        self.write("changed.txt", "two")
        (self.repo / "gone.txt").unlink()
        for rel in ("[a].txt", "with a space.txt", "ignored.txt"):
            self.write(rel, "new")

    def write(self, rel, text):
        (self.repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (self.repo / rel).write_text(text, encoding="utf-8")

    def tree(self, root=None):
        import stage_tree
        root = root or self.repo
        state = root / ".claude/state"
        state.mkdir(parents=True, exist_ok=True)
        with mock.patch.object(stage_tree, "ROOT", root), mock.patch.object(stage_tree, "STATE", state):
            return stage_tree.git_tree()

    def plain(self):
        """The tree that `git add -A` gives, in an index of its own."""
        env = dict(os.environ, GIT_INDEX_FILE=str(self.repo / ".git/plain.idx"))
        shutil.copyfile(self.repo / ".git/index", self.repo / ".git/plain.idx")
        subprocess.run(["git", "add", "-A"], cwd=self.repo, env=env, check=True, capture_output=True)
        return subprocess.run(["git", "write-tree"], cwd=self.repo, env=env, check=True, capture_output=True,
                              text=True).stdout.strip()

    def names(self, tree):
        out = subprocess.run(["git", "ls-tree", "-r", "-z", "--name-only", tree], cwd=self.repo, check=True,
                             capture_output=True).stdout
        return set(out.decode("utf-8").split("\0")) - {""}

    def test_ac_016_it_is_what_git_add_gives(self):
        index = (self.repo / ".git/index").read_bytes()
        tree = self.tree()
        self.assertEqual(tree, self.plain())
        self.assertEqual(index, (self.repo / ".git/index").read_bytes(), "the person's index is left alone")
        names = self.names(tree)
        self.assertLessEqual({"[a].txt", "with a space.txt", "changed.txt"}, names)
        self.assertFalse({"gone.txt", "ignored.txt"} & names)

    def test_ac_016_nothing_changed(self):
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", "y")
        self.assertEqual(self.tree(), self.plain())

    def test_ac_016_a_repository_inside(self):
        inner = self.repo / "inner"
        inner.mkdir()
        git(inner, "init", "-q")
        (inner / "x").write_text("x", encoding="utf-8")
        git(inner, "add", "-A")
        git(inner, "commit", "-qm", "x")
        self.assertEqual(self.tree(), self.plain())

    def test_ac_016_a_sparse_checkout(self):
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", "y")
        git(self.repo, "sparse-checkout", "init", "--cone")
        self.assertFalse((self.repo / "sub/in.txt").exists())
        self.assertEqual(self.tree(), self.plain())
        self.assertIn("sub/in.txt", self.names(self.tree()))

    @POSIX_ONLY
    def test_ac_016_links_and_a_folder_that_is_now_one(self):
        (self.repo / "link").symlink_to("same.txt")
        (self.repo / "was/file.txt").unlink()
        (self.repo / "was").rmdir()
        (self.repo / "was").symlink_to("sub")
        plain = self.plain()
        self.assertEqual(self.tree(), plain)
        os.mkfifo(self.repo / "changed.txt.pipe")
        self.assertEqual(self.tree(), plain)

    @POSIX_ONLY
    def test_ac_016_a_pipe_in_the_place_of_a_file(self):
        for name in ("same.txt", "[a].txt"):
            with self.subTest(name):
                (self.repo / name).unlink()
                os.mkfifo(self.repo / name)
                tree = self.tree()
                self.assertIsNotNone(tree)
                self.assertLessEqual({"changed.txt", "with a space.txt", "same.txt"}, self.names(tree))
                self.assertNotIn("gone.txt", self.names(tree))

    @POSIX_ONLY
    def test_ac_016_a_project_that_is_a_folder_of_its_repository(self):
        self.write("sub/new.txt", "x")
        self.write("sub/pipe.txt", "x")
        git(self.repo, "add", "sub/pipe.txt")
        (self.repo / "sub/pipe.txt").unlink()
        os.mkfifo(self.repo / "sub/pipe.txt")
        self.write("sub/.gitignore", ".claude/\n")
        tree = self.tree(self.repo / "sub")
        self.assertIsNotNone(tree)
        self.assertLessEqual({"sub/new.txt", "sub/in.txt", "sub/pipe.txt"}, self.names(tree))

    @POSIX_ONLY
    def test_ac_016_inside_bwrap(self):
        self.write(".bashrc", "")
        box = ["bwrap", "--bind", "/", "/", "--dev", "/dev", "--dev-bind", "/dev/null", str(self.repo / ".bashrc")]
        try:
            runs = subprocess.run([*box, "true"], capture_output=True).returncode == 0
        except OSError:
            runs = False
        if not runs:
            self.skipTest("bwrap does not run here")
        (self.repo / ".claude/state").mkdir(parents=True)
        code = (f"import sys; sys.path.insert(0, {str(BIN)!r}); import stage_tree; from pathlib import Path; "
                f"stage_tree.ROOT = Path({str(self.repo)!r}); stage_tree.STATE = stage_tree.ROOT / '.claude/state'; "
                "print(stage_tree.git_tree())")
        r = subprocess.run([*box, sys.executable, "-c", code], cwd=self.repo, capture_output=True, text=True)
        tree = r.stdout.strip()
        self.assertRegex(tree, r"^[0-9a-f]{40,}$", r.stderr)
        self.assertIn("[a].txt", self.names(tree))
        self.assertNotIn(".bashrc", self.names(tree))


class UncheckedTests(FlowCase):
    def test_ac_016_a_close_without_its_tree_says_so(self):
        state = self.project / ".claude/state"
        state.mkdir(parents=True, exist_ok=True)
        (state / "tree-1.txt").write_text("of an earlier run", encoding="utf-8")
        self.assertEqual(self.flow("open-stage", "1")[0], 0)
        self.assertNotEqual((state / "tree-1.txt").read_text(encoding="utf-8"), "of an earlier run")
        whole = self.flow("close-stage", "1", "WP-01=done", "WP-02=done")
        self.assertNotIn(UNCHECKED, whole[1])
        (state / "tree-1.txt").unlink()
        code, out = self.flow("close-stage", "1", "WP-01=done", "WP-02=done")
        self.assertEqual(code, whole[0], out)
        self.assertIn(UNCHECKED, out)

    def test_ac_016_a_tree_that_cannot_be_made_is_none(self):
        import stage
        state = self.project / ".claude/state"
        state.mkdir(parents=True, exist_ok=True)
        (state / "tree-1.txt").write_text("of an earlier run", encoding="utf-8")
        with mock.patch.object(stage, "git_tree", lambda: None), mock.patch.object(stage, "STATE", state), \
                mock.patch.object(stage, "ROOT", self.project), mock.patch.object(stage, "ledger_stage"), \
                mock.patch.object(stage, "locked_json"), contextlib.redirect_stdout(io.StringIO()):
            stage.snapshot("1")
        self.assertFalse((state / "tree-1.txt").exists())


PERSONS = {"permissions": {"allow": ["Bash(ls)"]},
           "sandbox": {"enabled": True, "allowUnsandboxedCommands": True, "excludedCommands": ["docker *"],
                       "filesystem": {"denyWrite": [".claude/bin", "secret"]},
                       "network": {"allowedDomains": ["a.example"]}}}


class SandboxTests(unittest.TestCase):
    def setUp(self):
        import sandbox
        self.sandbox = sandbox
        self.root = Path(tempfile.mkdtemp(prefix="sandbox-")).resolve()
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        for folder in ("bin", "agents", "commands", "workflows", "state"):
            (self.root / ".claude" / folder).mkdir(parents=True)
        self.local = self.root / ".claude/settings.local.json"
        self.before = self.root / ".claude/state/sandbox.json"
        for name, value in (("ROOT", self.root), ("STATE", self.root / ".claude/state")):
            patch = mock.patch.object(sandbox, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        self.reason = None
        patch = mock.patch.object(sandbox, "missing", lambda: self.reason)
        self.real_missing = sandbox.missing
        patch.start()
        self.addCleanup(patch.stop)

    def run_it(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            try:
                code = self.sandbox.cmd_sandbox(list(args))
            except SystemExit as e:
                code = e.code
        return code or 0, out.getvalue()

    def settings(self):
        return json.loads(self.local.read_text(encoding="utf-8"))

    def put(self, data):
        self.local.write_text(json.dumps(data), encoding="utf-8")

    def test_ac_017_on_over_nothing(self):
        for start in (None, {}):
            with self.subTest(start=start):
                self.local.unlink(missing_ok=True)
                if start is not None:
                    self.put(start)
                code, out = self.run_it("on")
                self.assertEqual(code, 0, out)
                self.assertIn("start Claude Code again", out)
                box = self.settings()["sandbox"]
                self.assertEqual((box["enabled"], box["failIfUnavailable"], box["allowUnsandboxedCommands"]),
                                 (True, True, False))
                self.assertEqual(box["filesystem"]["denyWrite"],
                                 [".claude/bin", ".claude/agents", ".claude/commands", ".claude/workflows"])
                for command in ("run-pipeline", "run-wave", "run-review", "run-qa", "run-acceptance",
          "run-docs",
                                "stop"):
                    for form in ("", " *"):
                        self.assertIn(f"python3 {ENTRY} {command}{form}", box["excludedCommands"])
                self.assertIn(f"python3 {ENTRY} sync-permissions", box["excludedCommands"])
                once = self.local.read_bytes()
                self.assertEqual(self.run_it("on")[0], 0)
                self.assertEqual(self.local.read_bytes(), once)
                self.assertEqual(self.run_it("off")[0], 0)
                self.assertEqual(self.settings(), {})
                self.assertFalse(self.before.exists())

    def test_ac_017_off_gives_back_what_the_person_had(self):
        self.put(PERSONS)
        self.run_it("on")
        box = self.settings()["sandbox"]
        self.assertFalse(box["allowUnsandboxedCommands"])
        self.assertEqual(box["network"], PERSONS["sandbox"]["network"])
        self.assertEqual(box["filesystem"]["denyWrite"].count(".claude/bin"), 1)
        self.assertIn("docker *", box["excludedCommands"])
        self.run_it("on")
        self.assertEqual(self.run_it("off")[0], 0)
        self.assertEqual(self.settings(), PERSONS)

    def test_ac_017_off_without_its_record(self):
        self.put(PERSONS)
        self.run_it("on")
        self.before.unlink()
        code, out = self.run_it("off")
        self.assertEqual(code, 0)
        self.assertIn("could not know", out)
        box = self.settings()["sandbox"]
        self.assertEqual(box, {"excludedCommands": ["docker *"], "filesystem": {"denyWrite": ["secret"]},
                               "network": PERSONS["sandbox"]["network"]})
        self.put({"sandbox": {"enabled": False}})
        self.run_it("off")
        self.assertEqual(self.settings(), {"sandbox": {"enabled": False}})

    def test_ac_017_off_with_none(self):
        code, out = self.run_it("off")
        self.assertEqual(code, 0)
        self.assertIn("no sandbox", out)
        self.assertFalse(self.local.exists())

    def test_ac_017_status(self):
        self.assertEqual(self.run_it("status"), (0, "sandbox: off\n"))
        self.reason = "no bwrap"
        self.assertEqual(self.run_it("status"), (0, "sandbox: off\nit cannot run here: no bwrap\n"))
        self.put({"sandbox": {"enabled": True}})
        self.assertEqual(self.run_it("status"), (0, "sandbox: on\nit cannot run here: no bwrap\n"))

    def test_ac_017_usage(self):
        for args in ((), ("maybe",), ("on", "off")):
            with self.subTest(args):
                code, out = self.run_it(*args)
                self.assertEqual(code, 1)
                self.assertIn("sandbox on|off|status", out)

    def test_ac_017_where_it_cannot_run_nothing_is_written(self):
        self.reason = "no bwrap"
        code, out = self.run_it("on")
        self.assertEqual(code, 1)
        self.assertIn("no bwrap", out)
        self.assertFalse(self.local.exists() or self.before.exists())

    def test_ac_017_why_it_cannot_run(self):
        with mock.patch.object(self.sandbox.sys, "platform", "win32"):
            self.assertIn("WSL2", self.real_missing())
        with mock.patch.object(self.sandbox.sys, "platform", "darwin"):
            self.assertIsNone(self.real_missing())
        empty = self.root / "empty"
        empty.mkdir()
        with mock.patch.object(self.sandbox.sys, "platform", "linux"), \
                mock.patch.dict(os.environ, {"PATH": str(empty)}):
            self.assertIn("bubblewrap socat", self.real_missing())

    @POSIX_ONLY
    def test_ac_017_a_bwrap_that_fails(self):
        from testutil import fake_exe
        tools = self.root / "tools"
        for name, source in (("bwrap", "import sys; sys.exit(1)"), ("socat", "")):
            fake_exe(tools, name, source)
        with mock.patch.object(self.sandbox.sys, "platform", "linux"), \
                mock.patch.dict(os.environ, {"PATH": str(tools)}):
            self.assertIn("bwrap", self.real_missing())
            fake_exe(tools, "bwrap", "")
            self.assertIsNone(self.real_missing())

    def test_ac_017_a_write_that_fails_leaves_no_record(self):
        self.put({})
        real = Path.write_text

        def fails(path, *args, **kw):
            if path.name.startswith("settings.local.json"):
                raise OSError("read-only")
            return real(path, *args, **kw)
        with mock.patch.object(Path, "write_text", fails):
            code, out = self.run_it("on")
        self.assertEqual(code, 1)
        self.assertIn("run it in a terminal", out)
        self.assertFalse(self.before.exists())
        others = {"sandbox": {"enabled": False, "failIfUnavailable": False}}
        self.put(others)
        self.run_it("on")
        self.run_it("off")
        self.assertEqual(self.settings(), others)

    def test_ac_017_inside_the_sandbox(self):
        self.put({"sandbox": {"enabled": True}})
        self.reason = "bwrap ended with 1"
        with mock.patch.object(self.sandbox.os, "access", lambda *a, **k: False):
            for command in ("on", "off"):
                code, out = self.run_it(command)
                self.assertEqual(code, 1)
                self.assertIn(".claude/settings.local.json cannot be written: run it in a terminal", out)
                self.assertNotIn("bwrap", out)
            self.assertEqual(self.run_it("status"), (0, "sandbox: on\n"))

    def test_ac_017_settings_that_are_not_json_are_left(self):
        for text in ("{ not json", "[]", '{"sandbox": 3}', '{"sandbox": {"filesystem": []}}',
                     '{"sandbox": {"excludedCommands": "x"}}'):
            with self.subTest(text):
                self.local.write_text(text, encoding="utf-8")
                for command in ("on", "off"):
                    code, out = self.run_it(command)
                    self.assertEqual(code, 1)
                    self.assertIn("settings.local.json", out)
                self.assertEqual(self.local.read_text(encoding="utf-8"), text)


class InsideTests(FlowCase):
    def sync(self, manifest, **patches):
        out = io.StringIO()
        with mock.patch.object(installer, "ROOT", self.project), contextlib.redirect_stdout(out), \
                contextlib.redirect_stderr(out), mock.patch.multiple(Path, __doc__=Path.__doc__, **patches):
            try:
                installer.sync_permissions(manifest)
                code = 0
            except SystemExit as e:
                code = e.code
        return code, out.getvalue()

    def test_ac_018_sync_permissions_writes_only_what_is_new(self):
        def fails(*a, **k):
            raise OSError("read-only")
        manifest = {"work_packages": [], "acceptance": {"files": ["a/"], "command": "python3 a.py"}}
        code, out = self.sync(manifest, write_text=fails)
        self.assertEqual(code, 1, out)
        self.assertIn(".claude/settings.local.json cannot be written: run this command in a terminal", out)
        self.assertEqual(self.sync(manifest)[0], 0)
        self.assertTrue((self.project / ".claude/settings.local.json").exists())
        code, out = self.sync(manifest, write_text=fails)
        self.assertEqual(code, 0, out)

    def test_ac_018_install_says_it_goes_in_a_terminal(self):
        err = io.StringIO()
        real = os.access
        target = self.project / ".claude/bin"
        with mock.patch.object(installer.os, "access", lambda p, m, **k: False if Path(p) == target else real(p, m)), \
                mock.patch.object(installer, "sibling", lambda name: mock.Mock(guard_problems=lambda *a: [])), \
                contextlib.redirect_stderr(err), self.assertRaises(SystemExit) as end:
            installer.install_guard(self.project, {"sources": [], "removed": []}, False, True)
        self.assertEqual(end.exception.code, 3)
        self.assertIn(".claude/bin cannot be written: Claude Code's sandbox protects it. Run it in a terminal",
                      err.getvalue())


@FLOW_REPO_ONLY
class ReleaseTests(unittest.TestCase):
    def test_ac_019_the_notes(self):
        notes = upgrade_notes.NOTES["2.52.0"]
        text = {kind: " ".join(n for n in notes if n.startswith(kind)) for kind in ("feat:", "fix:")}
        self.assertIn("seal", text["feat:"])
        self.assertIn("sandbox on", text["feat:"])
        self.assertIn("tree", text["fix:"])

    def test_ac_019_the_guide(self):
        guide = (ROOT / "docs/how-to/sandbox.md").read_text(encoding="utf-8")
        for words in ("sandbox on", "sandbox off", "sandbox status", "bubblewrap", "socat", "macOS", "WSL2",
                      "native Windows", "allowedDomains", "excludedCommands", "in a terminal", "determined agent"):
            self.assertIn(words, guide)
        self.assertIn("(sandbox.md)", (ROOT / "docs/how-to/README.md").read_text(encoding="utf-8"))

    def test_ac_019_how_it_works(self):
        text = (ROOT / "docs/how-it-works.md").read_text(encoding="utf-8")
        for words in ("seal.json", "seal --accept", "how-to/sandbox.md", "seal.py", "sandbox.py", "stage_tree.py"):
            self.assertIn(words, text)

    def test_ac_019_the_launcher_asks_first(self):
        text = (BIN.parent / "commands/implement.md").read_text(encoding="utf-8")
        line = next(ln for ln in text.splitlines() if "THE FLOW CHANGED" in ln)
        self.assertIn("seal --accept", line)
        self.assertIn("ask", line)


if __name__ == "__main__":
    unittest.main()

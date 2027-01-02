"""Acceptance tests of design 0129, AC-017: `agentic.py sandbox` writes what it says, where it can, and gives back what
the person had.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_zzzn.py
Everything is in temporary folders; the real bwrap is never run.
"""
import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

BIN = Path(__file__).resolve().parent
sys.path.insert(0, str(BIN))
import compat  # noqa: E402

POSIX_ONLY = unittest.skipIf(compat.IS_WINDOWS, "a fake bwrap is a script with a shebang")
ENTRY = ".claude/bin/agentic.py"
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
                self.assertIs(box["autoAllowBashIfSandboxed"], False)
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

    def test_ac_017_a_record_lost_between_two_on(self):
        self.put({"sandbox": {"excludedCommands": ["docker *"]}})
        self.run_it("on")
        self.before.unlink()
        self.run_it("on")
        self.run_it("off")
        self.assertEqual(self.settings(), {"sandbox": {"excludedCommands": ["docker *"]}})

    def test_ac_017_a_write_cut_half_way_keeps_the_settings(self):
        self.put(PERSONS)
        real = Path.write_text

        def cut(path, text, *args, **kw):
            if path.name.startswith("settings.local.json"):
                real(path, text[:10], *args, **kw)
                raise OSError("no space left")
            return real(path, text, *args, **kw)
        with mock.patch.object(Path, "write_text", cut):
            self.assertEqual(self.run_it("on")[0], 1)
        self.assertEqual(self.settings(), PERSONS)
        self.assertFalse([p for p in self.root.rglob("settings.local.json*") if p != self.local])

    @POSIX_ONLY
    def test_ac_017_the_file_keeps_who_may_read_it(self):
        for mode in (0o600, 0o644):
            self.put(PERSONS)
            self.local.chmod(mode)
            self.run_it("on")
            self.assertEqual(self.local.stat().st_mode & 0o777, mode)
            self.run_it("off")
            self.assertEqual(self.local.stat().st_mode & 0o777, mode)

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


if __name__ == "__main__":
    unittest.main()

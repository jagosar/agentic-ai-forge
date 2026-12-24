"""Acceptance tests of design 0114 (issue 333): once the builder's wave is over, `agentic.py acceptance` builds a stale
output itself, one package at a time, and leaves no other file changed.
Docs: docs/architecture/0114-build-in-a-fix-wave.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_zzx.py
"""
import json
import os
import subprocess
import sys
import time
import unittest
from pathlib import Path

BIN = Path(__file__).resolve().parent
ROOT = BIN.parents[1]
sys.path.insert(0, str(BIN))
import compat  # noqa: E402
import core  # noqa: E402
import installer  # noqa: E402
import upgrade_notes  # noqa: E402
from test_agentic import MANIFEST, PY, SCRIPT  # noqa: E402
from test_faster_runs import Case  # noqa: E402

FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
# What the build does besides its bundle is a word of .claude/state/mode.txt: keep, gen, fail, late, slow, hang,
# same or none.
BUILD = '''import pathlib, sys, time
state = pathlib.Path(".claude/state")
mode = (state / "mode.txt").read_text().split() if (state / "mode.txt").exists() else []
with (state / "build.txt").open("a") as fh:
    fh.write("build\\n")
text = "".join(p.read_text() for p in sorted(pathlib.Path("src").rglob("*.py")))
if "slow" in mode:
    time.sleep(0.6)
if "hang" in mode:
    pathlib.Path("gen/api.py").write_text("half")
    time.sleep(60)
if "late" in mode:
    time.sleep(0.05)
    pathlib.Path("src/a.py").write_text("late = 1\\n")
    time.sleep(0.05)
if "same" in mode:
    time.sleep(0.05)
    pathlib.Path("src/a.py").write_text(pathlib.Path("src/a.py").read_text())
if "gen" in mode:
    pathlib.Path("gen/api.py").write_text("# api of " + repr(text))
    pathlib.Path("gen/new.py").write_text("new")
    pathlib.Path("gen/old.py").unlink(missing_ok=True)
out = pathlib.Path("out/app.js")
out.parent.mkdir(exist_ok=True)
if "none" in mode:
    out.unlink(missing_ok=True)
elif "keep" not in mode or not out.exists():
    out.write_text(text)
print("the build ran")
sys.exit("fail" in mode)
'''
# Each run writes down the bundle it read; "swap" is another package's build that ends under a red run, "red" a
# plain failure, "own" a pass of a command that writes the bundle itself.
ACC = '''import json, pathlib, sys, time
state = pathlib.Path(".claude/state")
mode = (state / "acc-mode.txt").read_text().split() if (state / "acc-mode.txt").exists() else []
out = pathlib.Path("out/app.js")
with (state / "acc.txt").open("a") as fh:
    fh.write(repr(out.read_text() if out.exists() else None) + "\\n")
if "swap" in mode:
    (state / "acc-mode.txt").write_text("")
    data = json.loads((state / "build.json").read_text())
    data["last"] = {"ok": True, "started": time.time() - 0.01, "ended": time.time()}
    (state / "build.json").write_text(json.dumps(data))
    out.write_text(out.read_text() + "#")
if "own" in mode:
    out.write_text("own")
red = bool({"swap", "red"} & set(mode)) and "green" not in mode
if red:
    print("FAILED acceptance/test_new.py::test_ac_001_x - src/a.py broke")
sys.exit(red)
'''
FRESH = {"AGENTIC_NO_CACHE": "1"}
OUTPUTS = {"outputs": ["out/"], "sources": ["src/", "gen/"], "by": "WP-03"}


def manifest(build=None, **verify):
    packages = json.loads(json.dumps(MANIFEST["work_packages"]))
    packages[2]["files"].append("gen/")
    acceptance = {"files": ["acceptance/"], "command": f"{PY} acc.py", "files_command": f"{PY} acc.py {{files}}"}
    if build is not False:
        acceptance["build"] = build or OUTPUTS
    return dict(MANIFEST, work_packages=packages, acceptance=acceptance, verify=verify or {"build": f"{PY} build.py"})


class BuildCase(Case):
    manifest = manifest()
    ignored = "out/\n"

    def setUp(self):
        super().setUp()
        self.repo.write(".gitignore", self.ignored)
        self.repo.write("build.py", BUILD)
        self.repo.write("acc.py", ACC)
        for path in ("src/a.py", "src/b/x.py", "src/c.py", "gen/api.py", "gen/old.py"):
            self.repo.write(path, f"# {path}\n")
            os.utime(self.repo.dir / path, (1000, 1000))
        self.repo.write("out/app.js", "old bundle")
        os.utime(self.repo.dir / "out/app.js", (2000, 2000))

    def mode(self, word, name="mode"):
        self.repo.write(f".claude/state/{name}.txt", word)

    def wave(self, number, *ids, touch="src/c.py"):
        self.assertEqual(self.repo.run("open-stage", number).returncode, 0)
        self.repo.as_agent(ids[0])
        if touch:
            self.repo.write(touch, "# by the wave\n")
            os.utime(self.repo.dir / touch, (1500, 1500))
        r = self.repo.run("close-stage", number, *[f"{i}=done" for i in ids])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def fix_wave(self, text="fixed = 1\n"):
        """The builder's wave closed, and a fix wave of wave 1 open in which WP-01 changed its source."""
        self.wave("2", "WP-03")
        self.assertEqual(self.repo.run("open-stage", "1").returncode, 0)
        self.repo.as_agent("WP-01")
        self.repo.write("src/a.py", text)

    def acceptance(self, code, **env):
        r = self.repo.run("acceptance", env=env or FRESH)
        self.assertEqual(r.returncode, code, r.stdout + r.stderr)
        return r.stdout

    def builds(self):
        return len(self.calls("build"))

    def record(self):
        return json.loads((self.repo.dir / ".claude/state/build.json").read_text(encoding="utf-8"))


class FixWaveTests(BuildCase):
    def test_ac_013_the_output_is_built_and_the_tests_read_it(self):
        self.fix_wave()
        out = self.acceptance(0)
        self.assertNotIn("STALE BUILD", out)
        self.assertLess(out.index("build.py"), out.index("acc.py"), out)
        self.assertIn("fixed = 1", self.calls("acc")[-1])
        self.acceptance(0)
        self.assertEqual((self.builds(), len(self.calls("acc"))), (1, 2))

    def test_ac_013_an_unchanged_output_that_keeps_its_time_is_current(self):
        self.fix_wave()
        self.mode("keep")
        self.acceptance(0)
        self.acceptance(0)
        self.assertEqual(self.builds(), 1)

    def test_ac_013_a_change_after_the_build_builds_again(self):
        self.fix_wave()
        self.acceptance(0)
        time.sleep(0.05)
        self.repo.write("src/a.py", "fixed = 2\n")
        self.acceptance(0)
        self.assertEqual(self.builds(), 2)
        self.assertIn("fixed = 2", self.calls("acc")[-1])

    def test_ac_013_nothing_is_built_before_the_builders_wave_closes(self):
        self.assertEqual(self.repo.run("open-stage", "1").returncode, 0)
        self.repo.write("src/a.py", "x = 1\n")
        self.assertIn("STALE BUILD: src/a.py is newer", self.acceptance(3))
        self.assertEqual(self.builds(), 0)

    def test_ac_013_another_plan_waits_for_its_own_builder(self):
        self.fix_wave()
        arch = self.repo.dir / "architecture.md"
        arch.write_text(arch.read_text(encoding="utf-8").replace("# A\n", "# B\n", 1), encoding="utf-8")
        self.assertIn("STALE BUILD", self.acceptance(3))
        self.assertEqual(self.builds(), 0)

    def test_ac_013_a_relaunch_from_the_builders_wave_or_before_waits_again(self):
        self.fix_wave()
        for first, over in (("1", None), ("2", None), ("3", "# A")):
            with self.subTest(first=first):
                self.repo.write(".claude/state/build.json", json.dumps(dict(self.record(), over="# A")))
                self.py("import command_log\ncommand_log.reset()")
                self.py(f"import stage\nstage.note_owners({first!r})")
                self.assertEqual(self.record()["over"], over)
                self.repo.write(".claude/state/build.json", json.dumps(dict(self.record(), over="# A")))
                self.py("import stage\nstage.note_owners('1')")  # its fix wave
                self.assertEqual(self.record()["over"], "# A")

    def test_ac_013_a_relaunch_from_the_verification_builds_in_its_fix_wave(self):
        self.wave("2", "WP-03")
        self.py("import command_log\ncommand_log.reset()")
        self.repo.run("verify")
        self.repo.run("open-stage", "1")
        self.repo.as_agent("WP-01")
        time.sleep(0.05)
        self.repo.write("src/a.py", "fixed = 1\n")
        ran = self.builds()
        self.acceptance(0)
        self.assertEqual(self.builds(), ran + 1)

    def test_ac_013_a_new_wave_0_waits_again(self):
        self.fix_wave()
        self.mode("red", "acc-mode")
        self.assertEqual(self.repo.run("open-stage", "acceptance").returncode, 0)
        self.repo.as_agent("AT")
        self.repo.write("acceptance/test_new.py")
        r = self.repo.run("close-stage", "acceptance", "AT=done", "--expect", "red")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("STALE BUILD", self.acceptance(3))
        self.assertEqual(self.builds(), 0)


class NotDeclaredTests(BuildCase):
    """The same fix wave, with a manifest or an output the flow does not build."""

    def refused(self):
        self.fix_wave()
        self.assertIn("STALE BUILD: src/a.py is newer", self.acceptance(3))
        self.assertEqual(self.builds(), 0)


class NoBuilderTests(NotDeclaredTests):
    manifest = manifest({k: v for k, v in OUTPUTS.items() if k != "by"})

    def test_ac_013_without_by_it_does_not_build(self):
        self.refused()


class NoCommandTests(NotDeclaredTests):
    manifest = manifest(None, tests=f"{PY} acc.py")

    def test_ac_013_without_a_build_command_it_does_not_build(self):
        self.refused()


class SeenOutputTests(NotDeclaredTests):
    ignored = "nothing/\n"

    def test_ac_013_an_output_git_sees_is_not_built(self):
        self.refused()


class PutBackTests(BuildCase):
    FILES = ("gen/api.py", "gen/old.py", "gen/new.py", "src/c.py")

    def setUp(self):
        super().setUp()
        os.chmod(self.repo.dir / "gen/old.py", 0o755)

    def look(self):
        paths = {f: self.repo.dir / f for f in self.FILES}
        return {f: (p.read_bytes(), p.stat().st_mtime_ns, p.stat().st_mode) if p.exists() else None
                for f, p in paths.items()}

    def test_ac_014_the_builders_files_are_as_they_were(self):
        for word, code in (("gen", 0), ("gen fail", 3)):
            with self.subTest(mode=word):
                self.fix_wave(f"{word!r}\n")
                before = self.look()
                self.mode(word)
                self.acceptance(code)
                self.assertEqual(self.look(), before)
                r = self.repo.run("close-stage", "1", "WP-01=done", "WP-02=done")
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.builds(), 2)

    def test_ac_014_a_build_out_of_time_leaves_them_too(self):
        self.fix_wave()
        before = self.look()
        self.repo.write(".claude/agentic.json", json.dumps({"command_timeout_s": 2}))
        self.mode("hang")
        self.assertIn("exit 124", self.acceptance(3))
        self.assertEqual(self.look(), before)

    def test_ac_014_a_stage_without_the_builder_after_its_wave(self):
        self.wave("2", "WP-03")
        self.assertEqual(self.repo.run("open-stage", "2").returncode, 0)  # its fix wave
        self.repo.as_agent("WP-03")
        self.repo.write("src/c.py", "mine = 1\n")
        self.assertEqual(self.repo.run("close-stage", "2", "WP-03=done", "--fix").returncode, 0)
        self.assertEqual(self.repo.run("open-stage", "acceptance").returncode, 0)  # the repair of its tests
        self.repo.as_agent("AT")
        self.repo.write("acceptance/test_new.py")
        self.mode("gen")
        self.acceptance(0)
        self.assertEqual(self.builds(), 1)
        r = self.repo.run("close-stage", "acceptance", "AT=done")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_ac_014_what_a_stopped_build_left_is_put_back_by_the_next(self):
        self.fix_wave()
        before = self.look()
        self.mode("gen")
        code = ("import build_output as b, core, os\nfrom unittest import mock\nm = core.load_manifest()\n"
                "with mock.patch.object(type(b.ROOT), 'unlink', side_effect=PermissionError):\n    r = b.build(m, 60)\n"
                "print(r['code'], r['tail'][-1])")
        self.assertIn("1 the files of the package that builds the output could not be put back", self.py(code).stdout)
        after = self.look()
        self.assertEqual((after["gen/api.py"], after["gen/old.py"]), (before["gen/api.py"], before["gen/old.py"]),
                         "one file that cannot go does not stop the others")
        self.assertIsNotNone(after["gen/new.py"])
        self.acceptance(0)
        self.assertEqual(self.look(), before)

    def test_ac_014_what_a_person_wrote_since_is_theirs(self):
        self.fix_wave()
        self.mode("gen")
        stopped = ("import build_output as b, core\nfrom unittest import mock\n"
                   "with mock.patch.object(b, '_restore', side_effect=PermissionError):\n"
                   "    b.build(core.load_manifest(), 60)")
        self.py(stopped)
        self.repo.write("gen/api.py", "a person's repair")
        self.mode("")
        self.acceptance(0)
        self.assertEqual((self.repo.dir / "gen/api.py").read_text(encoding="utf-8"), "a person's repair")
        self.assertTrue((self.repo.dir / "gen/old.py").exists(), "nobody touched this one: it is put back")
        self.assertFalse((self.repo.dir / "gen/new.py").exists())

    def test_ac_014_another_packages_file_written_again_alike_is_no_change(self):
        self.fix_wave()
        self.mode("same")
        self.acceptance(0)
        self.acceptance(0)
        self.assertEqual(self.builds(), 1)

    def test_ac_014_a_builder_that_started_meanwhile_keeps_its_work(self):
        self.fix_wave()
        code = ("import build_output as b, core, pathlib\nm = core.load_manifest()\nbefore = b._builders_files(m)\n"
                "b.stage_opened(m, '2', ['WP-03'])\n"
                "pathlib.Path('src/c.py').write_text('mine')\nb._put_back(m, before)\n"
                "print(sorted(before), pathlib.Path('src/c.py').read_text())")
        self.assertEqual(self.py(code).stdout.strip(), "['gen/api.py', 'gen/old.py', 'src/c.py'] mine")

    def test_ac_014_every_way_to_open_a_stage_says_who_may_write(self):
        self.fix_wave()
        self.assertEqual(self.record()["open"], ["WP-01", "WP-02"])
        self.py("import stage\nstage.snapshot('2')")  # what run-wave calls
        self.assertEqual(self.record()["open"], ["WP-03"])

    def test_ac_014_a_record_that_cannot_be_written_goes(self):
        self.fix_wave()
        code = ("import build_output as b, core\nfrom unittest import mock\nm = core.load_manifest()\n"
                "with mock.patch.object(b, 'locked_json', side_effect=OSError):\n"
                "    b.stage_opened(m, '2', ['WP-03'])\n"
                "print(b.RECORD.exists())")
        self.assertEqual(self.py(code).stdout.strip(), "False")

    def test_ac_014_the_builders_own_fix_wave_keeps_them(self):
        self.wave("2", "WP-03")
        self.assertEqual(self.repo.run("open-stage", "2").returncode, 0)
        self.repo.as_agent("WP-03")
        self.repo.write("src/c.py", "mine = 1\n")
        self.mode("gen")
        self.acceptance(0)
        self.assertIn("mine = 1", (self.repo.dir / "gen/api.py").read_text(encoding="utf-8"))
        self.assertFalse((self.repo.dir / "gen/old.py").exists())
        self.acceptance(0)
        self.assertEqual(self.builds(), 1, "the files the build wrote do not make it stale")

    def test_ac_014_a_file_of_another_package_written_meanwhile_stays(self):
        self.fix_wave()
        self.mode("late")
        self.acceptance(0)
        self.assertEqual((self.repo.dir / "src/a.py").read_text(encoding="utf-8"), "late = 1\n")
        self.mode("")
        self.acceptance(0)
        self.assertEqual(self.builds(), 2, "written while it was built: stale for the next caller")
        self.assertIn("late = 1", self.calls("acc")[-1])


class BadBuildTests(BuildCase):
    def test_ac_015_a_failed_build_is_never_read(self):
        self.fix_wave()
        self.mode("fail")
        for n in (1, 2):
            out = self.acceptance(3)
            self.assertIn("the build ran", out)
            self.assertIn("STALE BUILD: the last build of out/ by the flow did not end well", out)
            self.assertEqual((self.builds(), self.calls("acc")), (n, []))
        self.mode("")
        self.acceptance(0)

    def test_ac_015_a_killed_build_is_built_again(self):
        self.fix_wave()
        self.acceptance(0)
        path = self.repo.dir / ".claude/state/build.json"
        data = self.record()
        path.write_text(json.dumps(dict(data, last=dict(data["last"], ok=False, ended=None))), encoding="utf-8")
        self.acceptance(0)
        self.assertEqual((self.builds(), self.record()["last"]["ok"]), (2, True))

    def test_ac_015_a_deleted_output_is_built_again(self):
        self.fix_wave()
        self.acceptance(0)
        (self.repo.dir / "out/app.js").unlink()
        self.acceptance(0)
        self.assertEqual(self.builds(), 2)

    def test_ac_015_a_build_that_leaves_no_output_failed(self):
        self.fix_wave()
        self.mode("none")
        out = self.acceptance(3)
        self.assertIn("the build passed and left no output in out/", out)
        self.assertIn("STALE BUILD: no build output in out/", out)
        self.assertEqual(self.calls("acc"), [])
        self.repo.write("out/.gitkeep", "")
        os.utime(self.repo.dir / "out/.gitkeep", (500, 500))
        self.assertIn("the build passed and left no output in out/", self.acceptance(3))

    def test_ac_015_a_folder_that_vanishes_is_no_crash(self):
        code = ("import pathlib, stage\nfrom unittest import mock\n"
                "with mock.patch.object(type(stage.ROOT), 'rglob', side_effect=FileNotFoundError):\n"
                "    print(stage.newest_file(['out/']))")
        self.assertEqual(self.py(code).stdout.strip(), "None")

    def test_ac_015_someone_elses_later_build_counts(self):
        self.fix_wave()
        self.mode("fail")
        self.acceptance(3)
        later = time.time() + 5
        os.utime(self.repo.dir / "out/app.js", (later, later))
        self.acceptance(0)
        self.assertEqual(self.builds(), 1)

    def test_ac_015_a_broken_record_is_no_record(self):
        self.fix_wave()
        self.repo.write(".claude/state/build.json", "[1]")
        self.assertIn("STALE BUILD: src/a.py is newer", self.acceptance(3))


class TogetherTests(BuildCase):
    def test_ac_016_two_callers_build_once(self):
        self.fix_wave()
        self.mode("slow")
        both = [subprocess.Popen([sys.executable, str(SCRIPT), "acceptance"], cwd=self.repo.dir, env=self.repo.env,
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) for _ in range(2)]
        said = [p.communicate(timeout=60)[0] for p in both]
        self.assertEqual([p.returncode for p in both], [0, 0], said)
        self.assertEqual(self.builds(), 1)
        self.assertTrue(all("fixed = 1" in x for x in self.calls("acc")), self.calls("acc"))

    def test_ac_016_a_red_under_another_build_is_run_again_once(self):
        self.fix_wave()
        self.acceptance(0)
        ran = len(self.calls("acc"))
        self.mode("swap", "acc-mode")
        self.acceptance(0)
        self.assertEqual(len(self.calls("acc")), ran + 2)
        self.mode("red", "acc-mode")
        self.acceptance(1)
        self.assertEqual(len(self.calls("acc")), ran + 3)

    def test_ac_016_the_second_run_is_not_another_red_under_a_build(self):
        self.fix_wave()
        code = ("import build_output as b, command_log, core\nfrom unittest import mock\nm = core.load_manifest()\n"
                "red = {'code': 1, 'rebuilt': True}\nreal = {'code': 0}\n"
                "with mock.patch.object(command_log, 'run_logged', return_value=red), \\\n"
                "     mock.patch.object(command_log, 'run_fresh', return_value=real), \\\n"
                "     mock.patch.object(b, '_build_if_stale', return_value=0):\n"
                "    print(b.judged_again(m, 'x', __import__('time').monotonic()) is real)")
        self.assertEqual(self.py(code).stdout.strip(), "True")

    def test_ac_016_the_gate_does_not_judge_it(self):
        self.fix_wave()
        self.acceptance(0)
        self.mode("swap", "acc-mode")
        self.assertEqual(self.report("WP-01").returncode, 0)
        self.mode("red", "acc-mode")
        self.assertEqual(self.report("WP-01").returncode, 2)

    def test_ac_016_a_build_that_ends_while_somebody_looks_ran(self):
        self.fix_wave()
        code = ("import build_output as b, contextlib, json\nfrom unittest import mock\n"
                "b._write(last={'ok': False, 'started': 1.0, 'ended': None})\n"
                "@contextlib.contextmanager\ndef turn(seconds):\n"
                "    b._write(last={'ok': True, 'started': 1.0, 'ended': 9e9})\n    yield True\n"
                "with mock.patch.object(b, 'turn', turn):\n    print(b.ran_since(5.0))")
        self.assertEqual(self.py(code).stdout.strip(), "True")

    def test_ac_016_a_killed_build_does_not_disable_the_gate(self):
        killed = {"last": {"ok": False, "started": 1.0, "ended": None}}
        self.repo.write(".claude/state/build.json", json.dumps(killed))  # of an earlier run: no wave closed yet
        later = time.time() + 5
        os.utime(self.repo.dir / "out/app.js", (later, later))
        self.assertEqual(self.repo.run("open-stage", "1").returncode, 0)
        self.repo.write("src/a.py", "x = 1\n")
        self.mode("red", "acc-mode")
        self.assertEqual(self.report("WP-01").returncode, 2)


class ReplayTests(BuildCase):
    ASK = ("import command_log, core\nm = core.load_manifest()\n"
           "r = command_log.run_logged(m, {key!r}, {cmd!r}, 'verify')\nprint(r['cached'], r['code'])")

    def ask(self, key="acceptance", cmd=f"{PY} acc.py"):
        r = self.py(self.ASK.format(key=key, cmd=cmd))
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.strip()

    def test_ac_017_a_pass_is_replayed_only_over_its_output(self):
        for key, cmd in (("acceptance", f"{PY} acc.py"), ("build", f"{PY} build.py")):
            with self.subTest(key=key):
                self.assertEqual([self.ask(key, cmd), self.ask(key, cmd)], ["False 0", "True 0"])
                self.repo.write("out/app.js", f"another, {key}")
                self.assertEqual(self.ask(key, cmd), "False 0")

    def test_ac_017_a_pass_read_while_the_flow_built_is_not_stored(self):
        self.repo.write(".claude/state/build.json", "{}")
        self.mode("swap green", "acc-mode")
        self.assertEqual([self.ask(), self.ask(), self.ask()], ["False 0", "False 0", "True 0"])

    def test_ac_017_a_command_that_writes_the_output_is_stored(self):
        self.mode("own", "acc-mode")
        self.assertEqual([self.ask(), self.ask()], ["False 0", "True 0"])


class ReplayAsTodayTests(BuildCase):
    manifest = manifest(False)
    ask, ASK = ReplayTests.ask, ReplayTests.ASK

    def test_ac_017_without_a_declared_build_nothing_changes(self):
        self.assertEqual(self.ask(), "False 0")
        self.repo.write("out/app.js", "another")
        self.assertEqual(self.ask(), "True 0", "the output is nobody's business")
        code = self.ASK.format(key="acceptance", cmd=f"{PY} acc.py")
        loaded = self.py(code + "\nimport sys\nprint('build_output' in sys.modules)")
        self.assertEqual(loaded.stdout.split()[-1], "False")


class GuardTests(BuildCase):
    def test_ac_013_the_guard_says_who_builds_it(self):
        self.fix_wave()
        r = self.bash(f"{PY} build.py", "WP-01")
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("`agentic.py acceptance` builds it", r.stderr)


class LaterWaveTests(BuildCase):
    manifest = manifest(dict(OUTPUTS, by="WP-01"))

    def test_ac_013_a_later_package_is_sent_to_the_command_not_to_the_build(self):
        self.wave("1", "WP-01", "WP-02", touch="src/a.py")
        self.assertEqual(self.repo.run("open-stage", "2").returncode, 0)
        self.repo.as_agent("WP-03")
        self.repo.write("src/c.py", "x = 1\n")
        r = self.report("WP-03")
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertNotIn("Run the build", r.stderr)
        self.assertIn("STALE BUILD", r.stderr)
        running = dict(self.record(), last={"ok": False, "started": 1.0, "ended": None})
        self.repo.write(".claude/state/build.json", json.dumps(running))
        with open(self.repo.dir / ".claude/state/build.lock", "a+", encoding="utf-8") as fh, \
                compat.locked_within(fh, 5) as mine:
            self.assertTrue(mine)
            self.assertEqual(self.report("WP-03").returncode, 0, "another package is building it")
        r = self.report("WP-03")
        self.assertEqual(r.returncode, 2)
        self.assertIn("did not end well", r.stderr)
        ends = ("import json, stage\nfrom unittest import mock\nsaid = iter(['STALE BUILD: x', None])\n"
                "with mock.patch.object(stage, 'stale_build', lambda m: next(said)), \\\n"
                "     mock.patch.object(stage, 'being_built', lambda: False), \\\n"
                "     mock.patch.object(stage.command_log, 'run_logged', return_value={'code': 0}):\n"
                "    print(stage.gate_check('WP-03', 'DONE'))")
        self.assertEqual(self.py(ends).stdout.strip(), "None", "it ended between the two looks")
        self.acceptance(0)
        self.assertEqual(self.report("WP-03").returncode, 0)


@FLOW_REPO_ONLY
class ReleaseTests(unittest.TestCase):
    def test_ac_018_the_notes_and_the_texts(self):
        notes = upgrade_notes.NOTES["2.46.1"]
        for issue in ("#336", "#349", "#333"):
            self.assertTrue(any(n.startswith("fix: ") and issue in n for n in notes), issue)
        self.assertFalse([n for n in notes if n.startswith("feat")])
        architect = (ROOT / ".claude/commands/architect.md").read_text(encoding="utf-8")
        self.assertNotIn("The flow never builds", architect)
        build = next(x for x in architect.splitlines() if x.startswith("- **`acceptance.build`"))
        gate = next(x for x in (ROOT / "docs/how-it-works.md").read_text(encoding="utf-8").splitlines()
                    if x.startswith("- **Stop gate:**"))
        for text in (build, gate):
            self.assertIn("once the builder's wave has closed", text)
        self.assertIn("build_output", installer.INSTALL_BIN.split())


if __name__ == "__main__":
    unittest.main()

"""Acceptance tests of design 0120 (issue 370): a wave that breaks what an earlier one left working is told before the
next one opens, and its owners fix it there. AC-013 to AC-016 of docs/architecture/0120-after-wave.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_zzzd.py
"""
import json
import shutil
import subprocess
import sys
import time
import unittest
from pathlib import Path

BIN = Path(__file__).resolve().parent
sys.path.insert(0, str(BIN))
import after_wave  # noqa: E402
import core  # noqa: E402
import installer  # noqa: E402
import launch  # noqa: E402
import run_history  # noqa: E402
import test_pipeline  # noqa: E402
import upgrade_notes  # noqa: E402
from test_agentic import MANIFEST, PY, Repo  # noqa: E402

ROOT = BIN.parents[1]
FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
FAILS = "the wave was not opened: after wave 1 these phases fail and nobody in the run could fix them: types"
SAY = ("import pathlib, sys, time\nname = sys.argv[1]\nlog = pathlib.Path('.agentic-tmp/ran.txt')\n"
       "log.parent.mkdir(exist_ok=True)\nlog.open('a').write(' '.join(sys.argv[1:]) + '\\n')\n"
       "p = pathlib.Path('.agentic-tmp', name + '.txt')\nt = p.read_text() if p.exists() else ''\nprint(t)\n"
       "sys.exit(int(t.split()[1]) if t.startswith('exit') else 1 if t else 0)\n")
GO = {
    "go.mod": "module example.com/m\n\ngo 1.21\n",
    "pages/pages.go": "package pages\n\nfunc Name() string { return \"p\" }\n",
    "pages/pages_test.go": "package pages\n\nimport (\n\t\"testing\"\n\n\t\"example.com/m/testutil\"\n)\n\n"
                           "func TestX(t *testing.T) { _ = testutil.H() }\n",
    "testutil/h.go": "package testutil\n\nimport \"example.com/m/nav\"\n\nfunc H() string { return nav.N() }\n",
    "nav/nav.go": "package nav\n\nfunc N() string { return \"n\" }\n"}
CYCLE = "package nav\n\nimport \"example.com/m/pages\"\n\nfunc N() string { return pages.Name() }\n"


def plan(packages, **more):
    """A manifest with one package for each (wave, files)."""
    body = json.loads(json.dumps(MANIFEST))
    body["work_packages"] = [{"id": f"WP-0{n}", "wave": wave, "depends_on": [], "files": files, "acs": [f"AC-00{n}"]}
                             for n, (wave, files) in enumerate(packages, 1)]
    return {**body, **more}


THREE = ((1, ["src/a.py", "tests/test_a.py"]), (2, ["src/b/"]), (3, ["src/late.py", "tests/test_late.py"]))


class CheckTests(unittest.TestCase):
    def repo(self, packages=THREE, before=None, **more):
        """The baseline runs with what `before` makes each phase print."""
        verify = {name: f"{PY} say.py {name}" for name in ("build", "types", "lint")}
        repo = Repo(plan(packages, **{"verify": verify, **more}))
        self.addCleanup(repo.cleanup)
        repo.write("say.py", SAY)
        for rel in ("src/a.py", "src/late.py", "tests/test_a.py", "tests/test_late.py", "src/b/x.py"):
            repo.write(rel, "x = 1\n")
        self.says(repo, **(before or {}))
        self.assertEqual(repo.run("baseline").returncode, 0)
        (repo.dir / ".agentic-tmp/ran.txt").unlink()
        self.says(repo, **dict.fromkeys(before or {}, ""))
        return repo

    def says(self, repo, **texts):
        for name, text in texts.items():
            repo.write(f".agentic-tmp/{name}.txt", text)
        repo.write("src/b/tree.py", json.dumps(texts))  # another tree: no stored result is reused

    def check(self, repo, wave=2, **texts):
        self.says(repo, **texts)
        r = repo.run("after-wave", str(wave))
        said = json.loads(r.stdout)
        self.assertEqual(r.returncode, 0 if said["ok"] else 3, r.stderr)
        return said

    def test_ac_013_the_owner_of_an_earlier_wave_is_named(self):
        repo = self.repo()
        said = self.check(repo, types="src/a.py:3: error: broken")
        self.assertEqual((said["ok"], said["wave"], said["blocking"]), (False, 2, ["types"]))
        self.assertEqual(said["suspects"], {"WP-01": {"phases": ["types"], "files": ["src/a.py"], "acs": [],
                                                      "lines": ["types: src/a.py:3: error: broken"]}})
        kept = (repo.dir / ".claude/state/runs/after-wave.json").read_text(encoding="utf-8")
        self.assertEqual(json.loads(kept), said)

    def test_ac_013_what_does_not_block(self):
        repo = self.repo()
        for text in ("acceptance/test_x.py:1: error: no module b", "qa/test_y.py:1: error", "src/late.py:3: error: old",
                     "src/a.py:3: warning: unused", "something broke", "src/nobody.py:1: error"):
            with self.subTest(text=text):
                said = self.check(repo, types=text)
                self.assertEqual((said["ok"], said["suspects"]), (True, {}))
                self.assertEqual(said["noted"], [f"types: {text}"], "it is not called a pass")

    def test_ac_013_what_goes_with_a_diagnostic_that_does_not_count(self):
        repo = self.repo()
        for text in ('acceptance/test_x.py:5: error: bad argument\nsrc/a.py:3: note: "f" defined here',
                     "warning: unused variable\n  --> src/a.py:3:5",
                     "error[E1]: bad\n --> src/late.py:3:5\n ::: src/a.py:1:1",
                     "src/late.py(3,4): error TS1: x\n  src/a.py(1,1): declared here", "> cmd src/a.py",
                     "src/a.py\n  3:5  warning  long line  max-len", "src/a.py(3,4): warning CS0168: x",
                     "src/late.py:3:5 - error TS1: x\n\n3   x: 1\n\n  src/a.py:1:14", "src/a.py:3: note: here",
                     "src/late.py:1:1: error: x\nsrc/a.py:3:5:3:9: note: here", "src/a.py:3:5: [warning] x",
                     "src/a.py:3: DeprecationWarning: x",
                     "src/a.py(3,2): error TS2306: File 'src/late.py' is no module",
                     "src/late.py(3,4): error TS1: see src/a.py", "# src/a.py was read",
                     "error: x\nnote: y\n --> src/a.py:1:1"):
            with self.subTest(text=text):
                self.assertTrue(self.check(repo, types=text)["ok"])

    def test_ac_013_a_word_is_not_a_severity(self):
        repo = self.repo()
        for text in ("src/a.py:12:6: l.Warn undefined", "FAILED src/a.py::test_x - assert 'info' == 'warning'",
                     "error[E1]: bad\n --> src/a.py:3:5", "src/a.py\n  3:5  warning  x\n  4:1  error  y",
                     "src/a.py(3,4): error TS1: '{ warn: (m) => void; note: x }'", "ERROR src/a.py - SyntaxError: x",
                     "Errors:\n  src/late.py(3,4): error TS1: x\n  src/a.py(5,6): error TS2: y", "src/a.py",
                     " > src/a.py:3:5: error: x", "[ERROR] src/a.py:[3,4] x", "*** Error compiling 'src/a.py'...",
                     "error[E1]: x\n --> src/a.py:3:5\nnote: y\n --> src/b/x.py:1:4", "vet: ./src/a.py:3:1: x",
                     "src/late.py:1: error\nsrc/a.py:2: error", "src/a.py:3: declared and not used: x"):
            with self.subTest(text=text):
                self.assertEqual(list(self.check(repo, types=text)["suspects"]), ["WP-01"])

    def test_ac_013_code_nobody_uses_yet(self):
        repo, text = self.repo(), "error: function `load` is never used\n --> src/a.py:3:15"
        self.assertTrue(self.check(repo, lint=text)["ok"])
        row = "src/a.py\n  3:5  error  'x' is defined but never used  no-unused-vars"
        for text in (row, "src/a.py:3: unused function 'load' (60% confidence)", 'src/a.py:3:1: "x" is not accessed'):
            self.assertTrue(self.check(repo, lint=text)["ok"], text)
        self.assertFalse(self.check(repo, types=text)["ok"], "a compiler that refuses it does")
        for text in ("error: unused `Result` that must be used\n --> src/a.py:3:5",
                     "src/a.py:3:2: result of x not used"):
            self.assertFalse(self.check(repo, lint=text)["ok"], text)

    def test_ac_013_paths_of_other_shapes(self):
        repo = self.repo(packages=((1, ["app/", "warn/"]), (2, ["src/b/"])))
        page = "app/(auth)/[slug]/page.tsx"
        self.assertTrue(self.check(repo, wave=1, lint=f"{page}\n  3:5  warning  x  max-len")["ok"])
        for text in (f"{page}(3,4): error TS1: x", f"{page}\n  3:5  error  x", "warn/x.ts(3,4): error TS1: x"):
            self.assertEqual(list(self.check(repo, wave=1, lint=text)["suspects"]), ["WP-01"], text)

    def test_ac_013_what_the_usual_runners_print(self):
        mine = ["src/a.test.ts", "src/a.py", ".storybook/", "tests/test_a.py"]
        repo = self.repo(packages=((1, mine), (2, ["src/b/"])))
        root = repo.dir.resolve()
        for text in ("FAIL src/a.test.ts", " FAIL  |web| src/a.test.ts > x", "FAIL web src/a.test.ts",
                     "FAILED tests/test_a.py::test_x[/api/users] - assert", "FAIL .storybook/a.js",
                     f"*** Error compiling '{root}/src/a.py'...", f"{root}/src/a.py:3:5 - error: x", "at src/a.py",
                     "FAILED suite::x [src/a.py] boom", "Would reformat: src/a.py", "ERROR in ./src/a.test.ts:3:5",
                     "ERROR collecting tests/test_a.py", '\u2718 [ERROR] No matching export\n\n    src/a.py:3:5:',
                     f'ERROR: test_x (m.C)\nTraceback (most recent call last):\n'
                     f'  File "{root}/tests/test_a.py", line 5'):
            with self.subTest(text=text):
                self.assertEqual(list(self.check(repo, wave=1, types=text)["suspects"]), ["WP-01"])

    def test_ac_013_a_long_line_costs_nothing(self):
        started = time.monotonic()
        for line in ("a." * 50000, "x" * 100000, "a/" * 50000, " " * 100000, "FAILED " + "a." * 50000):
            after_wave._findings({"name": "types", "_scan": [line, line]})
        self.assertLess(time.monotonic() - started, 5)

    def test_ac_013_nothing_red_is_silent(self):
        repo = self.repo(before={"types": "no module yet"})
        self.assertEqual(self.check(repo, types="other words")["noted"], [f"types: {after_wave.PRE_EXISTING}"])
        self.assertEqual(self.check(self.repo(), types="exit 1")["noted"], ["types: exit 1"])
        repo = self.repo(scoped_tests=f"{PY} say.py tests {{files}}")
        self.assertEqual(self.check(repo, build="src/a.py:1: error")["unchecked"], ["tests"])

    def test_ac_015_the_opening_of_a_fix_is_told_apart(self):
        repo = self.repo()
        self.check(repo, wave=2, types="src/a.py:3: error")
        code = ("import sys; sys.path.insert(0, sys.argv[1]); import after_wave as a; "
                "print([a.is_fixing(n) for n in (1, 2, 3)])")
        env = dict(repo.env, PYTHONDONTWRITEBYTECODE="1")
        r = subprocess.run([sys.executable, "-c", code, str(BIN)], cwd=repo.dir, env=env,
                           capture_output=True, text=True)
        self.assertEqual(r.stdout.strip(), "[True, True, False]", r.stderr)

    def test_ac_013_the_same_line_blocks_once_its_wave_closed(self):
        self.assertFalse(self.check(self.repo(), wave=3, types="src/late.py:3: error")["ok"])

    def test_ac_013_a_command_that_did_not_run_is_said(self):
        said = self.check(self.repo(), types="exit 127 src/a.py: error")
        self.assertEqual((said["ok"], said["unchecked"], said["blocking"]), (True, ["types"], []))

    def test_ac_013_what_failed_before_the_run_is_not_new(self):
        old = "src/a.py:3: error: old"
        repo = self.repo(before={"types": old})
        self.assertTrue(self.check(repo, types=old)["ok"])
        said = self.check(repo, types=f"{old}\nsrc/b/x.py:9: error: new")
        self.assertEqual(list(said["suspects"]), ["WP-02"])

    def test_ac_013_no_phase_cuts_the_next(self):
        said = self.check(self.repo(), build="src/a.py:1: error", lint="src/b/x.py:2:1: E1 x")
        self.assertEqual((said["blocking"], sorted(said["suspects"])), (["build", "lint"], ["WP-01", "WP-02"]))

    @unittest.skipUnless(shutil.which("go"), "needs Go")
    def test_ac_013_the_reported_import_cycle(self):
        packages = ((1, ["pages/", "testutil/"]), (2, ["nav/"]), (3, ["src/late.py"]))
        repo = Repo(plan(packages, verify={"build": "go build ./...", "types": "go vet ./..."}))
        self.addCleanup(repo.cleanup)
        for rel, text in GO.items():
            repo.write(rel, text)
        self.assertEqual(repo.run("baseline").returncode, 0)
        repo.write("nav/nav.go", CYCLE)
        said = json.loads(repo.run("after-wave", "2").stdout)
        self.assertEqual((said["blocking"], sorted(said["suspects"])), (["types"], ["WP-01", "WP-02"]), said)

    def test_ac_013_usage(self):
        repo = self.repo()
        for args in ((), ("9",), ("x",), ("1", "2")):
            self.assertNotIn(repo.run("after-wave", *args).returncode, (0, 3), args)

    def ran(self, repo):
        return (repo.dir / ".agentic-tmp/ran.txt").read_text(encoding="utf-8").splitlines()

    def test_ac_014_the_tests_of_the_closed_waves(self):
        repo = self.repo(scoped_tests=f"{PY} say.py tests {{files}}")
        said = self.check(repo, wave=2, tests="FAILED tests/test_a.py::test_x")
        self.assertEqual(self.ran(repo), ["build", "types", "lint", "tests tests/test_a.py"])
        self.assertEqual((said["blocking"], list(said["suspects"])), (["tests"], ["WP-01"]))

    def test_ac_014_not_without_a_build_or_test_files(self):
        repo = self.repo(scoped_tests=f"{PY} say.py tests {{files}}")
        self.check(repo, wave=2, build="src/a.py:1: error")
        self.assertEqual(self.ran(repo), ["build", "types", "lint"])
        repo = self.repo(packages=((1, ["src/a.py"]), (2, ["src/b/"])), scoped_tests=f"{PY} say.py tests {{files}}")
        self.check(repo, wave=1)
        self.assertEqual(self.ran(repo), ["build", "types", "lint"])

    def test_ac_016_when_the_engines_ask_for_it(self):
        lint = {"verify": {"lint": "x"}}
        for manifest, asked in ((plan(THREE, **lint), True), (plan(THREE, verify={"tests": "x"}), False),
                                (plan(THREE, verify={}, scoped_tests="x {files}"), True),
                                (plan(THREE[:1], **lint), False)):
            self.assertIs(after_wave.applies(manifest), asked)
        said = json.loads(self.repo().run("pipeline-plan").stdout.splitlines()[-1])
        self.assertIs(said["after_wave"], True)


def run(name):
    decls = {d["name"]: d for d in json.loads((BIN / "conformance.json").read_text(encoding="utf-8"))["scenarios"]}
    return test_pipeline.run_scenario(decls[name])


class RunTests(unittest.TestCase):
    def test_ac_015_it_goes_between_two_waves(self):
        gates = run("a wave opens after the check of the one before it")["gates"]
        at = gates.index("after-wave 1")
        self.assertTrue(gates[at - 1].startswith("close-stage 1"))
        self.assertEqual(gates[at + 1], "open-stage 2")
        self.assertEqual([g for g in gates if g.startswith("after-wave")], ["after-wave 1"], "not after the last one")

    def test_ac_015_the_owner_fixes_it_first(self):
        s = run("a package that broke an earlier wave fixes it before the next one opens")
        self.assertEqual((s["result"], s["pending"], s["fix_cycles"]), ("OK", [], 1))
        gates = s["gates"][:s["gates"].index("open-stage 2")]
        self.assertEqual(gates[-3:], ["open-stage 1", "close-stage 1 WP-01=done@1 --fix", "after-wave 1"])
        self.assertFalse([g for g in gates if g.startswith("verify")])
        self.assertEqual([c["ok"] for c in s["wave_checks"]], [False, True])
        self.assertEqual(s["wave_checks"][0], {"wave": 1, "ok": False, "blocking": ["types"], "noted": ["lint: x"],
                                               "unchecked": ["tests"]})
        self.assertIn("types: src/a.py:3: broken", next(p for k, p in s["prompts"].items() if "WP-01 (fix)" in k))

    def test_ac_015_it_stops_when_nobody_can(self):
        for name, cycles, item in (
                ("a wave that stays broken stops the run before the next one opens", 2, "fix limit reached"),
                ("a package that cannot fix what broke between waves stops the run", 1, "blocked fix")):
            with self.subTest(name=name):
                s = run(name)
                self.assertEqual((s["result"], s["failed_stage"], s["fix_cycles"]), ("REVIEW", "wave 2", cycles))
                self.assertTrue(s["detail"].startswith(FAILS), s["detail"])
                self.assertEqual(s["pending"], [item])
                self.assertNotIn("open-stage 2", s["gates"])
        self.assertEqual(run_history.stop_code({"result": "REVIEW", "failed_stage": "wave 2", "detail": FAILS}),
                         "wave-broke-another")

    def test_ac_015_no_answer_is_no_pass(self):
        for name in ("a check between waves with no answer stops the run",
                     "a check between waves that cannot be read stops the run"):
            s = run(name)
            self.assertEqual((s["result"], s["failed_stage"], s["wave_checks"]), ("REVIEW", "wave 2", []), name)
            self.assertIn("returned no usable result", s["detail"])
        self.assertEqual(run("the check between waves is asked once more when its answer is lost")["result"], "OK")

    def test_ac_015_repaired_and_relaunched_waves_too(self):
        for name in ("a repaired wave is checked before the next one opens",
                     "a relaunched wave opens after the check of the one before it"):
            gates = run(name)["gates"]
            self.assertEqual(gates[gates.index("open-stage 2") - 1], "after-wave 1", name)

    def test_ac_015_the_budget_and_the_scope(self):
        s = run("a budget that cannot pay a fix between waves stops the run")
        self.assertEqual((s["failed_stage"], s["pending"]), ("budget", ["over budget"]))
        self.assertIn("5 needed, 4 left", s["detail"], "the wave still to come counts")
        s = run("the budget of a fix between waves counts the relaunched packages only")
        self.assertNotEqual(s["failed_stage"], "budget", s["detail"])
        s = run("scoped until final: a fix between waves is judged by the check")
        self.assertEqual(s["result"], "OK")
        self.assertFalse([g for g in s["gates"] if "--scope" in g])

    def test_ac_015_a_plan_without_it_is_as_before(self):
        gates = run("a security finding that a later fix removes is not pending")["gates"]
        self.assertFalse([g for g in gates if g.startswith("after-wave")])


@FLOW_REPO_ONLY
class ReleaseTests(unittest.TestCase):
    def test_ac_016_the_notes_and_the_guide(self):
        notes = upgrade_notes.NOTES["2.46.6"]
        self.assertTrue(any(n.startswith("fix: ") and "#370" in n for n in notes))
        self.assertFalse([n for n in notes if n.startswith("feat")])
        self.assertIn("after_wave", installer.INSTALL_BIN.split())
        self.assertIn("after-wave", launch.SEQ_COMMANDS)
        text = (ROOT / "docs/how-it-works.md").read_text(encoding="utf-8")
        for word in ("after-wave", "wave_checks", "scoped_tests"):
            self.assertIn(word, text)


if __name__ == "__main__":
    unittest.main()

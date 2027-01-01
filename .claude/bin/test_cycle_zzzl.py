"""Acceptance tests of design 0128: six controls that answered wrong or not at all. AC-013 to AC-019 of
docs/architecture/0128-wrong-answers.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_zzzl.py
The runs are real `run-pipeline` commands over temporary repositories, with the fake `claude`; nothing is spent.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

BIN = Path(__file__).resolve().parent
ROOT = BIN.parents[1]
sys.path.insert(0, str(BIN))
import compat  # noqa: E402
import core  # noqa: E402
import installer  # noqa: E402
import lang_packs  # noqa: E402
import open_stdin  # noqa: E402
import repo_scan  # noqa: E402
import test_pipeline  # noqa: E402
import testutil  # noqa: E402
import upgrade_notes  # noqa: E402
import verification  # noqa: E402
import workflow_usage  # noqa: E402
from test_agentic import SCRIPT, Repo, write_payload  # noqa: E402

FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
WAIT_S = 30  # how long a test waits for a run to get somewhere
END_S = 10  # how soon a stopped run ends
GATE_S = 4
# A `claude` whose agents of one kind take a minute; the others answer at once.
SLOW_CLAUDE = """import os, runpy, sys
argv = sys.argv[1:]
if "--agent" in argv and argv[argv.index("--agent") + 1] == os.environ.get("SLOW_AGENT"):
    os.environ["FAKE_SLEEP"] = "60"
runpy.run_path(os.path.join(os.path.dirname(os.path.abspath(__file__)), "claude_fake.py"), run_name="__main__")
"""
ACCEPTANCE = f"""import os, sys, time
if os.path.exists("slow-gate"):
    open("gate-started", "w").close()
    time.sleep({GATE_S})
    open("gate-ended", "w").close()
sys.exit(0 if all(os.path.exists(p) for p in ("src/a.py", "src/b/x.py", "src/c.py")) else 1)
"""


def git(cwd, *args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=cwd, check=True,
                   capture_output=True)


def until(ready, seconds=WAIT_S):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        found = ready()
        if found:
            return found
        time.sleep(0.05)
    return ready()


class StopTests(unittest.TestCase):
    def setUp(self):
        self.repo = Repo(test_pipeline.E2E_MANIFEST)
        self.addCleanup(self.repo.cleanup)
        self.bin = Path(tempfile.mkdtemp(prefix="fake-claude-"))
        self.logs = Path(tempfile.mkdtemp(prefix="fake-logs-"))
        self.addCleanup(shutil.rmtree, self.bin, ignore_errors=True)
        self.addCleanup(shutil.rmtree, self.logs, ignore_errors=True)
        testutil.install_fake_claude(self.bin)
        (self.bin / "slow.py").write_text(SLOW_CLAUDE, encoding="utf-8")
        self.repo.env.update(AGENTIC_CLAUDE=testutil.claude_command(self.bin / "slow.py"), FAKE_LOG_DIR=str(self.logs),
                             FAKE_WRITE="1", FAKE_MODE="nousage")
        self.repo.write("acc.py", ACCEPTANCE)
        self.repo.write(".gitignore", "slow-gate\ngate-*\n")
        git(self.repo.dir, "add", "-A")
        git(self.repo.dir, "commit", "-qm", "init")
        self.state = self.repo.dir / ".claude/state"

    def start(self, **env):
        proc = subprocess.Popen([sys.executable, str(SCRIPT), "run-pipeline"], cwd=self.repo.dir, text=True,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                env=dict(self.repo.env, **env), **compat.group_kwargs())
        self.addCleanup(lambda: (proc.poll() is None and (compat.kill_tree(proc.pid), proc.kill()), proc.wait()))
        return proc

    def calls(self, agent):
        found = []
        for f in self.logs.glob("call-*.json"):
            try:
                call = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue  # being written
            found += [call] if call["agent"] == agent else []
        return found

    def runs(self):
        path = self.state / "fallback-runs.json"
        return json.loads(path.read_text(encoding="utf-8") or "{}") if path.is_file() else {}

    def ended(self, proc, seconds=END_S):
        self.assertEqual(proc.wait(timeout=seconds), 3)
        result = json.loads((self.state / "runs/workflow-result.json").read_text(encoding="utf-8"))
        self.assertEqual((result["result"], result["failed_stage"]), ("REVIEW", "stopped"), result["detail"])
        self.assertEqual(self.runs(), {})
        return result

    def test_ac_013_an_agent_the_ledger_does_not_hold(self):
        proc = self.start(SLOW_AGENT="test-auditor")
        [call] = until(lambda: self.calls("test-auditor"))
        until(lambda: any(r["agents"] for r in self.runs().values()))
        out = self.repo.run("stop")
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertIn(f"run-pipeline (pid {proc.pid}): stopping after the command it is on; ended ", out.stdout)
        self.assertNotIn("No agents are running", out.stdout)
        self.ended(proc)
        self.assertTrue(until(lambda: not compat.alive(call["pid"]), END_S), "the agent is dead")
        self.assertEqual((len(self.calls("test-auditor")), self.calls("implementer")), (1, []), "nothing else starts")

    def test_ac_013_a_command_of_the_flow_ends_by_itself(self):
        self.repo.write("slow-gate", "")
        proc = self.start()
        self.assertTrue(until(lambda: (self.repo.dir / "gate-started").exists()))
        self.assertIn("stopping after the command it is on", self.repo.run("stop").stdout)
        self.assertFalse((self.repo.dir / "gate-ended").exists(), "the stop did not wait for it")
        self.ended(proc, GATE_S + END_S)
        self.assertTrue((self.repo.dir / "gate-ended").exists())
        self.assertEqual(self.calls("implementer"), [])
        stages = json.loads((self.state / "ledger.json").read_text(encoding="utf-8"))["_stages"]
        self.assertNotIn("1", stages, "the command after it did not start")

    def test_ac_013_two_packages_at_once(self):
        proc = self.start(SLOW_AGENT="implementer")
        self.assertTrue(until(lambda: len(self.calls("implementer")) == 2))
        until(lambda: sum(len(r["agents"]) for r in self.runs().values()) == 2)
        out = self.repo.run("stop").stdout
        for wp in ("WP-01", "WP-02"):
            self.assertIn(f"{wp}: stopped (pid", out)
        self.assertNotIn("; ended", out, "the ledger said it already")
        self.ended(proc)
        self.assertEqual(len(self.calls("implementer")), 2)
        self.assertIn("No agents are running", self.repo.run("stop").stdout)

    def test_ac_013_a_wave_closed_before_the_stop_is_kept(self):
        import fallback_run
        import launch
        seen = []

        def before(done):
            seen.append(fallback_run.closed_waves(done))
            if done:
                raise KeyboardInterrupt
        with mock.patch.object(launch, "ENTRY", self.repo.dir / "ok.py"):
            self.repo.write("ok.py", "")
            with self.assertRaises(KeyboardInterrupt):
                launch.run_steps([["close-stage", "2", "WP-03=done"], ["open-stage", "3"]], before=before)
        self.assertEqual(seen, [[], [2]])
        steps = [{"cmd": "close-stage 1 WP-01=done", "exit_code": 3}, {"cmd": "close-stage qa QA=pass", "exit_code": 0},
                 {"cmd": "close-stage 1 WP-01=done --fix", "exit_code": 0}]
        self.assertEqual(fallback_run.closed_waves(steps), [])

    def child(self):
        proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"], **compat.group_kwargs())
        self.addCleanup(lambda: (proc.poll() is None and proc.kill(), proc.wait()))
        return proc

    def record(self, run, mark, agent=None, ledger=None):
        self.state.mkdir(parents=True, exist_ok=True)
        entry = {"mark": mark, "stop": False, "agents": {str(agent): "verifier 1"} if agent else {}}
        (self.state / "fallback-runs.json").write_text(json.dumps({str(run): entry}), encoding="utf-8")
        if ledger:
            (self.state / "ledger.json").write_text(json.dumps({"_plan": "# A", "WP-01": ledger}), encoding="utf-8")

    def test_ac_013_an_agent_with_no_mark_of_a_run_told_apart(self):
        run, agent = self.child(), self.child()
        entry = {"state": "running", "pid": agent.pid, "mark": None}
        self.record(run.pid, compat.process_mark(run.pid), agent.pid, entry)
        out = self.repo.run("stop")
        self.assertEqual(out.returncode, 0, out.stdout)
        self.assertIn(f"WP-01: stopped (pid {agent.pid})", out.stdout)
        self.assertNotIn("; ended", out.stdout)
        self.assertIsNotNone(agent.wait(timeout=END_S))
        self.assertIsNone(run.poll(), "the run ends by itself")

    def test_ac_013_a_run_that_cannot_be_told_apart(self):
        run, agent = self.child(), self.child()
        self.record(run.pid, None, agent.pid)
        out = self.repo.run("stop").stdout
        self.assertIn(f"run-pipeline (pid {run.pid}): asked to stop; it could not be told apart, so its agents were "
                      "not ended", out)
        self.assertEqual((run.poll(), agent.poll()), (None, None))
        self.assertTrue(self.runs()[str(run.pid)]["stop"])

    def test_ac_013_an_entry_that_is_no_run_any_more(self):
        gone, other, agent = self.child(), self.child(), self.child()
        mark = compat.process_mark(gone.pid)
        gone.kill()
        gone.wait()
        for pid, its_mark in ((gone.pid, mark), (other.pid, "of another process")):
            with self.subTest(pid=pid):
                self.record(pid, its_mark, agent.pid)
                self.assertIn("No agents are running", self.repo.run("stop").stdout)
                self.assertEqual(self.runs(), {})
        self.assertEqual((other.poll(), agent.poll()), (None, None))


FAILED = "FAILED tests/test_a.py::test_x"


class OutputTests(unittest.TestCase):
    def output(self, source):
        folder = Path(tempfile.mkdtemp(prefix="output-"))
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        (folder / "p.py").write_text("import sys\n" + source + "\nsys.exit(1)\n", encoding="utf-8")
        scan = []
        code, tail = verification.run_command([sys.executable, str(folder / "p.py")], timeout=60, scan=scan)
        self.assertEqual(code, 1)
        return scan, tail

    def test_ac_014_a_failure_before_a_long_stderr(self):
        scan, tail = self.output(f"print({FAILED!r})\nfor i in range(400): print('noise', i, file=sys.stderr)")
        self.assertEqual((scan[0], len(scan)), (FAILED, 201))
        self.assertIn(FAILED, tail)
        self.assertEqual((tail[-1], len(tail)), ("noise 399", 8))

    def test_ac_014_a_failure_in_stderr_after_a_long_stdout(self):
        source = f"for i in range(400): print('noise', i)\nprint({FAILED!r}, file=sys.stderr)"
        runs = [self.output(source) for _ in range(3)]
        self.assertEqual(runs[0], runs[1])
        self.assertEqual(runs[0], runs[2])
        scan, tail = runs[0]
        self.assertEqual((scan[0], scan[-1], len(scan)), ("noise 200", FAILED, 201))
        self.assertEqual((tail[-1], len(tail)), (FAILED, 8))

    def test_ac_014_both_long(self):
        scan, tail = self.output("for i in range(400): print('o', i); print('e', i, file=sys.stderr)")
        self.assertEqual((len(scan), scan[0], scan[200]), (400, "o 200", "e 200"))
        self.assertEqual(tail, [f"o {i}" for i in range(396, 400)] + [f"e {i}" for i in range(396, 400)])

    def test_ac_014_a_baseline_of_an_earlier_version_is_compared_by_phase(self):
        phase = {"name": "tests", "passed": False, "tail": [], "_scan": ["FAILED old", "FAILED older"]}
        old = {"passed": False, "failures": ["FAILED old"]}
        for base, status in ((old, "pre-existing failure"), (dict(old, scan_form=2), "regression")):
            ph = dict(phase)
            verification._classify(ph, {"tests": base})
            self.assertEqual(ph["status"], status)

    def test_ac_014_stdout_alone_as_before(self):
        scan, tail = self.output("for i in range(400): print('o', i)")
        self.assertEqual((len(scan), scan[0]), (200, "o 200"))
        self.assertEqual(tail, [f"o {i}" for i in range(392, 400)])


MARKS = {
    "a.test.ts": ["it.skip('x', f)", "test.only('x', f)", "describe.todo('x')", "test.fixme('x', f)",
                  "it.failing('x', f)", "test.fails('x', f)", "test.fail('x', f)", "test.skip.each([1])('x', f)",
                  "describe.concurrent.skip('x', f)", "xcontext('x', f)", "xspecify('x', f)", "suite.skip('x', f)"],
    "test_a.py": ["@unittest.skip('x')", "@pytest.mark.skip", "raise unittest.SkipTest('x')",
                  "collect_ignore = ['a.py']"],
    "a_test.go": ["t.Skip()", "t.SkipNow()", "t.Skipf(\"%d\", 1)", "b.Skip()", "f.Skipf(\"x\")"],
    "tests/a.rs": ["#[ignore]", "#[ignore = \"slow\"]"],
    "spec/b_spec.rb": ["it 'x' do\n  a\n  skip 'later'\nend", "if a\n  b\nend\nskip 'later'"],
    "spec/a_spec.rb": ["xit 'x' do", "xdescribe 'x' do", "xcontext 'x' do", "xspecify 'x' do", "xexample 'x' do",
                       "fit 'x' do", "fdescribe 'x' do", "fcontext 'x' do", "  skip 'later'", "  pending", "skip('x')",
                       "it 'x', skip: true do", "it 'x', pending: 'why' do", "it 'can do it', :skip do",
                       "skip \"fails if offline\"",
                       "skip 'x' # later", "pending do", "skip()", "RSpec.describe A, skip: true do",
                       "RSpec.xdescribe UserService do", "xdescribe User do", "fdescribe ::User do"],
    "tests/ATest.php": ["$this->markTestSkipped('x');", "$this->markTestIncomplete();", "})->skip();",
                        "})->todo();", "})->skip('later');",
                        "// in case it is fixed\n$this->markTestSkipped('x');",
                        "if (true) { $this->markTestSkipped('x'); }",
                        "if ($a) { b(); }\n$this->markTestSkipped('x');",
                        "if ($a) {\n  b(function () { $this->markTestSkipped('x'); });\n}"],
    "BTests.cs": ["[Test, Ignore(\"x\")]", "[TestMethod, Ignore]", "[Fact(\n  DisplayName = \"a]\",\n  Skip = \"x\")]",
                  "[TestCase(\"a\"), Explicit]"],
    "UserTests.cs": ["[Fact(Skip = \"x\")]", "[Theory(DisplayName = \"a\", Skip = \"x\")]", "[Ignore]",
                     "[Ignore(\"x\")]", "[Explicit]", "Assert.Ignore(\"x\");", "Assert.Inconclusive();",
                     "Assert.Skip(\"x\");"],
    "src/test/BTest.java": ["@Test(\n  groups = \"a(b\",\n  enabled = false)", "@Test(enabled=false)"],
    "src/test/ATest.java": ["@Disabled", "@Disabled(\"x\")", "@Ignore", "@Test(enabled = false)", "assumeTrue(false);"],
    "src/test/ATest.kt": ["@Disabled", "@Ignore", "test(\"x\").config(enabled = false) {}"],
    "Tests/ATests.swift": ["throw XCTSkip(\"x\")", "let x = foo?.bar\nthrow XCTSkip(\"broken\")",
                           "try? a()\nthrow XCTSkip(\"x\")", "@Test(.disabled(\"x\")) func a() {}",
                           "@Suite(\"s\", .disabled()) struct A {}"],
    "a.Tests.ps1": ["It 'x' -Skip {", "Describe \"x\" -Tag a -Skip {", "Context 'x' -Skip:$true {",
                    "Set-ItResult -Skipped -Because 'x'", "Set-ItResult -Inconclusive", "Set-ItResult -Pending",
                    "It 'does x if y' {\n  Set-ItResult -Skipped\n}",
                    "It 'x' -ForEach @{ a = 1 } -Skip {"],
}
NOT_MARKS = {
    "a.test.ts": ["it.skipIf(a)('x', f)", "test.runIf(a)('x', f)", "list.skip(3)", "it('x', f)",
                  "context.prisma.todo.create({ data })", "context.todo.findMany()", "test.fixme(isCI, 'why')"],
    "test_a.py": ["@unittest.skipIf(a, 'x')", "@unittest.skipUnless(a, 'x')", "@pytest.mark.skipif(a, reason='x')",
                  "pytest.importorskip('x')"],
    "tests/a.rs": ["#[cfg(unix)]", "items.skip(3)", "// skip 'x'"],
    "spec/a_spec.rb": ["skip 'x' if windows", "skip('x') unless linux", "skip = 3", "benefit 'x'",
                       "it 'x' do\n  if a\n    skip 'x'\n  end\nend", "it 'x' do",
                       "let(:o) { create(:order, :pending) }", "create(:order, pending: true)", "pending << order",
                       "it('x') { create(:order, :pending) }", "it 'x' do create(:o, pending: 'a') end",
                       "it 'says skip: true' do", "pending += 1"],
    "tests/ATest.php": ["$this->markTestSkippedUnless($a, 'x');", "$query->skip(10);", "$q->where($a)->skip(10);",
                        "if ($a) { $this->markTestSkipped('x'); }", "if (!$a) {\n  $this->markTestSkipped('x');\n}",
                        "if ($a) {\n  log('x');\n  foreach ($b as $c) {\n    $this->markTestSkipped('x');\n  }\n}",
                        "if ($a) {\n  for ($i = 0; $i < 3; $i++) {\n    $this->markTestSkipped('x');\n  }\n}",
                        "$c = collect($a)->map(function ($x) { return $x; })->skip(2);", "})->skip($n);"],
    "UserTests.cs": ["[Fact(SkipUnless = nameof(A))]", "[Fact(SkipWhen = nameof(A))]", "items.Skip(3);", "[Fact]",
                     "[Fact(DisplayName = \"Skip = no\")]", "[TestCase(\"Ignore\")]", "int[] a = b[Ignored];",
                     "List<Page> p = [new() { Skip = 10, Take = 5 }];", "[Fact(Skip == a)]",
                     "if (a) Assert.Ignore(\"x\");",
                     "if (!IsWindows())\n{\n    Assert.Ignore(\"Windows only\");\n}",
                     "if (a &&\n    b)\n    Assert.Ignore(\"x\");", "if (a) { b(); } else { Assert.Ignore(\"x\"); }"],
    "conftest.py": ["skip_slow = pytest.mark.skip(reason='need --runslow')"],
    "src/test/ATest.kt": ["val a = Service(config(name = \"b\", enabled = false))"],
    "src/test/ATest.java": ["@DisabledOnOs(OS.WINDOWS)", "@DisabledIf(\"a\")", "@EnabledIf(\"a\")", "assumeTrue(a);",
                            "@SpringBootTest(properties = \"spring.flyway.enabled=false\")",
                            "@Test(description = \"enabled = false\")", "@Config(enabled = false)"],
    "Tests/ATests.swift": ["try XCTSkipIf(a)", "try XCTSkipUnless(a)", "Button(\"a\").disabled(true)",
                           "guard a else { throw XCTSkip(\"x\") }",
                           "if !a {\n  throw XCTSkip(\"x\")\n}",
                           "@Test(.disabled(if: isCI)) func a() {}",
                           "@Test(\"x\") func a() { b.disabled(true) }"],
    "a.Tests.ps1": ["It 'x' -Skip:$cond {", "$a | Select-Object -Skip 5", "It 'x' -Skip:(-not $a) {", "It 'x' {",
                    "It \"x\" { $a | Select-Object -Skip $n }", "It 'uses -Skip here' {",
                    "if ($a) {\n  Set-ItResult -Skipped\n}"],
}
CONFIGS = {
    "typescript": ["jest.config.json", ".mocharc.js", ".mocharc.cjs", ".mocharc.json", ".mocharc.jsonc", ".mocharc.yml",
                   ".mocharc.yaml", ".nycrc", ".nycrc.json", ".c8rc.json", "karma.conf.js", "cypress.config.ts",
                   ".oxlintrc.json", "tslint.json"],
    "python": ["pyrightconfig.json"],
    "go": [".golangci.toml", ".golangci.json", "staticcheck.conf", "revive.toml"],
    "rust": [".clippy.toml", "deny.toml", ".config/nextest.toml"],
    "ruby": [".rubocop.yml", ".rubocop_todo.yml", ".rspec", ".simplecov", ".reek.yml", ".standard.yml"],
    "php": ["phpunit.xml", "phpunit.xml.dist", "phpstan.neon", "phpstan.neon.dist", "phpstan.dist.neon",
            "phpstan-baseline.neon", "psalm.xml", "psalm.xml.dist", "phpcs.xml", "phpcs.xml.dist", ".phpcs.xml",
            ".phpcs.xml.dist", ".php-cs-fixer.php", ".php-cs-fixer.dist.php", "ecs.php"],
    "csharp": ["stylecop.json", ".globalconfig", "xunit.runner.json", "a.ruleset", "ci.runsettings"],
    "java": ["config/checkstyle.xml", "checkstyle-main.xml", "pmd.xml", "pmd-rules.xml", "spotbugs.xml",
             "spotbugs-exclude.xml", "testng.xml", "junit-platform.properties"],
    "kotlin": ["detekt.yml", "detekt.yaml", "detekt-strict.yml", "junit-platform.properties"],
    "swift": [".swiftlint.yml", ".swiftformat", ".swift-format", "All.xctestplan"],
    "powershell": ["PSScriptAnalyzerSettings.psd1", "PesterConfiguration.psd1", "pesterconfiguration.PSD1"],
}


class PackTests(unittest.TestCase):
    def test_ac_015_each_mark_counts_once(self):
        for path, marks in MARKS.items():
            self.assertTrue(core.is_test_path(path), path)
            for mark in marks:
                with self.subTest(path=path, mark=mark):
                    self.assertEqual(core.disabled_tests(path, f"a\n{mark}\nb\n"), 1)

    def test_ac_015_what_is_no_mark(self):
        for path, texts in NOT_MARKS.items():
            for text in texts:
                with self.subTest(path=path, text=text):
                    self.assertEqual(core.disabled_tests(path, f"a\n{text}\nb\n"), 0)

    def test_ac_015_the_names_of_test_files(self):
        for path in ("src/ATest.java", "UserTests.cs", "a.Tests.ps1", "lib/user_spec.rb", "tests/x.py", "a.test.ts",
                     "conftest.py"):
            self.assertTrue(core.is_test_path(path), path)
        for path in ("src/a.py", "src/Contest.java2", "lib/user.rb"):
            self.assertFalse(core.is_test_path(path), path)

    def test_ac_015_every_pack_declares_the_four(self):
        names = {p.stem for p in (BIN.parent / "rules-library").glob("*.md")} - {"common"}
        self.assertEqual(set(lang_packs.PACKS), names)
        self.assertEqual(set(CONFIGS), names, "a new pack needs its cases here")
        for name, pack in lang_packs.PACKS.items():
            for key in ("extensions", "dependencies", "skips", "configs"):
                with self.subTest(pack=name, key=key):
                    self.assertTrue(pack[key])
            markers, extensions = repo_scan.STACK_SIGNALS[name]
            self.assertLessEqual(set(pack["extensions"]), set(extensions))
        self.assertIn(".csproj", repo_scan.STACK_SIGNALS["csharp"][1])

    def repo(self, files, **package):
        manifest = {"work_packages": [{"id": "WP-01", "wave": 1, "depends_on": [], "files": files, **package}]}
        repo = Repo(manifest)
        self.addCleanup(repo.cleanup)
        return repo

    def write(self, repo, path, content):
        payload = write_payload(str(repo.dir / path))
        payload["tool_input"]["content"] = content
        r = repo.run("hook", stdin=json.dumps(payload), env={"AGENTIC_WP": "WP-01"})
        return r.returncode, r.stderr

    def test_ac_015_the_hook_refuses_a_disabled_test(self):
        cases = {"src/ATest.java": "@Disabled\n@Test void a() {}\n", "UserTests.cs": "[Fact(Skip = \"x\")]\n"}
        repo = self.repo(list(cases))
        for path, content in cases.items():
            with self.subTest(path):
                code, stderr = self.write(repo, path, content)
                self.assertEqual(code, 2, stderr)
                self.assertIn("tests are not disabled", stderr)
        self.assertEqual(self.write(repo, "src/ATest.java", "@Test void a() {}\n")[0], 0)

    def test_ac_015_an_existing_configuration_needs_config_edit(self):
        for pack, names in CONFIGS.items():
            for name in names:
                with self.subTest(pack=pack, name=name):
                    self.assertTrue(lang_packs.is_config(Path(name).name))
        for name in ("package.json", "main.go", "settings.xml", "Cargo.toml", "mypmd.xml", "rubocop.rb"):
            self.assertFalse(lang_packs.is_config(name), name)
        repo, allowed = self.repo(["phpunit.xml"]), self.repo(["phpunit.xml"], config_edit=True)
        self.assertEqual(self.write(repo, "phpunit.xml", "<a/>")[0], 0, "a new one")
        for r in (repo, allowed):
            r.write("phpunit.xml", "<phpunit/>")
        code, stderr = self.write(repo, "phpunit.xml", "<a/>")
        self.assertEqual(code, 2, stderr)
        self.assertIn('The plan allows it to a package with "config_edit": true.', stderr)
        self.assertEqual(self.write(allowed, "phpunit.xml", "<a/>")[0], 0)

    def test_ac_015_a_file_the_agent_has_just_created_is_its_own_to_correct(self):
        repo = self.repo(["phpunit.xml", ".rspec"])
        repo.write(".rspec", "--color\n")
        git(repo.dir, "add", "-A")
        git(repo.dir, "commit", "-qm", "init")
        self.assertEqual(repo.run("open-stage", "1").returncode, 0)
        for content in ("<a/>", "<b/>"):
            code, stderr = self.write(repo, "phpunit.xml", content)
            self.assertEqual(code, 0, stderr)
            repo.write("phpunit.xml", content)
        self.assertEqual(self.write(repo, ".rspec", "")[0], 2, "this one was there")
        (repo.dir / ".rspec").unlink()
        self.assertEqual(self.write(repo, ".rspec", "")[0], 2, "taken away or not")

    def test_ac_015_one_that_git_ignores_or_in_a_subfolder_of_the_repository_is_protected(self):
        repo = self.repo(["phpunit.xml", ".rspec"])
        repo.write(".gitignore", "phpunit.xml\n")
        repo.write("phpunit.xml", "<a/>")
        repo.write("app/.rspec", "--color\n")
        git(repo.dir, "add", "-A")
        git(repo.dir, "commit", "-qm", "init")
        self.assertEqual(repo.run("open-stage", "1").returncode, 0)
        self.assertEqual(self.write(repo, "phpunit.xml", "<b/>")[0], 2, "ignored, and there")
        with mock.patch.multiple(core, ROOT=repo.dir / "app", STATE=repo.dir / ".claude/state"), \
                mock.patch.object(core, "stage_of", lambda owner: "1"):
            self.assertTrue(core.was_there("WP-01", ".rspec"))
            (repo.dir / "app/new.xml").write_text("x", encoding="utf-8")
            self.assertFalse(core.was_there("WP-01", "new.xml"))

    def test_ac_015_the_close_of_a_stage_says_so_too(self):
        repo = self.repo(["src/", "phpunit.xml"])
        repo.write("src/ATest.java", "@Test void a() {}\n")
        repo.write("phpunit.xml", "<phpunit/>")
        git(repo.dir, "add", "-A")
        git(repo.dir, "commit", "-qm", "init")
        self.assertEqual(repo.run("open-stage", "1").returncode, 0)
        repo.as_agent()
        repo.write("src/ATest.java", "@Disabled\n@Test void a() {}\n")
        repo.write("phpunit.xml", "<a/>")
        out = repo.run("close-stage", "1", "WP-01=done").stdout
        self.assertIn("src/ATest.java: a test was disabled", out)
        self.assertIn("phpunit.xml: existing quality configuration changed", out)


def function(name, lines):
    return f"def {name}():\n" + "    x = 1\n" * (lines - 1)


class FolderTests(unittest.TestCase):
    SEEN = ["build/tool.py", "env/e.py", "out/o.py", "target/t.py"]
    HIDDEN = ["dist/d.js", "vendor/v.py", "coverage/c.js", "node_modules/n.js"]

    def setUp(self):
        self.repo = Repo()
        self.addCleanup(self.repo.cleanup)
        self.repo.write(".gitignore", "ignored.py\npyvenv.cfg\n.claude/state/\n")
        for path in self.SEEN + self.HIDDEN:
            self.repo.write(path, "x = 1\n")
        git(self.repo.dir, "add", "-A", "-f")
        git(self.repo.dir, "commit", "-qm", "init")
        for path in ("build/new.py", "build/ignored.py", "lib/target/u.py", "mine/pyvenv.cfg", "mine/x.py",
                     "env/pyvenv.cfg", "src/a.py", "pyvenv.cfg"):
            self.repo.write(path, "x = 1\n")

    def test_ac_016_what_the_controls_read(self):
        found = set(core.source_files(self.repo.dir))
        self.assertLessEqual({*self.SEEN, "build/new.py"}, found)
        self.assertFalse(found & {*self.HIDDEN, "build/ignored.py", "lib/target/u.py", "mine/x.py"}, found)

    def test_ac_016_nobody_hides_versioned_code_with_a_file(self):
        self.repo.write("vis/a.py", "x = 1\n")
        git(self.repo.dir, "add", "-f", "vis/a.py")
        self.repo.write("vis/pyvenv.cfg", "")
        self.assertIn("vis/a.py", core.source_files(self.repo.dir))

    def test_ac_016_the_changed_files_too(self):
        for path in self.SEEN + self.HIDDEN:
            self.repo.write(path, "x = 2\n")
        with mock.patch.object(repo_scan, "ROOT", self.repo.dir):
            self.assertEqual(repo_scan.changed_code_files(), sorted([*self.SEEN, "build/new.py", "src/a.py"]))

    def test_ac_016_without_git_they_hide_as_before(self):
        (self.repo.dir / ".git").rename(self.repo.dir / "node_modules/git")  # Windows does not delete its objects
        found = set(core.source_files(self.repo.dir))
        self.assertFalse(found & {*self.SEEN, "build/new.py"}, found)

    def baseline(self):
        return json.loads((self.repo.dir / core.QUALITY_BASELINE).read_text(encoding="utf-8"))

    def test_ac_016_an_old_baseline_keeps_its_view_until_a_person_updates_it(self):
        self.repo.write("build/tool.py", function("big", 80))
        self.assertEqual(self.repo.run("quality", "--init").returncode, 0)
        self.assertIn("build/tool.py::big", self.baseline()["functions"], "a new one sees them")
        self.assertIs(self.baseline()["versioned_folders"], True)
        old = dict(self.baseline(), functions={})
        del old["versioned_folders"]
        self.repo.write(core.QUALITY_BASELINE, json.dumps(old))
        self.assertEqual(self.repo.run("quality").returncode, 0, "nobody changed that code")
        r = self.repo.run("quality", "--update")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("1 entries of versioned build folders added", r.stdout)
        self.assertEqual(self.baseline()["functions"]["build/tool.py::big"]["lines"], 80)
        self.assertNotIn("versioned build folders", self.repo.run("quality", "--update").stdout)
        self.repo.write("build/tool.py", function("big", 90))
        self.assertEqual(self.repo.run("quality").returncode, 3)


class WaitTests(unittest.TestCase):
    ALONE = ("tail -n 20", "head -n 5", "sort -k 2", "head -c 100", "tail --lines 5", "uniq -f 1", "nl -w 3",
             "npm test > t.log 2>&1; tail -n 40", "sort -t , -k 2,2", "tac -s x", "tail -n 5 -s 1", "head -n5")

    def test_ac_017_a_reader_with_no_file_waits(self):
        for command in self.ALONE:
            with self.subTest(command):
                self.assertIsNotNone(open_stdin.waiting_program(command))

    def test_ac_017_one_with_its_file_does_not(self):
        with_file = [f"{c} f" for c in self.ALONE]
        for command in (*with_file, "sort -t - f", "ls | tail -n 5", "tail -n 5 < f", "tail -n 20 -f log",
                        "sort -o out in", "sort --key=2 f", "head -5 f", "wc -l f", "cat -n f"):
            with self.subTest(command):
                self.assertIsNone(open_stdin.waiting_program(command))


GOOD = {"id": "WP-01", "agent": "implementer", "label": "WP-01", "input": 1, "cache_read": 2, "output": 3,
        "cost_usd": 0.5, "turns": 1}
DAMAGED = 5
NOTE = f"{DAMAGED} damaged line(s) of usage.jsonl left out"


class UsageTests(unittest.TestCase):
    def setUp(self):
        self.repo = Repo()
        self.addCleanup(self.repo.cleanup)
        self.state = self.repo.dir / ".claude/state"
        self.state.mkdir(parents=True, exist_ok=True)
        self.usage = self.state / "usage.jsonl"
        lines = [json.dumps(GOOD), json.dumps(GOOD)[:20], "7", "{}", json.dumps(dict(GOOD, input="many")),
                 json.dumps(dict(GOOD, cost_usd="1")), json.dumps(dict(GOOD, label="QA"))]
        self.text = "\n".join(lines)
        self.usage.write_text(self.text, encoding="utf-8")
        patched = mock.patch.multiple(core, USAGE=self.usage, STATE=self.state, LEDGER_JSON=self.state / "ledger.json",
                                      LEDGER_MD=self.state / "ledger.md", ARCH=self.repo.dir / "architecture.md")
        patched.start()
        self.addCleanup(patched.stop)

    def ledger(self):
        return (self.state / "ledger.md").read_text(encoding="utf-8")

    def test_ac_018_the_ledger_is_written_and_says_it(self):
        self.assertEqual([r["label"] for r in core.usage_records()], ["WP-01", "QA"])
        core._ledger_write("WP-01", {"state": "done"}, lambda entry: entry)
        self.assertIn(NOTE, self.ledger())
        self.assertEqual(self.repo.run("status").returncode, 0)
        self.assertEqual(self.usage.read_text(encoding="utf-8"), self.text, "the file is not touched")

    def test_ac_018_under_another_plan_only_the_note(self):
        core.ledger_update("WP-01", state="done")
        plan = self.repo.dir / "architecture.md"
        plan.write_text(plan.read_text(encoding="utf-8").replace("# A\n", "# B\n", 1), encoding="utf-8")
        core.ledger_update("WP-02", state="done")
        self.assertIn(NOTE, self.ledger())
        self.assertNotIn("- QA:", self.ledger())

    def test_ac_018_a_record_after_a_cut_line_is_whole(self):
        self.usage.write_text(json.dumps(GOOD) + "\n" + json.dumps(GOOD)[:20], encoding="utf-8")
        self.assertEqual(core.append_usage([dict(GOOD, label="new")]), 1)
        self.assertEqual([r["label"] for r in core.usage_records()], ["WP-01", "new"])
        self.assertEqual(core.usage_lines()[1], 1)

    def test_ac_018_bytes_that_are_no_text(self):
        self.usage.write_bytes(json.dumps(GOOD).encode() + b"\n\xff\xfe{\n")
        core.append_usage([dict(GOOD, label="new")])
        records, damaged = core.usage_lines()
        self.assertEqual(([r["label"] for r in records], damaged), (["WP-01", "new"], 1))

    def test_ac_018_a_run_is_recorded_once(self):
        found, wrote = {"by_agent": [GOOD, GOOD]}, []
        with mock.patch.object(workflow_usage, "USAGE", self.usage, create=True):
            threads = [threading.Thread(target=lambda: wrote.append(workflow_usage.record_usage(found, "wf_1")))
                       for _ in range(4)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
        self.assertEqual(sorted(wrote), [0, 0, 0, 2])
        self.assertEqual(sum(r.get("run") == "wf_1" for r in core.usage_records()), 2)


class ReleaseTests(unittest.TestCase):
    @FLOW_REPO_ONLY
    def test_ac_019_the_release_is_a_patch_that_says_what_changed(self):
        notes = upgrade_notes.NOTES["2.51.2"]
        self.assertTrue(all(n.startswith("fix:") for n in notes), notes)
        for word in ("`stop`", "stderr", "config_edit", "quality --update", "usage.jsonl", "pyvenv.cfg", "language"):
            self.assertIn(word, " ".join(notes))
        version = json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))["version"]
        self.assertGreaterEqual(tuple(map(int, version.split("."))), (2, 51, 2))
        self.assertIn("fallback_run", installer.INSTALL_BIN)

    @FLOW_REPO_ONLY
    def test_ac_019_the_guides(self):
        guide = (ROOT / "docs/how-it-works.md").read_text(encoding="utf-8")
        for text in ("fallback-runs.json", "versioned_folders", "virtual environment"):
            self.assertIn(text, guide)
        hub = (ROOT / "docs/how-to/README.md").read_text(encoding="utf-8")
        self.assertIn("lets the command of the flow that is running finish", hub)


if __name__ == "__main__":
    unittest.main()

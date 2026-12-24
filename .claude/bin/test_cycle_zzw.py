"""Acceptance tests of design 0113 (issue 349): an amended plan keeps the acceptance files its run wrote, and the
result says who ran each command.
Docs: docs/architecture/0113-run-files-amended-plan.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_zzw.py
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

BIN = Path(__file__).resolve().parent
ROOT = BIN.parents[1]
sys.path.insert(0, str(BIN))
import command_log  # noqa: E402
import core  # noqa: E402
import feedback  # noqa: E402
from test_faster_runs import Case  # noqa: E402

FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
FRESH = {"AGENTIC_NO_CACHE": "1"}
RESET = "import command_log\ncommand_log.reset()"
STORED = "import core, stage\nprint(stage.stored_run_files(), stage.run_files(core.load_manifest()))"
DIRECT = ("import stage\nm = {'acceptance': {'files': ['acceptance/'], 'command': 'x'}}\n"
          "print(stage.stored_run_files(), stage.run_files(m))")


class PlanTests(Case):
    def setUp(self):
        super().setUp()
        self.arch = self.repo.dir / "architecture.md"
        self.wave_zero()
        self.assertEqual(self.py(RESET).returncode, 0)  # a relaunch: a new run id

    def edit(self, old="", new="", more="\nAn amendment.\n"):
        text = self.arch.read_text(encoding="utf-8")
        self.assertIn(old, text)
        self.arch.write_text(text.replace(old, new, 1) + more, encoding="utf-8")

    def printed(self, code=STORED):
        r = self.py(code)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.strip()

    def test_ac_013_an_amended_plan_keeps_the_files(self):
        self.edit()
        self.assertEqual(self.printed(), "['acceptance/test_new.py'] ['acceptance/test_new.py']")
        r = self.repo.run("acceptance", env=FRESH)
        self.assertEqual(self.calls("acc")[-1], "acceptance/test_new.py", r.stdout + r.stderr)

    def test_ac_013_the_title_decides_without_a_run_id_too(self):
        (self.repo.dir / ".claude/state" / command_log.RUN_ID.name).unlink()
        self.edit()
        self.assertEqual(self.printed(), "['acceptance/test_new.py'] ['acceptance/test_new.py']")

    def test_ac_013_the_gate_is_scoped_too(self):
        self.edit()
        self.repo.write("src/a.py", "v2")
        self.assertEqual(self.report("WP-01").returncode, 2)
        self.assertEqual(self.calls("acc")[-1], "acceptance/test_new.py")

    def test_ac_013_a_file_out_of_the_zone_or_gone_is_left_out(self):
        self.edit('"acceptance/"', '"checks/"')
        self.assertTrue(self.printed().endswith("] []"), self.printed())
        self.edit('"checks/"', '"acceptance/"')
        (self.repo.dir / "acceptance/test_new.py").unlink()
        self.assertTrue(self.printed().endswith("] []"), self.printed())

    def wave_zero_again(self, *extra):
        """The relaunch's own wave 0: one new test, which passes or fails as acc.py says of it."""
        self.repo.write("acc.py", "import sys, pathlib\n"
                        "pathlib.Path('.claude/state/ran.txt').write_text(' '.join(sys.argv[1:]))\n"
                        "sys.exit('acceptance/test_new.py' in sys.argv)\n")
        self.edit()
        self.assertEqual(self.repo.run("open-stage", "acceptance").returncode, 0)
        self.repo.as_agent("AT")
        self.repo.write("acceptance/test_amended.py", "2")
        r = self.repo.run("close-stage", "acceptance", "AT=done", "--expect", "red", *extra)
        return r, (self.repo.dir / ".claude/state/ran.txt").read_text(encoding="utf-8")

    def test_ac_013_an_earlier_file_never_makes_a_new_wave_0_red(self):
        for extra in ([], ["--amended"]):
            with self.subTest(extra=extra):
                r, ran = self.wave_zero_again(*extra)
                self.assertEqual(ran, "acceptance/test_amended.py")
                self.assertIn("ALREADY PASS WITHOUT CODE", r.stdout)
                if not extra:  # the gate keeps both
                    self.assertTrue(self.printed().endswith("['acceptance/test_amended.py', 'acceptance/test_new.py']"))
                    (self.repo.dir / "acceptance/test_amended.py").unlink()
                    self.assertEqual(self.py(RESET).returncode, 0)

    def test_ac_014_a_plan_with_another_title_starts_clean(self):
        self.edit("# A\n", "# B\n")
        self.assertEqual(self.printed(), "None []")

    def test_ac_014_an_empty_plan_matches_nothing(self):
        path = self.repo.dir / ".claude/state/acceptance-files.json"
        for title in ("", None):
            data = dict(json.loads(path.read_text(encoding="utf-8")), title=title)
            path.write_text(json.dumps(data), encoding="utf-8")
            self.arch.write_text("", encoding="utf-8")
            self.assertEqual(self.printed(DIRECT), "None []")

    def test_ac_014_a_record_of_an_earlier_version_counts_as_before(self):
        path = self.repo.dir / ".claude/state/acceptance-files.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data.pop("title", None)
        path.write_text(json.dumps(data), encoding="utf-8")
        self.assertEqual(self.printed(), "['acceptance/test_new.py'] ['acceptance/test_new.py']", "the same hash")
        self.edit()
        self.assertEqual(self.printed(), "None []")


class CallersTests(unittest.TestCase):
    def test_ac_015_each_command_says_who_ran_it(self):
        def line(command="t", **more):
            return dict({"command": command, "tree": "a", "seconds": 1.0, "exit": 0, "cached": False, "by": "agent"},
                        **more)
        lines = [line(), line(by="gate:WP-01"), line(), line(by="verify", cached=True, seconds=0.0),
                 line(cached=True, shared=True, waited=1.0, seconds=0.0), {"command": "u", "tree": "a", "seconds": 1.0}]
        with tempfile.TemporaryDirectory() as folder:
            log = Path(folder) / "commands.jsonl"
            log.write_text("\n".join(map(json.dumps, lines)), encoding="utf-8")
            with mock.patch.object(command_log, "COMMAND_LOG", log):
                out = command_log.timings()
        rows = {row["command"]: row for row in out["commands"]}
        self.assertEqual(rows["t"]["callers"], {"agent": 2, "gate:WP-01": 1})
        self.assertEqual((rows["t"]["runs"], rows["t"]["cached"]), (3, 2))
        self.assertEqual(rows["u"]["callers"], {"unknown": 1})
        self.assertNotIn("callers", json.dumps(feedback._commands(out, {"acceptance": {"command": "t"}})))


@FLOW_REPO_ONLY
class GuideTests(unittest.TestCase):
    def test_ac_016_the_guide_says_it(self):
        lines = (ROOT / "docs/how-it-works.md").read_text(encoding="utf-8").splitlines()
        scoped = next(x for x in lines if x.startswith("A run does not repeat the whole suite"))
        gate = next(x for x in lines if x.startswith("- **Stop gate:**"))
        self.assertNotIn("kept per plan)", scoped)
        self.assertIn("`callers`", scoped)
        for text in (scoped, gate):
            self.assertIn("the same title", text)


if __name__ == "__main__":
    unittest.main()

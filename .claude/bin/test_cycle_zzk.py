"""Acceptance tests of design 0099 (package I of #244): a blocked part of a split finding is handed over (issue 332), a
stale build is rebuilt once the builder's wave is over (333), and the cost of the review is recorded (334).
Docs: docs/architecture/0099-package-i.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_zzk.py
"""
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

BIN = Path(__file__).resolve().parent
sys.path.insert(0, str(BIN))
import core  # noqa: E402
import pipeline_parts  # noqa: E402
import receipt  # noqa: E402
import test_pipeline  # noqa: E402
from findings import split_by_owner, with_fingerprints  # noqa: E402
from test_agentic import PY  # noqa: E402
from test_cycle_z import BUILD, FRESH, BuildCase  # noqa: E402
from test_faster_runs import ACCEPTANCE, SCOPED, counter  # noqa: E402

ROOT = BIN.parents[1]
FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
OWNERS = {"WP-01": ["src/a.py"], "WP-02": ["src/b/"], "WP-03": ["src/c.py"]}


def run(name):
    decl = next(d for d in json.loads((BIN / "conformance.json").read_text(encoding="utf-8"))["scenarios"]
                if d["name"] == name)
    return test_pipeline.run_scenario(decl)


class SplitTests(unittest.TestCase):
    def split(self, evidence, fix, file="src/a.py", wp="WP-01"):
        finding = {"axis": "spec", "tier": "floor", "rule": "", "wp": wp, "file": file, "problem": "P",
                   "evidence": evidence, "fix": fix}
        return [f["wp"] for f in split_by_owner(with_fingerprints([finding]), OWNERS, "")]

    def test_ac_001_the_files_the_fix_names_decide_and_not_those_of_the_evidence(self):
        self.assertEqual(self.split("entry() in src/b/goback.py finds nothing", "change src/a.py"), ["WP-01"])
        self.assertEqual(self.split("see src/b/goback.py", "change src/c.py too"), ["WP-01", "WP-03"])

    def test_ac_001_a_fix_that_names_no_file_leaves_it_to_the_evidence(self):
        for fix in ("one named constant", "", "change other/x.py"):
            with self.subTest(fix=fix):
                self.assertEqual(self.split("src/a.py:3 and src/c.py:7", fix), ["WP-01", "WP-03"])

    def test_ac_001_a_path_of_file_always_gives_its_part(self):
        self.assertEqual(self.split("e", "change src/a.py", file="src/a.py, src/c.py"), ["WP-01", "WP-03"])

    def test_ac_001_the_engines_give_no_part_either(self):
        s = run("a fix that names its file gives no part to what the evidence mentions")
        self.assertEqual([a for a in s["agents"] if a.endswith("(fix)")], ["implementer:WP-03 (fix)"])


class HandOverTests(unittest.TestCase):
    def test_ac_002_a_blocked_part_goes_to_its_sibling_of_a_later_wave(self):
        s = run("a blocked split part is handed over to its sibling")
        self.assertEqual((s["result"], s["fix_cycles"]), ("OK", 1), s["detail"])
        self.assertIn("implementer:WP-03 (fix)", s["agents"])
        [record] = s["handed_over"]
        self.assertEqual((record["wp"], record["to"], record["fix_cycle"]), ("WP-01", ["WP-03"], 1))
        self.assertEqual(record["blocker"]["missing"], "the fix is in src/c.py")
        self.assertEqual(len(record["findings"]), 1)
        self.assertIn("close-stage 1 WP-01=done@1 --fix", " ".join(s["gates"]))

    def test_ac_002_only_the_reviewer_closes_the_part(self):
        s = run("a handed over part the reviewer keeps open stops the run")
        self.assertEqual((s["result"], s["failed_stage"], s["fix_cycles"]), ("REVIEW", "fix wave 1", 2), s["detail"])
        self.assertEqual(len(s["handed_over"]), 1, "alone, it has no sibling")

    def test_ac_002_what_is_not_a_part_with_a_sibling_stops_the_run_as_before(self):
        for name, stage in (("a blocked split part whose sibling is blocked too stops the run", "fix wave 2"),
                            ("a split part blocked by the acceptance tests stops the run", "fix wave 1"),
                            ("a blocked package with a defect of its own is not handed over", "fix wave 1")):
            with self.subTest(name=name):
                s = run(name)
                self.assertEqual((s["result"], s["failed_stage"]), ("REVIEW", stage))

    def test_ac_002_the_rule(self):
        original, part = {"fingerprint": "F1"}, {"fingerprint": "F2", "split_from": "F1"}
        other = {"fingerprint": "F3", "split_from": "F1"}
        blocked = {"status": "BLOCKED", "blocker": {"in": "code"}}
        flaky = {"status": "BLOCKED", "blocker": {"in": "flaky", "options": ["x3: passed"]}}
        done = {"status": "DONE"}
        by = {"WP-01": [part], "WP-02": [other], "WP-03": [original]}

        def ask(wps, reports, gone=(), defects=by):
            return pipeline_parts.handed_over(defects, wps, reports, set(gone))
        self.assertEqual(ask(["WP-01"], [blocked]), {"WP-01": ["WP-02"]})
        self.assertEqual(ask(["WP-01", "WP-02"], [blocked, done]), {"WP-01": ["WP-02"]})
        self.assertEqual(ask(["WP-01", "WP-02"], [blocked, blocked]), {"WP-01": ["WP-03"], "WP-02": ["WP-03"]})
        self.assertEqual(ask(["WP-02"], [blocked], gone=["WP-01"]), {"WP-02": ["WP-03"]})
        self.assertEqual(ask(["WP-03"], [blocked], gone=["WP-01"]), {}, "the original is not a part")
        for report in (None, done, flaky, {"status": "NEEDS_CONTEXT"}, {"status": "BLOCKED", "blocker": None}):
            with self.subTest(report=report):
                wanted = {"WP-01": ["WP-02"]} if report == {"status": "BLOCKED", "blocker": None} else {}
                self.assertEqual(ask(["WP-01"], [report]), wanted)
        mixed = {"WP-01": [part, {"fingerprint": "F9"}], "WP-03": [original]}
        self.assertEqual(ask(["WP-01"], [blocked], defects=mixed), {}, "one defect is its own")
        self.assertEqual(ask(["WP-01"], [blocked], defects={"WP-01": [part]}), {}, "no sibling in this cycle")


BUILDER = """import pathlib
calls = pathlib.Path(".claude/state/build.txt")
calls.open("a").write("x\\n")
pathlib.Path("out/app.js").write_text("new")
print("BUILD LINE")
raise SystemExit({code})
"""


class RebuildCase(BuildCase):
    manifest = dict(SCOPED, acceptance=dict(ACCEPTANCE, build=dict(BUILD, by="WP-03")),
                    verify={"tests": SCOPED["verify"]["tests"], "build": f"{PY} build.py"})

    PASSES = counter("acc", 0, "ok")

    def state(self):
        return json.loads((self.repo.dir / ".claude/state/build.json").read_text(encoding="utf-8"))

    def stale(self, over=True, code=0, ignored=True, build=""):
        """A build output older than its source, after the good close of the builder's wave (or not)."""
        if ignored:
            self.repo.write(".gitignore", "out/\n*.tmp\n.claude/state/\n")
        self.built(1000)
        self.repo.write("build.py", (BUILDER.replace("raise", build + "raise")).replace("{code}", "0"))
        self.repo.run("baseline", env=FRESH)  # no agent works: it says whether the build writes what git sees
        (self.repo.dir / ".claude/state/build.txt").unlink(missing_ok=True)
        self.repo.write("out/app.js", "bundle")
        os.utime(self.repo.dir / "out/app.js", (1000, 1000))
        os.utime(self.repo.dir / "src/a.py", (2000, 2000))
        self.repo.write("build.py", (BUILDER.replace("raise", build + "raise")).replace("{code}", str(code)))
        self.py("import core; core.ledger_update('WP-03', state='done', stage='2')")  # the ledger alone says nothing
        if over:
            self.repo.run("open-stage", "2")
            self.repo.as_agent("WP-03")
            self.repo.run("close-stage", "2", "WP-03=done")



class RebuildTests(RebuildCase):
    def test_ac_003_acceptance_rebuilds_a_stale_output_and_runs(self):
        self.stale()
        ran = len(self.calls("acc"))
        r = self.repo.run("acceptance", env=FRESH)
        self.assertIn("build.py", r.stdout)
        self.assertNotIn("STALE BUILD", r.stdout)
        self.assertEqual((len(self.calls("build")), len(self.calls("acc"))), (1, ran + 1), r.stdout)
        self.repo.run("acceptance", env=FRESH)
        self.assertEqual(len(self.calls("build")), 1, "the output is new now")

    def test_ac_003_a_stored_build_is_not_replayed_over_another_output(self):
        self.stale()
        self.repo.run("verify")  # it passes build and stores it for this tree
        built = len(self.calls("build"))
        self.repo.write("out/app.js", "the output of another tree")
        self.repo.run("verify")
        self.assertEqual(len(self.calls("build")), built + 1)

    def test_ac_003_a_pass_over_an_old_output_is_not_the_verification_s(self):
        self.repo.write("acc.py", self.PASSES)
        self.stale()
        self.repo.write("build.py", BUILDER.replace("{code}", "0"))
        self.repo.run("acceptance")
        self.assertEqual(self.report("WP-01").returncode, 0)
        ran = len(self.calls("acc"))
        self.assertEqual(self.repo.run("acceptance").returncode, 0)
        self.assertEqual(len(self.calls("acc")), ran, "the same tree and the same output: reused")
        self.repo.write("out/app.js", "the output of another tree")
        self.repo.run("acceptance")
        self.assertEqual(len(self.calls("acc")), ran + 1)

    def test_ac_003_a_rebuild_that_was_killed_leaves_it_stale(self):
        self.stale()
        self.repo.run("acceptance", env=FRESH)
        self.assertNotIn("STALE", self.repo.run("acceptance", env=FRESH).stdout)
        self.py("import build_output; build_output.record_build(bad='running')")
        built = len(self.calls("build"))
        self.repo.run("acceptance", env=FRESH)
        self.assertEqual(len(self.calls("build")), built + 1)
        self.py("import build_output as b; b.record_build(bad='running', over='# Another plan')")
        self.assertNotIn("STALE", self.repo.run("acceptance", env=FRESH).stdout, "another plan's record says nothing")

    def test_ac_003_a_build_that_empties_the_output_and_fails_is_tried_again(self):
        self.stale()
        self.repo.write("build.py", "import pathlib\npathlib.Path('out/app.js').unlink()\nraise SystemExit(1)\n")
        self.assertEqual(self.repo.run("acceptance", env=FRESH).returncode, 3)
        self.repo.write("build.py", BUILDER.replace("{code}", "0"))
        self.assertNotEqual(self.repo.run("acceptance", env=FRESH).returncode, 3)
        self.assertEqual(len(self.calls("build")), 1)

    def test_ac_003_the_verification_after_a_rebuild_builds_and_judges_again(self):
        self.stale()
        self.repo.run("acceptance")
        built, ran = len(self.calls("build")), len(self.calls("acc"))
        self.repo.run("verify")
        self.assertEqual((len(self.calls("build")), len(self.calls("acc"))), (built + 1, ran + 1))

    def test_ac_003_two_callers_build_once(self):
        self.stale()
        self.repo.write("build.py", BUILDER.replace("{code}", "0").replace("import pathlib", "import pathlib, time", 1)
                        .replace("pathlib.Path(\"out", "time.sleep(1)\npathlib.Path(\"out"))
        cmd = [sys.executable, str(BIN / "agentic.py"), "acceptance"]
        procs = [subprocess.Popen(cmd, cwd=self.repo.dir, env=self.repo.env, stdout=subprocess.DEVNULL,
                                  stderr=subprocess.DEVNULL) for _ in range(2)]
        for proc in procs:
            proc.wait(60)
        self.assertEqual(len(self.calls("build")), 1)

    def test_ac_003_a_build_that_fails_leaves_the_stale_line(self):
        self.stale(code=1)
        ran = len(self.calls("acc"))
        r = self.repo.run("acceptance", env=FRESH)
        self.assertEqual(r.returncode, 3, r.stdout)
        self.assertIn("STALE BUILD", r.stdout)
        self.assertIn("BUILD LINE", r.stdout)
        self.assertEqual(self.repo.run("acceptance", env=FRESH).returncode, 3, "its new output is not a good one")
        self.assertEqual(self.report("WP-01").returncode, 0, "the gate lets it through, as before")
        self.assertEqual(len(self.calls("acc")), ran)

    def test_ac_003_the_gate_rebuilds_for_an_earlier_package_and_judges_it(self):
        self.stale()
        r = self.report("WP-01")
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("fix your files", r.stderr)
        self.assertNotIn("BUILD LINE", r.stdout + r.stderr)
        self.assertEqual(len(self.calls("build")), 1)

    def test_ac_003_what_does_not_apply_is_as_before(self):
        for over, ignored in ((False, True), (True, False)):
            with self.subTest(over=over, ignored=ignored):
                self.setUp()
                self.stale(over, ignored=ignored)
                self.assertEqual(self.repo.run("acceptance", env=FRESH).returncode, 3)
                self.assertEqual(self.report("WP-01").returncode, 0)
                self.repo.write("src/c.py", "z = 1\n")  # a package that changed nothing is let through before that
                self.assertEqual(self.report("WP-03").returncode, 2, "the builder is held")
                self.assertEqual(self.calls("build"), [])

    def test_ac_003_a_source_written_while_the_build_ran_makes_it_stale_again(self):
        self.stale()
        self.repo.write("build.py", BUILDER.replace("{code}", "0").replace(
            "pathlib.Path(\"out", "pathlib.Path('src/a.py').write_text('x = 2')\npathlib.Path(\"out"))
        ran = len(self.calls("acc"))
        r = self.repo.run("acceptance", env=FRESH)
        self.assertEqual(r.returncode, 3, "it was built from other sources")
        self.assertIn("a source changed while it was built", r.stdout)
        self.assertEqual(len(self.calls("acc")), ran)
        self.repo.write("build.py", BUILDER.replace("{code}", "0"))
        self.assertNotEqual(self.repo.run("acceptance", env=FRESH).returncode, 3)
        self.assertEqual(len(self.calls("build")), 2)

    def test_ac_003_another_plan_starts_with_its_builder_s_wave_open(self):
        self.stale()
        plan = self.repo.dir / "architecture.md"
        plan.write_text(plan.read_text(encoding="utf-8").replace("# A\n", "# Another plan\n", 1), encoding="utf-8")
        self.assertEqual(self.repo.run("acceptance", env=FRESH).returncode, 3)
        self.assertEqual(self.calls("build"), [])

    def test_ac_003_a_build_that_writes_what_git_sees_is_not_run_for_another_package(self):
        self.stale(build="pathlib.Path('gen.txt').write_text(str(len(open('.claude/state/build.txt').read())))\n")
        built = len(self.calls("build"))
        self.assertEqual(self.repo.run("acceptance", env=FRESH).returncode, 3)
        self.assertEqual(len(self.calls("build")), built)

    def test_ac_003_a_build_cache_git_ignores_among_the_sources_is_no_change(self):
        self.stale(build="pathlib.Path('src/cache.tmp').write_text(str(len(open('.claude/state/build.txt').read())))\n")
        self.assertNotIn("STALE BUILD", self.repo.run("acceptance", env=FRESH).stdout)

    def test_ac_003_a_build_that_leaves_its_output_as_it_was_is_good(self):
        self.stale()
        self.repo.write("build.py", "import pathlib\npathlib.Path('.claude/state/build.txt').open('a').write('x\\n')\n")
        self.repo.write("src/c.py", "z = 1\n")
        for _ in range(2):
            self.assertNotIn("STALE BUILD", self.repo.run("acceptance", env=FRESH).stdout)
        self.assertEqual(len(self.calls("build")), 1, "the same sources and the same output: good, whatever the times")
        self.assertNotIn("STALE BUILD", self.report("WP-03").stderr)

    def test_ac_003_the_build_of_the_verification_settles_a_bad_one(self):
        self.stale(code=1)
        self.repo.run("acceptance", env=FRESH)
        self.assertTrue(self.state()["bad"])
        self.repo.write("build.py", BUILDER.replace("{code}", "0"))
        self.repo.run("verify", env=FRESH)
        self.assertFalse(self.state()["bad"])

    def test_ac_003_a_new_run_of_the_plan_starts_again(self):
        self.stale()
        self.assertTrue(self.state()["over"])
        self.wave_zero()
        self.assertFalse(self.state()["over"], "its wave 0 closed: the builder's wave is ahead")

    def test_ac_003_the_wave_is_over_when_the_builder_s_peer_closes_it_alone(self):
        self.stale(over=False)
        self.repo.write(".claude/state/only-2.json", '["WP-04"]')
        self.py("import build_output, core; build_output.build_over(core.load_manifest(), '2')")
        self.assertTrue(self.state()["over"])

    def test_ac_003_with_no_output_yet_nothing_is_built(self):
        self.stale()
        (self.repo.dir / "out/app.js").unlink()
        self.assertEqual(self.repo.run("acceptance", env=FRESH).returncode, 3)
        self.assertEqual(self.calls("build"), [])


class NestedOutputTests(RebuildCase):
    """The outputs live inside the sources' folder, as app/dist/ in app/."""
    manifest = dict(RebuildCase.manifest, acceptance=dict(
        ACCEPTANCE, build={"outputs": ["out/"], "sources": ["src/", "out/"], "by": "WP-03"}))

    def test_ac_003_the_output_is_no_source_of_itself(self):
        self.stale()
        for _ in range(2):
            self.assertNotIn("STALE BUILD", self.repo.run("acceptance", env=FRESH).stdout)
        self.assertEqual((len(self.calls("build")), self.state()["bad"]), (1, None))

    def test_ac_003_a_failed_build_stays_a_bad_one(self):
        self.stale(code=1)
        for _ in range(2):
            self.assertEqual(self.repo.run("acceptance", env=FRESH).returncode, 3)


class ReviewCostTests(unittest.TestCase):
    def test_ac_004_the_groups_and_the_calls_are_recorded(self):
        s = run("a review of six packages is split in two groups")
        self.assertEqual(s["review_cost"], {"groups": [{"wps": 4, "lines": 400}, {"wps": 2, "lines": 200}], "calls": 4})

    def test_ac_004_verifiers_and_re_reviews_count(self):
        s = run("a blocked split part is handed over to its sibling")
        asked = [a for a in s["agents"] if a.split(":")[0] in ("reviewer", "standards-reviewer", "verifier")]
        self.assertGreater(len(asked), 2)
        self.assertEqual(s["review_cost"]["calls"], len(asked))

    def test_ac_004_the_receipt_shows_it(self):
        cost = {"groups": [{"wps": 4, "lines": 400}, {"wps": 2, "lines": 200}], "calls": 9}
        metrics = receipt.build_receipt({"review_cost": cost})["metrics"]
        self.assertEqual((metrics["review_groups"], metrics["review_group_lines"], metrics["review_calls"]),
                         (2, [400, 200], 9))
        self.assertIsNone(receipt.build_receipt({})["metrics"]["review_groups"])

    def test_ac_002_the_receipt_names_what_was_handed_over(self):
        record = [{"wp": "WP-01", "to": ["WP-03"]}]
        self.assertEqual(receipt.build_receipt({"handed_over": record})["risks"]["handed_over"], record)


class ReleaseTests(unittest.TestCase):
    @FLOW_REPO_ONLY  # it reads this repository's release files
    def test_ac_005_the_notes_name_the_issues(self):
        import upgrade
        self.assertEqual(upgrade.bump_problems("2.42.0", "2.41.0", upgrade.NOTES["2.42.0"]), [])
        for issue in ("#332", "#333", "#334"):
            self.assertIn(issue, " ".join(upgrade.NOTES["2.42.0"]))


if __name__ == "__main__":
    unittest.main()

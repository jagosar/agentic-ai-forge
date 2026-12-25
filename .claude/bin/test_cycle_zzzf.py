"""Acceptance tests of design 0122 (issues 375 and 376): a plan that asks a package for a command the hook refuses is
told before the run, and the feedback report says why a run was blocked. AC-013 to AC-017 of
docs/architecture/0122-plan-and-reasons.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_zzzf.py
"""
import copy
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

BIN = Path(__file__).resolve().parent
sys.path.insert(0, str(BIN))
import core  # noqa: E402
import feedback  # noqa: E402
import feedback_issue  # noqa: E402
import gate_guard  # noqa: E402
import installer  # noqa: E402
import stop_reasons  # noqa: E402
import test_cycle_zzm as reports  # noqa: E402
import upgrade_notes  # noqa: E402
import wave_commands  # noqa: E402
from test_agentic import Repo, bash_payload  # noqa: E402

ROOT = BIN.parents[1]
FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
TESTS, ACCEPTANCE = "python3 -m unittest discover -s tests", "python3 -m unittest discover -s acceptance"
BUILD, B_FILE = "make all", "src/b.py"
RUN_TESTS = "python3 .claude/bin/agentic.py acceptance"
PLAN = {
    "flow_version": "2.47.0", "stack": ["python"], "allow_bash": ["Bash(python3 -m unittest:*)"],
    "docs": {"files": ["README.md"], "codemap": None},
    "acceptance": {"files": ["acceptance/"], "command": ACCEPTANCE,
                   "build": {"by": "WP-02", "outputs": ["dist/"], "sources": ["src/"]}},
    "verify": {"tests": TESTS, "build": BUILD},
    "work_packages": [{"id": "WP-01", "wave": 1, "depends_on": [], "files": ["src/a.py"], "acs": ["AC-001"]},
                      {"id": "WP-02", "wave": 2, "depends_on": ["WP-01"], "files": ["src/b.py"], "acs": ["AC-001"]}],
}
REPO_FILES = ("src/a.py", "tools/x.js", "Dockerfile", "build", "src/routes/+page.svelte", "app/[id]/p.tsx")
REFUSED = (TESTS, f"{TESTS} 2>&1 | tail -n 20", ACCEPTANCE, f"{RUN_TESTS} --all", BUILD)
ALLOWED = (f"{TESTS} -p test_a.py", "python3 -m unittest tests.test_a", RUN_TESTS, f"{ACCEPTANCE} -p test_x.py")


def plan_text(validation, manifest=PLAN, note="", check="acceptance"):
    return (f"# A\n\n## 8. Work packages\n\n- AC-001 · it works\n  - Check: `{check}`\n\n### Work packages\n\n"
            f"#### WP-01 · one\n- Wave: 1.\n{note}{validation}\n#### WP-02 · two\n- Wave: 2.\n\n"
            f"```json wp-manifest\n{json.dumps(manifest, indent=1)}\n```\n")


class PlanCase(unittest.TestCase):
    def setUp(self):
        self.repo = Repo(PLAN)
        self.addCleanup(self.repo.cleanup)

    def validate(self, *args, **plan):
        self.repo.write("architecture.md", plan_text(**plan))
        return self.repo.run("validate", *args)


class ValidateTests(PlanCase):
    def test_ac_013_a_refused_validation_is_an_error(self):
        instead = {TESTS: "its own tests", ACCEPTANCE: RUN_TESTS, f"{RUN_TESTS} --all": RUN_TESTS,
                   BUILD: "WP-02 builds"}
        for command, advice in instead.items():
            for line in (f"- Validation: `{RUN_TESTS}`, `{command}`.\n", f"- **WP validation:** `{command}`\n",
                         f"- Validation:\n  - `{command}`\n", f"- Validation:\n```bash\n{command}\n```\n",
                         f"- Validation:\n\n  ~~~\n  {command}\n  ~~~\n"):
                with self.subTest(command=command, line=line):
                    r = self.validate(validation=line)
                    self.assertEqual(r.returncode, 1, r.stdout)
                    found = next(x for x in r.stderr.splitlines() if "WP-01's validation asks for" in x)
                    self.assertIn(f"`{command}`", found)
                    self.assertIn(advice, found)

    def test_ac_013_the_manifest_is_no_validation(self):
        plan = {**PLAN, "verify": {"tests": "pytest"}, "pins": {"literals": ["old", "pytest"], "untouched": []}}
        text = plan_text(validation="", manifest=plan).replace("- Wave: 2.\n", "- Validation: `pytest tests/b.py`.\n")
        self.assertIn('"pytest"\n', text)
        self.assertEqual(wave_commands.plan_findings(plan, text), ([], []))

    def test_ac_013_elsewhere_it_warns_once(self):
        r = self.validate(validation=f"- Validation: `{RUN_TESTS}`.\n", note=f"- Run `{TESTS}`, then `{TESTS}`.\n")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.count(f"warning: WP-01 names `{TESTS}`"), 1, r.stdout)

    def test_ac_013_what_is_let_through(self):
        r = self.validate(validation=f"- Validation: `{RUN_TESTS}`.\n- An example:\n```\n{TESTS}\n```\n")
        self.assertEqual((r.returncode, "refuses in a wave" in r.stdout), (0, False), r.stdout + r.stderr)
        for command in ALLOWED:
            r = self.validate(validation=f"- Validation: `{command}`.\n", check=TESTS)
            self.assertEqual((r.returncode, "refuses in a wave" in r.stdout), (0, False), r.stdout + r.stderr)
        line = f"- Validation: `{TESTS}`.\n"
        for args, change in (((), {"flow_version": "2.46.7"}), (("--finished",), {})):
            r = self.validate(*args, validation=line, manifest={**PLAN, **change})
            self.assertEqual((r.returncode, "WP-01's validation asks for" in r.stdout), (0, True), r.stderr)
        self.repo.write(".claude-plugin/plugin.json", '{"name": "agentic-flow", "version": "2.47.0"}')
        self.repo.write("README.md", "<!-- agentic-flow-template -->\n")
        r = self.validate(validation=line, manifest={**PLAN, "maintainer": True})
        self.assertEqual((r.returncode, "refuses in a wave" in r.stdout), (0, False), r.stdout + r.stderr)

    def test_ac_014_the_hook_and_validate_agree(self):
        for command in REFUSED + ALLOWED:
            with self.subTest(command=command):
                said = self.validate(validation=f"- Validation: `{command}`.\n").returncode == 1
                hook = self.repo.run("hook", stdin=json.dumps(bash_payload(command)), env={"AGENTIC_WP": "WP-01"})
                refused = "command blocked" in hook.stderr and "allow_bash" not in hook.stderr
                self.assertEqual((said, refused), (command in REFUSED,) * 2, hook.stderr)

    def test_ac_014_an_unbalanced_quote_is_skipped(self):
        r = self.validate(validation="- Validation: `echo \"a`.\n")
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_ac_014_both_modules_are_installed(self):
        self.assertLessEqual({"wave_commands", "stop_reasons"}, set(installer.INSTALL_BIN.split()))


def blocker(missing, where=None, options=(), status="BLOCKED"):
    return {"status": status, "blocker": {"missing": missing, "section": "8", "options": list(options), "in": where}}


def red(packages, name="wave 1", state="blocker"):
    """The entry of a red close that left those packages not done."""
    left = " ".join(f"{wid}={state}" for wid in packages)
    return {"stage": name, "ok": False, "check": (f"NOT DONE: {left}\n" if left else "") + "RESULT: REVIEW"}


def stopped(packages=None, detail="the wave ended with blockers", **more):
    left = [wid for wid, r in (packages or {}).items() if not isinstance(r, dict) or "DONE" not in str(r["status"])]
    more.setdefault("stages", [red(left)])
    return {**copy.deepcopy(reports.FULL), "failed_stage": "wave 1", "detail": detail, "work_packages": packages or {},
            **more}


class WhyTests(unittest.TestCase):
    def why(self, result, manifest=PLAN):
        found = stop_reasons.why(result, manifest)
        with mock.patch.object(feedback, "_manifest", lambda: manifest):
            report = feedback.build_report(result, "native", None)
        self.assertEqual(report["why"], found)
        self.assertEqual(feedback.problems(report), [])
        return found

    def about(self, *args, manifest=PLAN, **kw):
        return self.why(stopped({"WP-01": blocker(*args, **kw)}), manifest)["blocked"]

    def test_ac_015_why_a_package_was_not_done(self):
        cases = (("src/b.py lacks it", "design", {"design": {"another package": 1}}),
                 ("acceptance/test_x.py is wrong, see src/a.py", "acceptance", {"acceptance": {"test zone": 1}}),
                 ("qa/test_y.py fails", "flaky", {"flaky": {"test zone": 1}}),
                 ("src/a.py cannot do it", None, {"unsaid": {"own files": 1}}),
                 (".claude/bin/core.py must change", "odd", {"unsaid": {"nobody": 1}}),
                 ("README.md is old", None, {"unsaid": {"other": 1}}),
                 ("architecture.md, section 6, contradicts itself", "design", {"design": {"no file": 1}}),
                 ("Node.js v1.2 is missing", None, {"unsaid": {"no file": 1}}),
                 (f"src/b.py; WP-01: command blocked, the whole suite runs at verification: {TESTS}", None,
                  {"unsaid": {"refused command": 1}}))
        for missing, where, expected in cases:
            with self.subTest(missing=missing):
                self.assertEqual(self.about(missing, where), expected)
        self.assertEqual(self.about("it", options=["wait", "edit src/b.py"]), {"unsaid": {"another package": 1}})
        self.assertEqual(self.about("src/b.py", manifest=None), {"unsaid": {"other": 1}})
        self.assertEqual(self.about("x: command blocked, y", manifest=None), {"unsaid": {"refused command": 1}})

    def test_ac_015_every_refusal_of_a_command_is_told(self):
        repo = Repo(PLAN)
        self.addCleanup(repo.cleanup)
        for command in (TESTS, "echo x > dist/x.js", "echo x > src/b.py", "echo x > architecture.md",
                        "echo x > 'src/My Dir/x.py'", "cd .claude && python3 .claude/bin/agentic.py acceptance",
                        "git commit -n -m x", "python3 .claude/bin/agentic.py release WP-01",
                        "echo " + "x" * 40000, "cat", "git push",
                        "python3 -c 'print(1)'"):
            with self.subTest(command=command[:40]):
                payload = dict(bash_payload(command), cwd=str(repo.dir))  # as Claude Code sends it
                r = repo.run("hook", stdin=json.dumps(payload), env={"AGENTIC_WP": "WP-01"})
                self.assertEqual(r.returncode, 2)
                self.assertEqual(self.about(r.stderr), {"unsaid": {"refused command": 1}}, r.stderr[:300])

        for text in (core.BACKGROUND_REFUSAL, gate_guard.REPEATED):
            self.assertEqual(self.about(text), {"unsaid": {"refused command": 1}})

    def test_ac_015_what_a_blocker_only_cites(self):
        ran = "I ran `python3 .claude/bin/agentic.py acceptance`"
        self.assertEqual(self.about(ran), {"unsaid": {"no file": 1}})
        self.assertEqual(self.about(f"{ran} and src/a.py fails"), {"unsaid": {"own files": 1}})
        with mock.patch("path_forms.repo_files", lambda: REPO_FILES):
            self.assertEqual(self.about("src/a.py: at f (node_modules/p/index.js:1)"), {"unsaid": {"own files": 1}})
            for text in ("src/a.py: see tools/x.js:3", "Dockerfile must change", "src/routes/+page.svelte",
                         "app/[id]/p.tsx"):
                self.assertEqual(self.about(text), {"unsaid": {"nobody": 1}}, text)
            self.assertEqual(self.about("src/config.py must exist and nobody makes it"), {"unsaid": {"nobody": 1}})
            for text in ("https://x.org/src/config.py", "node_modules/p/new.js", "Node/v1.2"):
                self.assertEqual(self.about(text), {"unsaid": {"no file": 1}}, text)
            self.assertEqual(self.about("the build is broken"), {"unsaid": {"no file": 1}})

    def test_ac_015_files_of_any_name(self):
        files = ["Makefile", "src/routes/+page.svelte", "src/[id]/page.tsx", "lib/"]
        plan = {**PLAN, "work_packages": [PLAN["work_packages"][0], {**PLAN["work_packages"][1], "files": files}]}
        for text in ("Makefile needs a target", "src/routes/+page.svelte must change", "see src/[id]/page.tsx.",
                     "lib/new.js does not exist", "edit `lib/`"):
            self.assertEqual(self.about(text, manifest=plan), {"unsaid": {"another package": 1}}, text)
        for text in ("Makefiles are odd", "src/b.python", "vendor/lib/x.js"):
            self.assertEqual(self.about(text, manifest=plan), {"unsaid": {"no file": 1}}, text)

    def test_ac_015_a_token_too_long_for_a_name(self):
        self.assertEqual(self.about("x" * 300 + ".py"), {"unsaid": {"no file": 1}})

    def test_ac_015_close_stage_says_what_was_not_done(self):
        repo = Repo(PLAN)
        self.addCleanup(repo.cleanup)
        repo.run("open-stage", "1")
        out = repo.run("close-stage", "1", "WP-01=blocker").stdout
        self.assertIn("NOT DONE: WP-01=blocker\n", out)
        self.assertLess(out.index("NOT DONE"), out.index("RESULT:"))
        self.assertNotIn("NOT DONE", repo.run("close-stage", "1", "WP-01=done").stdout)

    def test_ac_015_what_the_run_settled_is_no_reason(self):
        tests, fix = blocker("acceptance/test_x.py", "acceptance"), "the fix ended with blockers or writes outside"
        packages = {"WP-01": tests, "WP-02": tests, "WP-03": blocker(B_FILE), "WP-04": blocker("src/a.py", "design")}
        repairs = [{"wave": 1, "wps": ["WP-01"], "test_author": "DONE", "fix_cycle": 1}]

        def why(left, detail=fix, **more):
            close = red(left, "wave 1 (fix)") if left else {"stage": "wave 1 (fix)", "ok": True, "check": "RESULT: OK"}
            return self.why(stopped(packages, detail, stages=[close], acceptance_repairs=repairs, **more))["blocked"]
        self.assertEqual(why(["WP-04"]), {"design": {"another package": 1}})
        self.assertEqual(why(["WP-01"]), {"acceptance": {"test zone": 1}}, "blocked again after its repair")
        self.assertEqual(why([]), {"acceptance": {"test zone": 1}}, "WP-02: no budget for its repair")
        failed = "the test-author could not repair the acceptance tests"
        self.assertEqual(why(["WP-04"], failed), {"acceptance": {"test zone": 1}})

    def test_ac_015_another_stop_is_not_the_packages(self):
        packages = {"WP-01": blocker(B_FILE), "WP-02": blocker("src/a.py", "design")}
        left = [{"type": "blocked fix", "wp": "WP-01"}]
        for more in ({"detail": "verification timed out"}, {"detail": None, "failed_stage": None}):
            self.assertIsNone(self.why({**stopped(packages), "pending": [], **more})["blocked"])
            self.assertEqual(self.why({**stopped(packages), "pending": left, **more})["blocked"],
                             {"unsaid": {"another package": 1}})

    def test_ac_015_the_other_statuses(self):
        needs = {"status": "NEEDS_CONTEXT", "missing_context": {"what": "the shape in src/b.py", "section": "6"}}
        found = self.why(stopped({"WP-01": needs, "WP-02": None, "WP-03": {"status": "DONE"}, "WP-04": "odd",
                                  "WP-05": {"status": "DONE_WITH_CONCERNS"}}))
        self.assertEqual(found["blocked"], {"missing context": {"another package": 1}, "no report": {"no file": 2}})
        self.assertIsNone(self.why(stopped({"WP-01": {"status": "DONE"}}))["blocked"])
        self.assertIsNone(self.why({**reports.FULL, "result": "OK"}))

    def test_ac_015_what_the_close_refused(self):
        bad = {"stage": "wave 1", "ok": False,
               "check": "OUTSIDE OWNERSHIP (no owner):\n  src/x.py\nCONTENT NOT ALLOWED:"}
        self.assertEqual(self.why(stopped(stages=[bad]))["close"], ["content not allowed", "outside zone"])
        for text, word in (("git state changed during the stage: HEAD", "git changed"),
                           ("WP-01: no state given: x", "no state"),
                           ("GUARDRAIL HOOK SAW NO FLOW AGENT: 1", "hook silent")):
            self.assertEqual(self.why(stopped(stages=[{**bad, "check": text}]))["close"], [word])
        fixed = {"stage": "wave 1 (after repair)", "ok": True, "check": "ok"}
        for stages in ([bad, fixed], [], None, [{**bad, "check": "RESULT: REVIEW"}], [{**bad, "ok": True}],
                       [{"stage": "baseline", "ok": False, "check": ""}]):
            self.assertIsNone(self.why(stopped(stages=stages))["close"])
        for text in ("", None):
            self.assertEqual(self.why(stopped(stages=[{**bad, "check": text}]))["close"], ["no answer"])

    def test_ac_015_how_an_answer_was_lost(self):
        lost = "the gatekeeper returned no usable result (a timeout or garbled output); the command may have run"
        script = (ROOT / ".claude/workflows/agentic-implement.js").read_text(encoding="utf-8")
        for text, word in (("the gatekeeper refused the command twice", "refused"),
                           ("the saved one could not be read either", "unreadable"),
                           ("the saved result was not this call's", "not saved")):
            self.assertIn(text, script)
            self.assertEqual(self.why(stopped(detail=f"{lost} ({text})", gate_timeouts=["prepare"]))["lost"], word)
        for labels, word in ((["prepare"], "timed out"), (["at-lint", "after-wave 1"], "timed out"), ([], "no reply"),
                             (["at-lint"], "no reply")):  # the run goes on after that one
            self.assertEqual(self.why(stopped(detail=lost, gate_timeouts=labels))["lost"], word)
        self.assertIsNone(self.why(stopped(gate_timeouts=["prepare"]))["lost"])

    def test_ac_015_ill_typed_values(self):
        bad = blocker("src/b.py")
        for odd in (None, 3, "x", [], [1], {}, {"a": 1}, {"WP-01": {"status": [], "blocker": "src/b.py"}},
                    {"WP-01": {**bad, "blocker": {"missing": 3, "options": [], "in": {}}}}):
            for key in ("work_packages", "stages", "detail", "gate_timeouts", "pending", "handed_over",
                        "acceptance_repairs", "flaky_claims"):
                for manifest in (PLAN, None, {}, {"work_packages": [3, {"id": [], "files": 3}], "acceptance": 3,
                                                  "qa": []}):
                    self.why({**stopped({"WP-01": bad}), key: odd}, manifest)


class PublicTests(unittest.TestCase):
    def fields(self, result):
        with mock.patch.object(feedback, "_manifest", lambda: PLAN):
            return feedback_issue.public(feedback.build_report(result, "native", None))

    def body(self, text):
        return f"### Report\n\n```text\n{text}\n```\n\n### Comment\n\n_No response_\n"

    def test_ac_016_the_issue_carries_the_reason_and_reads_back(self):
        bad = red(["WP-01", "WP-02"])
        bad["check"] = "OUTSIDE OWNERSHIP\n" + bad["check"]
        fields = self.fields(stopped({"WP-01": blocker("src/b.py", "design"), "WP-02": None}, stages=[bad]))
        self.assertEqual((fields["blocked"], fields["close"], fields["lost"]),
                         ("design/another package, no report/no file", "outside zone", "none"))
        self.assertEqual(list(fields)[-3:], ["blocked", "close", "lost"])
        text = feedback_issue.render(fields)
        self.assertEqual(feedback_issue.read_issue(self.body(text)), ("ok", fields))
        self.assertLessEqual(len(feedback_issue.link(fields)), feedback_issue.URL_MAX)

    def test_ac_016_the_longest_report_fits(self):
        report = feedback.build_report(stopped(), "native", None)
        report.update(stack=sorted(feedback.STACK_SIGNALS), other_languages=1,
                      acted={k: 1 for k in (*feedback.ACTED, "gate_denials")},
                      pending={k: 1 for k in (*feedback.PENDING, "other")},
                      why={"blocked": {s: {a: 1 for a in stop_reasons.ABOUT} for s in stop_reasons.SAID},
                           "close": list(stop_reasons.CLOSE), "lost": "unreadable"})
        self.assertLess(len(feedback_issue.link(feedback_issue.public(report))), feedback_issue.URL_MAX)

    def test_ac_016_an_issue_of_an_earlier_version(self):
        fields = self.fields(stopped())
        lines = feedback_issue.render(fields).split("\n")
        verdict, found = feedback_issue.read_issue(self.body("\n".join(lines[:-3])))
        self.assertEqual((verdict, found), ("ok", {**fields, "blocked": "none", "close": "none", "lost": "none"}))
        for cut in (lines[:-1], lines[:-2], lines[:-4], lines[:-3] + lines[-1:], lines + ["x: none"]):
            self.assertEqual(feedback_issue.read_issue(self.body("\n".join(cut))), ("bad", None))

    def test_ac_016_only_the_words_of_the_lists(self):
        lines = feedback_issue.render(self.fields(stopped())).split("\n")[:-3]
        for last in (["blocked: design/src", "close: none", "lost: none"],
                     ["blocked: design", "close: none", "lost: none"],
                     ["blocked: unsaid/nobody, design/nobody", "close: none", "lost: none"],
                     ["blocked: none", "close: src/a.py", "lost: none"], ["blocked: none", "close: none", "lost: x"]):
            self.assertEqual(feedback_issue.read_issue(self.body("\n".join(lines + last))), ("bad", None))
        for odd in (3, "x", [], {"blocked": "x", "close": 3, "lost": []},
                    {"blocked": {"design": 3, "x": {"y": 1}}, "close": [[]]}):
            fields = feedback_issue.public({"why": odd})
            self.assertEqual((fields["blocked"], fields["close"], fields["lost"]), ("none",) * 3)


class ReleaseTests(unittest.TestCase):
    @FLOW_REPO_ONLY
    def test_ac_017_the_release(self):
        notes = upgrade_notes.NOTES["2.47.0"]
        for issue in ("#375", "#376"):
            self.assertTrue(any(n.startswith("feat:") and issue in n for n in notes), issue)
        guide = (ROOT / "docs/how-it-works.md").read_text(encoding="utf-8")
        self.assertIn("a command the hook refuses in a wave", guide)
        self.assertIn("`why`", guide)
        sent = (ROOT / "docs/how-to/feedback.md").read_text(encoding="utf-8")
        self.assertIn("why it was blocked", sent)


if __name__ == "__main__":
    unittest.main()

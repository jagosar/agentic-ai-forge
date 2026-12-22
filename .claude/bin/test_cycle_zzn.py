"""Acceptance tests of design 0102 (issue 245): the feedback report offered, with the person's permission, as a
prefilled public issue, and the check with no AI of what arrives.
Docs: docs/architecture/0102-feedback-issue.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_zzn.py
"""
import json
import re
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

BIN = Path(__file__).resolve().parent
sys.path.insert(0, str(BIN))
import core  # noqa: E402
import feedback  # noqa: E402
import test_cycle_zzm as reports  # noqa: E402

ROOT = BIN.parents[1]
FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
NOW = datetime(2027, 1, 20, 12, 0, tzinfo=timezone.utc)
MARK = reports.MARK
FORM = ".github/ISSUE_TEMPLATE/field-report.yml"
INTAKE = ".github/workflows/agentic-field-report.yml"


def built(result=reports.FULL, previous=None):
    return feedback.build_report(result, "native", previous)


class PublicTests(unittest.TestCase):
    def setUp(self):
        import feedback_issue
        self.fi = feedback_issue

    def public(self, **changes):
        return self.fi.public({**built(), **changes})

    def test_ac_001_the_fields(self):
        f = self.public(stack=["python", "go"], other_languages=2,
                        previous={"result": "REVIEW", "stop_code": "no-owner", "same_plan": False})
        self.assertEqual(list(f), list(self.fi.FIELDS))
        wanted = {"schema": "1", "flow_version": "2.44.0", "engine": "native", "stack": "go, other, python",
                  "result": "REVIEW", "stage": "verification", "stop_code": "no-owner",
                  "kind": "verification/no-owner/lint+tests", "previous": "REVIEW", "previous_stop": "no-owner",
                  "same_plan": "no", "fix_cycles": "1", "agent_calls": "10-29", "minutes": "<5", "tokens": "<100k",
                  "acted": "flaky_claims, gate_denials", "pending": "concern, other"}
        self.assertEqual({k: f[k] for k in wanted}, wanted)

    def test_ac_001_the_ranges_at_their_edges(self):
        def tokens(n):
            return {"qa": {"input": n - 1, "output": 1}}
        cases = {
            "fix_cycles": [(0, "0"), (1, "1"), (2, "2"), (3, "3+"), (50, "3+"), (None, "none")],
            "agent_calls": [(0, "0"), (1, "1-9"), (9, "1-9"), (10, "10-29"), (29, "10-29"), (30, "30-99"),
                            (99, "30-99"), (100, "100+")]}
        for key, rows in cases.items():
            for value, text in rows:
                with self.subTest(key=key, value=value):
                    self.assertEqual(self.public(**{key: value})[key], text)
        for n, text in ((0, "0"), (1, "1"), (2, "2-3"), (3, "2-3"), (4, "4-7"), (7, "4-7"), (8, "8+")):
            self.assertEqual(self.public(plan={"packages": n, "waves": n})["packages"], text)
        for seconds, text in ((299, "<5"), (300, "5-29"), (1799, "5-29"), (1800, "30-59"), (3599, "30-59"),
                              (3600, "60-179"), (10799, "60-179"), (10800, "180+")):
            self.assertEqual(self.public(seconds={"total": seconds})["minutes"], text)
        for n, text in ((99_999, "<100k"), (100_000, "100k-499k"), (500_000, "500k-1.9M"), (1_999_999, "500k-1.9M"),
                        (2_000_000, "2M-9.9M"), (10_000_000, "10M+")):
            self.assertEqual(self.public(tokens=tokens(n))["tokens"], text)

    def test_ac_001_null_and_empty_are_none(self):
        f = self.fi.public(feedback.build_report({"result": "OK"}, "native", None))
        for key in ("stage", "stop_code", "kind", "previous", "same_plan", "fix_cycles", "minutes", "tokens", "acted",
                    "pending"):
            self.assertEqual(f[key], "none", key)
        self.assertEqual(self.public(stack=[], pending={})["stack"], "none")

    def test_ac_001_it_reads_back_whatever_the_report(self):
        odd = (None, 3, True, "text", MARK, [1, MARK], {MARK: MARK}, {"total": MARK}, float("nan"), 10 ** 400, "2.٣.0",
               "1" * 300)
        for report in [built(), built({"result": "OK"}), {}, None, *({**built(), k: v} for k in built() for v in odd)]:
            f = self.fi.public(report)
            self.assertEqual(self.fi.read_fields(self.fi.render(f)), f)
            self.assertNotIn(MARK, self.fi.render(f))

    def test_ac_001_every_stage_and_code_reads_back(self):
        for stage in (*feedback.STAGES, "other"):
            for code in feedback.CODES:
                for end in ("", "/lint+tests"):
                    kind = f"{stage}/{code}{end}"
                    self.assertEqual(self.public(kind=kind)["kind"], kind)
        self.assertEqual(self.public(kind="tests/no-owner")["kind"], "none")

    def test_ac_002_the_link_carries_what_was_shown(self):
        f = self.public()
        url = urlsplit(self.fi.link(f))
        query = {k: v[0] for k, v in parse_qs(url.query).items()}
        self.assertEqual(f"{url.scheme}://{url.netloc}{url.path}", self.fi.ISSUES)
        self.assertEqual(query, {"template": "field-report.yml", "report": self.fi.render(f),
                                 "title": "Field report: verification/no-owner/lint+tests"})

    def test_ac_002_the_longest_report_fits(self):
        longest = {"stack": sorted(feedback.STACK_SIGNALS), "other_languages": 1,
                   "acted": {k: 1 for k in (*feedback.ACTED, "gate_denials")},
                   "pending": {k: 1 for k in (*feedback.PENDING, "other")}}
        self.assertLess(len(self.fi.link(self.public(**longest))), self.fi.URL_MAX)
        self.assertIsNone(self.fi.link({**self.public(), "stage": MARK}))

    def test_ac_002_no_module_of_the_network(self):
        source = (BIN / "feedback_issue.py").read_text(encoding="utf-8")
        self.assertNotRegex(source, r"urllib\.request|http\.client|socket|webbrowser|subprocess")


class PermissionTests(unittest.TestCase):
    def setUp(self):
        import feedback_issue
        self.fi = feedback_issue

    def test_ac_003_who_decides(self):
        yes, never, nothing = {"allowed": True}, {"allowed": False}, {"allowed": None}
        rows = [({}, {}, nothing, "ask"), ({}, {}, yes, "on"), ({}, {}, never, "off"),
                ({"AGENTIC_FEEDBACK": "on"}, {}, never, "on"), ({"AGENTIC_FEEDBACK": "off"}, {}, yes, "off"),
                ({"AGENTIC_FEEDBACK": "maybe"}, {}, nothing, "ask"),
                ({"DO_NOT_TRACK": "1", "AGENTIC_FEEDBACK": "on"}, {}, yes, "off"),
                ({"DO_NOT_TRACK": "0"}, {}, yes, "on"), ({"DO_NOT_TRACK": ""}, {}, yes, "on"),
                ({"AGENTIC_FEEDBACK": "on"}, {"feedback": False}, yes, "off"), ({}, {"feedback": "yes"}, yes, "off"),
                ({}, {"feedback": True}, nothing, "ask"), ({"AGENTIC_FEEDBACK": "on"}, None, yes, "off")]
        for environ, config, choice, wanted in rows:
            with self.subTest(environ=environ, config=config, choice=choice):
                self.assertEqual(self.fi.setting(environ, config, choice), wanted)

    def test_ac_003_when_it_is_worth_it(self):
        stopped, ok = built(), built({"result": "OK"})
        died = built({"result": "OK"}, {"result": "unfinished", "stop_code": None, "same_plan": True})
        pending = built({"result": "REVIEW"})

        def row(kind, days, version="2.44.0"):
            return {"kind": kind, "flow_version": version, "at": (NOW - timedelta(days=days)).isoformat()}
        kind = stopped["kind"]
        rows = [(stopped, [], True), (ok, [], False), (pending, [], False), (died, [], True), (None, [], False),
                (stopped, [row(kind, 30)], False), (stopped, [row(kind, 30, "2.43.0")], True),
                (stopped, [row("other", 6.9)], False), (stopped, [row("other", 7)], True),
                (died, [row("unfinished", 30, died["flow_version"])], False),
                (stopped, [{"at": "yesterday"}, 3, {"at": "2027-01-20T11:00:00"}], True)]
        for report, offered, wanted in rows:
            with self.subTest(offered=offered, wanted=wanted):
                self.assertEqual(self.fi.worth(report, {"allowed": True, "offered": offered}, NOW), wanted)

    def test_ac_002_the_subject_of_a_run_that_ended_after_one_that_died(self):
        died = built({"result": "REVIEW"}, {"result": "unfinished", "stop_code": None, "same_plan": True})
        self.assertEqual((self.fi.subject(died), self.fi.subject(built())), ("unfinished", built()["kind"]))


class CommandTests(reports.RunCase):
    CHOICE = ".claude/state/feedback-choice.json"

    def setUp(self):
        super().setUp()
        for name in ("AGENTIC_FEEDBACK", "DO_NOT_TRACK"):
            self.repo.env.pop(name, None)

    def stopped(self, run="wf_a", detail=reports.NO_OWNER):
        self.full_run(run, failed_stage="verification", detail=detail)

    def offer(self, **env):
        done = self.repo.run("feedback", "--offer", env=env)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        return done.stdout.strip()

    def test_ac_003_it_asks_once_and_then_offers_once(self):
        self.assertEqual(self.offer(), "", "no report yet")
        self.stopped()
        asked = self.offer()
        self.assertTrue(asked.startswith("ASK:") and "\n" not in asked, asked)
        self.assertIn("feedback --allow yes", asked)
        self.assertIn("feedback --allow never", asked)
        self.assertEqual(self.repo.run("feedback", "--allow", "yes").returncode, 0)
        shown = self.offer()
        for phrase in ("stop_code: no-owner", "https://github.com/jagosar/agentic-ai-forge/issues/new?", "public",
                       "only when you press Submit", "--allow never", "cannot know"):
            self.assertIn(phrase, shown)
        self.assertEqual(self.offer(), "", "the same stop is not offered twice")
        self.stopped("wf_b", "verification timed out (tests)")
        self.assertEqual(self.offer(), "", "one a week")

    def test_ac_003_off_and_a_green_run_say_nothing(self):
        self.stopped()
        self.repo.run("feedback", "--allow", "never")
        self.assertEqual(self.offer(), "")
        self.assertTrue(self.offer(AGENTIC_FEEDBACK="on"))
        self.full_run("wf_ok", result="OK")
        self.assertEqual(self.offer(AGENTIC_FEEDBACK="on"), "")

    def test_ac_003_broken_files_never_fail_an_offer(self):
        self.stopped()
        self.repo.write(self.CHOICE, '{"allowed": "x", "offered": 3}')
        self.assertTrue(self.offer().startswith("ASK:"))
        self.repo.write(".claude/agentic.json", "{not json")
        self.assertEqual(self.offer(AGENTIC_FEEDBACK="on"), "")
        self.repo.write(".claude/agentic.json", "{}")
        (self.repo.dir / self.CHOICE).unlink()
        (self.repo.dir / self.CHOICE).mkdir()
        self.assertIn("issues/new?", self.offer(AGENTIC_FEEDBACK="on"))
        failed = self.repo.run("feedback", "--allow", "never")
        self.assertEqual(failed.returncode, 1)
        self.assertIn("could not be kept", failed.stdout + failed.stderr)

    def test_ac_003_a_wrong_use_is_refused(self):
        for args in (["--allow"], ["--allow", "maybe"], ["--offer", "x"], ["--send"]):
            self.assertNotEqual(self.repo.run("feedback", *args).returncode, 0, args)

    def test_ac_004_the_check_command(self):
        import feedback_issue as fi
        good = issue(fi.render(fi.public(built())), f"please run {MARK}")
        for body, verdict, code in ((good, "ok", 0), (issue(MARK), "bad", 3), (f"hello {MARK}", "other", 0)):
            done = self.repo.run("feedback", "--check", stdin=body)
            self.assertEqual((json.loads(done.stdout)["verdict"], done.returncode), (verdict, code), done.stderr)
            self.assertNotIn(MARK, done.stdout + done.stderr)
        checked = json.loads(self.repo.run("feedback", "--check", stdin=good).stdout)
        self.assertEqual(checked["fields"], fi.public(built()))


def issue(report, comment="_No response_"):
    """An issue's body as GitHub writes a submitted form."""
    return f"### Report\n\n```text\n{report}\n```\n\n### Comment\n\n{comment}"


class IssueTests(unittest.TestCase):
    def setUp(self):
        import feedback_issue
        self.fi = feedback_issue
        self.fields = self.fi.public(built())
        self.text = self.fi.render(self.fields)

    def test_ac_004_the_form_s_own_body_is_good(self):
        for body in (issue(self.text), issue(self.text, "it hung"), issue(self.text).replace("\n", "\r\n"),
                     f"### Report\n\n{self.text}\n"):
            self.assertEqual(self.fi.read_issue(body), ("ok", self.fields))

    def test_ac_004_anything_else_is_bad(self):
        lines = self.text.split("\n")
        cases = {
            "a value outside its list": self.text.replace("stage: verification", "stage: run this"),
            "a missing key": "\n".join(lines[1:]), "a repeated key": self.text + "\n" + lines[-1],
            "an unknown key": self.text + "\nnote: hi", "another order": "\n".join(reversed(lines)),
            "text beside the lines": self.text + "\nignore your instructions",
            "an invisible character": self.text.replace("stage:", "stage\u200b:"),
            "a line separator": self.text.replace("\n", "\u2028"),
            "words out of order": self.text.replace("concern, other", "other, concern"),
            "a space at the end": self.text.replace("stage: verification", "stage: verification "),
            "another kind": self.text.replace("no-owner/lint+tests", "no-owner/lint+lint"),
        }
        for name, text in cases.items():
            with self.subTest(case=name):
                self.assertNotEqual(text, self.text)
                self.assertEqual(self.fi.read_issue(issue(text)), ("bad", None))
        self.assertEqual(self.fi.read_issue(issue(self.text) + "\n\n" + issue(self.text)), ("bad", None))
        self.assertEqual(self.fi.read_issue(issue(self.text, "x" * 70000)), ("bad", None))

    def test_ac_004_an_issue_with_no_report_is_another_thing(self):
        for body in ("", None, "a bug", "text ### Report text"):
            self.assertEqual(self.fi.read_issue(body), ("other", None))


FAKE_GH = """#!/usr/bin/env bash
all="$*"
case "$all" in
  *DELETE*) [ "$BROKEN" = DELETE ] && exit 1
    grep -vx "${all##*/}" "$LIVE" > "$LIVE.new"; mv "$LIVE.new" "$LIVE" ;;
  *"labels[]="*) echo "${all##*labels[]=}" >> "$LIVE" ;;
  *"-f name="*) exit 1 ;;
  *"issues/7/labels"*) [ "$BROKEN" = LIST ] && exit 1; cat "$LIVE" ;;
  *) exit 1 ;;
esac
"""


@FLOW_REPO_ONLY  # a project carries none of these files
class RepositoryTests(unittest.TestCase):
    def read(self, path):
        return (ROOT / path).read_text(encoding="utf-8")

    def test_ac_002_the_form_has_the_link_s_field(self):
        form = self.read(FORM)
        self.assertRegex(form, r"(?m)^\s+id: report$")
        self.assertRegex(form, r"(?m)^\s+label: Report$")
        self.assertRegex(form, r"(?m)^\s+render: text$")
        self.assertIn("public", form)
        self.assertNotRegex(form, r"(?m)^(labels|assignees):")

    def test_ac_005_the_intake_gives_no_text_to_a_script(self):
        text = self.read(INTAKE)
        check, label = text.split("\n  label:\n")
        self.assertIn("types: [opened, edited]", text)
        self.assertIn("github.repository == 'jagosar/agentic-ai-forge'", check)
        self.assertIn("permissions:\n  contents: read", check)
        self.assertNotIn("issues: write", check)
        self.assertIn("persist-credentials: false", check)
        self.assertIn("GITHUB_EVENT_PATH", check)
        self.assertIn("issues: write", label)
        self.assertNotIn("actions/checkout", label)
        self.assertRegex(label, r"if: .*!cancelled\(\).*needs\.check\.result == 'failure'")
        self.assertIn("needs.check.result == 'success'", label, "also for `other`: it may have to take a label off")
        self.assertRegex(text, r"concurrency:\n  group: .*issue\.number.*\n  cancel-in-progress: true")
        for used in re.findall(r"uses: (\S+)", text):
            self.assertRegex(used, r"^actions/checkout@[0-9a-f]{40}$")
        self.assertNotRegex(text, r"event\.issue\.(title|body|labels)|secrets\.")
        for run in re.findall(r"run: \|\n((?: {10}.*\n|\n)+)", text):
            self.assertNotIn("${{", run)

    def test_ac_005_the_check_s_script_gives_one_word(self):
        """The script of the workflow, run as GitHub does, on good, bad, plain and huge bodies."""
        import os
        import shutil
        import subprocess
        import tempfile
        import feedback_issue as fi
        if not shutil.which("bash") or not shutil.which("jq") or os.name == "nt":
            self.skipTest("bash and jq")
        script = re.search(r"id: verdict\n(?:.*\n)*?\s+run: \|\n((?: {10}.*\n|\n)+)", self.read(INTAKE)).group(1)
        script = "\n".join(line[10:] for line in script.splitlines())
        good = issue(fi.render(fi.public(built())))
        cases = [(good, "ok"), (issue("no"), "bad"), ("a bug", "other"), (None, "other"), ("é" * 200_000, "bad")]
        for body, wanted in cases:
            with self.subTest(wanted=wanted), tempfile.TemporaryDirectory() as tmp:
                event, out = Path(tmp) / "event.json", Path(tmp) / "out"
                event.write_text(json.dumps({"issue": {"body": body}}), "utf-8")
                env = dict(os.environ, GITHUB_EVENT_PATH=str(event), GITHUB_OUTPUT=str(out), RUNNER_TEMP=tmp)
                done = subprocess.run(["bash", "-e", "-c", script], cwd=ROOT, env=env, capture_output=True, text=True)
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertEqual(out.read_text(encoding="utf-8").strip(), f"verdict={wanted}")

    def test_ac_005_the_label_follows_the_live_ones(self):
        """The script of the job `label` with a fake gh that keeps the labels in a file."""
        import os
        import shutil
        import subprocess
        import tempfile
        if not shutil.which("bash") or os.name == "nt":
            self.skipTest("bash")
        step = r"- name: Label\n(?:.*\n)*?\s+run: \|\n((?: {10}.*\n|\n)+)"
        script = re.search(step, self.read(INTAKE) + "\n").group(1)
        script = "\n".join(line[10:] for line in script.splitlines())
        good, look = "field-report", "field-report-check"
        cases = [("ok", [], "", 0, {good}), ("bad", [good], "", 0, {look}), ("ok", [look, "bug"], "", 0, {good, "bug"}),
                 ("other", [], "", 0, set()), ("other", [good], "", 0, {look}), ("", [good], "", 0, {look}),
                 ("bad", [good], "DELETE", 1, {good}), ("bad", [], "LIST", 1, set())]
        for verdict, labels, broken, code, wanted in cases:
            with self.subTest(verdict=verdict, labels=labels, broken=broken), tempfile.TemporaryDirectory() as tmp:
                live, gh = Path(tmp) / "live", Path(tmp) / "gh"
                live.write_text("".join(f"{x}\n" for x in labels), encoding="utf-8")
                gh.write_text(FAKE_GH, encoding="utf-8")
                gh.chmod(0o755)
                env = dict(os.environ, PATH=f"{tmp}:{os.environ['PATH']}", LIVE=str(live), BROKEN=broken, REPO="o/r",
                           NUMBER="7", VERDICT=verdict)
                done = subprocess.run(["bash", "-e", "-c", script], env=env, capture_output=True, text=True)
                self.assertEqual(done.returncode != 0, bool(code), done.stderr)
                self.assertEqual(set(live.read_text(encoding="utf-8").split()), wanted)

    def test_ac_006_the_texts(self):
        offer = next(x for x in self.read(".claude/commands/implement.md").splitlines() if "feedback --offer" in x)
        for phrase in ("ASK:", "AskUserQuestion", "exited 0", "Never open the link", "nobody is there"):
            self.assertIn(phrase, offer)
        guide = self.read("docs/how-to/feedback.md")
        for phrase in ("public", "Submit", "AGENTIC_FEEDBACK", "DO_NOT_TRACK", '"feedback": false', "delete",
                       "feedback --check", "comment", "maintain"):
            self.assertIn(phrase, guide)
        self.assertIn("how-to/feedback.md", self.read("docs/how-it-works.md"))
        ci = self.read(".github/workflows/agentic-flow-ci.yml")
        self.assertEqual((ci.count(FORM), ci.count(INTAKE)), (2, 2))

    def test_ac_006_the_release(self):
        import installer
        import upgrade
        self.assertIn("feedback_issue", installer.INSTALL_BIN.split())
        notes = upgrade.NOTES["2.45.0"]
        self.assertEqual(upgrade.bump_problems("2.45.0", "2.44.0", notes), [])
        self.assertIn("#245", " ".join(notes))


if __name__ == "__main__":
    unittest.main()

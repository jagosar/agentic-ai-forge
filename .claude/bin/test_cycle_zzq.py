"""Acceptance tests of design 0106 (issue 352, lot 5's remainder): the file of known problems a release carries, what
the flow says of a stop it knows, and the feedback offer at the end of a fallback run a person started.
Docs: docs/architecture/0106-known-problems.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_zzq.py
"""
import io
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

BIN = Path(__file__).resolve().parent
sys.path.insert(0, str(BIN))
import core  # noqa: E402
import feedback_issue  # noqa: E402
import installer  # noqa: E402
import run_history  # noqa: E402
import test_cycle_zzm as reports  # noqa: E402
import test_install  # noqa: E402
import upgrade_notes  # noqa: E402
from upgrade import version_key  # noqa: E402

try:
    import known_problems as kp
except ImportError:  # before the design is implemented: the tests fail, none errors at import
    kp = None

ROOT = BIN.parents[1]
FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
FILE = ".claude/workflows/known-problems.json"
BLOCKED = {"fingerprint": "fix wave/fix-blocked", "issue": 338, "status": "fixed", "fixed_in": "2.45.1"}
NO_OWNER = {"fingerprint": "verification/no-owner", "issue": 347, "status": "fixed", "fixed_in": "2.46.0"}
OPEN = {"fingerprint": "wave/wave-blocked", "issue": 900, "status": "open"}
ENTRIES = [BLOCKED, NO_OWNER, OPEN]
KIND = "verification/no-owner/types"


def content(*entries):
    return {"schema": 1, "problems": list(entries)}


class Terminal(io.StringIO):
    def isatty(self):
        if self.closed:
            raise ValueError("I/O operation on closed file")
        return True


class FileTests(unittest.TestCase):
    def test_ac_001_a_good_file_and_the_bad_ones(self):
        self.assertEqual(kp.file_problems(content(*ENTRIES)), [])
        self.assertEqual(kp.file_problems(content()), [])
        bad = [dict(BLOCKED, note="x"), {k: v for k, v in BLOCKED.items() if k != "fixed_in"},
               dict(OPEN, fixed_in="2.45.1"), dict(BLOCKED, fingerprint="my-project/thing"),
               dict(BLOCKED, fingerprint="none"), dict(BLOCKED, issue=0), dict(BLOCKED, issue=True),
               dict(BLOCKED, issue="338"), dict(BLOCKED, status="closed"), dict(BLOCKED, fixed_in="soon"),
               dict(BLOCKED, fixed_in="2.45.1.0"), "text"]
        for entry in bad:
            with self.subTest(entry=entry):
                self.assertTrue(kp.file_problems(content(entry)))
        self.assertTrue(kp.file_problems(content(BLOCKED, dict(BLOCKED))), "the same entry twice")
        for data in ([], {"schema": 2, "problems": []}, {"schema": 1}, {"schema": 1, "problems": {}}, None):
            with self.subTest(data=data):
                self.assertTrue(kp.file_problems(data))

    def test_ac_001_load_never_raises(self):
        with self.subTest("missing"):
            self.assertEqual(kp.load(Path("/nonexistent/place")), [])
        repo = test_install.Path(test_install.tempfile.mkdtemp(prefix="known-"))
        self.addCleanup(test_install.shutil.rmtree, repo, True)
        (repo / ".claude/workflows").mkdir(parents=True)
        for text, wanted in (("{not json", []), (json.dumps(content(dict(BLOCKED, note=1))), []),
                             (json.dumps(content(BLOCKED)), [BLOCKED])):
            (repo / FILE).write_text(text, encoding="utf-8")
            self.assertEqual(kp.load(repo), wanted)

    @FLOW_REPO_ONLY  # it reads this repository's release files
    def test_ac_001_the_repositorys_file_is_true_to_the_notes(self):
        data = json.loads((ROOT / FILE).read_text(encoding="utf-8"))
        self.assertEqual(kp.file_problems(data), [])
        self.assertIn(BLOCKED, data["problems"])
        self.assertIn(NO_OWNER, data["problems"])
        self.assertIn("known_problems", installer.INSTALL_BIN.split())
        version = json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))["version"]
        for entry in data["problems"]:
            if entry["status"] != "fixed":
                continue
            with self.subTest(issue=entry["issue"]):
                notes = upgrade_notes.NOTES.get(entry["fixed_in"]) or []
                self.assertTrue(any(f"#{entry['issue']}" in note for note in notes), "no note names the issue")
                self.assertLessEqual(version_key(entry["fixed_in"]), version_key(version))


class CompareTests(unittest.TestCase):
    def advice(self, kind, version):
        return [(k["issue"], k["advice"]) for k in kp.known(kind, version, ENTRIES)]

    def test_ac_002_the_advice_by_version(self):
        self.assertEqual(self.advice(KIND, "2.45.0"), [(347, "upgrade")])
        for version in ("2.46.0", "2.47.1", "dev", "other", None):
            with self.subTest(version=version):
                self.assertEqual(self.advice(KIND, version), [(347, "again")])
        self.assertEqual(self.advice("verification/no-owner", "2.45.1"), [(347, "upgrade")])
        for version in ("2.0.0", "dev"):
            self.assertEqual(self.advice("wave/wave-blocked", version), [(900, "open")])
        self.assertEqual(kp.known(KIND, "2.45.0", ENTRIES),
                         [{"issue": 347, "status": "fixed", "fixed_in": "2.46.0", "advice": "upgrade"}])
        self.assertEqual(kp.known("wave/wave-blocked", "2.45.0", ENTRIES),
                         [{"issue": 900, "status": "open", "fixed_in": None, "advice": "open"}])

    def test_ac_002_what_does_not_match(self):
        for kind in ("verification/no-owner-x", "verification", "no-owner", "verification/no-ownerx/types", None, 7,
                     "", ["verification/no-owner"]):
            with self.subTest(kind=kind):
                self.assertEqual(kp.known(kind, "2.45.0", ENTRIES), [])
                self.assertEqual(kp.lines(kind, "2.45.0", ENTRIES), [])

    def test_ac_002_the_sentences(self):
        self.assertEqual(kp.lines(KIND, "2.45.0", ENTRIES), [
            "A cause of this kind of stop was fixed in 2.46.0 (issue #347); this report comes from 2.45.0, before "
            "that fix."])
        self.assertEqual(kp.lines(KIND, "2.47.1", ENTRIES), [
            "A cause of this kind of stop was fixed in 2.46.0 (issue #347), and it stopped again on 2.47.1: another "
            "cause, or a fix that did not hold."])
        self.assertIn("stopped again on this copy of the flow:", kp.lines(KIND, "dev", ENTRIES)[0])
        self.assertEqual(kp.lines("wave/wave-blocked", "2.45.0", ENTRIES),
                         ["This kind of stop is known (issue #900, not fixed yet)."])

    def test_ac_005_what_an_upgrade_fixes(self):
        def report(kind, version):
            return {"kind": kind, "flow_version": version}
        old = [report("fix wave/fix-blocked", "2.44.0")]
        line = ("this upgrade fixes a cause of a stop this repository had on 2.44.0 (issue #338, fixed in 2.45.1)")
        self.assertEqual(kp.fixed_by_upgrade(old, "2.44.0", "2.46.0", ENTRIES), [line])
        self.assertEqual(kp.fixed_by_upgrade(old * 3, None, "2.46.0", ENTRIES), [line], "each entry once")
        both = old + [report("fix wave/fix-blocked", "2.45.0"), report(KIND, "2.45.1"), "text", None, {}]
        self.assertEqual(kp.fixed_by_upgrade(both, "2.43.0", "2.46.0", ENTRIES), [
            line.replace("2.44.0", "2.45.0"),
            "this upgrade fixes a cause of a stop this repository had on 2.45.1 (issue #347, fixed in 2.46.0)"])
        nothing = [(old, "2.46.0", "2.47.0", "the previous version already had it"),
                   (old, "2.44.0", "2.45.0", "the new version does not have it yet"),
                   (old, "2.44.0", "dev", "the new version is no version"),
                   ([report("fix wave/fix-blocked", "2.45.1")], "2.44.0", "2.46.0", "fixed in the report's version"),
                   ([report("fix wave/fix-blocked", "dev")], "2.44.0", "2.46.0", "a report of no version"),
                   ([report("wave/wave-blocked", "2.44.0")], "2.44.0", "2.46.0", "an open entry"),
                   ([report(None, "2.44.0")], "2.44.0", "2.46.0", "a run that did not stop")]
        for kept, before, after, why in nothing:
            with self.subTest(why=why):
                self.assertEqual(kp.fixed_by_upgrade(kept, before, after, ENTRIES), [])


class CommandTests(reports.RunCase):
    """The commands, in a repository of their own. Its file of known problems is a copy of this repository's."""

    def setUp(self):
        super().setUp()
        for name in ("AGENTIC_FEEDBACK", "DO_NOT_TRACK"):
            self.repo.env.pop(name, None)

    def known(self, *entries):
        self.repo.write(FILE, json.dumps(content(*entries)))

    def stopped(self, run="wf_a"):
        self.full_run(run, failed_stage="verification", detail=reports.NO_OWNER)

    def offer(self, **env):
        done = self.repo.run("feedback", "--offer", env=env)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        return done.stdout.strip()

    def later(self):
        """A fix this flow knows, in a version after the report's."""
        self.known(dict(NO_OWNER, fixed_in="99.0.0"))

    def test_ac_003_the_report_ends_with_what_is_known(self):
        self.stopped()
        self.known(NO_OWNER, OPEN)
        shown = self.repo.run("feedback").stdout
        self.assertIn("- stop_code: no-owner", shown)
        self.assertTrue(shown.rstrip().endswith("or a fix that did not hold."), shown)
        self.assertIn("\n\nA cause of this kind of stop was fixed in 2.46.0 (issue #347)", shown)
        as_json = json.loads(self.repo.run("feedback", "--json").stdout)
        self.assertNotIn("known", as_json)
        self.known()
        self.assertNotIn("A cause of", self.repo.run("feedback").stdout)

    def test_ac_003_a_stop_from_before_a_known_fix_is_not_offered(self):
        self.stopped()
        self.later()
        for state in ("ask", "on"):
            with self.subTest(state=state):
                shown = self.offer()
                self.assertTrue(shown.startswith("A cause of this kind of stop was fixed in 99.0.0 (issue #347)"))
                self.assertNotIn("https://", shown)
                self.assertNotIn("ASK:", shown)
                self.repo.run("feedback", "--allow", "yes")
        choice = json.loads((self.repo.dir / ".claude/state/feedback-choice.json").read_text(encoding="utf-8"))
        self.assertEqual(choice["offered"], [], "nothing was offered, so nothing is noted")
        self.repo.run("feedback", "--allow", "never")
        self.assertEqual(self.offer(), "", "off says nothing")

    def test_ac_003_a_known_stop_that_happens_again_is_offered_with_its_sentence(self):
        self.stopped()
        self.known(NO_OWNER, dict(OPEN, fingerprint="verification/no-owner"))
        self.assertTrue(self.offer().startswith("ASK:"))
        self.repo.run("feedback", "--allow", "yes")
        shown = self.offer()
        self.assertIn("https://github.com/jagosar/agentic-ai-forge/issues/new?", shown)
        self.assertIn("it stopped again on", shown)
        self.assertIn("This kind of stop is known (issue #900, not fixed yet).", shown)
        self.assertLess(shown.index("stopped again"), shown.index("Where it goes"))

    def test_ac_003_a_broken_file_costs_only_its_sentences(self):
        self.stopped()
        self.repo.write(FILE, "{not json")
        self.repo.run("feedback", "--allow", "yes")
        self.assertIn("https://github.com/", self.offer())
        self.assertEqual(self.repo.run("feedback").returncode, 0)

    def test_ac_004_check_says_what_is_known(self):
        self.known(NO_OWNER)
        fields = feedback_issue.public(dict(reports_built(), flow_version="2.45.0"))
        body = "### Report\n\n```text\n" + feedback_issue.render(fields) + "\n```\n"
        checked = json.loads(self.repo.run("feedback", "--check", stdin=body).stdout)
        self.assertEqual(checked["verdict"], "ok")
        self.assertEqual(checked["known"],
                         [{"issue": 347, "status": "fixed", "fixed_in": "2.46.0", "advice": "upgrade"}])
        self.known()
        self.assertNotIn("known", json.loads(self.repo.run("feedback", "--check", stdin=body).stdout))
        self.known(NO_OWNER)
        for other in ("### Report\n\nnonsense\n", "an ordinary issue"):
            answer = json.loads(self.repo.run("feedback", "--check", stdin=other).stdout)
            self.assertEqual(sorted(answer), ["verdict"])


def reports_built():
    import feedback
    return feedback.build_report(reports.FULL, "native", None)


class TerminalTests(unittest.TestCase):
    def test_ac_006_somebody_is_there_only_at_a_terminal(self):
        tty, pipe = Terminal(), io.StringIO()
        self.assertTrue(feedback_issue.attended({}, tty, tty))
        self.assertTrue(feedback_issue.attended({"CI": ""}, tty, tty))
        for environ, stdin, stdout in (({}, pipe, tty), ({}, tty, pipe), ({"CI": "true"}, tty, tty),
                                       ({"CI": "1"}, tty, tty), ({}, object(), tty), ({}, tty, None)):
            with self.subTest(environ=environ):
                self.assertFalse(feedback_issue.attended(environ, stdin, stdout))
        closed = Terminal()
        closed.close()
        self.assertFalse(feedback_issue.attended({}, closed, tty), "a closed stream is no terminal")

    def test_ac_006_the_offer_is_printed_only_then(self):
        out = io.StringIO()
        with mock.patch.object(feedback_issue, "offer", return_value="THE OFFER"), mock.patch("sys.stdout", out):
            with mock.patch.object(feedback_issue, "attended", return_value=False):
                feedback_issue.terminal_offer()
            self.assertEqual(out.getvalue(), "")
            with mock.patch.object(feedback_issue, "attended", return_value=True):
                feedback_issue.terminal_offer()
            self.assertEqual(out.getvalue(), "THE OFFER\n")
        with mock.patch.object(feedback_issue, "attended", return_value=True), \
                mock.patch.object(feedback_issue, "offer", side_effect=OSError("gone")):
            feedback_issue.terminal_offer()  # never raises
        with mock.patch.object(feedback_issue, "attended", return_value=True), \
                mock.patch.object(feedback_issue, "offer", return_value=""), \
                mock.patch("sys.stdout", io.StringIO()) as o:
            feedback_issue.terminal_offer()
            self.assertEqual(o.getvalue(), "")

    def test_ac_006_only_the_fallbacks_record_asks_for_it(self):
        import feedback
        result = {"result": "REVIEW", "run_id": "r1"}
        for engine, path, wanted in (("fallback", "a/report.json", 1), ("fallback", None, 0),
                                     (None, "a/report.json", 0), ("native", "a/report.json", 0)):
            with self.subTest(engine=engine, path=path), mock.patch.object(feedback, "record", return_value=path), \
                    mock.patch.object(run_history, "keep_result"), mock.patch("builtins.open", mock.mock_open()), \
                    mock.patch.object(run_history.HISTORY.parent.__class__, "mkdir"), \
                    mock.patch.object(feedback_issue, "terminal_offer") as offered:
                self.assertEqual(run_history.record(result, engine=engine) if engine else run_history.record(result),
                                 path)
                self.assertEqual(offered.call_count, wanted)

    def test_ac_006_the_fallback_still_ends_with_its_result(self):
        source = (BIN / "launch.py").read_text(encoding="utf-8")
        record, result = source.index('run_history.record(result, engine="fallback")'), source.rindex('print("RESULT:"')
        self.assertLess(record, result)


class InstallTests(test_install.InstallCase):
    def upgraded(self, old, report):
        test_install.write(self.src, {".claude-plugin/plugin.json": json.dumps(
            {"name": "agentic-flow", "version": "2.46.0"}), FILE: json.dumps(content(*ENTRIES))})
        target = self.target({".claude/agentic-install.json": json.dumps({"version": old, "files": {}}),
                              ".claude/state/feedback/wf_a.json": json.dumps(report),
                              ".claude/state/feedback/broken.json": "{not json"})
        done = self.install(target, "--dry-run")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        return done.stdout

    def test_ac_005_an_upgrade_says_what_it_fixes_here(self):
        out = self.upgraded("2.44.0", {"kind": "fix wave/fix-blocked", "flow_version": "2.44.0"})
        self.assertIn("fixed for you:\n  - this upgrade fixes a cause of a stop this repository had on 2.44.0 "
                      "(issue #338, fixed in 2.45.1)", out)

    def test_ac_005_no_heading_with_nothing_to_say(self):
        out = self.upgraded("2.46.0", {"kind": "fix wave/fix-blocked", "flow_version": "2.44.0"})
        self.assertNotIn("fixed for you", out)


@FLOW_REPO_ONLY  # they read this repository's notes and guides
class TextTests(unittest.TestCase):
    def read(self, rel):
        return (ROOT / rel).read_text(encoding="utf-8")

    def test_ac_007_the_notes(self):
        notes = [n for n in upgrade_notes.NOTES["2.46.0"] if n.startswith("feat: ")]
        self.assertTrue(any("known problems" in n for n in notes), notes)
        self.assertTrue(any("run-pipeline" in n and "terminal" in n for n in notes), notes)

    def test_ac_007_the_guides(self):
        guide = self.read("docs/how-to/feedback.md")
        self.assertIn("## Known problems", guide)
        section = guide.split("## Known problems")[1].split("\n## ")[0]
        for phrase in ("known-problems.json", "a cause of", "`known`", "fixed for you"):
            self.assertIn(phrase, section)
        self.assertIn("run-pipeline", guide)
        self.assertIn("feedback --offer", guide)
        self.assertNotRegex(guide, r"\b\d+\.\d+\.\d+\b", "a guide names no version")
        self.assertIn("known-problems.json", self.read("docs/how-to/plugin.md"))
        entry = next(x for x in self.read("docs/how-it-works.md").splitlines()
                     if x.startswith("- **Feedback report:**"))
        self.assertIn("known-problems.json", entry)
        self.assertIn("nothing is sent", entry)


if __name__ == "__main__":
    unittest.main()

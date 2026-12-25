"""Acceptance tests of design 0101 (issue 245): after every saved run, green, stopped or failed, a local report of facts
with nothing of the project in it, a fixed code for each stop, and how the run before ended.
Docs: docs/architecture/0101-feedback-report.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_zzm.py
"""
import ast
import json
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

BIN = Path(__file__).resolve().parent
sys.path.insert(0, str(BIN))
import core  # noqa: E402
import run_history  # noqa: E402
from test_agentic import MANIFEST, Repo  # noqa: E402

ROOT = BIN.parents[1]
FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
NO_OWNER = "a verification phase fails and no work package owns the failure (see verification)"
HOOKS_DEAD = "the guardrail hook is not running: x"
FIX_BLOCKED = "the fix ended with blockers or writes outside ownership"
MARK = "secretmark"
ENGINES = ("pipeline.py", "pipeline_parts.py", "pipeline_repair.py", "owner_change.py")
FULL = {
    "result": "REVIEW", "failed_stage": "verification", "detail": NO_OWNER, "flow_version": "2.44.0",
    "stop_class": "project", "fix_cycles": 1, "agent_calls": 12,
    "verifications": {"mode": "scoped-until-final", "full": 1, "scoped": 2},
    "work_packages": {"WP-01": {"status": "DONE"}, "WP-02": {"status": "BLOCKED"}, "WP-03": {"status": "DONE"}},
    "verification": {"phases": [{"name": "tests", "status": "regression", "passed": False},
                                {"name": "lint", "status": "fails", "passed": False},
                                {"name": "build", "status": "ok", "passed": True}]},
    "review": {"spec": {"confirmed": [{}, {}], "refuted": [{}], "advisory": []},
               "standards": {"confirmed": [], "refuted": [], "advisory": [{}]}, "confirmed": [{}, {}]},
    "review_cost": {"groups": [{"wps": 2, "lines": 10}], "calls": 5},
    "qa": {"status": "FAIL", "defects": [{}]}, "gate_denials": {"WP-01": 2, "WP-02": 1}, "flaky_claims": [{}],
    "handed_over": [], "pending": [{"type": "concern"}, {"type": "concern"}, {"type": "brand new"}],
    "timings": {"seconds": 90.5, "steps": [{"step": "verify", "runs": 2, "seconds": 60.0}],
                "commands": [{"command": "run-tests", "runs": 2, "cached": 1, "repeats": 1, "seconds": 50.0},
                             {"command": "odd", "runs": 1, "cached": 0, "repeats": 0, "seconds": 2.0}]},
    "usage": {"by_agent": [
        {"agent": "implementer", "input": 10, "output": 5, "cache_read": 3, "cache_write": 2},
        {"agent": "implementer", "input": 1, "output": 1, "cache_read": 0, "cache_write": 0},
        {"agent": "my-own-agent", "input": 7, "output": 1, "cache_read": 0, "cache_write": 0}]},
}


def marked(value):
    """The value with every string and key replaced by a mark, whatever its depth."""
    if isinstance(value, dict):
        return {f"{MARK}-{k}": marked(v) for k, v in value.items()}
    if isinstance(value, list):
        return [marked(v) for v in value]
    return f"/home/{MARK}/x.py" if isinstance(value, str) else value


def kept_keys_marked(value):
    """The same, with its keys kept, so the marks sit where the report looks."""
    if isinstance(value, dict):
        return {k: kept_keys_marked(v) for k, v in value.items()}
    if isinstance(value, list):
        return [kept_keys_marked(v) for v in value]
    return f"/home/{MARK}/x.py" if isinstance(value, str) else value


class RunCase(unittest.TestCase):
    manifest = MANIFEST

    def setUp(self):
        self.repo = Repo(self.manifest)
        self.addCleanup(self.repo.cleanup)

    def start(self):
        return self.repo.run("pipeline-plan")

    def work(self):
        with open(self.repo.dir / ".claude/state/commands.jsonl", "a", encoding="utf-8") as log:
            log.write(json.dumps({"at": 1.0, "step": "open-stage", "seconds": 1.0}) + "\n")

    def save(self, run, **result):
        self.repo.write(".agentic-result.json", json.dumps({"result": "REVIEW", **result}))
        done = self.repo.run("save-result", ".agentic-result.json", *(["--run", run] if run else []))
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        return done.stdout

    def full_run(self, run, **result):
        self.start()
        self.work()
        return self.save(run, **result)

    def edit_plan(self):
        plan = self.repo.dir / "architecture.md"
        plan.write_text(plan.read_text(encoding="utf-8") + "\nedited\n", encoding="utf-8")

    def reports(self):
        return {p.name: json.loads(p.read_text(encoding="utf-8"))
                for p in (self.repo.dir / ".claude/state/feedback").glob("*.json")}

    def report(self, name):
        return self.reports()[f"{name}.json"]


class SavedRunTests(RunCase):
    def test_ac_001_every_saved_run_leaves_a_report(self):
        self.full_run("wf_ok", result="OK")
        self.full_run("wf_fix", failed_stage="fix wave 2", detail=FIX_BLOCKED)
        self.full_run("wf_ver", failed_stage="verification", detail=NO_OWNER)
        out = self.full_run("wf_open")
        got = {n: (r["result"], r["stage"], r["stop_code"], r["engine"]) for n, r in self.reports().items()}
        self.assertEqual(got, {"wf_ok.json": ("OK", None, None, "native"),
                               "wf_fix.json": ("REVIEW", "fix wave", "fix-blocked", "native"),
                               "wf_ver.json": ("REVIEW", "verification", "no-owner", "native"),
                               "wf_open.json": ("REVIEW", None, "open-items", "native")})
        self.assertIn("feedback report: `agentic.py feedback`", out)
        self.assertTrue(out.strip().endswith("[stop: project]"), out)

    def test_ac_001_a_result_saved_again_replaces_its_report_under_another_id_too(self):
        self.full_run("wf_a", result="OK")
        self.save("wf_b", result="OK")
        self.assertEqual(list(self.reports()), ["wf_a.json"])

    def test_ac_001_an_odd_run_id_never_names_a_file(self):
        self.start()
        code = ("import run_history\nrun_history.record({'result': 'OK', 'run_id': '../../escape'})")
        self.py(code)
        self.assertEqual(list(self.reports()), ["no-id.json"])
        self.assertFalse(list(self.repo.dir.glob("**/escape*")))

    def test_ac_001_the_newest_stay_and_the_fallback_says_so(self):
        self.py("import feedback, run_history\nfor n in range(feedback.KEPT + 3):\n    feedback.start()\n"
                "    run_history.record({'result': 'OK', 'run_id': f'r{n:03d}'}, engine='fallback')")
        found = self.reports()
        self.assertEqual((len(found), "r000.json" in found, "r032.json" in found), (30, False, True))
        self.assertEqual({r["engine"] for r in found.values()}, {"fallback"})
        self.assertIn('run_history.record(result, engine="fallback")', (BIN / "launch.py").read_text(encoding="utf-8"))

    def py(self, code):
        import subprocess
        done = subprocess.run([sys.executable, "-c", f"import sys\nsys.path.insert(0, {str(BIN)!r})\n{code}"],
                              cwd=self.repo.dir, env=self.repo.env, capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)


class ContentTests(unittest.TestCase):
    def build(self, result, engine="native", previous=None):
        import feedback
        return feedback.build_report(result, engine, previous)

    def test_ac_001_the_facts_of_a_run(self):
        r = self.build(FULL)
        self.assertEqual(r["kind"], "verification/no-owner/lint+tests")
        self.assertEqual(r["statuses"], {"DONE": 2, "BLOCKED": 1})
        self.assertEqual(r["phases"], {"tests": "regression", "lint": "fails", "build": "ok"})
        self.assertEqual(r["review"], {"spec": {"confirmed": 2, "refuted": 1, "advisory": 0},
                                       "standards": {"confirmed": 0, "refuted": 0, "advisory": 1},
                                       "groups": 1, "calls": 5})
        self.assertEqual(r["qa"], {"status": "FAIL", "defects": 1})
        self.assertEqual((r["acted"]["gate_denials"], r["acted"]["flaky_claims"], r["acted"]["handed_over"]), (3, 1, 0))
        self.assertEqual(r["pending"], {"concern": 2, "other": 1})
        self.assertEqual(r["seconds"], {"total": 90.5, "steps": {"verify": 60.0}})
        self.assertEqual(r["tokens"]["implementer"],
                         {"calls": 2, "input": 11, "output": 6, "cache_read": 3, "cache_write": 2})
        self.assertEqual(r["tokens"]["other"]["calls"], 1)
        self.assertEqual(r["verifications"], {"mode": "scoped-until-final", "full": 1, "scoped": 2})

    def test_ac_001_the_kind_does_not_depend_on_the_wave_or_the_version(self):
        kinds = {self.build({"result": "REVIEW", "failed_stage": f"fix wave {n}", "detail": FIX_BLOCKED,
                             "flow_version": f"2.{n}.0"})["kind"] for n in (1, 2)}
        self.assertEqual(kinds, {"fix wave/fix-blocked"})
        self.assertIsNone(self.build({"result": "OK"})["kind"])

    def commands(self, verify, acceptance, *logged):
        import feedback
        manifest = {"verify": verify, "acceptance": {"command": acceptance}}
        rows = [{"command": text, "runs": 1, "seconds": 2.0} for text in logged]
        with mock.patch.object(feedback, "load_manifest", return_value=manifest):
            found = self.build({"result": "OK", "timings": {"commands": rows}})["commands"]
        return {role: row["runs"] for role, row in found.items()}

    def test_ac_001_a_command_with_quotes_has_its_role(self):
        import command_log
        text = 'python3 -m unittest discover  -p "test_*.py"'
        logged = command_log.display(command_log._argv(text))
        self.assertNotEqual(logged, text)
        self.assertEqual(self.commands({"tests": text}, "run-acc", logged, "run-acc"), {"tests": 1, "acceptance": 1})

    def test_ac_001_a_command_of_two_roles_is_shared(self):
        self.assertEqual(self.commands({"tests": "run-all", "lint": "run-lint"}, "run-all", "run-all", "run-lint"),
                         {"shared": 1, "lint": 1})

    def test_ac_003_a_review_after_a_fix_does_not_count_as_the_first_one(self):
        """A re-review keeps only what is open, so its lists say nothing of what the review found."""
        r = self.build({**FULL, "review": {**FULL["review"], "scoped": True}})
        none = {"confirmed": None, "refuted": None, "advisory": None}
        self.assertEqual(r["review"], {"spec": none, "standards": none, "groups": 1, "calls": 5})

    def test_ac_003_what_nobody_recorded_is_null_and_not_zero(self):
        r = self.build({"result": "OK"})
        for key in ("fix_cycles", "agent_calls", "verifications", "statuses", "phases", "review", "qa", "pending",
                    "seconds", "commands", "tokens"):
            with self.subTest(key=key):
                self.assertIsNone(r[key])
        self.assertIsNone(r["acted"]["flaky_claims"])

    def test_ac_003_no_type_breaks_it(self):
        import feedback
        for key in FULL:
            for odd in (None, 3, True, "text", [1, None, "x", [2]], {"a": 1, "b": {"c": []}}, float("nan"), 10 ** 400):
                with self.subTest(key=key, odd=odd):
                    self.assertEqual(feedback.problems(self.build({**FULL, key: odd})), [])
        for odd in (None, 3, "text", []):
            self.assertEqual(feedback.problems(self.build(odd)), [])


class PrivacyTests(RunCase):
    manifest = dict(MANIFEST, stack=["python", f"{MARK}-lang"], verify={"tests": f"{sys.executable} {MARK}.py"})

    def test_ac_002_no_mark_gets_in(self):
        import feedback
        odd = {f"{MARK}_key": {MARK: MARK}, "workflow": {"summary": MARK}, "relaunch": MARK}
        for result in (marked(FULL), kept_keys_marked(FULL), {**FULL, **odd}, {**FULL, "detail": f"{NO_OWNER} {MARK}"}):
            report = feedback.build_report(result, MARK, {"result": MARK, "stop_code": MARK, "same_plan": MARK})
            self.assertNotIn(MARK, json.dumps(report))
            self.assertEqual(feedback.problems(report), [])

    def test_ac_002_a_saved_report_holds_no_mark_no_id_and_no_hash(self):
        self.start()
        command = f"{sys.executable} {MARK}.py"
        self.save("wf_private", **{k: v for k, v in FULL.items() if k not in ("timings", "usage", "flow_version")},
                  timings={"commands": [{"command": command}]})
        text = json.dumps(self.report("wf_private"))
        for word in (MARK, "wf_private", "sha", str(self.repo.dir)):
            self.assertNotIn(word, text)
        self.assertNotRegex(text, r"[0-9a-f]{16}|20\d\d-\d\d")
        self.assertEqual((self.report("wf_private")["stack"], self.report("wf_private")["other_languages"]),
                         (["python"], 1))

    def test_ac_002_a_string_placed_by_hand_is_a_problem_that_does_not_repeat_it(self):
        import feedback
        clean = feedback.build_report(FULL, "native", None)
        self.assertEqual(feedback.problems(clean), [])
        for bad in ({**clean, "stage": MARK}, {**clean, MARK: 1}, {**clean, "stack": ["python", MARK]},
                    {**clean, "pending": {MARK: 1}}, {**clean, "kind": f"verification/{MARK}"},
                    {**clean, "seconds": {"total": float("inf"), "steps": {}}}, {**clean, "flow_version": "2.1.0-x"}):
            found = feedback.problems(bad)
            self.assertEqual(len(found), 1, found)
            self.assertNotIn(MARK, " ".join(found))


class CostTests(RunCase):
    def test_ac_003_an_unwritable_place_never_costs_the_result(self):
        for blocked in (".claude/state/feedback", ".claude/state/last-run.json"):
            with self.subTest(blocked=blocked):
                target = self.repo.dir / blocked
                target.parent.mkdir(parents=True, exist_ok=True)
                if blocked.endswith("feedback"):
                    target.write_text("a file where the folder goes", encoding="utf-8")
                else:
                    target.unlink(missing_ok=True)
                    target.mkdir()
                self.assertEqual(self.start().returncode, 0)
                self.save("wf_x", result="OK")
                saved = json.loads((self.repo.dir / ".claude/state/runs/workflow-result.json").read_text("utf-8"))
                self.assertEqual(saved["result"], "OK")
                target.unlink() if target.is_file() else target.rmdir()

    def test_ac_003_both_engines_save_the_result_before_the_report(self):
        for name in ("agentic.py", "launch.py"):
            source = (BIN / name).read_text(encoding="utf-8")
            with self.subTest(file=name):
                self.assertLess(source.rindex("out.write_text(json.dumps("), source.index("run_history.record("))

    def test_ac_003_with_no_plan_the_counts_are_null(self):
        (self.repo.dir / "architecture.md").unlink()
        self.save("wf_x", result="OK")
        self.assertEqual(self.report("wf_x")["plan"], {"packages": None, "waves": None, "criteria": None})


class StopCodeTests(unittest.TestCase):
    def code(self, detail):
        return run_history.stop_code({"result": "REVIEW", "failed_stage": "x", "detail": detail})

    def test_ac_004_the_table_and_its_fallbacks(self):
        for words, cls, code in run_history.STOP_TABLE:
            with self.subTest(words=words):
                self.assertRegex(code, r"^[a-z]+(-[a-z]+)*$")
                self.assertEqual(self.code(words + " and more"), code)
        self.assertIsNone(run_history.stop_code({"result": "OK"}))
        self.assertEqual(run_history.stop_code({"result": "REVIEW"}), "open-items")
        self.assertEqual((self.code("something new"), run_history.stop_code("x")), ("unknown", "unknown"))
        self.assertEqual(self.code("the run was stopped with `agentic.py stop`"), "stopped-by-hand")

    def test_ac_004_every_stop_of_the_fallback_has_a_code(self):
        found = [text for name in ENGINES for text in python_stops(BIN / name)]
        self.assertGreater(len(found), 30)
        self.assertEqual([t for t in found if self.code(t) == "unknown"], [])

    def test_ac_004_every_stop_of_the_workflow_has_a_code(self):
        source = (ROOT / ".claude/workflows/agentic-implement.js").read_text(encoding="utf-8")
        found = js_stops(source)
        self.assertGreater(len(found), 25)
        self.assertEqual([t for t in found if self.code(t) == "unknown"], [])


REVIEWER = "the reviewer"  # what `{name} returned no report` is filled with: "the reviewer", "the standards reviewer"


def python_stops(path):
    """The texts a file passes to self.stop, its constants and local names resolved to every text they are given."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
            names.setdefault(node.targets[0].id, []).append(node.value)
    shared = {} if path.name == "pipeline_parts.py" else constants(path.parent / "pipeline_parts.py")

    def texts(node):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return [node.value]
        if isinstance(node, ast.JoinedStr):
            return ["".join(p.value if isinstance(p, ast.Constant) else REVIEWER for p in node.values)]
        if isinstance(node, ast.IfExp):
            return texts(node.body) + texts(node.orelse)
        if isinstance(node, ast.BinOp):
            return texts(node.left)
        if isinstance(node, ast.Name):
            return [t for v in names.get(node.id, shared.get(node.id, [])) for t in texts(v)]
        if isinstance(node, ast.Subscript):
            return texts(node.value)
        return [t for v in node.values for t in texts(v)] if isinstance(node, ast.Dict) else []
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
             and n.func.attr == "stop" and len(n.args) == 2]
    return [t for c in calls for t in texts(c.args[1])]


def constants(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return {n.targets[0].id: [n.value] for n in tree.body
            if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name)}


def js_stops(source):
    """The literal texts of the workflow's stop(...) calls, and those of the constants they name."""
    out = []
    for call in re.findall(r"\bstop\((.*)", source):
        out += [t for t in re.findall(r"'((?:\\'|[^'\\])*)'", call) if t.count(" ") > 1]
        for name in re.findall(r"\b([A-Z][A-Z_]{3,})\b", call):
            out += re.findall(rf"\b{name} = ['`\"]((?:\\'|[^'`\"])*)", source)
    return [t.replace("\\'", "'") for t in out]


class PreviousTests(RunCase):
    def stop_run(self, run):
        self.full_run(run, failed_stage="verification", detail=NO_OWNER)

    def previous(self, name):
        return self.report(name)["previous"]

    STOPPED = {"result": "REVIEW", "stop_code": "no-owner"}

    def test_ac_005_the_first_run_has_none_and_the_next_sees_it(self):
        self.stop_run("wf_a")
        self.full_run("wf_b", result="OK")
        self.assertIsNone(self.previous("wf_a"))
        self.assertEqual(self.previous("wf_b"), {**self.STOPPED, "same_plan": True})

    def test_ac_005_a_plan_edited_since_is_seen_also_after_a_start_by_hand(self):
        self.stop_run("wf_a")
        self.start()
        self.edit_plan()
        self.full_run("wf_b", result="OK")
        self.assertEqual(self.previous("wf_b"), {**self.STOPPED, "same_plan": False})

    def test_ac_005_a_run_that_saved_nothing_is_unfinished(self):
        self.stop_run("wf_a")
        self.start()
        self.work()
        self.full_run("wf_c", result="OK")
        self.assertEqual(self.previous("wf_c"), {"result": "unfinished", "stop_code": None, "same_plan": True})

    def test_ac_005_a_repeated_preparation_or_save_changes_nothing(self):
        self.stop_run("wf_a")
        self.start()
        self.full_run("wf_b", result="OK")
        self.save("wf_b", result="OK")
        self.assertEqual(self.previous("wf_b"), {**self.STOPPED, "same_plan": True})

    def hook_stop(self, run=None):
        self.save(run, failed_stage="prepare", detail=HOOKS_DEAD)

    def test_ac_005_a_run_the_hook_check_stops_keeps_the_report_of_the_one_before(self):
        self.start()
        self.work()
        self.save(None, failed_stage="verification", detail=NO_OWNER)
        (name, before), = self.reports().items()
        self.hook_stop()  # as in the fallback: the id is still that of the run before
        self.hook_stop()
        self.assertEqual(self.reports()[name], before)
        self.assertEqual(len(self.reports()), 2)
        unstarted = name.replace(".json", "-unstarted-hook-not-running")
        self.assertEqual(self.previous(unstarted), {**self.STOPPED, "same_plan": True})
        self.assertIsNotNone(before["seconds"])
        times = [self.report(unstarted)[key] for key in ("seconds", "commands")]
        self.assertEqual(times, [None, None], "the log is still that of the run before")
        self.full_run("wf_next", result="OK")
        self.assertEqual(self.previous("wf_next"),
                         {"result": "REVIEW", "stop_code": "hook-not-running", "same_plan": True})

    def test_ac_005_the_hook_check_after_a_run_that_died(self):
        self.stop_run("wf_a")
        self.start()
        self.work()
        self.hook_stop("wf_h")
        self.assertEqual(self.previous("wf_h-unstarted-hook-not-running")["result"], "unfinished")

    def test_ac_005_the_hook_check_after_a_start_by_hand_and_an_edit(self):
        self.stop_run("wf_a")
        self.start()
        self.edit_plan()
        self.hook_stop("wf_h")
        self.assertEqual(self.previous("wf_h-unstarted-hook-not-running"), {**self.STOPPED, "same_plan": False})
        self.full_run("wf_b", result="OK")
        self.assertTrue(self.previous("wf_b")["same_plan"])

    def test_ac_005_the_first_run_of_a_repository_stopped_so_leaves_its_report(self):
        self.hook_stop()
        self.assertIsNone(self.previous("no-id-unstarted-hook-not-running"))

    def test_ac_001_a_plan_refused_at_the_start_is_a_started_run(self):
        self.start()
        self.save("wf_p", failed_stage="prepare", detail="pipeline-plan failed: the manifest is not valid")
        self.assertEqual(self.report("wf_p")["stop_code"], "manifest-invalid")


class WordsTests(unittest.TestCase):
    def test_ac_002_the_lists_are_those_of_the_code(self):
        import feedback
        js = (ROOT / ".claude/workflows/agentic-implement.js").read_text(encoding="utf-8")
        types = set(re.findall(r"\btype: '([a-z][\w ]*)'", js, re.I)) - {
            "string", "array", "integer", "boolean", "object", "number"}
        self.assertEqual(types, set(feedback.PENDING))
        agents = {p.stem for p in (ROOT / ".claude/agents").glob("*.md")}
        self.assertLessEqual(set(feedback.AGENTS), agents)
        schemas = json.loads((ROOT / ".claude/workflows/pipeline-spec.json").read_text(encoding="utf-8"))["schemas"]
        self.assertEqual(set(schemas["implementer"]["properties"]["status"]["enum"]), set(feedback.STATUSES))


class CommandTests(RunCase):
    def test_ac_006_the_command_shows_the_last_report(self):
        none = self.repo.run("feedback")
        self.assertEqual(none.returncode, 1)
        self.assertIn("no feedback report", none.stdout + none.stderr)
        self.full_run("wf_a", failed_stage="verification", detail=NO_OWNER)
        shown = self.repo.run("feedback")
        self.assertEqual(shown.returncode, 0, shown.stderr)
        self.assertIn("stop_code: no-owner", shown.stdout)
        self.assertEqual(json.loads(self.repo.run("feedback", "--json").stdout), self.report("wf_a"))
        self.assertNotEqual(self.repo.run("feedback", "--send").returncode, 0)


@FLOW_REPO_ONLY  # it reads this repository's docs and release files
class ReleaseTests(unittest.TestCase):
    def test_ac_006_the_texts_and_the_release(self):
        import installer
        import upgrade
        self.assertIn("feedback", installer.INSTALL_BIN.split())
        for path in (".claude/commands/implement.md", "docs/how-it-works.md"):
            text = (ROOT / path).read_text(encoding="utf-8")
            line = next(x for x in text.splitlines() if "agentic.py feedback" in x)
            self.assertRegex(line, r"[Nn]othing is sent")
        notes = upgrade.NOTES["2.44.0"]
        self.assertEqual(upgrade.bump_problems("2.44.0", "2.43.0", notes), [])
        self.assertIn("#245", " ".join(notes))


if __name__ == "__main__":
    unittest.main()

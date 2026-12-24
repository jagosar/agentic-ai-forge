"""Acceptance tests of design 0121 (issue 373): a red answer reaches the workflow whole, and a lost one is asked for
shorter. AC-013 to AC-016 of docs/architecture/0121-red-answers.md.

Run: python3 -m unittest discover -s .claude/bin -p test_cycle_zzze.py
"""
import copy
import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

BIN = Path(__file__).resolve().parent
sys.path.insert(0, str(BIN))
import core  # noqa: E402
import findings  # noqa: E402
import installer  # noqa: E402
import seq_short  # noqa: E402
import upgrade_notes  # noqa: E402
from test_agentic import MANIFEST, PY, Repo  # noqa: E402

ROOT = BIN.parents[1]
FLOW_REPO_ONLY = unittest.skipUnless(core.is_flow_repo(ROOT), "the flow's own repo")
TITLES = ("a red verification whose answer is lost still goes to its fix",
          "a red verification nobody can read says where")


class SeqTests(unittest.TestCase):
    def setUp(self):
        self.repo = Repo(dict(MANIFEST, verify={"tests": f"{PY} red.py"}))
        self.addCleanup(self.repo.cleanup)
        self.repo.write("red.py", "print('FAILED src/a.py::test_x')\nraise SystemExit(1)\n")
        self.repo.run("pipeline-plan")

    def test_ac_013_the_answer_says_it_and_not_the_exit(self):
        first = self.repo.run("seq", "--tag", "1", "verify")
        for r in (first, self.repo.run("seq-result", "--tag", "1"),
                  self.repo.run("seq-result", "--tag", "1", "--brief")):
            said = json.loads(r.stdout)
            self.assertEqual((r.returncode, said["ok"], said["steps"][0]["exit_code"]), (0, False, 3))
            self.assertEqual(json.loads(said["steps"][0]["output"].splitlines()[-1])["blocking"], ["tests"])

    def test_ac_013_what_still_fails(self):
        self.repo.run("seq", "--tag", "1", "verify")
        self.assertEqual(self.repo.run("seq-result", "--tag", "2").returncode, 3)
        for args in (("seq", "install"), ("seq-result", "--tag"), ("seq-result", "--tag", "1", "--all")):
            self.assertEqual(self.repo.run(*args).returncode, 1, args)
        self.assertEqual(self.repo.run("verify").returncode, 3, "alone it is as before")


def verification(red=("types", "lint", "tests"), files=("src/a.py",)):
    lines = {name: [f"{files[0]}:{n}: {'x' * 280}" for n in range(10)] for name in red}
    return {"ok": False, "blocking": list(red), "preexisting_failures": [], "zone_suspects": {}, "timed_out": [],
            "suspects": {wp: {"phases": list(red), "files": list(files), "acs": [],
                              "lines": [f"{name}: {x}" for name in red for x in lines[name]]}
                         for wp in ("WP-01", "WP-02")},
            "phases": [{"name": "build", "status": "ok", "passed": True, "command": "x" * 300, "tail": ["y" * 300] * 8}]
            + [{"name": n, "status": "regression", "passed": False, "tail": ["z" * 300] * 8, "failing_lines": lines[n],
                "new_failures": lines[n]} for n in red]}


def payload(data, cmd="verify", code=3):
    return {"ok": code == 0, "steps": [{"cmd": cmd, "exit_code": code, "output": "text\n" + json.dumps(data)}]}


def answer(data, limit, cmd="verify"):
    return json.loads(seq_short.shorter(payload(data, cmd), limit)["steps"][0]["output"].splitlines()[-1])


class ShorterTests(unittest.TestCase):
    LIMITS = (seq_short.SHORT, seq_short.BRIEF)

    def test_ac_014_what_decides_stays(self):
        whole = verification()
        given = payload(whole)
        before = copy.deepcopy(given)
        for limit in self.LIMITS:
            out = seq_short.shorter(given, limit)
            self.assertEqual((out["ok"], out["steps"][0]["cmd"], out["steps"][0]["exit_code"]), (False, "verify", 3))
            text = out["steps"][0]["output"]
            self.assertLessEqual(len(text), limit if limit == seq_short.BRIEF else len(json.dumps(whole)) / 2)
            said = json.loads(text)
            self.assertEqual((said["ok"], said["blocking"]), (False, whole["blocking"]))
            for wp, info in whole["suspects"].items():
                kept = said["suspects"][wp]
                self.assertEqual((kept["phases"], kept["files"]), (info["phases"], info["files"]))
        self.assertEqual(given, before, "the payload it gets does not change")

    def test_ac_014_a_cut_list_says_so(self):
        for cmd, file in (("verify --scope WP-01", "verify.json"), ("baseline", "baseline-full.json"),
                          ("after-wave 1", "after-wave.json"), ("verify --rest", "verify-rest.json")):
            said = answer(verification(), seq_short.BRIEF, cmd)
            self.assertRegex(said["phases"][1]["new_failures"][-1],
                             rf"^\.\.\. and \d more: see .claude/state/runs/{file}$")
            lines = said["suspects"]["WP-01"]["lines"]
            for phase in ("types", "lint", "tests"):
                its = [x for x in lines if x.startswith(phase + ": ")]
                self.assertIn("src/a.py", its[0])
                self.assertIn(f"{phase}: ... and ", its[-1])

    def test_ac_014_the_first_recovery_keeps_every_failure(self):
        said = answer(verification(), seq_short.SHORT)
        self.assertEqual([len(p["new_failures"]) for p in said["phases"][1:]], [10, 10, 10])
        known = [f"FAILED qa/test_x.py::test_{n} {'x' * 900}" for n in range(6)]
        whole = {**verification(("tests",)), "phases": [{"name": "tests", "status": "fails", "failing_lines": known}]}
        qa = {"red_tests": [{"test": "qa/test_x.py", "defect": "D1"}], "defects": []}
        self.assertEqual(findings.qa_triage(answer(whole, seq_short.SHORT), qa)["cleared"], ["tests"])

    def test_ac_014_a_red_phase_that_names_nothing_keeps_its_end(self):
        whole = verification()
        whole["phases"][1].update(failing_lines=[], new_failures=[], tail=["a", "b", "c", "the cause"])
        for limit in self.LIMITS:
            self.assertEqual(answer(whole, limit)["phases"][1]["tail"], ["b", "c", "the cause"])

    def test_ac_014_a_test_zone_keeps_a_line_for_each_file(self):
        files = [f"acceptance/t{n}.py" for n in range(4)]
        lines = [f"lint: {f}:{n}: {'x' * 150}" for f in files for n in range(5)]
        whole = {**verification(), "at_suspects": {"phases": ["tests", "lint"], "files": files,
                                                   "lines": [f"tests: x{n}" for n in range(9)] + lines}}
        for limit in self.LIMITS:
            said = answer(whole, limit)["at_suspects"]["lines"]
            self.assertEqual({f for f in files if any(x.startswith("lint: ") and f in x for x in said)}, set(files))

    def test_ac_014_no_phase_is_cleared_by_a_cut(self):
        lines = [f"FAILED qa/test_x.py::test_{n} {'x' * 300}" for n in range(12)]
        whole = {**verification(("tests",)), "phases": [{"name": "tests", "status": "fails", "failing_lines": lines}]}
        qa = {"red_tests": [{"test": "qa/test_x.py", "defect": "D1"}], "defects": []}
        self.assertEqual(findings.qa_triage(whole, qa)["cleared"], [])
        for limit in self.LIMITS:
            self.assertEqual(findings.qa_triage(answer(whole, limit), qa)["cleared"], [], limit)

    def test_ac_014_long_paths_and_many_packages_stay(self):
        whole = verification(files=("src/" + "deep/" * 40 + "a.py",))
        said = answer(whole, seq_short.BRIEF)
        self.assertEqual(said["suspects"]["WP-01"]["files"], whole["suspects"]["WP-01"]["files"])

    def test_ac_014_windows_paths_and_missing_symbols(self):
        files = [f"acceptance/t{n}.py" for n in range(8)]
        lines = ["lint: " + f.replace("/", "\\") + ":1: unused" for f in files]
        lines += [f"lint: {files[7]}:2: F821 undefined name X", f"lint: {files[7]}:3: other"]
        whole = {**verification(), "at_suspects": {"phases": ["lint"], "files": files, "lines": lines}}
        for limit in self.LIMITS:
            said = answer(whole, limit)["at_suspects"]["lines"]
            self.assertEqual(said[:9], lines[:9], "one for each file, and the symbol's apart")

    def test_ac_014_a_name_far_in_the_line_is_still_read(self):
        known = [f"FAILED {'deep/' * 40}qa/test_x.py::test_{n}" for n in range(9)]
        whole = verification(("tests",))
        whole["phases"][1].update(new_failures=known, failing_lines=known)
        whole["suspects"].update({f"WP-1{n}": whole["suspects"]["WP-01"] for n in range(6)})
        qa = {"red_tests": [{"test": "qa/test_x.py", "defect": "D1"}], "defects": []}
        self.assertEqual(findings.qa_triage(answer(whole, seq_short.SHORT), qa)["cleared"], ["tests"])

    def test_ac_014_what_nobody_decides_by_goes_first(self):
        whole = verification(("tests",))
        whole["phases"][1]["retry"] = {"passed": False, "tail": ["r" * 300] * 8}
        whole["phases"].append({"name": "lint", "status": "pre-existing failure", "passed": False,
                                "tail": ["t" * 300] * 8})
        whole.update(noted=["n" * 300] * 10, security={"ids": ["a"], "by": {}, "item": {"findings": ["src/a.py"] * 20}})
        said = answer(whole, seq_short.BRIEF)
        self.assertEqual(said["phases"][1]["retry"], {"passed": False})
        self.assertEqual(said["phases"][2], {"name": "lint", "status": "pre-existing failure", "passed": False})
        self.assertLess(len(json.dumps(said)), seq_short.BRIEF)
        self.assertEqual((said["security"]["ids"], len(said["security"]["item"]["findings"]) < 20), (["a"], True))
        small = verification(("tests",))
        self.assertLess(len(json.dumps(answer(small, seq_short.SHORT))), len(json.dumps(small)), "always shorter")

    def test_ac_014_rows(self):
        callers = {"changed": ["a"] * 200, "symbols": {f"s{n}": "x" * 50 for n in range(100)}, "truncated": False,
                   "callers": [{"symbol": "f", "file": f"src/{n}.py", "text": "x" * 160} for n in range(80)]}
        lint = {"findings": [{"tier": "floor", "file": "acceptance/t.py", "problem": "x" * 200} for _ in range(40)]}
        for data, key in ((callers, "callers"), (lint, "findings")):
            for limit in self.LIMITS:
                said = answer(data, limit, key)
                self.assertLessEqual(len(json.dumps(said, ensure_ascii=False)), limit + 200, "and the last one")
                if key == "findings":
                    self.assertRegex(said[key].pop()["problem"], r"^\d+ more lint findings")
                self.assertGreaterEqual(len(said[key]), seq_short.MIN_ROWS)
                self.assertEqual(said[key], data[key][:len(said[key])])
                self.assertIs(said["truncated"], True)

    def test_ac_014_a_short_answer_a_plan_and_a_close_stay_whole(self):
        for output in (json.dumps({"waves": [1], "rules_text": "x" * 9000}),
                       "WP-01: 1 file(s) changed: a\nRESULT: OK" * 500,
                       "{broken", ""):
            given = {"ok": True, "steps": [{"cmd": "x", "exit_code": 0, "output": output}]}
            self.assertEqual(seq_short.shorter(given, seq_short.BRIEF), given)


@unittest.skipUnless(shutil.which("node"), "needs Node")
class WorkflowTests(unittest.TestCase):
    def test_ac_015_the_workflow_reads_the_saved_answer(self):
        r = subprocess.run(["node", str(BIN / "test_workflow.mjs")], capture_output=True, text=True, encoding="utf-8",
                           errors="replace")
        self.assertEqual(r.returncode, 0, r.stdout[-2000:] + r.stderr[-2000:])
        for title in TITLES:
            self.assertIn(f"ok   {title}", r.stdout)


@FLOW_REPO_ONLY
class ReleaseTests(unittest.TestCase):
    def test_ac_016_the_notes_and_the_guide(self):
        notes = upgrade_notes.NOTES["2.46.7"]
        self.assertTrue(any(n.startswith("fix: ") and "#373" in n for n in notes))
        self.assertFalse([n for n in notes if n.startswith("feat")])
        self.assertIn("seq_short", installer.INSTALL_BIN.split())
        self.assertIn("2.14.0", upgrade_notes.NOTES)
        text = (ROOT / "docs/how-it-works.md").read_text(encoding="utf-8")
        for word in ("seq-result --tag N --brief", "10000 characters"):
            self.assertIn(word, text)


if __name__ == "__main__":
    unittest.main()

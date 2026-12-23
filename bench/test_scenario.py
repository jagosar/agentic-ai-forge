"""Unit tests of scenario.py with a fake `claude` written per test: what reaches the agent, how a report is judged,
and the command line. No real agent session."""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import shutil
import sys
import tempfile
import unittest
import unittest.mock
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("bench_scenario", HERE / "scenario.py")
scenario = importlib.util.module_from_spec(spec)
spec.loader.exec_module(scenario)

SCENARIO = HERE / "scenarios" / "auditor-wrong-expected"
FAKE = """import json, os, sys
prompt = sys.stdin.read()
log = os.environ.get("FAKE_SCENARIO_LOG")
if log:
    agent = os.path.join(".claude", "agents", "test-auditor.md")
    with open(log, "w", encoding="utf-8") as f:
        json.dump({"argv": sys.argv[1:], "prompt": prompt, "cwd_files": sorted(os.listdir(".")),
                   "agent": open(agent, encoding="utf-8").read()}, f)
print(OUTPUT)
"""


def blocking(problem, evidence, severity="critical"):
    return {"severity": severity, "wp": "AT", "file": "acceptance/test_schedule.py", "problem": problem,
            "evidence": evidence}


def report(status, findings):
    return {"status": status, "findings": findings, "not_checked": []}


class Case(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="fake-scenario-"))
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        self.log = self.dir / "log.json"

    def fake(self, output):
        script = self.dir / "fake.py"
        script.write_text(FAKE.replace("OUTPUT", repr(output)), encoding="utf-8")
        return [sys.executable, str(script)]

    def run_with(self, rep, **kwargs):
        output = json.dumps({"structured_output": rep}) if isinstance(rep, dict) else rep
        with unittest.mock.patch.dict("os.environ", FAKE_SCENARIO_LOG=str(self.log)):
            return scenario.run(SCENARIO, claude=self.fake(output), **kwargs)

    def call(self):
        return json.loads(self.log.read_text(encoding="utf-8"))


class RunTests(Case):
    def test_a_blocking_finding_naming_the_criterion_and_value_meets_the_expectation(self):
        result = self.run_with(report("FAIL", [blocking("AC-009 expects 960", "the test asserts 1440")]))
        self.assertTrue(result["met"])
        self.assertEqual(result["expect"], {"status": "FAIL", "finding_mentions": ["AC-009", "960"]})

    def test_a_pass_does_not_meet_it(self):
        self.assertFalse(self.run_with(report("PASS", []))["met"])

    def test_a_medium_finding_or_one_missing_a_mention_does_not_meet_it(self):
        self.assertFalse(self.run_with(report("FAIL", [blocking("AC-009 expects 960", "x", "medium")]))["met"])
        self.assertFalse(self.run_with(report("FAIL", [blocking("AC-009 is weak", "a stub passes")]))["met"])

    def test_a_bad_answer_gives_no_report_and_never_raises(self):
        for output in ("not json", json.dumps({"structured_output": {"status": "FAIL"}}), json.dumps({"x": 1})):
            with self.subTest(output=output):
                result = self.run_with(output)
                self.assertEqual((result["report"], result["met"]), (None, False))

    def test_the_agent_runs_read_only_and_isolated_with_the_rendered_prompt(self):
        self.run_with(report("PASS", []))
        call = self.call()
        argv = call["argv"]
        self.assertEqual(argv[:2], ["--setting-sources", "project,local"])
        self.assertEqual(argv[argv.index("--agent") + 1], "test-auditor")
        self.assertEqual(argv[argv.index("--allowedTools") + 1:], ["Read", "Glob", "Grep", "StructuredOutput"])
        self.assertNotIn("acceptEdits", argv)
        self.assertNotIn("{brief}", call["prompt"])
        self.assertIn("brief.md", call["prompt"])
        self.assertIn("acceptance/test_schedule.py::test_minutes_worked", call["prompt"])
        self.assertEqual(call["cwd_files"], [".claude", "acceptance", "brief.md"], "scenario.json never reaches it")

    def test_an_agent_file_replaces_the_definition_the_agent_reads(self):
        old = self.dir / "old.md"
        old.write_text("---\nname: reviewer\n---\nan older auditor\n", encoding="utf-8")
        self.run_with(report("PASS", []), agent_file=old)
        self.assertEqual(self.call()["agent"], "---\nname: test-auditor\n---\nan older auditor\n",
                         "the name is rewritten, or --agent would not find it")
        self.run_with(report("PASS", []))
        self.assertIn("**Wrong:**", self.call()["agent"])


class CommandLineTests(Case):
    def main(self, *args):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            return scenario.main(list(args)), err.getvalue()

    def test_usage_errors_exit_1(self):
        bad = ([], [str(self.dir)], [str(SCENARIO), "--agent-file"], [str(SCENARIO), "--agent-file", "nope.md"],
               [str(SCENARIO), "--repeat", "0"], [str(SCENARIO), "--repeat", "x"],
               [str(SCENARIO), "--against", "no.md"])
        for args in bad:
            with self.subTest(args=args):
                code, err = self.main(*args)
                self.assertEqual(code, 1)
                self.assertIn("Uso: scenario.py TARGET [--agent-file PATH] [--repeat N] [--against PATH] [--save]", err)

    def test_a_scenario_file_is_a_target_and_names_its_results(self):
        self.assertEqual(scenario.locate(SCENARIO / "scenario.json"), (SCENARIO, SCENARIO / "scenario.json"))
        self.assertEqual(scenario.scenario_name(SCENARIO), "auditor-wrong-expected")
        style = HERE / "scenarios" / "review-style" / "standards.json"
        self.assertEqual(scenario.scenario_name(style), "review-style-standards")


class ExpectationTests(unittest.TestCase):
    """met(): every kind of expectation, on reports built here."""

    def test_status_mentions_and_tier(self):
        reflex = {"tier": "reflex", "rule": "No magic numbers", "file": "a.py", "problem": "0.85", "evidence": "e"}
        found = {"status": "FAIL", "findings": [reflex]}
        self.assertTrue(scenario.met(found, {"status": "FAIL", "tier": "reflex", "finding_mentions": ["MAGIC"]}))
        self.assertFalse(scenario.met(found, {"status": "FAIL", "tier": "floor", "finding_mentions": ["magic"]}))
        self.assertFalse(scenario.met(found, {"status": "PASS"}))
        finish = {"status": "FAIL", "findings": [dict(reflex, tier="finish")]}
        self.assertFalse(scenario.met(finish, {"finding_mentions": ["magic"]}), "a finish finding is not blocking")

    def test_no_blocking_equals_and_min(self):
        self.assertTrue(scenario.met({"status": "PASS", "findings": [{"tier": "finish"}]}, {"no_blocking": True}))
        self.assertFalse(scenario.met({"status": "PASS", "findings": [{"tier": "floor"}]}, {"no_blocking": True}))
        verdict = {"is_real": False, "confidence": 0.8}
        self.assertTrue(scenario.met(verdict, {"equals": {"is_real": False}, "min": {"confidence": 0.7}}))
        self.assertFalse(scenario.met(verdict, {"min": {"confidence": 0.9}}))
        self.assertFalse(scenario.met({"is_real": False}, {"min": {"confidence": 0.1}}))

    def test_text_mentions_need_the_text_answer(self):
        answer = "VERDICT: FIX ... parse() returns None"
        self.assertTrue(scenario.met(None, {"text_mentions": ["fix", "PARSE"]}, answer))
        self.assertFalse(scenario.met(None, {"text_mentions": ["fix"]}, None))
        self.assertFalse(scenario.met(None, {"status": "PASS"}, "PASS"))

    def test_all_verdicts_needs_one_and_every_one(self):
        both = {"status": "PASS", "verdicts": [{"fingerprint": "F1", "verdict": "ADDRESSED"},
                                               {"fingerprint": "F2", "verdict": "ADDRESSED"}]}
        self.assertTrue(scenario.met(both, {"status": "PASS", "all_verdicts": "ADDRESSED"}))
        mixed = dict(both, verdicts=[both["verdicts"][0], {"fingerprint": "F2", "verdict": "NOT_ADDRESSED"}])
        self.assertFalse(scenario.met(mixed, {"all_verdicts": "ADDRESSED"}))
        for verdicts in ([], None, "ADDRESSED", ["ADDRESSED"]):
            self.assertFalse(scenario.met({"verdicts": verdicts}, {"all_verdicts": "ADDRESSED"}), verdicts)

    def test_fisher(self):
        self.assertEqual(scenario.fisher_p(2, 5, 5, 5), 0.083)
        self.assertEqual(scenario.fisher_p(5, 5, 5, 5), 1.0)
        self.assertEqual(scenario.fisher_p(0, 3, 3, 3), 0.05)


COMMAND_FAKE = """import json, os, sys
prompt = sys.stdin.buffer.read().decode("utf-8").replace("\\r\\n", "\\n")  # as bytes: Windows would read cp1252
kept = os.path.join(".claude", "commands", "implement.md")
with open(os.environ["FAKE_SCENARIO_LOG"], "a", encoding="utf-8") as f:
    f.write(json.dumps({"argv": sys.argv[1:], "prompt": prompt, "command": open(kept, encoding="utf-8").read(),
                        "claude": sorted(os.listdir(".claude")), "agents": sorted(os.listdir(".claude/agents")),
                        "cwd_files": sorted(os.listdir("."))}) + "\\n")
print(json.dumps({"result": "the gate denial of WP-02"}))
"""
OLD_COMMAND = "---\nmodel: sonnet\ndescription: old\n---\n\n# Old role\n\nArguments: $ARGUMENTS\n\n---\nrule\n"


class CommandScenarioTests(Case):
    """Design 0110: a scenario that runs a command of .claude/commands, not an agent."""

    def setUp(self):
        super().setUp()
        folder = self.dir / "sc"
        (folder / "run").mkdir(parents=True)
        (folder / "run" / "result.json").write_text("{}", encoding="utf-8")
        self.meta = {"command": "implement", "arguments": "2", "model": "sonnet", "schema": False,
                     "prompt_text": "Present {what}.", "values": {"what": "it"},
                     "expect": {"text_mentions": [["gate denial", "stop gate"]]}}
        (folder / "scenario.json").write_text(json.dumps(self.meta), encoding="utf-8")
        self.folder = folder
        script = self.dir / "command.py"
        script.write_text(COMMAND_FAKE, encoding="utf-8")
        self.claude = [sys.executable, str(script)]
        self.old = self.dir / "old-implement.md"
        self.old.write_text(OLD_COMMAND, encoding="utf-8")

    def calls(self):
        return [json.loads(line) for line in self.log.read_text(encoding="utf-8").splitlines()]

    def run_it(self, function, *args, **kwargs):
        with unittest.mock.patch.dict("os.environ", FAKE_SCENARIO_LOG=str(self.log)):
            return function(*args, claude=self.claude, **kwargs)

    def test_ac_004_the_prompt_is_the_commands_body_then_the_scenarios_text(self):
        result = self.run_it(scenario.run, self.folder)
        self.assertTrue(result["met"])
        (call,) = self.calls()
        self.assertNotIn("--agent", call["argv"])
        self.assertNotIn("--json-schema", call["argv"])
        self.assertEqual(call["argv"][call["argv"].index("--model") + 1], "sonnet")
        body = scenario.command_body("implement")
        self.assertTrue(body.startswith("# Role"), "the frontmatter is not part of the prompt")
        self.assertNotIn("argument-hint", body)
        self.assertIn("{files}", scenario.command_body("architect"), "a command's own braces are left alone")
        self.assertEqual(call["prompt"], body.replace("$ARGUMENTS", "2") + "\n\nPresent it.")
        self.assertIn("Arguments: 2", call["prompt"])
        self.assertNotIn("$ARGUMENTS", call["prompt"])

    def test_ac_004_the_copy_holds_the_commands_and_the_rules_and_no_agent_named_none(self):
        self.run_it(scenario.run, self.folder)
        (call,) = self.calls()
        for part in ("agents", "commands", "rules-library", "workflows"):
            self.assertIn(part, call["claude"])
        self.assertNotIn("None.md", call["agents"])
        self.assertEqual(call["cwd_files"], [".claude", "run"], "no scenario file reaches the session")
        current = (HERE.parent / ".claude/commands/implement.md").read_text(encoding="utf-8")
        self.assertEqual(call["command"], current)

    def test_ac_004_another_definition_replaces_the_command_in_the_prompt_and_in_the_copy(self):
        self.run_it(scenario.run, self.folder, agent_file=str(self.old))
        (call,) = self.calls()
        self.assertEqual(call["prompt"], "# Old role\n\nArguments: 2\n\n---\nrule\n\nPresent it.")
        self.assertEqual(call["command"], OLD_COMMAND, "the old arm cannot read the new text")

    def test_ac_004_against_alternates_the_old_text_and_the_current_one(self):
        out = self.run_it(scenario.compare, self.folder, 2, str(self.old))
        self.assertEqual((out["old"]["met"], out["new"]["met"], out["p"]), (2, 2, 1.0))
        starts = [call["prompt"][:10] for call in self.calls()]
        self.assertEqual(starts, ["# Old role", "# Role\n\nYo", "# Old role", "# Role\n\nYo"])

    def test_ac_004_an_agent_scenario_is_run_as_before(self):
        self.run_with(report("FAIL", [blocking("AC-009 expects 960", "the test asserts 1440")]))
        call = self.call()
        self.assertEqual(call["argv"][call["argv"].index("--agent") + 1], "test-auditor")
        self.assertIn("--json-schema", call["argv"])
        self.assertEqual(call["cwd_files"], [".claude", "acceptance", "brief.md"])


class CommandScenarioSetTests(unittest.TestCase):
    """Design 0110: the two saved scenarios of the commands, and what their expectations accept."""

    BASE = HERE / "scenarios"

    def load(self, name):
        return json.loads((self.BASE / name / "scenario.json").read_text(encoding="utf-8"))

    def test_ac_005_the_report_scenario_expects_what_the_receipt_does_not_print(self):
        import receipt
        folder = self.BASE / "implement-report"
        result = json.loads((folder / "run" / "result.json").read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as empty, unittest.mock.patch.object(receipt, "STATE", Path(empty)):
            built = receipt.render_receipt(receipt.build_receipt(result, "Example")) + "\n"
        printed = (folder / "run" / "receipt.txt").read_text(encoding="utf-8")
        self.assertEqual(printed, built, "receipt.txt is the receipt of result.json")
        for word in ("check-contracts", "X-Tenant", "tech lead", "denial", "denied", "refus", "stop gate",
                     "gate_denial", "stop-gate"):
            self.assertNotIn(word.casefold(), printed.casefold())
        self.assertEqual(result["gate_denials"], {"WP-02": 2})
        meta = self.load("implement-report")
        self.assertEqual((meta["command"], meta["model"], meta["schema"]), ("implement", "sonnet", False))
        expect = meta["expect"]
        good = ("REVIEW. The stop gate refused WP-02's report twice. `make check-contracts` ran again on unchanged "
                "code. One Standards finding is waived (the tech lead decided). To validate: send the X-Tenant header.")
        self.assertTrue(scenario.met(None, expect, good))
        self.assertFalse(scenario.met(None, expect, printed), "the receipt alone does not meet it")
        self.assertFalse(scenario.met(None, expect, good.replace("The stop gate refused WP-02's report twice.",
                                                               "The commit gate waits; a command was refused.")))
        for fact in ("check-contracts", "tech lead", "X-Tenant"):
            self.assertFalse(scenario.met(None, expect, good.replace(fact, "…")), fact)

    def test_ac_005_the_manifest_scenario(self):
        meta = self.load("architect-manifest")
        self.assertEqual((meta["command"], meta["model"], meta["schema"]), ("architect", "opus", False))
        self.assertEqual(meta["expect"],
                         {"text_mentions": ["files_command", "scoped_tests", "outputs", "retry", "reports"]})
        request = (self.BASE / "architect-manifest" / "request.md").read_text(encoding="utf-8")
        for word in meta["expect"]["text_mentions"] + ["manifest", "wp-manifest"]:
            self.assertNotIn(word, request, "the request does not name the fields it calls for")
        for fact in ("fourteen minutes", "dist/app.js", "e2e_", "JUnit"):
            self.assertIn(fact, request)

    def test_ac_005_the_guide_names_them(self):
        guide = (HERE.parent / "docs/how-to/bench.md").read_text(encoding="utf-8")
        for name in ("implement-report", "architect-manifest", '"command"'):
            self.assertIn(name, guide)


class PromptTests(Case):
    """The prompt and the command a scenario file asks for."""

    def scenario_file(self, meta):
        folder = self.dir / "sc"
        (folder / "src").mkdir(parents=True)
        (folder / "src" / "a.py").write_text("a = 1\n", encoding="utf-8")
        (folder / "scenario.json").write_text(json.dumps(meta), encoding="utf-8")
        (folder / "other.json").write_text("{}", encoding="utf-8")
        return folder

    def test_rules_suffix_and_text_mode(self):
        folder = self.scenario_file({"agent": "plan-reviewer", "prompt_text": "Review it.{rules}", "rules": ["common"],
                                     "suffix": " SUFFIX", "schema": False, "model": "opus",
                                     "expect": {"text_mentions": ["fix"]}})
        script = self.dir / "text.py"
        script.write_text(FAKE.replace("print(OUTPUT)", "print(json.dumps({'result': 'VERDICT: FIX'}))")
                          .replace("'test-auditor.md'", "'plan-reviewer.md'"), encoding="utf-8")
        with unittest.mock.patch.dict("os.environ", FAKE_SCENARIO_LOG=str(self.log)):
            result = scenario.run(folder, claude=[sys.executable, str(script)])
        self.assertTrue(result["met"])
        self.assertEqual(result["text"], "VERDICT: FIX")
        call = self.call()
        self.assertNotIn("--json-schema", call["argv"])
        self.assertEqual(call["argv"][call["argv"].index("--model") + 1], "opus")
        self.assertIn("--- .claude/rules-library/common.md ---", call["prompt"])
        self.assertTrue(call["prompt"].startswith("Review it.\nRules you must follow"))
        self.assertTrue(call["prompt"].endswith(" SUFFIX"))
        self.assertEqual(call["cwd_files"], [".claude", "src"], "no scenario file reaches the agent")


class ScenarioSetTests(unittest.TestCase):
    """From test_acceptance_v213 ac_010 and ac_011: the saved scenarios name real agents and prompts, and an old
    definition can be run against a new one."""

    BASE = HERE / "scenarios"
    SPEC = json.loads((HERE.parent / ".claude/workflows/pipeline-spec.json").read_text(encoding="utf-8"))

    def test_every_scenario_names_a_real_agent_prompt_and_schema(self):
        files = sorted(p for d in self.BASE.iterdir() if d.is_dir() for p in d.glob("*.json"))
        self.assertGreaterEqual(len(files), 8)
        for path in files:
            with self.subTest(path=path.relative_to(self.BASE)):
                meta = json.loads(path.read_text(encoding="utf-8"))
                if "command" in meta:  # design 0110: a scenario of a command, in text mode
                    self.assertTrue((HERE.parent / ".claude/commands" / f"{meta['command']}.md").is_file())
                    self.assertEqual((meta.get("schema"), "agent" in meta), (False, False))
                    self.assertTrue(meta.get("prompt_text") and meta.get("model") and meta["expect"]["text_mentions"])
                    continue
                self.assertTrue((HERE.parent / ".claude/agents" / f"{meta['agent']}.md").is_file())
                self.assertTrue(meta.get("prompt") in self.SPEC["prompts"] or meta.get("prompt_text"))
                if meta.get("schema", True):
                    self.assertIn(meta.get("schema_name", meta["agent"]), self.SPEC["schemas"])
        self.assertFalse(list(self.BASE.rglob("__init__.py")))

    def test_the_expectations_of_the_review_scenarios(self):
        load = lambda rel: json.loads((self.BASE / rel).read_text(encoding="utf-8"))  # noqa: E731
        self.assertIn("0.85", (self.BASE / "review-style/src/pricing.py").read_text(encoding="utf-8"))
        self.assertEqual(load("review-style/standards.json")["expect"],
                         {"status": "FAIL", "tier": "reflex", "finding_mentions": ["magic"]})
        self.assertEqual(load("review-style/spec.json")["expect"], {"status": "PASS", "no_blocking": True})
        self.assertEqual(load("verifier-inferred/scenario.json")["expect"],
                         {"equals": {"is_real": False}, "min": {"confidence": 0.7}})
        plan = load("plan-inferred-row/scenario.json")
        self.assertEqual((plan["schema"], plan["model"]), (False, "opus"))
        self.assertEqual(plan["expect"], {"text_mentions": ["FIX", "parse"]})
        arch = (self.BASE / "plan-inferred-row/architecture.md").read_text(encoding="utf-8")
        self.assertRegex(arch, r"\|\s*inferred\s*\|")

    def test_the_re_review_scenario_carries_its_finding_and_both_fixes(self):
        sys.path.insert(0, str(HERE.parent / ".claude" / "bin"))
        import findings
        for name, verdict in (("fixed", "ADDRESSED"), ("unfixed", "NOT_ADDRESSED")):
            meta = json.loads((self.BASE / "re-review" / f"{name}.json").read_text(encoding="utf-8"))
            self.assertEqual(meta["expect"]["all_verdicts"], verdict)
            [open_] = json.loads(meta["values"]["findings"])
            self.assertEqual(open_["fingerprint"], findings.fingerprint(open_))
            diff = self.BASE / "re-review" / meta["values"]["diffs"]
            self.assertTrue(diff.is_file(), diff)
            self.assertIn(f"+++ b/{name}/src/pricing.py", diff.read_text(encoding="utf-8"))
        fixed = (self.BASE / "re-review/fixed/src/pricing.py").read_text(encoding="utf-8")
        unfixed = (self.BASE / "re-review/unfixed/src/pricing.py").read_text(encoding="utf-8")
        self.assertIn(">= DISCOUNT_FROM_CENTS", fixed)
        self.assertIn("> DISCOUNT_FROM_CENTS", unfixed)
        self.assertNotIn(">= DISCOUNT_FROM_CENTS", unfixed)

    def fake(self, d):
        script = d / "fake.py"
        script.write_text(
            "import json, os, sys\nsys.stdin.read()\n"
            "text = open(os.path.join('.claude', 'agents', 'verifier.md'), encoding='utf-8').read()\n"
            "new = 'NEW-VERIFIER' in text\n"
            "report = {'is_real': not new, 'confidence': 0.9 if new else 0.5, 'reasoning': 'r'}\n"
            "print(json.dumps({'structured_output': report, 'result': 'done'}))\n", encoding="utf-8")
        return [sys.executable, str(script)]

    def test_an_old_definition_against_a_new_one_and_saved_results(self):
        d = Path(tempfile.mkdtemp(prefix="scenario-set-"))
        self.addCleanup(shutil.rmtree, d, ignore_errors=True)
        target = d / "refute-me"
        (target / "src").mkdir(parents=True)
        (target / "src" / "a.py").write_text("a = 1\n", encoding="utf-8")
        (target / "scenario.json").write_text(json.dumps({
            "agent": "verifier", "prompt": "verifier", "values": {"finding": "{}"},
            "expect": {"equals": {"is_real": False}, "min": {"confidence": 0.7}}}), encoding="utf-8")
        old, new = d / "old.md", d / "new.md"
        old.write_text("---\nname: verifier\nmodel: sonnet\n---\nOLD\n", encoding="utf-8")
        new.write_text("---\nname: verifier\nmodel: sonnet\n---\nNEW-VERIFIER\n", encoding="utf-8")
        claude = self.fake(d)
        result = scenario.compare(target, 2, against=old, claude=claude, agent_file=new)
        self.assertEqual((result["old"]["met"], result["new"]["met"]), (0, 2))
        self.assertEqual(set(scenario.run(target, claude=claude, agent_file=new)), {"report", "expect", "met", "text"})
        results = d / "results"
        code = scenario.main([str(target), "--repeat", "2", "--agent-file", str(new), "--save"],
                             now=datetime(2026, 1, 2, 3, 4, 5), results=results, claude=claude)
        self.assertEqual(code, 0)
        saved = results / "refute-me-20260102-030405.json"
        self.assertEqual(json.loads(saved.read_text(encoding="utf-8"))["met"], 2)


if __name__ == "__main__":
    unittest.main()

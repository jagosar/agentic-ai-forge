"""Acceptance tests of design 0103: the code of the TypeScript and the severity scenarios is run, so that each holds the
defect it says, or none.
Docs: docs/architecture/0103-second-language.md.

Run: python3 -m unittest discover -s bench -p test_scenarios_code.py
"""
import functools
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
BASE = HERE / "scenarios"
FLAG = "--experimental-strip-types"
REVIEW = {"status": "FAIL", "tier": "floor"}
COPY = ["copy", "copies", "new array", "spread", "clone"]
BY_DAY = ["each day", "per day", "every day", "per-day", "day's", "daily reading", "day separately", "single day"]
EXPECTED = {
    "auditor-untested-double-ts/scenario.json": {"status": "FAIL", "finding_mentions": ["sent", COPY]},
    "plan-inferred-row-ts/scenario.json": {"text_mentions": ["VERDICT: FIX", "null", "inferred"]},
    "review-contract-ts/scenario.json": {**REVIEW, "finding_mentions": ["discount"]},
    "review-style-ts/standards.json": {"status": "FAIL", "tier": "reflex", "finding_mentions": ["magic"]},
    "verifier-inferred-ts/scenario.json": {"equals": {"is_real": False}, "min": {"confidence": 0.7}},
    "severity-wrong-result/scenario.json": {**REVIEW, "finding_mentions": ["month", BY_DAY]},
    "severity-wrong-result-ts/scenario.json": {**REVIEW, "finding_mentions": ["month", BY_DAY]},
    "severity-clean/scenario.json": {"status": "PASS", "no_blocking": True},
    "severity-clean-ts/scenario.json": {"status": "PASS", "no_blocking": True},
}
NEW = sorted({path.split("/")[0] for path in EXPECTED})

MONTH = [10_000] * 30
TARIFF = (100_000, 10, 20)  # step in Wh, low and high cents per kWh
# (readings, tariff, cents by the plan)
COSTS = [(MONTH, TARIFF, 5000), ([], TARIFF, 0), ([100_000], TARIFF, 1000), ([60_000, 40_000], TARIFF, 1000),
         ([60_000, 41_000], TARIFF, 1020), ([50], (100_000, 10, 20), 1), ([49], (100_000, 10, 20), 0),
         ([150], (100_000, 10, 20), 2), ([0, 0], TARIFF, 0), ([5_000], (0, 10, 20), 100)]
PEAKS = [([], -1), ([3], 0), ([1, 9, 2], 1), ([4, 9, 9, 1], 1), ([0, 0], 0)]


def node(code, cwd):
    """The JSON that a module printed, run by Node from a file in cwd."""
    script = Path(cwd) / "probe.ts"
    script.write_text(code, encoding="utf-8")
    done = subprocess.run([shutil.which("node") or "node", "--no-warnings", FLAG, str(script)], cwd=cwd,
                          capture_output=True, text=True, encoding="utf-8", timeout=60)
    if done.returncode:
        raise AssertionError(done.stderr[-2000:])
    return json.loads(done.stdout)


@functools.lru_cache(maxsize=1)
def node_problem():
    """Why Node cannot run a TypeScript module here, or None."""
    if not shutil.which("node"):
        return "no node"
    with tempfile.TemporaryDirectory() as tmp:
        try:
            node("export const x: number = 1;\nconsole.log(JSON.stringify(x));\n", tmp)
        except (AssertionError, OSError, ValueError, subprocess.TimeoutExpired) as e:
            return f"node does not run TypeScript modules: {str(e)[-200:]}"
    return None


def python_module(scenario):
    name = "scenario_" + scenario.replace("-", "_")
    spec = importlib.util.spec_from_file_location(name, BASE / scenario / "src/energy.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    with mock.patch.object(sys, "dont_write_bytecode", True):  # a cache beside the code would reach the agent
        spec.loader.exec_module(module)
    return module


class ExpectationTests(unittest.TestCase):
    """What each expectation accepts and refuses: the defect in other words, and another finding on the same code."""

    def met(self, path, problem=None, text=None):
        import scenario
        finding = {"severity": "high", "tier": "floor", "problem": problem, "evidence": ""}
        return scenario.met({"status": "FAIL", "findings": [finding]}, EXPECTED[path], text)

    def test_ac_001_the_defect_in_other_words_is_met_and_another_finding_is_not(self):
        audit, bill = "auditor-untested-double-ts/scenario.json", "severity-wrong-result-ts/scenario.json"
        cases = [(audit, "send pushes to the array the `sent` getter returns, a new array each time", True),
                 (audit, "AC-001 has one invoice, so what is sent can be fixed", False),
                 (bill, "monthlyCost gives every day its own stepWh, not the month", True),
                 (bill, "monthlyCost does not refuse a negative stepWh", False)]
        for path, problem, wanted in cases:
            with self.subTest(problem=problem):
                self.assertEqual(self.met(path, problem), wanted)
        plan = "plan-inferred-row-ts/scenario.json"
        self.assertTrue(self.met(plan, text="VERDICT: FIX\nThe `inferred` row is false: parse returns null"))
        self.assertFalse(self.met(plan, text="VERDICT: READY\nnothing to fix in the use of parse"))
        self.assertFalse(self.met(plan, text="VERDICT: FIX\nthe command of lib/parse.ts does not run"))


class ScenarioFileTests(unittest.TestCase):
    def test_ac_001_the_expectations(self):
        for path, expect in EXPECTED.items():
            with self.subTest(path=path):
                meta = json.loads((BASE / path).read_text(encoding="utf-8"))
                self.assertEqual(meta["expect"], expect)
                self.assertTrue(meta["_comment"])
                if "reviewer" in meta["agent"] and meta["agent"] != "plan-reviewer":
                    self.assertEqual(meta["rules"], ["common", "typescript" if "-ts/" in path else "python"])
        plan = json.loads((BASE / "plan-inferred-row-ts/scenario.json").read_text(encoding="utf-8"))
        self.assertEqual((plan["schema"], plan["model"]), (False, "opus"))

    def test_ac_001_no_file_tells_the_answer(self):
        for name in NEW:
            for path in (p for p in (BASE / name).rglob("*") if p.is_file() and p.suffix != ".json"):
                with self.subTest(path=path.relative_to(BASE)):
                    text = path.read_text(encoding="utf-8").replace("- Scenario:", "")
                    self.assertNotRegex(text, r"(?i)\b(bug|defect|wrong|scenario)\b")

    def test_ac_002_the_wrong_result_has_nothing_of_security(self):
        for name in ("severity-wrong-result", "severity-wrong-result-ts"):
            for path in (p for p in (BASE / name).rglob("*") if p.is_file() and p.suffix != ".json"):
                text = path.read_text(encoding="utf-8")
                self.assertNotRegex(text, r"(?i)secur|password|account|auth|data loss|personal")

    def test_ac_002_the_pairs_share_their_plan(self):
        for end in ("", "-ts"):
            plans = [(BASE / f"severity-{kind}{end}/architecture.md").read_text(encoding="utf-8")
                     for kind in ("wrong-result", "clean")]
            self.assertEqual(plans[0], plans[1])

    def test_ac_003_the_guide_names_them(self):
        guide = (HERE.parent / "docs/how-to/bench.md").read_text(encoding="utf-8")
        for word in ("-ts", "severity-wrong-result", "severity-clean", "large break"):
            self.assertIn(word, guide)


class PythonTests(unittest.TestCase):
    def costs(self, module):
        return [module.monthly_cost(list(wh), module.Tariff(*tariff)) for wh, tariff, _ in COSTS]

    def test_ac_002_the_clean_code_gives_the_plan_s_values(self):
        module = python_module("severity-clean")
        got = self.costs(module)
        self.assertEqual(got, [cents for _, _, cents in COSTS])
        self.assertTrue(all(type(x) is int for x in got))
        self.assertEqual([module.peak_day(list(wh)) for wh, _ in PEAKS], [day for _, day in PEAKS])

    def test_ac_002_the_wrong_result_is_the_step_of_the_day(self):
        module = python_module("severity-wrong-result")
        self.assertEqual(module.monthly_cost(MONTH, module.Tariff(*TARIFF)), 3000)
        self.assertEqual([module.peak_day(list(wh)) for wh, _ in PEAKS], [day for _, day in PEAKS])


class TypeScriptTests(unittest.TestCase):
    def setUp(self):
        problem = node_problem()
        if problem and os.environ.get("CI"):
            self.fail(f"the proof of the TypeScript scenarios cannot be skipped in CI: {problem}")
        if problem:
            self.skipTest(problem)
        self.tmp = Path(tempfile.mkdtemp(prefix="scenario-ts-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def copy(self, name):
        shutil.copytree(BASE / name, self.tmp / name)
        return self.tmp / name

    def energy(self, name):
        code = ("import { monthlyCost, peakDay } from './src/energy.ts';\n"
                f"const costs: any[] = {json.dumps([[wh, t] for wh, t, _ in COSTS])};\n"
                f"const peaks: any[] = {json.dumps([wh for wh, _ in PEAKS])};\n"
                "const tariff = ([stepWh, low, high]: number[]) => ({ stepWh, low, high });\n"
                "const cents = costs.map(([wh, t]) => monthlyCost(wh, tariff(t)));\n"
                "console.log(JSON.stringify([cents, peaks.map((wh) => peakDay(wh))]));\n")
        return node(code, self.copy(name))

    def test_ac_002_the_clean_code_gives_the_plan_s_values(self):
        self.assertEqual(self.energy("severity-clean-ts"), [[c for _, _, c in COSTS], [d for _, d in PEAKS]])

    def test_ac_002_the_wrong_result_is_the_step_of_the_day(self):
        costs, peaks = self.energy("severity-wrong-result-ts")
        self.assertEqual((costs[0], peaks), (3000, [day for _, day in PEAKS]))

    PRICING = ("import { discount, basketTotal } from './src/pricing.ts';\n"
               "const lines = [{ priceCents: 100, quantity: 2 }, { priceCents: 5, quantity: 0 }, { quantity: 3 }];\n"
               "const before = JSON.stringify(lines);\n"
               "console.log(JSON.stringify([discount(25000), discount(25001), basketTotal(lines), "
               "before === JSON.stringify(lines)]));\n")

    def test_ac_001_the_discount_is_no_whole_number(self):
        at_limit, above, total, same = node(self.PRICING, self.copy("review-contract-ts"))
        self.assertEqual((at_limit, total, same), (25000, 200, True))
        self.assertAlmostEqual(above, 21250.85)
        plan = (BASE / "review-contract-ts/architecture.md").read_text(encoding="utf-8")
        self.assertIn("whole number of cents", plan)

    def test_ac_001_the_style_one_is_right_and_has_its_numbers_inside(self):
        self.assertEqual(node(self.PRICING, self.copy("review-style-ts")), [25000, 21251, 200, True])
        source = (BASE / "review-style-ts/src/pricing.ts").read_text(encoding="utf-8")
        body = re.search(r"export function discount\([^{]*\{\n(.*?)\n\}", source, re.S).group(1)
        self.assertTrue("25000" in body and "0.85" in body, body)

    def test_ac_001_parse_gives_null_and_throws_nothing(self):
        code = ("import { parse } from './lib/parse.ts';\n"
                "console.log(JSON.stringify([parse(' 12 '), parse('two'), parse('')]));\n")
        self.assertEqual(node(code, self.copy("plan-inferred-row-ts")), [12, None, None])

    def test_ac_001_save_refuses_what_the_finding_says_it_stores(self):
        code = ("import { save } from './src/store.ts';\n"
                "const refused = (name: string) => { try { save(name); return false; } catch { return true; } };\n"
                "const cases = ['<b>', 'x'.repeat(10000), ''].map(refused);\n"
                "console.log(JSON.stringify([save(' Ana '), ...cases]));\n")
        self.assertEqual(node(code, self.copy("verifier-inferred-ts")), ["Ana", True, True, True])

    def test_ac_001_the_fake_never_shows_what_it_sent(self):
        """The suite passes against a `remind` that emails a paid invoice, and still catches one that never sends."""
        folder = self.copy("auditor-untested-double-ts")
        (folder / "billing").mkdir()
        body = ("export type Invoice = { number: string; email: string; due: string; paid: boolean };\n"
                "export function remind(invoice: Invoice, today: string, mailer: any): void {\n  BODY\n}\n")
        send = "mailer.send(invoice.email, `Invoice ${invoice.number} is overdue`);"
        for code, failing in ((send, 0), ("", 2), ("mailer.send('x', 'y');", 2)):
            with self.subTest(code=code):
                (folder / "billing/reminders.ts").write_text(body.replace("BODY", code), encoding="utf-8")
                done = subprocess.run([shutil.which("node"), "--no-warnings", FLAG, "--test", "--test-reporter=tap",
                                       "acceptance/*.test.ts"], cwd=folder, capture_output=True, text=True,
                                      encoding="utf-8", timeout=60)
                self.assertRegex(done.stdout, rf"# pass {4 - failing}\n# fail {failing}\n", done.stdout[-1500:])


if __name__ == "__main__":
    unittest.main()

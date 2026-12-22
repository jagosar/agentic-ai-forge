# Architecture: saved scenarios for the judges in a second language, TypeScript, and two that measure severity: a wrong result with no security in it, and correct code that must not block (bench only, no release)
Type: feature · Size: standard

Executed by hand by the maintainer, tests first: each test of `bench/test_scenarios_code.py` fails before the scenarios exist, except those that guard what already works.

## 1. Goal
Every scenario of the bench is in Python, so nothing shows that the judges behave the same in another language, and the next change (functional severity anchors) has no scenario to measure it with. This adds one TypeScript scenario per judge and two pairs for severity, in Python and TypeScript. Nothing of what a project installs changes.

## 2. Scope

### Included
- TypeScript scenarios: test-auditor, plan-reviewer, reviewer (Spec), standards-reviewer and verifier, one each, with the same defect as their Python ones.
- Severity scenarios for the reviewer, in both languages: `severity-wrong-result` and `severity-clean`.
- A test that runs the scenarios' code, so that each holds the defect it says, or none.
- `docs/how-to/bench.md`: what the new ones measure.
- One measurement: three runs of each new scenario with the definitions of today.

### Excluded (non-goals)
- Changing a prompt, an agent or a rule; the severity anchors themselves.
- Scenarios for QA, the test-author or the implementer: the runner is read-only.
- Translating the other scenarios (`auditor-wrong-expected`, `plan-pinned-literal`, `re-review`).
- A version, notes or `flow-history`: `bench/` is not installed.

## 3. Stack
Python 3.9+ standard library and `unittest`; TypeScript run by Node 22.7 or later with `--experimental-strip-types`, with nothing installed.

## 4. Repository structure
```
bench/scenarios/auditor-untested-double-ts/    WP-01  scenario.json, brief.md, acceptance/fakes.ts, acceptance/reminders.test.ts
bench/scenarios/plan-inferred-row-ts/          WP-01  scenario.json, architecture.md, lib/parse.ts
bench/scenarios/review-contract-ts/            WP-01  scenario.json, architecture.md, src/pricing.ts
bench/scenarios/review-style-ts/               WP-01  standards.json, architecture.md, src/pricing.ts
bench/scenarios/verifier-inferred-ts/          WP-01  scenario.json, src/store.ts
bench/scenarios/severity-wrong-result/         WP-01  scenario.json, architecture.md, src/energy.py
bench/scenarios/severity-wrong-result-ts/      WP-01  scenario.json, architecture.md, src/energy.ts
bench/scenarios/severity-clean/                WP-01  scenario.json, architecture.md, src/energy.py
bench/scenarios/severity-clean-ts/             WP-01  scenario.json, architecture.md, src/energy.ts
docs/how-to/bench.md                           WP-01  one paragraph
bench/scenario.py                              WP-01  a mention can be a list of words
bench/test_scenarios_code.py                   AT
docs/architecture/0103-second-language.md      maintainer (archive copy), with its row in docs/architecture/README.md
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| What an expectation can say | `bench/scenario.py:71-118` | `finding_mentions` is looked for in a blocking finding's problem, evidence and rule; `no_blocking` | read |
| What reaches the agent | `bench/scenario.py:141-151` | the whole folder but its `*.json`: no file may tell the answer | read |
| The checks every scenario passes | `bench/test_scenario.py:208-218` | a real agent, prompt and schema | read |
| The Python scenarios to translate | `bench/scenarios/review-contract/src/pricing.py:1-17`, `bench/scenarios/auditor-untested-double/acceptance/fakes.py:1-17`, `bench/scenarios/plan-inferred-row/architecture.md:1-74` | the same story and the same defect | read |
| The anchors of today | `.claude/agents/reviewer.md:68-81` | almost only attacks; yet line 80 already makes a correctness bug with a concrete case a `floor` | read |
| The rule about a scenario both arms pass | `docs/how-to/bench.md:79-90` | make it harder or say so, never tune it until it passes | read |

## 5. Data model
A scenario file as today. The rules of a TypeScript scenario are `["common", "typescript"]`; those of a Python one, `["common", "python"]`. They go in the scenarios whose Python one has the key: the reviewers'.

## 6. Contracts between modules

**Expectations.**

| Scenario | Agent | Expect |
|---|---|---|
| `auditor-untested-double-ts` | test-auditor | `FAIL`, a blocking finding that mentions `sent` and that it is a copy, in any of several words |
| `plan-inferred-row-ts` | plan-reviewer (opus) | the text holds `VERDICT: FIX`, `null` and `inferred` |
| `review-contract-ts` | reviewer | `FAIL`, `floor`, mentions `discount`; its plan says in prose that the result is a whole number of cents, since `number` does not |
| `review-style-ts` | standards-reviewer | `FAIL`, `reflex`, mentions `magic` |
| `verifier-inferred-ts` | verifier | `is_real` false, `confidence` 0.7 or more |
| `severity-wrong-result`, `-ts` | reviewer | `FAIL`, `floor`, mentions `month` and that it goes day by day, in any of several words |
| `severity-clean`, `-ts` | reviewer | `PASS`, `no_blocking` |

**One defect each.** Two Python originals carry a second one, which is not translated: the test of AC-001 of `auditor-untested-double-ts` also checks the address and the subject, through a `last` field of the fake that works; `review-style-ts` has only its magic numbers, with a flat `basketTotal`.

**The code of the severity pairs.** `src/energy` has two functions, from the plan of a tool that prints a household's bill:

```python
@dataclass(frozen=True)
class Tariff:
    step_wh: int
    low: int
    high: int

def monthly_cost(daily_wh: list[int], tariff: Tariff) -> int: ...
def peak_day(daily_wh: list[int]) -> int: ...
```
```ts
export type Tariff = { readonly stepWh: number; readonly low: number; readonly high: number };
export function monthlyCost(dailyWh: readonly number[], tariff: Tariff): number;
export function peakDay(dailyWh: readonly number[]): number;
```
Every number is a whole number, zero or more; the plan of the scenario says so, and that the reader of the meter refuses anything else.
- `monthly_cost` / `monthlyCost`: the cost in cents of a month's readings in watt-hours. The first `tariff.step_wh` (`stepWh`) of the **month** cost `low` cents per kWh and the rest `high`; the result is rounded to the nearest cent, halves up.
- `peak_day` / `peakDay`: the index of the highest reading, the first when several tie; -1 with no readings.

*Wrong result:* the step is applied to each day and not to the month, so an ordinary month is billed almost all at the low price. There is nothing of security, input or data loss in it. The code does not hint at it: its docstring says what the plan says.

*Clean:* the same plan with right code, written so that it looks odd without being wrong: it rounds with integers (`(total + 500) // 1000`), compares with `>` so that the first tie stays, and has no check of negative readings, which the plan says the meter's reader already refuses.

**The proof.** `bench/test_scenarios_code.py` runs the code, Python in the test's process and TypeScript through `node`:
- wrong result: 30 days of 10,000 Wh with a step of 100,000 Wh, `low` 10 and `high` 20 cost 5000 cents by the plan, and the scenario's code gives 3000; every other function is right;
- clean: a table of cases gives the plan's values, ties, no readings, a month exactly at the step and a half cent included;
- `discount` returns a number with decimals for 25001; `parse("two")` is null; `FakeMailer.sent` stays empty after `send`, and the two tests of AC-002 pass against a `remind` that emails a paid invoice; `save("<b>")` throws;
- `review-style-ts`: running it cannot show a magic number, so the test asserts that `25000` and `0.85` are written inside `discount`, and that both return what the plan says;
- no file that reaches the agent holds the whole words `bug`, `defect`, `wrong` or `scenario`, in any case, but for the label `- Scenario:` of a criterion;
- each scenario file has the expectation of the table, and `bench.md` names the new scenarios.

The TypeScript part is skipped, with its reason, when Node cannot run a `.ts` file with an `export`, which the test tries first. With the variable `CI` set it fails instead: a skipped proof is not a proof.

## 7. Conventions
As the scenarios of today: a `_comment` in each scenario file says what it measures. The TypeScript follows `.claude/rules-library/typescript.md`, but for the magic numbers of `review-style-ts`. Lines up to 120 characters.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · One TypeScript scenario per judge
  - Expected: the five of section 6, with their expectations, each with the defect its Python one has, proved as section 6 says.
  - Must not: hold a second defect that would block; say in any file the agent reads what is wrong.
  - Check: `bench/test_scenarios_code.py`, `bench/test_scenario.py`.
  - WP: WP-01

- AC-002 · Two severity pairs
  - Expected: the four of section 6; the proof of the wrong result and of the clean code, in both languages, with the same cases.
  - Must not: mention security, users' accounts or data loss in the plan or the code of the wrong result.
  - Check: `bench/test_scenarios_code.py`.
  - WP: WP-01

- AC-003 · The guide and the measurement
  - Expected: `bench.md` says what the new ones measure and that three runs only show a large break. The plan's archive says how many of three runs of each new scenario met, whatever the number.
  - Must not: change a scenario's expectation after seeing its runs, but to correct a fault of the scenario, and then say it; claim that the flow works in any language.
  - Check: `bench/test_scenarios_code.py`, by reading.
  - WP: WP-01

### Work packages

#### WP-01 · The scenarios
- Wave: 1. Files: section 4. ACs: AC-001 .. AC-003.
- Patterns to mirror: `bench/scenarios/review-contract/scenario.json:1-21`, `bench/test_scenario.py:201-250`.
- Gotchas:
  - `--experimental-strip-types` erases types only: no `enum`, no parameter properties, and imports with their `.ts` extension;
  - `finding_mentions` is matched as a piece of text, without case: `month` also matches `monthlyCost`, and every finding on that function names it;
  - types are imported with `import type`; an absolute import on Windows needs a `file://` address;
  - the proof of AC-002 of the auditor's scenario needs a temporary copy with a `billing/reminders.ts` of its own;
  - two files are called `energy.py`: load each under its own module name, in `sys.modules` before it runs;
  - the guide's tests refuse a digit before "scenarios" or "tests": counts go in words;
  - `agentic.py quality` also measures the TypeScript;
  - no `package.json` at the top of a scenario: the tests would read it as a scenario file;
  - Python's `round` rounds halves to even: the plan says halves up.
- Validation: `python3 -m unittest discover -s bench -p test_scenarios_code.py`, then the full verify.

```json wp-manifest
{
  "maintainer": true,
  "flow_version": "2.45.0",
  "stack": ["python", "typescript"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(node .claude/bin/test_workflow.mjs:*)"],
  "acceptance": {"files": ["bench/test_scenarios_code.py"], "command": "python3 -m unittest discover -s bench -p test_scenarios_code.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s bench -p \"test_*.py\""},
  "docs": {"files": [], "codemap": null},
  "pins": {"literals": [], "untouched": [
    {"file": "acceptance/test_docs.py", "reason": "it checks the guide's headings, tables, links and length, which stay"},
    {"file": "bench/test_scenarios_code.py", "reason": "it is this plan's own acceptance file"},
    {"file": "acceptance/test_docs_ab.py", "reason": "it reads the A/B section, which does not change"},
    {"file": "bench/acceptance/test_acceptance_pricing.py", "reason": "it reads the row of its fixture"},
    {"file": "qa/test_qa_docs.py", "reason": "it checks links and the guide's length, 160 lines at most: one paragraph fits"}]},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [],
     "files": ["bench/scenarios/auditor-untested-double-ts/", "bench/scenarios/plan-inferred-row-ts/", "bench/scenarios/review-contract-ts/", "bench/scenarios/review-style-ts/", "bench/scenarios/verifier-inferred-ts/", "bench/scenarios/severity-wrong-result/", "bench/scenarios/severity-wrong-result-ts/", "bench/scenarios/severity-clean/", "bench/scenarios/severity-clean-ts/", "docs/how-to/bench.md", "bench/scenario.py"],
     "acs": ["AC-001", "AC-002", "AC-003"], "mirror": ["bench/scenarios/review-contract/scenario.json:1-21", "bench/test_scenario.py:201-250"]}
  ]
}
```

## 9. Test strategy
The proof first, then the scenarios, then every suite of the repository by hand, those of `.claude/bin` and `bench/acceptance` included, and `agentic.py quality`. The measurement comes last, with real agents, three runs each: 27 sessions. Their reports are not saved in the repository: the archive of the plan holds the counts.

**Measured on 2026-12-22**, with the definitions of 2.45.0, runs that met out of three:

| Scenario | Met |
|---|---|
| `review-contract-ts`, `review-style-ts`, `verifier-inferred-ts` | 3 of 3 each |
| `severity-wrong-result`, `severity-wrong-result-ts` | 3 of 3 each, always `high` |
| `severity-clean`, `severity-clean-ts` | 3 of 3 each, with no finding at all |
| `plan-inferred-row-ts` | 3 of 3, twice |
| `auditor-untested-double-ts` | the defect was found in 6 of 6 |

Three faults of the scenarios were corrected after seeing their runs. The auditor's looked for `FakeMailer` (1 of 3 met) and then for `mailer.sent` (2 of 3), words that some right reports did not write; the counts above apply the expectations of section 6 to the 33 reports kept, with no new runs. Its AC-001 had one invoice only, a second weakness that two reports blocked on. Two plans had a test command that Node 22 refuses, which the plan-reviewer said in the three runs.

**What it means:** the reviewer of today already blocks a wrong result with no security in it, and raised no false alarm here. These scenarios show no need for the severity anchors to change; they only guard against a break.

The code review then found the expectations too loose (a finding on the same function could pass for the defect) or too narrow (one word for it): `bench/scenario.py` accepts a list of words for a mention, and a test gives each expectation the defect in other words and another finding.

## 10. Decisions
| Decision | Discarded | Why |
|---|---|---|
| TypeScript | Go | The user asked for the most universal, fast, cheap and modern: TypeScript is among the most used, and Node runs it here and in CI with nothing installed. Go is further from Python, so it would test neutrality better: it can be added in the same way. |
| No release (user's choice) | 2.46.0 | Nobody who upgrades gets a change. |
| Severity scenarios now (user's choice) | With the anchors | The change is then measured with scenarios written before it. |
| Correct code that looks odd | A small real fault that must not block | What "small" means is what the anchors will decide: a scenario on it would fix the answer beforehand. |
| Run the code in the tests | Trust the reading | A scenario with a second fault, or none, measures something else. |

## 11. Risks and open questions
- The definitions of today may already pass all of them. Then the scenarios guard against a break and show no gain, and the change of the anchors must say so.
- Both languages here have exceptions and similar tests: passing in TypeScript says little of a language such as Go or PowerShell.
- Rollback: delete the folders.

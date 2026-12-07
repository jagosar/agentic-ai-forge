# Architecture: a run never ends OK while QA leaves a test red (issue 163; agentic-flow 2.24.12)
Type: change · Size: standard

## 1. Goal

In issue 163, QA found a real defect in the cycle's code: a clock offset broken by `time.Duration` saturation. It left a red test that reproduces the defect and classified it `finish`, which never blocks (`qa.md:54`). The run ended `OK`: no fix cycle, a red test in the repository, and nothing pending.

Decision, taken in auto mode at the user's request: option 1 of the issue. Each test QA leaves red on purpose (`red_tests`) becomes a blocking `red test` pending item. The item carries the test, its defect, the defect's package and its severity. A run can no longer end `OK` with a red test it created.

The `finish` tier still means "no fix cycle". The person decides whether to fix the defect or keep the test.

## 2. Scope

### Included

- Both engines: `red_test_items(qa)` and its JS twin. Their items join QA's baseline pending list.
- The presentation in `/implement` and `qa.md` say that a red test keeps the run from ending `OK`.
- Conformance:
  - one new scenario;
  - the existing red-test scenario's expected result changes from `OK` to `REVIEW`.
- Docs and release 2.24.12.

### Excluded (non-goals)

- Checking that a defect's severity agrees with the wording of QA's plan (option 3 of the issue).
- Making `finish` defects start a fix cycle.

## 3. Stack

Python 3.9+ (standard library only), and the Node.js the CI uses for `test_workflow.mjs`.

## 4. Repository structure

```
.claude/bin/findings.py                  WP-01  RED_TEST_PROBLEM, red_test_items
.claude/bin/pipeline.py                  WP-01  the QA baseline gains red_test_items(qa)
.claude/workflows/agentic-implement.js   WP-01  redTestItems, the same baseline
.claude/bin/conformance.json             WP-01  one scenario
.claude/bin/test_qa_baseline.py          WP-01  the red-test scenario now ends REVIEW (line 66)
.claude/commands/implement.md            WP-01  the QA bullet names the red-test items
.claude/agents/qa.md                     WP-01  the red_tests line says a red test keeps the run from OK
docs/how-it-works.md                     WP-02
.claude-plugin/plugin.json               WP-02  2.24.12
.claude/bin/upgrade.py                   WP-02  NOTES["2.24.12"]
.claude/flow-budget.json                 WP-02
.claude/bin/test_acceptance_v222.py      WP-02  its version pin
.claude/bin/test_cycle_j.py              AT     the acceptance tests of this design
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| QA's report: `red_tests` is a list of `{test, defect}`; each defect carries `id`, `tier`, `severity` and `wp` | `.claude/agents/qa.md:54-71`, `.claude/workflows/agentic-implement.js:84` | `red_test_items` reads both lists defensively | read |
| `_qa_lists(qa)` already reads the open defects and the red test names | `.claude/bin/findings.py:398-405` | Same defensive style | read |
| `qa_not_run_items` / `qaNotRunItems` build pending items from a QA report | `.claude/bin/findings.py:310-328`, `.claude/workflows/agentic-implement.js:282-292` | The pattern to mirror; `red_test_items` sits next to them | read |
| The QA judge builds `baseline` (design, no WP, needs review, needs validation, not run) and ends `OK` only when no pending item `blocks()` | `.claude/bin/pipeline.py:670-692`, `.claude/workflows/agentic-implement.js:1201-1220` | `baseline` gains `red_test_items(qa)` at its end | read |
| `blocks()` is true for an item whose `tier` is `floor` | `.claude/bin/findings.py:36-42`, `.claude/bin/findings.py:72-77` | The red-test item carries `tier: "floor"` | read |
| The existing scenario "a QA test left red on purpose does not block the verification after a fix", and its test, pin `OK` | `.claude/bin/test_qa_baseline.py:63-71` | Its expected result becomes `REVIEW`, with `red test` in `pending`; its other assertions still hold | read |
| The QA bullet of the presentation in `/implement` | `.claude/commands/implement.md:66` | Gains one sentence | read |

## 5. Data model

```python
{"type": "red test", "tier": "floor", "severity": "<the defect's severity, else medium>", "wp": "<the defect's wp>",
 "test": "<red_tests[].test>", "defect": "<red_tests[].defect>", "problem": RED_TEST_PROBLEM}
RED_TEST_PROBLEM = ("QA left this test red on purpose for a defect the run did not fix: fix the defect, or decide "
                    "to keep the test red")
```

## 6. Contracts between modules

```python
# .claude/bin/findings.py
def red_test_items(qa):
    """One blocking pending item per test QA left red on purpose: each red_tests entry with a non-empty string
    `test`, once each, in order. It carries its defect's wp and severity when that defect is in qa["defects"].
    [] when the report is not a dict or has no list."""
```

```js
// .claude/workflows/agentic-implement.js: redTestItems(qa), with the same rule and the same texts
```

## 7. Conventions

The same as designs 0048 and 0049:
- mirror each module's style;
- lines of at most 120 characters;
- the same texts in both engines;
- tests named `test_ac_00N_<behaviour>`.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · A red test left by QA keeps the run from ending OK (#163)
  - Scenario: the conformance scenario `a test QA leaves red keeps the run from OK`. QA passes with one `finish` defect `D1` (severity `low`, package `WP-01`) and `red_tests: [{"test": "test_d1", "defect": "D1"}]`. Nothing else is pending.
  - Expected:
    - both engines agree;
    - `result` is `REVIEW`;
    - `pending` holds `red test`;
    - `fix_cycles` is 0.
  - Must not: end `OK`, or start a fix cycle for the `finish` defect.
  - Check: `test_cycle_j.py`. Fails on `main`, where the result is `OK`.
  - WP: WP-01

- AC-002 · The red-test item carries what the person needs, and is built defensively
  - Action: call `findings.red_test_items` on three reports:
    - (a) the AC-001 report;
    - (b) `{"red_tests": [{"test": "t"}, {"test": "t"}, {"test": ""}, 3]}`;
    - (c) `None`.
  - Expected:
    - (a) gives one item: `test` `test_d1`, `defect` `D1`, `wp` `WP-01`, `severity` `low`, `tier` `floor`;
    - (b) gives one item, with `wp` None and `severity` `medium`;
    - (c) gives `[]`;
    - a line of `implement.md` holds both `red test` and `REVIEW`;
    - the `red_tests` line of `qa.md` holds `OK`.
  - Check: `test_cycle_j.py`.
  - WP: WP-01

- AC-003 · Docs and release 2.24.12
  - Expected:
    - `plugin.json` version is at least 2.24.12;
    - `NOTES["2.24.12"]` comes directly before `"2.24.11"` and names `163`;
    - `docs/how-it-works.md` holds `red test` and does not hold `2.24.12`;
    - no stale version pin;
    - `agentic.py quality` exits 0.
  - Check: `test_cycle_j.py`, skipped outside the flow's repo.
  - WP: WP-02

### Work packages

#### WP-01 · Red-test items in both engines

- Wave: 1.
- Files: `.claude/bin/findings.py`, `.claude/bin/pipeline.py`, `.claude/workflows/agentic-implement.js`, `.claude/bin/conformance.json`, `.claude/bin/test_qa_baseline.py`, `.claude/commands/implement.md`, `.claude/agents/qa.md`.
- ACs: AC-001, AC-002.
- Patterns to mirror:
  - `.claude/bin/findings.py:310-328`;
  - `.claude/workflows/agentic-implement.js:282-292`.
- Validation:
  - `node .claude/bin/test_workflow.mjs`;
  - `python3 -m unittest discover -s .claude/bin -p test_pipeline.py`;
  - `python3 -m unittest discover -s .claude/bin -p test_qa_baseline.py`;
  - `python3 -m unittest discover -s .claude/bin -p test_cycle_j.py -k ac_001 -k ac_002`.

#### WP-02 · Docs and release 2.24.12

- Wave: 2.
- Files: `docs/how-it-works.md`, `.claude-plugin/plugin.json`, `.claude/bin/upgrade.py`, `.claude/flow-budget.json`, `.claude/bin/test_acceptance_v222.py`.
- ACs: AC-003.
- Patterns to mirror: `.claude/bin/upgrade.py:156-163`.
- Validation (by hand): the whole suite, `acceptance`, `qa`, `test_workflow.mjs` and `agentic.py quality`.

```json wp-manifest
{
  "maintainer": true,
  "stack": ["python", "typescript"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(node .claude/bin/test_workflow.mjs)", "Bash(python3 .claude/bin/agentic.py quality)"],
  "acceptance": {"files": [".claude/bin/test_cycle_j.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_j.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": ["docs/assets/"], "codemap": null},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [], "files": [".claude/bin/findings.py", ".claude/bin/pipeline.py", ".claude/workflows/agentic-implement.js", ".claude/bin/conformance.json", ".claude/bin/test_qa_baseline.py", ".claude/commands/implement.md", ".claude/agents/qa.md"],
     "acs": ["AC-001", "AC-002"], "mirror": [".claude/bin/findings.py:310-328", ".claude/workflows/agentic-implement.js:282-292"]},
    {"id": "WP-02", "wave": 2, "depends_on": ["WP-01"], "files": ["docs/how-it-works.md", ".claude-plugin/plugin.json", ".claude/bin/upgrade.py", ".claude/flow-budget.json", ".claude/bin/test_acceptance_v222.py"],
     "acs": ["AC-003"], "mirror": [".claude/bin/upgrade.py:156-163"]}
  ]
}
```

## 9. Test strategy

- The conformance scenarios and the AC-002 unit checks.
- `test_cycle_j.py` is written first.
- The plan is executed by hand.

## 10. Decisions

All of these were taken in auto mode, at the user's request.

| Decision | Discarded | Why |
|---|---|---|
| A red test left by QA is a blocking pending item (option 1) | Only listing it in the presentation (option 2); also checking the severity wording (option 3) | A red test in the repository fails the next run's baseline and hides regressions as pre-existing failures. The person must see it, and `OK` must mean the repository is green |
| `finish` still starts no fix cycle | Fixing every `finish` defect | `finish` is qa.md's triage, which the flow relies on to bound its cost; the person decides |
| The existing red-test scenario now ends `REVIEW` | Keeping it `OK` | It is exactly the case of issue 163 |
| Version 2.24.12 | 2.25.0 | A small change in behaviour |

## 11. Risks and open questions

- Runs whose QA leaves `finish` tests red now end in `REVIEW` instead of `OK`. This is intended, and it shows in the nightly results.
- Rollback: install 2.24.11.

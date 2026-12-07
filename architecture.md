# Architecture: a package in a fix cycle can report a flaky test with evidence (issue 185; agentic-flow 2.24.11)
Type: change · Size: standard

## 1. Goal

In cycle 28 of the xmm-test-tool nightly, verification failed on AC-1100, which belongs to WP-06, so the fix cycle sent WP-06 to fix it. The failure was a race under load, not a defect, so the package changed nothing. The cycle was spent. Today a fixer has no way to answer "my code is right; this test fails intermittently". Its only BLOCKED exits are design and acceptance, and a BLOCKED fix stops the whole run.

After this change, a package in a fix cycle can return `BLOCKED` with `blocker.in: "flaky"`. Its report must give the failing tests and the evidence: the commands it ran and their results, with the test passing alone at least 3 times. The flow then does three things:

1. It closes the fix stage normally. The package counts as done.
2. It records a `flaky test` pending item for a person, with that evidence, and adds an entry to the result's `flaky_claims`.
3. It sends that package no further fix attempt in this run. Its later defects go to the fix-limit pending item, as for any package past its limit.

The run then ends in `REVIEW`, never `OK`, while verification stays red.

## 2. Scope

### Included

- The report schema in both engines: `blocker.in` gains `"flaky"`.
- The fix prompt gains one sentence in the spec and its JS twin, and only the fix prompt. A first implementation has no failing test to judge.
- The close-stage mark: in a fix wave, a flaky BLOCKED report is `done`.
- After a fix cycle, in both engines: the pending item, `flaky_claims`, and the package's fix count raised to the limit.
- Two conformance scenarios, plus the summary and compared keys.
- Docs and release 2.24.11.

### Excluded (non-goals)

- Retrying a failing test automatically (issue 168).
- Running the test several times on the flow's side to check the claim. The person decides with the evidence.
- A flaky claim in a first implementation wave: it stays a blocker, as today.

## 3. Stack

Python 3.9+ (standard library only), and the Node.js the CI uses for `test_workflow.mjs`.

- Unit and acceptance tests: `python3 -m unittest discover -s .claude/bin -p "test_*.py"`
- The workflow: `node .claude/bin/test_workflow.mjs`
- Quality limits: `python3 .claude/bin/agentic.py quality`

## 4. Repository structure

```
.claude/workflows/pipeline-spec.json     WP-01  the report schema's blocker.in; the fix prompt's sentence
.claude/workflows/agentic-implement.js   WP-01  REPORT_SCHEMA, FLAKY_BLOCKER, waveStates, fixCycle, flaky_claims
.claude/bin/pipeline_parts.py            WP-01  wave_states: a flaky fix report is done; is_flaky
.claude/bin/pipeline.py                  WP-01  fix_cycle records the claim; flaky_claims in the run
.claude/bin/conformance.json             WP-01  two scenarios (AC-001, AC-002)
.claude/bin/test_pipeline.py             WP-01  flaky_claims in summarize and the compared keys
.claude/bin/test_workflow.mjs            WP-01  flaky_claims in the --dump summary
docs/how-it-works.md                     WP-02
.claude-plugin/plugin.json               WP-02  2.24.11
.claude/bin/upgrade.py                   WP-02  NOTES["2.24.11"]
.claude/flow-budget.json                 WP-02
.claude/bin/test_acceptance_v222.py      WP-02  its version pin, and the blocker.in enum it pins (line 208)
.claude/agents/implementer.md            WP-02  the report's blocker.in values gain flaky
.claude/bin/test_cycle_i.py              AT     the acceptance tests of this design
.claude/flow-history.json                by hand, last commit
docs/architecture/0049-*.md, README.md   by hand, when the design is approved (archive)
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| The report schema: `blocker.in` takes `design` or `acceptance` | `.claude/workflows/agentic-implement.js:41-53`, `.claude/workflows/pipeline-spec.json:245-258` | Gains `flaky` in both places | read |
| The fix prompt ends with the acceptance-blocker sentence. Python renders the spec's `fix` text; the JS writes the same text inline | `.claude/workflows/pipeline-spec.json:16`, `.claude/workflows/agentic-implement.js:363-365`, `.claude/workflows/agentic-implement.js:575-585` | `FLAKY_BLOCKER` goes right after `ACCEPTANCE_BLOCKER` in the fix prompt, word for word in both (section 6), before `{retry}` | read |
| `wave_states` / `waveStates`: DONE and DONE_WITH_CONCERNS are `done`, no report is `error`, anything else is `blocker`; a fix wave adds `@N` | `.claude/bin/pipeline_parts.py:83-89`, `.claude/workflows/agentic-implement.js:420` | In a fix wave (counts given), a BLOCKED report with `blocker.in == "flaky"` is `done` | read |
| `run_waves` stops a fix wave whose close fails with "the fix ended with blockers or writes outside ownership"; the acceptance repair runs only in implement waves | `.claude/workflows/agentic-implement.js:640-668` | Unchanged: the flaky mark is `done`, so the close passes | read |
| `fix_cycle` / `fixCycle` runs the waves, then raises `fix_count` for each package | `.claude/bin/pipeline.py:411-428`, `.claude/workflows/agentic-implement.js:810-826` | After that, each package whose last report is flaky gets its claim recorded and `fix_count[wp] = max_fix_cycles` | read |
| `split_by_limit` sends a package's defects past `max_fix_cycles` to `limit_pending` as `fix limit reached` | `.claude/bin/pipeline.py:167-174`, `.claude/workflows/agentic-implement.js:496-503` | This is why the raised count ends the package's fixing | read |
| `pending_now` / `pendingNow` joins the pending lists | `.claude/bin/pipeline.py:163-165`, `.claude/workflows/agentic-implement.js:467-473` | The flaky items join it (`flaky_pending` / `flakyPending`) | read |
| The run's initial keys | `.claude/bin/pipeline.py:69-76`, `.claude/workflows/agentic-implement.js:392` | Gain `flaky_claims: []` | read |
| The conformance summary, the keys both engines must agree on, and the JS dump | `.claude/bin/test_pipeline.py:165-190`, `.claude/bin/test_pipeline.py:236-246`, `.claude/bin/test_workflow.mjs:620-632` | Gain `flaky_claims` | read |
| A scenario's verify sequence and per-round reports: `"verify": [failing, null]`, `"reports": {"implementer": {"WP-02": [{}, {...fix report}]}}` | `.claude/bin/conformance.json:2300-2340` (scenario "a fix wave blocked by the acceptance tests is not repaired") | The two new scenarios have the same shape | read |
| A test pins the old enum: `self.assertEqual(blocker["in"]["enum"], ["design", "acceptance"])` | `.claude/bin/test_acceptance_v222.py:206-210` | WP-02 changes it to `["design", "acceptance", "flaky"]`; red between the waves | read |
| The implementer's report section describes `blocker.in` | `.claude/agents/implementer.md:70` | WP-02 adds `flaky`: in a fix only, with the tests in `missing` and the evidence in `options` | read |
| The pending item must block: `blocks()` gives `floor` to an item whose `tier` is `floor` | `.claude/bin/findings.py:36-42`, `.claude/workflows/agentic-implement.js:1199-1207` | The flaky item carries `tier: "floor"`, so the run ends `REVIEW` even if a later verification passes | read |
| `agentic-implement.js` is at 1222 lines against an allowance of 1245 (stored 1215) | `.claude/quality-baseline.json:54-57` | About 15 new lines; every line at most 120 characters | read |

## 5. Data model

```python
# an entry of run["flaky_claims"]
{"wp": "WP-02", "fix_cycle": 1, "tests": "<blocker.missing>", "evidence": ["<blocker.options>", ...]}
# fix_cycle is run["fix_cycles"] at the time of the claim (the cycle number), not fix_count[wp]
# a pending item
{"type": "flaky test", "severity": "medium", "tier": "floor", "wp": "WP-02",
 "problem": "the package says these tests fail intermittently, not because of its code: a person decides",
 "tests": "<blocker.missing>", "evidence": [...]}
```

## 6. Contracts between modules

```text
FLAKY_BLOCKER (the same text in the spec's fix prompt and in the JS):
" If a failing test is not caused by your code (it passes when you run it alone at least 3 times and fails only
under load or with the whole suite), change nothing for it and return BLOCKED with blocker.in \"flaky\", in missing
each such test, and in options each command you ran with its result."
```

```python
# .claude/bin/pipeline_parts.py
def is_flaky(report):
    """A BLOCKED report whose blocker is a dict with in == "flaky" and a non-empty `options` list (the evidence).
    Without evidence the report stays a blocker, as any BLOCKED fix."""
def wave_states(wp_ids, reports, fix_count=None):  # a flaky report is "done" when fix_count is given
```

```python
# .claude/bin/pipeline.py, Pipeline.fix_cycle, after fix_count is raised
for wp in by:
    rep = self.run["work_packages"].get(wp)
    if is_flaky(rep):
        self.record_flaky(wp, rep)   # flaky_claims entry, flaky_pending item, fix_count[wp] = max_fix_cycles
```

```js
// .claude/workflows/agentic-implement.js: isFlaky, waveStates, fixCycle and recordFlaky mirror the Python.
// flakyPending joins pendingNow; run.flaky_claims starts as [].
```

## 7. Conventions

- Mirror the module being edited: no type annotations, short functions, early returns, and a comment naming the design (0049).
- `FLAKY_BLOCKER` and the pending item's `problem` text are identical in both engines; the conformance `prompts` comparison checks the first.
- Lines of at most 120 characters. Functions of at most 60 lines.
- The acceptance tests are named `test_ac_00N_<behaviour>`.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · A package in a fix cycle can report a flaky test, and the run goes on to a person (#185)
  - Scenario: the conformance scenario `a package in a fix cycle reports a flaky test`.
    - Verification fails twice with suspect `WP-02`, phase `tests`.
    - `WP-02`'s fix report is `{"status": "BLOCKED", "blocker": {"missing": "test_ac_002 fails under load only", "section": "8", "in": "flaky", "options": ["pytest -k test_ac_002 x3: 3 passed"]}}`.
  - Action: run the scenario in both engines.
  - Expected:
    - both engines agree on `result`, `pending`, `gates`, `agents` and `flaky_claims`;
    - the gates hold `close-stage 1 WP-02=done@1 --fix`;
    - `pending` holds `flaky test`;
    - `flaky_claims` is `[{"wp": "WP-02", "fix_cycle": 1}]`, as the summary keeps it;
    - `WP-02 (fix)` runs once, although `max_fix_cycles` is 2;
    - `result` is `REVIEW`;
    - the fix prompt holds `blocker.in "flaky"`.
  - Must not: stop with "the fix ended with blockers", send WP-02 a second fix, or end `OK`.
  - Check: `test_cycle_i.py`. Fails on `main`: the scenario does not exist, and the mark is `blocker`.
  - WP: WP-01

- AC-002 · Other BLOCKED fixes keep today's behaviour
  - Scenario: the existing scenario `a fix wave blocked by the acceptance tests is not repaired`, and a new one, `a flaky claim in a first implementation is a blocker`, where WP-01's first report is BLOCKED with `in: "flaky"`.
  - Expected: both stop with their current details (`the fix ended with blockers or writes outside ownership`, and `the wave ended with blockers, missing reports or writes outside ownership`); `flaky_claims` is empty; the engines agree.
  - Must not: treat an `acceptance` or `design` blocker, or a flaky claim outside a fix, as done.
  - Check: `test_cycle_i.py`.
  - WP: WP-01

- AC-003 · Docs and release 2.24.11
  - Expected:
    - `plugin.json` version is at least 2.24.11;
    - `upgrade.NOTES` has `"2.24.11"` directly before `"2.24.10"`, and its text names `185`;
    - `docs/how-it-works.md` holds `flaky_claims` and does not hold `2.24.11`;
    - `test_acceptance_v222.py` pins no `"2.24.10"` beside `plugin[`, and its enum pin holds `flaky`;
    - `.claude/agents/implementer.md` mentions `flaky`;
    - `agentic.py quality` exits 0.
  - Must not: pin a version in the docs.
  - Check: `test_cycle_i.py`, skipped outside the flow's repo.
  - WP: WP-02

### Work packages

#### WP-01 · The flaky claim in both engines

- Wave: 1.
- Files: `.claude/workflows/pipeline-spec.json`, `.claude/workflows/agentic-implement.js`, `.claude/bin/pipeline_parts.py`, `.claude/bin/pipeline.py`, `.claude/bin/conformance.json`, `.claude/bin/test_pipeline.py`, `.claude/bin/test_workflow.mjs`.
- ACs: AC-001, AC-002.
- Patterns to mirror:
  - `.claude/bin/pipeline.py:411-428`;
  - `.claude/workflows/agentic-implement.js:810-826`;
  - `.claude/bin/pipeline_parts.py:83-89`.
- Gotchas:
  - Record the claim after `fix_count` is raised, or the raise to the limit is lost.
  - The flaky sentence goes only into the fix prompt.
  - Keep `flaky_claims` in the summaries as `[{wp, fix_cycle}]`, so the free text does not have to match between engines.
- Validation:
  - `node .claude/bin/test_workflow.mjs`;
  - `python3 -m unittest discover -s .claude/bin -p test_pipeline.py`;
  - `python3 -m unittest discover -s .claude/bin -p test_cycle_i.py -k ac_001 -k ac_002`.

#### WP-02 · Docs and release 2.24.11

- Wave: 2.
- Files: `docs/how-it-works.md`, `.claude-plugin/plugin.json`, `.claude/bin/upgrade.py`, `.claude/flow-budget.json`, `.claude/bin/test_acceptance_v222.py`, `.claude/agents/implementer.md`.
- ACs: AC-003.
- Patterns to mirror: `.claude/bin/upgrade.py:156-163`.
- Validation (by hand): the whole suite, `acceptance`, `qa`, `test_workflow.mjs` and `quality`.

```json wp-manifest
{
  "maintainer": true,
  "stack": ["python", "typescript"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(node .claude/bin/test_workflow.mjs)", "Bash(python3 .claude/bin/agentic.py quality)"],
  "acceptance": {"files": [".claude/bin/test_cycle_i.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_i.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": ["docs/assets/"], "codemap": null},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [], "files": [".claude/workflows/pipeline-spec.json", ".claude/workflows/agentic-implement.js", ".claude/bin/pipeline_parts.py", ".claude/bin/pipeline.py", ".claude/bin/conformance.json", ".claude/bin/test_pipeline.py", ".claude/bin/test_workflow.mjs"],
     "acs": ["AC-001", "AC-002"], "mirror": [".claude/bin/pipeline.py:411-428", ".claude/workflows/agentic-implement.js:810-826", ".claude/bin/pipeline_parts.py:83-89"]},
    {"id": "WP-02", "wave": 2, "depends_on": ["WP-01"], "files": ["docs/how-it-works.md", ".claude-plugin/plugin.json", ".claude/bin/upgrade.py", ".claude/flow-budget.json", ".claude/bin/test_acceptance_v222.py", ".claude/agents/implementer.md"],
     "acs": ["AC-003"], "mirror": [".claude/bin/upgrade.py:156-163"]}
  ]
}
```

## 9. Test strategy

- Unit tests: the conformance scenarios (WP-01).
- Acceptance tests: `test_cycle_i.py`, written first. AC-001 fails on `main`.
- The plan is executed by hand (`"maintainer": true`).

## 10. Decisions

All of them were taken in auto mode: the user asked Claude to decide.

| Decision | Discarded | Why |
|---|---|---|
| A flaky claim needs evidence: tests passing alone at least 3 times, and the commands run (the user chose "with evidence") | A bare claim | Without evidence, a package could claim flaky to escape any fix |
| The flow does not run the test again itself | A deterministic re-run of the named tests | Matching a claim's free text to a runnable test id is not reliable; #168 brings the single retry |
| The claim ends the package's fixing and goes to a person | A retry or a test-author repair | A race under load is a judgement for a person; a repair would have no defect to fix |
| Only in fix waves | Also in first implementations | A first wave has no failing verification to judge |
| Version 2.24.11 | 2.25.0 | A small change in behaviour |

## 11. Risks and open questions

- A package can claim flaky for a real defect. Two things limit this: the evidence is required, and the run never ends `OK` while verification is red.
- `test_lean`'s budget check and `test_acceptance_v222.py`'s enum pin are red between wave 1 and WP-02.
- A flaky claim without evidence (`options` empty) stays a blocker and stops the run, as today.
- Rollback: install 2.24.10.

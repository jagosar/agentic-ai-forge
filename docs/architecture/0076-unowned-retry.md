# Architecture: an unowned failure that passes when rerun alone is flaky, and the run goes on (issue 241; lot 257; agentic-flow 2.28.0)
Type: fix · Size: standard

## 1. Goal

In xmm-next cycle 37 (`wf_2e154bc6-f6c`), isolated acceptance failures that no package owned, and that pass alone, ended the run in `REVIEW` and skipped review and QA. The `retry` key (design 0051, #168) reruns failing tests once, but only in verify phases, and only when every failing test's name matches `retry.pattern`. After this change:
- `retry.pattern` becomes optional. Without it, a phase's failing tests are rerun once with `retry.command` only when **no package owns any of them** (`attribute` over their names, files and messages finds nothing).
- The retry also covers the `acceptance` phase of `verify`, when `reports.acceptance` is declared.
- A rerun that exits 0 marks the phase passed and `flaky`, as today. Both engines then add a pending item `flaky test` for a person (medium severity) for each flaky phase, so the run goes on to review and QA and the pass is never silently green.

Hypotheses:
1. The acceptance phase is never retried: confirmed, `retry_flaky` is called only from `classify` of the verify phases (`verification.py:677-680`).
2. Without a pattern no retry can be declared: confirmed, `retry_errors` requires a compiling `pattern`.
3. A retried pass is only in the result and receipt, not pending: confirmed, no engine reads `verification.flaky`.

Reproduction: a manifest with `reports.acceptance` and `retry` without `pattern`; the acceptance command fails on a test named `test_old_thing` that no package owns, and the retry command exits 0. Today `validate` refuses the manifest (`retry: 'pattern' must be a regular expression…`), and with a pattern the acceptance phase still fails verify.

## 2. Scope

### Included
- `verification.retry_flaky` (unowned rule, status) and `verification.verify` (the acceptance phase).
- `manifest_check.retry_errors` (pattern optional; `reports.acceptance` counts).
- Both engines: a pending item per flaky phase, with a conformance scenario.
- Docs: `architect.md` (`retry` bullet), `docs/how-it-works.md`, a note in `NOTES["2.28.0"]`.
- The old tests that pin the old rules: `test_flaky_retry.py`, `test_cycle_k.py`.

### Excluded (non-goals)
- A retry without `reports`: the tests are read by name.
- A second retry, or retrying owned failures without a pattern.
- The stop gate: unchanged.

## 3. Stack
Python 3.9+ (standard library), Node for the native workflow. No annotations in Python.

## 4. Repository structure
```
.claude/bin/verification.py          WP-01  retry_flaky: pattern optional, unowned rule, status ok; verify retries acceptance
.claude/bin/manifest_check.py        WP-01  retry_errors: pattern optional, reports.acceptance counts
.claude/bin/test_flaky_retry.py      WP-01  update the old rules
.claude/bin/test_cycle_k.py          WP-01  update the old rule
.claude/workflows/agentic-implement.js  WP-02  noteRetried: pending per flaky phase
.claude/bin/pipeline.py              WP-02  note_retried
.claude/bin/pipeline_parts.py        WP-02  RETRIED_PROBLEM
.claude/bin/conformance.json         WP-02  a scenario
.claude/commands/architect.md        WP-03
docs/how-it-works.md                 WP-03
.claude/bin/upgrade.py               WP-03
.claude/flow-budget.json             WP-03
.claude/bin/test_cycle_zj.py         AT
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| The retry | `.claude/bin/verification.py:145-166` | Reads `failed_tests(ROOT / rel)` (`[{"name","file","message"}]`); returns `dict(phase, passed=True, flaky=names)` on exit 0 | read |
| verify and its acceptance phase | `.claude/bin/verification.py:449-458`, `.claude/bin/verification.py:670-700` | `classify` runs `retry_flaky` on verify phases; the acceptance phase is appended after; the output's `flaky` lists every phase with `flaky` | read |
| Attribution | `.claude/bin/verification.py:460-480` | `attribute(manifest, lines)` → `{wp: {...}}`, empty when nobody owns | read |
| The retry validation | `.claude/bin/manifest_check.py:451-470` | 797 of 800 lines: change, do not grow by more than 3 | read |
| Old tests that pin the old rules | `.claude/bin/test_flaky_retry.py:46-66`, `.claude/bin/test_cycle_k.py:79-92` | `retry` without `pattern` and `reports: {"acceptance": …}` with `RETRY` are asserted invalid today: update both to the new rule (valid) | read |
| Engines' verification | `.claude/workflows/agentic-implement.js:1345-1349`, `.claude/bin/pipeline.py:658-666` | `run.verification = lastJson(v.output)` / `run["verification"] = lines_json(v["output"])`: wrap it, no new line in `runAfterPlan`/`judge` (both near the function limit) | read |
| Pending lists | `.claude/workflows/agentic-implement.js:545-553`, `.claude/workflows/agentic-implement.js:900-907`, `.claude/bin/pipeline.py:438-446` | `flakyPending` / `self.flaky_pending`, items `{type: 'flaky test', severity: 'medium', tier: 'floor', wp, problem, tests}` | read |
| The shared text constants | `.claude/bin/pipeline_parts.py:90-102`, `.claude/workflows/agentic-implement.js:436-440` | Same text in both engines | read |
| Conformance | `.claude/bin/test_pipeline.py:160-175`, `.claude/bin/test_cycle_c.py:30-45` | Scenarios compare `result` and the sorted `pending` types | read |
| Release notes | `.claude/bin/upgrade.py:156-166` | upgrade.py is at 800 lines: extend the #240 string, add no line | read |

## 5. Data model

```
"retry": {"command": "pwsh -File build/Invoke-Tests.ps1 -Name {tests}"}          # new: no pattern → unowned only
"retry": {"pattern": "^e2e_", "command": "npx playwright test {tests}"}          # today
pending item: {"type": "flaky test", "severity": "medium", "tier": "finish", "wp": null,
               "problem": RETRIED_PROBLEM, "phase": "<phase>", "tests": [names]}
```

## 6. Contracts between modules

```python
# .claude/bin/verification.py
def retry_flaky(manifest, phase, started):  # -> phase dict
    """As today, with: no 'pattern' in retry → retry only when attribute(manifest, lines) is empty, where lines are
    each failing test's name, file and message; a 'pattern' → today's rule (every name matches). A retry that exits 0
    returns dict(phase, passed=True, flaky=names, status="ok", retry={...}), and verdict "GREEN" when the phase has a
    verdict (the acceptance phase). Ownership reads the report's names, files and messages plus phase["_scan"]."""
# verify(): the acceptance phase (not when skipped) goes through retry_flaky(manifest, phase, started) before it is
# appended; report_path(manifest, "acceptance") is its report.

# .claude/bin/manifest_check.py
def retry_errors(manifest):  # -> list of str
    """'pattern' optional (when present it must compile, same text as today); 'command' as today; `reports` needs an
    entry for a verify phase OR 'acceptance' (text: "retry: needs a `reports` entry for a verify phase or acceptance,
    to read the failing tests by name.")."""

# .claude/bin/pipeline_parts.py and .claude/workflows/agentic-implement.js (same text)
RETRIED_PROBLEM = "these tests failed, and passed when rerun alone: a person decides whether they are flaky"
# pipeline.Pipeline.note_retried(verification) -> verification; JS noteRetried(verification) -> verification:
# for each {"phase", "tests"} in verification.flaky (absent or not a list → nothing), push the pending item of
# section 5 unless one with the same phase and tests is already there; return verification unchanged.
```

## 7. Conventions
- Mirror the modules' style; lines ≤120, functions ≤60, files ≤800 (JS ≤1420 per the quality baseline).
- Tests named `test_ac_00N_<behaviour>`.
- Release on `release/2.28`; archived as `docs/architecture/0076-unowned-retry.md`.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · An unowned failure is retried without a pattern, in verify phases and acceptance
  - Scenario: `retry_flaky` with a temp `ROOT`, a JUnit report failing `test_old_thing` (file `tests/old.py`), `retry = {"command": "runner {tests}"}`, `run_command` mocked to exit 0, a manifest whose packages own `src/a.py`.
  - Expected: the phase comes back `passed: True`, `status: "ok"`, `flaky: ["test_old_thing"]`, and the command was `["runner", "test_old_thing"]`.
  - Must not: retry when a failing test's name, file or message names a package's file or one of its `acs` (`src/a.py`, `AC-001` with WP-01 `acs: ["AC-001"]`); retry an unread report.
  - And: `verify` on a `Repo` with `reports.acceptance`, an acceptance command that writes a failing report and exits 1, and a retry script that exits 0 → exit 0, `flaky` holds `{"phase": "acceptance", "tests": [...]}`.
  - Check: `test_cycle_zj.py`. Fails before the change.
  - WP: WP-01

- AC-002 · validate accepts the new shapes
  - Expected: `{"command": "x {tests}"}` with `reports: {"tests": …}` or `reports: {"acceptance": …}` → no `retry` error; `{"pattern": "(", …}` → the pattern error; no `reports` → the reports error naming `acceptance`.
  - Must not: accept a command without `{tests}`.
  - Check: `test_cycle_zj.py`; the updated `test_flaky_retry.py` and `test_cycle_k.py`.
  - WP: WP-01

- AC-003 · Both engines list a retried pass for a person and go on
  - Scenario: a conformance scenario `a retried test that passed is listed for a person`: verify exits 0 with `flaky: [{"phase": "acceptance", "tests": ["test_old_thing"]}]`.
  - Expected: both engines reach `OK` with `pending` types `["flaky test"]`, and agree.
  - Must not: stop the run, or add the item twice when verification runs again with the same list.
  - Check: `test_cycle_zj.py` (the conformance helper of `test_cycle_c.py`).
  - WP: WP-02

- AC-004 · Docs and note
  - Expected: `architect.md`'s `retry` bullet says the pattern is optional and names `acceptance`; `docs/how-it-works.md` holds `passes when rerun alone`; `NOTES["2.28.0"]` names 241 and keeps 240, 242, 252, 255, 256.
  - Must not: drop older notes.
  - Check: `test_cycle_zj.py`, skipped outside the flow's repo.
  - WP: WP-03

### Work packages

#### WP-01 · The retry rule

- Wave: 1. Files: `.claude/bin/verification.py`, `.claude/bin/manifest_check.py`, `.claude/bin/test_flaky_retry.py`, `.claude/bin/test_cycle_k.py`. ACs: AC-001, AC-002.
- Patterns to mirror: `.claude/bin/verification.py:145-166`, `.claude/bin/manifest_check.py:451-470`.
- Gotchas:
  - `attribute` is defined later in the same module: call it at run time, no import.
  - `phase["report"]` of the acceptance phase is `"read"` when a report was read, as for the verify phases.
  - manifest_check.py stays ≤800 lines.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_cycle_zj.py -k ac_001 -k ac_002`; `python3 -m unittest discover -s .claude/bin -p test_flaky_retry.py`; `python3 -m unittest discover -s .claude/bin -p test_cycle_k.py`.

#### WP-02 · The engines

- Wave: 1 (reads `verification.flaky`, already in verify's output today). Files: `.claude/workflows/agentic-implement.js`, `.claude/bin/pipeline.py`, `.claude/bin/pipeline_parts.py`, `.claude/bin/conformance.json`. ACs: AC-003.
- Patterns to mirror: `.claude/workflows/agentic-implement.js:900-907`, `.claude/bin/pipeline.py:438-446`.
- Gotchas: `pipeline.py` is at 785 of 800 lines and the JS at 1404 of 1420: about 15 lines each. Dedupe compares the whole item (lists in order); flaky-claim items carry `wp` and no `phase`, so they never match. Mirror the scenario shape of `verification fails on a package: it is fixed and verified again` in conformance.json. Wrap the existing assignment (`run.verification = noteRetried(lastJson(v.output))`) so `runAfterPlan` and `judge` do not grow; `wp: null` in the item.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_pipeline.py`; `node .claude/bin/test_workflow.mjs`; `python3 -m unittest discover -s .claude/bin -p test_cycle_zj.py -k ac_003`.

#### WP-03 · Docs and note

- Wave: 2 (the budget counts WP-01's and WP-02's code). Files: `.claude/commands/architect.md`, `docs/how-it-works.md`, `.claude/bin/upgrade.py`, `.claude/flow-budget.json`. ACs: AC-004.
- Patterns to mirror: `.claude/commands/architect.md:226`, `.claude/bin/upgrade.py:156-166`.
- Gotchas: keep the `- **`retry`` bullet's start (`test_cycle_k.py:96`) and a line with both `flaky` and `retry` in implement.md (untouched). Budget: values from `test_lean.py`, appending "; 0076 (issue 241: …)" to the `why`.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_lean.py`; `python3 -m unittest discover -s .claude/bin -p test_cycle_zj.py -k ac_004`; `python3 -m unittest discover -s .claude/bin -p test_cycle_k.py`.

```json wp-manifest
{
  "maintainer": true,
  "stack": ["python", "typescript"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(node .claude/bin/test_workflow.mjs)", "Bash(python3 .claude/bin/agentic.py quality)"],
  "acceptance": {"files": [".claude/bin/test_cycle_zj.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_zj.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": ["docs/assets/"], "codemap": null},
  "pins": {"untouched": [{"file": "acceptance/test_docs.py", "reason": "it checks only that README links docs/how-it-works.md, which stays"}]},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [],
     "files": [".claude/bin/verification.py", ".claude/bin/manifest_check.py", ".claude/bin/test_flaky_retry.py", ".claude/bin/test_cycle_k.py"],
     "acs": ["AC-001", "AC-002"], "mirror": [".claude/bin/verification.py:145-166", ".claude/bin/manifest_check.py:451-470"]},
    {"id": "WP-02", "wave": 1, "depends_on": [],
     "files": [".claude/workflows/agentic-implement.js", ".claude/bin/pipeline.py", ".claude/bin/pipeline_parts.py", ".claude/bin/conformance.json"],
     "acs": ["AC-003"], "mirror": [".claude/workflows/agentic-implement.js:900-907", ".claude/bin/pipeline.py:438-446"]},
    {"id": "WP-03", "wave": 2, "depends_on": ["WP-01", "WP-02"],
     "files": [".claude/commands/architect.md", "docs/how-it-works.md", ".claude/bin/upgrade.py", ".claude/flow-budget.json"],
     "acs": ["AC-004"], "mirror": [".claude/commands/architect.md:226", ".claude/bin/upgrade.py:156-166"]}
  ]
}
```

## 9. Test strategy
- `test_cycle_zj.py` first: unit tests of `retry_flaky` with mocks (as `test_flaky_retry.py`), a `Repo` verify for the acceptance phase, the conformance scenario, the docs.
- Executed by hand by the maintainer.

## 10. Decisions

| Decision | Discarded | Why |
|---|---|---|
| Extend `retry`: no pattern means unowned only (user) | Automatic rerun of failing files | Opt-in, deterministic, the project's own isolated command |
| A pending item for every flaky phase (user) | Result and receipt only | Never silently green; it also covers browser retries of design 0051, which were only in the receipt |
| The pending item's tier is `finish`: listed, does not turn the result to `REVIEW` (plan review) | `floor`, which blocks | The point of #241 is that the run ends as it would without the flake; the item keeps it visible |
| Attribution also reads the phase's failing lines and positions (`_scan`) | Only the report's name, file and message | A traceback through a package's file means that package owns it (plan review) |
| One `retry.command` for verify phases and acceptance | A second command | One runner per project is the common case; a separate key can come later |

## 11. Risks and open questions
- A real regression that passes alone (a test-order dependency) is let through as flaky; it stays pending for a person.
- Rollback: install 2.27.5.

## Annex A · Conflict scan

| Pair | Shared contract | Conflict |
|---|---|---|
| WP-01 · WP-02 | `verification.flaky` in verify's output (already today) | None: WP-02 reads the existing shape; same wave by signature |
| WP-01 · old tests | `test_flaky_retry.py`, `test_cycle_k.py` | Owned by WP-01 and updated to the new rule |

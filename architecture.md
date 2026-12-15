# Architecture: verify's acceptance phase gets a gatekeeper call of its own, and validate warns when verify's phases crowd one call (issue 261; lot 270; agentic-flow 2.29.0)
Type: fix · Size: standard

## 1. Goal

Every verify phase runs inside one gatekeeper Bash call (`WAVE_TAIL = verify + open-stage review + callers`), and each command's timeout is what is left of that call (`command_log.timeout_for`). In xmm-next cycle 39 run 3 (2.28.1), build, types and tests used about 9 minutes, and acceptance was cut at 1164 s on green code; the stop was classed `environment`. After this change:
- When the plan has acceptance tests, the engines verify in two gatekeeper calls: `verify --no-acceptance` (the other phases), then, if it passed, `verify --acceptance-only` + `open-stage review` + `callers`. The second call starts with the whole Bash budget, and its output is the complete verify result, as today.
- A phase cut because the call's budget ran out before `command_timeout_s` carries `budget_shared: true`, and both engines' stop detail names it (`tests after 600 s, Bash budget shared`), with the remedies (`BASH_MAX_TIMEOUT_MS`, scope the suite).
- `validate` warns when the last run's verify phases other than acceptance add up to 80 % or more of one Bash call.

Hypotheses:
1. Acceptance shares the call with the earlier phases: confirmed, `verification.verify` runs it after `run_phases` with the same `started` (`verification.py:675-697`).
2. No warning compares the sum of the phases with the call: confirmed, `suite_time_warnings` compares each command with its own limit (`command_log.py:89-105`).

Reproduction: `BASH_MAX_TIMEOUT_MS` such that the budget is 100 s, a tests phase of 60 s and an acceptance of 60 s: acceptance gets 40 s and is cut (`timed_out`), although each fits alone.

## 2. Scope

### Included
- `verification.verify(manifest, scope=None, part=None)`: `part` `"head"` or `"acceptance"`; `budget_shared` on a phase cut short by the budget.
- `agentic.py verify --no-acceptance | --acceptance-only` (with `--scope` unchanged and alone).
- `command_log.verify_share_warnings(manifest)`, printed by `cmd_validate`.
- Both engines: `full_verify` replaces `seq(WAVE_TAIL, 'verify')`; the timed-out stop detail names a shared budget. Both simulators answer the head call.
- Docs, notes, budget.

### Excluded (non-goals)
- The scoped verify (`--scope`, design 0063): it stays one call (it is the short one).
- One call per phase.
- A new stop class: the detail says it; the class stays `environment`.

## 3. Stack
Python 3.9+ (standard library, no annotations: the flow's code has none, against `.claude/rules/agentic/python.md`; the plan wins) and Node for the native workflow.

## 4. Repository structure
```
.claude/bin/verification.py              WP-01  verify(part); budget_shared; the saved head result
.claude/bin/command_log.py               WP-01  verify_share_warnings
.claude/bin/agentic.py                   WP-01  cmd_verify flags; cmd_validate prints the warning
.claude/workflows/agentic-implement.js   WP-02  fullVerify; the stop detail
.claude/bin/pipeline_parts.py            WP-02  VERIFY_HEAD, VERIFY_TAIL; verification_stop_detail
.claude/bin/pipeline.py                  WP-02  full_verify at its call site
.claude/bin/pipeline_repair.py           WP-02  full_verify (the mixin); its call sites
.claude/bin/test_pipeline.py             WP-02  the simulator answers the head call
.claude/bin/test_workflow.mjs            WP-02  the simulator answers the head call; tests that match `verify`
.claude/bin/conformance.json             WP-02  the scenario of AC-003
.claude/bin/test_cycle_x.py              WP-02  follows(): the full verify is two calls
.claude/bin/upgrade_notes.py             WP-03  new: NOTES moved out of upgrade.py (800 lines), re-exported by it
.claude/bin/installer.py                 WP-03  INSTALL_BIN gains upgrade_notes
.claude/bin/test_release.py              WP-03  patches the notes in upgrade_notes.py
.claude/bin/test_cycle_zm.py             WP-03  the version check becomes >= 2.28.1
.claude/commands/architect.md            WP-03  the example's flow_version
.claude/quality-baseline.json            maintainer  upgrade_notes.py inherits upgrade.py's 7 long lines
docs/how-it-works.md                     WP-03
.claude/bin/upgrade.py                   WP-03  NOTES["2.29.0"]
.claude-plugin/plugin.json               WP-03  2.29.0
.claude/flow-budget.json                 WP-03
.claude/bin/test_cycle_zn.py             AT
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| verify | `.claude/bin/verification.py:675-710` | Phases, then acceptance with the same `started`; prints `verify.json` and exits 0/3 | read |
| A phase cut by time | `.claude/bin/verification.py:454-456` | `timed()` adds `timed_out`, `timeout_s` | read |
| Timeouts | `.claude/bin/command_log.py:68-87` | `timeout_for(spent)`, `budget_s()`, `command_timeout_s()` | read |
| Per-command warning | `.claude/bin/command_log.py:89-105` | `_lines()` of the last run; `by` | read |
| The command | `.claude/bin/agentic.py:289-297`, `.claude/bin/agentic.py:224-236` | `verify [--scope …]`; validate's warnings | read |
| Engine call sites | `.claude/workflows/agentic-implement.js:719-729`, `.claude/workflows/agentic-implement.js:1221`, `.claude/workflows/agentic-implement.js:1245`, `.claude/workflows/agentic-implement.js:1277`, `.claude/bin/pipeline_repair.py:194`, `.claude/bin/pipeline_repair.py:220`, `.claude/bin/pipeline_repair.py:244-251`, `.claude/bin/pipeline.py:648` | Each `seq(WAVE_TAIL, 'verify')` becomes `fullVerify()` / `self.full_verify()` | read |
| The stop detail | `.claude/workflows/agentic-implement.js:1178-1184`, `.claude/bin/pipeline_parts.py:157-185` | `${name} after ${timeout_s} s`; TIMED_OUT_HINT | read |
| Simulators | `.claude/bin/test_pipeline.py:54-70`, `.claude/bin/test_workflow.mjs:30-40` | A `verify…` command consumes the scenario's next verify answer | read |
| JS size | `.claude/quality-baseline.json:54-57` | 1422 of 1430 lines; long lines ≤64 | read |

## 5. Data model
`.claude/state/verify-head.json`: `{"tree": <command_log.tree_key()>, "phases": [...]}` written by the head call.

## 6. Contracts between modules

```python
# .claude/bin/verification.py
def verify(manifest, scope=None, part=None):
    """part None: as today. part "head": the phases without acceptance; saves VERIFY_HEAD; when a phase blocks it
    prints and exits as today (acceptance skipped with cut_after); otherwise it prints the result with "ok": true and
    "acceptance": "next" and exits 0, without touching the ledger. part "acceptance": the head's phases from
    VERIFY_HEAD when its tree is the current tree (else it runs them now, as part None would), then the acceptance
    phase with a fresh `started`, then the complete result as today."""
# timed(phase, code, timeout) adds "budget_shared": true when code == 124 and timeout < command_timeout_s().
# The head's saved phases live in command_log (VERIFY_HEAD_FILE, save_verify_head, verify_head), as
# verification.py is near 800 lines.

# .claude/bin/command_log.py
def verify_share_warnings(manifest):  # -> list of str
    """One warning when the last run's longest times of the commands logged by "verify", other than the acceptance
    command, add up to NEAR_TIMEOUT_SHARE (0.8) or more of budget_s():
    f"verify's phases other than acceptance took {total} s in the last run, {pct} % of one Bash call ({budget} s):
    raise BASH_MAX_TIMEOUT_MS in .claude/settings.json, or scope the suite (scoped_tests)"."""

# .claude/bin/pipeline_parts.py and JS
VERIFY_HEAD = "verify --no-acceptance"
VERIFY_TAIL = ["verify --acceptance-only", "open-stage review", "callers"]
# full_verify / fullVerify: no acceptance in the plan → seq(WAVE_TAIL, 'verify') as today; else seq([VERIFY_HEAD]),
# and when it is ok, seq(VERIFY_TAIL, 'verify'); when it is not, the head's result.
# The timed label: f"{name} after {timeout_s} s" + (", Bash budget shared" if budget_shared).
# A scoped verify is told apart by its command starting with "verify --scope" (not by being other than "verify"),
# at agentic-implement.js QA triage and pipeline.py judge: otherwise a full verify, now two calls, would loop.
# Simulators: the head call takes the scenario's next answer only when it fails on another phase than acceptance.
```

## 7. Conventions
- Mirror the modules' style; lines ≤120, functions ≤60, files ≤800 (JS ≤1430).
- Tests named `test_ac_00N_<behaviour>`.
- On `release/2.29`; archived as `docs/architecture/0080-verify-acceptance-call.md`.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · Acceptance runs with its own budget
  - Scenario: a `Repo` with `verify.tests` and an acceptance command, both passing.
  - Expected: `verify --no-acceptance` exits 0, prints `"acceptance": "next"`, has no acceptance phase and writes `verify-head.json`; `verify --acceptance-only` then exits 0 with the tests phase from the head and an acceptance phase, and `ok: true`. With a failing tests phase, `--no-acceptance` exits 3 with acceptance `skipped` / `cut_after`.
  - Must not: rerun the tests phase in `--acceptance-only` on an unchanged tree; change plain `verify`.
  - Check: `test_cycle_zn.py`. Fails before the change.
  - WP: WP-01

- AC-002 · A phase cut by the shared budget says so, and validate warns
  - Expected: a phase with `timed_out` and `timeout_s` below `command_timeout_s()` has `budget_shared: true`; with log lines of `by: "verify"` summing to 90 % of `budget_s()`, `verify_share_warnings` returns one warning naming `BASH_MAX_TIMEOUT_MS`; the acceptance command's lines are not counted.
  - Check: `test_cycle_zn.py`.
  - WP: WP-01

- AC-003 · Both engines verify in two calls
  - Expected: in a conformance scenario with acceptance, both engines' gates hold `verify --no-acceptance` before `verify --acceptance-only`; a failing head skips the tail; both agree; the stop detail of a timed-out phase with `budget_shared` names `Bash budget shared`.
  - Must not: add a call when the plan has no acceptance.
  - Check: `test_cycle_zn.py`; `test_pipeline.py`; `node .claude/bin/test_workflow.mjs`.
  - WP: WP-02

- AC-004 · Docs and release
  - Expected: `docs/how-it-works.md` names `--acceptance-only`; `NOTES["2.29.0"]` names 261; `plugin.json` is 2.29.0.
  - Check: `test_cycle_zn.py`, skipped outside the flow's repo.
  - WP: WP-03

### Work packages

#### WP-01 · verify in parts
- Wave: 1. Files: `verification.py`, `command_log.py`, `agentic.py`. ACs: AC-001, AC-002.
- Patterns to mirror: `.claude/bin/verification.py:675-710`, `.claude/bin/command_log.py:89-105`.
- Gotchas: keep `verify` ≤60 lines (extract the printing); `verification.py` ≤800 lines.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_cycle_zn.py -k ac_001 -k ac_002`.

#### WP-02 · The engines
- Wave: 1. Files: the JS, `pipeline_parts.py`, `pipeline.py`, `pipeline_repair.py`, both simulators. ACs: AC-003.
- Patterns to mirror: `.claude/workflows/agentic-implement.js:719-729`, `.claude/bin/pipeline_repair.py:244-251`.
- Gotchas: the simulators answer `verify --no-acceptance` with the scenario's next verify answer only when that answer fails; otherwise with an ok head, so each verification still consumes one answer. JS is 8 lines from its limit; pipeline.py at 798.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_pipeline.py`; `node .claude/bin/test_workflow.mjs`.

#### WP-03 · Docs and release
- Wave: 2. Files: `docs/how-it-works.md`, `upgrade.py`, `plugin.json`, `flow-budget.json`. ACs: AC-004.
- Patterns to mirror: `.claude/bin/upgrade.py:155-166`.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_lean.py`; `python3 -m unittest discover -s .claude/bin -p test_releases.py`.

```json wp-manifest
{
  "maintainer": true,
  "flow_version": "2.28.1",
  "stack": ["python", "typescript"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(node .claude/bin/test_workflow.mjs)", "Bash(python3 .claude/bin/agentic.py quality)"],
  "acceptance": {"files": [".claude/bin/test_cycle_zn.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_zn.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": ["docs/assets/"], "codemap": null},
  "pins": {"untouched": [{"file": "acceptance/test_docs.py", "reason": "it checks only that README links docs/how-it-works.md, which stays"}, {"file": "bench/acceptance/test_acceptance_bench.py", "reason": "it reads the version from plugin.json, whatever it is"}, {"file": "bench/test_bench.py", "reason": "it writes its own plugin.json in a temp dir"}]},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [], "files": [".claude/bin/verification.py", ".claude/bin/command_log.py", ".claude/bin/agentic.py"],
     "acs": ["AC-001", "AC-002"], "mirror": [".claude/bin/verification.py:675-710", ".claude/bin/command_log.py:89-105"]},
    {"id": "WP-02", "wave": 1, "depends_on": [],
     "files": [".claude/workflows/agentic-implement.js", ".claude/bin/pipeline_parts.py", ".claude/bin/pipeline.py", ".claude/bin/pipeline_repair.py", ".claude/bin/test_pipeline.py", ".claude/bin/test_workflow.mjs"],
     "acs": ["AC-003"], "mirror": [".claude/workflows/agentic-implement.js:719-729", ".claude/bin/pipeline_repair.py:244-251"]},
    {"id": "WP-03", "wave": 2, "depends_on": ["WP-01", "WP-02"],
     "files": ["docs/how-it-works.md", ".claude/bin/upgrade.py", ".claude-plugin/plugin.json", ".claude/flow-budget.json"],
     "acs": ["AC-004"], "mirror": [".claude/bin/upgrade.py:155-166"]}
  ]
}
```

## 9. Test strategy
- `test_cycle_zn.py` first: `Repo` verify runs with fake commands, `command_log` with a temp log, the conformance helper, the docs.
- Executed by hand by the maintainer.

## 10. Decisions

| Decision | Discarded | Why |
|---|---|---|
| Acceptance in its own call, plus the warning (user) | Warning only; one call per phase | Acceptance is the long phase; one more gatekeeper call per verification, not five |
| The tail call reads the head's phases from disk | Pass them through the engine | The engines cannot carry files; the tree key guards against a stale head |
| The class stays `environment`, the detail says "Bash budget shared" | A new stop class | `stats` keeps its classes; the detail names the cause and the remedy |

## 11. Risks and open questions
- One more gatekeeper call per full verification (#250 counts them).
- A head result left from another tree is ignored: the tail then runs every phase, as a plain verify.
- Rollback: install 2.28.1.

## Annex A · Conflict scan

| Pair | Shared contract | Conflict |
|---|---|---|
| WP-01 · WP-02 | the commands `verify --no-acceptance` and `verify --acceptance-only` and their exit codes | None: WP-02 sends them, WP-01 implements them; same wave by signature |

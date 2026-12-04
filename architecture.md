# Architecture: a slow suite times out by name within one Bash call, mirror ranges are checked once, and validate warns of reused criterion numbers (issues 165, 166, 169; agentic-flow 2.24.4)
Type: fix · Size: standard

## 1. Goal

Three faults from the xmm-test-tool nightly (cycles 7-15). (165) Every verify command is cut at a fixed 900 s, and the gatekeeper runs all of verify in one Bash call capped at 30 minutes: a slower suite ends the run in `REVIEW` with no failure named. After this change the per-command limit is `command_timeout_s` in `.claude/agentic.json` (900 by default), verify and baseline share the time one Bash call allows (`BASH_MAX_TIMEOUT_MS` minus a margin), the gatekeeper is given that same limit, and a phase cut by time says `timed out after N s` and stops the run with that reason. (166) `mirror` line ranges and the `read` rows of section 4b are checked at every stage command and at every run start, so a cycle that edits a mirrored file breaks `open-stage` mid-run; after this change they are checked only by `validate`, before approval. (169) A criterion number the plan reuses from the existing tests sends an old test's failure to this plan's package; `validate` now warns and names the first free number.

## 2. Scope

### Included

- `command_timeout_s` in `.claude/agentic.json`; the Bash limit read from `BASH_MAX_TIMEOUT_MS`; one shared time budget for verify and baseline; `timed_out` phases and a stop detail that names them, in both engines; the gatekeeper's Bash timeout from the plan; a `validate` warning when the command limit does not fit the Bash limit.
- `mirror` file and range checks and section 4b range checks only in `validate`.
- A `validate` warning for criterion numbers already present in the repository's tests, with the first free number.
- Release 2.24.4.

### Excluded (non-goals)

- The stop gate's own limit (`GATE_TIMEOUT_S`, 840 s, below the hook's 900 s): unchanged.
- Changing `.claude/settings.json` from the flow (the person raises `BASH_MAX_TIMEOUT_MS`).
- Attributing failures by acceptance file instead of criterion number (the user chose a warning only).
- Retrying a timed-out phase.

## 3. Stack

Python 3.9+ (standard library only) and the Node.js the CI uses for `test_workflow.mjs`. No new dependency.

- Unit and acceptance: `python3 -m unittest discover -s .claude/bin -p "test_*.py"`
- The workflow: `node .claude/bin/test_workflow.mjs`
- Quality limits: `python3 .claude/bin/agentic.py quality`

## 4. Repository structure

```
.claude/bin/command_log.py               WP-01  command_timeout_s, bash_limit_ms, budget_s, timeout_for, timeout_warnings; run_logged's default
.claude/bin/verification.py              WP-01  run_command's message, the shared budget in run_phases/verify, timed_out phases
.claude/bin/launch.py                    WP-01  checked_config checks command_timeout_s; pipeline-plan gives bash_timeout_ms
.claude/bin/test_faster_runs.py          WP-01  its timeout message pin (line 169)
.claude/bin/test_command_timeout.py      WP-01  new: unit tests
.claude/bin/pipeline_parts.py            WP-02  open_defects_note (moved), verification_stop_detail
.claude/bin/pipeline.py                  WP-02  the NO_OWNER stop uses verification_stop_detail
.claude/workflows/agentic-implement.js   WP-02  verificationStopDetail; the gatekeeper's timeout from the plan
.claude/agents/gatekeeper.md             WP-02  the timeout the prompt names
.claude/bin/conformance.json             WP-02  one scenario (Annex B)
.claude/bin/test_workflow.mjs            WP-02  a test: the gatekeeper is told the plan's Bash timeout
.claude/bin/core.py                      WP-03  AC_MENTION_RE
.claude/bin/manifest_check.py            WP-03  validate(references), require_valid(references), provenance_problems(references), reused_criteria
.claude/bin/agentic.py                   WP-03  cmd_validate and cmd_pipeline_plan
.claude/bin/test_validate_checks.py      WP-03  new: unit tests
.claude/bin/test_manifest_check.py       WP-03  its pipeline-plan pin (lines 223-227)
docs/how-it-works.md                     WP-04
.claude-plugin/plugin.json               WP-04  2.24.4
.claude/bin/upgrade.py                   WP-04  NOTES["2.24.4"]
.claude/flow-budget.json                 WP-04
.claude/bin/test_acceptance_v222.py      WP-04  its version pin (line 229)
.claude/bin/test_cycle_b.py              AT     the acceptance tests of this design
.claude/quality-baseline.json            by hand: agentic-implement.js's stored lines (section 11)
.claude/flow-history.json                by hand, last commit
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| `run_command(cmd, timeout=900, scan=None)` ends the process tree on timeout and returns `124, ["the command exceeded N minute(s)"]` | `.claude/bin/verification.py:58-92` | Default becomes `None` (resolved by `command_log.timeout_for(0)`); the message becomes `timed out after {timeout} s` | read |
| `run_logged(manifest, key, cmd, by, timeout=900)` caches results by tree; 124, 126, 127 are never stored | `.claude/bin/command_log.py:86-105`, `.claude/bin/command_log.py:21` | Default becomes `None`; a timeout of 0 or less returns 124 without running | read |
| `run_phases` runs `build`, `types`, `lint`, `tests` in order with run_logged and no timeout | `.claude/bin/verification.py:345-358` | Gets the budget start and marks `timed_out` | read |
| `verify` adds the acceptance phase through `acceptance_result(manifest, "green", by="verify")`; blocking statuses are `regression`, `fails` | `.claude/bin/verification.py:454-505` | Statuses unchanged; a timed-out phase keeps its status and gains `timed_out`, `timeout_s` | read |
| `acceptance_result(manifest, expect, argv=None, by="acceptance")` treats 124, 126, 127 as neither red nor green | `.claude/bin/verification.py:150-165` | Gains `timeout=None`, passed to run_logged | read |
| `attribute` reads criterion numbers with an inline regex | `.claude/bin/verification.py:368` | Unchanged; `core.AC_MENTION_RE` (WP-03) holds the same pattern for `reused_criteria` | read |
| `baseline` exits 1 when a phase exited 124, 126 or 127; both engines then stop at `baseline` | `.claude/bin/verification.py:440-452` | Unchanged | read |
| `load_config` merges `.claude/agentic.json` over `DEFAULT_CONFIG` | `.claude/bin/core.py:101-108`, `.claude/bin/core.py:217-224` | `command_timeout_s` is read from it | read |
| `checked_config` checks the config keys the engines follow; `pipeline_plan` prints the plan JSON | `.claude/bin/launch.py:666-693` | Adds the `command_timeout_s` check and `bash_timeout_ms` | read |
| The stop gate passes `GATE_TIMEOUT_S` (840) to run_logged; agents' `acceptance` and `suite` pass none | `.claude/bin/stage.py:293`, `.claude/bin/stage.py:307`, `.claude/bin/stage.py:447`, `.claude/bin/core.py:58` | The gate keeps 840; the others take the new default | read |
| The native gatekeeper prompt is built in `gate`; `plan` is a `const` assigned only after the first gatekeeper call | `.claude/workflows/agentic-implement.js:106-108`, `.claude/workflows/agentic-implement.js:748-749` | A `let` set after the plan is read, never `plan` inside `gate` (temporal dead zone) | read |
| The test harness reads the gatekeeper's command as the text after `agentic.py ` | `.claude/bin/test_workflow.mjs:52-55` | The timeout sentence goes before the command | read |
| gatekeeper.md: `timeout: 1800000`, pinned by a test | `.claude/agents/gatekeeper.md:24-31`, `.claude/bin/test_definitions.py:241-246` | Keep the literal `timeout: 1800000` as the default | read |
| The verification stop with no owner, in both engines; `open_defects_note` lives in pipeline.py | `.claude/bin/pipeline.py:30`, `.claude/bin/pipeline.py:45-50`, `.claude/bin/pipeline.py:647-667`, `.claude/workflows/agentic-implement.js:934`, `.claude/workflows/agentic-implement.js:960-967` | Replaced by `verification_stop_detail` / `verificationStopDetail` | read |
| `validate` runs every family; `package_errors` calls `mirror_errors(wp)` per package | `.claude/bin/manifest_check.py:116-124`, `.claude/bin/manifest_check.py:190-218`, `.claude/bin/manifest_check.py:390-411` | `references` flag threads down | read |
| `row_problem` checks each `read` row's `file:lines` with `reference_ok`; `provenance_problems` collects them | `.claude/bin/manifest_check.py:499-535` | `references=False` keeps the token requirement, skips `reference_ok` | read |
| `require_valid()` is called by every run command; `cmd_validate` and `cmd_pipeline_plan` also call `plan_provenance()` | `.claude/bin/manifest_check.py:536-547`, `.claude/bin/agentic.py:202-228` | Only `cmd_validate` checks references | read |
| `core.source_files()` lists git's files (tracked and untracked, not ignored), skipping `SKIP_DIRS`, which includes `.claude`; `TEST_PATH_RE` recognises test files | `.claude/bin/core.py:348-358`, `.claude/bin/core.py:80-81`, `.claude/bin/core.py:130-131` | Used by `reused_criteria` as it is: this repository's own `.claude/bin/test_*.py` are not scanned, and that is intended | read |
| Tests that pin the old timeout message, the version and the 4b checks | `.claude/bin/test_faster_runs.py:166-170`, `.claude/bin/test_acceptance_v222.py:229`, `.claude/bin/test_manifest_check.py:218-227`, `.claude/bin/test_manifest_check.py:140-146`, `.claude/bin/test_field_fixes.py:125-131` | the `test_faster_runs.py` pin (WP-01) and the version pin (WP-04) are updated; the `test_manifest_check.py` case expects `pipeline-plan` to exit 1 on an out-of-range 4b row: WP-03 changes it to exit 0 (validate still exits 1); the others call `provenance_problems` with its default and stay green | read |
| `pipeline.py` re-exports `pipeline_parts` names for launch.py and the tests (`test_qa_triage.py` imports `open_defects_note` from `pipeline`) | `.claude/bin/pipeline.py:21-27`, `.claude/bin/test_qa_triage.py:12` | Moved names are added to that re-export list | read |
| `test_workflow.mjs --dump` leaves gatekeeper calls out of its summary; its own `test(...)` cases see them | `.claude/bin/test_workflow.mjs:575-584`, `.claude/bin/test_workflow.mjs:136-146` | The gatekeeper-timeout check is a node test | read |
| File sizes: `pipeline.py` 799 lines (limit 800); `agentic-implement.js` 1091 against an allowance of 1094 | `.claude/quality-baseline.json:54-57` | pipeline.py must not grow; the JS stored size is raised by hand | read |

## 5. Data model

```
.claude/agentic.json (optional key):
  "command_timeout_s": 900            # a whole number > 0; seconds each verify, baseline, acceptance or suite command may take

verify phase (added keys, only when the command was cut by time):
  {"name": "tests", ..., "timed_out": true, "timeout_s": 900, "tail": ["timed out after 900 s"]}

verify JSON (added key): "timed_out": ["tests"]          # names of the timed-out phases, [] when none

pipeline-plan JSON (added key): "bash_timeout_ms": 1800000
```

Constants (command_log.py): `DEFAULT_COMMAND_TIMEOUT_S = 900`, `DEFAULT_BASH_LIMIT_MS = 600000` (Claude Code's documented default for `BASH_MAX_TIMEOUT_MS`; not measured here), `BASH_MARGIN_S = 60`.

## 6. Contracts between modules

### C1 · Time limits (WP-01, `command_log.py`)

```python
def command_timeout_s() -> int
    # load_config()["command_timeout_s"], default 900; a bool, a non-int or a value < 1 dies (exit 1) with
    # "command_timeout_s in .claude/agentic.json must be a whole number of seconds above 0"
def bash_limit_ms() -> int
    # BASH_MAX_TIMEOUT_MS from os.environ, else the "env" of .claude/settings.local.json, else of
    # .claude/settings.json, else DEFAULT_BASH_LIMIT_MS; an int or a string of digits above 0 is accepted
    # (settings.json stores "1800000" as a string); anything else (empty, "abc", 0, a bool) is skipped
def budget_s() -> int          # bash_limit_ms() // 1000 - BASH_MARGIN_S, at least 1
def timeout_for(spent_s) -> int    # min(command_timeout_s(), budget_s() - int(spent_s)); may be 0 or less
def timeout_warnings() -> list[str]
    # [] or one warning when command_timeout_s() > budget_s():
    # "command_timeout_s is {T} s but one Bash call of the flow has {B} s (BASH_MAX_TIMEOUT_MS {M} ms minus 60 s):
    #  commands are cut at {B} s; raise BASH_MAX_TIMEOUT_MS in .claude/settings.json"
```

`run_logged(manifest, key, cmd, by, timeout=None)`: `None` means `timeout_for(0)`. A timeout of 0 or less returns `{"code": 124, "tail": ["timed out after 0 s: no time left in this Bash call"], "lines": [], "scan": [], "report": None, "seconds": 0.0, "cached": False}` without running or logging.

### C2 · Verification (WP-01, `verification.py`)

- `run_command(cmd, timeout=None, scan=None)`: `None` means `command_log.timeout_for(0)`; on timeout returns `124, [f"timed out after {timeout} s"]`.
- `acceptance_result(manifest, expect, argv=None, by="acceptance", timeout=None)`: passes `timeout` to run_logged.
- `run_phases(manifest, by, started)`: `verify` and `baseline` pass `started = time.monotonic()`, taken first; each phase runs with `timeout_for(time.monotonic() - started)`, and a phase whose result code is 124 gets `timed_out: True` and `timeout_s` (the timeout it was given).
- verify's acceptance phase runs `acceptance_result(..., timeout=timeout_for(time.monotonic() - started))` and gets the same two keys when the returned `code` is 124 (it has no `exit` key).
- verify's JSON gains `"timed_out"`: the names of the phases with `timed_out`, in phase order.
- `attribute` is unchanged.

### C3 · pipeline-plan (WP-01, `launch.py`)

`checked_config()` calls `command_timeout_s()` (so a bad value fails at the run's start); `pipeline_plan` adds `"bash_timeout_ms": bash_limit_ms()`.

### C4 · The engines (WP-02)

```python
# pipeline_parts.py
def open_defects_note(open_)                  # moved from pipeline.py unchanged
def verification_stop_detail(v, open_)        # str
```
JS mirror `verificationStopDetail(v, open)`. When some phase of `v["phases"]` has `timed_out`, the detail is `"verification timed out ({parts}): raise command_timeout_s in .claude/agentic.json, and BASH_MAX_TIMEOUT_MS in .claude/settings.json if it does not fit"`; otherwise `NO_OWNER`. `{parts}` is `", ".join(f"{name} after {timeout_s} s")` over the timed-out phases in the order of `v["phases"]`. Either way followed by `open_defects_note(open_)`. Both engines use it where they stop with `NO_OWNER` today. `NO_OWNER` and `open_defects_note` move to `pipeline_parts.py` and are added to pipeline.py's re-export list (`.claude/bin/pipeline.py:21-27`), since tests import them from `pipeline`.

Native gatekeeper: `let gateTimeoutMs = 1800000` declared before `gate`; after the plan is read, `if (plan && Number.isInteger(plan.bash_timeout_ms)) gateTimeoutMs = plan.bash_timeout_ms`. The prompt becomes `Run exactly this command from the repo root, calling Bash with timeout: ${gateTimeoutMs}, and return its exit code and its full output:\n\n${AGENTIC} ${cmd}`. gatekeeper.md: call Bash with the timeout the prompt names (`timeout: 1800000` when it names none).

### C5 · Checks only in validate (WP-03, `manifest_check.py`, `agentic.py`)

```python
def validate(manifest, references=True)
def mirror_errors(wp, references=True)        # references=False: the form (MIRROR_RE) and the path checks that need no
                                              # disk (no `..`, no leading `/`); no file or range check
def package_errors(manifest, table, references=True)
def plan_provenance(references)               # agentic.py: provenance_problems(text, references); [] when no architecture.md
def provenance_problems(text, references=True)  # references=False: a read row still needs a file:line token
def require_valid(references=False)
```
`cmd_validate`: `require_valid(references=True)`, `plan_provenance(references=True)`, then prints `complexity_warnings(manifest) + provenance warnings + reused_criteria(manifest, text) + command_log.timeout_warnings()`. `cmd_pipeline_plan` and every other command: `references=False`.

### C6 · Reused criterion numbers (WP-03)

```python
# core.py
AC_MENTION_RE = re.compile(r"(?<![A-Za-z0-9])AC[-_ ]?(\d+)", re.I)
# manifest_check.py
def reused_criteria(manifest, text) -> list[str]
```
The plan's criteria: the `AC-NNN` of `- AC-NNN ·` lines in `text` and of every package's `acs`, as `AC-%03d`. `text` is architecture.md's text (`cmd_validate` reads it; `""` when the file is missing, giving `[]`). The tests: `core.source_files()` whose path matches `TEST_PATH_RE` or is owned (`core.owns`) by an entry of `at_entity(manifest)["files"]` or `qa_entity(manifest)["files"]`, minus every file whose path appears in `text`. Numbers found with `AC_MENTION_RE` in their content (UTF-8, errors replaced). Returns `[]` when no plan number is found there, else one warning: `"AC-001, AC-002 already appear in the tests (a.py, b.py, c.py and N more): a failure there is attributed to this plan's package with the same number; number this plan's criteria from AC-0MM"`, numbers sorted, at most 3 files named, `MM` = highest number found in the tests + 1, zero-padded to 3 digits.

## 7. Conventions

- Mirror the surrounding code: plain functions with a docstring that states the rule; JS mirrors name their Python twin in a comment.
- CI runs Python 3.9: no `X | None`. Functions within 60 lines, lines within 120 characters.
- Messages name the setting and the file to change.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · A slow command times out by name, under the configured limit (#165)
  - Scenario: a temporary repo (`test_agentic.Repo`) with `verify.tests` a script that sleeps 5 s; `.claude/agentic.json` `{"command_timeout_s": 1}`; `AGENTIC_NO_CACHE=1`, `BASH_MAX_TIMEOUT_MS=1800000`.
  - Action: `agentic.py verify`.
  - Expected: exit 3; the JSON's `timed_out` is `["tests"]`; the `tests` phase has `timed_out` `true`, `timeout_s` `1`, and its tail ends with `timed out after 1 s`; it took under 20 s.
  - Must not: time out with `command_timeout_s` 30 (exit 0, `timed_out` `[]`); accept `{"command_timeout_s": 0}` or `"x"` (exit 1 naming `command_timeout_s`).
  - Check: `test_cycle_b.py`, `test_ac_001_*`; fails on `main`
  - WP: WP-01

- AC-002 · Verify's phases share one Bash call's time
  - Scenario: a temporary repo; `verify.build` sleeps 2 s and `verify.tests` sleeps 10 s; environment `BASH_MAX_TIMEOUT_MS=66000` (a 6 s budget); `command_timeout_s` 900.
  - Action: `agentic.py verify`.
  - Expected: `build` passes; `tests` is `timed_out` with a `timeout_s` of at most 4.
  - Must not: give `tests` more than the time left; read a non-number `BASH_MAX_TIMEOUT_MS` (it falls back to the settings files or 600000); skip the string `"1800000"` in `.claude/settings.json`'s `env` when the variable is not set (`bash_limit_ms()` gives 1800000).
  - Check: `test_cycle_b.py`, `test_ac_002_*`; `command_log.bash_limit_ms`, `budget_s`, `timeout_for`, `timeout_warnings` directly
  - WP: WP-01

- AC-003 · The gatekeeper gets the Bash limit, and a timed-out verification says so (#165)
  - Scenario: Annex B's scenario; a plan with `bash_timeout_ms` 3600000.
  - Action: both engines run the scenario; `pipeline-plan` in a temporary repo with `BASH_MAX_TIMEOUT_MS=3600000`.
  - Expected: both engines stop at `verification` with a detail starting `verification timed out (tests after 900 s)` and naming `command_timeout_s`; `pipeline-plan`'s JSON has `bash_timeout_ms` 3600000; in the native engine every gatekeeper prompt after the plan contains `timeout: 3600000`, and the first contains `timeout: 1800000` (a node test in `test_workflow.mjs`, which `test_cycle_b.py` runs and requires to pass).
  - Must not: change the detail of a verification that fails without owners and without a timeout (still `a verification phase fails and no work package owns the failure`).
  - Check: `test_cycle_b.py`, `test_ac_003_*`, running the scenario in both engines as `.claude/bin/test_acceptance_v222.py:79-102` does, and `node .claude/bin/test_workflow.mjs` (skipped without Node)
  - WP: WP-02

- AC-004 · Mirror ranges are checked only by validate (#166)
  - Scenario: a temporary repo whose WP-01 has `"mirror": ["src/a.py:1-3"]` and `src/a.py` with 3 lines; then `src/a.py` cut to 1 line.
  - Action: `open-stage 1`, `close-stage 1 WP-01=done`, `briefs`, `pipeline-plan`, `validate`.
  - Expected: after the cut, every stage command and `pipeline-plan` exit 0; `validate` exits 1 naming `src/a.py:1-3`.
  - Must not: accept a malformed reference (`"mirror": ["src/a.py:x"]`) in a stage command.
  - Check: `test_cycle_b.py`, `test_ac_004_*`; fails on `main`
  - WP: WP-03

- AC-005 · validate warns of reused criterion numbers (#169)
  - Scenario: a temporary repo with `acceptance/test_old.py` holding `def test_ac_002_x` and `AC-007`, and a plan whose criteria are `AC-001`, `AC-002` and whose acceptance file `acceptance/test_new.py` (named in the plan) holds `AC-001`.
  - Action: `agentic.py validate`.
  - Expected: exit 0; a `warning:` line naming `AC-002`, `acceptance/test_old.py` and `AC-008`, and not `AC-001` (the test sets `BASH_MAX_TIMEOUT_MS=1800000` so no timeout warning appears).
  - Must not: warn when no plan number is in the tests.
  - Check: `test_cycle_b.py`, `test_ac_005_*`
  - WP: WP-03

- AC-006 · Docs and release 2.24.4
  - Scenario: the repository after the change.
  - Action: read the release files and docs; run `agentic.py quality`.
  - Expected: plugin version at least 2.24.4; the key after `"2.24.4"` in `upgrade.NOTES` is `"2.24.3"` and its text names 165, 166 and 169; `docs/how-it-works.md` names `command_timeout_s` and `BASH_MAX_TIMEOUT_MS`, and not `2.24.4`; `quality` exits 0.
  - Must not: leave `test_acceptance_v222.py`'s exact pin on the old version.
  - Check: `test_cycle_b.py`, `test_ac_006_*` (the flow's own repo only)
  - WP: WP-04

### Work packages

#### WP-01 · Configurable timeouts within one Bash call

- Wave: 1.
- Files: `.claude/bin/command_log.py`, `.claude/bin/verification.py`, `.claude/bin/launch.py`, `.claude/bin/test_faster_runs.py`, `.claude/bin/test_command_timeout.py`.
- Implements C1, C2, C3.
- ACs: AC-001, AC-002.
- Patterns to mirror: `.claude/bin/command_log.py:86-105`; `.claude/bin/verification.py:345-358`; `.claude/bin/launch.py:666-674` (`checked_config`).
- Gotchas: `verify` has 53 lines: put the `timed_out` marking in `run_phases`, and verify's acceptance phase in a helper (`acceptance_phase(manifest, started)`), to keep `verify` within 60 lines; the stop gate's `GATE_TIMEOUT_S` call keeps its explicit timeout; update `test_faster_runs.py:169` to `timed out after 1 s`; `run_logged`'s early 124 is not logged or cached.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_command_timeout.py`; `python3 -m unittest discover -s .claude/bin -p test_cycle_b.py -k ac_001 -k ac_002`; `python3 -m unittest discover -s .claude/bin -p test_faster_runs.py`.

#### WP-02 · The engines and the gatekeeper

- Wave: 1.
- Files: `.claude/bin/pipeline_parts.py`, `.claude/bin/pipeline.py`, `.claude/workflows/agentic-implement.js`, `.claude/agents/gatekeeper.md`, `.claude/bin/conformance.json`, `.claude/bin/test_workflow.mjs`.
- Implements C4. Consumes the phase keys of C2 and `bash_timeout_ms` of C3 by signature.
- ACs: AC-003.
- Patterns to mirror: `.claude/bin/pipeline.py:45-50`; `.claude/workflows/agentic-implement.js:960-967`; `.claude/workflows/agentic-implement.js:106-108`.
- Gotchas: `pipeline.py` has 799 lines against 800: moving `NO_OWNER` and `open_defects_note` out pays for the change; `plan` is a `const` declared after the first gatekeeper call, so `gate` must read a `let` set later; keep `timeout: 1800000` in gatekeeper.md (`test_definitions.py:244`); the timeout sentence goes before `agentic.py ` in the prompt; conformance.json is written with `json.dumps(indent=2, ensure_ascii=False)` plus a newline.
- Validation: `node .claude/bin/test_workflow.mjs`; `python3 -m unittest discover -s .claude/bin -p test_pipeline.py`; `python3 -m unittest discover -s .claude/bin -p test_qa_triage.py`; `python3 -m unittest discover -s .claude/bin -p test_definitions.py`; `python3 -m unittest discover -s .claude/bin -p test_cycle_b.py -k ac_003`.

#### WP-03 · validate: references once, reused criterion numbers

- Wave: 2.
- Files: `.claude/bin/core.py`, `.claude/bin/manifest_check.py`, `.claude/bin/agentic.py`, `.claude/bin/test_validate_checks.py`, `.claude/bin/test_manifest_check.py`.
- Implements C5, C6. Consumes `command_log.timeout_warnings` (C1) by implementation: `cmd_validate` imports it, so WP-01 must have landed (until then `agentic.py` would not import).
- ACs: AC-004, AC-005.
- Patterns to mirror: `.claude/bin/manifest_check.py:390-411`; `.claude/bin/manifest_check.py:132-155` (warnings as strings); `.claude/bin/agentic.py:202-228`.
- Gotchas: change `.claude/bin/test_manifest_check.py:224-226` to expect `pipeline-plan` to exit 0 on the out-of-range row (the message check goes with it); `provenance_problems` and `validate` keep `references=True` as their default (existing tests call them directly); `require_valid`'s default becomes `False`; a test file the plan names is its own and is skipped.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_validate_checks.py`; `python3 -m unittest discover -s .claude/bin -p test_manifest_check.py`; `python3 -m unittest discover -s .claude/bin -p test_cycle_b.py -k ac_004 -k ac_005`.

#### WP-04 · Docs and release 2.24.4

- Wave: 3.
- Files: `docs/how-it-works.md`, `.claude-plugin/plugin.json`, `.claude/bin/upgrade.py`, `.claude/flow-budget.json`, `.claude/bin/test_acceptance_v222.py`.
- ACs: AC-006.
- Patterns to mirror: `.claude/bin/upgrade.py:156-163`.
- Text: `how-it-works.md`'s `agentic.json` line (371) gains `command_timeout_s`; a paragraph on the shared Bash budget and `timed out`; `validate` checking mirror ranges and 4b rows only before approval; the reused-number warning.
- Gotchas: `NOTES["2.24.4"]` goes directly above `"2.24.3"`; acceptance files write old versions split (`"2.24." + "3"`); the budget is measured last; `flow-history.json` last.
- Validation: `python3 -m unittest discover -s .claude/bin -p "test_*.py"`; `python3 -m unittest discover -s acceptance`; `python3 -m unittest discover -s qa`; `node .claude/bin/test_workflow.mjs`; `python3 .claude/bin/agentic.py quality`.

```json wp-manifest
{
  "maintainer": true,
  "stack": ["python", "typescript"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(node .claude/bin/test_workflow.mjs)", "Bash(python3 .claude/bin/agentic.py quality)"],
  "acceptance": {"files": [".claude/bin/test_cycle_b.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_b.py"},
  "verify": {"build": "python3 -m unittest discover -s bench -p \"test_*.py\"", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s bench/acceptance", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": ["docs/assets/"], "codemap": null},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [], "files": [".claude/bin/command_log.py", ".claude/bin/verification.py", ".claude/bin/launch.py", ".claude/bin/test_faster_runs.py", ".claude/bin/test_command_timeout.py"],
     "acs": ["AC-001", "AC-002"], "mirror": [".claude/bin/command_log.py:86-105", ".claude/bin/verification.py:345-358", ".claude/bin/launch.py:666-674"]},
    {"id": "WP-02", "wave": 1, "depends_on": [], "files": [".claude/bin/pipeline_parts.py", ".claude/bin/pipeline.py", ".claude/workflows/agentic-implement.js", ".claude/agents/gatekeeper.md", ".claude/bin/conformance.json", ".claude/bin/test_workflow.mjs"],
     "acs": ["AC-003"], "mirror": [".claude/bin/pipeline.py:45-50", ".claude/workflows/agentic-implement.js:960-967", ".claude/workflows/agentic-implement.js:106-108"]},
    {"id": "WP-03", "wave": 2, "depends_on": ["WP-01"], "files": [".claude/bin/core.py", ".claude/bin/manifest_check.py", ".claude/bin/agentic.py", ".claude/bin/test_validate_checks.py", ".claude/bin/test_manifest_check.py"],
     "acs": ["AC-004", "AC-005"], "mirror": [".claude/bin/manifest_check.py:390-411", ".claude/bin/manifest_check.py:132-155", ".claude/bin/agentic.py:202-228"]},
    {"id": "WP-04", "wave": 3, "depends_on": ["WP-01", "WP-02", "WP-03"], "files": ["docs/how-it-works.md", ".claude-plugin/plugin.json", ".claude/bin/upgrade.py", ".claude/flow-budget.json", ".claude/bin/test_acceptance_v222.py"],
     "acs": ["AC-006"], "mirror": [".claude/bin/upgrade.py:156-163"]}
  ]
}
```

## 9. Test strategy

- Unit: `test_command_timeout.py` (WP-01), `test_validate_checks.py` (WP-03).
- Acceptance: `test_cycle_b.py`, written first; AC-001 and AC-004 fail on `main`.
- Executed by hand (`"maintainer": true`); the new tests also run with `.claude/rules` moved away, as in a CI clone.

## 10. Decisions

| Decision | Discarded | Why |
|---|---|---|
| `command_timeout_s` in `.claude/agentic.json` (user's choice) | A manifest field | The same name xmm-test-tool patched in locally; one setting per project, not per plan |
| One budget per Bash call (`BASH_MAX_TIMEOUT_MS` − 60 s), the gatekeeper told the same limit (user's choice) | The flow raising the settings itself; a warning only | A slow phase ends by name inside agentic.py instead of the gatekeeper's call being lost; settings stay the person's |
| The budget also applies under the fallback engine | Only in the native engine | Both engines send the same gate commands (conformance); the limit is read where verify runs |
| A timed-out phase keeps its status and gains `timed_out` | A new status | Every engine filter on `regression`/`fails` keeps working; only the stop detail changes |
| References (mirror and 4b) checked only by `validate` (user's choice) | Also at a fresh run's start | pipeline-plan cannot tell a fresh run from a resumed one; the ranges describe the code before the cycle. This reverses the earlier rule that pipeline-plan checks 4b too (`.claude/bin/test_manifest_check.py:223-227`) |
| WP-03 in wave 2 after WP-01, WP-04 in wave 3 | All of WP-01..03 in wave 1 | `cmd_validate` calls `command_log.timeout_warnings`, which does not exist before WP-01, so AC-004 and AC-005 would crash in `validate`; WP-02 still runs beside WP-01 |
| A warning with the first free number (user's choice) | Attribution by acceptance file | Attribution stays as it is; the architect renumbers |
| Version 2.24.4 | 2.25.0 | Fixes |

## 11. Risks and open questions

- `DEFAULT_BASH_LIMIT_MS` (600000) is Claude Code's documented default, not measured here; the flow installs 1800000 in `.claude/settings.json`.
- Whether Claude Code honours a gatekeeper timeout above `BASH_MAX_TIMEOUT_MS`: not measured; the plan sends exactly that limit.
- Under the fallback engine a verify that today takes more than the Bash budget would now time out; the message names the setting to raise.
- `reused_criteria` does not scan `.claude/` (`SKIP_DIRS`), but this repository's `acceptance/`, `qa/` and `bench/` hold `test_ac_NNN` tests, so `validate` will warn on most plans here, as in any project whose tests carry `AC-NNN` (accepted by the user).
- `agentic-implement.js` is at 1091 lines against an allowance of 1094: the person executing the plan raises its stored `lines` (and `long_lines`, 64, if WP-02 adds a line over 120 characters) in `.claude/quality-baseline.json` by what WP-02 adds, before wave 1 (the stop gate holds WP-02 to its files' quality limits), and says so in the PR.
- The 60 s margin also covers what runs after verify in the same Bash call: `quality_phase()` (no timeout) and, in the native engine's `WAVE_TAIL`, `open-stage review` and `callers`. Not measured.
- Rollback: install 2.24.3.

## Annex B · Conformance scenario

`a verification that timed out stops with its reason`: the first `verify` answers exit 3 with `{"ok": false, "blocking": ["tests"], "preexisting_failures": [], "suspects": {}, "timed_out": ["tests"], "phases": [{"name": "tests", "passed": false, "status": "fails", "timed_out": true, "timeout_s": 900, "tail": ["timed out after 900 s"], "failing_lines": ["timed out after 900 s"]}]}`.

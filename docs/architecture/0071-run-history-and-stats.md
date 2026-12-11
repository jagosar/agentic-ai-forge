# Architecture: every run records its flow version, its run id and the class of its stop, and `agentic.py stats` reports the first-run OK rate (issues 255 and 256; agentic-flow 2.28.0, lot 257)
Type: feature · Size: standard

## 1. Goal

This is the first item of lot #257, the 2.28 reliability release. The lot's aim is xmm-next cycles that are `OK` at the first run. That cannot be measured today:
- **#255:** the run's result does not record which flow version produced it. In about 50 xmm-next runs (cycles 17-39), no version was recorded, so several possible regressions (#203/#212, #213, #226, #247) could not be confirmed or ruled out.
- **#256:** nobody classifies why a run stopped, and nobody keeps the first-run OK rate. The nightly evaluation counts them by hand: about 50 runs, 3 cycles `OK` at the first run, about 10 stops caused by the flow.

After this change (the user's choices):
- Both engines' saved result (`workflow-result.json`) carries:
  - `flow_version`, from `installer.flow_version()`;
  - `run_id`, the Workflow tool's `wf_…` id given to `save-result --run`, else the flow's own run id (`command_log.run_id()`);
  - `stop_class`, one of `flow`, `environment`, `project`, `unknown`, or `null` for an `OK` run.
- `stop_class` comes from a fixed table of the stop texts both engines use. Anything the table does not know is `unknown`. A `REVIEW` with no `failed_stage` (a run that ended with pending items) is `project`.
- Every saved result appends one line to `.claude/state/runs/history.jsonl`.
- `agentic.py stats` reads that file and prints one JSON line: the runs; the first-run OK rate over the plans (a plan is a cycle, identified by the hash of its `architecture.md`); and the stops by class and by version.
- The receipt shows `flow_version` and `stop_class` in its Result section.
- **Releases (the user's choice):** the whole lot goes out as one 2.28.0, on the long-lived branch `release/2.28`. This item already sets the version to 2.28.0 and opens `NOTES["2.28.0"]`; later items add their lines to it. The branch is merged once, when the lot is done.

## 2. Scope

### Included
- A new `run_history.py`: the stop class, the record's stamp, the history line and the stats.
- `agentic.py`: `save-result` stamps and records; a new command, `stats`.
- `launch.run_pipeline`: stamps and records the fallback's result.
- `receipt.py`: shows the two fields.
- Docs, `implement.md`, and the 2.28.0 version with its note.

### Excluded (non-goals)
- Reading the history across repositories, or sending it anywhere.
- Classifying the old results that are already saved.
- Telling a flow bug from an environment fault beyond the table (`unknown` is honest).
- The other items of lot #257.

## 3. Stack
Python 3.9+ (standard library only).

## 4. Repository structure
```
.claude/bin/run_history.py               WP-01  stop_class, stamp, record, stats (new)
.claude/bin/agentic.py                   WP-02  save-result stamps and records; `stats`
.claude/bin/launch.py                    WP-02  run_pipeline stamps and records
.claude/bin/receipt.py                   WP-02  flow_version and stop_class in Result
.claude/bin/installer.py                 WP-02  INSTALL_BIN gains run_history
.claude/bin/test_definitions.py          WP-02  45 commands
.claude/commands/implement.md            WP-03  shows flow_version and stop_class; `stats`
docs/how-it-works.md                     WP-03
.claude-plugin/plugin.json               WP-03  2.28.0
.claude/bin/upgrade.py                   WP-03  NOTES["2.28.0"]
.claude/flow-budget.json                 WP-03
.claude/bin/test_cycle_ze.py             AT
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| `save-result` saves the native workflow's result and adds `timings` | `.claude/bin/agentic.py:299-360` | After `data["timings"]`, `data = run_history.stamp(data, run)` and `run_history.record(data)`, both before writing | read |
| The fallback engine writes its result | `.claude/bin/launch.py:716-724` | The same two calls, with `run=None` | read |
| The flow's version: plugin.json, else the install record | `.claude/bin/installer.py:46-55` | `flow_version()`; imported inside `stamp` (installer is not on the hook path) | read |
| The flow's run id | `.claude/bin/command_log.py:228-234` | `command_log.run_id()` | read |
| The plan's hash | `.claude/bin/stage.py:285-290` | `stage.plan_hash()` | read |
| The stop texts of the native engine | `.claude/workflows/agentic-implement.js:444-460`, `.claude/workflows/agentic-implement.js:778-817`, `.claude/workflows/agentic-implement.js:1160` | The table matches their opening words; the Python engine's texts are in `pipeline.py`, `pipeline_parts.py`, `pipeline_repair.py` and `findings.py`; "the gatekeeper could not find .claude/bin/agentic.py" is native-only | read |
| A test pins the saved result's exact contents | `.claude/bin/test_agentic.py:738-745` | WP-02: it pops `flow_version`, `run_id` and `stop_class` too, before comparing | read |
| The receipt | `.claude/bin/receipt.py:60-103` | `build_receipt` adds `flow_version` and `stop_class`; `render_receipt`'s Result section shows them | read |
| The commands table and its docstring | `.claude/bin/agentic.py:10-60`, `.claude/bin/agentic.py:546-563`, `.claude/bin/test_definitions.py:508-511` | `stats` is added to both; the count goes to 45 | read |
| Every non-test module is installed | `.claude/bin/installer.py:19-23` | `run_history` joins `INSTALL_BIN` | read |
| The release notes | `.claude/bin/upgrade.py:150-160` | `NOTES["2.28.0"]` directly above `"2.27.5"` | read |

## 5. Data model

The saved result gains three keys:
```json
{"flow_version": "2.28.0", "run_id": "wf_17f260fd-a60", "stop_class": "project"}
```

`.claude/state/runs/history.jsonl` holds one JSON line per saved run:
```json
{"at": "2026-12-12T03:10:00Z", "flow_version": "2.28.0", "run_id": "wf_…", "plan": "<sha256 of architecture.md>",
 "result": "REVIEW", "failed_stage": "verification", "stop_class": "project", "fix_cycles": 1, "step_seconds": 812.4}
```

## 6. Contracts between modules

```python
# .claude/bin/run_history.py  (imports only core, command_log and the standard library at module level)
HISTORY = STATE / "runs" / "history.jsonl"
STOP_CLASSES = ("flow", "environment", "project", "unknown")
# (opening words of a detail, class), checked in order; a detail matches when it starts with the words.
STOP_TABLE = (
    ("the gatekeeper returned no usable result", "environment"),
    ("the gatekeeper could not find .claude/bin/agentic.py", "environment"),
    ("the guardrail hook is not running", "environment"),
    ("the baseline could not be measured", "environment"),
    ("the budget of", "environment"),
    ("QA did not run: the environment refused", "environment"),
    ("verification timed out", "environment"),
    ("the stage could not be opened", "environment"),
    ("the acceptance stage could not be", "environment"),
    ("the review stage could not be opened", "environment"),
    ("the QA stage could not be opened", "environment"),
    ("a verification phase fails and no work package owns the failure", "project"),
    ("the wave ended with blockers", "project"),
    ("the test-author could not repair the acceptance tests", "project"),
    ("the test-author's fix did not pass", "project"),
    ("the test-author's repair of old tests did not pass", "project"),
    ("the existing suite is not green before the refactor", "project"),
    ("the acceptance tests are still weak", "project"),
    ("pipeline-plan failed: the manifest is not valid", "project"),
    ("files changed during", "flow"),
    ("the fix ended with blockers", "project"),
    ("the test-author cannot test some criterion", "project"),
    ("acceptance did not end up red", "project"),
    ("the reviewer returned no", "flow"),
    ("the standards reviewer returned no", "flow"),
    ("pipeline-plan produced no readable output", "flow"),
    ("the test-author returned no usable report", "flow"),
    ("the test-auditor returned no report", "flow"),
    ("QA returned no report", "flow"),
)
def stop_class(result) -> str | None:   # unannotated in code (3.9)
    """None for an OK result; else the table's class when the detail starts with a row's words (checked first: both
    engines also stop with QA_NOT_RUN_DETAIL and no failed_stage); else "project" for a REVIEW with no failed_stage;
    else "unknown", also for anything not a dict."""
def stamp(result, run=None):
    """A copy of the result with flow_version, run_id (run, else command_log.run_id()) and stop_class."""
def record(result):
    """Appends the result's history line (section 5) to HISTORY; OSError is ignored (the history is a convenience).
    plan: stage.plan_hash(), imported lazily here; step_seconds: result["timings"]["seconds"] when it is a number.
    It creates HISTORY.parent first, and appends without a lock (one run saves at a time)."""
def stats(lines=None):
    """{"runs": N, "plans": P, "first_run_ok": K, "first_run_ok_rate": K / P rounded to 2 (None when P is 0),
        "stops": {class: n}, "by_version": {version: {"runs": n, "ok": n, "stops": {class: n}}}}.
    lines: an iterable of raw JSONL text lines (str); a line that does not parse, is not a dict or has no "plan" is
    skipped and does not count in "runs". A plan's first run is its earliest line by "at" (ties: file order).
    lines None: read HISTORY's lines (missing: none)."""
```

- `agentic.py stats` prints `json.dumps(run_history.stats())` and exits 0.
- `save-result`: `data = run_history.stamp(data, run)`, then `run_history.record(data)`, then it writes as today. Its printed line gains ` [stop: <class>]` at its very end, after the usage note, when the class is not None.
- `run_pipeline`: the same, with `run=None`.

## 7. Conventions
- Mirror each module's style.
- Lines of at most 120 characters.
- Tests named `test_ac_00N_<behaviour>`.
- Release: one 2.28.0 for the whole lot, on `release/2.28`. This item sets the version and opens the note; nothing is merged until the lot is done.
- Archived by the maintainer as `docs/architecture/0071-run-history-and-stats.md`, with its line in `docs/architecture/README.md`.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · The stop class comes from the table, and unknown stays unknown (#256)
  - Expected:
    - an `OK` result gives `None`;
    - `REVIEW` with no `failed_stage` gives `project`;
    - each table row's opening words followed by more text gives its class;
    - a `detail` the table does not know, an empty one or `None` gives `unknown`;
    - a value that is not a dict gives `unknown`.
  - Must not: classify by a word in the middle of a detail.
  - Check: `test_cycle_ze.py`. It fails on `main`.
  - WP: WP-01

- AC-002 · `save-result` and the fallback stamp the result and append the history (#255, #256)
  - Scenario: a `test_agentic.Repo`. `.agentic-result.json` holds `{"result": "REVIEW", "failed_stage": "verification", "detail": "a verification phase fails and no work package owns the failure (see verification)", "fix_cycles": 1}`.
  - Action: `agentic.py save-result .agentic-result.json --run wf_test-1`.
  - Expected:
    - `workflow-result.json` holds `flow_version` equal to `installer.flow_version()` run in the repo, `run_id` `wf_test-1` and `stop_class` `project`;
    - `history.jsonl` gains one line with those values, the plan's hash and `fix_cycles` 1;
    - the printed line ends with `[stop: project]`;
    - without `--run`, after `command_log.reset()` in the repo, `run_id` is the flow's run id;
    - `launch.run_pipeline`'s source calls `run_history.stamp` and `run_history.record`.
  - Must not: fail when `history.jsonl` cannot be written (a folder in its place).
  - Check: `test_cycle_ze.py`. It fails on `main`.
  - WP: WP-02

- AC-003 · `agentic.py stats` reports the first-run OK rate (#256)
  - Scenario: `history.jsonl` with five lines:
    - plan A: REVIEW (`project`, 2.27.4), then OK (2.27.4);
    - plan B: OK (2.28.0);
    - plan C: REVIEW (`environment`, 2.28.0);
    - one line that is not JSON.
  - Expected: `run_history.stats(lines)` gives `runs` 4, `plans` 3, `first_run_ok` 1 and `first_run_ok_rate` 0.33, plus `stops` `{"project": 1, "environment": 1}` and `by_version["2.28.0"]` `{"runs": 2, "ok": 1, "stops": {"environment": 1}}`.
  - Must not: fail on no lines (`runs` 0, `first_run_ok_rate` None).
  - Check: `test_cycle_ze.py`. It fails on `main`.
  - WP: WP-01

- AC-006 · The `stats` command prints those numbers (#256)
  - Scenario: a `test_agentic.Repo` with AC-003's `history.jsonl`.
  - Expected: `agentic.py stats` exits 0 and prints one JSON line equal to AC-003's numbers; without the file, `runs` 0 and `first_run_ok_rate` null.
  - Check: `test_cycle_ze.py`. It fails on `main`.
  - WP: WP-02

- AC-004 · The receipt shows the version and the class (#255, #256)
  - Expected: `render_receipt(build_receipt({"result": "REVIEW", "flow_version": "2.28.0", "stop_class": "project"}))`'s Result section holds `flow_version: 2.28.0` and `stop_class: project`.
  - Must not: change the receipt's sections (`receipt.SECTIONS`).
  - Check: `test_cycle_ze.py`.
  - WP: WP-02

- AC-005 · Docs and the 2.28.0 version
  - Expected:
    - the version is 2.28.0, and `NOTES["2.28.0"]` names `255` and `256`;
    - `implement.md` holds `stop_class` and `agentic.py stats`;
    - `docs/how-it-works.md` holds `history.jsonl` and `first_run_ok_rate`.
  - Check: `test_cycle_ze.py`, skipped outside the flow's repo.
  - WP: WP-03

### Work packages

#### WP-01 · run_history

- Wave: 1.
- Files: `.claude/bin/run_history.py`.
- ACs: AC-001, AC-003.
- Patterns to mirror: `.claude/bin/receipt.py:1-58` (pure functions over a record, tolerant of bad types).
- Gotchas:
  - `stamp` imports `installer` inside the function, and `record` imports `stage` inside the function, not at module level.
  - Every `open`, `read_text` and `write_text` names `encoding="utf-8"` (`test_quality.EncodingTests`).
  - `test_install`'s shipped-modules test fails until WP-02 adds `run_history` to `INSTALL_BIN`: not a regression of this package.
  - `record` writes `at` as UTC ISO with `Z`.
  - `stats` sorts a plan's lines by `at`, then by file order.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_cycle_ze.py -k ac_001 -k ac_003`.

#### WP-02 · Wiring: save-result, the fallback, stats, the receipt

- Wave: 2 (it runs `run_history`'s code).
- Depends on: WP-01.
- Files:
  - `.claude/bin/agentic.py`;
  - `.claude/bin/launch.py`;
  - `.claude/bin/receipt.py`;
  - `.claude/bin/installer.py`;
  - `.claude/bin/test_definitions.py`;
  - `.claude/bin/test_agentic.py`.
- ACs: AC-002, AC-004, AC-006.
- Patterns to mirror: `.claude/bin/agentic.py:338-360`, `.claude/bin/receipt.py:60-103`.
- Gotchas:
  - `agentic.py` and `launch.py` keep their long-line counts.
  - The commands docstring gains `stats`, and the count goes to 45.
  - `agentic.py` imports `run_history` at module level (its own top-level imports are only `core`, `command_log` and the standard library); `launch.py` (772 lines, limit 800) imports it inside `run_pipeline`.
- Validation:
  - `python3 -m unittest discover -s .claude/bin -p test_definitions.py`;
  - `python3 -m unittest discover -s .claude/bin -p test_receipt.py`;
  - `python3 -m unittest discover -s .claude/bin -p test_agentic.py`;
  - `python3 -m unittest discover -s .claude/bin -p test_cycle_ze.py -k ac_002 -k ac_004 -k ac_006`.

#### WP-03 · Docs and 2.28.0

- Wave: 3.
- Files: `.claude/commands/implement.md`, `docs/how-it-works.md`, `docs/how-to/README.md`, `.claude-plugin/plugin.json`, `.claude/bin/upgrade.py`, `.claude/flow-budget.json`.
- ACs: AC-005.
- Patterns to mirror: `.claude/bin/upgrade.py:150-160`.
- Edits:
  - **`implement.md`:** the result's presentation names `flow_version` and `stop_class`, and points to `python3 .claude/bin/agentic.py stats` for the history.
  - **`how-it-works.md`:** a paragraph on the history and `stats`.
  - **`NOTES["2.28.0"]`:** the first line of the lot's note, naming #255 and #256.
  - **`flow-budget.json`:** the values `test_lean.py` prints in its failure message once every other edit, this package's `upgrade.py` and `implement.md` included, is in, with a `why` naming 2.28.0.
  - **`docs/how-to/README.md`:** `stats` in its "Script reference", with no version written.
- Validation:
  - `python3 -m unittest discover -s .claude/bin -p test_lean.py`;
  - `python3 -m unittest discover -s .claude/bin -p test_cycle_ze.py -k ac_005`.

```json wp-manifest
{
  "maintainer": true,
  "stack": ["python"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(python3 .claude/bin/agentic.py quality)"],
  "acceptance": {"files": [".claude/bin/test_cycle_ze.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_ze.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": ["docs/assets/"], "codemap": null},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [], "files": [".claude/bin/run_history.py"],
     "acs": ["AC-001", "AC-003"], "mirror": [".claude/bin/receipt.py:1-58"]},
    {"id": "WP-02", "wave": 2, "depends_on": ["WP-01"], "files": [".claude/bin/agentic.py", ".claude/bin/launch.py", ".claude/bin/receipt.py", ".claude/bin/installer.py", ".claude/bin/test_definitions.py", ".claude/bin/test_agentic.py"],
     "acs": ["AC-002", "AC-004", "AC-006"], "mirror": [".claude/bin/agentic.py:338-360", ".claude/bin/receipt.py:60-103"]},
    {"id": "WP-03", "wave": 3, "depends_on": ["WP-02"], "files": [".claude/commands/implement.md", "docs/how-it-works.md", "docs/how-to/README.md", ".claude-plugin/plugin.json", ".claude/bin/upgrade.py", ".claude/flow-budget.json"],
     "acs": ["AC-005"], "mirror": [".claude/bin/upgrade.py:150-160"]}
  ]
}
```

## 9. Test strategy
- Pure tests for the table and the stats.
- A temporary repo for `save-result` and `stats`.
- `test_cycle_ze.py` is written first.
- The plan is executed by hand by the maintainer, package by package in the manifest's wave order.

## 10. Decisions

| Decision | Discarded | Why |
|---|---|---|
| A fixed table of opening words, `unknown` for the rest (user's choice) | Only environment and unknown | It measures more, and `unknown` stays honest |
| A REVIEW with no `failed_stage` is `project` | `unknown` | The run finished; what is left is pending work in the project's code |
| An agent returning no report is `flow` | `environment` | It is the flow's agent contract that failed |
| A plan is a cycle (the hash of `architecture.md`) | The run id | A cycle's reruns share its plan; the run id changes with each run |
| The `wf_…` id when given, else the flow's run id | Always the flow's | The `wf_…` id is the one people quote |
| One 2.28.0 for the lot, on `release/2.28` (user's choice) | 2.28.x per item | The user wants one release |
| The chain WP-01 → WP-02 → WP-03 | Same wave | WP-02 runs WP-01's code |

## 11. Risks and open questions
- A stop text that later changes its opening words falls to `unknown` until the table follows it. `test_cycle_ze.py` checks that each row's words appear in `agentic-implement.js`, and, except the native-only "the gatekeeper could not find .claude/bin/agentic.py", in one of `pipeline.py`, `pipeline_parts.py`, `pipeline_repair.py`, `findings.py` (several are inline literals, not constants).
- The history is local to each repository and is not committed; a fresh clone starts it empty.
- A REVIEW with no `failed_stage` can also come from the flow, for example a fix limit reached on a flake. The table cannot tell this apart; it counts as `project`.
- Rollback: install 2.27.5.

## Annex A · Conflict scan

| Pair | Shared contract | Conflict |
|---|---|---|
| WP-01 · WP-02 | `stamp`, `record`, `stats` | Fixed in section 6 |
| WP-02 · existing tests | The receipt's sections; the command count (`test_definitions.py`) | Sections unchanged; the count is owned |

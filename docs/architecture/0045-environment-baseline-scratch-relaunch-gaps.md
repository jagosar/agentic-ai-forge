# Architecture: an environmental baseline failure stops the run, scanners skip the scratch folder, a lost answer is relaunched instead of resumed, and the result shows long gaps (issues 177, 178, 179, 150; agentic-flow 2.24.7)
Type: fix · Size: standard

## 1. Goal

Cycle E of issue 170, from the xmm-test-tool nightly:

- **#177.** In cycle 26 the baseline failed with `EBUSY`, and that phase then counted as a "pre-existing failure" that hid later regressions. After this change, a baseline phase that fails with an environment sign runs once more. If it fails that way again, the baseline exits 1 and the run stops before the waves, naming the phase.
- **#178.** `quality` and `rules-sync` read `.agentic-tmp/`, the scratch folder the stages ignore. After this change every scanner skips it, and `install` adds it to `.gitignore`.
- **#179.** Resuming a run with `resumeFromRunId` replays a lost gatekeeper answer from Claude Code's cache, and the script cannot force that step to run again. After this change, a stop on a lost or timed-out answer says to relaunch with `start_wave`, and `/implement` does so.
- **#150.** Each line of the command log carries its clock time, and `timings` lists the gaps of 30 minutes or more between flow steps. A computer that slept leaves evidence in the result.

## 2. Scope

### Included

- `verification.baseline`: one retry of an environmental failure; exit 1 and `environment_failures` when it persists.
- Both engines: the baseline stop detail names the environment.
- `core.SKIP_DIRS` gains `.agentic-tmp`; `installer.INSTALL_GITIGNORE` gains `.agentic-tmp/`.
- `LOST` and the gate-timeout note say to relaunch with `start_wave`; `implement.md` does it.
- `command_log`: an `at` timestamp on every line; `timings()["gaps"]`.
- Release 2.24.7.

### Excluded (non-goals)

- Making `resumeFromRunId` rerun a cached answer: the cache belongs to Claude Code, outside the flow.
- Classifying the environment in `verify`: #177 is about the baseline.
- Deciding why a gap happened: the result only reports it.
- Issue 176 (cycle F).

## 3. Stack

Python 3.9+ (standard library only) and the Node.js the CI uses for `test_workflow.mjs`.

- Unit and acceptance: `python3 -m unittest discover -s .claude/bin -p "test_*.py"`
- The workflow: `node .claude/bin/test_workflow.mjs`
- Quality limits: `python3 .claude/bin/agentic.py quality`

## 4. Repository structure

```
.claude/bin/verification.py              WP-01  baseline: environment retry
.claude/bin/command_log.py               WP-01  `at` on every line; timings()["gaps"]
.claude/bin/test_baseline_env.py         WP-01  new: unit tests
.claude/bin/core.py                      WP-02  SKIP_DIRS gains ".agentic-tmp"
.claude/bin/installer.py                 WP-02  INSTALL_GITIGNORE gains ".agentic-tmp/"
.claude/bin/pipeline_parts.py            WP-02  LOST, GATE_TIMEOUT_NOTE, BASELINE_ERROR
.claude/bin/pipeline.py                  WP-02  the baseline stop uses BASELINE_ERROR
.claude/workflows/agentic-implement.js   WP-02  the same texts
.claude/commands/implement.md            WP-02  relaunch with start_wave after a lost answer
docs/how-it-works.md                     WP-03
docs/how-to/README.md                    WP-03  the stop line (same line count)
.claude-plugin/plugin.json               WP-03  2.24.7
.claude/bin/upgrade.py                   WP-03  NOTES["2.24.7"]
.claude/flow-budget.json                 WP-03
.claude/bin/test_acceptance_v222.py      WP-03  its version pin (line 229)
.claude/bin/test_cycle_e.py              AT     the acceptance tests of this design
.claude/flow-history.json                by hand, last commit
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| `baseline` runs the phases, saves them and exits 1 only when one exited 124, 126 or 127 | `.claude/bin/verification.py:451-469` | The retry goes in a helper called before saving | read |
| `run_phases(manifest, by, started)` and `timeout_for` share one Bash call's time | `.claude/bin/verification.py:345-360`, `.claude/bin/command_log.py:60-95` | The retry uses `timeout_for(time.monotonic() - started)` | read |
| Since design 0044, `run_logged` with `by="baseline"` never replays a failure | `.claude/bin/command_log.py:143-175` | The retry really runs again | read |
| `_append` writes one JSON line per command or step; `timings()` reads them | `.claude/bin/command_log.py:136-142`, `.claude/bin/command_log.py:229-253` | Lines gain `at`; `timings` gains `gaps` | read |
| Steps are logged at the end of an `agentic.py` command, with its seconds | `.claude/bin/agentic.py:498-508` | `at` is the end; a line's start is `at - seconds` | read |
| The baseline stop in both engines | `.claude/bin/pipeline.py:238-243`, `.claude/workflows/agentic-implement.js:1006-1010` | Uses the `BASELINE_ERROR` constant | read |
| `LOST`, `GATE_TIMEOUT_NOTE` / `gate_timeout_note` and their JS twins; `LOST` is also the stop at `prepare` and `baseline` | `.claude/bin/pipeline_parts.py:41-53`, `.claude/bin/pipeline_parts.py:105-111`, `.claude/workflows/agentic-implement.js:369`, `.claude/workflows/agentic-implement.js:442-446`, `.claude/bin/pipeline.py:219-240` | Both gain the relaunch advice, which covers the early stages | read |
| A run with a `start_wave` skips the baseline and wave 0 | `.claude/bin/pipeline.py:236-246` | Why the advice has two cases | read |
| `SKIP_DIRS` is read by `source_files` (quality, codemap, stack detection) and by repo_scan | `.claude/bin/core.py:80-81`, `.claude/bin/core.py:351-361`, `.claude/bin/repo_scan.py:220` | Add `.agentic-tmp` | read |
| `install` appends the missing `INSTALL_GITIGNORE` lines | `.claude/bin/installer.py:38`, `.claude/bin/installer.py:229-239` | Add `.agentic-tmp/` | read |
| implement.md's resume paragraph | `.claude/commands/implement.md:31` | Gains the lost-answer case | read |
| `test_definitions.py` pins `SKIP_DIRS` as a public name of core | `.claude/bin/test_definitions.py:481` | Stays a set | read |

## 5. Data model

```
command log line (both kinds) gains: "at": 1796379450.6        # time.time() when the line is written
timings()["gaps"]: [{"minutes": 394, "from": "01:55", "to": "08:29", "after": "close-stage", "before": "verify"}]  # steps are logged as their subcommand alone
  # gaps of GAP_REPORT_S (1800 s) or more between one line's end and the next line's start; at most 5, largest first;
  # the key is left out when there is none
baseline JSON gains: "environment_failures": ["tests"]          # phases that failed twice with an environment sign
baseline phase gains (when retried): "retried": true, and "environment": true if it still failed that way
```

Constants:
- `verification.ENVIRONMENT_RE = re.compile(r"\b(EBUSY|EACCES|EPERM)\b|being used by another process|resource busy", re.I)`
- `command_log.GAP_REPORT_S = 1800`
- `command_log.MAX_GAPS = 5`

## 6. Contracts between modules

### C1 · Baseline (WP-01)

`environment_failed(phase) -> bool`: true when the phase failed (`passed` is False) and either its exit is 124 or `ENVIRONMENT_RE` matches its `tail` or `_scan` lines.

`retry_environment(manifest, phases, started) -> list`: each phase of `VERIFY_PHASES` with a command in `manifest["verify"]` (never the extra `quality` phase) that `environment_failed` runs once more, through a `run_phase(manifest, name, cmd, by, started)` helper pulled out of `run_phases` (so `timed()` and `report` are reused). A phase that timed out with `NO_TIME_LEFT` (no time left in the Bash call) is not retried. The retry runs before the loop that pops `_scan`. The new result replaces the phase, with `retried: True`. If it still fails that way, it also gets `environment: True`. Other phases are unchanged.

`baseline` calls `retry_environment` before saving. Its JSON gains `environment_failures` (the names of the phases with `environment`); those phases also stay in `preexisting_failures` and in the ledger line, as failed phases do today. The saved `baseline.json` keeps the phases with their `retried`/`environment` keys; `environment_failures` is only in the printed JSON. It exits 1 when a phase errored (124, 126 or 127) or `environment_failures` is not empty.

### C2 · Gaps (WP-01)

- `_append(line)` adds `"at": time.time()` to every line unless the line already has one (tests build lines with their own `at`). `log_output` lines do not go through `_append` and carry no `at`: `_gaps` skips them.
- `timings()` adds `gaps`:
  - Read the lines in order, skipping those without a numeric `at`.
  - For each line after the first, its start is `at - (seconds or 0)`, and its gap is that start minus the previous line's `at`.
  - Report the gaps of `GAP_REPORT_S` or more: at most `MAX_GAPS`, largest first.
  - Each gap gives:
    - `minutes` (`int(gap // 60)`, floored);
    - `from` and `to` (`%H:%M`, local time);
    - `after` and `before`: the `step` or `command` of the two lines, the command cut to 60 characters.

### C3 · Texts (WP-02)

```python
RELAUNCH = ("relaunch the run, not a resume (which would replay this answer): with no `start_wave` if it stopped at "
            "prepare, baseline or wave 0, else with `start_wave` set to the wave after the last one that closed")
# defined above LOST (pipeline_parts.py:51); no braces, since GATE_TIMEOUT_NOTE goes through .format
LOST = ("the gatekeeper returned no usable result (a timeout or garbled output); the command may have run anyway: "
        "check `agentic.py status`, then " + RELAUNCH)
GATE_TIMEOUT_NOTE = ("; the gatekeeper's Bash call timed out (exit 124) at {labels} and was not retried, since the "
                     "command may have run: check `agentic.py status`, then " + RELAUNCH)  # the head is today's, unchanged
BASELINE_ERROR = ("the baseline could not be measured: a verify command did not run, timed out or failed for the "
                  "environment (see `environment_failures` in the baseline)")
```
The JS mirrors use the same texts. `pipeline.py` and the JS use `BASELINE_ERROR` where they stop at `baseline` today.

`implement.md`, after the resume paragraph: when the result's `detail` names a lost or timed-out gatekeeper answer, do not resume the run from `/workflows`. Relaunch the workflow instead, after running `python3 .claude/bin/agentic.py release` (for either kind of relaunch: a stop in wave 0 leaves the test-author's claim): with `args` `{}` when `failed_stage` is `prepare`, `baseline` or `wave 0` (a `start_wave` would skip the baseline and wave 0), else with `start_wave` set to the wave after the last one the ledger shows as closed.

## 7. Conventions

- Mirror the surrounding code: plain functions with a docstring that states the rule. JS mirrors name their Python twin in a comment.
- CI runs Python 3.9. Functions stay within 60 lines, lines within 120 characters.
- New functions follow the surrounding code, which has no type annotations (an exception to the Python rules' annotations line).

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · An environmental baseline failure is retried, then stops the run (#177)
  - Scenario: a temporary repo (`test_agentic.Repo`) whose `verify.tests` script prints `Error: EBUSY: resource busy or locked`, exits 1 and counts its runs.
  - Action: `agentic.py baseline`.
  - Expected: exit 1; the script ran twice; the JSON's `environment_failures` is `["tests"]`; the phase has `retried` and `environment` true.
  - Must not:
    - stop on an ordinary failure: a script that prints `FAILED test_a` and exits 1 runs once, the baseline exits 0 and the phase is a pre-existing failure, as today;
    - fail the second time without a sign: a script that fails with EBUSY only on its first run exits 0 on the retry, and the baseline exits 0 with `retried` true.
  - Check: `test_cycle_e.py`, `test_ac_001_*`; fails on `main`
  - WP: WP-01

- AC-002 · The result shows long gaps (#150)
  - Scenario: a command log, in a temporary state folder, with three lines:
    - a step ending at `T`;
    - a command of 10 s ending at `T + 3610` (a 60-minute gap);
    - a step of 5 s ending at `T + 3700`.
  - Action: `command_log.timings()`.
  - Expected: `gaps` has one item, with `minutes` 60, and `after`/`before` name the step and the command.
  - Must not: report a gap under 30 minutes; fail on lines without `at` (older logs).
  - Check: `test_cycle_e.py`, `test_ac_002_*`
  - WP: WP-01

- AC-003 · Scanners skip the scratch folder, and install ignores it (#178)
  - Scenario: a temporary repo whose `quality --init` baseline is taken first; then `.agentic-tmp/x.py` is created with a 200-character line (the repo's `.gitignore` does not ignore that folder, since `source_files` follows `--exclude-standard`).
  - Action: `agentic.py quality`, `core.source_files`, and `install` into an empty git repo.
  - Expected: `quality` exits 0 and does not name `.agentic-tmp`; `source_files()` and repo_scan's changed-files listing (`repo_scan.py:214-222`) list no `.agentic-tmp/` path; the target's `.gitignore` holds `.agentic-tmp/` once after two installs.
  - Must not: skip a folder that only starts with the same letters (`.agentic-tmpx/y.py` is listed).
  - Check: `test_cycle_e.py`, `test_ac_003_*`; fails on `main`
  - WP: WP-02

- AC-004 · A lost answer is relaunched, not resumed (#179)
  - Scenario: the engines' texts and implement.md.
  - Action: read `pipeline_parts.LOST`, `gate_timeout_note(["x"])`, `BASELINE_ERROR`, the same in the native dump of the scenario `a gatekeeper timeout at a stage open is not retried`, and implement.md.
  - Expected:
    - `LOST` and the note contain `not a resume` and `no \`start_wave\` if it stopped at prepare, baseline or wave 0`, and so does both engines' detail for that scenario;
    - `BASELINE_ERROR` names `environment`;
    - implement.md says not to resume from `/workflows` after a lost answer.
  - Must not: drop `check \`agentic.py status\`` from either text; tell implement.md to use a `start_wave` for a stop at `prepare`, `baseline` or `wave 0`.
  - Check: `test_cycle_e.py`, `test_ac_004_*`
  - WP: WP-02

- AC-005 · Docs and release 2.24.7
  - Scenario: the repository after the change.
  - Action: read the release files and docs; run `agentic.py quality`.
  - Expected:
    - the plugin version is at least 2.24.7;
    - the key after `"2.24.7"` in `upgrade.NOTES` is `"2.24.6"`, and its note names 177, 178, 179 and 150;
    - `docs/how-it-works.md` names `environment_failures`, `gaps` and `start_wave`, and not `2.24.7`;
    - `docs/how-to/README.md` names `start_wave` and has at most 260 lines;
    - `quality` exits 0.
  - Must not: leave `test_acceptance_v222.py`'s exact pin on the old version.
  - Check: `test_cycle_e.py`, `test_ac_005_*` (the flow's own repo only)
  - WP: WP-03

### Work packages

#### WP-01 · Baseline retry and gaps

- Wave: 1.
- Files: `.claude/bin/verification.py`, `.claude/bin/command_log.py`, `.claude/bin/test_baseline_env.py`.
- Implements C1, C2.
- ACs: AC-001, AC-002.
- Patterns to mirror: `.claude/bin/verification.py:345-360`; `.claude/bin/command_log.py:229-253`.
- Gotchas:
  - `baseline` must stay within 60 lines: the retry is a helper.
  - `timings()` is near 25 lines: the gaps go in `_gaps(lines)`.
  - `test_command_log.py` builds lines without `at`: they must still work.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_baseline_env.py`; `python3 -m unittest discover -s .claude/bin -p test_command_log.py`; `python3 -m unittest discover -s .claude/bin -p test_faster_runs.py`; `python3 -m unittest discover -s .claude/bin -p test_cycle_e.py -k ac_001 -k ac_002`.

#### WP-02 · Scanners and texts

- Wave: 1.
- Files: `.claude/bin/core.py`, `.claude/bin/installer.py`, `.claude/bin/pipeline_parts.py`, `.claude/bin/pipeline.py`, `.claude/workflows/agentic-implement.js`, `.claude/commands/implement.md`.
- Implements C3, plus `SKIP_DIRS` and `INSTALL_GITIGNORE`.
- ACs: AC-003, AC-004.
- Patterns to mirror: `.claude/bin/pipeline_parts.py:41-53`; `.claude/bin/installer.py:229-239`.
- Gotchas:
  - `pipeline.py` has 796 lines (limit 800).
  - `agentic-implement.js` has 1118 lines against 1130, with its 64 long lines at their limit: new JS lines stay within 120 characters.
  - Existing tests check that `LOST` starts with `the gatekeeper returned no usable result`: keep that start.
- Validation: `node .claude/bin/test_workflow.mjs`; `python3 -m unittest discover -s .claude/bin -p test_pipeline.py`; `python3 -m unittest discover -s .claude/bin -p test_install.py`; `python3 -m unittest discover -s .claude/bin -p test_cycle_e.py -k ac_003 -k ac_004`.

#### WP-03 · Docs and release 2.24.7

- Wave: 2.
- Files: `docs/how-it-works.md`, `docs/how-to/README.md`, `.claude-plugin/plugin.json`, `.claude/bin/upgrade.py`, `.claude/flow-budget.json`, `.claude/bin/test_acceptance_v222.py`.
- ACs: AC-005.
- Patterns to mirror: `.claude/bin/upgrade.py:156-164`.
- Gotchas:
  - `NOTES["2.24.7"]` goes directly above `"2.24.6"`.
  - Old versions in acceptance files are written split (`"2.24." + "6"`).
  - The README is at exactly 260 lines: the `start_wave` text replaces words on an existing line, never a new line; it names no version or count.
  - Measure the budget last with `test_lean.code_lines(root)` and `prompt_bytes(root)`, then run `agentic.py flow-history` in the last commit.
- Validation (by hand; no agent runs this plan): `python3 -m unittest discover -s .claude/bin -p "test_*.py"`; `python3 -m unittest discover -s acceptance`; `python3 -m unittest discover -s qa`; `node .claude/bin/test_workflow.mjs`; `python3 .claude/bin/agentic.py quality`.

```json wp-manifest
{
  "maintainer": true,
  "stack": ["python", "typescript"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(node .claude/bin/test_workflow.mjs)", "Bash(python3 .claude/bin/agentic.py quality)"],
  "acceptance": {"files": [".claude/bin/test_cycle_e.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_e.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": ["docs/assets/"], "codemap": null},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [], "files": [".claude/bin/verification.py", ".claude/bin/command_log.py", ".claude/bin/test_baseline_env.py"],
     "acs": ["AC-001", "AC-002"], "mirror": [".claude/bin/verification.py:345-360", ".claude/bin/command_log.py:229-253"]},
    {"id": "WP-02", "wave": 1, "depends_on": [], "files": [".claude/bin/core.py", ".claude/bin/installer.py", ".claude/bin/pipeline_parts.py", ".claude/bin/pipeline.py", ".claude/workflows/agentic-implement.js", ".claude/commands/implement.md"],
     "acs": ["AC-003", "AC-004"], "mirror": [".claude/bin/pipeline_parts.py:41-53", ".claude/bin/installer.py:229-239"]},
    {"id": "WP-03", "wave": 2, "depends_on": ["WP-01", "WP-02"], "files": ["docs/how-it-works.md", "docs/how-to/README.md", ".claude-plugin/plugin.json", ".claude/bin/upgrade.py", ".claude/flow-budget.json", ".claude/bin/test_acceptance_v222.py"],
     "acs": ["AC-005"], "mirror": [".claude/bin/upgrade.py:156-164"]}
  ]
}
```

## 9. Test strategy

- Unit: `test_baseline_env.py` (WP-01).
- Acceptance: `test_cycle_e.py`, written first. AC-001 and AC-003 fail on `main`.
- Executed by hand (`"maintainer": true`). The new tests also run with `.claude/rules` moved away, as in a CI clone.

## 10. Decisions

| Decision | Discarded | Why |
|---|---|---|
| Retry an environmental baseline failure once, then stop (user's choice) | Stop on any baseline failure | Projects with real pre-existing failures must still start; only an environment sign is suspicious |
| Environment signs: exit 124, EBUSY, EACCES, EPERM, "being used by another process", "resource busy" | No test names in the failing lines | A sign is explicit; "no test names" also fits a build that fails for a real reason |
| `.agentic-tmp` in `SKIP_DIRS`, and in `.gitignore` on install (user's choice) | Only the scanners | Agents write reports there since 2.24.3; without the ignore line they show as untracked files |
| Relaunch with `start_wave` after a lost answer (user's choice) | Make a resume rerun the step | Claude Code's workflow cache replays any call that returned; the script cannot mark it failed afterwards |
| Gaps of 30 minutes or more, listed with clock times (the user chose 30 over 15) | 15 minutes; deciding the cause | A wave often goes 15 minutes without a flow step; the result reports, and a person reads it |
| Version 2.24.7 | 2.25.0 | Fixes |

## 11. Risks and open questions

- A gap of 30 minutes or more can be a long agent turn rather than a suspend. The result does not decide which, and the clock times show when each gap happened.
- A phase that timed out is retried with the time left in the Bash call; when none is left it is not retried.
- An environment sign printed by a real test (a test about file locks) would be retried once. If the real failure repeats, the run stops for a person, which is safe.
- `test_lean`'s budget check is red between wave 1 and WP-03, which measures the budget last.
- Rollback: install 2.24.6.

# Architecture: a run stops repeating the whole suite (scoped acceptance, a result cache, timings and guardrails; agentic-flow 2.23.0)
Type: change · Size: large

## 1. Goal

A field project on Windows PowerShell 5.1 (xmm-test-tool, agentic-flow 2.22.4) has an acceptance suite that takes more than seven minutes, and a run of `/implement` executes it many times. Reading `main` at `f2cec76`, the whole acceptance command runs at the close of wave 0, by hand in every implementer (`implementer.md`, step 5), again in the stop gate at every finished report, in every `verify`, and twice in QA (`qa.md`, steps 2 and 5); a fix cycle repeats all of it. Most of those passes run on code that did not change, or run every test when only the tests of this run matter. How long each step takes is not measured: the run result carries no time.

After this change:
1. **Acceptance scoped to the run.** A manifest may give `acceptance.files_command`, the acceptance command with a `{files}` placeholder. The close of wave 0, the stop gate and the agents run only the acceptance files this run created or changed. `verify` still runs the whole command, once per cycle.
2. **A result is reused on the same tree.** A manifest command that already ran on exactly the same repository content is not run again: its result is replayed.
3. **Agents go through `agentic.py`.** `agentic.py acceptance` (the run's tests) and `agentic.py suite` (the whole suite, for QA) are the cached, counted way to run them. The hook refuses the raw whole command from an agent and names the right one.
4. **The run is measured and guarded.** The result gains `timings`: seconds per step and per command, cache hits, and `repeats` (a command executed again on the same tree). A test pins how many whole-suite steps an engine may issue.
5. **A child that outlives its command no longer costs the whole timeout.** `run_command` returns the command's real exit code a few seconds after it ends, ends the leftover processes and says so.

## 2. Scope

### Included

- `command_log.py` (new): the tree key, the result cache, the command log and its summary.
- `verification.run_command`: an argv list as well as a string; the early return when the command ended and a child keeps its output open; `run_phases` and `acceptance_check` through the cache.
- The manifest's `acceptance.files_command`: validation, `at_entity`, the list of the run's acceptance files (`.claude/state/acceptance-files.json`).
- `close-stage acceptance`, the stop gate and the new `agentic.py acceptance` run the scoped command; `agentic.py acceptance --all` and `agentic.py suite` run the whole one.
- The hook: the raw whole acceptance command (and, for QA, the raw `verify.tests` command) is refused for an agent with a zone; a raw run of any manifest command is logged.
- `timings` in the run result of both engines, written by `save-result` (native) and `run-pipeline` (fallback); the log and the cache are emptied by `pipeline-plan`.
- `implementer.md`, `test-author.md`, `qa.md`, `/architect` (the new field) and `/implement` (how `timings` is presented).
- Release 2.23.0.

### Excluded (non-goals)

- Choosing tests by impact inside `verify` (discarded with the user: it depends on each runner, and a wrong selection lets a regression through unseen).
- Changing either engine (`pipeline.py`, `agentic-implement.js`), `pipeline-spec.json` or `conformance.json`: the steps the engines issue are the same.
- Reusing a result across runs: the cache is emptied when a run starts.
- Making the project's own tests faster (in the field project the cause is a module re-imported in every test).
- Turning a repetition into a pending item (user's choice: a notice in the result).

## 3. Stack

Python 3.9+ (standard library only) and the Node.js the CI uses for `test_workflow.mjs`. No new dependency.

- Unit and acceptance: `python3 -m unittest discover -s .claude/bin -p "test_*.py"`
- The workflow: `node .claude/bin/test_workflow.mjs`
- Quality limits: `python3 .claude/bin/agentic.py quality`

## 4. Repository structure

```
.claude/bin/command_log.py               WP-01  new: tree_key, run_logged, log_raw, reset, timings
.claude/bin/verification.py              WP-01  run_command (argv, early return); run_phases through run_logged; acceptance_result, acceptance_argv
.claude/bin/core.py                      WP-01  at_entity: files_command; RUN_FILES, FILES_TOKEN
.claude/bin/installer.py                 WP-01  INSTALL_BIN gains command_log
.claude/bin/test_command_log.py          WP-01  new: unit cases (timings, the cache key, the scoped argv)
.claude/bin/test_agentic.py              by hand: test_save_result expects `timings` in the saved result
.claude/bin/test_brief.py                by hand: the briefs test allows the step log beside the briefs
.claude/bin/manifest_check.py            WP-02  files_command validation
.claude/bin/stage.py                     WP-02  run_files, record_run_files; open-stage, close-stage and gate_check
.claude/bin/guardrail.py                 WP-02  the redirect, the raw log, the gate's message
.claude/bin/agentic.py                   WP-02  acceptance [--all], suite, the step timing in main, timings in save-result, the reset in pipeline-plan
.claude/bin/launch.py                    WP-02  timings in run-pipeline's result; the fallback agents' permission for the new commands
.claude/bin/test_definitions.py          WP-02  the pinned number of commands (line 510): 39
.claude/agents/implementer.md            WP-03
.claude/agents/test-author.md            WP-03
.claude/agents/qa.md                     WP-03
.claude/commands/architect.md            WP-03  the `files_command` field
.claude/commands/implement.md            WP-03  `timings`
docs/how-it-works.md                     WP-04
docs/how-to/onboarding.md                WP-04  the example manifest
docs/how-to/README.md                    WP-04  the command list (line 192): acceptance and suite, within its 260 lines
.claude-plugin/plugin.json               WP-04  2.23.0
.claude/bin/upgrade.py                   WP-04  NOTES["2.23.0"]
.claude/flow-budget.json                 WP-04
.claude/bin/test_acceptance_v222.py      WP-04  its version pin (line 229)
.claude/bin/test_faster_runs.py          AT     the acceptance tests of this design
.claude/quality-baseline.json            by hand (the person executing the plan), only if a stored value must move
.claude/flow-history.json                by hand, last commit of the branch (`agentic.py flow-history`)
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| `run_command(cmd, timeout=900, scan=None)` returns `(code, tail)`; 124 timeout, 126 cannot run, 127 not found; fills `scan` with the last 200 lines on the normal path only | `.claude/bin/verification.py:49-70` | The return shape and the three codes must not change; five callers unpack two values | read |
| `acceptance_check` clears the report, runs the command, writes the ledger; verdict strings | `.claude/bin/verification.py:72-92` | The four verdict strings stay as they are (tests look for `RED`) | read |
| `run_phases`: per phase `clear_report` → `run_command` → `scan_lines`; `_scan` is the parsed failing lines | `.claude/bin/verification.py:259-275` | The three steps become one `run_logged` call; the phase dict keeps its keys and gains `seconds` and `cached` | read |
| `verify` runs the acceptance command a second time through `acceptance_check(..., "green", quiet=True, scan=console)` | `.claude/bin/verification.py:355-392` | Always the whole command | read |
| The file set of a stage snapshot: `git ls-files -co --exclude-standard`, minus `.claude/state/` and the declared reports; `digest()` is `{path: sha1}` | `.claude/bin/stage.py:39-58` | `tree_key` hashes exactly this set, so a report the command writes never changes the key | read |
| `check_stage` computes `changed` and `report[owner]` and returns only a bool | `.claude/bin/stage.py:153-208` | `close_stage` needs the acceptance zone's changed files: recompute them from `snapshot-acceptance.json` and `digest()`, do not change what `check_stage` returns | read |
| `close_stage` calls `check_stage` and then `acceptance_check(manifest, expect, quiet=True)` | `.claude/bin/stage.py:236-280` | The run's files are recorded between the two, for every close of the `acceptance` label (the repair closes it without `--expect`) | read |
| `gate_check`: fails open on 0, 124, 126, 127 and on its own errors; `clear_report`, `run_command(cmd, timeout=GATE_TIMEOUT_S, scan=console)`, `scan_lines`, `own_failure` | `.claude/bin/stage.py:343-369` | Same rules, through `run_logged` with the scoped argv | read |
| The gate's denial message embeds the manifest command: "Run `{cmd}`, fix your files and submit the report again." | `.claude/bin/guardrail.py:284-303` | It names `python3 .claude/bin/agentic.py acceptance` instead | read |
| `guard`: owner from `AGENTIC_WP` or the claims; `bash_rules(owner_id, cmd)` runs for a Bash call of an agent with a zone; no owner means no restriction | `.claude/bin/guardrail.py:316-372` | The redirect is one more rule in `bash_rules`; the main thread is never refused | read |
| `FORBIDDEN_BASH` and `InOrder` | `.claude/bin/guardrail.py:44-72` | A blocked command calls `block(f"{owner_id}: command blocked, {why}: {cmd}")` | read |
| `at_entity` copies only `files`, `allow_bash`, `command` | `.claude/bin/core.py:248-251` | Add `files_command` here or nothing downstream sees it (WP-01) | read |
| The `acceptance` section's only validation | `.claude/bin/manifest_check.py:174-178` | New errors are appended in the same function, same style | read |
| `cmd_acceptance` accepts only `--expect` with `red` or `green` | `.claude/bin/agentic.py:405-408` | It gains the no-argument form and `--all` | read |
| `cmd_save_result` reads the workflow's JSON, adds `usage`, writes `runs/workflow-result.json` | `.claude/bin/agentic.py:251-297` | `timings` is added the same way `usage` is, always overwriting | read |
| `main` dispatches `COMMANDS[argv[1]]` and exits with its int | `.claude/bin/agentic.py:454-464` | The step timing wraps this call in `try/finally` | read |
| `cmd_pipeline_plan` is the first write step of every run (the engines issue `hooks-check`, `pipeline-plan`, `briefs`) | `.claude/bin/agentic.py:202-207` | It empties the log and the cache | read |
| `run-pipeline` adds `usage` to the result and writes it | `.claude/bin/launch.py:645-651` | `timings` is added on the next line | read |
| `sync_permissions` writes `Bash(python3 .claude/bin/agentic.py:*)` | `.claude/bin/installer.py:117-126` | `files_command` needs no permission of its own: only `agentic.py` runs it | read |
| `compat.kill_tree(pid)`: `taskkill /T /F /PID` on Windows, `os.killpg(pid, SIGTERM)` elsewhere; `compat.end` finishes with an unbounded `communicate()` | `.claude/bin/compat.py:60-86` | Once the command has exited, Windows can no longer reach its children through its PID: the early return ends them on POSIX only (C1). `compat.py` is not changed: the `SIGKILL` after the grace is done in `verification.py` | read |
| The fallback launches each agent with `--allowedTools` from `pipeline_tools` plus `Bash(python3 .claude/bin/agentic.py claim:*)`; an implementer also gets the raw acceptance command | `.claude/bin/launch.py:229-234` | The new commands are added to that list (C8); the raw rule stays, because a subset of the command is still allowed | read |
| `open_ended_command(cmd)` looks for `*` in or right after an open-ended program | `.claude/bin/manifest_check.py:99-112` | `files_command` is checked with `{files}` replaced by `*` (C7) | read |
| `locked_json(path, fn)` is the cross-process JSON store of the state folder | `.claude/bin/core.py:368-371` | The run's file list uses it; the log is appended under `compat.locked` | read |
| `implementer.md` step 5 tells the agent to run the manifest's `command`; "The gate" paragraph says the hook runs the manifest's acceptance command | `.claude/agents/implementer.md:51-64` | Both name `agentic.py acceptance` | read |
| `test-author.md` rule 5 and process step 3 say "Run the acceptance command" | `.claude/agents/test-author.md:23-32` | Both name `agentic.py acceptance` | read |
| `qa.md`: step 2 "**Baseline.** Run the full suite"; step 5 and "Re-check" say "the full suite" | `.claude/agents/qa.md:27-43` | Step 2 reads the result the flow already has; the suite runs through `agentic.py suite` | read |
| The engines' fakes and the compared keys; `gates` is the list of commands issued | `.claude/bin/test_pipeline.py:204-231` | AC-009 counts steps in `gates`; no scenario changes | inferred |
| An existing test that runs the same command twice on an unchanged temporary repo and expects two executions would now get a replayed result; none is known (the baseline and verify tests rewrite a tracked script between runs) | `.claude/bin/test_agentic.py:493-700` | Run the whole suite after WP-01; a test that needs two executions changes a tracked file or sets `AGENTIC_NO_CACHE=1` | inferred |
| Every module `install` ships is named in `INSTALL_BIN`, and a test requires every non-test module of `.claude/bin` to be there | `.claude/bin/installer.py:19-22` | Add `command_log`, or installed projects import a module they do not have | read |
| A test pins that `agentic.py`'s `Subcommands:` docstring lists exactly `COMMANDS`, and that there are 38 | `.claude/bin/test_definitions.py:506-510` | `suite` makes 39; the docstring gains `suite` and the new forms of `acceptance` (`.claude/bin/agentic.py:31-33`) | read |
| The how-to lists the commands a person types; two tests cap the file at 260 lines | `docs/how-to/README.md:190-193` | One line changes, none is added | read |
| The size budget is two-sided (5 %) and needs a `why` | `.claude/bin/test_lean.py:56-73` | Raise `code_lines` and `prompt_bytes` to the measured values in WP-04 | inferred |
| The exact version pin | `.claude/bin/test_acceptance_v222.py:229` | `"2.23.0"` | inferred |

What must not change: the engines and their conformance; the JSON `verify` and `baseline` print (new keys only); `acceptance --expect red|green`; the gate's fail-open rules; a manifest without `files_command` behaves as today except for the cache and the log.

## 5. Data model

```
manifest.acceptance.files_command   str, optional. The acceptance command with one token that is exactly "{files}".
                                    e.g. "python3 -m pytest {files} -q"
                                         "powershell -NoProfile -NonInteractive -File build/Invoke-Tests.ps1 {files}"

.claude/state/acceptance-files.json {"plan": "<sha256 of architecture.md's bytes>", "files": ["acceptance/test_x.py", ...]}
.claude/state/commands.jsonl        one JSON object per line:
    a command:  {"command": "<display string>", "tree": "<key>" | null, "seconds": 12.3, "exit": 0, "cached": false, "by": "verify"}
    a raw run:  {"command": "<display string of the command head>", "tree": "<key>" | null, "seconds": null, "exit": null, "cached": false, "by": "raw:WP-01"}
    a step:     {"step": "verify", "seconds": 40.2}
.claude/state/cache/<sha256>.json   {"code": 1, "tail": [...], "lines": [...], "scan": [...], "report": "read" | "unread" | null}

run result, both engines:
"timings": {"seconds": 123.4,                                   # the sum of the steps
            "steps":    [{"step": "verify", "runs": 2, "seconds": 80.1}, ...],             # by seconds, descending
            "commands": [{"command": "...", "runs": 3, "cached": 2, "seconds": 61.0, "repeats": 0}, ...]}
```

`by` is one of `baseline`, `verify`, `acceptance` (`close-stage --expect`, `acceptance --expect`), `gate:<WP>`, `agent` (`agentic.py acceptance` or `suite` run by an agent or a person), `raw:<owner>`. `runs` counts executions (raw ones included), `cached` counts replays, `repeats` is, summed over the trees that are not null, the executions beyond the first on one tree.

Constants: in `core.py`, `RUN_FILES = STATE / "acceptance-files.json"` and `FILES_TOKEN = "{files}"`; in `command_log.py`, `COMMAND_LOG = STATE / "commands.jsonl"`, `CACHE_DIR = STATE / "cache"` and `CACHE_MAX_ENTRIES = 40`; in `verification.py`, `ORPHAN_GRACE_S = 5`.

A cache entry's file name is the sha256 of the JSON of `[key, argv, tree]`, so two phases with the same command do not share a parsed report.

## 6. Contracts between modules

### C1 · `verification.run_command(cmd, timeout=900, scan=None) -> (code, tail)` (WP-01)

- `cmd` is a string (split with `compat.split`, as today) or a list of arguments used as it is. Both go through `compat.resolve`.
- Codes 124, 126 and 127 and their messages are unchanged. The timeout message stays `the command exceeded N minute(s)`.
- New: when the command's own process has ended and its output is still open `ORPHAN_GRACE_S` seconds later, the function stops waiting and returns the command's real exit code. `tail` is the last lines read so far, at most 8, plus one last line; `scan` receives the lines read so far.
  - Outside Windows it ends the process group (`compat.kill_tree`, then `os.killpg(pid, SIGKILL)` if the output is still open after another `ORPHAN_GRACE_S`), and the last line is exactly `the command ended, but a process it started kept its output open; it was ended`.
  - On Windows the leftover process cannot be reached through the ended command's PID: nothing is ended, and the last line is exactly `the command ended, but a process it started kept its output open; it may still be running`.
- It never waits longer than `timeout` plus the grace periods, on any path.
- After a call, `verification.last_seconds` (module attribute, float) holds the seconds the last call took.

```python
def acceptance_argv(manifest, files)      # -> list of str, or None
def acceptance_result(manifest, expect, argv=None, by="acceptance")   # -> dict
def acceptance_check(manifest, expect, quiet=False, scan=None)        # -> (ok, verdict), as today
```
- `acceptance_argv` returns `compat.split(files_command)` with the `{files}` token replaced by `files`, or `None` when the manifest has no `files_command` or `files` is empty. Paths are repo-relative with forward slashes. The substitution is on the token list, never on the string.
- `acceptance_result` runs `argv` (the whole `command` when `None`) through `run_logged(manifest, "acceptance", ..., by)`, decides `ok` and `verdict` with today's rules and strings, writes today's ledger line, and returns the `run_logged` dict plus `ok`, `verdict` and `display` (the command as run).
- `acceptance_check` keeps its signature and what it prints; it calls `acceptance_result` with the whole command and, when `scan` is a list, extends it with the result's `lines`.
- `verify` calls `acceptance_result(manifest, "green", by="verify")` and takes the phase's `_scan` and `report` from that dict; it no longer calls `scan_lines` for the acceptance phase, so a replayed result never reads a report file another run wrote.

### C2 · `command_log` (WP-01)

```python
def tree_key()   # -> str, or None
```
sha256 over the sorted `path` and content hash of the files `stage.digest()` returns (`.claude/bin/stage.py:52-58`). `None` when the repository cannot be listed (no git): then nothing is cached.

```python
def run_logged(manifest, key, cmd, by, timeout=900)   # -> dict
```
`key` is the report key (`"acceptance"` or a verify phase); `cmd` a string or an argv list. Returns `{"code", "tail", "lines", "scan", "report", "seconds", "cached"}`: `lines` is the last 200 console lines, `scan` and `report` are what `scan_lines(manifest, key, lines)` returned.
- A hit (same argv, same `tree_key()`, entry present) returns the stored result with `cached: True` and `seconds: 0.0`. It runs nothing and does not touch the report file.
- A miss does `clear_report`, `run_command`, `scan_lines`. The result is stored only if the code is not 124, 126 or 127, the tree key is not `None`, and the tree key is the same after the command as before it.
- Every call appends one command line to the log. With `AGENTIC_NO_CACHE=1` in the environment nothing is read from or written to the cache; the log is still written.
- Storing keeps at most `CACHE_MAX_ENTRIES` files, deleting the oldest.
- It never raises for a cache or log file it cannot read or write: the command runs and its result is returned.

```python
def log_raw(argv, owner)     # one raw line, with the tree key; argv is the split command head
def log_step(step, seconds)
def reset()                  # empties the log and the cache
def timings()                # -> the "timings" object of section 5; empty lists and 0.0 without a log
def display(argv)            # -> str: shlex.join(argv), the string logged and shown
```
Every log line's `command` is `display(argv)` of the arguments as split by `compat.split`, for a logged run and for a raw one alike, and `timings` groups by that string: a raw run of a manifest command lands on the same entry as the flow's own runs of it.

`command_log` imports `stage` and `verification` inside its functions, never at module level: both import it.

### C3 · The run's acceptance files (WP-02)

```python
# stage.py
def record_run_files(manifest)   # -> list of str
def run_files(manifest)          # -> list of str
```
- `open_stage` for the label `acceptance` writes `RUN_FILES` with the hash of `architecture.md`: it keeps the stored `files` when the stored `plan` is that hash, and starts from `[]` otherwise.
- `run_files` returns `[]` when `RUN_FILES` is missing, unreadable or of another plan. Otherwise it returns, sorted, the stored files plus the files inside the acceptance zone that differ between `snapshot-acceptance.json` and `digest()`, keeping only files that exist. So it is right both while the test-author is still writing (the stage is open) and after the close.
- `record_run_files` is called by `close_stage` for the label `acceptance`, after `check_stage`, with or without `--expect`: it stores what `run_files` returns and returns it.

### C4 · Who runs what (WP-02)

| Caller | Command | `by` |
|---|---|---|
| `close-stage acceptance ... --expect red` | scoped to `record_run_files`' result, through `acceptance_result(manifest, "red", argv)`; the whole command when `acceptance_argv` is `None` | `acceptance` |
| `gate_check` | scoped to `run_files`; whole when `None` | `gate:<WP>` |
| `agentic.py acceptance` | scoped to `run_files`; whole when `None` | `agent` |
| `agentic.py acceptance --all` | whole | `agent` |
| `agentic.py suite` | `verify.tests` (if the manifest has it), then the whole acceptance command | `agent` |
| `acceptance --expect green`, `verify`, `baseline` | whole | `acceptance`, `verify`, `baseline` |

`gate_check`, `agentic.py acceptance` and `suite` call `command_log.run_logged` directly: they write no ledger line.

- `agentic.py acceptance [--all]` prints `$ <display>  ->  exit N` followed by ` (reused)` on a hit or ` (S s)` otherwise; then the failing lines (`scan`, at most `GATE_MAX_LINES`) or, when there are none, `tail`. When scoped it ends with `Scope: N acceptance file(s) of this run; the whole suite runs at verification.` It exits with the command's code. It writes no ledger line.
- `agentic.py suite` prints the same block per command and exits 0 only if every command did. A manifest without `verify.tests` runs only the acceptance command.
- With no `acceptance` section, `acceptance` (either form) and `suite` (when there is no `verify.tests` either) end with `die("The manifest has no 'acceptance' section.")`, as `acceptance --expect` does today.
- `close-stage` prints the verdict line as today; when scoped the line ends with ` (N acceptance file(s) of this run)`.

### C5 · The hook's redirect (WP-02)

In `bash_rules`, for an agent with a zone. Let `head` be the command line up to its first shell operator, `re.split(r"\s*(?:\d?[<>]|[|;&])", command, 1)[0]`. A command *is the whole* command `W` when `compat.split(head) == compat.split(W)`; a `head` that cannot be split is not judged. A manifest command that itself holds one of those characters is therefore never matched: the rule fails open.

- Owner `AT` or a work package, and the command is the whole acceptance command, or is `agentic.py acceptance --all`: refused with `{owner}: command blocked, run the acceptance tests of this run with \`python3 .claude/bin/agentic.py acceptance\` (it reuses a result on unchanged code; the whole suite runs at verification): {cmd}`.
- Owner `QA`, and the command is the whole acceptance command or the whole `verify.tests` command: refused with `{owner}: command blocked, run the whole suite with \`python3 .claude/bin/agentic.py suite\` (it reuses a result on unchanged code): {cmd}`.
- Any other owner, and any command that is the whole of a manifest command (acceptance or a verify phase) and was not refused: let through, and `log_raw(compat.split(head), owner)`.
- A subset (`<the command> -k name`, one test file) is never refused and never logged.
- The rule fails open: an error while reading the manifest or the log lets the command through.

### C6 · `timings` in the result (WP-02)

- `main` in `agentic.py` measures the steps the engines issue (`launch.SEQ_COMMANDS`) and `suite`, and calls `log_step(name, seconds)` in a `finally`, never raising. Other commands (`validate`, `status`, `doctor`, the hook) are not logged, so the log does not grow outside a run.
- `pipeline-plan` calls `command_log.reset()` before anything else it does.
- `save-result` and `run-pipeline` set `result["timings"] = command_log.timings()`.

### C7 · `files_command` validation (WP-02)

In `manifest_check`, errors, with these exact texts:
- not a non-blank string: `acceptance: 'files_command' must be the acceptance command with {files} where the test files go.`
- no token, or more than one, equal to `{files}` (a token that only contains it, such as `--path={files}`, does not count): `acceptance: 'files_command' needs {files} exactly once, as an argument of its own.`
- `{files}` is the first token: `acceptance: 'files_command' cannot start with {files}.`
- The checks run in this order and the first that fails is the only one reported. They live in a helper of their own, so `package_errors` stays within the function limit.
- `open_ended_command(files_command.replace("{files}", "*"))` is true: `acceptance: 'files_command' is too broad: the program and its script must be fixed before {files} (e.g. python3 -m pytest {files}).`

### C8 · The fallback's agents may run the new commands (WP-02)

In `launch.py`, beside the `claim` rule every agent gets (`.claude/bin/launch.py:229-234`): `Bash(python3 .claude/bin/agentic.py acceptance)`, `Bash(python3 .claude/bin/agentic.py acceptance:*)` and `Bash(python3 .claude/bin/agentic.py suite)`. The list is built by a function, `flow_tools()`, that returns those three and the `claim` rule, so a test can read it.

## 7. Conventions

- Mirror the module the code lives in: plain functions, a one-line docstring that states the rule, constants in capitals with a trailing comment that says why.
- A guardrail that cannot decide lets the call through (the gate and the hook fail open), and says so on stderr with the `[agentic guard]` prefix where the surrounding code does.
- No new dependency. No shell: every command is an argv list.
- CI runs Python 3.9: no `X | None` in an annotation. The signatures of section 6 give the return type in a comment; in code, follow the module (`verification.py` and `stage.py` annotate nothing, `compat.py` uses plain `list[str]`).
- Messages are in English, without internal paths beyond the repo-relative ones already printed.
- Functions stay within 60 lines and files within 800 (`agentic.py quality`); a line within 120 characters.
- Commits: `feat(flow): ...` for the code, `docs: ...` for the archive; the release commit regenerates `flow-history.json` last.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · A command is not run twice on the same tree
  - Scenario: a temporary git repo whose command appends a line to `.claude/state/count.txt` and exits 1 printing `FAILED test_a`.
  - Action: `run_logged(manifest, "tests", cmd, "verify")` twice; then a tracked file is changed and it is called a third time.
  - Expected: the count is 1 after the second call and 2 after the third; the second result has `cached: True`, `seconds: 0.0` and the same `code`, `tail` and `scan` as the first; the log has three command lines, the second with `"cached": true`.
  - Must not: store a result with code 124, 126 or 127; store a result when a tracked file changed while the command ran; read the cache with `AGENTIC_NO_CACHE=1`.
  - Check: `test_faster_runs.py`, `test_ac_001_*`
  - WP: WP-01

- AC-002 · A child that keeps the output open does not cost the timeout
  - Scenario: a script that starts a child sleeping 60 s with the inherited output, prints `done` and exits 3.
  - Action: `run_command(script, timeout=60)`.
  - Expected: it returns in less than 20 s with code 3; the last line of `tail` is `the command ended, but a process it started kept its output open; it was ended`; `done` is among the lines given to `scan`; the child is no longer running (a marker it would write after 8 s is never written).
  - Must not: return 124; change the result of a command that simply exceeds the timeout, which is still `(124, ["the command exceeded 1 minute(s)"])` and still ends its whole tree.
  - Check: `test_faster_runs.py`, `test_ac_002_*` (skipped on Windows, where the test cannot build the scenario portably)
  - WP: WP-01

- AC-003 · `files_command` is validated
  - Scenario: manifests whose `acceptance` adds `files_command`.
  - Action: `agentic.py validate`.
  - Expected: `"PY acc.py {files} -q"` is valid; a number, `"PY acc.py"`, `"PY acc.py {files} {files}"`, `"PY acc.py --path={files}"`, `"{files} acc.py"` and `"python3 {files}"` are each rejected with the text C7 gives for its case.
  - Must not: reject a manifest without the field.
  - Check: `test_faster_runs.py`, `test_ac_003_*`
  - WP: WP-02

- AC-004 · The close of wave 0 runs only the run's acceptance files
  - Scenario: a temporary repo with `acceptance/test_old.py` committed to the snapshot, `files_command` `"PY acc.py {files}"` where `acc.py` writes its arguments to `.claude/state/argv.txt` and exits 1.
  - Action: `open-stage acceptance`; as `AT`, write `acceptance/test_new.py`, create and delete `acceptance/test_gone.py`; run `agentic.py acceptance`; then `close-stage acceptance AT=done --expect red`.
  - Expected: the test-author's `agentic.py acceptance`, before the close, already runs only `acceptance/test_new.py`, and the close replays it (one execution in all); `argv.txt` holds exactly `acceptance/test_new.py`; the close's output has `RED` and `(1 acceptance file(s) of this run)`; `acceptance-files.json` lists that file with the hash of `architecture.md`. With the same repo and no `files_command`, the whole `command` runs and the output has no such suffix.
  - Must not: pass `test_old.py` or `test_gone.py`; lose the list when the stage is reopened and closed again without `--expect` (the repair): a second new file is added to it.
  - Check: `test_faster_runs.py`, `test_ac_004_*`
  - WP: WP-02

- AC-005 · The stop gate runs the run's files, and the whole command for another plan
  - Scenario: the repo of AC-004 after its close, `acc.py` printing a failure line that names a file of `WP-01`.
  - Action: a finished report of `WP-01` through `agentic.py hook`; then `architecture.md` gains a line and the report is sent again.
  - Expected: the first call is refused, `argv.txt` holds only `acceptance/test_new.py`, and the message says ``Run `python3 .claude/bin/agentic.py acceptance` ``; the second call runs the whole `command`.
  - Must not: run anything when the same report is sent twice on an unchanged tree (the count of executions does not grow; the denial is replayed).
  - Check: `test_faster_runs.py`, `test_ac_005_*`
  - WP: WP-02

- AC-006 · Agents run acceptance and the suite through `agentic.py`
  - Scenario: the repo of AC-004 after its close, with `verify.tests` set to a counting command that passes.
  - Action: `agentic.py acceptance` twice; `agentic.py acceptance --all`; `agentic.py verify`; `agentic.py suite`.
  - Expected: the first prints `exit 1`, the failing line and the `Scope: 1 acceptance file(s)` line, and exits 1; the second prints `(reused)` and executes nothing; `--all` runs the whole command; after `verify`, `suite` executes nothing (both counts unchanged) and prints `(reused)` twice.
  - Must not: write a ledger line from `acceptance` without `--expect`; change `acceptance --expect red|green`.
  - Check: `test_faster_runs.py`, `test_ac_006_*`
  - WP: WP-02

- AC-007 · The hook sends an agent to the right command
  - Scenario: a manifest with acceptance command `A` and `verify.tests` `T`; Bash calls through `agentic.py hook` as `WP-01`, `AT`, `QA` and with no owner.
  - Action and expected:
    - `A` and `A 2>&1 | tail -5` as `WP-01` and as `AT`: refused, naming `python3 .claude/bin/agentic.py acceptance`.
    - `python3 .claude/bin/agentic.py acceptance --all` as `WP-01`: refused the same way.
    - `A` and `T` as `QA`: refused, naming `python3 .claude/bin/agentic.py suite`.
    - `T` as `WP-01`: allowed, and the log gains a line with `"by": "raw:WP-01"`.
    - `A -k one` as `WP-01`: allowed, nothing logged.
    - `A` with no owner: allowed.
  - Must not: refuse or log when the manifest cannot be read; refuse `python3 .claude/bin/agentic.py acceptance` or `suite`.
  - Check: `test_faster_runs.py`, `test_ac_007_*`
  - WP: WP-02

- AC-008 · The result says where the time went
  - Scenario: a temporary repo; `pipeline-plan`, `baseline`, `verify`, `verify` again on the same tree, then `command_log.log_raw(<the tests command>, "QA")` called directly on that tree.
  - Action: `save-result` with `{"result": "OK"}` on stdin; separately, a fallback `run-pipeline` with the suite's fake agents.
  - Expected: both saved results have `timings` with `seconds`, `steps` and `commands`; in the first, the `verify` step has `runs: 2`, the tests command has `cached` of at least 1 and `repeats: 1` (the raw run), and every `seconds` is a number that is not negative.
  - Must not: carry lines from before `pipeline-plan`; fail `save-result` or the run when the log is missing or unreadable (`timings` is then the empty shape).
  - Check: `test_faster_runs.py`, `test_ac_008_*`
  - WP: WP-02

- AC-009 · The engines' whole-suite steps are pinned
  - Scenario: every scenario of `conformance.json`, in the fallback engine and (with Node) in the native one's `--dump`.
  - Action: count, in the commands each run issued (each entry of `gates` without a leading `seq `, split on ` + `), the steps that are exactly `verify`, exactly `baseline`, and those containing `--expect`.
  - Expected: `verify` steps are at most `1 + fix_cycles`; `baseline` steps at most 1; `--expect` steps at most 2. These are today's values, measured on `main` at `f2cec76` over its 98 scenarios in the fallback engine: the test is a ratchet, green before the change, and fails when a later change adds a whole-suite step.
  - Must not: be met by leaving scenarios out: the test fails if it counted fewer than 90 scenarios.
  - Check: `test_faster_runs.py`, `test_ac_009_*`
  - WP: WP-02

- AC-010 · The agents are told
  - Scenario: the installed agent and command files.
  - Action: read them.
  - Expected: `implementer.md` and `test-author.md` each name `python3 .claude/bin/agentic.py acceptance`; `implementer.md` has no line containing ``run its `command` ``, and `test-author.md` none containing `Run the acceptance command` or `` `acceptance.command` ``; `qa.md` names `python3 .claude/bin/agentic.py suite` in its process and in "Re-check", and has no line with both `Baseline` and `Run the full suite`; `architect.md` has a line with `files_command` and `{files}`; `implement.md` has exactly one line with `` `timings` ``, and it mentions `repeats`.
  - Must not: remove the phrases other tests pin (4b of the plan lists none in these lines; `# Statuses`, `the rules at the end of your brief`, `red_tests`, `source text` stay).
  - Check: `test_faster_runs.py`, `test_ac_010_*`
  - WP: WP-03

- AC-011 · The fallback's agents may run the new commands
  - Scenario: the fallback launcher.
  - Action: `launch.flow_tools()`.
  - Expected: it returns the four rules of C8, the `claim` rule included.
  - Must not: drop the raw acceptance rules `pipeline_tools` gives an implementer.
  - Check: `test_faster_runs.py`, `test_ac_011_*`
  - WP: WP-02

- AC-012 · Release 2.23.0
  - Scenario: the repository after the change.
  - Action: read the release files; run `agentic.py quality`.
  - Expected: the plugin version is at least 2.23.0; in `upgrade.NOTES` the key after `"2.23.0"` is `"2.22.4"`, and its text names `files_command`; `docs/how-it-works.md` names `files_command`, `timings` and `agentic.py suite`, and does not contain `2.23.0`; `quality` exits 0.
  - Must not: leave the exact pin of `test_acceptance_v222.py` on the old version.
  - Check: `test_faster_runs.py`, `test_ac_012_*` (the flow's own repo only)
  - WP: WP-04

### Work packages

#### WP-01 · The command log, the result cache and the early return

- Wave: 1.
- Files: `.claude/bin/command_log.py`, `.claude/bin/verification.py`, `.claude/bin/core.py`, `.claude/bin/installer.py`, `.claude/bin/test_command_log.py`.
- Implements C1 and C2, and `at_entity`'s `files_command`. Consumes `stage.digest` by implementation (existing code).
- ACs: AC-001, AC-002.
- Patterns to mirror: `.claude/bin/verification.py:49-70` (the shape and the error codes of `run_command`); `.claude/bin/verification.py:259-275` (the phase loop that becomes one call); `.claude/bin/stage.py:39-58` (the file set of the key).
- Gotchas: `stage.py` imports `verification`, so `command_log` must import `stage` inside `tree_key`, not at module level; with reader threads on the pipes, never call `proc.communicate()`; on Windows the group is ended with `compat.kill_tree` only; `run_phases` must keep `_scan`, `tail`, `exit`, `passed`, `command` and `report` exactly as today, since `baseline` and `verify` read them; the `quality` phase does not go through `run_command`.
- Imports: `import compat`, `from core import STATE, FILES_TOKEN, at_entity`, `from reports import clear_report`.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_command_log.py`; `python3 -m unittest discover -s .claude/bin -p test_faster_runs.py -k ac_001 -k ac_002`; `python3 .claude/bin/agentic.py quality`. The whole suite (`-p "test_*.py"`) is run too: only the later criteria of `test_faster_runs.py` and `test_lean`'s budget may be red until WP-04.

#### WP-02 · Scoped acceptance, the agents' commands, the redirect and the timings

- Wave: 2 (it runs WP-01's code).
- Files: `.claude/bin/manifest_check.py`, `.claude/bin/stage.py`, `.claude/bin/guardrail.py`, `.claude/bin/agentic.py`, `.claude/bin/launch.py`, `.claude/bin/test_definitions.py`.
- Implements C3 to C8. Consumes C1 and C2 by implementation.
- ACs: AC-003 to AC-009, AC-011.
- Patterns to mirror: `.claude/bin/stage.py:343-369` (the gate's fail-open structure); `.claude/bin/guardrail.py:316-320` (a Bash rule and its `block` text); `.claude/bin/agentic.py:251-297` (how `save-result` adds `usage`); `.claude/bin/manifest_check.py:174-178` (an `acceptance` error).
- Gotchas: `close-stage acceptance` without `--expect` (the repair) must record the files too; the hook runs in its own process, so everything it needs is in `.claude/state`; `own_failure` and the denial counter work on `scan` exactly as before, also on a replayed result; `agentic.py` has 468 lines and `stage.py` 389, both far from the 800 limit, but each new function stays under 60 lines; `main` must log the step even when the handler calls `sys.exit`; `agentic.py`'s `Subcommands:` docstring lists `suite` and `acceptance [--all | --expect red|green]`, and `test_definitions.py:510` becomes 39.
- Imports: `import command_log`, `from verification import acceptance_argv, acceptance_result`, `from core import RUN_FILES, FILES_TOKEN, GATE_MAX_LINES`.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_faster_runs.py` with only `ac_010` and `ac_012` allowed red; `node .claude/bin/test_workflow.mjs` (the engines must be untouched and green); `python3 .claude/bin/agentic.py quality`.

#### WP-03 · The agents' and the commands' text

- Wave: 1.
- Files: `.claude/agents/implementer.md`, `.claude/agents/test-author.md`, `.claude/agents/qa.md`, `.claude/commands/architect.md`, `.claude/commands/implement.md`.
- Consumes C4 by signature (the two command lines and what they print).
- ACs: AC-010.
- Patterns to mirror: `.claude/agents/qa.md:27-43`; `.claude/agents/implementer.md:51-64`; `.claude/commands/implement.md:60` (the `usage` bullet, beside which `timings` goes).
- Text to convey: the implementer and the test-author run `python3 .claude/bin/agentic.py acceptance`, which runs the acceptance tests this run wrote and reuses a result on unchanged code; the whole suite is the flow's job at verification, and the hook refuses the raw whole command. QA's step 2 becomes: the flow has just run the whole suite on this code; `python3 .claude/bin/agentic.py suite` gives that result without running it again; QA runs it once more at the end, after its own tests. `/architect` documents `files_command` after the `acceptance` bullet: optional, the same command with `{files}` as an argument of its own, used for the run's own test files, recommended when the suite takes minutes. `/implement` presents `timings`: the total, the three slowest steps, each command with runs, reused and seconds, and any command with `repeats` above 0 as a notice.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_faster_runs.py -k ac_010`; then the whole suite, `python3 -m unittest discover -s .claude/bin -p "test_*.py"`, because other tests pin phrases of the same paragraphs (`test_definitions.py`, `test_qa_recheck.py`, `test_runner_reports.py`, `test_acceptance_v222.py`): only criteria of other packages in `test_faster_runs.py` and `test_lean`'s budget may be red.

#### WP-04 · Documentation and release 2.23.0

- Wave: 3.
- Files: `docs/how-it-works.md`, `docs/how-to/onboarding.md`, `docs/how-to/README.md`, `.claude-plugin/plugin.json`, `.claude/bin/upgrade.py`, `.claude/flow-budget.json`, `.claude/bin/test_acceptance_v222.py`.
- ACs: AC-012.
- Patterns to mirror: `.claude/bin/upgrade.py:156-162` (a NOTES entry); `docs/how-it-works.md:155-159` (how a mechanism is described).
- Gotchas: the note goes directly above `"2.22.4"`; `how-it-works.md` never names a version; the budget is measured after every other file is final (`test_lean.code_lines`, `test_lean.prompt_bytes`) and its `why` says what was added; `flow-history.json` is regenerated last, on a full clone.
- Validation: `python3 -m unittest discover -s .claude/bin -p "test_*.py"`, all green; `node .claude/bin/test_workflow.mjs`; `python3 .claude/bin/agentic.py quality`.

```json wp-manifest
{
  "maintainer": true,
  "stack": ["python", "typescript"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(node .claude/bin/test_workflow.mjs)", "Bash(python3 .claude/bin/agentic.py quality)"],
  "acceptance": {"files": [".claude/bin/test_faster_runs.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_faster_runs.py"},
  "verify": {"build": "python3 -m unittest discover -s bench -p \"test_*.py\"", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s bench/acceptance", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": ["docs/assets/"], "codemap": null},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [], "files": [".claude/bin/command_log.py", ".claude/bin/verification.py", ".claude/bin/core.py", ".claude/bin/installer.py", ".claude/bin/test_command_log.py"],
     "acs": ["AC-001", "AC-002"], "mirror": [".claude/bin/verification.py:49-70", ".claude/bin/verification.py:259-275", ".claude/bin/stage.py:39-58"]},
    {"id": "WP-02", "wave": 2, "depends_on": ["WP-01"], "files": [".claude/bin/manifest_check.py", ".claude/bin/stage.py", ".claude/bin/guardrail.py", ".claude/bin/agentic.py", ".claude/bin/launch.py", ".claude/bin/test_definitions.py"],
     "acs": ["AC-003", "AC-004", "AC-005", "AC-006", "AC-007", "AC-008", "AC-009", "AC-011"], "mirror": [".claude/bin/stage.py:343-369", ".claude/bin/guardrail.py:316-320", ".claude/bin/agentic.py:251-297", ".claude/bin/manifest_check.py:174-178"]},
    {"id": "WP-03", "wave": 1, "depends_on": [], "files": [".claude/agents/implementer.md", ".claude/agents/test-author.md", ".claude/agents/qa.md", ".claude/commands/architect.md", ".claude/commands/implement.md"],
     "acs": ["AC-010"], "mirror": [".claude/agents/qa.md:27-43", ".claude/agents/implementer.md:51-64", ".claude/commands/implement.md:60"]},
    {"id": "WP-04", "wave": 3, "depends_on": ["WP-01", "WP-02", "WP-03"], "files": ["docs/how-it-works.md", "docs/how-to/onboarding.md", "docs/how-to/README.md", ".claude-plugin/plugin.json", ".claude/bin/upgrade.py", ".claude/flow-budget.json", ".claude/bin/test_acceptance_v222.py"],
     "acs": ["AC-012"], "mirror": [".claude/bin/upgrade.py:156-162", "docs/how-it-works.md:155-159"]}
  ]
}
```

## 9. Test strategy

- Unit: `test_command_log.py` (WP-01), with `unittest`, for what needs no repository. Everything that needs one (the cache, the scoped close, the gate, the hook) is exercised by the acceptance tests, in temporary git repos built with `test_agentic.Repo` and commands written as small Python scripts; counters and argument records live in `.claude/state/` so they never change the tree key.
- Acceptance: `test_faster_runs.py`, one or more tests per criterion, written before the code.
- The engines: `node .claude/bin/test_workflow.mjs` and `test_pipeline.ConformanceTests` must pass unchanged.
- Executed by hand (`"maintainer": true`): the person executing the plan writes the acceptance tests first, sees them red, then the packages in wave order.

## 10. Decisions

| Decision | Discarded | Why |
|---|---|---|
| The key of a result is the content of the files a stage snapshot already hashes | `git write-tree` (`git_tree`) | `git_tree` includes the declared reports and writes objects; the snapshot's set already excludes the state folder and the reports |
| The cache lives for one run (`pipeline-plan` empties it) | Keeping it across runs | After the last `verify` QA and the doc-updater change the tree, so a later run would almost never hit; one run bounds how long a result of a changed environment can survive |
| The scoped list is stored at the close of the acceptance stage, tagged with the plan's hash | Deriving it from `git status`; resetting it at a fixed step | A stored list survives the repair and a resumed run; the plan's hash drops it when another design starts, with no reset step to forget |
| The stop gate runs the run's files (user's choice) | The whole suite with the cache | With packages in parallel the tree rarely repeats; a package that breaks an old acceptance test is caught at `verify` |
| Agents run `agentic.py acceptance` / `suite`, and the hook refuses the raw whole command (user's choice) | Instructions only | The only level that does not depend on the agent obeying its prompt |
| QA gets the flow's result through `agentic.py suite`, a cache hit after `verify` | Rendering the verification into QA's prompt in both engines | No engine, prompt or conformance change; the same command serves QA's final pass |
| A repetition is a notice in `timings` (user's choice) | A pending item that leaves the run in REVIEW | A distracted agent must not fail a run whose code is right |
| Timings are written by `agentic.py` to a log in the state folder | Clocks in both engines | The engines cannot see the gate's or the agents' runs, and the native engine has no clock of its own |
| `files_command` needs no permission rule | A prefix rule up to `{files}` | Only `agentic.py` runs it, and `Bash(python3 .claude/bin/agentic.py:*)` is already synced |
| The early return measures "the command ended and its output is still open after 5 s" | A message only, after the whole timeout | The field case lost 15 minutes; the real exit code is known the moment the command ends |
| Seconds are kept with two decimals | One decimal | A step of a few hundredths of a second would read 0.0 |
| Version 2.23.0 | 2.22.5 | A new manifest field and two new commands |
| Written with Fable 5.2 at the user's choice | The latest Opus the flow's rule names | The user had switched the session's model and confirmed it at the gate |

## 11. Risks and open questions

- **A test that depends on something outside the tree** (the clock, the network, an environment variable, an ignored file) gets a replayed result within a run. Bounded to one run; `AGENTIC_NO_CACHE=1` turns the cache off. The same applies to this repository's own tests (4b).
- **A package that breaks an old acceptance test** is no longer stopped at the gate, only at `verify`, where it costs a fix cycle. Accepted by the user.
- **A refactor** has no wave 0, so its gate still runs the whole suite; only the cache helps there.
- **The redirect matches the command as the manifest writes it.** An agent that reaches the whole suite another way (`cd` first, another spelling) is not refused and not logged. The count is a floor, not a proof.
- **Windows**: the early return gives back the time and the real exit code, but cannot end the leftover process, which may keep running and holding files; the message says so. Its test is skipped there. Ending it would need a job object, which the standard library does not offer.
- **`tree_key` reads every file of the repository**, before and after each command that runs. Its cost on a large repository is not measured; a stage snapshot already pays the same once per stage.
- **The engines' prompts are not changed**: the repair prompt still says "Run the acceptance command" and QA's re-check "the full suite". The agents' own files define both as the `agentic.py` commands; an agent that types the raw command instead is refused once by the hook and told the right one, which costs it a turn.
- **An existing test that must be edited for the cache** (4b) has no owner in the manifest; the plan is executed by hand, and the person does it in WP-01 if the suite shows one.
- **The validation commands of WP-02** run the whole acceptance command, which the new hook refuses for a work package. It works here because the plan is executed by hand.
- **How much time this saves** is not measured. The first real run with `timings` gives the figure.
- **Rollback**: the change is one release; a project returns to 2.22.4 by installing that version. A manifest that already uses `files_command` stays valid there, because 2.22.4 ignores unknown keys of `acceptance`.

# Architecture: the local feedback report: after every run, green, stopped or failed, a report of facts with no name of the project in it (issue 245; agentic-flow 2.44.0)
Type: feature · Size: standard

Executed by hand by the maintainer, tests first: each test of `test_cycle_zzm.py` fails on main c0461f8, except those that guard what already works.

## 1. Goal
What goes wrong or costs too much in a repository that uses the flow reaches this one today because somebody compiles it by hand. From now on a script writes it after every saved run: which version, on what system, how it ended, a fixed code for why it stopped, what each mechanism of the flow did, and the time and tokens it took. It is written for a later version in which the person can send it, so it holds nothing that names the project. Nothing is sent now.

## 2. Scope

### Included
- `feedback.py`: the report, the check that lets only known words and numbers into it, and the summary of the run before (user's decisions of 2026-12-22 on #245).
- A fixed code for each known stop, beside its class (`run_history.py`).
- `agentic.py feedback [--json]`: shows the last report.

### Excluded (non-goals)
- Sending it, asking for permission, a random id for it, and rounding its numbers: they come with the sending.
- Any text written by a model or a person; the repository's name, the plan's title or hash, the run's id, dates, paths, commands, test names and messages.
- Asking the person what they did after a stop: the next run's report says how the one before ended and whether the plan changed.
- Joining several reports into one; `stats` stays as it is.

## 3. Stack
Python 3.9+ standard library and `unittest`; Node 18+ for the suites that read the workflow.

## 4. Repository structure
```
.claude/bin/feedback.py                WP-01  new: the report, its check, start, record, render
.claude/bin/run_history.py             WP-01  STOP_TABLE gets a code per row; stop_code; record calls feedback
.claude/bin/agentic.py                 WP-01  the feedback command; pipeline-plan calls feedback.start; save-result names the report
.claude/bin/launch.py                  WP-01  engine="fallback" on the line it has
.claude/bin/installer.py               WP-01  feedback in INSTALL_BIN
.claude/commands/implement.md          WP-01  one sentence on the report
docs/how-it-works.md                   WP-01  a glossary entry
.claude/bin/upgrade_notes.py           WP-01  the notes of 2.44.0
.claude-plugin/plugin.json             WP-01  version
.claude/flow-budget.json               WP-01  measured by test_lean, with its why
.claude/bin/test_cycle_zzm.py          AT
.claude/bin/test_cycle_ze.py           maintainer (outside the run)  the rows of STOP_TABLE have three values, and one is the fallback's only
.claude/bin/test_cycle_zzd.py          maintainer (outside the run)  its paths for FEEDBACK and LAST_RUN go to its temporary folder too
.claude/bin/test_definitions.py        maintainer (outside the run)  51 commands
.claude/flow-history.json              maintainer (last commit)
docs/architecture/0101-feedback-report.md   maintainer (archive copy), with its row in docs/architecture/README.md
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| Both engines save through one function | `.claude/bin/run_history.py:69-90` | `record(result)`, after `stamp`; it swallows OSError so that a run's result is always saved | read |
| The two callers | `.claude/bin/agentic.py:455-468`, `.claude/bin/launch.py:741-746` | `launch.py` is at 800 of 800 lines: it cannot grow | read |
| The table of stops | `.claude/bin/run_history.py:17-64` | opening words of both engines' texts; a test checks each is in both | read |
| Three stops are not in the table | `.claude/workflows/agentic-implement.js:1509`, its `SIDE_REFUSED` and, in the fallback only, `.claude/bin/pipeline.py:230-231` | the last three rows of section 6 | read |
| A test calls `record` in its own process | `.claude/bin/test_cycle_zzd.py:22-53` | it patches HISTORY and RESULTS only: the new paths too, or it writes in the real state | read |
| A test checks each row against the native engine | `.claude/bin/test_cycle_ze.py:68-75` | NATIVE_ONLY exists; the fallback needs its own exemption | read |
| A test counts the commands | `.claude/bin/test_definitions.py:509-511` | 50 becomes 51 | read |
| `save-result` writes the result with no OSError handling | `.claude/bin/agentic.py:459-461` | unchanged | read |
| Where a run starts | `.claude/bin/agentic.py:308-314` | `command_log.reset()` empties the log of the run before; the engines repeat the preparation once when it is lost | read |
| The log of a run | `.claude/bin/command_log.py:420-476` | lines with `step`, or with `command` | read |
| Full results kept | `.claude/bin/run_history.py:93-106` | by run id, checked as a plain name, the newest 30 | read |
| Tolerant readers | `.claude/bin/receipt.py:47-53` | `_list` and `_dict`: an ill-typed key never raises | read |
| The records of the engines | `.claude/workflows/agentic-implement.js:474-476` | every key of a result | read |

## 5. Data model

`.claude/state/feedback/<run id>.json`, with `no-id` for a run that has none, or an odd one, and `-unstarted-<code>` after it for one that never started (git-ignored; the newest 30 are kept). A value nobody recorded is null, never 0.

| Key | Holds |
|---|---|
| `schema` | 1 |
| `flow_version`, `engine`, `os`, `python`, `stack`, `other_languages` | `x.y.z`, `dev` or `other`; `native` or `fallback`; `linux`, `macos`, `windows` or `other`; `3.12`; the plan's languages that have rules in the library, and how many have none |
| `result`, `stage`, `stop_class`, `stop_code`, `kind` | `OK`, `REVIEW` or `other`; the stage without its number (`wave 0` keeps it); as in `run_history`; `kind` joins stage, code and failing phases (`verification/no-owner/lint+tests`), the same in every version and project; null in an OK run |
| `previous` | null, or `{"result": "OK", "REVIEW", "other" or "unfinished", "stop_code", "same_plan"}` |
| `plan` | `packages`, `waves`, `criteria`: counts, null without a readable manifest |
| `statuses` | how many packages ended in each status |
| `fix_cycles`, `agent_calls`, `verifications` | as in the result; `verifications` is `mode`, `full`, `scoped` |
| `phases` | the last verification's phases, each with its status |
| `review` | per axis (`spec`, `standards`), how many findings were `confirmed`, `refuted`, `advisory`; `groups` and `calls`. After a re-review the axes are null: its lists hold only what is open |
| `qa` | `status` and how many `defects` |
| `acted` | how many times each mechanism acted: `acceptance_repairs`, `test_file_repairs`, `qa_test_repairs`, `at_test_repairs`, `flaky_claims`, `handed_over`, `environment_retries`, `gate_timeouts`, `mechanical_closed`, `qa_known_failures`, `gate_denials` |
| `pending` | how many items of each type |
| `seconds` | `total` and, in `steps`, one per step |
| `commands` | per role (`build`, `types`, `lint`, `tests`, `security`, `acceptance`, `shared`, `other`): `runs`, `cached`, `repeats`, `seconds`. The role is the manifest's entry whose command, written as the log writes it, is this one; `shared` when two entries have it |
| `tokens` | per agent type: `calls`, `input`, `output`, `cache_read`, `cache_write` |

A word outside its closed list (a new pending type, an agent of the project) counts as `other`.

**Sources.** The lists come from the code that owns them: statuses from the implementer's schema (`DONE`, `DONE_WITH_CONCERNS`, `NEEDS_CONTEXT`, `BLOCKED`); phases from `core.VERIFY_PHASES`, `acceptance` and the flow's own `quality`; phase statuses `ok`, `fails`, `regression` and `pre-existing failure` (a word of the list may hold a space); QA's `PASS`, `FAIL` and `BLOCKER`; modes `full` and `scoped-until-final`; stages `prepare`, `baseline`, `budget`, `wave 0`, `wave`, `fix wave`, `review`, `verification`, `qa` and `stopped`; steps from `launch.SEQ_COMMANDS` and `suite`; languages from `repo_scan.STACK_SIGNALS`; agents from the flow's own `.claude/agents` names, written as a list; the pending types, written as a list that a test compares with both engines' sources. `phases` and `kind` give any other phase as `other`. `review` counts `review.spec` and `review.standards`, not their unions, and `groups` (how many) and `calls` come from `review_cost`. `gate_denials` holds a count per package: it is summed. `tokens.calls` counts the records of `usage.by_agent`, grouped by their `agent`. In a native run `input` already includes `cache_write`: they are not added.

`.claude/state/last-run.json`: `{"plan": <hash>, "result", "stage", "stop_code", "file", "started", "before": null or {"plan", "result", "stop_code"}}`; `result`, `stage`, `stop_code` and `file` (the report's name) are null until a result is saved; `started` is false for a run that never reached `pipeline-plan`. It is local: a report takes from it a result, a code and whether two hashes are equal.

## 6. Contracts between modules

```python
# run_history.py
STOP_TABLE  # rows of (opening words, class, code). A code is lowercase words joined by "-", unique unless two rows are one cause
def stop_code(result):  # None for OK; the row's code; "open-items" for another REVIEW with no failed_stage; else "unknown"
def record(result, engine=None):  # as today, and then returns feedback.record(result, engine or "native"), also when the
#   history could not be written

# feedback.py
FEEDBACK = STATE / "feedback"
LAST_RUN = STATE / "last-run.json"
KEPT = 30
WORDS  # frozenset of every word the report may hold, as a key or a value, built from the lists of section 5
def build_report(result, engine, previous):  # the dict of section 5; never raises, whatever the types inside result
def problems(report):  # the places of a report that hold neither a number, a boolean, null, a version nor a word of WORDS
#   ("kind" is words of WORDS joined by "/" and "+"); [] when it is clean. A key is checked as a value is. It names the place, not the value
def start():  # a run begins, called by pipeline-plan before command_log.reset(): sets LAST_RUN, whose "before" is the run before.
#   An OSError is ignored: pipeline-plan never fails for this file
def record(result, engine):  # writes the report, updates LAST_RUN, returns the report's path or None. A report with
#   problems is not written. An OSError returns None: a report never costs a result
def last_report():  # the newest report, or None
def render(report):  # Markdown, a line per key, empty ones left out
```

**The run before.** `start` reads LAST_RUN and the log, and writes this plan's hash with no result and a new `before`:
- no LAST_RUN, or one that cannot be read: `before` is null;
- it has a result: `before` is its plan, result and code;
- it has none, and the log holds a command, or a step other than `hooks-check`, `pipeline-plan` and `briefs` (a line of an agent's cut output is neither): the run died or was stopped by hand: its plan, `unfinished`, code null;
- it has none and nothing else ran: the preparation was repeated, or somebody asked for the plan by hand: `before` stays what it was.

`record` turns `before` into `previous`, with `same_plan` true when its plan is LAST_RUN's `plan`, the one this run started with: a plan edited between two starts is seen. It keeps `before`, so saving a result twice gives the same report.

**Whose result it is.** Every run but one that stops at `prepare` went through `start`, so its result belongs to LAST_RUN: saved again, under this id or another, it goes to the same `file`. A result whose stage is `prepare` belongs to LAST_RUN when its `plan` is still this plan's hash, and:
- LAST_RUN has no result and the log holds nothing but the preparation's steps: `start` ran in this run; or
- LAST_RUN has a result of `prepare` with the same code: it is saved again.

Any other result of `prepare` is of a run that never reached `pipeline-plan` (the hook check failed, or the answer was lost before): `record` calls `start` itself, which works out the run before by its own rules, and names the file `<run id>-unstarted-<code>.json`, because in the fallback the id is still that of the run before, whose report must stay. With no LAST_RUN, or one that cannot be read, `previous` is null, `record` writes this plan's hash, and a result of `prepare` is taken for one that never started.

The id: only `command_log.reset()` writes the flow's own, so the first run of a repository can have none: `no-id` stands for it, and for an id that is no plain name. A report with problems leaves no file; LAST_RUN is updated all the same.

**The stops.**

| Opening words | Class | Code |
|---|---|---|
| the gatekeeper returned no usable result | environment | `gatekeeper-lost` |
| the gatekeeper could not find .claude/bin/agentic.py | environment | `not-at-root` |
| the guardrail hook is not running | environment | `hook-not-running` |
| the baseline could not be measured | environment | `baseline-not-measured` |
| the budget of | environment | `budget` |
| QA did not run: the environment refused | environment | `qa-refused-by-environment` |
| verification timed out | environment | `verification-timeout` |
| the stage could not be opened | environment | `stage-not-opened` |
| the acceptance stage could not be | environment | `stage-not-opened` |
| the review stage could not be opened | environment | `stage-not-opened` |
| the QA stage could not be opened | environment | `stage-not-opened` |
| a verification phase fails and no work package owns the failure | project | `no-owner` |
| the wave ended with blockers | project | `wave-blocked` |
| the test-author could not repair the acceptance tests | project | `acceptance-not-repaired` |
| the test-author's fix did not pass | project | `fix-not-accepted` |
| the test-author's repair of old tests did not pass | project | `fix-not-accepted` |
| the existing suite is not green before the refactor | project | `suite-not-green` |
| pipeline-plan failed: the manifest is not valid | project | `manifest-invalid` |
| the fix ended with blockers | project | `fix-blocked` |
| the test-author cannot test some criterion | project | `criterion-untestable` |
| acceptance did not end up red | project | `acceptance-not-red` |
| files changed during | flow | `wrote-outside` |
| the reviewer returned no | flow | `no-report` |
| the standards reviewer returned no | flow | `no-report` |
| pipeline-plan produced no readable output | flow | `plan-unreadable` |
| the test-author returned no usable report | flow | `no-report` |
| the test-auditor returned no report | flow | `no-report` |
| QA returned no report | flow | `no-report` |
| briefs failed | flow | `briefs-failed` |
| the close of the stage refused what the repair of its lint findings changed | project | `fix-not-accepted` |
| the run was stopped with `agentic.py stop` | unknown | `stopped-by-hand` |

**The times.** A run that never started has null `seconds` and `commands`: the log is still that of the run before.

**The engine.** `launch.py` passes `engine="fallback"` on the line it has. `save-result` says nothing.

**What the person sees.** `save-result` adds "; feedback report: `agentic.py feedback`" after the result, before the usage and the stop's class, when a report was written. `feedback` prints the last report as Markdown (`--json`: as it is), and exits 1 with a message when there is none.

## 7. Conventions
No type annotations; lines up to 120 characters, functions up to 60 lines, files up to 800. `how-it-works.md` names no version. The prompt bytes are at their limit: `implement.md` pays for its sentence.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · Every saved run leaves a report
  - Scenario: a result saved by `save-result`: OK; stopped at `fix wave 2`; stopped at `verification`; REVIEW with no stage; and one saved by the fallback engine. Each follows a `pipeline-plan` of its own.
  - Expected: one file each, with the keys of section 5, its `result`, `stage` ("fix wave"), `stop_code` and `engine`. `kind` is the same for `fix wave 1` and `fix wave 2`. The newest 30 stay. A result saved again with no `pipeline-plan` in between replaces its report.
  - Must not: use as a file name a run id that is no plain name; change what `save-result`, `stats` or `receipt` answer today beyond the words added.
  - Check: `test_cycle_zzm.py`.
  - WP: WP-01

- AC-002 · Nothing of the project gets in
  - Scenario: a result whose every string, key and nested value holds a mark (a path, a test name, a secret), in every key the engines write and in unknown ones; a manifest with marks in its commands, packages and `stack`.
  - Expected: no mark in the report, and `problems(report)` is `[]`. A report with a string placed by hand in any depth, as a key or a value, has a problem that names the place and not the string, and is not written.
  - Must not: clean a text by pattern; copy the run's id, the plan's hash or a date.
  - Check: `test_cycle_zzm.py`.
  - WP: WP-01

- AC-003 · A report never costs a result
  - Scenario: each key of a result replaced by a value of another type (null, a number, a text, a list, an object); a `.claude/state/feedback` or a `last-run.json` that cannot be written; no manifest.
  - Expected: both engines write the result before they ask for the report; `build_report` answers, `save-result` and `pipeline-plan` exit 0 and the result is saved.
  - Must not: show an unrecorded value as 0.
  - Check: `test_cycle_zzm.py`.
  - WP: WP-01

- AC-004 · Every stop has a code
  - Expected: each row has a code; the table is the one of section 6; every text either engine passes to `stop` (constants included) gets a code other than `unknown`.
  - Must not: change the class of a stop that has a row today.
  - Check: `test_cycle_zzm.py`, `test_cycle_ze.py`.
  - WP: WP-01

- AC-005 · The next run says how the one before ended
  - Expected: after a stop and a relaunch with the same plan, `previous` has its code and `same_plan` true; with another plan, false, also when `pipeline-plan` was run by hand between the stop and the edit, and also when the hook check stops that relaunch; the relaunch after it, with the plan unedited, has true. A run that worked and saved nothing is `unfinished`. A repeated preparation changes nothing. A run the hook check stops, in both engines, has the run before it as `previous`, leaves that run's report as it was (but in the fallback, that of another run that never started with the same code), and is itself the `previous` of the next: after a run that ended and after one that died. Two in a row with the same code and plan are one: one report, the same `previous`. The very first run of a repository, stopped so and with no id, leaves its report too. The first run has null.
  - Must not: call a run unfinished because its result was saved twice or its preparation was repeated.
  - Check: `test_cycle_zzm.py`.
  - WP: WP-01

- AC-006 · The person can read it, and the release
  - Expected: `agentic.py feedback` prints it and `--json` gives the file's data; `implement.md` and how-it-works say what it is, that it stays on the machine and that nothing is sent; the notes of 2.44.0 name `#245`, the strongest is `feat:`, and `version-check` passes.
  - Must not: raise the prompt bytes; name a version in how-it-works.
  - Check: `test_cycle_zzm.py`, `test_lean.py`, `test_definitions.py`.
  - WP: WP-01

### Work packages

#### WP-01 · The report
- Wave: 1. Files: section 4. ACs: AC-001 .. AC-006.
- Patterns to mirror: `.claude/bin/run_history.py:69-106` (a record that never costs the run), `.claude/bin/receipt.py:47-53` (tolerant readers).
- Gotchas:
  - `run_history` imports `feedback` inside `record`, and `feedback` imports `run_history` for the codes: import inside the functions, as `run_history` does with `stage`;
  - a boolean is an int in Python: a count is never a boolean;
  - NaN and infinity are not JSON numbers: `problems` refuses them;
  - the detail of a stop may end in notes (timeouts, a lost answer's reason): a row compares its start only;
  - `test_cycle_ze.py` unpacks rows of two values.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_cycle_zzm.py`, then the full verify.

```json wp-manifest
{
  "maintainer": true,
  "flow_version": "2.43.0",
  "stack": ["python", "typescript"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(node .claude/bin/test_workflow.mjs:*)"],
  "acceptance": {"files": [".claude/bin/test_cycle_zzm.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_zzm.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": [], "codemap": null},
  "pins": {"literals": [], "untouched": [
    {"file": "acceptance/test_docs.py", "reason": "it checks headings, links and lengths; how-it-works only gains an entry"},
    {"file": "bench/acceptance/test_acceptance_bench.py", "reason": "it reads the version from plugin.json"},
    {"file": "bench/test_bench.py", "reason": "it writes a plugin.json of its own in a temporary folder"}]},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [],
     "files": [".claude/bin/feedback.py", ".claude/bin/run_history.py", ".claude/bin/agentic.py", ".claude/bin/launch.py", ".claude/bin/installer.py", ".claude/commands/implement.md", "docs/how-it-works.md", ".claude/bin/upgrade_notes.py", ".claude-plugin/plugin.json", ".claude/flow-budget.json"],
     "acs": ["AC-001", "AC-002", "AC-003", "AC-004", "AC-005", "AC-006"], "mirror": [".claude/bin/run_history.py:69-106", ".claude/bin/receipt.py:47-53"]}
  ]
}
```

## 9. Test strategy
`test_cycle_zzm.py` first: units on `feedback.py` and `run_history.py`, and `save-result`, `pipeline-plan` and `feedback` as commands in a temporary repo. Then every suite, those of `bench` too, by hand.

## 10. Decisions
| Decision | Discarded | Why |
|---|---|---|
| Closed list of facts, no names (user's choice) | A paragraph by the orchestrator; the repository's name and title | It costs tokens and can carry the project's data; the names would have to go when the sending comes. |
| The next run says what happened after a stop (user's choice) | Asking the person | It interrupts, and does not work at night. It cannot tell a hand-made fix from a plain relaunch. |
| Every saved run, and the one that saved nothing (user's choice) | Only green runs | Most of the useful evidence comes from stops. |
| Allow what is known | Remove what looks private | A pattern misses what nobody thought of. |
| A readable `kind` | A hash | It holds only the flow's words: a hash would hide nothing and be harder to group by hand. |
| Exact numbers | Ranges | The report stays on the machine; ranges come with the sending. |
| One JSON file, Markdown on demand | Two files | What is shown and what is kept cannot differ. |
| The report is written by `record` | A step of `/implement` | It costs no tokens and nobody can forget it, in both engines. |

## 11. Risks and open questions
- A run with a fix does not say how many findings its first review confirmed or refuted: the engines keep only the last review's lists. Keeping both changes the two engines, and is left for another version.
- In the fallback, of several runs in a row that never started, one report per code stays: the newest.
- Two runs in a row that never started, with the same code and plan, count as one: the id is not looked at, because one result can be saved again under another.
- A `verify` or an `acceptance` run by hand after a `pipeline-plan` run by hand looks like a run that died: the next report says `unfinished`.
- A run stopped by hand and never followed by another leaves no trace.
- A stop's text added later without a row gives `unknown`: AC-004's test reads the engine's source and fails first.
- The version, the system and the languages together may be enough to guess whose report it is. It matters when it is sent, and that design must answer it.
- Rollback: install 2.43.0; the folder `.claude/state/feedback/` can be deleted.

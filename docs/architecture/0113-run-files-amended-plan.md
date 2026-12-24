# Architecture: a relaunch after the plan was amended keeps the acceptance files its run wrote, and the result says who ran each command (issue 349; agentic-flow 2.46.1, lot 2 of 3)
Type: fix · Size: small

Executed by hand by the maintainer, tests first: each test of `.claude/bin/test_cycle_zzw.py` that tells the new behaviour fails on release/2.46.1 at lot 1. The version (2.46.1 in the notes and in `plugin.json`, with the test that pins 2.46.0) belongs to the last lot of the release. Written with the session's model; the model gate was not asked again for this delivery.

## 1. Goal
A run writes the acceptance tests, a person amends the plan, and the run is relaunched from a later wave. The relaunch has a new run id and the plan a new hash, so the flow forgets which acceptance files the run wrote, and every agent and stop gate runs the whole acceptance command until a repair records files again: in the field, four whole runs, 5091 s. The recorded files must be kept while the plan is the same plan amended, which the flow already knows by its title. And the result must say who started each run of a command, which today is only in a log the next run deletes.

Reproduction: in a temporary repository, `write_run_files(["acceptance/test_a.py"])`, then a new run id and one more line in `architecture.md`, under the same title: `run_files(manifest)` gives `[]` on release/2.46.1 at lot 1.

## 2. Scope

### Included
- `stage.write_run_files` records the plan's title; `stage.stored_run_files` also keeps the files when the title is the plan's title now.
- `stage.run_files` leaves out a recorded file that is no longer in the acceptance zone.
- `command_log.timings` adds `callers` to each command's row.
- Two sentences in `docs/how-it-works.md`, and the stop gate's entry there.
- Four existing tests that pin the old rule (section 4b).

### Excluded (non-goals)
- Keeping `commands.jsonl` per run: the result, which is kept per run, carries the counts instead.
- `callers` in the feedback report: it holds only the words it lists, and stays as it is.
- The whole command at verification: it still runs.

## 3. Stack
Python 3.9+ standard library and `unittest`. Commands: `python3 -m unittest discover -s .claude/bin -p "test_*.py"`, `python3 .claude/bin/agentic.py quality`.

## 4. Repository structure
```
.claude/bin/stage.py              WP-01  write_run_files, stored_run_files, run_files
.claude/bin/command_log.py        WP-01  timings
docs/how-it-works.md              WP-01  the paragraph on the scoped runs (two statements) and the stop gate's entry
.claude/bin/core.py               WP-01  the comment of RUN_FILES
.claude/flow-budget.json          WP-01  code_lines as measured, and its why
.claude/bin/test_cycle_zb.py      WP-01  two tests: another plan has another title
.claude/bin/test_faster_runs.py   WP-01  one test: the same
.claude/bin/test_command_log.py   WP-01  one row gains callers
.claude/bin/test_cycle_zzw.py     AT
docs/architecture/0113-run-files-amended-plan.md   maintainer (archive copy), with its row in docs/architecture/README.md
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| When the files are kept | `.claude/bin/stage.py:296-308` | the same run id, or the same hash of the plan; else None | read |
| Who asks for them | `.claude/bin/stage.py:321-327`, `.claude/bin/stage.py:344-348`, `.claude/bin/stage.py:466-467`, `.claude/bin/stage.py:417`, `.claude/bin/stage.py:668`, `.claude/bin/scoping.py:60-75` | `run_files`: the recorded ones and those written since the stage opened, that still exist; None gives `[]`, and the caller runs the whole command. The callers: `agentic.py acceptance`, the stop gate, the close of the acceptance stage and the scoped verify | read |
| What is recorded | `.claude/bin/stage.py:329-333` | `{"plan": hash, "run": id, "files": [...]}` | read |
| The plan's identity across an amendment | `.claude/bin/pins_scan.py:65-71`, `.claude/bin/run_base.py:41-49` | `plan_title()`: the first line of `architecture.md`; an amended plan keeps it, a new plan has its own | read |
| The lazy import | `.claude/bin/stage.py:335-342` | the hook loads `stage`, not `pins_scan`: import it inside the function | read |
| A relaunch for amended criteria | `.claude/bin/stage.py:525-526` | its wave 0 closes with `--amended`, which deletes the record: the whole command runs, on purpose (design 0091) | read |
| The rows of a command | `.claude/bin/command_log.py:462-486` | one row per command: runs, cached, seconds, repeats | read |
| Who asks | `.claude/bin/command_log.py:246-254` | each log line has `by`: `agent`, `gate:WP-01`, `verify`, `baseline`, `acceptance` (a stage's close), `DOCS`, and `raw:QA` or another owner for a whole command an agent typed (`.claude/bin/command_log.py:357-360`), which counts as a run too | read |
| Tests that pin the old rule | `.claude/bin/test_cycle_zb.py:37-49`, `.claude/bin/test_faster_runs.py:249-252` | the plan's title is `# A` and they append a line to it: they expect the whole command. They keep their meaning, another plan starts clean, once they change the title line | read |
| The flow's budget | `.claude/bin/test_lean.py:44-73` | `code_lines` may not pass the number in `.claude/flow-budget.json`, which has no slack: set it to what `test_lean.code_lines('.')` measures and say why | read |
| The guide | `docs/how-it-works.md:181`, `docs/how-it-works.md:422` | "kept per plan", and the sentence on the run id; `test_cycle_zb.py` needs "run id" and "changed no file" to stay in it | read |
| A test that compares a whole row | `.claude/bin/test_command_log.py:28-36` | it gains `"callers": {"verify": 5, "raw:QA": 1}` | read |

Must not change: another plan's files are forgotten; the same run id keeps them as today; the amended close deletes them.

## 5. Data model
- `.claude/state/acceptance-files.json` gains `"title"`, the plan's first line, and `"carried"`, the files of an earlier run that this one has not touched. A record without it (an earlier version's) counts as today.
- A row of `timings.commands` gains `"callers"`: `{by: runs}`, the executions (not the replays nor the shared runs) of each caller, in the log's order; a line with no `by` counts under `"unknown"`.

## 6. Contracts between modules
```python
# .claude/bin/stage.py
def run_record():
    """(files, carried) recorded for this run, or None: nothing recorded, unreadable, or another plan's. Kept with the
    same run id, the same hash of the plan, or the same title: a relaunch after an amendment has a new id and a new hash.
    carried: those an earlier run wrote and this one has not touched; with the title alone, all of them."""

def stored_run_files():
    """The files of run_record, or None."""

def run_files(manifest, stored=None):
    """As today, without the recorded files that are outside the acceptance zone the plan has now."""
```
A close with `--expect red` judges the run's files without the carried ones, `--amended` too: an earlier file that still fails would hide a new test that already passes. The gate and the agents run them all.

An empty title (`plan_title()` of a missing or empty plan) never matches. The title is read only when neither the run id nor the hash matches.

## 7. Conventions
The repository's own: lines of 120 characters, functions of 60 lines. No model, no network.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-013 · An amended plan keeps the run's files
  - Scenario: the record of a run that wrote `acceptance/test_a.py`; then a new run id and a plan with more text under the same title.
  - Action: `stage.run_files(manifest)`, and `agentic.py acceptance` with a `files_command`.
  - Expected: `["acceptance/test_a.py"]`; the command runs with that file only.
  - Must not: run the whole command; keep a file that no longer exists or is outside the acceptance zone of the amended plan.
  - And: the red close of a relaunch's own wave 0 judges only what that run wrote.
  - Check: `.claude/bin/test_cycle_zzw.py`
  - WP: WP-01

- AC-014 · Another plan starts clean
  - Scenario: the same record, a new run id, and a plan with another title; a record without `title` and a plan with another hash; an empty plan.
  - Action: `stage.stored_run_files()` and `stage.run_files(manifest)`, called directly.
  - Expected: `stored_run_files()` is None and `run_files` is `[]`.
  - Must not: scope a plan's acceptance to another plan's tests.
  - Check: `.claude/bin/test_cycle_zzw.py`
  - WP: WP-01

- AC-015 · The result says who ran each command
  - Scenario: a log with a command run by an agent twice, by a gate once, replayed by verify once, and taken from another caller's run once; and another command with one line that has no `by`.
  - Action: `command_log.timings()`, and `feedback._commands` over that result.
  - Expected: the row's `callers` is `{"agent": 2, "gate:WP-01": 1}`, `runs` 3 and `cached` 2; the other row's is `{"unknown": 1}`; the feedback's commands hold no `callers`.
  - Must not: count a replay as a run; add the caller to the feedback report.
  - Check: `.claude/bin/test_cycle_zzw.py`
  - WP: WP-01

- AC-016 · The guide says it
  - Action: read `docs/how-it-works.md`.
  - Expected: the paragraph that starts "A run does not repeat the whole suite" says that the recorded files are kept across an amended plan with the same title, and names `callers`; the entry "**Stop gate:**" gives the same rule.
  - Must not: still say "kept per plan" without what makes a plan the same.
  - Check: `.claude/bin/test_cycle_zzw.py`, marked `FLOW_REPO_ONLY`.
  - WP: WP-01

### Work packages

#### WP-01 · The run's files and callers
- Wave: 1. Files: section 4. ACs: AC-013, AC-014, AC-015, AC-016.
- Patterns to mirror: `.claude/bin/run_base.py:41-49`, `.claude/bin/stage.py:335-342`, `.claude/bin/command_log.py:462-486`.
- Gotchas:
  - `write_run_files` runs only in `agentic.py`, never in the hook, but `stored_run_files` runs in the stop gate: both import `plan_title` inside the function;
  - `run_files` filters the recorded files by zone; `live_run_files` already does;
  - `open_stage` of the acceptance stage writes the kept files again with the new id, hash and title: that is how a relaunch from wave 0 starts, and it may now carry the earlier files, as a relaunch of an unchanged plan already does.
- Validation: `python3 -m unittest discover -s .claude/bin -p "test_*.py"`, `-s acceptance`, `-s qa`, `-s bench`, `-s bench/acceptance`, `node .claude/bin/test_workflow.mjs`, `python3 .claude/bin/agentic.py quality`, `python3 .claude/shared/shared_texts.py --check`.

```json wp-manifest
{
  "maintainer": true,
  "flow_version": "2.46.0",
  "stack": ["python"],
  "allow_bash": ["Bash(python3 -m unittest:*)"],
  "acceptance": {"files": [".claude/bin/test_cycle_zzw.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_zzw.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": [], "codemap": null},
  "pins": {"literals": [], "untouched": [
    {"file": "acceptance/test_docs.py", "reason": "it only checks that the README links to how-it-works.md"}]},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [],
     "files": [".claude/bin/stage.py", ".claude/bin/command_log.py", "docs/how-it-works.md", ".claude/bin/core.py", ".claude/flow-budget.json",
               ".claude/bin/test_cycle_zb.py", ".claude/bin/test_faster_runs.py", ".claude/bin/test_command_log.py"],
     "acs": ["AC-013", "AC-014", "AC-015", "AC-016"],
     "mirror": [".claude/bin/run_base.py:41-49", ".claude/bin/stage.py:335-342", ".claude/bin/command_log.py:462-486"]}
  ]
}
```

## 9. Test strategy
The acceptance file first, red. The first two criteria in a temporary repository (`test_agentic.Repo`), with `agentic.py` as a child process; the third over a log written by the test. Then every suite as CI runs it, those the manifest's `verify` leaves out included.

## 10. Decisions
| Decision | Discarded | Why |
|---|---|---|
| The title says it is the same plan | Keeping the files whatever the plan | Two features already use it (designs 0098 and 0105). Without it, a new plan would be scoped to an old plan's tests and its own criteria would not run before verification. |
| This replaces two rules of design 0068: a new run id with a changed plan drops the files, and without a run id only the hash decides | Keeping them | They took an amended plan for another one: the field's case. The title now decides when neither the id nor the hash does. |
| Filter the recorded files by the current zone | Trusting the record | An amended plan may move the acceptance folder. |
| The red close leaves out the files carried from an earlier run | Judging them too | Found by the code review: an old test that still fails made a relaunch's wave 0 red although its new test already passed. |
| `callers` in the result's timings | A `commands.jsonl` per run | The result is already kept per run and is what a field report quotes; a log per run would need its own cleaning. |
| `agent` stays one caller | The package's id for each agent's run | An agent's shell does not say which package it is in the native engine; the gate's runs do. |

## 11. Risks and open questions
- Two different plans with the same first line would share the files. Design 0105 accepts the same risk; the cost here is a scoped run with more tests, and verification still runs the whole command.
- In the field's case two of the four whole runs have no known caller: `callers` will say it for the next one.
- Rollback: revert the commit.

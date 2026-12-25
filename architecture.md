# Architecture: QA's suite runs only the test files that changed since a whole green, and a baseline takes a recent green of an earlier run (issues 379 and 250; agentic-flow 2.48.0)
Type: change · Size: standard

Executed by hand by the maintainer, tests first: each test of `.claude/bin/test_cycle_zzzg.py` that tells the new behaviour fails on main 00b86b4. Written with Opus 5.6, the model the user confirmed.

## 1. Goal
- **#379:** QA starts from `agentic.py suite`, which takes the flow's green when the whole tree is the same. Any changed file voids it, so a repaired test, or QA's own new one, costs the whole suite again: 1046 s and 984 s in two runs of one project. When only test files changed since a whole green, those must run and the rest be taken from it.
- **#250:** a result never outlives its run. A baseline over the files that an earlier run left green measures again what is known.

Neither may let a run end `OK` on a result it did not run: the flow's verifications do not change.

## 2. Scope

### Included
- `agentic.py suite`: the partial run.
- `baseline`: a green of an earlier run, of the last 24 hours.
- `timings`: what each of them spared.
- Both engines: one full verification after a QA that ended on a partial suite.

### Excluded (non-goals)
- `verify`, `acceptance`, the closes and the stop gate: they reuse what they reuse today, and never one of the new results.
- A changed fixture, double, helper, or anything that is not a test file: the whole suite runs, as today.
- A relaunch with `start_wave`: it has no baseline, so nothing of an earlier run is taken there.
- Fewer gatekeeper calls (the other half of #250).

## 3. Stack
Python 3.9+ standard library and `unittest`; the prompt of one agent and of `/implement`.

## 4. Repository structure
```
.claude/bin/reuse.py                    WP-01  new: the two reuses and `suite`
.claude/bin/command_log.py              WP-01  run_logged and _run_once ask it; timings
.claude/bin/stage.py                    WP-01  loses agent_suite; close-stage --end
.claude/bin/pipeline_repair.py          WP-01  end_run
.claude/workflows/agentic-implement.js  WP-01  endRun
.claude/bin/pipeline_parts.py           WP-01  NOT_VERIFIED_WHOLE
.claude/bin/conformance.json            WP-01  three scenarios
.claude/bin/test_workflow.mjs           WP-01  the last close of QA has --end
.claude/bin/test_cycle_zzi.py           WP-01  the same
.claude/bin/test_qa_recheck.py          WP-01  the same
.claude/bin/agentic.py                  WP-01  cmd_suite
.claude/bin/installer.py                WP-01  INSTALL_BIN
.claude/agents/qa.md                    WP-02  what `suite` does
.claude/commands/implement.md           WP-02  the two new counts
docs/how-it-works.md                    WP-02
.claude/bin/upgrade_notes.py            WP-02  notes of 2.48.0; loses 2.15.0
.claude/bin/upgrade_notes_old.py        WP-02  gains 2.15.0
.claude/bin/test_cycle_zzp.py           WP-02  the list of the old notes
.claude/bin/test_releases.py            WP-02  ADJACENT_FROM
.claude-plugin/plugin.json              WP-02  2.48.0
.claude/flow-budget.json                WP-02  measured last
.claude/bin/test_cycle_zzzg.py          AT
.claude/flow-history.json               maintainer (last commit)
docs/architecture/0123-reused-greens.md      maintainer (archive copy), with its row in docs/architecture/README.md
```

## 4b. Existing code context

The sizes are those of main 00b86b4, and `suite` is cited where it was there; the other lines are those of the finished change.

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| How a command is run or replayed | `.claude/bin/command_log.py:260-304`, `.claude/bin/command_log.py:357-390` | the cache is keyed by the report key, the words and the tree; only a green is replayed; `by` says who asks | read |
| The identity of the tree | `.claude/bin/command_log.py:151-159`, `.claude/bin/stage.py:63-69` | a hash over `{path: sha1}`; None with no git | read |
| The build output of a result | `.claude/bin/command_log.py:221-227`, `.claude/bin/command_log.py:393-400` | git ignores it, so a result keeps its signature | read |
| A run starts with no cache | `.claude/bin/command_log.py:453-467` | the cache folder is removed | read |
| What is measured across runs | `.claude/bin/command_log.py:425-434`, `.claude/bin/command_log.py:553-597`, `.claude/bin/test_cycle_zzj.py:381-421` | `passed_before` counts what ran again; it stays | read |
| `suite` | `.claude/bin/stage.py:505-516`, `.claude/bin/stage.py:390-398`, `.claude/bin/agentic.py:720-723` | the tests command and the whole acceptance command, by `agent`; `stage.py` is at 800 lines | read |
| The commands with `{files}` | `.claude/bin/scoping.py:76-81`, `.claude/bin/verification.py:182-185` | `scoped_tests` for the tests, `acceptance.files_command` for the acceptance | read |
| The baseline | `.claude/bin/verification.py:436-443`, `.claude/bin/verification.py:636-662`, `.claude/workflows/agentic-implement.js:1527-1533` | the verify phases, no acceptance; only with no `start_wave`; `verification.py` is at 800 lines | read |
| The names of a test, the archive, the count of tests | `.claude/bin/unrun_scan.py:35`, `.claude/bin/core.py:71`, `.claude/bin/command_log.py:54-57` | `TEST_NAME_RE` holds languages that are left out here | read |
| The zones of the tests | `.claude/bin/core.py:306-309`, `.claude/bin/core.py:274-276`, `.claude/bin/core.py:142-143` | `TEST_PATH_RE` takes any file under a tests folder, a fixture too: it is not enough here | read |
| The end of a run | `.claude/workflows/agentic-implement.js:1500-1526`, `.claude/bin/pipeline_repair.py:456-487` | with `scoped_until_final`, QA closes, the full verification owed runs, and then the documentation; one that fails goes back to the loop; the workflow is at 1630 lines and 64 long ones, its limits | read |
| Tests of the reuse with a fixed tree | `.claude/bin/test_cycle_zzj.py:142-184` | `tree_key` is a double there | read |
| The old notes | `.claude/bin/test_cycle_zzp.py:336-349`, `.claude/bin/test_releases.py:18` | `upgrade_notes.py` has 697 lines of 700 | read |

## 5. Data model
- `.claude/state/cache/<sha>.green`: the last whole green of the tests or the acceptance command in this run: `{"files": {path: sha1}, "outputs", "seconds", "counted"}`, `counted` being whether its output showed that tests ran. It goes with the cache, or as soon as that command, or a part of it, ends with another code.
- `.claude/state/passed/<sha>.json`: a green of a verification or a baseline: `{"at", "seconds", "outputs"}`. It outlives the run, until that command ends with another code on the same files; the newest 40 are kept.
- A log line may have `partial` (how many test files stood for the whole command) or `earlier` (the seconds the earlier run took).
- `timings` gains `partial: {"runs", "files"}` and `earlier: {"runs", "seconds"}`, each only when there is one. A command with nothing to run counts as a run of 0 files.

## 6. Contracts between modules
```python
# .claude/bin/command_log.py
def key_of(files):  """tree_key's hash, of a {path: sha1}."""

# .claude/bin/reuse.py
def note_green(manifest, key, argv, by, tree, result):
    """Keeps a green for the two reuses; `result` has its `seconds`. A file that cannot be written or a git that fails costs nothing."""
def pass_now(manifest, key):
    """Where the pass of the whole command of that key would be, or None; asked before it or a part of it runs."""
def forget_green(manifest, key, passed=None):
    """Removes the `.green` of the whole command of that key, after any command of it that did not end with 0, and the pass that pass_now gave before it ran."""
def tests_ran(manifest, key, lines):
    """Whether a command that just ran shows that a test did."""
def earlier_pass(manifest, key, argv):
    """run_logged's result from an earlier run's green, or None."""
def partial_plan(manifest):
    """{key: the test files to run through that command's {files} form}, for every command of `suite`; None when the whole commands must run."""
def agent_suite(manifest):  # moved from stage
def whole_owed(manifest):
    """Whether a partial suite of this run stands for a whole one that nothing has run on these files since."""
```

**The green kept.** `_run_once` calls `note_green` where it stores a green in the cache, so the tree stood still and no build ran meanwhile. `note_green` reads the digest and does nothing when its `key_of` is not `tree`. It keeps the `.green` when `argv` is the whole `verify.tests` or `acceptance.command`, whoever ran it, and the pass when `by` is `verify` or `baseline` and the key is `types`, `lint` or `tests`: a build runs for what it writes. When git lists a folder (a submodule, another repository, a link to one), nothing is kept or reused: the digest does not hold its files.

**`partial_plan`** compares the tree with the `.green` of each command. It gives None when a command has no `.green`, when the build output is another one, when that green was not `counted`, when both trees are the same (the cache replays then), or when any file that differs from either:
- was deleted;
- is outside the acceptance and QA zones;
- has no name of a test file: `test_*.py`, `*_test.py`, `*.test.*` and `*.spec.*` of JavaScript and TypeScript, and `*.Tests.ps1`. In Go, Java, Kotlin and C# the files of a package share their names without an import, and the runners of Ruby and PHP load every file in one process: there, the whole runs;
- has a word of shared code in its path: `helper`, `util`, `fixture`, `double`, `fake`, `mock`, `stub`, `support`, `common`, `shared`, `base`, `setup`, `conftest`;
- is named, without its last extension, in a file that did not change, or has the name of another one: that one may use it, and a runner may refuse two files of one name. The case does not matter, nor the encoding. Markdown and `.claude/` do not count;
- is one of more than 10: each starts the runner again;
- has no command to run it: a file of the acceptance zone needs `acceptance.files_command`; one of QA's, `verify.tests` and `scoped_tests`.

Else each file goes to its command, `acceptance` or `tests`; a command with none has `[]`.

**`suite`** asks `partial_plan` once, for its two commands together:
- None: both whole commands run or replay, as today;
- a plan: each file runs by itself through its `{files}` form, since a runner may take only the first of a list. When every one ends with 0 and shows that tests ran, both commands count as passed. The output says, for each, `reused: a whole green of this run; N changed test file(s) ran`, and the log gets a line of the whole command with `cached` and `partial: N`, 0 included. When any does not, both whole commands run, as today: a red test of QA must meet the whole `tests` command, not only the acceptance one.

"Tests ran" is a line of the result that `command_log.TESTS_RAN_RE` finds, read without its colours (`COLOUR_RE`), or a test case in the report that the command just wrote (`reports.has_cases`). `_run_once` keeps it in the result as `ran`: some runners end with 0 when they take none of the files.

A command that does not end with 0, the whole one or a part of it (`acceptance` of the run's files, a scoped verify), removes the `.green` and the pass of its whole one on those files (`_run_once` calls `forget_green`): tests may fail only together, and a failure already seen must not be a green of the next run. The partial runs, and the whole ones after them, share one Bash call's time; with no partial, a whole command keeps the time it has today. After a partial that is not enough, when the seconds of the two greens no longer fit in the Bash call, `suite` runs nothing more: it removes both `.green`, says to run it again, and ends with 1.

A partial is never stored as a green of the whole command, nor as a `.green`: a verification on the same tree runs, and a second change is compared with the last whole run. It runs with the command's own report key, so it replaces the report on the disk, which each command writes again.

**The baseline.** `run_logged` asks `earlier_pass` only when `by` is `baseline`, the cache is on and this run has stored no result of its own, green or red. Once a phase of that baseline failed it is not asked: what broke it, a dependency for one, may break the others. It gives a pass of `types`, `lint` or `tests` with the same key, words and files that is at most 24 hours old and has the same build output. `architecture.md` and `docs/architecture/` are left out of those files: `/architect` writes both for each plan, and they do not change what the project's commands do. For `lint` they stay in: a linter of documents reads them. The name also holds the Python version, the system and the path of the command's program. The result has `code` 0, `seconds` 0.0, `cached` true, `lines` and `scan` empty, `report` and `names` None, and a tail that says `reused: an earlier run passed this on the same files, <N> h ago`. It is not stored in this run's cache, so the first verification runs, and its age does not start again.

`AGENTIC_NO_CACHE=1` turns both off.

**The end of the run.** A test that depends on which test files there are, or on what another one leaves in the process, is not seen by a partial. So a run that would end `OK`, or write its documentation, after a QA that ended on one owes a whole verification; one that ends `REVIEW` with no documentation does not pay for it, and its findings are open anyway:
- a partial `suite` that settles leaves a mark in the run's cache;
- the engines' last close of QA, the one with no fix cycle after it, has `--end` when the run would end `OK` or write its documentation. With the mark, and unless both whole commands are green on the files and the build output as they are, `close-stage` closes the stage as always, prints `WHOLE SUITE OWED: ...` before `RESULT: OK`, and ends with 3, so that `seq` does not open the documentation;
- the engines then do as with the verification that `scoped_until_final` leaves for the end: a full `verify`, then the documentation, or the usual path of a failed one. A result that ends with it still owed says that no full verification has passed on the final files (`NOT_VERIFIED_WHOLE`, reworded). Without that text, a 3 is still a file outside QA's zone.

## 7. Conventions
The repository's own. When in doubt, the whole command runs.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-013 · Only the changed tests run
  - Scenario: a repository with `scoped_tests` and `files_command`; `verify` green; then QA adds `qa/test_new.py`, and the test-author changes `acceptance/test_a.py`.
  - Action: `agentic.py suite`.
  - Expected: a second QA file, after it, runs both QA files, each in a call of its own. For the first `suite`, exit 0; the tests command runs once with `qa/test_new.py` and the acceptance one with `acceptance/test_a.py`; the output says what was reused; `timings.partial` is `{"runs": 2, "files": 2}`. With only the QA file, the acceptance runs nothing and `partial` is `{"runs": 2, "files": 1}`.
  - Must not: run either whole command.
  - Check: `.claude/bin/test_cycle_zzzg.py`
  - WP: WP-01

- AC-014 · In doubt, the whole suite
  - Action: the same after changing: production code; a fixture, a data file or a helper of a zone; a test outside the zones; a test that another file names, or whose name another has; a deleted test; a test in a language left out; 11 tests; a test that a part of the command already showed red; the build output; and with no `{files}` command, with no green, with a changed test that fails, after a whole run that ended red since, and with a runner that takes none of the files and ends with 0, or whose output counts nothing; and with no time left for the whole.
  - Expected: the whole commands run, and their result is the answer. With no time left, that call runs neither, says to run `suite` again and ends with 1, and the next one runs both.
  - Must not: give 0 when a whole command fails; take the acceptance command alone for a red test of QA.
  - Check: `.claude/bin/test_cycle_zzzg.py`
  - WP: WP-01

- AC-015 · A verification is never spared by them
  - Action: `verify` after a partial `suite` on the same tree; `verify` after a baseline that took an earlier green.
  - Expected: the whole commands run.
  - And: a `security` command that ends with 1 is a failed phase, as today.
  - Must not: change what a verification replays today: a whole green of this run on the same tree.
  - Check: `.claude/bin/test_cycle_zzzg.py`
  - WP: WP-01

- AC-016 · A baseline takes a recent green
  - Action: `pipeline-plan`, `verify`, `pipeline-plan` with another plan, archived too under `docs/architecture/`, `baseline`; then the same with a changed file, a pass of 25 hours ago, one with a date to come, a broken one, one whose command, or a part of it, was red since on the same files, another build output, a repository inside, a build that failed before it, the build phase, and `AGENTIC_NO_CACHE=1`.
  - Expected: `INSTALL_BIN` has the new module. The first runs no command, gives `passed` and `cached`, and `timings.earlier` counts it; each of the others runs.
  - Must not: make an old pass younger by using it; spare `verify`.
  - Check: `.claude/bin/test_cycle_zzzg.py`
  - WP: WP-01

- AC-017 · Release
  - Action: read the repository's files; `agentic.py version-check`.
  - Expected: `NOTES["2.48.0"]` has a `feat:` note for `#379` and one for `#250`; the guide has `only the changed test files`, `24 hours` and `close-stage qa ... --end`, `qa.md` has `only those test files run`, and `implement.md` names `partial`.
  - Must not: lose the note of 2.15.0; leave `plugin.json` at another version.
  - Check: `.claude/bin/test_cycle_zzzg.py`, marked `FLOW_REPO_ONLY`; `version-check`.
  - WP: WP-02

- AC-018 · A run does not end OK on a partial
  - Action: `close-stage qa QA=pass --end` with no partial, after one, after a `verify` that followed it, and after one more change; the two engines with that close owing the whole, and the verification then green, red with an owner, and red with none.
  - Expected: 0, 3 with `WHOLE SUITE OWED`, 0, 3; the full verification runs once, after QA and before the documentation; `OK`, a fix cycle, and a stop at `verification`.
  - Must not: owe it without `--end`; add a gatekeeper call to a run with no partial; differ between engines.
  - Check: `.claude/bin/test_cycle_zzzg.py`; `test_pipeline.py`; `node .claude/bin/test_workflow.mjs`
  - WP: WP-01

### Work packages

#### WP-01 · The reuse
- Wave: 1. Files: section 4. ACs: AC-013 to AC-016, AC-018.
- Patterns to mirror: `.claude/bin/command_log.py:201-209`, and `agent_suite` as main 00b86b4 has it in `stage.py`.
- Gotchas:
  - `command_log` imports `reuse` inside its functions, and `reuse` reads `command_log.STATE` and `CACHE_DIR` when called: the tests replace them;
  - `agentic.py` is at 799 lines of 800: `cmd_suite` calls `sibling("reuse")`, and `agent_suite` leaves the import of `stage`;
  - `_run_once` has a variable `kept` in its security branch;
  - the docstring of `command_log.reset` says that no result outlives its run;
  - `tree_key` is a double in `test_cycle_zzj.py`: `note_green` then keeps nothing, which is right.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_cycle_zzzg.py -k SuiteTests -k EngineTests -k BuildTests -k BaselineTests`. AC-013 to AC-015 are in `SuiteTests`, with one case in `BuildTests` and one in `BaselineTests`, AC-018 in `SuiteTests` and `EngineTests`, AC-016 in `BaselineTests` and AC-017 `ReleaseTests`.

#### WP-02 · Texts and release
- Wave: 1. Files: section 4. ACs: AC-017. It uses no code of WP-01; the budget is measured last, with both in place.
- Patterns to mirror: `.claude/bin/upgrade_notes.py:7-14`.
- Gotchas:
  - `architect.md` and `implement.md` together are at 48605 bytes of 48610: what `implement.md` gains, it must lose.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_cycle_zzzg.py -k ReleaseTests`.

```json wp-manifest
{
  "maintainer": true,
  "flow_version": "2.47.0",
  "stack": ["python"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(node .claude/bin/test_workflow.mjs:*)"],
  "acceptance": {"files": [".claude/bin/test_cycle_zzzg.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_zzzg.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": [], "codemap": null},
  "pins": {"literals": [], "untouched": [
    {"file": "acceptance/test_docs.py", "reason": "it only checks that the README links to how-it-works.md"},
    {"file": "bench/acceptance/test_acceptance_bench.py", "reason": "it reads the version from plugin.json, whatever it is"},
    {"file": "bench/test_bench.py", "reason": "it reads the version from plugin.json, whatever it is"}]},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [],
     "files": [".claude/bin/reuse.py", ".claude/bin/command_log.py", ".claude/bin/stage.py", ".claude/bin/agentic.py",
               ".claude/bin/installer.py", ".claude/bin/pipeline_repair.py", ".claude/bin/pipeline_parts.py", ".claude/workflows/agentic-implement.js",
               ".claude/bin/conformance.json", ".claude/bin/test_workflow.mjs", ".claude/bin/test_cycle_zzi.py", ".claude/bin/test_qa_recheck.py"],
     "acs": ["AC-013", "AC-014", "AC-015", "AC-016", "AC-018"],
     "mirror": [".claude/bin/command_log.py:201-209"]},
    {"id": "WP-02", "wave": 1, "depends_on": [],
     "files": [".claude/agents/qa.md", ".claude/commands/implement.md", "docs/how-it-works.md", ".claude/bin/upgrade_notes.py",
               ".claude/bin/upgrade_notes_old.py", ".claude/bin/test_cycle_zzp.py", ".claude/bin/test_releases.py",
               ".claude-plugin/plugin.json", ".claude/flow-budget.json"],
     "acs": ["AC-017"],
     "mirror": [".claude/bin/upgrade_notes.py:7-14"]}
  ]
}
```

## 9. Test strategy
The acceptance file first, red: a temporary repository (`test_agentic.Repo`) whose commands write down how they were called, driven through the command line. Then every suite as CI runs it.

## 10. Decisions
| Decision | Discarded | Why |
|---|---|---|
| Both issues | #379 alone | The user's choice, knowing that the saving across runs is not measured. |
| Only files with the name of a test | The whole test zone | The user's choice: a changed fixture may break tests that would not run again. |
| Never for a verification | There too | The user's choice: a run may not end `OK` on tests it did not run. |
| A partial that is not green runs the whole | Reporting the partial's failure | A `{files}` command may fail because it does not collect that file; the whole answers for sure, at today's cost. |
| A whole verification at the end of the run | Leaving it to the next run or CI | A run could end `OK` with the whole suite red. It costs one whole run, so what is spared is each `suite` of QA but one. |
| One plan for the two commands, all or nothing | Each command by itself | A red QA test could be left to a command that does not take it, and `suite` would give 0. |
| At most 10 changed files | No limit | Each one starts the runner again. The number is not measured. |
| 24 hours | No limit | What git does not see (a dependency, a service) changes with time. |
| The plan and its archive out of the key across runs | The whole tree | Each cycle writes another plan, so no baseline would ever match. |
| `feat:`, 2.48.0 | 2.47.1 | A new behaviour: MINOR, by design 0096. |

## 11. Risks and open questions
- **The saving of #250 is small.** A relaunch with `start_wave` has no baseline, and no baseline runs the acceptance. It helps when a cycle starts on the very files that the last one verified, and the docs written after that verification void it. `timings.earlier` will tell.
- A baseline that is green only because the earlier one was blames the packages for what the environment broke since. The first verification runs for real, so it is seen, and never hidden.
- A changed acceptance test runs only with the acceptance command. When the whole `tests` command takes that file too, with another configuration, a failure there is not seen by `suite`.
- A project whose commands read `architecture.md` or its archive may get a baseline that they would change.
- **The saving of #379 is one whole run for each `suite` of QA, less the one at the end.** With a single `suite`, nothing is spared, but the time moves from QA to the flow.
- Python and JavaScript runners may load every file in one process too. They are taken because a file uses another one by its name, which is searched.
- A test file that changes the process (a global it sets) may break others that do not run again: the order of tests in one process is not checked.
- QA's red tests that show a defect make the partial fail, so the whole suite runs, as today.
- In the fallback mode QA writes `qa/report.md`: a `suite` after it runs whole.
- A test whose name is mentioned in a comment of another one runs the whole suite too.
- Rollback: revert the commit.

## Annex A · Conflict scan
| Pair or package | What each assumes | Ruling |
|---|---|---|
| WP-01 · WP-02 | the guide and `qa.md` describe `suite` | section 6 is the text they follow |
| WP-01 | `stage.agent_suite` moves | only `agentic.py` calls it |
| WP-02 | `test_cycle_zzp.py` pins the keys of the old notes | it owns that test, and adds 2.15.0 |

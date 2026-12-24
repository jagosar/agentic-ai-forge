# Architecture: a wave that breaks what an earlier wave left working is told before the next one opens, and its owners fix it there (issue 370; agentic-flow 2.46.6)
Type: fix · Size: standard

Executed by hand by the maintainer, tests first: each test of `.claude/bin/test_cycle_zzzd.py` that tells the new behaviour fails on main 187b4b4. Written with Opus 5.6, the model the user confirmed.

## 1. Goal
`close-stage N` judges ownership and states. It compiles nothing, so a wave closes `OK` although a package broke the unit tests of an earlier wave. The first whole gate runs inside a later wave, by a package that owns neither file: it ends `BLOCKED` and the run stops before verification, review and QA. In the reported run a person finished by hand, with no fix cycle.

After each wave that has another behind it, the flow must run the project's own cheap phases, tell which packages of the closed waves own what broke, and send it to them before the next wave opens.

Reproduction: a Go module where `pages_test.go` imports `testutil`, `testutil` imports `nav`, and wave 2 makes `nav` import `pages`. With go 1.24.7: `go build ./...` exits 0. `go vet ./...`, which is the `types` command of the flow's Go rules, exits 1 with `imports example.com/m/pages from nav.go: import cycle not allowed in test`. In the flow, `close-stage` of that wave prints `RESULT: OK` and opens the next one.

## 2. Scope

### Included
- `agentic.py after-wave N`: `build`, `types` and `lint` of the manifest and, with `scoped_tests`, the tests of the packages of the closed waves.
- Both engines: the check between two waves, and a fix cycle for the owners when it fails.
- The result: what each check said.

### Excluded (non-goals)
- A package that ends `BLOCKED` on another package's files (the issue's second idea): the user left it out, since with the check the reported case does not get there.
- The last wave, and the waves of a fix cycle: a verification follows them.
- A new command in the manifest for this: the phases are already declared.
- Acceptance tests: until the last wave they may not even compile.

## 3. Stack
Python 3.9+ standard library and `unittest`; the workflow script in JavaScript. Go, in one test only, when it is installed.

## 4. Repository structure
```
.claude/bin/after_wave.py               WP-01  new: the command, whose failure it is
.claude/bin/agentic.py                  WP-01  the command `after-wave`
.claude/bin/launch.py                   WP-01  SEQ_COMMANDS; `after_wave` in pipeline-plan
.claude/bin/installer.py                WP-01  INSTALL_BIN
.claude/bin/pipeline.py                 WP-01  run_waves asks for the check
.claude/bin/pipeline_repair.py          WP-01  wave_checked, forget_verified, verify_tail
.claude/bin/pipeline_parts.py           WP-01  the texts
.claude/bin/build_output.py             WP-01  stage_opened leaves out the fix of a check
.claude/bin/test_definitions.py         maintainer (outside the run)  the number of commands; the form of the schemas
.claude/bin/run_history.py              WP-01  STOP_TABLE knows the stop
.claude/workflows/agentic-implement.js  WP-01  the same
docs/how-it-works.md                    WP-01  the check between waves
.claude/bin/upgrade_notes.py            WP-01  notes of 2.46.6
.claude-plugin/plugin.json              WP-01  2.46.6
.claude/flow-budget.json                WP-01  measured
.claude/bin/test_cycle_zzzd.py          AT
.claude/bin/conformance.json, test_pipeline.py, test_workflow.mjs   maintainer (outside the run)  scenarios and one compared key
.claude/flow-history.json               maintainer (last commit)
docs/architecture/0120-after-wave.md    maintainer (archive copy), with its row in docs/architecture/README.md
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| The close of a wave | `.claude/bin/stage.py:571-630` | ownership and states; acceptance only with `--expect` | read |
| The waves in both engines | `.claude/bin/pipeline.py:404-448`, `.claude/workflows/agentic-implement.js:805-833` | the close and the next opening travel in one `seq`, which stops at the first failure; a repaired wave opens the next one apart | read |
| A phase, and its status against the baseline | `.claude/bin/verification.py:436-443`, `.claude/bin/verification.py:664-673`, `.claude/bin/verification.py:730-756` | `pre-existing failure` does not block; the new failures only stay in `_scan` | read |
| Whose a failure is | `.claude/bin/verification.py:488-506`, `.claude/bin/verification.py:508-519` | by path; `by_criteria=False` leaves the criteria out | read |
| Paths written whole | `.claude/bin/path_forms.py:115-139` | a bare file name stays bare: `from nav.go` names nobody | read |
| A command without acceptance that reports phases | `.claude/bin/verify_rest.py:27-37`, `.claude/bin/verify_rest.py:50-65` | the module to mirror | read |
| The tests of some packages | `.claude/bin/scoping.py:51-73`, `.claude/bin/scoping.py:76-81` | `previous={}` leaves out what the last verify named | read |
| A failed verification becomes a fix cycle | `.claude/bin/pipeline.py:218-233`, `.claude/bin/pipeline.py:190-198`, `.claude/bin/pipeline.py:450-473` | one defect for each suspect; the limit, the stuck packages and the budget are already there | read |
| What follows a fix cycle | `.claude/bin/pipeline_repair.py:676-688` | the verification, the review's opening behind it | read |
| The calls a cycle needs | `.claude/bin/pipeline.py:512-519`, `.claude/bin/pipeline_repair.py:243-252` | the first does not count the waves still to come; the second does | read |
| What a verification that passes clears | `.claude/bin/pipeline_repair.py:419-427` | the stuck packages and the items of a verification | read |
| Where a stopped run starts again | `.claude/commands/implement.md:35` | the wave after the last one the ledger shows as closed | read |

## 5. Data model
- `pipeline-plan` gains `after_wave`: true when the plan has more than one wave and `verify` has `build`, `types` or `lint`, or the manifest has `scoped_tests`.
- `after-wave` prints, and writes whole to `.claude/state/runs/after-wave.json`: `{"ok", "wave", "blocking": [phase], "suspects": {<WP>: {"phases", "files", "acs": [], "lines"}}, "phases": [{"name", "status", "failing_lines", "timed_out"}], "noted": [line], "unchecked": [phase]}`. Exit 0, or 3 when it is not ok.
- The run's result gains `wave_checks`: `[{"wave", "ok", "blocking", "noted", "unchecked"}]`, one for each check that answered.

## 6. Contracts between modules
```python
# .claude/bin/after_wave.py
def applies(manifest):
    """Whether pipeline-plan asks for the check: section 5."""
def check(manifest, wave):
    """`agentic.py after-wave N`: section 5. Prints and exits."""

# .claude/bin/pipeline_repair.py, RepairMixin (JS: waveChecked, forgetVerified)
def wave_checked(self, wave, following):
    """The check after `wave`, before `following` opens: None when it passes, at once or after its fixes; else the
    stop. In both cases self.checking is None again."""
```

**What runs.** `check` runs `build`, `types` and `lint`, in that order, those that the manifest has. Then, with `scoped_tests` and when `build` did not fail, that command over the test files that the packages of the waves up to N own (none: it does not run). That phase is named `tests`, so it is compared with the baseline's. Each is classified against the baseline, as `verify` does. No phase cuts the next one.

**Whose it is.** Of each phase that is `regression` or `fails`, `check` reads in `_scan` only the lines that have the form of a finding, and takes from each the file at fault, whole (a bare name too when exactly one file of the repository has it):

| Form | Example |
|---|---|
| the file and its position first; one further in needs the word `error` after the position, but in `tests` | `src/a.go:3:2: undefined: x`, `src/a.ts(3,4): error TS1: x`, `vet: ./a.go:3:1: x`, `[ERROR] A.java:[3,4] x` |
| ` --> file:line`, with the line before it, unless that one is a warning or a note | rustc, ruff |
| a file alone on its line; with lines under it, one finding for each that says `line:column  error` | eslint, `gofmt -l` |
| indented under a line that begins by `[ERROR]` | esbuild |
| `FAILED`, `FAIL`, `ERROR`, `Error compiling` or `Would reformat:` and the file, with one label between them at most | pytest, jest, vitest, webpack, compileall, ruff format |
| `FAILED <name> [<file>]` and `at <file>` | the flow's own lines of an XML report |
| the first file of the repository in a Python traceback | unittest |
| `imports x from file.go`, all the steps of a cycle together | `go vet` |

A warning, a note or a hint, told by the word right after the position, is no finding. A finding blames the packages of waves 1 to N that own its file, but:
- none when the file, one of the cycle's or one that the text names is of the acceptance or QA zones or of a package of a later wave: that code may not be written yet;
- none when, in `lint`, it is code that nobody uses (`never used`, `is unused`, `unused import`...): a later wave may use it.

A phase blocks when a finding blames somebody. Those packages are its suspects, all of them, as in a verification; their `lines` are the findings, written `<phase>: <text>` as `own_lines` does, since `verification_evidence` reads no other form, 10 at most for each phase. A red phase that blames none does not block: its lines, 10 at most, go to `noted`, the run goes on and the final verification decides. A phase cut by time, or whose command could not run (124, 126, 127), goes to `unchecked` and does not block, as do the tests that a failed build left out. Nothing red is silent: a phase that also failed at the baseline, with no failure recognised as new, and one that printed nothing, have a line of their own in `noted`.

**The opening of a fix.** `build_output.stage_opened` takes the first wave a run opens for where the run starts. In a relaunch, the fix of a check opens an earlier one first: `is_fixing(wave)` tells it apart (the last check of this run was after that wave or a later one), and then nothing is recorded.

**The engines.** With `plan.after_wave`, and outside a fix cycle, each wave that has an earlier one in the plan is opened only after `wave_checked(<the wave before it>, <this wave>)`, a `seq` of its own (`after-wave N`), with a whole Bash call for its commands. The close of a wave then travels alone, without the next opening. So a repaired wave and a run relaunched with `start_wave` get the check too. Without `plan.after_wave` nothing changes.

`wave_checked` records each answer in `wave_checks`. When the answer is lost or cannot be read, the run stops at `wave N+1` with `LOST`. When the check fails, the defects of `verification_defects` go through `split_by_limit`, and a `fix_cycle` runs. While it does, `self.checking` is N, and `verify_tail` runs `after-wave N` in place of the verification and forgets `scope_next`. `cycle_cost` adds the packages this run launches after `checking` (`first_wave_only`). Each attempt counts for `max_fix_cycles`, as any other. It repeats with the new answer, and ends:
- when the check passes after a fix: `forget_verified` clears what the failure left pending, the phase shown is "Waves" again, and the wave opens;
- when no package is eligible: the run stops at `wave N+1` with `WAVE_CHECK_FAILED` (new): `the wave was not opened: after wave {n} these phases fail and nobody in the run could fix them: {phases}`, the phases joined by `, `. The findings are pending. A relaunch begins at N+1, and checks N first;
- when the fix cycle stops: with its stop, as after a verification.

`forget_verified` in JavaScript becomes a function: today it is written inside the loop.

## 7. Conventions
The repository's own. Both engines give the same texts.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-013 · The check says who broke what
  - Scenario: a plan of three waves; a phase that passed at the baseline prints, after wave 2, a line with a file of WP-01 (wave 1).
  - Action: `agentic.py after-wave 2`.
  - Expected: exit 3; `suspects` has WP-01 with the phase and its line. With Go installed, the reproduction of section 1 names the packages of `pages_test.go`, `h.go` and `nav.go`.
  - Must not: block for a failure of the baseline, for lines that name only the acceptance or QA zones, a later wave or a warning, or for a phase cut by time; call any of those a pass (they are in `noted` or `unchecked`).
  - Check: `.claude/bin/test_cycle_zzzd.py`
  - WP: WP-01

- AC-014 · The tests of the closed waves
  - Action: `after-wave 1` with `scoped_tests`.
  - Expected: the command gets the test files of wave 1 and no other.
  - Must not: run it without test files, or after a build that failed; run the whole suite.
  - Check: `.claude/bin/test_cycle_zzzd.py`
  - WP: WP-01

- AC-015 · The owners fix it before the next wave
  - Action: runs in both engines: a check that passes; one that fails once; one that never passes; one whose package answers `BLOCKED`; one after a repaired wave; a run relaunched with `start_wave`; an answer that is lost, first and after a fix; `scoped_until_final`; a plan without `after_wave`; one that fails with a budget of agent calls that does not reach.
  - Expected: `after-wave 1` comes after `close-stage 1` and before `open-stage 2`; the fix is `implementer:WP-01 (fix)`, before the packages of wave 2; with a fix that works the run ends `OK` with nothing pending; with none it stops at `wave 2` with the text of section 6.
  - Must not: check after the last wave or in a fix cycle; run `verify` between two waves; open the next wave with the check red; change the gates of a plan without `after_wave`.
  - Check: `.claude/bin/test_cycle_zzzd.py`, and the comparison of the two engines.
  - WP: WP-01

- AC-016 · Release
  - Action: read the repository's files; `agentic.py version-check`; `pipeline-plan`.
  - Expected: `NOTES["2.46.6"]` has a `fix:` note for `#370` and no `feat:`; the guide names `after-wave`; `after_wave` is in `INSTALL_BIN` and `SEQ_COMMANDS`; the stop has a code of its own.
  - Must not: leave `plugin.json` at another version, or raise the two large prompts.
  - Check: `.claude/bin/test_cycle_zzzd.py`, marked `FLOW_REPO_ONLY`; `version-check`.
  - WP: WP-01

### Work packages

#### WP-01 · The check between two waves
- Wave: 1. Files: section 4. ACs: AC-013 to AC-016.
- Patterns to mirror: `.claude/bin/verify_rest.py:50-65`, `.claude/bin/pipeline_repair.py:169-199`.
- Gotchas:
  - the JS is at its 1630 lines and 64 long ones: what goes in is paid for there; `pipeline.py` is at 798 of 800 and `verification.py` at 800;
  - `launch.py` is at 800 lines too;
  - `scoped_selection` reads `verify.json` when `previous` is None: the check passes `{}`;
  - `check-wave` already exists (the fallback's ownership check): hence `after-wave`;
  - the name of the command does not begin by `verify`: the simulated engines give those the scenario's answers.
- Validation: `python3 -m unittest discover -s .claude/bin -p "test_*.py"`, `-s acceptance`, `-s qa`, `-s bench`, `-s bench/acceptance` (these two by hand and in CI), `node .claude/bin/test_workflow.mjs`, `python3 .claude/bin/agentic.py quality`, `python3 .claude/shared/shared_texts.py --check`.

```json wp-manifest
{
  "maintainer": true,
  "flow_version": "2.46.5",
  "stack": ["python", "typescript"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(node .claude/bin/test_workflow.mjs:*)"],
  "acceptance": {"files": [".claude/bin/test_cycle_zzzd.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_zzzd.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": [], "codemap": null},
  "pins": {"literals": [], "untouched": [
    {"file": "acceptance/test_docs.py", "reason": "it only checks that the README links to how-it-works.md"},
    {"file": "bench/acceptance/test_acceptance_bench.py", "reason": "it reads the version from plugin.json, whatever it is"},
    {"file": "bench/test_bench.py", "reason": "it reads the version from plugin.json, whatever it is"}]},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [],
     "files": [".claude/bin/after_wave.py", ".claude/bin/build_output.py", ".claude/bin/agentic.py", ".claude/bin/launch.py", ".claude/bin/installer.py",
               ".claude/bin/pipeline.py", ".claude/bin/pipeline_repair.py", ".claude/bin/pipeline_parts.py",
               ".claude/bin/run_history.py", ".claude/workflows/agentic-implement.js", "docs/how-it-works.md",
               ".claude/bin/upgrade_notes.py", ".claude-plugin/plugin.json", ".claude/flow-budget.json"],
     "acs": ["AC-013", "AC-014", "AC-015", "AC-016"],
     "mirror": [".claude/bin/verify_rest.py:50-65", ".claude/bin/pipeline_repair.py:169-199"]}
  ]
}
```

## 9. Test strategy
The acceptance file first, red: a temporary repository (`test_agentic.Repo`) whose phases print what each case needs, the Go case when `go` is on the path, and conformance scenarios for the engines. Then every suite as CI runs it.

## 10. Decisions
| Decision | Discarded | Why |
|---|---|---|
| Build, types, lint and the scoped tests of the closed waves | Only the first three | The user's choice: without a types phase the first three find almost nothing in Python or JavaScript. |
| A fix cycle at once | Stopping the run | The user's choice: a failed verification already does that, and the attempts have the same limit. |
| Every package named gets it | Only the wave that has just closed | As in a verification. In the reported case the fix was in the earlier wave's test. |
| A failure nobody of a closed wave is named in does not block | Blaming the wave that closed | Between two waves, code may wait for a later one: a wrong stop costs more than a late one. The final verification judges it. |
| The check goes before the opening of the next wave, in its own call | In the call that closes the wave | A relaunch and a repaired wave get it too, and its commands have a whole Bash call. |
| Only the known forms of a finding blame | Every line that names a file, but for exceptions | It was built first: two reviews found notes, warnings and locations that blamed a package that broke nothing, and each exception hid a real error. A miss costs what it costs today; a wrong blame can stop the run. |
| A command of its own | `verify` with an option | Its answer has no acceptance and decides nothing about the end; the last verify's record stays as it is. |
| Hypotheses tried | | (1) `go build` finds it: no, exit 0. (2) `go vet` finds it: yes, exit 1. (3) The files it prints name their owners: only once their bare names are looked up. |

## 11. Risks and open questions
- `noted` and `unchecked` are in the result and in `after-wave.json`, and no prompt presents them: the final verification runs the same phases and says what is left.
- Each wave but the first costs one more gatekeeper call.
- When a fix cycle of the check stops, the wave it was fixing is `REVIEW` in the ledger, as after any fix cycle that stops: the relaunch begins there.
- The time each check adds is not measured in a real project. `scoped_tests` grows with each wave.
- A project without `build`, `types`, `lint` or `scoped_tests` has no check, and one whose types phase leaves the tests out does not see them.
- A signature that wave 1 changes on purpose and wave 2 adapts is not blamed only when the tool names the file of wave 2. A test of wave 1 that goes through that file fails and blocks.
- A tool that prints its findings in another form blames nobody: the check notes it, and the final verification finds it, as before this change.
- A phase that was red at the baseline hides a new failure whose line has no word of failure, such as a Go import cycle: as in `verify`.
- An attempt spent here is one less after the final verification.
- Several files with the same bare name (`main.go`) name nobody.
- Rollback: revert the commit.

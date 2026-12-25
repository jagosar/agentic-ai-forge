# Architecture: a plan that asks a package for a command the hook refuses is told before the run, and the feedback report says why a run was blocked (issues 375 and 376; agentic-flow 2.47.0)
Type: change · Size: standard

Executed by hand by the maintainer, tests first: each test of `.claude/bin/test_cycle_zzzf.py` that tells the new behaviour fails on main 97c73f8. Written with Opus 5.6, the model the user confirmed.

## 1. Goal
- **#375:** the hook refuses a package the whole test command and the whole acceptance command (designs 0037 and 0044). A plan can still ask for them: `validate` accepts it, the plan-reviewer does not look, and the package ends `BLOCKED` after a whole wave was paid. The plan must be refused before the run, with what to write in its place.
- **#376:** the local feedback report and the public issue made from it carry the code of a stop (`wave-blocked`, `gatekeeper-lost`) and not why. Seven reports of one project needed a question to the project. The reason must be in both, in words of a closed list, and never in the agent's.

## 2. Scope

### Included
- `validate`: a package's validation command that the hook refuses in a wave is an error; the same command elsewhere in the package's block is a warning.
- One place that says what the hook refuses, for the hook and for `validate`.
- plan-reviewer: a step that needs those commands without writing them.
- The feedback report: why each package was not done, what the close of the wave refused, and how a gatekeeper's answer was lost.
- The public issue: the same three.
- `close-stage`: a line with what was not done.

### Excluded (non-goals)
- What the hook refuses: it does not change.
- The criteria's `Check` lines: the test-author and the flow run them.
- Free text of an agent, a path, a package's id or a criterion in a report.
- Issues sent by an earlier version: they are read as before.
- #250, the cost of acceptance: the next package of the roadmap.

## 3. Stack
Python 3.9+ standard library and `unittest`; the prompt of one agent.

## 4. Repository structure
```
.claude/bin/wave_commands.py            WP-01  new: what the hook refuses a package, in a command and in a plan
.claude/bin/guardrail.py                WP-01  whole_suite_rule asks it
.claude/bin/plan_rules.py               WP-01  RULES_SINCE gains "commands"
.claude/bin/agentic.py                  WP-01  validate
.claude/bin/installer.py                WP-01  INSTALL_BIN
.claude/agents/plan-reviewer.md         WP-01  item 7
.claude/bin/stop_reasons.py             WP-02  new: why, in closed words
.claude/bin/stage.py                    WP-02  close-stage says what was not done
.claude/bin/feedback.py                 WP-02  "why" in the report
.claude/bin/feedback_issue.py           WP-02  three fields more
docs/how-it-works.md                    WP-02  both
docs/how-to/feedback.md                 WP-02  what is sent
.claude/bin/upgrade_notes.py            WP-02  notes of 2.47.0
.claude-plugin/plugin.json              WP-02  2.47.0
.claude/flow-budget.json                WP-02  measured
.claude/bin/test_cycle_zzzf.py          AT
.claude/flow-history.json               maintainer (last commit)
docs/architecture/0122-plan-and-reasons.md   maintainer (archive copy), with its row in docs/architecture/README.md
```

## 4b. Existing code context

The sizes are those of main 97c73f8; the lines, those of the finished change.

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| What the hook refuses | `.claude/bin/guardrail.py:376-384`, `.claude/bin/guardrail.py:386-413` | the words up to the first shell operator are compared whole with `verify.tests`, `acceptance.command` and `agentic.py acceptance --all`; a selection is never judged; the file is at 800 lines | read |
| Who may not build | `.claude/bin/stage.py:458-467` | with `acceptance.build.by`, a package of the builder's wave or before | read |
| A package's validation commands | `.claude/bin/plan_text.py:111-125`, `.claude/bin/plan_text.py:128-130` | the commands in backticks on its `Validation:` lines, in section 8 | read |
| A rule that binds only new plans | `.claude/bin/plan_rules.py:12-24`, `.claude/bin/plan_rules.py:82-84`, `.claude/bin/agentic.py:270-285` | an error, but a warning for a plan written before it; a finished plan's are warnings | read |
| The closed words of a report | `.claude/bin/feedback.py:26-62`, `.claude/bin/feedback.py:247-255` | a report with any other word is not written | read |
| A stop is known by its opening words | `.claude/bin/run_history.py:20-52` | a table of the engines' own texts | read |
| Why an answer was lost | `.claude/workflows/agentic-implement.js:445-447`, `.claude/workflows/agentic-implement.js:95`, `.claude/workflows/agentic-implement.js:109`, `.claude/workflows/agentic-implement.js:124-127` | `LOST (<cause>)`; the causes have `the gatekeeper refused the command twice`, `the saved result was not this call's` or `the saved one could not be read either`; the fallback gives none | read |
| How the hook refuses a command | `.claude/bin/guardrail.py:32-34`, `.claude/bin/guardrail.py:386-413`, `.claude/bin/guardrail.py:415-424`, `.claude/bin/guardrail.py:426-449`, `.claude/bin/guardrail.py:297-314`, `.claude/bin/core.py:279-280`, `.claude/bin/gate_guard.py:22`, `.claude/bin/gate_guard.py:77` | `command blocked,`; `this command writes <path>, which is outside your zone` or `is not written by any agent`; `characters cannot be checked: split it`; `bypassing git hooks (`; `freeing a claim is for the main thread`; `run the flow's commands (agentic.py) in the foreground`; `this exact command already ran in this call`; `Your shell is in <folder>, not the repository root` | read |
| What a stage leaves in the result | `.claude/workflows/agentic-implement.js:823`, `.claude/workflows/agentic-implement.js:902`, `.claude/bin/pipeline.py:425-426` | `{stage, ok, check}`: `check` is the output of its close, or null; a repaired close adds an entry that is ok after the red one | read |
| What the flow prints at a close | `.claude/bin/stage.py:267`, `.claude/bin/stage.py:276`, `.claude/bin/stage.py:280`, `.claude/bin/stage.py:288`, `.claude/bin/stage.py:610` | the five marks of section 6 | read |
| The public form | `.claude/bin/feedback_issue.py:113-133`, `.claude/bin/feedback_issue.py:140-154` | every key once and in order, each value checked | read |
| Tests that pin what changes | `.claude/bin/test_cycle_zzn.py:36-50`, `.claude/bin/test_cycle_zzn.py:77-86` | the fields are those of `FIELDS`, and read back | read |

## 5. Data model
The feedback report gains `why`, null for a run that ended `OK`:
```
{"blocked": {<said>: {<about>: n}} or null, "close": [<word>] or null, "lost": <word> or null}
```
- `said`: `acceptance`, `design`, `flaky` (the blocker's `in`), `unsaid` (it has none of them), `missing context` (`NEEDS_CONTEXT`), `no report` (null, or no object). `blocked` is null when no package is a reason (section 6).
- `about`: `refused command`, `another package`, `test zone`, `nobody`, `own files`, `no file`, `other`: the first that applies, in the order of section 6.
- `close`: `outside zone`, `git changed`, `hook silent`, `content not allowed`, `no state`, `no answer`.
- `lost`: `refused`, `not saved`, `unreadable`, `timed out`, `no reply`.

## 6. Contracts between modules
```python
# .claude/bin/wave_commands.py
AGENT_ACCEPTANCE = "python3 .claude/bin/agentic.py acceptance"   # moved from guardrail
def head(command):
    """The words of a command up to its first shell operator. ValueError when it cannot be split."""
def refused(manifest, words):
    """"tests" or "acceptance" when a package may not run those words in a wave, else None."""
def plan_findings(manifest, text):
    """(errors, warnings) of a plan: each package's commands in backticks that the hook would refuse it."""

# .claude/bin/stop_reasons.py
def not_done(marks):
    """The line of close-stage, from its [(id, state)]: "WP-01=blocker"."""
def why(result, manifest):
    """Section 5's object, or None for a run that ended OK. The manifest may be None. Never raises."""
```

**What is refused.** `refused` gives `tests` for the words of `verify.tests`, and `acceptance` for those of `acceptance.command` or `agentic.py acceptance --all`. `whole_suite_rule` uses it for the packages and the test-author; its texts do not change.

A command that `head` cannot split is skipped, as the hook does.

**The plan.** For each package's block of section 8, `plan_findings` reads the commands in backticks, and each line of a fence that is under a `Validation:` line or comes right after it. Any other fence is left out, the manifest's too. One that `refused` names, or that is `verify.build` when `build_waits` holds for the package, gives a finding (new):
- `<WP>'s validation asks for `<command>`, which the hook refuses in a wave: <instead>`, on a `Validation:` line or on the lines under it that are indented further;
- `<WP> names `<command>`, which the hook refuses in a wave: if it is a step of the package, <instead>`, in any other line, once for each command.

`<instead>` is `name its own tests (a file or a selection); the whole suite runs at verification` for `tests`, `name `python3 .claude/bin/agentic.py acceptance`, which runs the acceptance tests of this run` for `acceptance`, and `leave it out: <builder> builds the output, and the flow after it` for `build`.

The first ones are errors, by the dated rule `commands` of 2.47.0: a plan written before only gets a warning. A finished plan too. The others are warnings. A plan with `"maintainer": true` gets none: a person runs it by hand, with no hook.

**plan-reviewer, item 7** gains: a package's step that needs the whole test suite or all the acceptance tests to finish, also when it names no command, is critical: the hook refuses both in a wave; its own tests and `agentic.py acceptance` are what it can run.

**What was not done.** `close-stage` prints, before `RESULT:`, `NOT DONE: <ID>=<state> ...` with each mark that is neither `done` nor `pass`, and nothing when there is none (new).

**Why a package was not done.** The last report of a package stays in the result when the run went on without it (a flaky claim, a part handed over, repaired tests, a blocked fix), so a report alone is no reason. `why` counts the packages that are not done and that:
- in a `wave-blocked` or a `fix-blocked`, the `NOT DONE` line of the last close names. When that close is green, the stop is a repair of the acceptance tests that the budget cannot pay: then those blocked by them and in no `acceptance_repairs` row, or all of them when each has one;
- in an `acceptance-not-repaired`, the last row of `acceptance_repairs` names;
- in any run, have a `blocked fix` in `pending`.

`about` reads the text of the blocker (`missing` and `options`), and of `missing_context`:
- `refused command` when it has the hook's own words for a command it refuses, not only the suite: `command blocked,`, `this command writes <path>, which is outside your zone`, and the others that section 4b lists. It needs no plan;
- `other` when the plan cannot be read, since nobody knows whose a file is;
- else by the files it names, whole paths of the repository or of the plan: one that another package owns; one of the acceptance or QA zones; one of the repository in no zone at all (what git ignores, such as an installed dependency, is not one), or a missing one in a folder at the root that exists; one of its own;
- `no file` when it names none. `architecture.md` and `.claude/bin/agentic.py` do not count, since a blocker only cites them; only files of the documentation give `other`.

`close` reads the `check` of the last entry of `stages`, and only when that entry is not ok: a red close that a repair fixed is followed by a green one, and is no reason. It looks for the flow's own marks: `OUTSIDE OWNERSHIP`, `git state changed during the stage`, `GUARDRAIL HOOK SAW NO FLOW AGENT`, `CONTENT NOT ALLOWED` and `no state given`. An output with none of them and no `RESULT:` is `no answer`: the close timed out or died, or its reply was lost. The baseline is no close. `lost` is only for the stop `gatekeeper-lost`: `refused`, `not saved` or `unreadable` by the three texts of section 4b in the detail, else `timed out` when the last entry of `gate_timeouts` is `prepare` or an `after-wave`, whose timeout ends the run, else `no reply`.

**The public issue** gains, after `pending`: `blocked` (`<said>/<about>`, sorted, joined by `, `), `close` and `lost`, `none` when there is nothing. A text without those three last lines is of an earlier version: it is read, and they are `none`. A text with only some of them is refused.

## 7. Conventions
The repository's own. Only words of section 5 leave `stop_reasons`: what an agent wrote is read there and dropped.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-013 · The plan is refused before the run
  - Scenario: a plan of 2.47.0 whose WP-01 has `Validation: ` and the whole test command.
  - Action: `agentic.py validate`; the same with the whole acceptance command, `python3 .claude/bin/agentic.py acceptance --all`, and the build of a package that waits for its builder; in backticks, and in a fence under the line or right after it.
  - Expected: exit 1, with the package, the command and what to write instead.
  - Must not: refuse a file or a selection of the tests, `agentic.py acceptance`, a plan with `flow_version` 2.46.7 (a warning), a finished plan or one of the maintainer; warn of a criterion's `Check`.
  - Check: `.claude/bin/test_cycle_zzzf.py`
  - WP: WP-01

- AC-014 · The hook and validate agree
  - Action: each command of a table (the tests, the acceptance, the build, and selections of them), to the hook as WP-01 and to `validate` in its plan.
  - Expected: with no build recorded, the hook refuses exactly those that `validate` refuses.
  - Must not: change a text of the hook; fail on a command with an unbalanced quote; leave either new module out of `INSTALL_BIN`.
  - Check: `.claude/bin/test_cycle_zzzf.py`; `test_faster_runs.py` and `test_cycle_d.py` as they are.
  - WP: WP-01

- AC-015 · The report says why
  - Action: the report of a result with: a package blocked by a file of another one, by the acceptance tests, with no reason, with the hook's refusal; one without a report; a close that found files outside; each cause of a lost answer; a close with no answer; tests that could not be repaired, or that the budget cannot pay; a `blocked fix` in a run that stopped for something else.
  - Expected: the words of section 5.
  - And: `close-stage` with a package that is not done prints its `NOT DONE` line.
  - Must not: hold a path, an id or a word of the agent; fail on an ill-typed result or with no plan; give `close` for a red close that was repaired before a later stop, or `blocked` for a package that the run went on without; have a `why` when the run ended `OK`.
  - Check: `.claude/bin/test_cycle_zzzf.py`
  - WP: WP-02

- AC-016 · The public issue too
  - Action: `public`, `render`, `read_issue` of that report; `read_issue` of a text of 2.46.7.
  - Expected: the three fields, and they read back; the old text is `ok`, with the three as `none`.
  - Must not: accept a word outside the lists, or a text that lacks only one or two of the three; make a link over `URL_MAX`, even with every word of the `stack`, `acted`, `pending`, `blocked` and `close` lists.
  - Check: `.claude/bin/test_cycle_zzzf.py`
  - WP: WP-02

- AC-017 · Release
  - Action: read the repository's files; `agentic.py version-check`.
  - Expected: `NOTES["2.47.0"]` has a `feat:` note for `#375` and one for `#376`; `docs/how-it-works.md` says both; `docs/how-to/feedback.md` says that the reason is sent, and in what words.
  - Must not: leave `plugin.json` at another version.
  - Check: `.claude/bin/test_cycle_zzzf.py`, marked `FLOW_REPO_ONLY`; `version-check`.
  - WP: WP-02

### Work packages

#### WP-01 · The commands of a plan
- Wave: 1. Files: section 4. ACs: AC-013, AC-014.
- Patterns to mirror: `.claude/bin/plan_text.py:111-125`, `.claude/bin/plan_rules.py:82-84`.
- Gotchas:
  - `guardrail.py` is at 800 lines, and the hook must not load `brief` or `plan_text`: `plan_findings` imports them inside;
  - `agentic.py` is at 795 lines of 800: only an import and `dated_plan_findings` change;
  - a validation line may hold several commands, and one with an operator is judged by its first part, as the hook does.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_cycle_zzzf.py`.

#### WP-02 · Why
- Wave: 1. Files: section 4. ACs: AC-015 to AC-017. It uses no code of WP-01; the budget is measured last, with both in place.
- Patterns to mirror: `.claude/bin/run_history.py:20-52`, `.claude/bin/feedback.py:162-165`.
- Gotchas:
  - `problems` refuses a key that is no known word: the new words go in `WORDS`;
  - `stage.py` is at 800 lines, and `close_stage` at its 60;
  - `upgrade_notes.py` is at 690 lines, and `.claude/bin/test_cycle_zzp.py:349` allows 700: the two notes take 8;
  - the tests build `stages` with `check`, as the engines do;
  - a result saved by hand may have any type anywhere.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_cycle_zzzf.py`.

```json wp-manifest
{
  "maintainer": true,
  "flow_version": "2.46.7",
  "stack": ["python"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(node .claude/bin/test_workflow.mjs:*)"],
  "acceptance": {"files": [".claude/bin/test_cycle_zzzf.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_zzzf.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": [], "codemap": null},
  "pins": {"literals": [], "untouched": [
    {"file": "acceptance/test_docs.py", "reason": "it only checks that the README links to how-it-works.md"},
    {"file": "bench/acceptance/test_acceptance_bench.py", "reason": "it reads the version from plugin.json, whatever it is"},
    {"file": "bench/test_bench.py", "reason": "it reads the version from plugin.json, whatever it is"}]},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [],
     "files": [".claude/bin/wave_commands.py", ".claude/bin/guardrail.py", ".claude/bin/plan_rules.py", ".claude/bin/agentic.py",
               ".claude/bin/installer.py", ".claude/agents/plan-reviewer.md"],
     "acs": ["AC-013", "AC-014"],
     "mirror": [".claude/bin/plan_text.py:111-125", ".claude/bin/plan_rules.py:82-84"]},
    {"id": "WP-02", "wave": 1, "depends_on": [],
     "files": [".claude/bin/stop_reasons.py", ".claude/bin/stage.py", ".claude/bin/feedback.py", ".claude/bin/feedback_issue.py", "docs/how-it-works.md",
               "docs/how-to/feedback.md",
               ".claude/bin/upgrade_notes.py", ".claude-plugin/plugin.json", ".claude/flow-budget.json"],
     "acs": ["AC-015", "AC-016", "AC-017"],
     "mirror": [".claude/bin/run_history.py:20-52", ".claude/bin/feedback.py:162-165"]}
  ]
}
```

## 9. Test strategy
The acceptance file first, red: `validate` and the hook in a temporary repository (`test_agentic.Repo`), and built results for the report. Then every suite as CI runs it.

## 10. Decisions
| Decision | Discarded | Why |
|---|---|---|
| An error on a validation line, a warning elsewhere | A warning for both | The user's choice: a warning can be missed, and it costs a wave. Elsewhere the plan may be saying not to run it. |
| The hook and `validate` ask the same function | A copy of the rule in `validate` | Two copies drift, and the plan would again pass what the hook refuses. |
| The reason in the public issue too | Only in the local report | The user's choice: the maintainers read the issue. |
| Optional last lines, with the schema at 1 | A schema 2 | Issues already sent stay readable with one rule. |
| The files that a blocker names decide `about` | Asking the agent for a field more | The prompts and both engines stay as they are, and past results can be read too. |
| `close-stage` says what was not done | Working out from the reports which ones the run settled | The reports cannot tell it: the engines close a package as done for four reasons, and leave its report as it was. |
| `feat:`, 2.47.0 | 2.46.8 | The criterion of design 0096: a dated rule and a new field are MINOR. |

## 11. Risks and open questions
- The hook also refuses a build while the flow makes one of its own (`.claude/bin/stage.py:469-473`): that depends on the run, and `validate` cannot know it.
- A step that needs the whole suite and names no command depends on the plan-reviewer.
- A validation command that the plan writes in another form (`make test`) is not recognised, by the hook either.
- `about` says what the blocker names, not whose fault it is. An agent that names no file gives `no file`.
- An agent that quotes the hook in its own words is not told as `refused command`; nor are the two refusals that ask for a claim or tell an error of the hook.
- A result saved by an earlier version has no `NOT DONE` line: with a red close, its `blocked` only has the blocked fixes.
- When the budget cannot pay a repair and other tests were repaired before, which packages wait is approximate: those with no repair yet, or all.
- A root file whose name is a plain lowercase word (`build`) is not taken for a file.
- An older flow cannot read an issue with the new lines: only the maintainers read them, with the current one.
- A validation line that names the whole suite only to forbid it is refused too.
- The plans of `bench/` ask for the whole suite and have no `flow_version`: they get the warning.
- Rollback: revert the commit.

## Annex A · Conflict scan
| Pair or package | What each assumes | Ruling |
|---|---|---|
| WP-01 · WP-02 | WP-02 owns the notes and the guide of both | WP-01 writes none of them |
| WP-01 · WP-02 | both add a module to `INSTALL_BIN` | WP-01 owns `installer.py` and adds both |
| WP-01 | its tests run `validate` on plans of 2.47.0 | `flow_version` is only a version: it may be newer than `plugin.json` |
| WP-02 | its tests build results by hand | the shapes are those of `run` in both engines |

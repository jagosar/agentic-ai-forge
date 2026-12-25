# Architecture: a package blocked by a file of a finished one gets it changed and resumes, and red tests no longer skip the whole verification a run owes (issues 377 and 378; agentic-flow 2.49.0)
Type: change · Size: standard

Executed by hand by the maintainer, tests first: each test of `.claude/bin/test_cycle_zzzh.py` that tells the new behaviour fails on main 99d562a. It must not go through `/implement`: the scenarios of `conformance.json` are part of the tests, and one file cannot have two owners. Written with Opus 5.6, the model the user confirmed.

## 1. Goal
- **#377:** in an implementation wave, a package that needs a small change in a file of a package that already finished ends `BLOCKED`, and the run stops with no verification, review or QA. Its owner must make the change as a fix, and the blocked package must resume.
- **#378:** a test that QA leaves red keeps the run from `OK`, on purpose. Two things go wrong around it: an implementation defect of the `finish` tier with a red test never goes to its package; and the full verification that `scoped_until_final` or a partial `suite` left owed is skipped, so the run ends without its whole check.

## 2. Scope

### Included
- A blocker that the package itself marks as a change needed in another package (`blocker.in: "package"`), in both engines.
- An implementation defect with a red test and an owner goes to a fix, whatever its tier.
- The full verification owed runs when only red tests keep the run from `OK`.

### Excluded (non-goals)
- A blocker without that mark: the run stops, as today. So does one on a file of a package that has not finished, or of nobody.
- Defects of kind `design` with a red test: a person decides, since the contract or the criterion is wrong.
- A red test still keeps the run from `OK` (design 0050).
- A fix wave: designs 0099 and 0115 rule there, but for a package blocked only on minor defects with a red test.

## 3. Stack
The native workflow (JavaScript), the fallback engine (Python 3.9+, standard library) and `unittest`; the prompt of one agent.

## 4. Repository structure
```
.claude/workflows/agentic-implement.js  WP-01  both changes
.claude/workflows/pipeline-spec.json    WP-01  the schema and the prompt, shared by both engines' tests
.claude/bin/pipeline.py                 WP-01  run_waves and judge call the mixin
.claude/bin/owner_change.py             WP-01  new: OwnerMixin and its pure functions
.claude/bin/seq_short.py                WP-01  the short form keeps `report`
.claude/bin/pipeline_repair.py          WP-01  end_run, wave_checked, verify_tail; repair_acceptance is cut in two
.claude/bin/installer.py                WP-01  INSTALL_BIN
.claude/bin/stop_reasons.py             WP-01  the word `package`
.claude/bin/conformance.json            WP-01  the scenarios, new and changed
.claude/bin/stage.py                    WP-01  the ledger at the close of a fix
.claude/bin/build_output.py             WP-01  a wave closes for its builder when the builder is done
.claude/bin/test_cycle_zzm.py           WP-01  owner_change.py in ENGINES
.claude/bin/test_cycle_ze.py            WP-01  owner_change.py in PYTHON_TEXTS
.claude/bin/test_pipeline.py            WP-01  compares qa_known_failures too
.claude/bin/test_acceptance_v222.py     WP-01  the list of a blocker's `in`
.claude/agents/implementer.md           WP-02  the mark
.claude/commands/implement.md           WP-02  handed_over
docs/how-it-works.md                    WP-02
.claude/bin/upgrade_notes.py            WP-02  notes of 2.49.0
.claude-plugin/plugin.json              WP-02  2.49.0
.claude/flow-budget.json                WP-02  measured last
.claude/bin/test_cycle_zzzh.py          AT
.claude/quality-baseline.json           maintainer (nobody may own it)  the lines of the workflow
.claude/flow-history.json               maintainer (last commit)
docs/architecture/0124-hand-to-owner.md      maintainer (archive copy), with its row in docs/architecture/README.md
```

## 4b. Existing code context

The sizes are those of main 99d562a, and so is what each row says; the lines are those of the finished change.

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| A wave blocked by the acceptance tests | `.claude/bin/pipeline_repair.py:171-180`, `.claude/bin/pipeline_repair.py:182-199`, `.claude/bin/owner_change.py:75-93` | repaired once per wave, then the wave reopens with `--only` and only the blocked packages run again; with others not done it stops | read |
| The waves | `.claude/bin/pipeline.py:405-449` | a red close of an implementation wave asks for a repair, else the run stops; `pipeline.py` is at 799 lines | read |
| The check between waves and its fixes | `.claude/bin/pipeline_repair.py:248-275`, `.claude/bin/pipeline_repair.py:672-684` | `checking` makes the check of that wave the verification of a fix cycle | read |
| A fix cycle | `.claude/bin/pipeline.py:451-474`, `.claude/bin/pipeline.py:192-200` | defects by package, in wave order; the budget is asked first; a package has `max_fix_cycles` | read |
| Who owns what a text names | `.claude/bin/findings.py:177-190`, `.claude/bin/findings.py:193-196`, `.claude/bin/findings.py:27` | whole paths, with no case and no `./`, over `plan.owners` | read |
| A blocker's `in` | `.claude/workflows/pipeline-spec.json:250-265`, `.claude/bin/stop_reasons.py:10` | a closed list, in the schema of both engines and in the feedback report | read |
| A failed verification that QA explains | `.claude/bin/findings.py:585-607` | a phase whose every failing line is a test QA left red is cleared | read |
| The end of a run | `.claude/bin/pipeline_repair.py:438-477`, `.claude/bin/pipeline_repair.py:619-630` | the full verification owed runs when the run would end `OK` or write its documentation; `--rest` runs what a red phase left out, and only informs | read |
| The red tests of QA | `.claude/bin/findings.py:432-448` | each is a pending item that blocks | read |
| Tests that pin what changes | `.claude/bin/test_acceptance_v222.py:207`, `.claude/bin/test_cycle_zzm.py:27`, `.claude/bin/test_cycle_ze.py:30` | the list of a blocker's `in`; the files of the fallback engine whose stops need a code | read |
| Tests that read the five scenarios of section 6, and do not change | `.claude/bin/test_cycle_j.py:42`, `.claude/bin/test_qa_baseline.py:24`, `.claude/bin/test_cycle_x.py:25`, `.claude/bin/test_cycle_zzi.py:82`, `.claude/bin/test_cycle_zzzb.py:293` | by name | read |
| The output that a package builds | `.claude/bin/build_output.py:92-100` | the good close of the builder's wave says that the output may be built; the fix of a sibling closes that wave too | read |
| The workflow's size | `.claude/quality-baseline.json:58-61` | the file is at 1630 lines and 64 long ones, its limits | read |

## 5. Data model
- A blocker's `in` gains `package`: "I cannot finish without a change in a file of another package". `missing` names the file and the change.
- `handed_over` gains an entry for each: `{"wp", "to": [owners], "wave", "fix_cycle", "findings": [], "blocker"}`. Those of design 0099 have no `wave`.
- `SAID`, the feedback report's word for a blocker's `in`, gains `package`.

## 6. Contracts between modules
```python
# .claude/bin/owner_change.py; the native engine does the same, with its names in camel case; `runWaves` does what `unblock` does
def asks_package(report):
    """Whether a report is BLOCKED with blocker.in "package" and a text in `missing`."""
def finished_owners(wp, wave, reports, plan, before=()):
    """{package: [files]} that the `missing` of wp's report names, when all of them finished; {} otherwise. before: the packages that a relaunch with only_wps leaves out, which are done."""
def whole_but_red(verification, rest):
    """Whether a full verification that QA's red tests explain looked at everything, with the `rest` it cut."""
def explains(triage, verification):
    """Whether QA's red tests are what a failed full verification fails on, as far as can be told. False with no verification."""
def only_red_tests(impl, qa, pending, blocking):
    """Whether nothing but tests QA left red keeps the run from OK."""
class OwnerMixin:  # RepairMixin extends it. The first three give {"ok": True}, {"stopped": result} or None
    def unblock(self, wave, wp_ids, output):  # what run_waves calls when an implementation wave closes red
    def hand_to_owners(self, wave, wp_ids, output):
    def resume_wave(self, wave, blocked, others=()):  # the second half of repair_acceptance; never None
    def red_minor(self, qa, taken):  # [defects], those to fix beside `taken`
    def fix_limit(self, wp):  # max_fix_cycles, and one more for each cycle of minor defects only
    def minor_blocked(self, by_wp, wp_ids, reports, closed):  # [wp] of those; keeps what each said
    def red_left(self, qa):  # their `blocked fix` items
    def triaged(self):  # qa_triage of the last verification; records the known lines

# .claude/bin/pipeline_repair.py
def wave_checked(self, wave, following, first=None):  # first: the answer of a check that already ran; a lost one is asked for again
```

**The mark.** The implementation prompt and `implementer.md` say: when the package cannot finish without a change in a file of another package, return `BLOCKED` with `blocker.in` `"package"` and, in `missing`, only the files that must change and the exact change. When the plan itself is wrong, `"design"`, as always. The prompt of a fix does not say it.

**`unblock`** is `repair_acceptance` first and, when that does not apply, `hand_to_owners`. When neither does, the run stops with today's text. After it, unless the close was refused, comes for each package with the mark `; <WP> asks for a change in <files>, of <owner>`, or `; <WP> asks for a change in a file of no finished package` (new).

**`hand_to_owners`** applies once per wave, and only when all of this holds:
- the close was not refused for another reason (`close_refused`);
- every package of the wave that is not done has the mark, and `finished_owners` gives somebody for each. A package finished when it is of an earlier wave, or of this one and its report is done, or a relaunch with `only_wps` left it out, which is only possible when it is done. The asking package's own files do not count;
- no owner is at its fix limit or already stuck.

It then:
1. runs a fix cycle with one defect for each asking package and owner: `source` `package`, tier `floor`, severity `high`, the first file, the problem `<WP> cannot finish without a change in this package` and the blocker's text as `evidence` and `fix`. The budget rules it as any other: `launches`, the packages that asked and those of later waves, is what `cycle_cost` counts as still to come;
2. records `handed_over`;
3. stops the wave, as today, when an owner did not settle it: `; <owner> did not make the change <WP> asked for`. A `BLOCKED` that the cycle itself settled counts as made: by the acceptance tests, which were repaired, or a flaky claim. The attempt of an owner that made it is not counted, except after a flaky claim, which leaves the package at its fix limit as always (design 0049): a later fix of that package is its first, and is not told that this one failed;
4. with `after_wave` and an earlier wave, takes the check of that wave as the cycle's verification (`checking` is that wave), and `wave_checked` goes on from it, with its own fixes or its stop. With none, `checking` is 0, `verify_tail` answers nothing and nothing is verified here: the wave's own close and the verification after the last wave judge it;
5. resumes the wave with the packages that asked (`resume_wave`). If one is still not done, the run stops.

**The ledger and the build.** A fix of a sibling closes the wave of the package that still waits. So `close-stage N ... --fix` leaves the wave as `REVIEW` in the ledger while a package of it is a blocker, an error, stopped or out of time, since a relaunch starts where the ledger says; its answer does not change. And `wave_closed` says that the output may be built only when the builder is done, or the ledger has no entry for it.

**Defects with a red test.** Beside the blocking ones, `judge` sends to a fix the defects of `red_minor`, each once in a run (by package and id), when the package is neither stuck nor at its limit, the budget pays for the cycle with them, and the last verification read its tests from a report (the manifest's `reports.tests`; the short form of an answer keeps it, `seq_short.KEPT`). A package gets one cycle of nothing but such defects in a run, whatever names QA gives them: without that, new small defects would start cycles with no end. Without one, a test that stays red could not be told from a new failure, and the verification after the fix would stop the run: those projects stay as today. One that stays red after it is left to a person, as today. A package that got nothing but such defects and is not done, with a `BLOCKED`, another status or no report, does not stop the fix wave and is not stuck (`minor_blocked`): its mark is `done` (`wave_states`), it still takes a fix of something else, and what it said, or its status, is a `blocked fix` in `pending` while QA reports the defect (`red_left`). A cycle that gave a package only such defects takes no attempt from the others (`fix_limit`), and is not told to the next one as a failed attempt. A defect is known by its package and id, which QA keeps between passes.

**The verification owed.** `end_run` also decides, with `--end` in QA's close, when only red tests keep the run from `OK`: QA is not `BLOCKER`, no open defect blocks, and every pending item that blocks is a `red test`. If the full verification fails and QA's red tests explain it (`explains`): `qa_triage` clears each phase of `blocking`, or knows a line of it and the phase was not read from a report (`report` is not `read`). Without one, the output also has counts and traces, which cannot tell what else fails in that phase; going back to the loop would ask QA and the packages about a test that is red on purpose. Another phase that fails, `lint` or `security` for one, goes back to the loop. Then:
- those lines go to `qa_known_failures`, and the verification is no longer owed;
- `run_rest` runs what the red phase left out, and its note goes to the detail. The verification stays owed, and the detail says so, when it did not look at everything (`whole_but_red`): a phase ran out of time, the answer of `--rest` was lost, `qa_triage` did not clear everything, something in the rest fails, which is not triaged, or the phase that failed is `build`, since nothing runs after it. It does not run again;
- the run ends `REVIEW`, by its red tests.

Any other failure goes back to the loop, as today.

**Scenarios that change.** In five scenarios of `conformance.json` a red test hangs from an implementation defect that does not block, and they test something else: that defect becomes one of `design`, and their outcome is the same. They are `a QA test left red on purpose does not block the verification after a fix`, `a test QA leaves red keeps the run from OK`, `a scoped failure that QA's triage clears is confirmed by a full one`, `scoped until final: a scoped failure that QA's red tests explain still owes the full one` and `a security finding left behind beside a test QA left red opens the review`.

**The size of the workflow.** It has no modules to split into, and grows by 70 lines. The baseline of its lines goes from 1600 to 1670 (30 more are allowed), as designs 0091, 0094 and 0095 did. Its long lines do not grow. The user decided it.

## 7. Conventions
The repository's own. Both engines do the same, and `conformance.json` holds them to it.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-013 · The owner makes the change and the package resumes
  - Scenario: WP-03, of wave 2, answers `BLOCKED` with `in: "package"` and `src/a.py must export split()`; `src/a.py` is of WP-01, of wave 1.
  - Action: a run of each engine; the same with `after_wave`; the same with a file of a sibling of the same wave that is done; with the path written `./src/a.py`; with an owner whose acceptance tests are repaired in the cycle, or that claims a flaky test; with a budget of the exact calls, and of one less; a later fix of the owner.
  - Expected: WP-01 gets a fix with that text; the wave opens again with `--only WP-03`; the run ends `OK`, with one fix cycle and a `handed_over` entry. With `after_wave`, `after-wave 1` runs after the fix. The later fix is told as a first attempt; after a flaky claim there is none. With one call less it stops at `budget`.
  - Must not: run again a package that was done; verify in full between the waves; scope the first verification after the waves to the owner.
  - Check: `.claude/bin/test_cycle_zzzh.py`; `test_pipeline.py`; `node .claude/bin/test_workflow.mjs`
  - WP: WP-01

- AC-014 · A blocker that is not that stops the run
  - Action: the same with `in: "design"`; with a file nobody owns, of a later wave, or its own; with another package blocked by something else; with an owner that answers `BLOCKED`; with the package blocked again; with `max_fix_cycles` 0; with a close refused for a file outside the zone.
  - Expected: `REVIEW` at `wave 2`, with `wave-blocked` as its code, and the detail is today's, with `; WP-03 asks for a change in src/a.py, of WP-01` when a finished package owns it and cannot take a fix, `; WP-03 asks for a change in a file of no finished package` when nobody finished does, `; WP-01 did not make the change WP-03 asked for`, or nothing more for `design` and the refused close.
  - Must not: launch a fix, but where the owner or the second answer is what fails; offer the mark in the prompt of a fix.
  - And: with a sibling as the owner, the ledger keeps the wave as `REVIEW` until the package that waits is done; with the builder as the one that waits, its output stays closed. `SAID` has the word, and `INSTALL_BIN` the new module.
  - Check: as AC-013
  - WP: WP-01

- AC-015 · A minor defect with a red test goes to its package once
  - Action: QA gives a `finish` implementation defect of WP-02 with a red test; then, after the fix, another with a new name; or after the fix, a report without it, and one with it still red; the package answers `BLOCKED` to it, and then gets a serious defect, with `max_fix_cycles` 1 too. The same with `design`, with no red test, with no package, and with no report of the tests; and a package that asks for context.
  - Expected: a fix of WP-02 and `OK`; one fix and `REVIEW` with the `red test` item, and with its reason as a `blocked fix` when it gave one; the serious defect gets its fix. The others get no fix.
  - Must not: launch it twice, or a second cycle for the new name; stop the run for budget because of it, or for a fix of it that fails.
  - Check: as AC-013
  - WP: WP-01

- AC-016 · The whole verification runs with red tests
  - Action: with `scoped_until_final`, a scoped verification left one owed and QA ends with a red test of a `design` defect; the full one passes, fails only on that test, runs out of time after it, or fails on something else too; with `--rest` failing, passing, or lost; with that test failing in `build`; and with no report, beside a count and a trace that names a package's file; the same with `lint` failing too; and with no answer.
  - Expected: one full verification after QA. `REVIEW` without `no full verification has passed on the final files` in the first two; the known line in `qa_known_failures` and `verify --rest` when a phase was cut, in the second; the text, and no second try, in the third; a fix cycle in the fourth, whose tests have a report, and when `lint` fails too. With no answer, a stop at `verification`. The text also when `--rest` is lost or fails, after `build`, and with no report, where no package and no QA is asked.
  - Must not: end `OK`; loop; run it when another item keeps the run from `OK`.
  - Check: as AC-013
  - WP: WP-01

- AC-017 · Release
  - Action: read the repository's files; `agentic.py version-check`.
  - Expected: `NOTES["2.49.0"]` has a `feat:` note for `#377` and a `fix:` one for `#378`; the guide and `implementer.md` name `in: "package"`.
  - Must not: leave `plugin.json` at another version.
  - Check: `.claude/bin/test_cycle_zzzh.py`, marked `FLOW_REPO_ONLY`; `version-check`.
  - WP: WP-02

### Work packages

#### WP-01 · The engines
- Wave: 1. Files: section 4. ACs: AC-013 to AC-016.
- Patterns to mirror: `.claude/bin/pipeline_repair.py:171-180`, `.claude/bin/pipeline_repair.py:248-275`.
- Gotchas:
  - `checking` is 0 for "no check here": waves start at 1, and `verify_tail` must still empty `scope_next`;
  - `pipeline.py` is at 799 lines of 800: `triaged` takes four of them; the workflow ends at 1700, its new limit;
  - `end_run` must not go back to the loop with a verification that QA's red tests explain: QA would run again, and owe it again.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_cycle_zzzh.py -k WaveTests -k RedTests`; the same with `-p` `test_pipeline.py`, `test_acceptance_v222.py`, `test_cycle_ze.py` and `test_cycle_zzm.py`; `node .claude/bin/test_workflow.mjs`.

#### WP-02 · Texts and release
- Wave: 2, after WP-01, whose module the test file imports. Files: section 4. ACs: AC-017. The budget is measured last, with both in place.
- Patterns to mirror: `.claude/bin/upgrade_notes.py:15-21`.
- Gotchas:
  - `architect.md` and `implement.md` together are at 48605 bytes of 48610: what `implement.md` gains, it must lose.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_cycle_zzzh.py -k ReleaseTests`.

```json wp-manifest
{
  "maintainer": true,
  "flow_version": "2.48.0",
  "stack": ["python", "typescript"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(node .claude/bin/test_workflow.mjs:*)"],
  "acceptance": {"files": [".claude/bin/test_cycle_zzzh.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_zzzh.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": [], "codemap": null},
  "pins": {"literals": ["[\"design\", \"acceptance\", \"flaky\"]"], "untouched": [
    {"file": "acceptance/test_docs.py", "reason": "it only checks that the README links to how-it-works.md"},
    {"file": "bench/acceptance/test_acceptance_bench.py", "reason": "it reads the version from plugin.json, whatever it is"},
    {"file": "bench/test_bench.py", "reason": "it reads the version from plugin.json, whatever it is"}]},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [],
     "files": [".claude/workflows/agentic-implement.js", ".claude/workflows/pipeline-spec.json", ".claude/bin/pipeline.py",
               ".claude/bin/pipeline_repair.py", ".claude/bin/owner_change.py", ".claude/bin/seq_short.py", ".claude/bin/installer.py",
               ".claude/bin/stop_reasons.py", ".claude/bin/conformance.json", ".claude/bin/test_pipeline.py",
               ".claude/bin/test_acceptance_v222.py", ".claude/bin/build_output.py", ".claude/bin/stage.py", ".claude/bin/test_cycle_zzm.py",
               ".claude/bin/test_cycle_ze.py"],
     "acs": ["AC-013", "AC-014", "AC-015", "AC-016"],
     "mirror": [".claude/bin/pipeline_repair.py:171-180", ".claude/bin/pipeline_repair.py:248-275"]},
    {"id": "WP-02", "wave": 2, "depends_on": ["WP-01"],
     "files": [".claude/agents/implementer.md", ".claude/commands/implement.md", "docs/how-it-works.md",
               ".claude/bin/upgrade_notes.py", ".claude-plugin/plugin.json", ".claude/flow-budget.json"],
     "acs": ["AC-017"],
     "mirror": [".claude/bin/upgrade_notes.py:15-21"]}
  ]
}
```

## 9. Test strategy
The acceptance file first, red: scenarios in `conformance.json`, whose names start with `change in another package: ` and `red tests: `, which `test_pipeline.py` runs in both engines and compares, read back by `test_cycle_zzzh.py` in the fallback. Then every suite as CI runs it.

## 10. Decisions
| Decision | Discarded | Why |
|---|---|---|
| The package marks the blocker | Any blocker that names a finished package's file | The user's choice: a defect of the plan must keep stopping the run, and a file may be named in passing. |
| Implementation defects only | `design` ones too, as the issue asks | The user's choice: a package must not change code against the plan. |
| Once per wave, and each minor defect once | Up to the fix limit | A second answer that is the same says that the owner cannot settle it. A cycle costs a verification, a review and a QA. |
| An owner that does not make the change stops the run | Going on with a `blocked fix` | The package that asked cannot finish without it. |
| Only an informative run of what the red phase left out | A second full verification | The run ends `REVIEW` anyway, and `--rest` exists for this. |
| WP-02 after WP-01 | One wave | Its test file imports the new module, and the budget is measured with both in place. |
| One release | One for each issue | Both change the same functions of the same engines. |
| A larger baseline for the workflow | Leaving the change out of the native engine, or cutting its comments | The user's choice. Both engines must do the same, and a workflow script cannot import. |
| `feat:`, 2.49.0 | 2.48.1 | A new answer in a schema, and a new step of the run: MINOR, by design 0096. |

## 11. Risks and open questions
- An agent that does not mark its blocker stops the run, as today: `why` in the feedback report will tell how often.
- An agent that marks a defect of the plan costs a fix of the owner, which can answer `BLOCKED`.
- The owner's change is not reviewed until the review of the whole run.
- A serious fix that failed, then a cycle of minor defects, then another serious one: the last is not told of the first.
- What `--rest` finds red at the end is told and not fixed, and so is what else fails beside a red test in a project with no report.
- Rollback: revert the commit.

## Annex A · Conflict scan
| Pair or package | What each assumes | Ruling |
|---|---|---|
| WP-01 · WP-02 | the prompt in `pipeline-spec.json` and `implementer.md` say the same | section 6, "The mark" |
| WP-01 | `repair_acceptance` keeps its behaviour when it is cut in two | the scenarios of designs 0082 and 0115 do not change |
| WP-01 | scenarios with a red test and a verification owed exist | section 6 lists them; `test_cycle_j.py` stays as it is |

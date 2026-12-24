# Architecture: a test of an earlier cycle that nobody owns gets one narrow repair, and a verification that stops the run says everything that fails (issues 361 and 362; agentic-flow 2.46.3)
Type: fix · Size: standard

Executed by hand by the maintainer, tests first: each test of `.claude/bin/test_cycle_zzza.py` that tells the new behaviour fails on main cb4cf62. Written with Opus 5.6, the model the user confirmed.

## 1. Goal
- **#361:** a test written in an earlier cycle, in no zone of this plan and of no package, pins something the plan changes. It fails at the final verification, no suspect is named, and the run stops with `no-owner`: a person has to find out which file it is and that it is only out of date. The test-author gets that file, and only that file, once per run.
- **#362:** the older tests run for the first time at the verification, when no package is left to answer, and a verification stops at its first red phase of build, types and tests. A stop shows one fault and hides the next: one plan of the field needed three runs. When the run is going to stop, the phases that were left out run once and the result lists them.

Decided with the user: the narrow repair, with the change listed for a person; and the rest of the phases only when the run stops, so a verification that leads to a fix costs what it does today.

Reproduction: on main cb4cf62, `python3 -m unittest discover -s .claude/bin -p test_cycle_zzza.py`, before the code. A test `pages/pages_test.py` in HEAD, owned by nobody, that fails gives empty `suspects`, `qa_suspects` and `at_suspects`.

## 2. Scope

### Included
- `verify`: the old tests a red `tests` or `acceptance` phase names, in `at_suspects`, with their list in `at_suspects.old`.
- `open-stage acceptance --old`: the test-author may write those files too, until the stage closes.
- The repair in both engines, its pending item, and the stop's text.
- `verify --rest`, and its call in both engines when a failed verification ends the run.
- `/architect` and `validate`: how to declare a short old value.

### Excluded (non-goals)
- Running the older suite before the verification. The verification already comes right after the last wave: a run of the same tests just before it finds the same failure at twice the cost. What was missing is who answers.
- Running every phase after each red one (discarded by the user: acceptance took 936 s after the tests had failed, design 0062).
- Giving the phases of `--rest` to a package: they are information for the person.
- Guessing at plan time which tests pin what changes beyond design 0072's scan.
- An old file that is no test.

## 3. Stack
Python 3.9+ standard library and `unittest`; the workflow script in JavaScript.

## 4. Repository structure
```
.claude/bin/old_tests.py                WP-01  new: which old tests a failure names; which are open for the test-author
.claude/bin/verify_rest.py              WP-01  new: verify --rest
.claude/bin/path_forms.py               WP-01  whole: the root as given and as it really is
.claude/bin/verification.py             WP-01  _print_verify adds the old tests; the classifier shared with --rest
.claude/bin/core.py                     WP-01  at_entity's zone with the opened files, in entities()
.claude/bin/stage.py                    WP-01  open_stage(old=), stage_owners, the close forgets the opened files
.claude/bin/launch.py                   WP-01  pipeline-plan and a one-off stage forget the record
.claude/bin/agentic.py                  WP-01  open-stage acceptance --old; verify --rest
.claude/bin/installer.py                WP-01  INSTALL_BIN
.claude/bin/pins_scan.py                WP-01  the message for a short literal
.claude/bin/pipeline.py                 WP-01  verification_rest in the run; the two ends of failed_verification
.claude/bin/pipeline_parts.py           WP-01  old_tests_note, changed_tests
.claude/bin/pipeline_repair.py          WP-01  repair_at_tests, run_rest
.claude/bin/feedback.py                 WP-01  PENDING gains "changed test"
.claude/workflows/agentic-implement.js  WP-01  the same
.claude/workflows/pipeline-spec.json    WP-01  at_repair
.claude/commands/architect.md           WP-01  pins.literals
.claude/agents/test-author.md           WP-01  the repair of old tests
.claude/bin/test_cycle_zzp.py, test_releases.py   WP-01  the versions in upgrade_notes_old
.claude/bin/test_cycle_zf.py            WP-01  the message of a short literal
.claude/commands/implement.md           WP-01  what the result shows
docs/how-it-works.md                    WP-01  verification, repairs
.claude/bin/upgrade_notes.py            WP-01  notes of 2.46.3
.claude/bin/upgrade_notes_old.py        WP-01  the oldest block moves here: upgrade_notes.py is at its size limit
.claude-plugin/plugin.json              WP-01  2.46.3
.claude/flow-budget.json                WP-01  measured
.claude/bin/test_cycle_zzza.py          AT
.claude/bin/conformance.json, test_pipeline.py, test_workflow.mjs   maintainer (outside the run)  scenarios and the stub's answer to --rest
.claude/flow-history.json               maintainer (last commit)
docs/architecture/0117-old-tests-and-the-rest.md   maintainer (archive copy), with its row in docs/architecture/README.md
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| The phases and the cut | `.claude/bin/verification.py:446-466`, `.claude/bin/verification.py:476-487` | a blocking phase but lint and security skips the rest with `cut_after`; quality always runs | read |
| A phase against the baseline | `.claude/bin/verification.py:667-676`, `.claude/bin/verification.py:731-756` | `classify` retries a flaky failure and sets `status`; `baseline_passed`, `new_failures` | read |
| Who answers for a failure | `.claude/bin/verification.py:759-779`, `.claude/bin/verification.py:782-800`, `.claude/bin/scoping.py:84-95` | `_suspects` pops `_scan` and leaves `failing_lines`; the guess of design 0116 only when nobody is named | read |
| What verify prints and keeps | `.claude/bin/verification.py:706-728`, `.claude/bin/verification.py:631-636` | the whole JSON goes to `.claude/state/runs/verify.json`, and a trimmed one to the engine | read |
| Paths in any form | `.claude/bin/path_forms.py:115-139`, `.claude/bin/path_forms.py:52-55`, `.claude/bin/path_forms.py:24-36` | a bare file name stays as it is | read |
| The files of HEAD | `.claude/bin/pins_scan.py:56-63` | None without git | read |
| The zones | `.claude/bin/core.py:288-291`, `.claude/bin/core.py:317-326`, `.claude/bin/stage.py:71-76` | the hook reads `entities()` (`.claude/bin/guardrail.py:460-482`, `.claude/bin/guardrail.py:484-504`); `run_files` and the attribution read `at_entity`, which must not change | read |
| A stage opens and closes | `.claude/bin/stage.py:532-554`, `.claude/bin/stage.py:236-294`, `.claude/bin/stage.py:571-630` | a snapshot at the opening; what changed must be of an owner | read |
| The repair of old acceptance tests | `.claude/bin/pipeline_repair.py:490-523`, `.claude/workflows/agentic-implement.js:1347-1369` | once per run, only when no package has a defect; `BLOCKER` returns None and the caller stops | read |
| The end of a failed verification | `.claude/bin/pipeline.py:630-672`, `.claude/bin/pipeline_parts.py:258-265` | no defect: repairs, then the stop; nothing eligible: the run ends with its pending items | read |
| The kind of a stop | `.claude/bin/run_history.py:32` | it is read from the start of the detail: `NO_OWNER` must stay first | read |
| The files a close says changed | `.claude/bin/pipeline.py:171-173` | `AT: 1 file(s) changed: a, b`; None when absent | read |
| The lines read of a phase | `.claude/bin/verification.py:414-435`, `.claude/bin/verification.py:399-412`, `.claude/bin/verification.py:371-382` | the console without the passing tests, or a report's failures with `at <path>:<line>` | read |
| Tests that pin what changes | `.claude/bin/test_cycle_y.py:95-103`, `.claude/bin/test_cycle_zf.py:69-90`, `.claude/bin/test_cycle_zzp.py:331-342`, `.claude/bin/test_releases.py:31-44` | the record of a repair of its own zone stays `{"files", "status"}`, so the first does not change; the second compares the message of `pins.literals`, whole; the third lists the versions of `upgrade_notes_old.OLD` and gains 2.12.0; the fourth asks each note to follow its release, from a version on: 2.13.0 is now the last one of the main list before the 2.0 to 2.2 notes | read |
| Who writes acceptance's line in the ledger | `.claude/bin/verification.py:191-211` | always, whoever calls it | read |
| Declared old values | `.claude/bin/pins_scan.py:36-38` | at least 3 characters | read |

What must not change: a test in the zones of this plan, or of a package, is attributed as today; a verification that passes or that leads to a fix cycle runs the same commands as today.

## 5. Data model
- verify's `at_suspects` gains `old`, the old tests among its `files`; absent when there is none.
- `.claude/state/old-tests.json`: `{"files": [...]}`, the old tests the open acceptance stage may write. It exists only between `open-stage acceptance --old` and the next `close-stage`, `open-stage`, one-off stage (`run-acceptance`, `run-wave`) or start of a run (`pipeline-plan`).
- `.claude/state/runs/verify-rest.json`: what `verify --rest` found, whole.
- The run's result gains `verification_rest`: null, or the phases of `verify --rest`, each `{"name", "status", "failing_lines"}`, with `timed_out` when so.
- A record of `at_test_repairs` gains `old` when there were old tests and, only then and for any status but `DONE`, `blocker` (null without a report).
- A pending item `{"type": "changed test", "source": "test-author", "file", "problem"}`, with no severity: it never blocks.

## 6. Contracts between modules
```python
# .claude/bin/old_tests.py
OLD_TESTS_MAX = 5
def named(manifest, phases, scans):  # scans: {phase: every line read of it}
    """{"phases", "files", "lines"} of the old tests that the red tests and acceptance phases name; {} for none. Each
    of "lines" is "<phase>: <failing line>", of the phases that name one; the console's lines are never copied."""
def opened():
    """The old tests open for the test-author now: [] without the record, or with a broken one."""
def added(manifest, phases, scans, at_suspects, guess):
    """verify's at_suspects with the old tests, and their list in `old`; guess() gives the files this run wrote (design
    0116) when at_suspects names nobody."""
def open_for_author():
    """Records the `at_suspects.old` of the last verify that are still old tests; returns them."""
def refusal(old):
    """What a stage's opening does with the record: any opening closes it, and `--old` opens it again. Why `--old`
    cannot open, or None."""
def forget():
    """Closes them."""

# .claude/bin/verify_rest.py
def rest(manifest):
    """`verify --rest`: runs once what the last verify left out and prints {"ok", "phases", "note"}. Exit 0, or 3 when
    one of them blocks."""

# .claude/bin/verification.py
def classifier(manifest, started):
    """classify(phase) -> (phase, whether it blocks), against the baseline: verify's and --rest's."""
REST = "verify-rest"  # who runs a command (`by`): acceptance_result writes nothing in the ledger for it
def acceptance_phase(manifest, started, argv=None, by="verify"):

# .claude/bin/pipeline_parts.py (JS: oldTestsNote; the pending items are built where they are listed)
def old_tests_note(v):  # "" or "; tests of an earlier cycle that nobody owns in this plan: a, b"
def changed_tests(old, changed):  # the pending items; changed: what the close said, None when it did not say

# .claude/bin/pipeline_repair.py, RepairMixin (JS: runRest)
def run_rest(self):  # old_tests_note, then the note of `verify --rest` when the last verification left something out
```

**An old test** is a file of HEAD that still exists, matches `TEST_PATH_RE`, and is of no package and of no zone (acceptance, QA, docs), nor one of the files nobody writes (`flow_path_refused`, the plan, the archive). Without git there is none.

**Which ones a failure names.** For each phase `tests` or `acceptance` whose status is `regression` or `fails` and that was not cut by time, over every line that was read of it (`_scan`, before `_suspects` takes it; `failing_lines` keeps ten):
1. the paths of its failing lines, read through `path_forms.whole`, and their bare file names;
2. when they give no old test, the positions of its other lines: a bare name or a path before `:<line>`, or Python's `File "<path>", line <n>`; never of a line that says "warning". For `tests` only with a baseline: without one the lines may show what failed before the run. With a baseline that failed, `_classify` has left only the new failures there.

`path_forms.whole` removes the root as the session names it and as it resolves: behind a symbolic link, or a short name of Windows, a tool prints the real folder.

A bare name is a file when one file of the repository has that name; with several, the one whose folder ends the failing lines' package path (`example.com/x/web/pages` names `web/pages/`), if it is only one. A name that could be two files names none. When more than `OLD_TESTS_MAX` are named, the result is {}: so many old tests that fail at once are a broken change, not an outdated value, and the stop's own lines show it.

`_print_verify` merges them into `at_suspects`: `phases`, `files` and `lines` joined without repeats, `old` with the list. When nobody else is named and acceptance fails, the files this run wrote are added with the line of design 0116 (`UNNAMED`, which leaves out those in `old`): the old test may be a guard that a file of this run breaks.

**The opening.** `open-stage acceptance --old` calls `open_for_author`; with nothing to open it exits 3 and says so. Any other `open-stage` forgets the record first. `entities()["AT"]` and the owners of the acceptance stage have `opened()` added to `files`, without those that a package or a zone of the plan now owns: a record that a dead run left cannot make a plan invalid. `at_entity` does not change. `close-stage` forgets the record after `check_stage`. The rules on the content of a test (no new skip, no weaker configuration) and the quality limits of the test-author's stop gate (`zone_quality_lines`) hold for these files too.

**The repair**, both engines: when `at_suspects.old` is not empty the stage is opened with `--old`; the close is then `AT=done@1 --fix`, with no `--expect`: acceptance may be red for a package's own reasons, which this repair must not turn into a stop, and the full verification that follows judges everything. The rest is today's repair, once per run for both kinds together. `failing`, the JSON of the prompt, gains `old`. The prompt gains, before "Do not touch production code.": "The files in \"old\" are tests of an earlier cycle that nobody owns in this plan, open for you only in this repair: the same rule holds for them; run them with a command your brief allows, or leave it to the verification that follows.", and the last sentence asks for the acceptance command "on the others". `test-author.md` says the same of its zone. Each old file that the close says changed gives a pending item `changed test`, whatever the status; when the close does not say, each of `old`, only with `DONE`.

**The stop.** `verification_stop_detail(v, open_, rest="")` is `NO_OWNER` (or the timeout sentence), then `rest`, the note of `run_rest`, then the open defects' note.

**The rest.** `run_rest` is asked at the two ends of `failed_verification` where the verification stops the run: no defect and no repair left, and no eligible defect. It gives `old_tests_note` first, and calls nothing when no phase has `cut_after`. Otherwise it runs `verify --rest` as a gate step, and sets `run["verification_rest"]`. The note goes to the end of the stop's detail at the first end, and, without its "; ", to `run["detail"]` at the second, which has none today. A step that gives no JSON gives the note "; the phases after the first red one could not be run".

`rest` reads `runs/verify.json`. The phase that cut decides: after `build` nothing runs, and the note says "; the phases after build were not run: they need it"; after one cut by time nothing runs either, and the note is "". Otherwise the phases with `cut_after` run whole, in order, in the time of one Bash call, none cutting the next; the note is "; also failing after <phase>: <names>", or "; the phases after <phase> pass" when none blocks (with "but for what failed before the run (<names>)" when some did, and "" when none ran: a phase nobody configured is no pass), with "(cut by time)" beside a name that was. The files of the last verification are not touched, and nothing is written in the ledger (`by=REST`).

## 7. Conventions
The repository's own. `core.py` stays loadable by the hook: it imports `old_tests` lazily, and `old_tests` imports nothing heavy at its top. Both engines give the same texts.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-013 · verify names an old test that nobody owns
  - Scenario: `pages/pages_test.py` in HEAD, of no package or zone; the tests passed at the baseline and now fail naming it: whole, with `./`, or as a bare name in the console's tail under a failing line with its package path.
  - Action: `agentic.py verify`.
  - Expected: `at_suspects` has it in `files` and in `old`, with its phase and the failing lines.
  - Must not: name a file that is not in HEAD, that a package or a zone owns, that is no test, or one of the flow's; pick one of two files with the same name; read a position over no baseline, or from a warning; name more than five, however many lines each gives.
  - Check: `.claude/bin/test_cycle_zzza.py`
  - WP: WP-01

- AC-014 · The test-author may write that file and no other
  - Scenario: the verification of AC-013.
  - Action: `open-stage acceptance --old`; writes through the hook as AT; `close-stage acceptance`.
  - Expected: the write to the old test passes and the close is OK; after the close the same write is refused.
  - Must not: open another old test; count the old test among the run's acceptance files; stay open after another `open-stage`; accept a new skip in it; make a plan that gives the file to a package invalid, when a run died with it open.
  - Check: `.claude/bin/test_cycle_zzza.py`
  - WP: WP-01

- AC-015 · One repair per run, in both engines
  - Scenario: a verification that fails with `at_suspects.old`.
  - Action: a run, with the test-author answering `DONE`, or `BLOCKER`.
  - Expected: with `DONE`, the stage is opened with `--old`, a full verification follows, and the result has one pending `changed test` for each old file changed, which does not make it REVIEW. With `BLOCKER`, the run stops with `no-owner`, the detail names the file, and the record has the reason.
  - Must not: stop because acceptance is red for a package's reasons; repair twice; repair while a package has a defect; open with `--old` when there is no old test.
  - Check: `.claude/bin/test_cycle_zzza.py`, and the comparison of the two engines.
  - WP: WP-01

- AC-016 · The rest of the phases, when the run stops
  - Scenario: types fail with no owner, and tests and acceptance fail too.
  - Action: `agentic.py verify`, `agentic.py verify --rest`; a run in both engines.
  - Expected: `--rest` runs tests and acceptance, each once, and prints them with the note; the run's detail begins with `NO_OWNER` and ends with that note, before QA's open defects if there are any; `verification_rest` has them; at the fix limit the detail is the note; the kind of the stop is still `no-owner`.
  - Must not: run after a failed build or a phase cut by time; run when nothing was cut, or when a fix cycle or a repair follows; change `runs/verify.json` or the ledger; hide that the step gave no answer.
  - Check: `.claude/bin/test_cycle_zzza.py`, and the comparison of the two engines.
  - WP: WP-01

- AC-017 · A short old value can be declared
  - Action: `validate` with `pins.literals: ["20"]`; read `/architect`.
  - Expected: the error, and the command, say to write it with its context, such as `toHaveLength(20)`.
  - Must not: accept a literal of fewer than 3 characters.
  - Check: `.claude/bin/test_cycle_zzza.py`
  - WP: WP-01

- AC-018 · Release
  - Action: read the repository's files; `agentic.py version-check`.
  - Expected: `NOTES["2.46.3"]` has a `fix:` note for `#361` and one for `#362`, and no `feat:`; every version has its notes; `plugin.json` says 2.46.3; `feedback.PENDING` has "changed test"; the guide and `/implement` name `verification_rest` and the changed test.
  - Must not: raise section 3 of `/implement` over its limit.
  - Check: `.claude/bin/test_cycle_zzza.py`, marked `FLOW_REPO_ONLY`; `version-check`; the suite's budget test.
  - WP: WP-01

### Work packages

#### WP-01 · The old tests and the rest of the phases
- Wave: 1. Files: section 4. ACs: AC-013 to AC-018.
- Patterns to mirror: `.claude/bin/scoping.py:84-95`, `.claude/bin/verification.py:782-800`, `.claude/bin/pipeline_repair.py:490-523`.
- Gotchas:
  - `_suspects` pops `_scan`: the lines are kept before it;
  - `verification` and `stage` import each other lazily; the new modules import both inside functions;
  - `stage.py`, `guardrail.py` and `launch.py` are at 800 lines, and the JS at 1630: what goes in is paid for there;
  - a gate command of the engines must begin with a word of `SEQ_COMMANDS`: `verify` and `open-stage` do;
  - `NO_OWNER` must stay at the start of the detail.
- Validation: `python3 -m unittest discover -s .claude/bin -p "test_*.py"`, `-s acceptance`, `-s qa`, `-s bench`, `-s bench/acceptance` (these two by hand and in CI: the manifest's phases are all taken), `node .claude/bin/test_workflow.mjs`, `python3 .claude/bin/agentic.py quality`, `python3 .claude/shared/shared_texts.py --check`.

```json wp-manifest
{
  "maintainer": true,
  "flow_version": "2.46.2",
  "stack": ["python", "typescript"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(node .claude/bin/test_workflow.mjs:*)"],
  "acceptance": {"files": [".claude/bin/test_cycle_zzza.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_zzza.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": [], "codemap": null},
  "pins": {"literals": [], "untouched": [
    {"file": "acceptance/test_docs.py", "reason": "it only checks that the README links to how-it-works.md"},
    {"file": "bench/acceptance/test_acceptance_bench.py", "reason": "it reads the version from plugin.json, whatever it is"},
    {"file": "bench/test_bench.py", "reason": "it reads the version from plugin.json, whatever it is"}]},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [],
     "files": [".claude/bin/old_tests.py", ".claude/bin/path_forms.py", ".claude/bin/verify_rest.py", ".claude/bin/verification.py", ".claude/bin/core.py",
               ".claude/bin/stage.py", ".claude/bin/launch.py", ".claude/bin/agentic.py", ".claude/bin/installer.py", ".claude/bin/pins_scan.py",
               ".claude/bin/pipeline.py", ".claude/bin/pipeline_parts.py", ".claude/bin/pipeline_repair.py", ".claude/bin/feedback.py",
               ".claude/workflows/agentic-implement.js", ".claude/workflows/pipeline-spec.json", ".claude/commands/architect.md",
               ".claude/commands/implement.md", ".claude/agents/test-author.md", ".claude/bin/test_cycle_zzp.py", ".claude/bin/test_releases.py", ".claude/bin/test_cycle_zf.py", "docs/how-it-works.md", ".claude/bin/upgrade_notes.py", ".claude/bin/upgrade_notes_old.py",
               ".claude-plugin/plugin.json", ".claude/flow-budget.json"],
     "acs": ["AC-013", "AC-014", "AC-015", "AC-016", "AC-017", "AC-018"],
     "mirror": [".claude/bin/scoping.py:84-95", ".claude/bin/verification.py:782-800", ".claude/bin/pipeline_repair.py:490-523"]}
  ]
}
```

## 9. Test strategy
The acceptance file first, red. A temporary repository (`test_agentic.Repo`) with real commands for `verify`, the stage and the hook; conformance scenarios for the repair and the stop in both engines. Then every suite as CI runs it.

## 10. Decisions
| Decision | Discarded | Why |
|---|---|---|
| The test-author repairs an old test that nobody owns | Only naming it in the stop | The user's choice. The rule is the one it already has: change a test only where the plan changed what it reads, and name the section; otherwise `BLOCKER`. |
| Each changed file is listed for a person | A second judge | The user's choice. A judge costs a call in each run; the diff is one file. |
| The old tests open by a record that verify wrote | Paths as arguments of the gate command | No quoting in two engines, and the agent that asks cannot choose the file. |
| The rest of the phases when the run stops | After every red phase; at the point of the cut when nobody answers | The user chose to pay only when nobody answers. The end is known only to the engine: a repair may still come, or QA's triage may clear the phase. |
| The rest's failures name no package | Giving them to their owners | The run ends: nobody would fix them. After a red type check they may also be its consequence. |
| No run of the older suite before the verification | The field project's first idea | See section 2. |
| An old test is judged by the verification, not by the close | `--expect green`, as for the acceptance tests | When the tests phase failed, acceptance did not run: a package's failure there would end the run at the close, with no fix. |
| No literal under 3 characters | 2 | "20" is in hundreds of lines; `toHaveLength(20)` is in the right one. |
| One repair per run for the acceptance tests and the old ones | One for each | The same call takes both when they fail together. A second round is a sign that a person must look. |

## 11. Risks and open questions
- The test-author could bend an old test that was right. The change is listed for a person, and nothing else compares it.
- An old test in a language whose runner prints neither the path nor the file name is not found: the stop is today's, with the rest of the phases.
- The rest costs the time of the phases that were left out, once per stopped run.
- The phases after a red type check may fail only because of it: the note says after which phase they ran.
- When the test-author's repair was used and another old test fails later, the run stops and names it.
- An old test whose name carries an `AC-NNN` that this plan also uses is given to the package of that criterion, as today, and this repair does not start.
- A position in a line of the console may be of a helper, not of the test that failed: the test-author answers `BLOCKER`, or changes a file a person then sees.
- Not measured: how many of the field's seven stops on old tests this would have solved. Their files are not known here.
- Rollback: revert the commit.

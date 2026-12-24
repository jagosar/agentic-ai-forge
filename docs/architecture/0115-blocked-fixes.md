# Architecture: a finding nobody can fix goes to a person instead of stopping the fix wave, and a wave with another blocker still gets its acceptance tests repaired (issues 355 and 358; agentic-flow 2.46.2, lot 1 of 2)
Type: fix · Size: standard

Executed by hand by the maintainer, tests first: each scenario and each test of `.claude/bin/test_cycle_zzy.py` that tells the new behaviour fails on main at b5f82c8. The version (2.46.2 in the notes and in `plugin.json`) belongs to the last lot. Written with Opus 5.6, the model the user confirmed.

## 1. Goal
Two stops of the field that lose work already paid for.
- **#355:** a confirmed finding sits on a file no package owns, or its fix needs files of several owners. The fix wave sends it to packages that may not edit those files; they answer `BLOCKED` and the run stops, before the fixes of the later waves, the verification, the re-review and QA. A finding that names no package's file at all must go to a person before anybody is launched. A package that turns out to be blocked must not stop the rest: its finding goes to a person with the reason, and the run goes on (the user's decision).
- **#358:** in an implementation wave, one package `BLOCKED` in design keeps the repair of the acceptance tests from running for the packages those tests block. The tests must be repaired and those packages finished; the wave then stops on what is left, and says it.

Reproduction: `python3 -m unittest test_cycle_zzk test_acceptance_v222` in `.claude/bin` on main at b5f82c8, whose tests pin both stops in the conformance scenarios: "a blocked package with a defect of its own is not handed over" ends at `fix wave 1` with WP-03's fix of wave 2 never launched; "a design blocker beside an acceptance blocker stops as before" ends with no call to the test-author.

## 2. Scope

### Included
- `findings.split_by_owner` and its JS twin: a finding whose file no package owns, and whose fix and evidence name no package's file, has `wp` null; one whose fix names a package's file goes to that package.
- Both engines: a package `BLOCKED` in a fix wave ends its own fixing, closes, and its open findings become pending items of type `blocked fix`.
- Both engines: the repair of a wave's acceptance tests runs with another package blocked beside it.
- The texts of `implement.md` and `docs/how-it-works.md`, the feedback report's word for the new pending type.

### Excluded (non-goals)
- A repair that may edit a file no package owns: a person decides, or amends the plan.
- Reading a fix's text for files that no package owns: it may name one only as an example, so a finding that can be fixed would go to a person. The blocked package says it instead.
- QA's defects: their `wp` is QA's, as today; one that a package cannot fix ends as `blocked fix`.
- A missing report, `NEEDS_CONTEXT`, and writes outside ownership: they stop the wave as today, fix waves included.
- Relaunching the package with the other blocker after the repair: the person does it with `only_wps`.

## 3. Stack
Python 3.9+ standard library and `unittest`; the workflow script in JavaScript, run by Node 18+ in its tests.

## 4. Repository structure
```
.claude/bin/findings.py                 WP-01  split_by_owner, _no_owner, _maybe_owned
.claude/bin/pipeline_parts.py           WP-01  stuck_fixes, repairable (for acceptance_blocked)
.claude/bin/pipeline.py                 WP-01  launch_wave, split_by_limit, pending_now, judge
.claude/bin/pipeline_repair.py          WP-01  repair_acceptance, fits_repair
.claude/workflows/agentic-implement.js  WP-01  the same, in JS
.claude/bin/feedback.py                 WP-01  PENDING gains "blocked fix"
.claude/commands/implement.md           WP-01  one line of the pending list; the line on acceptance repairs
docs/how-it-works.md                    WP-01  a glossary entry; Handed over; the acceptance repair
.claude/flow-budget.json                WP-01  measured
.claude/bin/test_cycle_zzy.py           AT
.claude/bin/conformance.json            maintainer (outside the run)  new and changed scenarios
.claude/bin/test_acceptance_v222.py, .claude/bin/test_cycle_zzk.py, .claude/bin/test_cycle_zzo.py, .claude/bin/test_pipeline.py, .claude/bin/test_workflow.mjs   maintainer (outside the run)  the tests of section 4b, and the summaries both engines are compared by
docs/architecture/0115-blocked-fixes.md maintainer (archive copy), with its row in docs/architecture/README.md
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| Who gets a finding | `.claude/bin/findings.py:235-273` | the owner of the first owned path of `file`; with none, the reviewer's `wp`, whoever it is; every other package whose files the fix names gets a part | read |
| A package fixes a caller nobody owns | `.claude/workflows/pipeline-spec.json:16`, `.claude/agents/implementer.md:56`, `.claude/agents/reviewer.md:31` | design 0011: a finding on an unowned caller goes to the package whose change broke it, which keeps it working from its own files; it answers `BLOCKED` only when it cannot | read |
| How a path is matched | `.claude/bin/findings.py:190-193`, `.claude/bin/findings.py:207-218`, `.claude/bin/findings.py:196-204` | whole paths, root removed, ASCII case folded; a `/` entry is a folder; a `:12` after the path is not removed | read |
| The JS twin | `.claude/workflows/agentic-implement.js:225-307` | line by line the same rules; the conformance scenarios compare both | read |
| A finding with no package | `.claude/bin/pipeline.py:669-730` | `unassigned`: a pending item `no WP`, never in a fix cycle; the result is REVIEW | read |
| A finding on an acceptance file | `.claude/bin/pipeline_repair.py:247-254` | only findings whose `wp` is no package are looked at: one the reviewer gave to a package went to that package | read |
| The marks of a wave | `.claude/bin/pipeline_parts.py:195-206` | a flaky claim, and a package in `handed`, close as done in a fix wave | read |
| What closes a blocked package today | `.claude/bin/pipeline.py:330-365`, `.claude/bin/pipeline_repair.py:353-361`, `.claude/bin/pipeline_repair.py:214-219` | handed over to a sibling, or waiting for the tests' repair | read |
| The end of a package's fixing | `.claude/bin/pipeline.py:185-192`, `.claude/bin/pipeline.py:479-486` | the limit is a count; flaky sets the count to the maximum, and the count also names the diffs the judges read (`.claude/bin/pipeline.py:535-570`), so it must not be changed for a package that made one attempt | read |
| A wave's repair | `.claude/bin/pipeline_repair.py:168-193`, `.claude/bin/pipeline_parts.py:464-471` | [] unless every other report is done | read |
| Opening some packages of a wave | `.claude/bin/stage.py:519-531`, `.claude/bin/stage.py:572-630` | `--only` refuses while a package left out is not `done` in the ledger; the close needs a state for every package it opened | read |
| The stop's code | `.claude/bin/run_history.py:20-52` | found by how the detail begins | read |
| Pending words of a report | `.claude/bin/feedback.py:42-45` | a type out of the list is told as "other" | read |
| Size limits | `.claude/quality-baseline.json:58`, `.claude/bin/pipeline.py` (786 lines), `.claude/workflows/agentic-implement.js` (1630 lines) | the JS file is at its allowance: every line it gains is paid by another; `pipeline.py` under 800 | read |
| Scenarios that pin today's stops | `.claude/bin/conformance.json:2139`, `.claude/bin/conformance.json:6790`, `.claude/bin/conformance.json:6873`, `.claude/bin/conformance.json:7019`: "a design blocker beside an acceptance blocker stops as before", "a handed over part the reviewer keeps open stops the run", "a blocked split part whose sibling is blocked too stops the run", "a blocked package with a defect of its own is not handed over" | they change. The first becomes "...: the tests are repaired and the wave stops" (`wave 1`, one repair). The second, "... goes to a person" (its re-review gains a second answer, NOT_ADDRESSED: REVIEW, two cycles, one `blocked fix`); the third, the same (NOT_ADDRESSED for all: two of them); the fourth keeps its name (NOT_ADDRESSED for all: REVIEW, not handed over, one `blocked fix`). They lose their `gate_fail`, since the closes pass | read |
| Tests that name them | `.claude/bin/test_acceptance_v222.py:160-172`, `.claude/bin/test_cycle_zzk.py:64-78` | the new names, and the new end of each run | read |
| A scenario whose stop goes away | `.claude/bin/conformance.json:2586`, `.claude/bin/test_cycle_zzo.py:79-85` | "a package waits for its tests while a later wave of the cycle stops": WP-03 is `BLOCKED` in code there; it must answer `NEEDS_CONTEXT` instead, so that the cycle still stops (the simulators cannot express a missing report: the functions' own tests cover it) | read |
| A direct test of the repair's condition | `.claude/bin/test_pipeline.py:374-383` | plain lists, and [] beside another blocker: it follows the function that replaces it | read |
| A finding that must stay the same object | `.claude/bin/test_owner_split_v2.py:97-102` | an absolute path that is not under the root names no owner and no unowned file: it stays as it is | read |

## 5. Data model
- A pending item `{"type": "blocked fix", ...the defect, "blocker": "<the report's blocker.missing>"}`, one per open defect, listed once (`pending_key`). They are listed when the package answers, so a run that stops or ends before the next review shows them; the next review and QA settle them: what they keep open is listed again, the rest goes; but a defect that only QA's repair of its tests reported stays.
- A finding with no owner has `"wp": null` and `"wp_from"`, the reviewer's; as a pending item its type is `no WP`, as today.
- No new key in the run's record.

## 6. Contracts between modules
```python
# .claude/bin/findings.py
def split_by_owner(findings, owners, root, callers=(), cut=False):  # callers: the items `agentic.py callers` gave the reviewer,
#   {symbol, defined_in, file, line, text}; `file` is compared ASCII case folded
    """As today when a path of `file` has an owner, when `file` holds no path, when there are no owners, when a path is
    a file of `callers` (design 0011: the package whose change may break it keeps it working), or when the
    finding's wp is no package (null, "AT": the repair of the test files may take it). When every
    path of `file` is without one:
    - and one of them may be a package's under another form (_maybe_owned): as today;
    - and the fix names files of packages: the finding stays with its wp if it is one of them, else it goes to the
      first of them in id order; the others get their part, as today. Its `file` stays the unowned one, with it and the package's files in `scope`;
    - and neither the fix nor the evidence names a package's file, not even as ./src/a.py or by its bare name: it has
      no owner. {**f, "wp": None, "wp_from": the reviewer's wp}, with no parts;
    - else (only the evidence names a package's file): as today, since that package may fix it from its own files."""

def _maybe_owned(path, owners):
    """The path may be a package's, written otherwise: it is absolute (the root was removed already, so it is under
    another one); or, without a leading ./ and a trailing :12, :12:5 or :12-20, it is owned, is a bare name, is a
    folder that holds owned files, or leaves out the first folders of an owned path: `b/x.py` for `src/b/x.py`, or for
    a package that owns `src/b/`. `C:/x` is absolute."""

# .claude/bin/pipeline_parts.py
def stuck_fixes(wp_ids, reports, closed):
    """{wp: missing} of the packages of a fix wave whose report is BLOCKED with a text in blocker.missing, but those in
    `closed` (handed over, waiting for the tests) and those whose blocker.in is "acceptance" or "flaky"."""

def repairable(wp_ids, reports):  # replaces acceptance_blocked, which goes
    """(blocked, others): the packages BLOCKED by the acceptance tests, sorted, and the other packages that did not
    finish, sorted. ([], []) with no blocked one, or when one of the others has no report."""
```
**A fix wave.** `launch_wave` asks `stuck_fixes` after `hand_over` and `await_tests`; those packages close as done, as the handed ones, and the engine keeps `self.stuck[wp] = missing` until a verification passes with nothing else of the package listed as `blocked fix`. Each defect they were given goes at once to `self.stuck_pending` as a `blocked fix`, once per `pending_key`; `pending_now` includes that list and `run["pending"]` is refreshed. `split_by_limit`: a defect of a package in `stuck` is not eligible, whatever its count, and goes to the same list. Only the defects QA reports while it repairs its tests (`repair_qa_tests`) go to `limit_pending`, also as `blocked fix`, whether the package was stuck before or answers `BLOCKED` in the cycle that repair starts: no later report holds them, so emptying the list would lose them. So the run goes on with the later waves, the verification, the re-review and QA; When a verification passes, `judge` drops from `stuck_pending` what an earlier verification said (`source` "verification") takes out of `stuck` the packages with no `blocked fix` left, and refreshes `run["pending"]`. It empties the list once QA has answered, before it sorts what is left: what the re-review calls ADDRESSED is gone, and the rest comes back through `split_by_limit`. `close_mechanical` prunes the list with the others.

When the verification after the block fails only on stuck packages, the run ends there, as at the limit of fixes today: its pending items are the verification's defect and the findings the package was given, both as `blocked fix`. When it also names another package, that one is fixed and the run goes on. The package's count of attempts goes up by one, as for any package that was launched.

```python
# .claude/bin/pipeline.py (JS: splitByLimit(defects, keep))
def split_by_limit(self, defects, keep=False):  # the eligible ones; keep: see list_stuck
# .claude/bin/pipeline_repair.py, RepairMixin (JS: listStuck, noteStuck)
def list_stuck(self, defects, bucket=None):  # each defect of a stuck package as a `blocked fix`, in `bucket`:
#   stuck_pending, or limit_pending for repair_qa_tests, which calls split_by_limit(impl, keep=True) and then refreshes
#   run["pending"]. Once per pending_key over the two lists together
def note_stuck(self, by_wp, wp_ids, reports, closed):  # after hand_over and await_tests: fills `stuck`, lists what they
#   were given, refreshes run["pending"], and returns their ids, which close as done
```

**The repair of a wave.** `repair_acceptance(wave, wp_ids, output)`: with others, the budget it needs is the repair and the blocked packages only, since the run stops after it. The stage reopens with `--only` the blocked and the others, only the blocked are launched, and the close names both, the others as `blocker`. The wave then stops with today's sentence (WAVE_STOPPED in the JS, a literal in Python) + "; the acceptance tests were repaired, and these packages are still open: WP-01 (design), WP-04 (NEEDS_CONTEXT)": the packages not done after it, each with its blocker's `in` or, without one, its status (`WP-01 (BLOCKED)`), or `no report`. With others, a first close that refused the stage for more than its states (`close_refused`) is not repaired either. When the second close refused the stage for more than its states (`close_refused`: a write outside ownership, the git state, no hook, content not allowed), today's sentence alone: the stage's check says why. `fits_repair(wave, blocked, others=())`: with others, 1 + the blocked packages. Without others everything is as today.

## 7. Conventions
Both engines the same, checked by the conformance scenarios. Lines of 120 characters; the JS file does not pass its line allowance.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-013 · A finding on a file nobody owns is named before anybody is launched
  - Scenario: `file` is `ui/shared.js`, in no package; the reviewer's `wp` is WP-01; the fix and the evidence name `ui/shared.js` only.
  - Action: `split_by_owner`, and a run in both engines.
  - Expected: `wp` null, `wp_from` WP-01, no parts; the run launches no fix, ends REVIEW and lists it as `no WP`. In the acceptance zone, the test-author's repair of test files takes it.
  - Must not: take a finding from a package that can fix it: `src/a.py:12`, `./src/a.py`, `a.py`, `x.py` and `b/x.py` for the owner of `src/b/`, an absolute path that ends in an owned one, a fix that names `src/a.py`, a plan without owners, a finding with no file; nor the caller a change broke (design 0011): `file` and `fix` name `ui/caller.js`, of no package, and the evidence names `src/a.py`; nor a caller of the list the reviewer got, whatever the finding names.
  - Check: `.claude/bin/test_cycle_zzy.py`, and the comparison of the two engines.
  - WP: WP-01

- AC-014 · A finding whose fix is in another package goes there
  - Scenario: `file` is `ui/shared.js`, in no package; `wp` is WP-01; the fix names `src/c.py`, of WP-03.
  - Action: `split_by_owner`, and a run in both engines.
  - Expected: one finding, of WP-03, with `wp_from` WP-01; none for WP-01.
  - Must not: launch WP-01; take from the test-author a finding on an acceptance file whose `wp` is no package and whose fix names `src/a.py`.
  - Check: `.claude/bin/test_cycle_zzy.py`
  - WP: WP-01

- AC-015 · A blocked package does not stop the fix wave
  - Scenario: WP-01 (wave 1) and WP-03 (wave 2) get findings; WP-01 answers `BLOCKED` in design.
  - Action: a run in both engines.
  - Expected, with a verification that passes: WP-03 is launched; the re-review and QA follow; the result is REVIEW with one `blocked fix` for each `pending_key` of WP-01 the re-review keeps open, with the reason; WP-01 is launched once in the run's fix cycles. When the re-review says ADDRESSED for all, nothing of it is pending. With a verification that fails on WP-01 alone, the run ends REVIEW with its findings and the verification's defect as `blocked fix`; with a later stop (a missing report of WP-03), the findings are listed too.
  - Must not: end OK with a blocked finding open; go on after a missing report, `NEEDS_CONTEXT`, a blocker with no reason, a flaky claim with no evidence or a write outside ownership; launch the package again in a later cycle, for a verification's defect either; list a finding twice; lose a defect that QA found while it repaired its tests, or list it again when QA repeats it; keep in pending a verification's defect that a later verification passed; name a diff that does not exist to a judge.
  - Check: `.claude/bin/test_cycle_zzy.py`, and the comparison of the two engines, whose summaries gain `blocked_fixes`: the package, the file and the reason of each one.
  - WP: WP-01

- AC-016 · The tests are repaired beside another blocker
  - Scenario: in wave 1, WP-01 is `BLOCKED` in design and WP-02 by an acceptance test.
  - Action: a run in both engines.
  - Expected: the test-author repairs, WP-02 runs again and WP-01 does not; the run stops at `wave 1` with the sentence of section 6, whose stop code is still `wave-blocked`; `acceptance_repairs` has the entry. The gate sees `open-stage 1 --only WP-01,WP-02` and `close-stage 1 WP-02=done WP-01=blocker`.
  - Must not: repair when a package gave no report, wrote outside ownership, before the repair or in it, or the budget does not pay for the repair and WP-02; go on to wave 2.
  - Check: `.claude/bin/test_cycle_zzy.py`, and the comparison of the two engines: the detail, the repairs and the gate's commands.
  - WP: WP-01

- AC-017 · The texts
  - Action: read `implement.md`, `docs/how-it-works.md` and `feedback.PENDING`.
  - Expected: the three name `blocked fix`; the guide's entry on handed over parts no longer says that a part blocked again stops the run.
  - Must not: raise the prompt budget by more than 200 bytes over main's 137810.
  - Check: `.claude/bin/test_cycle_zzy.py`, marked `FLOW_REPO_ONLY`.
  - WP: WP-01

### Work packages

#### WP-01 · Blocked fixes and the repair beside another blocker
- Wave: 1. Files: section 4. ACs: AC-013 to AC-017.
- Patterns to mirror: `.claude/bin/pipeline_repair.py:353-361`, `.claude/bin/pipeline_parts.py:172-192`, `.claude/bin/findings.py:235-273`.
- Gotchas:
  - the count of attempts names the diffs `WP.fix-N.diff` the judges read: never set it to the maximum for a stuck package, as `record_flaky` does;
  - `split_by_limit` is called for review and QA defects, for a verification's and for QA's repair: the rule goes there, once;
  - `test_cycle_zzm.py:442-444` compares `feedback.PENDING` with the literal `type: '...'` texts of the JS;
  - `pipeline.py` has 14 lines left: `note_stuck` and `list_stuck` go in `pipeline_repair.py`;
  - `pipeline.py` imports `acceptance_blocked` to re-export it, and `test_pipeline.py` reads it there: both become `repairable`;
  - a handed over package is not stuck; one whose sibling is blocked too, in the same wave or an earlier one, is. One handed over to a sibling that is blocked in a later wave is not: the next cycle gives it its part again, alone, and then it is;
  - the close of a repaired wave with others always answers REVIEW, since one is a blocker: that is no failure of the gatekeeper;
  - `--only` lists ids in order, the blocked and the others together;
  - `limit_pending` keeps the first item of a `pending_key`: the same finding is never both types.
- Validation: `python3 -m unittest discover -s .claude/bin -p "test_*.py"`, `-s acceptance`, `-s qa`, `-s bench`, `-s bench/acceptance`, `node .claude/bin/test_workflow.mjs`, `python3 .claude/bin/agentic.py quality`, `python3 .claude/shared/shared_texts.py --check`.

```json wp-manifest
{
  "maintainer": true,
  "flow_version": "2.46.1",
  "stack": ["python", "typescript"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(node .claude/bin/test_workflow.mjs:*)"],
  "acceptance": {"files": [".claude/bin/test_cycle_zzy.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_zzy.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": [], "codemap": null},
  "pins": {"literals": ["a design blocker beside an acceptance blocker stops as before", "a handed over part the reviewer keeps open stops the run", "a blocked split part whose sibling is blocked too stops the run", "a blocked package with a defect of its own is not handed over"], "untouched": [
    {"file": "acceptance/test_docs.py", "reason": "it only checks that the README links to how-it-works.md"}]},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [],
     "files": [".claude/bin/findings.py", ".claude/bin/pipeline_parts.py", ".claude/bin/pipeline.py", ".claude/bin/pipeline_repair.py",
               ".claude/workflows/agentic-implement.js", ".claude/bin/feedback.py", ".claude/commands/implement.md",
               "docs/how-it-works.md", ".claude/flow-budget.json"],
     "acs": ["AC-013", "AC-014", "AC-015", "AC-016", "AC-017"],
     "mirror": [".claude/bin/pipeline_repair.py:353-361", ".claude/bin/pipeline_parts.py:172-192", ".claude/bin/findings.py:235-273"]}
  ]
}
```

## 9. Test strategy
The scenarios of `conformance.json` first: both engines run each one and must agree on the result, the calls, the prompts, the gate's commands and the pending items. `test_cycle_zzy.py` checks the functions and what each scenario must show. Then every suite as CI runs it: `bench`, `bench/acceptance`, `quality` and `shared_texts.py --check` too, which the manifest's `verify` leaves out and are run by hand before the commit.

## 10. Decisions
| Decision | Discarded | Why |
|---|---|---|
| A blocked fix goes to a person and the run goes on | Stopping with a better sentence | The user's choice: the fixes of the later waves are made and judged, and the person gets one list. It costs the verification, the re-review and QA of that cycle. |
| This replaces a rule of design 0099: a finding given to one package stops the run when it is `BLOCKED` | Keeping it | It was the cheapest thing then; the field lost a wave of fixes to it. |
| The package is not launched again while something it was given is open | Another attempt; never again in the run | It said that its files cannot settle it. When all it had was a failure that another package fixed, its reason is over, and a later finding of its own is new work. |
| No owner only when nothing names a package's file | Also when the fix names the unowned file | Design 0011 gives a package the caller its change broke, and its fix names that caller. The field's finding on a shared component probably named the packages' files too: it is covered by `blocked fix`, not by this. |
| An ambiguous path stays with the reviewer's package | A person | A bare file name or a `:12` is a way of writing, not a missing owner. |
| The package with the other blocker is not relaunched after the repair | Relaunching it | It costs a call to hear the same: its blocker was the plan or another package's code. |
| The budget of a repair beside another blocker counts only the repair and the blocked packages | The rest of the run | The run stops after it. |

## 11. Risks and open questions
- A package that answers `BLOCKED` by mistake now costs a whole cycle of judges instead of a stop. The pending item says its reason.
- A blocked package may leave its files half changed. The verification that follows judges them; its defects are not sent back to that package.
- When the list of callers was cut (`cut`), no finding goes to a person for lack of an owner: the file may be a caller the list left out, and a package that cannot fix it says so (`blocked fix`).
- The field's findings are not known word by word: the scenarios follow the issue's description of the two shapes.
- The JS engine has no line left: what this adds is paid by one helper for the five places that list a pending item once, and by joining short statements; no behaviour of theirs changes, and the scenarios compare it.
- The plan was reviewed seven times, the most the user allows for a design. The last review's critical item (what an earlier verification said, listed by a later stop) is fixed here and has its scenario, and no eighth review read it. The code review of the branch then changed three things, each with its scenario: the lasting list for a package blocked first in the cycle of QA's repair, the end of a block, and the cut list of callers.
- Rollback: revert the commit.

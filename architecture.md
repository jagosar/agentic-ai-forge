# Architecture: package F of #244: one full verification at the end of a run (opt-in), a docs reason on every stop, tests no suite runs, secret scanners in CI, selectors no package owns, update says what was already failing, the informative line of a failure (issues 326, 325, 312, 314, 305, 300, 324; agentic-flow 2.41.0)
Type: feature · Size: standard

Executed by hand by the maintainer, tests first: each test of `test_cycle_zzi.py` fails on main 2ed75d3, except those that guard what already works.

## 1. Goal
- **#326 (the user's decision: "una completa al final"):** today every fix is followed by a whole verification, which takes about 15 minutes in xmm-next. With the opt-in key `scoped_until_final`, a scoped verification that passes is enough after a fix, QA does not rerun the whole suite, and one full verification runs over the final tree before the run can end `OK`.
- **#325:** a run that stops early leaves `docs: null`. `stop()` now records why the docs did not run.
- **#312:** a test file the run wrote that no `verify.tests` or acceptance report mentions gives a non-blocking pending item.
- **#314:** `validate` warns when CI runs a secret scanner and `verify` has no `security` phase.
- **#305:** `validate` warns when a criterion names a selector rendered by a file that no package owns in time.
- **#300:** `agentic.py update` marks each failing line of `validate` and `quality` as already there or new with this version.
- **#324:** a failure of several lines shows its first line with a failure marker, not just its first line.

## 2. Scope

### Included
- New module `scoping.py`: the scope of a scoped verify and the checks of `scoped_until_final`. `scoped_selection` and `_scope_argv` move there from `verification.py`, which is at its line limit and re-exports them.
- New module `unrun_scan.py`: the test files of the run that no report mentions.
- Both engines: the verification tail, the end of the run (moved out of the main loop into a helper), the QA prompts, `stop`, the pending item of #312, `run.verifications`.
- `receipt.py` and `run_history.py`: the verification mode and its counts.
- `lint_scan.py` (#314), `plan_text.py` (#305), `installer.py` (#300), `reports.py` (#324).
- `agentic-implement.js`: consecutive short declarations are joined to make room (the user's decision: compact, do not raise the allowance).
- Texts: `architect.md`, `qa.md`, `implement.md`, `how-it-works.md`; `NOTES["2.41.0"]`, `plugin.json`, the budget.

### Excluded (non-goals)
- Changing any gate, verification or QA prompt of a plan without `scoped_until_final` (#326). The other six issues apply to every plan.
- A list of covered paths in the manifest for #312 (the user chose the reports). A report with one case per command, as xmm-next's gate writes today, cannot answer, and the check then says nothing: the c51 case itself shows up only once that report has a case per test.
- Resolving a selector whose element does not exist yet (#305).

## 3. Stack
Python 3.9+ standard library and `unittest`; Node 18+.

## 4. Repository structure
```
.claude/bin/scoping.py                 WP-01  new: scope_of, dependents, until_final_errors/_warnings, scoped_selection, scope_argv
.claude/bin/unrun_scan.py              WP-01  new: test_names, unrun_tests
.claude/bin/verification.py            WP-01  uses both; prints unrun_tests
.claude/bin/manifest_check.py          WP-01  until_final_errors
.claude/bin/launch.py                  WP-01  pipeline-plan: scoped_until_final
.claude/bin/pipeline.py                WP-01  judge: end_run; stop: docs; note_retried: the pending item
.claude/bin/pipeline_repair.py         WP-01  verify_tail, full_verify, end_run
.claude/bin/pipeline_parts.py          WP-01  QA_AT_END, qa_prompt, unrun_item
.claude/workflows/agentic-implement.js WP-01  the same in JS; joined declarations
.claude/bin/receipt.py                 WP-01  metrics: verification mode and counts
.claude/bin/run_history.py             WP-01  the same in the history line
.claude/bin/lint_scan.py               WP-01  secret_warnings
.claude/bin/plan_text.py               WP-01  unowned_selectors
.claude/bin/reports.py                 WP-01  the informative line; all_names
.claude/bin/installer.py               WP-01  update: before and after; INSTALL_BIN
.claude/bin/agentic.py                 WP-01  validate prints the new warnings
.claude/commands/architect.md          WP-01  scoped_until_final
.claude/commands/implement.md          WP-01  tests never run, verifications
.claude/agents/qa.md                   WP-01  no full suite when the prompt says so
docs/how-it-works.md                   WP-01
.claude/bin/upgrade_notes.py           WP-01  NOTES["2.41.0"]
.claude-plugin/plugin.json             WP-01  2.41.0
.claude/flow-budget.json               WP-01  measured by test_lean
.claude/bin/test_definitions.py        WP-01  MANIFEST_FIELDS
.claude/bin/test_cycle_zzi.py          AT
.claude/bin/conformance.json           maintainer (outside the run)  new scenarios
.claude/bin/test_cycle_x.py            maintainer (outside the run)  its guard on --scope exempts the new scenarios by prefix
.claude/bin/test_pipeline.py           maintainer (outside the run)  verifications and docs_skipped in the summary
.claude/bin/test_workflow.mjs          maintainer (outside the run)  the same
.claude/flow-history.json              maintainer (last commit)
docs/architecture/0097-package-f.md    maintainer (archive copy), with its row in docs/architecture/README.md
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| The verification tail | `.claude/bin/pipeline_repair.py:418-435` | `full_verify` splits head and acceptance; `verify_tail` scopes only when `scope_next` is set, then runs the full one too (JS 790-806) | read |
| Where the scope is set | `.claude/bin/pipeline.py:630` | only after a failed verification (JS 1495) | read |
| A scoped verify QA's report clears | `.claude/bin/pipeline.py:605-616` | confirmed by a full verify, else the review opens (JS 1468-1482) | read |
| The main loop and the run's end | `.claude/bin/pipeline.py:636-706` | `judge` measures close to its 73-line allowance; JS `runAfterPlan` is at 128 of 128 | read |
| Docs at the end | `.claude/bin/pipeline_repair.py:310-317` | `docs_now` (JS 210-214) | read |
| `stop` | `.claude/bin/pipeline.py:88-90` | copies `run` (JS 600-602) | read |
| Notes on each verification | `.claude/bin/pipeline.py:446-454` | `note_retried(v)` sees every verification's JSON (JS `noteRetried`) | read |
| The scope of a scoped verify | `.claude/bin/verification.py:651-680` | `scoped_selection`, `_scope_argv` | read |
| `verify` and its output | `.claude/bin/verification.py:683-740` | `scoped`, `part`, `_print_verify` | read |
| The guard on scoped gates | `.claude/bin/test_cycle_x.py:179-185` | no conformance scenario outside its own has a `--scope` gate; the names that start with `scoped until final: ` are exempt | read |
| Rules of `scoped_tests` | `.claude/bin/manifest_check.py:226-246` | errors as sentences; the file is at 799 lines | read |
| CI files and their commands | `.claude/bin/lint_scan.py:39-57` | `CI_FILES`, `_ci_line(files, word)` | read |
| Files a criterion names | `.claude/bin/plan_text.py:45-58` | `unowned_files`; `_criteria_blocks(text)` | read |
| A failure's message | `.claude/bin/reports.py:66-78` | first line, 200 characters; it also feeds the comparison with the baseline | read |
| `update` | `.claude/bin/installer.py:156-182` | installs, then runs `UPDATE_STEPS` with the new flow | read |
| History and receipt | `.claude/bin/run_history.py:72-90` | one JSON line per run; the receipt's metrics are in `.claude/bin/receipt.py:70-84` | read |

## 5. Data model
- Manifest: `scoped_until_final` (boolean, default false).
- `run.verifications`: `{"mode": "full" | "scoped-until-final", "full": n, "scoped": n}`, the verifications that answered. A full one counts once, whether it took one gate call or two, and also when it failed. The history line and the receipt's metrics hold it as `verification_mode` (the receipt's `verifications` is already a number).
- A new pending type, `tests never run`: `files`, `problem`, no severity.

## 6. Contracts between modules

```python
# scoping.py
def dependents(manifest, ids):  # the ids plus every package that depends on one of them, directly or not; sorted
def scope_of(manifest, scope):  # None without scope or scoped_tests; else the sorted ids, with their dependents when
#   the manifest has scoped_until_final true
def until_final_errors(manifest):  # not a boolean -> error; true without scoped_tests -> error: "scoped_until_final:
#   needs scoped_tests, or there is nothing to run after a fix"
def until_final_warnings(manifest):  # true, an acceptance command and no acceptance.files_command -> warning: the whole
#   acceptance command would run after each fix
def scoped_selection(manifest, wps_ids, previous=None), scope_argv(template, files):  # moved as they are, with
#   FINDING_PATH_RE imported inside (verification imports this module); verification re-exports both, scope_argv also as
#   _scope_argv
# unrun_scan.py
def test_names(text, path):  # the test names a file declares, by its extension: Python and Ruby `def test_*`, Go
#   `func Test*`, JS/TS it/test/specify("...") with .skip/.only/.each, Pester `It '...'`, Java/Kotlin/C# a method after
#   @Test/[Fact]/[Test], Rust a fn after #[test], PHP `function test*`, Swift `func test*`; [] for any other.
#   A name filled in at run time (${x}, %s, <n>) is left out
def ran_names(manifest, key):  # the names in the report a command just wrote, or None; command_log.run_logged keeps them
#   with the result (`names`), a phase carries them as `_names` (popped before printing), so a replayed phase answers
#   with its own run's report and not with whatever wrote the file last
def unrun_tests(manifest, phases=()):  # the run's new test files (untracked, or added against HEAD) whose names appear, as whole
#   words, in no report. [] unless verify.tests and the acceptance command, those that exist, each have a readable report, and some
#   test file of the repository appears in one (a report with one case per command proves nothing). A file with no
#   recognised name is not judged. [] too when one of the phases passed on
#   its retry (`flaky`): the manifest's `retry` rewrites the report with only the tests it ran again. verify prints the list, [] included, only in the final
#   output of a full verification that passed, never in its head's.
# reports.py
def all_names(path):  # every test case's name, passed or not, with its class; None when the report is not readable
MARKER_RE  # --- FAIL, FAIL as a word at the line's start, panic:, Error, error:, Expected, expected, AssertionError
def known_lines(path):  # each failing case's line, as failure_text writes it ("FAILED <name>[ [<file>]] <line>"), once
#   per marker line of its message, each cut to MAX_MESSAGE; [] for a report that cannot be read. It reads the report
#   itself: what failed_tests returns does not change. verification.baseline adds them, through normal_failure like any
#   failure line, to the failures of a phase read from a report, so a case that holds several failures keeps them all known
def _message(node):  # the first line when it holds a marker or is the only one; else the first line with a marker;
#   else the first line. Cut to MAX_MESSAGE
# lint_scan.py
SCANNERS = ("gitleaks", "trufflehog", "ggshield", "detect-secrets")
def secret_warnings(manifest, files=None):  # one warning naming the scanner, the CI line and its file, when CI holds
#   one and verify has no security phase and no verify command names it. Its text: "CI runs the secret scanner <name>
#   (`<line>`, <file>) but verify has no 'security' phase: a secret reaches CI after a green run; add verify.security"
# plan_text.py
def unowned_selectors(manifest, text):  # for each criterion: the data-* attributes and #ids it names in backticks,
#   found in at most MAX_RENDERERS (3) files of
#   TEMPLATE_EXTS (.svelte .vue .jsx .tsx .html .astro .hbs .erb .cshtml .razor .php), tests left out (an #id starts with a letter and is found as id="x" or id='x';
#   data-step does not match data-step-x), none of them owned by a package whose wave is not after that of
#   the criterion's package (any wave when no package lists the criterion) -> "<AC> names <selector>, rendered by <files>, which no package owns by its wave: ..."
# installer.py
def update(target, allow_dirty=False):  # when the target exists and has .claude/bin/agentic.py, that flow runs
#   UPDATE_STEPS before the install, with PYTHONDONTWRITEBYTECODE=1 so that it writes nothing; each of the last
#   UPDATE_TAIL lines of a failed step, but a JSON summary, is compared with all the lines of the earlier run and printed as "  [already there] ..." or "  [new with this version] ..."; a run that
#   could not start, that ends in a traceback, or whose output has a line starting with "Usage:" or "Uso:" (an
#   earlier flow with no --finished), is no comparison: the lines carry
#   no mark and one line says "not compared with the version before"
```

**Engines, `scoped_until_final` (#326).** `owes_full` / `owesFull` starts false.
1. After any fix cycle (verification, review or QA), the scope is the fixed packages; `verify --scope` adds their dependents. Without the key, only the cycle after a failed verification is scoped, as today.
2. A scoped verify runs as one call, `verify --scope … + open-stage review + callers`. When it passes, `owes_full` is set and the run goes on with the review. When it fails, it is a normal failed verification. When QA's report clears every failure of a scoped verify, the run also goes on and owes a full one, instead of running it there.
3. Every full verify that passes clears `owes_full`. The one after the waves is full, as today, and so are those after a repair of tests no package owns.
4. **The end.** When nothing is left to fix, `owes_full` is set, and the run would end `OK` or its docs would run (`docs_safe`), the order is: close QA; the full verify, with no review opened after it; then the docs. Its commands are those of `full_verify` without `open-stage review` and `callers`: `verify --no-acceptance`, then `verify --acceptance-only`; or `verify` alone without acceptance. If it passes, it goes through `note_retried`, it is `run.verification`, `run.pending` is refreshed, and the run ends as today. If it fails, `run.result` goes back to `REVIEW` first, so no later exit can return `OK`, `run.docs` goes back to null, and the main loop takes the steps as any failed verification, within the usual limits. A run that ends `REVIEW` for other reasons does not run it, and says so: `run.detail` gets "the last fix was verified in scope only: the full verification did not run" (only at the run's end, not when a failed verification ends it), after `QA_NOT_RUN_DETAIL` and "; " when that is there too.
5. **QA.** While the run owes a full verify and, with the key, in a test repair, QA's prompt drops "and the full suite again" and ends with `QA_AT_END`:
   ` This run verifies the whole project once, at its end: do not run the full suite now, whatever your instructions say. Run the tests in your zone and those of the packages named above, if any.`

**Engines, the rest.**
- `stop` sets `docs` to `{"skipped": "the run stopped at <stage>"}` when the plan has been read, has docs and `run.docs` is empty (#325). JS declares `const plan` after its first possible `stop` (a dead hook, at prepare), where reading it would throw: a `let docsPlanned = false`, set right after the plan is read, answers instead. The exit that ends a failed verification at the fix limit does not pass through `stop`: when the plan has docs, it records `docs_skip_reason([], <QA's status, or None before QA>, pending, blocking)`, such as "blocking pending: fix limit reached".
- `note_retried` / `noteRetried`: when a verification's JSON has `unrun_tests`, the item of #312 is replaced (or removed when the list is empty), and `pending_now` lists it. `verify` prints the key only for a full verification that passed.
- `end_run` / `endRun` (RepairMixin; JS outside `runAfterPlan`) holds the run's end. It returns the finished run, or the steps of a failed final verify for the loop.

## 7. Conventions
No type annotations, as in the existing code; standard library only; lines up to 120 characters; files up to 800 lines; functions up to 60.
- `verification.py` is at 800 lines, `manifest_check.py` at 799 and `launch.py` at 800: what they gain, they give up.
- `agentic-implement.js` stays within 1600 + 30 lines and 64 long lines. A join only puts two declarations on one line: it changes no expression.
- These keep their own `const` line, since tests look for it: `RETRIED_PROBLEM`, `RELAUNCH`, `ACCEPTANCE_CONFLICT_DECISION`, `PIN_PATH`, `PIN_MAX_ARGS`, `REFUTE_CONFIDENCE`. The joins come first: the file is at 1629 of 1630 lines.
- The engines' prompts, texts and pending items are identical.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · One full verification at the end
  - Expected, in both engines, with `scoped_until_final`:
    - "scoped until final: a QA fix is verified in scope and the whole project once at the end": the gates after the fix are `verify --scope WP-02`, `open-stage review`, `callers`, `close-stage review REVIEW=pass`, `open-stage qa`, then, after QA's last close, `verify --no-acceptance` and `verify --acceptance-only`, before `codemap` and `open-stage docs`; result `OK`; `verifications` is `{"mode": "scoped-until-final", "full": 2, "scoped": 1}`; QA's re-check prompt holds `QA_AT_END` and not "the full suite again";
    - "scoped until final: a final verification that fails goes to a fix cycle" ends `OK` with 2 fix cycles and a second full verify at the end;
    - "scoped until final: a verification fix goes to the review after its scoped verify": `open-stage review` follows `verify --scope WP-02`, QA's first prompt ends with `QA_AT_END` (its suite would run whole), and the run ends `OK` with 2 full verifies;
    - "scoped until final: no fix, one verification" has one full verify and no scoped one;
    - "scoped until final: a run held by a defect does not pay for the full one" ends `REVIEW`, with the detail sentence and no full verify after the fix;
    - "scoped until final: final verifications that keep failing end in REVIEW" ends `REVIEW` with pending `fix limit reached`, and its docs reason is "blocking pending: fix limit reached";
    - "scoped until final: a scoped failure that QA's red tests explain still owes the full one" opens the review with no full verify there, and ends `OK` with one at the end;
    - `dependents` of WP-01 in a chain WP-01 <- WP-02 <- WP-03 gives the three, and `verify --scope WP-01` reports them in `scope.wps`;
    - `scoped_until_final` as a string, or true without `scoped_tests`, is an error of `validate`; without `files_command`, a warning.
  - Must not: change, with #326, any gate, prompt or result of a plan without the key; end `OK` while a full verify is owed.
  - Check: `test_cycle_zzi.py`; `test_pipeline.py` compares the engines.
  - WP: WP-01

- AC-002 · A stop says why the docs did not run
  - Expected: a run with docs that stops at verification has `docs` `{"skipped": "the run stopped at verification"}` in both engines; a plan without docs keeps null; docs already reported are kept.
  - Must not: hide a docs report.
  - Check: `test_cycle_zzi.py`.
  - WP: WP-01

- AC-003 · A test file no suite runs is reported
  - Expected: with JUnit reports for both commands, a new `tests/test_b.py` that neither mentions gives `unrun_tests` `["tests/test_b.py"]` in a passing full `verify`, one that is mentioned gives none, and the scenario "a test file no suite runs is pending" ends `OK` with pending `tests never run` in both engines.
    - It says nothing when a command has no report, when a phase passed on its retry, when no test file appears in the reports, in a scoped or failed verify, or for a file with no recognised test.
  - Must not: block the run.
  - Check: `test_cycle_zzi.py`.
  - WP: WP-01

- AC-004 · validate sees the secret scanner and the selector
  - Expected:
    - a CI file with `gitleaks git --exit-code 1 .` and no `security` phase gives one warning with the command and the file; none with a `security` phase, with the scanner in another verify command, or when the CI line is a comment;
    - a criterion that names `li[data-step]`, rendered by `web/StepTrace.svelte`, gives one warning when no package owns it or only one of a later wave does; none when its own or an earlier package owns it, when more than 3 files hold it, or when only tests do.
  - Must not: fail `validate`.
  - Check: `test_cycle_zzi.py`.
  - WP: WP-01

- AC-005 · update says what was already failing
  - Expected: with a `quality` violation already in the target, its line is printed as `[already there]`; a violation only the new flow reports, as `[new with this version]`; a target with no flow, or whose flow cannot run the step, gets one line that says so. The exit codes do not change.
  - Must not: commit, or write anything before the install's own guard.
  - Check: `test_cycle_zzi.py`.
  - WP: WP-01

- AC-006 · The informative line of a failure
  - Expected: the message `gate test ? xmm-next/catalog [no test files]\n--- FAIL: TestX\n…` is shown as `--- FAIL: TestX`; one whose first line holds a marker, or with no marker at all, keeps its first line. A baseline from before this version compares that phase by phase, not line by line. With a baseline where one case held `--- FAIL: TestX` and `--- FAIL: TestY`, a verification that shows only `--- FAIL: TestY` is a pre-existing failure.
  - Must not: turn a failure that was there before the upgrade into a regression.
  - Check: `test_cycle_zzi.py`.
  - WP: WP-01

- AC-007 · Release 2.41.0
  - Expected: `version-check` passes; `NOTES["2.41.0"]` names 326, 325, 312, 314, 305, 300 and 324; each issue written as `#326` and each note with its `fix:`, `feat:` or `breaking:` prefix; the history line, from `result.get("verifications")`, and the receipt's metrics hold the verification mode and counts; `architect.md` documents `scoped_until_final`.
  - Must not: change a published note, or name a version in how-it-works.
  - Check: `test_cycle_zzi.py`.
  - WP: WP-01

### Work packages

#### WP-01 · Package F
- Wave: 1. Files: section 4. ACs: AC-001 .. AC-007.
- Patterns to mirror: `.claude/bin/pipeline_repair.py:310-345`, `.claude/bin/lint_scan.py:39-73`, `.claude/bin/plan_text.py:45-58`.
- Gotchas:
  - a new module goes in `INSTALL_BIN`, or installed projects break;
  - the message of #324 also feeds the comparison with the baseline: a baseline phase read from a report carries `"message_form": 2`;
  - `update` runs the target's own flow before the install, which must not write there: `validate --finished` and `quality` only read;
  - how-it-works gets added text only, with no version.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_cycle_zzi.py`, `test_pipeline.py`, and the full verify.

```json wp-manifest
{
  "maintainer": true,
  "flow_version": "2.40.0",
  "stack": ["python", "typescript"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(node .claude/bin/test_workflow.mjs:*)"],
  "acceptance": {"files": [".claude/bin/test_cycle_zzi.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_zzi.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": [], "codemap": null},
  "pins": {"literals": ["2.40.0"], "untouched": [{"file": "acceptance/test_docs.py", "reason": "it checks links, headings and lengths of the guides; how-it-works only gains text"}, {"file": "bench/acceptance/test_acceptance_bench.py", "reason": "it reads the version from plugin.json, whatever it is"}, {"file": "bench/test_bench.py", "reason": "it writes its own plugin.json in a temp dir"}]},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [],
     "files": [".claude/bin/scoping.py", ".claude/bin/unrun_scan.py", ".claude/bin/verification.py", ".claude/bin/manifest_check.py", ".claude/bin/launch.py", ".claude/bin/pipeline.py", ".claude/bin/pipeline_repair.py", ".claude/bin/pipeline_parts.py", ".claude/workflows/agentic-implement.js", ".claude/bin/receipt.py", ".claude/bin/run_history.py", ".claude/bin/lint_scan.py", ".claude/bin/plan_text.py", ".claude/bin/reports.py", ".claude/bin/installer.py", ".claude/bin/agentic.py", ".claude/commands/architect.md", ".claude/commands/implement.md", ".claude/agents/qa.md", "docs/how-it-works.md", ".claude/bin/upgrade_notes.py", ".claude-plugin/plugin.json", ".claude/flow-budget.json", ".claude/bin/test_definitions.py"],
     "acs": ["AC-001", "AC-002", "AC-003", "AC-004", "AC-005", "AC-006", "AC-007"], "mirror": [".claude/bin/pipeline_repair.py:310-345", ".claude/bin/lint_scan.py:39-73", ".claude/bin/plan_text.py:45-58"]}
  ]
}
```

## 9. Test strategy
`test_cycle_zzi.py` and the conformance scenarios first; `test_pipeline.py` compares both engines; then every suite.

## 10. Decisions

| Decision | Discarded | Why |
|---|---|---|
| #326: opt-in, one full verify at the end (user's choice) | No full verify at all | The user's words, and a run no full suite has seen could hide a regression. |
| #326: the first verification stays full | Scoping it | Every package has just changed. |
| #326: a fix after the review is scoped too (decided without asking) | Only verification and QA fixes | It is the same cycle: review and QA findings are fixed together. |
| #326: a run that ends `REVIEW` with work left does not pay for the final verify (decided without asking) | Always running it | It cannot end `OK` anyway, and the relaunch after the hand fix verifies the whole project. |
| #326: repairs of tests no package owns are followed by a full verify, as today | Scoping them | There is no package to scope to. |
| #326: a scoped verify covers the dependents only with the key | Always | A plan without the key keeps its cost: its full verify follows anyway. |
| #312: the reports decide (user's choice) | A list in the manifest | Nothing to write or keep up to date. |
| #324: the comparison with an old baseline is by phase | A separate display field | The line shown and the line compared stay the same text. |
| Compact the JS (user's choice) | Raising the allowance | Joined declarations keep every expression. |
| One release | Two | All seven are one lot, and one release a day is the written pace. |

## 11. Risks and open questions
- #326: with the key and no `acceptance.files_command`, each fix still runs the whole acceptance command. For xmm-next, where that takes about 15 minutes, `files_command` is what saves the time; `validate` warns.
- #326: a regression outside the scope is found at the end, not after the fix that caused it, and costs a fix cycle then.
- #324: only the first marker line is shown, so a new failure after an old one inside the same case stays hidden, as today.
- #312: a test that only `build`, `types` or `lint` runs is reported too, when both suites have a report.
- #326: when QA or the test-author repairs what the final verification found, QA's next pass is a full one, as today.
- #312: a test name used in two files counts for both, so the second file can go unnoticed.
- #305: an attribute built at run time is not found.
- #300: a message reworded between versions shows as new.
- Rollback: install 2.40.0; without the key, #326 changes nothing.

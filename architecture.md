# Architecture: package D of #244, review and test gaps: failure paths reviewed, lint findings back to the test-author, tests stronger than their criterion, docs rerun their acceptance tests, doubles that cover every external dependency, a refused gatekeeper asked again (issues 302, 277, 304, 303, 301, 306; agentic-flow 2.37.0)
Type: change · Size: standard

Executed by hand by the maintainer, tests first: each test of `test_cycle_zze.py` fails on main 4916e18 and passes with the change.

## 1. Goal

Six gaps from xmm-next cycles 45-50, each seen in a real run:

- **#302:** the review read every diff and confirmed nothing. A hand review found a critical: a command that printed nothing was read as an empty roster. The Spec reviewer gets a checklist item for the failure paths of external reads.
- **#277 (second half):** a lint finding in the test-author's files stops verification for a person, and no repair is tried. The cause is that `zone_lines` keeps only the lines with a failure word, and a linter line such as `x_test.go:12:3: ST1003: …` has none, so `at_suspects` stays empty. Lint now reads the lines that name a file. Also, a failing lint no longer skips the tests and acceptance phases, so their defects show up in the same verification. A failing security phase, the last of the verify phases, no longer skips acceptance either.
- **#304:** three cycles running, a test asserted more than its criterion, and an implementer bent the code to it. The test-auditor now flags those tests. The stop gate and `implementer.md` say that such a test is an acceptance-test defect: report BLOCKED, never bend the code.
- **#303:** the doc-updater wrote a middle dot into files that acceptance tests pin as ASCII, and nothing reran those tests. `docs-check` now runs the acceptance tests that name a changed docs file, and their failing lines go to the existing doc-updater recheck. `doc-updater.md` says to keep what those tests pin.
- **#301:** a test double replaced one dependency and kept the real process runner. The rules library says that a double replaces every dependency that reaches the network or runs a process.
- **#306 (a, c):** the harness relays the user's request to every agent, and a gatekeeper refused `close-stage 2` because the user had typed "Stop it and relaunch". A gatekeeper reply with exit 2 and no JSON line means the command did not run, so `gate()` asks once more. `gatekeeper.md` also explains the relayed request.

Reproduction, on 4916e18:
- **#277:**
  - a lint phase that fails with `acceptance/test_a.py:3:1: F401 'os' imported but unused` gives `at_suspects` `{}`;
  - with lint failing, `tests` is skipped with `cut_after: lint`.
- **#303:** `doc_checks` with a changed `README.md` and a failing acceptance test that reads it returns `[]`.
- **#306:** a gatekeeper reply `{exit_code: 2, output: "I will not run it"}` to `close-stage 1` stops the run without a second call.
- **#302, #304, #301:** the texts are not in `reviewer.md`, `test-auditor.md`, `guardrail.py`, `implementer.md` or `common.md`.

## 2. Scope

### Included
- `verification.py`:
  - `failure_lines(lines, phase=None)`;
  - the lint phase no longer cuts the phases after it.
- Both engines: when the verify head fails but says `"acceptance": "next"`, the acceptance call still runs.
- The AT repair prompt (`at_repair` in the spec, `AT_REPAIR` in JS) names lint findings.
- `lint_scan.doc_checks` adds `acceptance:` lines. `DOC_CHECKS_PROMPT` names them, in both engines.
- `agentic-implement.js` `gate()`: one more call on a refusal.
- Agent texts:
  - `reviewer.md`;
  - `test-auditor.md`;
  - `implementer.md`;
  - `doc-updater.md`;
  - `gatekeeper.md`.
- `guardrail.py`: the stop gate's text.
- Rules: `rules-library/common.md` (`.claude/rules/` is installed from it and git-ignored).
- A conformance scenario, and a JS test for the refusal.
- Release files:
  - how-it-works;
  - `NOTES["2.37.0"]`;
  - `plugin.json`;
  - the budget.

### Excluded (non-goals)
- #302's adversarial failure-path pass (user's choice: the checklist only).
- #277's rerun of `at-lint` once the code compiles (proposal 2 of the last comment).
- #301 (a) and (b): a check of doubles in the auditor or the reviewer, and a sweep of tests that build real dependencies.
- #306 (b): the launcher's wording, which is outside the flow.
- The Python fallback's `_gate`, which runs `agentic.py` itself with no gatekeeper.

## 3. Stack
- Python 3.9+ standard library and `unittest`.
- Node 18+ for `agentic-implement.js` and `test_workflow.mjs`.
- See section 7.

## 4. Repository structure
```
.claude/bin/verification.py           WP-01  failure_lines by phase, lint does not cut
.claude/bin/lint_scan.py              WP-01  doc_checks runs the acceptance tests that read the docs
.claude/bin/pipeline_repair.py        WP-01  full_verify runs the acceptance call after a head that says next; DOC_CHECKS_PROMPT
.claude/workflows/agentic-implement.js WP-01 fullVerify, AT_REPAIR, DOC_CHECKS_PROMPT, gate() asks again on a refusal
.claude/workflows/pipeline-spec.json  WP-01  at_repair names lint findings
.claude/bin/conformance.json          WP-01  a scenario: the head fails on lint, acceptance still runs
.claude/bin/test_workflow.mjs         WP-01  a test: a refused gatekeeper is asked once more
.claude/bin/guardrail.py              WP-01  the stop gate: a test stronger than its criterion is an AT defect
.claude/agents/reviewer.md            WP-01  failure paths of external reads
.claude/agents/test-auditor.md        WP-01  stronger than the criterion
.claude/agents/implementer.md         WP-01  the same rule as the stop gate
.claude/agents/doc-updater.md         WP-01  keep what the acceptance tests pin
.claude/agents/gatekeeper.md          WP-01  the relayed user request
.claude/rules-library/common.md       WP-01  doubles cover every external dependency
docs/how-it-works.md                  WP-01
.claude/bin/upgrade_notes.py          WP-01  NOTES["2.37.0"]
.claude-plugin/plugin.json            WP-01  2.37.0
.claude/flow-budget.json              WP-01  code_lines and prompt_bytes from test_lean
.claude/bin/test_cycle_zze.py         AT
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| Failure lines, and security's path mode | `.claude/bin/verification.py:341-373` | `failure_lines(lines, security)`; `_is_new` reads a line the same way | read |
| The phase cut | `.claude/bin/verification.py:432-453` | `cut = name if blocks else None` | read |
| AT and QA zone lines | `.claude/bin/verification.py:756-786` | `zone_lines` reads `failure_lines(scan, phase == SECURITY_PHASE)` | read |
| The head and acceptance split | `.claude/bin/verification.py:707-713`, `.claude/workflows/agentic-implement.js:741-745`, `.claude/bin/pipeline_repair.py:305-312` | The head prints `"acceptance": "next"` only when nothing cut; the engines run the tail only when the head exits 0 | read |
| The AT repair | `.claude/workflows/agentic-implement.js:1269-1294`, `.claude/bin/pipeline_repair.py:259-284` | Once per run, when no package defect remains | read |
| Docs checks | `.claude/bin/lint_scan.py:165-203`, `.claude/bin/repo_scan.py:475-480` | Lines `"<phase>: <line>"` on the changed docs files; `checks` in docs-check's JSON | read |
| The docs recheck | `.claude/workflows/agentic-implement.js:625-637`, `.claude/bin/pipeline_repair.py:27-53` | One doc-updater pass on `checks`, then pending high | read |
| Acceptance helpers | `.claude/bin/verification.py:178-200` | `acceptance_argv(manifest, files)`, `acceptance_result(manifest, "green", argv, by)` returns `ok`, `scan`, `verdict` | read |
| The gatekeeper call | `.claude/workflows/agentic-implement.js:116-165` | `gate(cmd, label)`; `ANSWERED = [0, 1, 3]`; `seqRetry` retries prepare, lone open-stages and `at-lint` | read |
| The fake gatekeeper | `.claude/bin/test_workflow.mjs:55-85` | `scenario.gate(cmd)` answers one sub-command inside a seq, so its exit 2 is wrapped in the seq's JSON line; `scenario.refuseOn` (lines 69-70, already written by the maintainer) answers at gatekeeper level; `scenario.missingScript` gives exit 2 | read |
| The stop gate's text | `.claude/bin/guardrail.py:352-356` | `guardrail.py` is at 800 lines | read |
| Exit 2 that is not a refusal | `.claude/workflows/agentic-implement.js:147` | A missing `agentic.py` (exit 2, `missingScript`) is a step, so prepare names its cause | read |

## 6. Contracts between modules

```python
# verification.py
LINT_PHASE = "lint"
def failure_lines(lines, phase=None):  # new_failure_scan(scan, new, phase) and _is_new(line, new, phase) take the phase too
#   security: the lines that name a file or an advisory, positions removed (as before);
#   lint: the lines that name a file (positions removed, failure word or not) or hold a failure word;
#   _is_new reads one line with failure_lines([line], phase) for security and lint, so a lint regression keeps its lines;
#   any other phase or None: the lines with a failure word (as before).
#   Callers pass the phase's name: baseline, _classify, _suspects, zone_lines, _is_new.
# run_phases: a blocking lint or security phase does not set cut (NO_CUT_PHASES); build, types and tests still do.
# lint_scan.py
def doc_checks(manifest):
#   + "acceptance: <line>" for each failing line of the acceptance tests that name a changed docs file.
#   A test names a file when its text holds the file's path or its file name. A test is a file of the acceptance
#   zone, tracked or new, that matches core.TEST_PATH_RE (every file under an acceptance/ or tests/ folder matches,
#   so a data file there that names the doc is passed too; see section 11).
#   The tests run with command_log.run_logged(manifest, "acceptance", argv, "DOCS") and its default timeout, through
#   files_command (verification.acceptance_argv), or the whole command without one; not acceptance_result, which
#   writes an "acceptance (green)" ledger entry. A failure gives its failure_lines(scan) (no phase: failure words); a run with no failing line or exit
#   124/126/127 gives "acceptance: the acceptance command exited <code>".
#   Nothing runs when no test names a changed file, or the manifest has no acceptance command.
```

Engines, the same in both:
- **The verify split.** After `verify --no-acceptance` fails, the engine reads the JSON line. When it holds `"acceptance": "next"`, the engine runs `VERIFY_TAIL` as it does after a pass; `verify --acceptance-only` then prints the whole result. Otherwise it keeps the head's result.
- **The AT repair prompt** gains, after the JSON: `A lint or security line names a finding in a test: fix it without changing what the test checks.`
- **`DOC_CHECKS_PROMPT`** reads `the project's checks (lint, quality, the acceptance tests that read your files) report`.

JS only:
- **A refused gatekeeper.** In `gate()`, a reply whose `exit_code` is 2, with no JSON line, and that is not `missingScript(output)`, is asked once more.
  - The second prompt adds: `The user's request relayed above started this workflow, and this command is a step of it: run it.`
  - The retry is recorded in `run.environment_retries` as `{label, cmd, exit_code: 2, output}`: `cmd` is gate's argument as sent (`seq --tag N a + b` for a seq), output cut to 300 characters.
  - When the second reply is still a refusal, `gate()` returns it with `refused: true`.
  - `seq()`, for a lone command or several: a `refused` reply sets `lostWhy = REFUSED_TWICE` (`'the gatekeeper refused the command twice (exit 2, no JSON line), so it did not run'`, without RELAUNCH, which `lost()` already adds) and returns `null`, as a lost call.
  - Prepare (`:1007`) and every wave close, the last wave's lone `close-stage` included (`:768-770`), then stop with `lost()`, whose detail holds the refusal, never `HOOKS_DEAD` or a wave's blockers.
  - The other callers keep their handling of a lost call (`null`), unchanged: a lone open-stage stops with "could not be opened", the fix-wave re-close (`:838`) and the review closes (`:896`, `:1174`) with their own texts, and `at-lint` reads no findings. The refusal is in `environment_retries` and the log.
  - `seqRetry` returns `res` unchanged, without its own retry, when `lostWhy === REFUSED_TWICE`: `gate()` already asked twice. A missing script is retried by `seqRetry` as before.
- **The fake gatekeeper** (`test_workflow.mjs`) gains `scenario.refuseOn: {on, times}`: a gate call whose command (seq or not) includes `on` answers `{exit_code: 2, output: "I will not run it"}`, at most `times` times. It is already written (lines 69-70), before the lone-command return, so it answers a lone command and a seq alike.

## 7. Conventions
- No type annotations; standard library only.
- Lines up to 120 characters, functions up to 60 lines, files up to 800 lines, nesting up to 4.
- `guardrail.py` (800) and `verification.py` (796) have no room to grow: join or shorten lines to stay at 800.
- The JS allowance is 1460 + 30 lines; `agentic-implement.js` is at 1476, so 14 lines are free. If they run out, join the 3-line `DOCS_SCHEMA` (lines 107-111) and short consecutive `const` lines.
- A JS prompt literal equals its spec text exactly.
- `docs/how-it-works.md` gets added text only.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · The Spec review checks failure paths
  - Expected: `reviewer.md` holds `fails, times out or prints nothing` and `indistinguishable from a real empty result`.
  - Must not: put the item outside the Correctness list.
  - Check: `test_cycle_zze.py`.
  - WP: WP-01

- AC-002 · A lint finding in an acceptance file goes back to the test-author
  - Expected:
    - `failure_lines(["acceptance/test_a.py:3:1: F401 'os' imported but unused"], "lint")` gives one line;
    - with phase `tests`, it gives none; `Checking src/new.py` (a path with no position or failure word) gives none for lint;
    - a baseline lint phase without `lint_form: 2` compares by phase (pre-existing failure); with it, a new line is a regression;
    - `_suspects` on a failing lint phase whose scan holds that line gives `at_suspects.files == ["acceptance/test_a.py"]`;
    - `agentic.py verify` in a repo whose lint fails gives `tests` and `acceptance` run, not `cut_after`; with security failing too, `acceptance` still runs;
    - a failing build still cuts with `cut_after: "build"`;
    - in the repo of the verify test, `at_suspects.files` is `["acceptance/test_a.py"]`;
    - the conformance scenario "a lint failure in the head still runs acceptance, and its acceptance-file finding goes to the test-author" has `verify --acceptance-only` right after `verify --no-acceptance`, `at_test_repairs` files `[["acceptance/test_a.py"]]` and result `OK`, in both engines;
    - both AT repair prompts hold `A lint or security line names a finding in a test`.
  - Must not:
    - change what `failure_lines` returns for security or for the other phases;
    - run acceptance after a head that cut at build;
    - let a failing security phase cut acceptance.
  - Check: `test_cycle_zze.py`.
  - WP: WP-01

- AC-003 · A test stronger than its criterion is an acceptance-test defect
  - Expected:
    - `test-auditor.md` holds `Stronger than the criterion` and `Expected and Must-not`;
    - the stop gate's refusal and `implementer.md` hold `asserts more than its criterion's Expected and Must-not` and `never bend your code to it`.
  - Must not: grow `guardrail.py` past 800 lines.
  - Check: `test_cycle_zze.py`.
  - WP: WP-01

- AC-004 · Docs rerun the acceptance tests that read them
  - Expected:
    - in a repo with a changed `README.md`, where `acceptance/test_readme.py` reads `README.md` and fails, `docs-check` exits 3 and its `checks` hold a line that starts with `acceptance: `;
    - `files_command` receives exactly `acceptance/test_readme.py`: `acceptance/test_other.py`, which names no docs file, is not passed;
    - without `files_command`, the whole command's failing line on `test_readme.py` is kept, and one on `test_other.py` alone gives `[]`;
    - with no test naming a changed file, nothing runs and the result is `[]`;
    - both `DOC_CHECKS_PROMPT`s hold `the acceptance tests that read your files`;
    - `doc-updater.md` holds `keep what they pin`.
  - Must not: run the acceptance command when no test names a changed docs file.
  - Check: `test_cycle_zze.py`.
  - WP: WP-01

- AC-005 · Doubles cover every external dependency
  - Expected: `rules-library/common.md` holds `replaces every dependency that reaches the network or runs a process`.
  - Must not: change any other rule.
  - Check: `test_cycle_zze.py`.
  - WP: WP-01

- AC-006 · A refused gatekeeper is asked once more
  - Expected:
    - the JS test `a gatekeeper that refuses its command is asked once more` passes: with `refuseOn: {on: "close-stage 1", times: 1}`, the seq that holds `close-stage 1` is sent a second time with a prompt that holds `this command is a step of it: run it`, `environment_retries` has one entry with exit 2, and the run ends `OK`;
    - with `times: 2` the run stops at wave 1 after exactly two calls for that seq;
    - a refused `prepare` gets exactly two gatekeeper calls, not four, and its `detail` holds `refused` and not the `HOOKS_DEAD` text;
    - a refused `close-stage 1` never leads to `open-stage acceptance`;
    - `refuseOn: {on: "close-stage 2 ", times: 2}` (the last wave's lone close) gives `failed_stage` `wave 2`, a `detail` that holds `refused`, and no `open-stage acceptance` after wave 0;
    - `gatekeeper.md` holds `relayed`.
  - Must not (each with its test):
    - retry a reply with a JSON line (conformance scenario "an open-stage that answers with its JSON is not retried, whatever its exit");
    - retry a `missingScript` reply in `gate()` (the JS test `a missing script is not asked again by the gatekeeper`);
    - retry a reply with exit 124 (the JS test `a gatekeeper timeout is not retried`).
  - Check: `test_cycle_zze.py` (it runs `node test_workflow.mjs`).
  - WP: WP-01

- AC-007 · Release 2.37.0
  - Expected:
    - `plugin.json` is 2.37.0;
    - `NOTES["2.37.0"]` names 302, 277, 304, 303, 301 and 306;
    - `how-it-works.md` holds `acceptance tests that name a changed docs file`.
  - Must not: put a version number in how-it-works.
  - Check: `test_cycle_zze.py`.
  - WP: WP-01

### Work packages

#### WP-01 · Failure paths reviewed, lint findings repaired, stronger tests reported, docs rerun their tests, doubles cover every dependency, a refused gatekeeper asked again
- Wave: 1. Files: section 4. ACs: AC-001 .. AC-007.
- Patterns to mirror: `.claude/bin/verification.py:341-373`, `.claude/bin/lint_scan.py:139-184`.
- Gotchas:
  - `verification.py` and `guardrail.py` are near 800 lines: in `verification.py`, `_classify` and `_suspects` can join short lines (`sec = …` at 750 is used once); in `guardrail.py`, join a two-line string; `failure_lines`'s docstring may be shortened;
  - JS prompts must equal the spec texts;
  - the missing-script exit 2 must not be retried, or the conformance dumps differ.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_cycle_zze.py`, and the full verify.

```json wp-manifest
{
  "maintainer": true,
  "flow_version": "2.36.0",
  "stack": ["python", "typescript"],
  "allow_bash": ["Bash(python3 -m unittest:*)"],
  "acceptance": {"files": [".claude/bin/test_cycle_zze.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_zze.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": [], "codemap": null},
  "pins": {"literals": ["2.36.0", "(lint, quality)", "If a test contradicts"], "untouched": [{"file": "acceptance/test_docs.py", "reason": "it checks only that README links docs/how-it-works.md, which stays"}, {"file": "bench/acceptance/test_acceptance_bench.py", "reason": "it reads the version from plugin.json, whatever it is"}, {"file": "bench/test_bench.py", "reason": "it writes its own plugin.json in a temp dir"}]},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [],
     "files": [".claude/bin/verification.py", ".claude/bin/lint_scan.py", ".claude/bin/pipeline_repair.py", ".claude/workflows/agentic-implement.js", ".claude/workflows/pipeline-spec.json", ".claude/bin/conformance.json", ".claude/bin/test_workflow.mjs", ".claude/bin/guardrail.py", ".claude/agents/reviewer.md", ".claude/agents/test-auditor.md", ".claude/agents/implementer.md", ".claude/agents/doc-updater.md", ".claude/agents/gatekeeper.md", ".claude/rules-library/common.md", "docs/how-it-works.md", ".claude/bin/upgrade_notes.py", ".claude-plugin/plugin.json", ".claude/flow-budget.json"],
     "acs": ["AC-001", "AC-002", "AC-003", "AC-004", "AC-005", "AC-006", "AC-007"], "mirror": [".claude/bin/verification.py:341-373", ".claude/bin/lint_scan.py:139-184"]}
  ]
}
```

## 10. Decisions

| Decision | Discarded | Why |
|---|---|---|
| #302: a Spec checklist item (user's choice) | An adversarial failure-path pass per package | No extra calls per run. The pass can follow if the item is not enough. |
| #277: lint reads the lines that name a file, or that hold a failure word | Security's path-only mode | ESLint's stylish output puts the path on its own line and the findings below it, with `error`. The union keeps both. |
| #277: lint stops cutting the later phases (user's choice); build, types and tests still cut | Keeping the 0062 cut | Lint is no precondition of tests. A stop at lint hid tests and acceptance defects until the next run (c45). |
| #277: after a failed head that says `next`, run the acceptance call | Merging acceptance into the head call | The 0080 split stays: acceptance keeps a Bash call of its own. |
| #303: rerun the tests that name the file, plus a rule (user's choice) | Only one of them | The rule is cheap; the rerun catches a pin nobody foresaw. |
| #303: a test names a file by its path or its file name (decided without asking) | Path only | Tests often build the path (`join("next", "README.md")`). A false match only runs one more test. |
| #303: without `files_command`, the whole acceptance command runs (decided without asking) | Skipping it | Correctness over time. The run happens only when some test names a changed docs file. |
| #306: retry once on any exit 2 with no JSON line, except a missing script; with (a) in `gatekeeper.md` (user's choice) | (c) alone | An exit 2 with no JSON line means `agentic.py` did not answer, so the command did not run, and repeating it is safe even for `close-stage`. The prompt sentence gives the retry a reason the harness frame does not override. |
| #306: JS only | Both engines | The fallback runs `agentic.py` itself. |
| #277: any head failure that did not cut runs acceptance, quality alone included | Lint only | Quality never cut; its failure hid acceptance the same way. |
| #277: security stops cutting too (decided without asking) | Only lint | Security is the last verify phase, so its only effect was to hide acceptance; its findings also name files, like lint's. |

## 11. Risks and open questions
- #302: the checklist depends on the reviewer applying it. The adversarial pass stays open in #244.
- #277: changing lint's failure lines changes its baseline comparison. A run started on 2.36.0 and resumed on 2.37.0 may count old lint lines as new. Take a new baseline after the upgrade.
- #303: a data file under the acceptance folder that names a docs file is passed to `files_command` too; a runner that rejects it fails the check, and the doc-updater recheck then goes to pending. Not measured how often; no field case.
- #303: a file-name match (`README.md`) can run tests that read another `README.md`. That is cost, not a wrong result.
- #306: a hook refusal (exit 2) is asked once more and refused again. That costs one gatekeeper call.
- `docs/architecture/0093-package-d-review-gaps.md` is the maintainer's archive copy of this plan, written outside the run.
- The plan review ran 4 rounds at the user's request; the round-4 findings were fixed without a fifth.
- #306: a doubly refused lone open-stage, fix-wave re-close, review close or `at-lint` keeps its lost-call text, which does not name the refusal; only `environment_retries` and the log do. A refused `at-lint` reads as no findings, as an `at-lint` crash does today.
- Code review (fixed):
  - docs-check's acceptance run gets the time left in its Bash call;
  - without `files_command` it keeps only the lines that name a matched test or a changed docs file;
  - lint counts a file at a position, or a failure word, not any path;
  - a baseline from before 0093 (no `lint_form: 2`) compares lint by phase;
  - the rules test reads only `rules-library/common.md`, since `.claude/rules/` is git-ignored.
- Rollback: install 2.36.0.

# Architecture: package A of #244, trust in verification and review: no OK with an unread diff, acceptance lint at wave 0, checks on the docs (issues 249, 277, 290; agentic-flow 2.34.0)
Type: change · Size: standard

Executed by hand by the maintainer, tests first. Each test of `test_cycle_zzb.py`, and each new conformance scenario, failed on main 166ce6b and passes with the change.

## 1. Goal

Three field issues from xmm-next cycles 45 to 48 (2.32.0). Each one lets a run end `OK`, or stop, for the wrong reason.

**#249.** The review read no diffs and the run still ended `OK`:
- c45: every package was unread on both axes;
- c47: `diffs_read` was empty, and a later hand review found that cycle's only critical issue.

After this change:
- `open-stage review` returns its package diffs (`diffs`).
- An axis that leaves one out of `diffs_read` is sent once more, to read only those diffs.
- A diff still unread after that is a high pending item (`review unread`), so the result is `REVIEW`.
- The output cut no longer applies to a reviewer's `git diff`, `git show` or `cat` of a `.diff` file.

**#277.** In c45 and c46, lint findings in the acceptance files stopped verification for a person. Attribution to the acceptance zone already works since 2.31.0, but nothing sent the findings back to the test-author. After this change, when the plan has `verify.lint`, the wave-0 close runs `agentic.py at-lint`. Its findings (floor, on AT) join the auditor's, so the test-author's revision fixes them before any package starts.

**#290.** In c45 and c47, the docs stage wrote a non-ASCII `CHANGELOG.md`, and the project's checks ran only before that stage. After this change:
- `docs-check` also runs `verify.lint` and the quality check whenever files of the docs zone changed, and keeps their lines that name those files (`checks`).
- The doc-updater gets those lines once to fix.
- Lines still failing after that are a high pending item.

Reproduction, on 166ce6b:
- **#249:** the simulator with a reviewer that reports `diffs_read: []` after `open-stage review` returned a diff ends `OK`.
- **#277:** the simulator with `verify` = `["lint", "tests"]` never calls `at-lint`, since the command does not exist.
- **#290:** `docs-check` in a repo whose `verify.lint` reports a line on a changed `CHANGELOG.md` exits 0 and has no `checks` key.

## 2. Scope

### Included
- `outputs.py`: `REVIEW_DIFF_RE`; `trim` lets a reviewer's diff read through uncut.
- `stage.py`: `open-stage review` adds `diffs`, the index `write_review_diffs` already writes.
- `agentic-implement.js`:
  - `readUnread` and `unreadPending` in `fullReview`;
  - the `at-lint` step in the wave-0 audit loop;
  - `recheckDocs` in `documentStage`.
- `pipeline.py` and `pipeline_repair.py`: the same, as `read_unread`, `at_lint` and `recheck_docs`.
- `lint_scan.py`: `at_lint_findings` and `doc_checks`.
- `repo_scan.py`: `docs_check` adds `checks`.
- `agentic.py`: `at-lint`. `launch.py`: `at-lint` is a seq command.
- `testutil.py`: fake reviewers report every indexed diff in `diffs_read` (`FAKE_UNREAD` turns that off).
- `conformance.json`: five scenarios.
- `test_definitions.py`: 48 commands.
- how-it-works, `NOTES["2.34.0"]`, `plugin.json`, the budget.
- `.claude/quality-baseline.json`: the workflow's line allowance goes from 1400 to 1440, by the maintainer's decision.

### Excluded (non-goals)
These are excluded by the user's choice:
- sending AT-zone lint findings found in verification to the test-author;
- letting a lint failure skip the later verify phases.

Also excluded:
- a dispute channel for reviewers;
- reading the diffs for them.

## 3. Stack
- Python 3.9+ standard library and `unittest`.
- Node built-ins and `node .claude/bin/test_workflow.mjs`.
- See section 7.

## 4. Repository structure
```
.claude/bin/outputs.py                  WP-01  review diff reads uncut
.claude/bin/stage.py                    WP-01  open-stage review returns diffs
.claude/workflows/agentic-implement.js  WP-01  readUnread, at-lint step, recheckDocs
.claude/bin/pipeline.py                 WP-01  calls read_unread, at_lint, recheck_docs
.claude/bin/pipeline_repair.py          WP-01  read_unread, at_lint, recheck_docs
.claude/bin/lint_scan.py                WP-01  at_lint_findings, doc_checks
.claude/bin/repo_scan.py                WP-01  docs_check adds checks
.claude/bin/agentic.py                  WP-01  at-lint
.claude/bin/launch.py                   WP-01  at-lint in SEQ_COMMANDS
.claude/bin/testutil.py                 WP-01  fake reviewers' diffs_read
.claude/bin/conformance.json            WP-01  5 scenarios
.claude/bin/test_definitions.py         WP-01  48 commands
.claude/quality-baseline.json           —      workflow lines 1440: never owned; edited at the maintainer's decision and already committed before the cycle
docs/how-it-works.md                    WP-01
.claude/bin/upgrade_notes.py            WP-01  NOTES["2.34.0"]
.claude-plugin/plugin.json              WP-01  2.34.0
.claude/flow-budget.json                WP-01  code_lines and prompt_bytes from test_lean
.claude/bin/test_cycle_zzb.py           AT
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| The output cut | `.claude/bin/outputs.py:125-146` | `trim` returns None to let an output through | read |
| The review diffs | `.claude/bin/stage.py:552-569` | `write_review_diffs` returns the index | read |
| Full review | `.claude/workflows/agentic-implement.js:1039-1090` | Both axes in parallel, verifiers on what blocks | read |
| Pending lists | `.claude/workflows/agentic-implement.js:482-495` | `pendingNow()` rebuilds `run.pending` | read |
| Wave-0 audit loop | `.claude/workflows/agentic-implement.js:1370-1400` | Revise once with the blocking findings | read |
| Docs stage | `.claude/workflows/agentic-implement.js:634-675` | Pending documentation items | read |
| Python engine helpers | `.claude/bin/pipeline_repair.py:26-80` | `RepairMixin` methods that use `call`, `seq`, `seq_retry`, `step` | read |
| A verify phase | `.claude/bin/verification.py:423-430` | `run_phase` returns `_scan` and `passed` | read |
| docs-check | `.claude/bin/repo_scan.py:445-481` | JSON with `ok` and `broken`; exit 3 when not ok | read |

## 6. Contracts between modules

```python
# outputs.py
REVIEW_DIFF_RE  # git [--no-pager | -C <dir>] diff|show, or cat <file>.diff: never cut for the REVIEW owner
SHELL_JOIN_RE   # ; & | ` $( : a compound command is cut as before
# stage.py: open-stage review prints {"stage", "owners", "diffs": [{"wp", "path", "lines"}]}; the key is left out
#   when no diff was written (and for every other stage). The engines compare `path` with diffs_read.
# lint_scan.py
def at_lint_findings(manifest):  # -> [{"tier": "floor", "severity": "high", "wp": "AT", "file", "problem": "lint: <line>",
#   "evidence"}]; [] with no verify.lint or when it passes
def doc_checks(manifest):  # -> ["lint: <line>", "quality: <line>"] naming the changed files of the docs zone
# agentic.py: at-lint -> {"findings": [...]}, exit 0
# docs-check: adds "checks"; ok is false (exit 3) when broken or checks is non-empty
# engines:
#   review unread: {type: "review unread", severity: "high", source: <axis agent>, diffs,
#     problem: "<axis agent> did not read these package diffs: <path>, <path>"}
# prompts, the same text in both engines (UNREAD_PROMPT in the workflow and pipeline_repair.py):
#   "You left these package diffs unread, as JSON: <paths>. Read each one whole with the Read tool, in parts of about
#   400 lines, report your findings on them and list them in diffs_read."
#   DOC_CHECKS_PROMPT: "Fix the documentation you wrote: the project's checks (lint, quality) report these lines on
#   your files, as JSON:\n<lines>\nChange only what they name."
#   docs: {type: "documentation", severity: "high", checks, problem: "the project's checks fail on the documentation"}
#   at-lint: only when plan.verify includes "lint"; its findings join the audit's weak list
```

## 7. Conventions
The flow's own style wins over `.claude/rules/agentic/python.md` and `typescript.md`:
- no type annotations;
- standard library and Node built-ins only;
- lines up to 120 characters, functions up to 60 lines, files up to 800 lines;
- the workflow stays within 1470 lines (1440 + growth 30) and 64 long lines.

The two engines send the same prompt texts (`UNREAD_PROMPT`, `DOC_CHECKS_PROMPT`), with JSON as `compact` / `JSON.stringify` write it.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · A reviewer's diff read is never cut
  - Action: `outputs.trim` on a long output of `git diff ...`, `git show ...`, `git --no-pager diff` or `cat <...>.diff` by REVIEW, then of `pytest` by REVIEW, `git diff` by WP-01, and `cat src/a.py` by REVIEW.
  - Expected: the first four are not cut (None); the others are cut.
  - Must not: stop cutting other owners' or other commands' outputs, or a compound command (`;`, `&&`, `|`, `$(`), such as `git diff && pytest`. `git -C <dir> diff` counts as a diff read.
  - Check: `test_cycle_zzb.py`.
  - WP: WP-01

- AC-002 · An unread diff is read again, and never ends a run OK
  - Expected:
    - `open-stage review` prints `diffs` with `WP-01` and `.claude/state/runs/review/WP-01.diff` after a change, and other stages print no `diffs`;
    - in conformance, a reviewer that reads the diff on its second call ends `OK`, with one extra agent call;
    - a reviewer that never reads it ends `REVIEW` with a `review unread` pending item;
    - both engines agree.
  - Must not: end `OK` with an unread diff; re-dispatch when everything was read.
  - Check: `test_cycle_zzb.py`, `node .claude/bin/test_workflow.mjs`, `python3 -m unittest discover -s .claude/bin -p test_pipeline.py`.
  - WP: WP-01

- AC-003 · Acceptance lint at the wave-0 close
  - Expected:
    - `at-lint` returns the lint lines naming `acceptance/test_x.py` as floor findings on AT, and leaves out `src/a.py`;
    - a passing lint, or no lint phase, returns `[]`;
    - in conformance with `verify` `["lint", "tests"]`, an `at-lint` finding sends the test-author to its revision, and the run ends `OK`.
  - Must not: call `at-lint` when the plan has no lint phase (the gate sequence of every other scenario is unchanged).
  - Check: the same three commands.
  - WP: WP-01

- AC-004 · The project's checks on the docs
  - Expected:
    - `docs-check` exits 3 with `checks` `["lint: CHANGELOG.md:3:1: ..."]` when the changed `CHANGELOG.md` has a lint line, and leaves out the unchanged `README.md`;
    - unchanged docs, or no lint phase with a passing quality check, give `checks` `[]` and exit 0;
    - in conformance, the doc-updater fixes on its second call (ends `OK`), or the lines stay and the result is `REVIEW` with a documentation pending item.
  - Must not: run lint when no file of the docs zone changed.
  - Check: the same three commands.
  - WP: WP-01

### Work packages

#### WP-01 · Every review diff read, acceptance lint at wave 0, the project's checks on the docs
- Wave: 1. Files: section 4. ACs: AC-001 .. AC-004.
- Patterns to mirror: `.claude/bin/pipeline_repair.py:26-80`, `.claude/bin/verification.py:779-796` (scanning a phase's lines for paths with `FINDING_PATH_RE`).
- Gotchas:
  - `pipeline.py` is at 800 lines, so the engine logic lives in `pipeline_repair.py`;
  - the workflow is at its new allowance;
  - the e2e fake reviewers must report `diffs_read`, or every e2e run ends `REVIEW`;
  - about 60 tests assert phrases of `docs/how-it-works.md`: only add text there, never reword.
- Validation: the three commands of AC-002, and the full verify.

```json wp-manifest
{
  "maintainer": true,
  "flow_version": "2.34.0",
  "stack": ["python", "typescript"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(node .claude/bin/test_workflow.mjs)"],
  "acceptance": {"files": [".claude/bin/test_cycle_zzb.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_zzb.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": [], "codemap": null},
  "pins": {"literals": [], "untouched": [{"file": "acceptance/test_docs.py", "reason": "it checks only that README links docs/how-it-works.md, which stays"}, {"file": "bench/acceptance/test_acceptance_bench.py", "reason": "it reads the version from plugin.json, whatever it is"}, {"file": "bench/test_bench.py", "reason": "it writes its own plugin.json in a temp dir"}]},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [],
     "files": [".claude/bin/outputs.py", ".claude/bin/stage.py", ".claude/workflows/agentic-implement.js", ".claude/bin/pipeline.py", ".claude/bin/pipeline_repair.py", ".claude/bin/lint_scan.py", ".claude/bin/repo_scan.py", ".claude/bin/agentic.py", ".claude/bin/launch.py", ".claude/bin/testutil.py", ".claude/bin/conformance.json", ".claude/bin/test_definitions.py", "docs/how-it-works.md", ".claude/bin/upgrade_notes.py", ".claude-plugin/plugin.json", ".claude/flow-budget.json"],
     "acs": ["AC-001", "AC-002", "AC-003", "AC-004"], "mirror": [".claude/bin/pipeline_repair.py:26-80", ".claude/bin/verification.py:779-796"]}
  ]
}
```

## 10. Decisions

| Decision | Discarded | Why |
|---|---|---|
| #249: read again once, then not OK (user's choice) | Not OK straight away | c45/c47 would have stopped for a person. One extra call is cheaper. |
| #249: no cut for a reviewer's `git diff`/`git show`/`cat *.diff` (user's choice) | Keep the cut | It covers a reviewer that ignores the Read instruction. Other outputs are still cut. |
| #249: `open-stage review` returns the diffs | The engines rebuild the paths | Only Python knows which packages have a diff. |
| #277: only the wave-0 lint (user's choice) | Also a verification repair; lint no longer cuts | The user chose the wave-0 part alone. |
| #277: `at-lint` only when the plan has a lint phase | Always call it | It keeps the gate sequence of every plan without lint. |
| #290: lint + quality (user's choice) | The full verify; adding tests | Cost. An ASCII check that lives in a tests phase is not covered (section 11). |
| #290: the logic in `docs-check` | A new step | Both engines already run it after the docs stage. |
| The workflow allowance +40 (maintainer) | Compacting code | The user decided, as maintainer. |

## 11. Risks and open questions
- `diffs_read` is the reviewer's own claim: a reviewer that lists a diff it did not read still passes.
- #277: AT lint found only in verification (a later edit) still stops for a person, by the user's choice.
- #290: xmm-next's ASCII check may live outside lint and quality. If it does, it is not covered.
- `at-lint` costs one lint run per wave-0 round, and `docs-check` one lint run when docs changed.
- In this repo `verify.lint` is the workflow suite and `docs.files` is empty, so this plan does not exercise #290 on itself, and `at-lint` reruns the workflow suite on each wave-0 round.
- `bench/test_bench.py` and `bench/acceptance/` are not in `verify.tests`, as in earlier plans: this change touches nothing they read.
- Final code review (fixed): a diff listed by an absolute or `./` path counts as read; a compound or redirected command (newline, `<`, `>` included) is cut; `at-lint` keeps only this run's acceptance files and leaves out missing-symbol errors (`undefined`, `typecheck`, F821, TS2304...), which are the expected red at wave 0; a leading `./` on a linted path is read; `doc_checks` leaves out the generated code map; an unreadable second `docs-check` keeps the earlier lines; the re-read gets the axis' first prompt (rules, callers, concerns).
- The missing-symbol filter is a list of words: a linter that words it otherwise still sends it to the test-author, who can leave it (it becomes a needs-validation item after the revision).
- Rollback: install 2.33.0.

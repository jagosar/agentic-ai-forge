# Architecture: package C of #244, plan, validate and run records: stop details kept, whole-module validation warned, plan review rounds with their diff, read-only sessions ignored (issues 296, 292, 293, 294; agentic-flow 2.36.0)
Type: change · Size: standard

Executed by hand by the maintainer, tests first: each test of `test_cycle_zzd.py` failed on main 34aa0b2 and passes with the change.

## 1. Goal

Four cheap checks and records from xmm-next cycles 45-48 that save plan-review rounds and make field reports cheaper.

- **#296:** `history.jsonl` had no stop detail, and `workflow-result.json` keeps only the last run, so earlier stop reasons were lost (c45, c46). Each history line now carries `detail`, cut to 500 characters. Each run's whole result is kept as `.claude/state/runs/results/<run_id>.json`, the newest 30.
- **#292:** a wave-1 package validated with whole-module lint, which cannot pass while other waves' files are missing (c46). When the plan has more than one wave, `validate` now warns about a package validation command over the whole module or project.
- **#293:** fixes written in one plan-review round caused the next round's critical findings, and both c46 and c47 needed 10 rounds. `/architect` now runs `agentic.py plan-round` before each review. From round 2 it writes the diff since the last round, and the plan-reviewer checks those edited sentences first.
- **#294:** `sessions-check` counted read-only sessions as conflicting, which blocked relaunches. The hook now records a session only when one of its main-thread calls writes in the folder.

Reproduction, on 34aa0b2:
- **#296:** `run_history.record` with a `detail` writes a line without it and keeps no result file.
- **#292:** a plan whose WP-03 validates with `go vet ./...` gets no warning.
- **#293:** `agentic.py plan-round` does not exist.
- **#294:** a hook call `ls` from another session is recorded in `sessions`.

## 2. Scope

### Included
- `run_history.py`: `detail` in the line; `keep_result`, `RESULTS`, `DETAIL_MAX`, `RESULTS_KEPT`.
- `plan_text.py`: `whole_scope_validations` and `plan_round`.
- `agentic.py`: the warning, the `plan-round` command, and the usage text.
- `shell_writes.py`: `writes_here`. `guardrail.py`: `record_hook_seen` uses it.
- `architect.md`: `plan-round` before each review, and its diff in the prompt.
- `plan-reviewer.md`: check 0.
- `test_field_fixes.py` and `test_guardrail.py`: their session tests now write.
- `test_definitions.py`: 49 commands.
- how-it-works, `NOTES["2.36.0"]`, `plugin.json`, the budget.

### Excluded (non-goals)
- A read-only session that declares itself (the user chose detection).
- Scoping the validation commands automatically.

## 3. Stack
- Python 3.9+ standard library and `unittest`.
- See section 7.

## 4. Repository structure
```
.claude/bin/run_history.py           WP-01  detail and kept results
.claude/bin/plan_text.py             WP-01  whole_scope_validations, plan_round
.claude/bin/agentic.py               WP-01  the warning, plan-round
.claude/bin/shell_writes.py          WP-01  writes_here
.claude/bin/guardrail.py             WP-01  sessions only when a call writes
.claude/commands/architect.md        WP-01  plan-round in section 5
.claude/agents/plan-reviewer.md      WP-01  check 0
.claude/bin/test_field_fixes.py      WP-01  the session test writes
.claude/bin/test_guardrail.py        WP-01  its heartbeat test writes (echo x > notes.txt)
.claude/bin/test_definitions.py      WP-01  49 commands
docs/how-it-works.md                 WP-01
.claude/bin/upgrade_notes.py         WP-01  NOTES["2.36.0"]
.claude-plugin/plugin.json           WP-01  2.36.0
.claude/flow-budget.json             WP-01  code_lines and prompt_bytes from test_lean
.claude/bin/test_cycle_zzd.py        AT
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| The history line | `.claude/bin/run_history.py:72-90` | `record` appends one JSON line; an OSError is ignored | read |
| The heartbeat | `.claude/bin/guardrail.py:516-538` | `record_hook_seen` keeps `sessions` of main-thread calls | read |
| Shell writes | `.claude/bin/shell_writes.py:21-30` | `write_targets(command)` never raises | read |
| Plan prose checks | `.claude/bin/plan_text.py:22-45` | `split`, `subsections`, `blocks(chunk, WP_RE)`, `unfenced` | read |
| The architect's review | `.claude/commands/architect.md:253-262` | Section 5 | read |
| A test that sends a read-only `ls` as a session | `.claude/bin/test_guardrail.py:144-150` | Its payload becomes a write in the repo, so it still checks that a malformed heartbeat starts again | read |

## 6. Contracts between modules

```python
# run_history.py
RESULTS, DETAIL_MAX, RESULTS_KEPT = STATE / "runs" / "results", 500, 30
def keep_result(result):  # writes RESULTS/<run_id>.json, prunes to RESULTS_KEPT by (mtime_ns, name); skips a run id
#   that is not ^[\w.-]{1,80}$ or starts with "."
# plan_text.py
def whole_scope_validations(manifest, text):  # -> ["WP-03's validation command `go vet ./...` covers the whole
#   module, files of other waves included: scope it to the package's own paths"]; [] with one wave
def plan_round(reset=False):  # -> {"round": N, "diff": ".claude/state/plan-review/round-N.diff" | None,
#   "changed_lines": k}; round 1 when there is no previous copy, the title (first line) changed, reset, or the
#   counter round.json is missing or broken
# agentic.py: plan-round [--reset]; exits when architecture.md does not exist
# shell_writes.py
def writes_here(data, root, git_write_re):  # True for Edit/Write/NotebookEdit/MultiEdit on a path inside root, a Bash
#   command with a write target inside root, or any Bash command that is not only reads (reads_only: READ_PROGRAMS,
#   git reads and list forms, agentic.py read commands, find without -delete/-exec); a non-string path is no write
```

## 7. Conventions
The flow's own style wins over the generic Python rules:
- no type annotations;
- standard library only;
- lines up to 120 characters, functions up to 60 lines, files up to 800 lines, nesting up to 4.
- `guardrail.py` is at 800 lines.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · The history keeps every run's stop
  - Expected:
    - a recorded result with a 5000-character `detail` gives a line with `failed_stage` and a 500-character `detail`;
    - `runs/results/wf_ae09567c-2a3.json` holds the whole result;
    - after 33 runs, 30 files are kept;
    - a run id `../../escape` writes nothing outside.
  - Must not: break the history on an OSError; write outside `RESULTS`.
  - Check: `test_cycle_zzd.py`.
  - WP: WP-01

- AC-002 · A whole-module validation command warns
  - Expected: with packages in waves 1 and 2, WP-03's `Validation:` line with `go vet ./...`, `golangci-lint run`, `npx tsc --noEmit`, `npx eslint .`, `ruff check .`, `cargo clippy`, `flake8 .`, `mypy .`, `pylint .` or `npx prettier --check .` gives one warning naming the command. Scoped commands (`go vet ./internal/c/...`, `ruff check src/c.py`, ...) give none.
  - Must not: fail `validate`.
  - Check: `test_cycle_zzd.py`.
  - WP: WP-01

- AC-003 · Plan review rounds with their diff
  - Expected:
    - `plan-round` gives `{"round": 1, "diff": null, "changed_lines": 0}`, then round 2 with a diff that holds the added sentence, then `changed_lines` 0 when nothing changed;
    - a new title, or `--reset`, gives round 1;
    - `architect.md` names `agentic.py plan-round` and "the edits since the last round are in";
    - `plan-reviewer.md` says "check the edited sentences first".
  - Must not: compare against another plan's copy; crash on a missing or broken counter (round 1 instead).
  - Check: `test_cycle_zzd.py`.
  - WP: WP-01

- AC-004 · Only sessions that write count
  - Expected:
    - another session's `echo x > notes.txt`, `git commit`, `Write notes.md` or `Edit src/a.py` is recorded in `sessions`;
    - `git status && ls`, `Read`, `Grep`, a write to `/tmp`, or a `Write` of `/tmp/notes.md` is not.
  - Must not: stop recording a writing session; raise on a `file_path` that is not a string.
  - Check: `test_cycle_zzd.py`.
  - WP: WP-01

### Work packages

#### WP-01 · Stop details kept, whole-module validation warned, plan review rounds with their diff, writing sessions only
- Wave: 1. Files: section 4. ACs: AC-001 .. AC-004.
- Patterns to mirror: `.claude/bin/plan_text.py:22-45`, `.claude/bin/run_history.py:72-90`.
- Gotchas:
  - `guardrail.py` is at 800 lines, so `writes_here` lives in `shell_writes.py`;
  - add text to `docs/how-it-works.md`, never reword it.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_cycle_zzd.py`, and the full verify.

```json wp-manifest
{
  "maintainer": true,
  "flow_version": "2.36.0",
  "stack": ["python"],
  "allow_bash": ["Bash(python3 -m unittest:*)"],
  "acceptance": {"files": [".claude/bin/test_cycle_zzd.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_zzd.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": [], "codemap": null},
  "pins": {"literals": [], "untouched": [{"file": "acceptance/test_docs.py", "reason": "it checks only that README links docs/how-it-works.md, which stays"}, {"file": "bench/acceptance/test_acceptance_bench.py", "reason": "it reads the version from plugin.json, whatever it is"}, {"file": "bench/test_bench.py", "reason": "it writes its own plugin.json in a temp dir"}]},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [],
     "files": [".claude/bin/run_history.py", ".claude/bin/plan_text.py", ".claude/bin/agentic.py", ".claude/bin/shell_writes.py", ".claude/bin/guardrail.py", ".claude/commands/architect.md", ".claude/agents/plan-reviewer.md", ".claude/bin/test_field_fixes.py", ".claude/bin/test_guardrail.py", ".claude/bin/test_definitions.py", "docs/how-it-works.md", ".claude/bin/upgrade_notes.py", ".claude-plugin/plugin.json", ".claude/flow-budget.json"],
     "acs": ["AC-001", "AC-002", "AC-003", "AC-004"], "mirror": [".claude/bin/plan_text.py:22-45", ".claude/bin/run_history.py:72-90"]}
  ]
}
```

## 10. Decisions

| Decision | Discarded | Why |
|---|---|---|
| #293: a `plan-round` command (user's choice) | Instructions only | It is deterministic: the diff is real, not the architect's summary. |
| #294: only sessions that write count (user's choice) | A session that declares itself | A read-only session stops blocking without having to remember anything. |
| #294: a write is anything not on a read-only list | Detecting writes command by command | Missing a writer lets a run start under another session; missing a reader only asks for --ignore, as before. |
| #296: 500-character detail; the newest 30 full results (decided without asking) | Unlimited | Bounded disk; 30 runs cover several cycles. |
| #292: a warning, only with more than one wave (decided without asking) | An error; every plan | A single-wave plan has no other wave to break. Some whole-module checks are deliberate. |
| #292: the forms also cover `cargo check/clippy/build` without `-p`, `flake8 .`, `mypy .`, `pylint .` and `prettier --check .` | Only the forms the issue names | The same mistake in other ecosystems. |
| #296: the oldest results are pruned by modification time, then name | By run id | Run ids carry no order. |

## 11. Risks and open questions
- #294: a Bash write `write_targets` cannot parse (an interpreter's inline code) is not seen, so that session does not block. Git writes and file tools are seen.
- #292: the list of whole-module forms is a list: a command written another way is not caught.
- #293: the round counter lives in `.claude/state/plan-review/`, so a copy from an older plan with the same title continues its count. Use `--reset`.
- `docs/architecture/0092-package-c-records.md` is the maintainer's archive copy of this plan, written outside the run.
- Code review (fixed): writes are now everything but a read-only list (sed -i, rm, npm install, gh pr checkout count; git branch -a, git remote -v, git stash list do not); the whole-module forms judge a `.` or `./...` anywhere in the command, `tsc` by its -p/source files and `cargo` by -p/--package.
- A reading session that runs a command not on the list (a test runner, a script) still counts: run `sessions-check --ignore <id>` then.
- Rollback: install 2.35.0.

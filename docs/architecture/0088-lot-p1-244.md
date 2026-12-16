# Architecture: lot P1 of #244 plus #283, #284, #285: validate checks the plan's prose, the hook guards the build and sibling worktrees, an open audit finding no longer stops wave 0, and an update command (agentic-flow 2.32.0)
Type: change · Size: standard

Executed by hand by the maintainer, tests first: every test of `test_cycle_zz.py` and the changed test of `test_workflow.mjs` failed on main c0bce2e and pass with the change.

## 1. Goal

Seven field issues from xmm-next (cycles 43 and 44), relayed through #244:
- **#280:** `validate` did not check that the `6.N` sections a package cites exist. After this change, a package citing a section with no `### N.M` heading is an error, and a warning for a plan written before 2.32.0.
- **#281:** wave-reach findings had no ready answer. After this change, `validate` prints the `reach` line to paste. Each entry carries a `<write how ...>` placeholder reason, which `validate` refuses until it is written. The architect is told to fill `reach`.
- **#284:** `validate` warns when a criterion names an existing file that no zone owns.
- **#207:** the hook now refuses `verify.build` to the builder's peers and to packages of earlier waves (`stage.build_waits`); later waves may still rebuild a stale output.
- **#202:** stays by design (user's choice). A write into a sibling worktree is still refused, now with a hint that names the worktree and says to start the session there.
- **#283** (P0): an auditor finding still open after the test-author's revision no longer stops wave 0. It goes to `pending` as `needs validation`, and the run goes on (user's choice). Both engines, with conformance.
- **#285:** the new `agentic.py update [DIR]` installs, then runs `validate --finished` and `quality` in DIR. It commits nothing and makes no network call (user's choice).

Reproduction, on c0bce2e:
- a plan of 2.32.0 whose WP-03 says "Implements section 6.7", with no `### 6.7` heading: `validate` exits 0 with no finding;
- `agentic.py update`: `die` with the usage text, since the command does not exist;
- the simulator with an audit that stays FAIL: `failed_stage` is `wave 0` and no implementer runs.

## 2. Scope

### Included
- `plan_text.py` (new): `missing_sections(text)` and `unowned_files(manifest, text)`.
- `plan_rules.py`: the `sections` rule dated 2.32.0, `dated_findings`, `reach_entries`, and the refusal of a placeholder reason.
- `agentic.py`: `dated_plan_findings`, the new warnings in `cmd_validate`, `cmd_update`, and the usage text.
- `installer.py`: `update`, and `plan_text` in `INSTALL_BIN`.
- `guardrail.py`: the builder rule in `whole_suite_rule`, and the sibling-worktree hint on a write outside the repo. `core.py`: `sibling_worktree_hint`.
- `agentic-implement.js`, `pipeline.py` and `pipeline_parts.weak_test`: open audit findings become `auditPending` / `audit_pending`.
- `architect.md`, how-it-works, how-to/plugin, `NOTES["2.32.0"]`, `plugin.json`, the budget, and the command count in `test_definitions.py`.

### Excluded (non-goals)
- Driving the flow in a sibling worktree (#202): by design.
- A dispute channel for the test-author (#283's second option): not chosen.
- Fetching a tag in `update` (#285): no network, no git.
- A build command that differs from `verify.build` by an argument: only the whole command is refused, as for the whole-suite rule.
- #278 (also P1 in #244): not in this lot.

## 3. Stack
Python 3.9+ standard library and Node built-ins, `unittest` and `node test_workflow.mjs`. See section 7.

## 4. Repository structure
```
.claude/bin/plan_text.py               WP-01  new: missing_sections, unowned_files
.claude/bin/plan_rules.py              WP-01  sections rule, dated_findings, reach_entries, placeholder refusal
.claude/bin/agentic.py                 WP-01  dated_plan_findings, cmd_validate, cmd_update, usage
.claude/bin/installer.py               WP-01  update; plan_text installed
.claude/bin/guardrail.py               WP-01  builder rule; sibling hint
.claude/bin/core.py                    WP-01  sibling_worktree_hint
.claude/workflows/agentic-implement.js WP-01  auditPending
.claude/bin/pipeline.py                WP-01  audit_pending
.claude/bin/pipeline_parts.py          WP-01  weak_test
.claude/bin/run_history.py             WP-01  the stop row of the old audit stop goes (no engine emits it)
.claude/bin/test_workflow.mjs          WP-01  the audit test now expects the run to go on
.claude/bin/test_definitions.py        WP-01  47 commands
.claude/commands/architect.md          WP-01  reach and the new checks
docs/how-it-works.md                   WP-01
docs/how-to/plugin.md                  WP-01  update
docs/how-to/README.md                  WP-01  update in the command list
.claude/bin/upgrade_notes.py           WP-01  NOTES["2.32.0"]
.claude-plugin/plugin.json             WP-01  2.32.0
.claude/flow-budget.json               WP-01  code_lines and prompt_bytes from test_lean; 0088 in the why
.claude/bin/test_cycle_zz.py           AT
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| Dated rules | `.claude/bin/plan_rules.py:30-78` | `RULES_SINCE`, `written_before`, `reach_findings` | read |
| validate | `.claude/bin/agentic.py:252-295` | Errors are printed to stderr with exit 1; warnings are printed as `warning:` | read |
| Wave reach | `.claude/bin/manifest_check.py:205-224` | `_criteria_blocks`, `PATH_TOKEN_RE`, `owns` | read |
| Whole-command rule | `.claude/bin/guardrail.py:377-415` | `whole(command)` compares the split head with the split command | read |
| Write outside the repo | `.claude/bin/guardrail.py:460-470` | `block(...)` | read |
| Linked worktree | `.claude/bin/hook.py:44-63` | `linked_worktree(start, project)` | read |
| Audit loop | `.claude/workflows/agentic-implement.js:1336-1360` | Revise once, then pending (design 0088) | read |
| Pending items | `.claude/workflows/agentic-implement.js:482-495` | `needsItem` and the pending lists | read |
| Install | `.claude/bin/installer.py:144-190` | `install`, and the report's validate | read |

## 6. Contracts between modules

```python
# plan_text.py
def missing_sections(text):  # -> ["WP-03 cites section 6.7, which architecture.md has no '### 6.7' heading for"]
# A citation follows "section(s) ", "§" or "implements "; versions such as 2.31.0 or "Python 3.9" never count.
def unowned_files(manifest, text):  # -> ["AC-001 names src/x.py, a file no package owns: ..."]; existing files
#   only, outside every zone, ignore, the never-owned paths and architecture.md
# plan_rules.py
RULES_SINCE["sections"] == "2.32.0"
def dated_findings(manifest, rule, findings):  # -> (errors, warnings)
def reach_entries(findings):  # -> '"reach": [{"ac", "file", "reason": "<write how ...>"}]' or ""
# version_errors: a reach reason inside <...> -> "reach: write the reason of AC-NNN: ..."
# agentic.py
def dated_plan_findings(manifest, text, finished):  # -> (errors, warnings); finished: errors become
#   "finished plan: ..." warnings
# update [DIR] [--allow-dirty]: install's own output first (a refusal of install, such as a dirty target or a run in
#   progress, exits 1 there, before any UPDATE line); then one line per step, "update: validate --finished: ..." and
#   "update: quality: OK|FAILED", then "UPDATE: OK (nothing committed)" (exit 0) or "UPDATE: FAILED: <step>" (exit 1)
# installer.py
def update(target, allow_dirty=False):  # -> 0 or 1
# guardrail: a WP for which stage.build_waits is true (the builder's wave or earlier) typing verify.build whole is
#   refused with "<WP>: command blocked, <by> builds the acceptance output (acceptance.build.by) in a later or the
#   same wave: <cmd>"
# core.py
def sibling_worktree_hint(path):  # -> "" or " <path> is in the git worktree <wt>, ... start the session there ..."
# engines: an open audit finding after the revision is pending
#   {type: needs validation, source: test-auditor, kind: weak test, claim: problem, fact: evidence, how_to_check}
```

## 7. Conventions
The flow's own style wins over `.claude/rules/agentic/python.md` and `typescript.md`:
- no type annotations;
- standard library and Node built-ins only;
- lines up to 120 characters, functions up to 60 lines, files up to 800 lines;
- `agentic-implement.js` stays within its allowance of 1430 lines and 64 long lines (`.claude/quality-baseline.json`).

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · Cited sections exist
  - Scenario: a plan with `### 6.1` and `### 6.2`.
  - Action: WP-03 says "Implements section 6.7 and 6.2."; then a plan of 2.31.0; then `--finished`.
  - Expected:
    - exit 1, with `WP-03 cites section 6.7, which architecture.md has no '### 6.7' heading for`;
    - citations of 6.1 and 6.2, and the versions 3.9, 5.1 and 2.31.0, pass;
    - the older plan gets a warning;
    - the finished plan gets a `finished plan:` warning.
  - Must not: read a version number as a section.
  - Check: `test_cycle_zz.py`.
  - WP: WP-01

- AC-002 · Reach entries to paste
  - Expected: a wave-reach error prints `"reach": [{"ac": "AC-001", "file": "src/c.py", "reason": "<write how its test tolerates src/c.py missing until wave 2>"}]`. A pasted placeholder exits 1 with `reach: write the reason of AC-001`.
  - Must not: accept an unwritten reason.
  - Check: `test_cycle_zz.py`.
  - WP: WP-01

- AC-003 · A criterion naming a file no zone owns
  - Expected: an existing `src/orphan.py` named in a criterion warns. Owned, zone, ignored and missing files do not.
  - Must not: fail validate.
  - Check: `test_cycle_zz.py`.
  - WP: WP-01

- AC-004 · The architect fills reach
  - Expected: `architect.md` says that `validate` prints the ready-to-paste `reach` line.
  - Must not: leave the architect without the rule.
  - Check: `test_cycle_zz.py`.
  - WP: WP-01

- AC-005 · Only the builder builds
  - Scenario: `acceptance.build.by` is WP-02.
  - Action: the hook gets `verify.build` from WP-01 (wave 1, as WP-02), WP-02 and WP-03 (wave 2).
  - Expected: WP-01 is refused (exit 2, naming WP-02); WP-02, WP-03 and WP-01's other commands pass.
  - Must not: refuse the builder, or a later wave that must rebuild a stale output.
  - Check: `test_cycle_zz.py`.
  - WP: WP-01

- AC-006 · A write into a sibling worktree says where to start
  - Expected: the refusal names the worktree and says "start the session there". A path in no worktree gets no hint.
  - Must not: let the write through.
  - Check: `test_cycle_zz.py`.
  - WP: WP-01

- AC-007 · update
  - Expected:
    - a finished plan whose `mirror` names a file that does not exist: exit 0, `update: validate --finished: OK (1 finished-plan warning)`, `update: quality: OK`, `UPDATE: OK (nothing committed)`, and the commit count unchanged;
    - an invalid plan: exit 1 and `UPDATE: FAILED: validate --finished`;
    - no plan: validate is skipped;
    - `--force`: refused with the usage text.
  - Must not: commit.
  - Check: `test_cycle_zz.py`.
  - WP: WP-01

- AC-008 · An open audit finding goes to a person
  - Expected: in the simulator, an audit that stays FAIL lets the waves run. `pending` holds `{type: needs validation, source: test-auditor, kind: weak test, claim, fact}` with no severity, and `test_audit.rounds` is 2. Both engines agree on every conformance scenario.
  - Must not: stop wave 0; block on the item.
  - Check: `node .claude/bin/test_workflow.mjs`; `python3 -m unittest discover -s .claude/bin -p test_pipeline.py`. Its test lives in `test_workflow.mjs`, which WP-01 owns (the simulator is the flow's own), so `acceptance.command` does not run it; `verify.lint` does.
  - WP: WP-01

### Work packages

#### WP-01 · Lot P1 of #244 plus #283, #284, #285
- Wave: 1. Files: section 4. ACs: AC-001 .. AC-008.
- Patterns to mirror: `.claude/bin/plan_rules.py:30-78`, `.claude/bin/guardrail.py:387-415`.
- Gotchas:
  - `guardrail.py`, `manifest_check.py` and `pipeline.py` are at the 800-line limit;
  - the workflow is at its 1430-line allowance.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_cycle_zz.py`, `node .claude/bin/test_workflow.mjs`, and the full verify.

```json wp-manifest
{
  "maintainer": true,
  "flow_version": "2.32.0",
  "stack": ["python", "typescript"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(node .claude/bin/test_workflow.mjs)"],
  "acceptance": {"files": [".claude/bin/test_cycle_zz.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_zz.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": ["docs/assets/"], "codemap": null},
  "pins": {"literals": ["still weak after one revision"], "untouched": [{"file": "acceptance/test_docs.py", "reason": "it checks only that README links docs/how-it-works.md, which stays"}, {"file": "bench/acceptance/test_acceptance_bench.py", "reason": "it reads the version from plugin.json, whatever it is"}, {"file": "bench/test_bench.py", "reason": "it writes its own plugin.json in a temp dir"}]},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [],
     "files": [".claude/bin/plan_text.py", ".claude/bin/plan_rules.py", ".claude/bin/agentic.py", ".claude/bin/installer.py", ".claude/bin/guardrail.py", ".claude/bin/core.py", ".claude/workflows/agentic-implement.js", ".claude/bin/pipeline.py", ".claude/bin/pipeline_parts.py", ".claude/bin/run_history.py", ".claude/bin/test_workflow.mjs", ".claude/bin/test_definitions.py", ".claude/commands/architect.md", "docs/how-it-works.md", "docs/how-to/plugin.md", "docs/how-to/README.md", ".claude/bin/upgrade_notes.py", ".claude-plugin/plugin.json", ".claude/flow-budget.json"],
     "acs": ["AC-001", "AC-002", "AC-003", "AC-004", "AC-005", "AC-006", "AC-007", "AC-008"],
     "mirror": [".claude/bin/plan_rules.py:30-78", ".claude/bin/guardrail.py:387-415"]}
  ]
}
```

## 10. Decisions

| Decision | Discarded | Why |
|---|---|---|
| #283: needs validation, and the run goes on (user's choice) | A dispute by the test-author; both | No extra agent calls and the fewest engine changes. A person sees the evidence. |
| #207: the hook refuses (user's choice) | A warning at the stage close | It prevents the write instead of reporting it afterwards. |
| #202: by design, with a clear refusal (user's choice) | ROOT taken from the target path | That would widen what the guard lets an agent write. |
| #285: no network, no git (user's choice) | Fetching the newest tag | Simpler and testable; the clone already picks the version. |
| #280: an error, dated 2.32.0 (decided without asking) | A plain warning | The issue asks for an error. Dating it keeps approved plans valid. |
| #280: a citation needs "section", "§" or "implements" | Any `N.M` number | `Svelte 5.1` or `Python 3.9` would read as sections. |
| #281: entries with a `<write how ...>` placeholder reason that validate refuses (decided without asking) | Entries with a generic reason | A pasted generic reason would hide the decision the issue is about. |
| #284: a warning on existing files only (decided without asking) | Any path named | New files and outputs would flood the warnings. |
| plan_text.py as a new module | Adding to manifest_check.py | manifest_check.py is at 799 lines. |

## 11. Risks and open questions
- A citation written another way ("see 6.7") is not checked.
- A build command typed with extra arguments is not refused (the same limit as the whole-suite rule).
- #283: a weak test that is truly weak now lets a run end OK with a needs-validation item. The receipt and the pending list show it.
- `guardrail.py` (800 lines) and the workflow (1430 lines) have no room left: a fix that grows them needs a cut, since only a person raises `.claude/quality-baseline.json`.
- #283: the open audit items live in the run's memory, like the other pending lists: a run relaunched at a later wave does not carry them. The stopped run's result keeps them.
- `update` runs the checks with the flow it installs from (as install's own check), not the target's own `agentic.py`, which install may have kept as edited.
- A citation followed by "of" (`section 6.1 of RFC 6749`) and headings inside fences are not counted; a package block ends at the next `###` heading.
- The placeholder refusal of a reach reason is dated 2.32.0 too.
- Rollback: install 2.31.0.

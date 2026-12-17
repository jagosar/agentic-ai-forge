# Architecture: package B of #244, acceptance tests and wave 0: test doubles in the real call's shape, a relaunch that rewrites only the amended criteria's tests (issues 289, 291; agentic-flow 2.35.0)
Type: change · Size: standard

Executed by hand by the maintainer, tests first. Each test of `test_cycle_zzc.py` and both new conformance scenarios failed on main 5e63a49 and pass with the change.

## 1. Goal

Two field issues from xmm-next cycles 46 and 48 (2.32.0), both about wave 0's output being wrong or out of date.

**#289.** A wave-0 test double did not match the real call's arity. The `adb` double answered `get-state` only with more than 3 arguments, while the client sends exactly 3, and the double's self-test never exercised that branch. That blocked wave 1. After this change, the test-auditor has a check, "doubles out of shape": each branch of a double must be exercised with the real call's shape (the arity and argument order of the production call site or section 6). A branch reached only by a shape no caller sends is a high finding. The test-author's rule 8 says the same.

**#291.** After a stopped run, a design amendment added one criterion and changed two. The relaunch with `start_wave 2` skipped wave 0, so those acceptance tests were written by hand. After this change, a relaunch can name the amended criteria: `amended_acs` in the workflow's args, or `run-pipeline --amended AC-012` in the fallback. With `start_wave`, wave 0 then runs for those criteria only:
- the acceptance stage reopens;
- the test-author rewrites only their tests, which must end red (`--expect red`);
- the test-auditor checks them;
- then the waves resume at `start_wave`, with no baseline.

Without `start_wave`, the list is ignored.

Reproduction, on 5e63a49:
- `run-pipeline --start-wave 2 --amended AC-001` exits with the usage text, since the flag does not exist.
- The simulator with args `{start_wave: 2, amended_acs: ["AC-001"]}` runs no wave 0.

## 2. Scope

### Included
- `test-auditor.md`: the "doubles out of shape" check.
- `test-author.md`: rule 8 says the same.
- `agentic-implement.js`: `amended` from `opts.amended_acs`, wave 0 when it is set, the amended prompt, and the budget's wave 0.
- `pipeline.py`: `amended_acs`, the same condition, prompt and budget.
- `pipeline_parts.py`: `AC_WORD_RE`.
- `pipeline-spec.json`: the `test_author_amended` prompt.
- `launch.py`: `amended_args`, called by `run_pipeline`.
- `stage.py`: `close-stage ... --amended` drops the recorded acceptance files after its check.
- `pipeline_parts.py`: `RELAUNCH_AMENDED`, `AMENDED_SCOPE`, `wave0_texts`.
- `test_pipeline.py`: the simulator passes `amended_acs`.
- `conformance.json`: two scenarios.
- `implement.md`: how to relaunch with `amended_acs`.
- how-it-works, `NOTES["2.35.0"]`, `plugin.json`, the budget.

### Excluded (non-goals)
- Working out the amended criteria from a recorded plan (the user chose the explicit list).
- Re-running the baseline.

## 3. Stack
- Python 3.9+ standard library and `unittest`.
- Node built-ins and `node .claude/bin/test_workflow.mjs`.
- See section 7.

## 4. Repository structure
```
.claude/agents/test-auditor.md          WP-01  doubles out of shape
.claude/agents/test-author.md           WP-01  rule 8
.claude/workflows/agentic-implement.js  WP-01  amended wave 0
.claude/workflows/pipeline-spec.json    WP-01  test_author_amended
.claude/bin/pipeline.py                 WP-01  amended wave 0
.claude/bin/pipeline_parts.py           WP-01  AC_WORD_RE
.claude/bin/launch.py                   WP-01  --amended
.claude/bin/stage.py                    WP-01  close-stage --amended
.claude/bin/test_workflow.mjs           WP-01  the amended relaunch text
.claude/bin/test_pipeline.py            WP-01  the simulator passes amended_acs
.claude/bin/conformance.json            WP-01  2 scenarios
.claude/commands/implement.md           WP-01  the relaunch with amended_acs
docs/how-it-works.md                    WP-01
.claude/bin/upgrade_notes.py            WP-01  NOTES["2.35.0"]
.claude-plugin/plugin.json              WP-01  2.35.0
.claude/flow-budget.json                WP-01  code_lines and prompt_bytes from test_lean
.claude/bin/test_cycle_zzc.py           AT
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| The workflow's args | `.claude/workflows/agentic-implement.js:20-26` | `start_wave` and `only_wps` | read |
| Wave 0 | `.claude/workflows/agentic-implement.js:1353-1370` | It opens acceptance, runs the test-author, `close-stage acceptance --expect red`, then the auditor | read |
| The Python wave 0 | `.claude/bin/pipeline.py:255-285` | `wave_zero` | read |
| The launcher's args | `.claude/bin/launch.py:672-700` | `pipeline_args`, `run_pipeline` | read |
| The auditor's checklist | `.claude/agents/test-auditor.md:20-31` | Its checks, one bullet each | read |
| Wave-0 budget | `.claude/bin/pipeline.py:466-472` | `budget_at_start` counts wave 0's two calls | read |
| Simulator | `.claude/bin/test_pipeline.py:238-245` | `run_scenario` builds `Pipeline` from a scenario's args | read |
| close-stage | `.claude/bin/stage.py:461-520` | `--expect red` runs this run's files; RUN_FILES records them | read |

## 6. Contracts between modules

```python
# launch.py
def amended_args(args):  # -> (the other args, ["AC-012", ...]); exits with the usage text when --amended has no
#   --start-wave, no list, or an id that is not AC-NNN
# pipeline.Pipeline(..., amended_acs=None): kept only with a start_wave, and only ids matching AC_WORD_RE
# workflow args: amended_acs, kept only with start_wave, and only ids matching ^AC-\d+$
# prompt, the same text in both engines (pipeline-spec.json test_author_amended):
#   "Rewrite only the acceptance tests of these amended criteria: {acs}. Your brief is {brief}. Leave the other
#   criteria's tests as they are."   ({acs} joined with ", ")
```

## 7. Conventions
The flow's own style wins over the generic Python and TypeScript rules:
- no type annotations;
- standard library and Node built-ins only;
- lines up to 120 characters, functions up to 60 lines, files up to 800 lines;
- the workflow stays within 1470 lines and 64 long lines.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · Doubles in the real call's shape
  - Expected: `test-auditor.md` has the "**Doubles out of shape:**" check, naming the real call's shape; `test-author.md` says to exercise each branch with the real call's shape.
  - Must not: drop the existing checks.
  - Check: `test_cycle_zzc.py`.
  - WP: WP-01

- AC-002 · A relaunch that rewrites only the amended criteria's tests
  - Expected:
    - `amended_args(["--start-wave", "2", "--amended", "AC-001,AC-003"])` gives `(["--start-wave", "2"], ["AC-001", "AC-003"])`, with or without `--only`;
    - `--amended` without `--start-wave`, with an id that is not AC-NNN, or with no list exits;
    - in conformance with `{start_wave: 2, amended_acs: ["AC-001"]}`, the gates go `briefs`, `open-stage acceptance`, `close-stage acceptance AT=done --expect red`, then `open-stage 2` (no baseline, no wave 1), and the test-author's prompt names only AC-001;
    - without `start_wave`, the run is the usual one;
    - with an audit that fails once, the audit and revision prompts end with " Only these amended criteria are in scope: AC-001.";
    - a stop in that wave 0 has `relaunch` = `RELAUNCH_AMENDED`; `close-stage acceptance AT=done --amended` removes `.claude/state/acceptance-files.json`;
    - both engines agree.
  - Must not: run the baseline, or waves before `start_wave`; act on `amended_acs` without `start_wave`.
  - Check: `test_cycle_zzc.py`, `node .claude/bin/test_workflow.mjs`, `python3 -m unittest discover -s .claude/bin -p test_pipeline.py`.
  - WP: WP-01

### Work packages

#### WP-01 · Doubles in the real call's shape; a relaunch for amended criteria
- Wave: 1. Files: section 4. ACs: AC-001, AC-002.
- Patterns to mirror: `.claude/workflows/agentic-implement.js:20-26` (`only_wps`), `.claude/bin/launch.py:672-700`.
- Gotchas:
  - the workflow allowance is 1460 lines (1490 with growth);
  - `launch.py` and `pipeline.py` are at 800;
  - add text to `docs/how-it-works.md`, never reword it.
- Validation: the commands of AC-002, and the full verify.

```json wp-manifest
{
  "maintainer": true,
  "flow_version": "2.35.0",
  "stack": ["python", "typescript"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(node .claude/bin/test_workflow.mjs)"],
  "acceptance": {"files": [".claude/bin/test_cycle_zzc.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_zzc.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": [], "codemap": null},
  "pins": {"literals": [], "untouched": [{"file": "acceptance/test_docs.py", "reason": "it checks only that README links docs/how-it-works.md, which stays"}, {"file": "bench/acceptance/test_acceptance_bench.py", "reason": "it reads the version from plugin.json, whatever it is"}, {"file": "bench/test_bench.py", "reason": "it writes its own plugin.json in a temp dir"}]},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [],
     "files": [".claude/agents/test-auditor.md", ".claude/agents/test-author.md", ".claude/workflows/agentic-implement.js", ".claude/workflows/pipeline-spec.json", ".claude/bin/pipeline.py", ".claude/bin/pipeline_parts.py", ".claude/bin/launch.py", ".claude/bin/stage.py", ".claude/bin/test_pipeline.py", ".claude/bin/test_workflow.mjs", ".claude/bin/conformance.json", ".claude/commands/implement.md", "docs/how-it-works.md", ".claude/bin/upgrade_notes.py", ".claude-plugin/plugin.json", ".claude/flow-budget.json"],
     "acs": ["AC-001", "AC-002"], "mirror": [".claude/workflows/agentic-implement.js:20-26", ".claude/bin/launch.py:672-700"]}
  ]
}
```

## 10. Decisions

| Decision | Discarded | Why |
|---|---|---|
| #291: an explicit list of criteria (user's choice) | Detection from a recorded plan; both | Whoever amends knows which criteria changed. It is deterministic and needs less code. |
| #291: the rewritten tests must end red (user's choice) | Auditor only | A test that already passes does not prove the amendment. A green one stops and says why. |
| #291: reuse wave 0 with another prompt | A separate stage | Same gates, auditor and repair. Both engines stay close. |
| #289: a check in the auditor and a line in rule 8 | A deterministic scan of doubles | A double's branches and its callers' shapes cannot be read without understanding the code. |
| JS kept at 1470 lines by joining two 3-line blocks and two schema lines | Raising the allowance again | Same behaviour, no new allowance. |

## 11. Risks and open questions
- An amended criterion the code of an earlier wave already meets ends green, so wave 0 stops. Relaunch from the wave of the package that must change.
- `close-stage acceptance --expect red` judges the files written in this run, which are the rewritten ones. A criterion whose tests the test-author leaves untouched is not judged again.
- The double check is the auditor's judgement, not a scan.
- Final code review (fixed): the amended close (`--amended`) drops the run's recorded acceptance files, so the relaunched waves' stop gate runs the whole acceptance command again; the audit and revision prompts end with " Only these amended criteria are in scope: AC-NNN."; a stop in the amended wave 0 carries `RELAUNCH_AMENDED` (same `start_wave` and `amended_acs`). Workflow allowance raised from 1440 to 1460 at the maintainer's decision.
- The rewritten file may also hold tests of criteria already green: `--expect red` needs the run to fail, which the amended tests do.
- Rollback: install 2.34.0.

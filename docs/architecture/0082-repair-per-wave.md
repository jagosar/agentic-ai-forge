# Architecture: the acceptance repair runs once per wave, on the tests the blockers name (issue 262; lot 270; agentic-flow 2.29.0)
Type: change · Size: standard

## 1. Goal

When every package of a wave is done except those blocked only by the acceptance tests themselves (`blocker.in: "acceptance"`), the engines reopen the acceptance stage, run the test-author with the blockers and relaunch the blocked packages (design 0032). That repair runs **once per run**. In xmm-next cycle 40 (2.28.1), wave 2 blocked on a small acceptance-test defect after the run's one repair was spent; the only clean way on was a relaunch from wave 0, about 1.4 M tokens. After this change the repair runs **once per wave**, and the test-author's prompt limits it to the tests the blockers name.

Executed by hand by the maintainer: the code was written with the tests first and this plan records it (the plan review saw it already in place).

## 2. Scope

### Included
- Both engines: the once-per-run flag becomes a set of repaired waves; the repair prompt (JS and `pipeline-spec.json`) says to fix only the tests the blockers name.
- The conformance scenario `the acceptance repair runs once per run` becomes `… once per wave` (two waves, one repair each; a second block in a wave still stops), and the two tests that name it.
- Docs (`how-it-works.md`, `implement.md`) and a note.

### Excluded (non-goals)
- The other once-per-run repairs (test files, QA tests, old acceptance tests).
- A documented manual path (the user chose the automatic repair per wave).
- Enforcing the scope by zone: the prompt limits it; the close checks the acceptance zone as today.

## 3. Stack
Python 3.9+ and Node; no annotations in Python.

## 4. Repository structure
```
.claude/workflows/agentic-implement.js   WP-01  repairedWaves; the prompt
.claude/workflows/pipeline-spec.json     WP-01  prompts.test_author_repair
.claude/bin/pipeline.py                  WP-01  repaired_waves
.claude/bin/pipeline_repair.py           WP-01  repair_acceptance
.claude/bin/conformance.json             WP-01  the scenario, renamed
.claude/bin/test_acceptance_v222.py      WP-01  test_ac_005: two repairs
.claude/bin/test_cycle_f.py              WP-01  the scenario's name
docs/how-it-works.md                     WP-02
.claude/commands/implement.md            WP-02
.claude/bin/upgrade_notes.py             WP-02
.claude/flow-budget.json                 WP-02  measured code_lines and prompt_bytes; 0082 in the why
.claude/bin/test_cycle_zp.py             AT
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| The JS repair | `.claude/workflows/agentic-implement.js:794-826` | `repaired` flag; the test-author prompt | read |
| The Python repair | `.claude/bin/pipeline_repair.py:27-66`, `.claude/bin/pipeline.py:60-70` | `self.repaired` | read |
| The pinned scenario and tests | `.claude/bin/test_acceptance_v222.py:174-180`, `.claude/bin/test_cycle_f.py:26-33` | Once per run today | read |

## 6. Contracts between modules
No new contract: `repairAcceptance(wave, wpIds, output)` / `repair_acceptance(self, wave, wp_ids, output)` keep their signatures; they return None when `wave` was already repaired.

## 7. Conventions
- Mirror the modules; JS ≤1430 lines and ≤64 long lines. Archived as `docs/architecture/0082-repair-per-wave.md`.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · Each wave gets its repair, scoped to the blockers' tests
  - Expected: in `the acceptance repair runs once per wave`, both engines agree, run the repair twice (waves 1 and 2) and stop at wave 2 when it blocks again; both prompts hold `Fix only the tests these blockers name`.
  - Must not: repair a wave twice; repair in a fix wave.
  - Check: `test_cycle_zp.py` (fails on the code before the change); the fix-wave case by `test_acceptance_v222.py` `test_ac_006`.
  - WP: WP-01

- AC-002 · Docs and note
  - Expected: how-it-works says once per wave; implement.md says `At most one per wave`; `NOTES["2.29.0"]` names 262.
  - Must not: change the other once-per-run repairs (test files, QA tests, old acceptance tests).
  - Check: `test_cycle_zp.py`.
  - WP: WP-02

### Work packages

#### WP-01 · Once per wave
- Wave: 1. Files: the engines, the spec, conformance and the two pinned tests. ACs: AC-001.
- Patterns to mirror: `.claude/workflows/agentic-implement.js:794-826`, `.claude/bin/pipeline_repair.py:27-66`.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_pipeline.py`; `node .claude/bin/test_workflow.mjs`.

#### WP-02 · Docs and note
- Wave: 2. Files: docs, notes, budget. ACs: AC-002.
- Patterns to mirror: `.claude/bin/upgrade_notes.py:136-146`.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_lean.py`.

```json wp-manifest
{
  "maintainer": true,
  "flow_version": "2.29.0",
  "stack": ["python", "typescript"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(node .claude/bin/test_workflow.mjs)"],
  "acceptance": {"files": [".claude/bin/test_cycle_zp.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_zp.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": ["docs/assets/"], "codemap": null},
  "pins": {"untouched": [{"file": "acceptance/test_docs.py", "reason": "it checks only that README links docs/how-it-works.md, which stays"}]},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [],
     "files": [".claude/workflows/agentic-implement.js", ".claude/workflows/pipeline-spec.json", ".claude/bin/pipeline.py", ".claude/bin/pipeline_repair.py", ".claude/bin/conformance.json", ".claude/bin/test_acceptance_v222.py", ".claude/bin/test_cycle_f.py"],
     "acs": ["AC-001"], "mirror": [".claude/workflows/agentic-implement.js:794-826", ".claude/bin/pipeline_repair.py:27-66"]},
    {"id": "WP-02", "wave": 2, "depends_on": ["WP-01"],
     "files": ["docs/how-it-works.md", ".claude/commands/implement.md", ".claude/bin/upgrade_notes.py", ".claude/flow-budget.json"],
     "acs": ["AC-002"], "mirror": [".claude/bin/upgrade_notes.py:136-146"]}
  ]
}
```

## 10. Decisions

| Decision | Discarded | Why |
|---|---|---|
| Automatic repair once per wave (user) | A documented manual path | No person needed; one test-author call per repair, against a relaunch from wave 0 |
| Scope by prompt | A narrower zone for the repair | The close already refuses writes outside the acceptance zone; a per-file zone needs new stage machinery |

## 11. Risks and open questions
- A plan with many waves and broken tests can now spend one test-author call per wave; `fits_repair` still checks the budget.
- Rollback: install 2.28.1.

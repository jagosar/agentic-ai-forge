# Architecture: a relaunch's only-N.json never narrows a later run, and a wave's close needs every package's state (issue 272; agentic-flow 2.29.1)
Type: fix · Size: small

Executed by hand by the maintainer, tests first: the regression tests failed on main 18912fb and pass with the fix.

## 1. Goal

Design 0077 (#239) made `open-stage N --only` write `.claude/state/only-N.json`, which `stage_owners` reads, and only a later plain `open-stage N` removes it. In xmm-next cycle 41 a relaunch left `only-2.json = ["WP-03"]`; the next fresh run's `pipeline-plan` built `work_packages` through `stage_owners` and planned wave 2 as `["WP-03"]`, so WP-02 never ran, and `close-stage 2 WP-03=done` passed because a close only checks the states it is given. After this change:
- `pipeline-plan` builds `work_packages` from the manifest's waves and deletes every `only-*.json` (a relaunch writes its own again when it opens its first wave).
- A wave's `close-stage` (not `--fix`) fails, printing `<ID>: no state given: …`, when a package of the open stage (all of the wave, or the `--only` ones) has no state.
- The acceptance repair reopens its wave with `open-stage N --only <blocked>` in both engines, since its close names only the blocked packages.

Hypotheses (both confirmed by reading main d30ff6e and reproduced by the tests):
1. `pipeline-plan` reads the stale marker through `stage_owners` (`launch.py:779`).
2. `close_stage` checks only the marks it receives (`stage.py:462-496`).

Reproduction: `open-stage 1`, `close-stage 1 WP-01=done WP-02=blocker`, `open-stage 1 --only WP-02`, then `pipeline-plan`: wave 1 is `["WP-02"]`.

## 2. Scope

### Included
- `launch.pipeline_plan`, `stage.close_stage`, both engines' repair reopen, the tests that closed a wave with part of its packages, a note, 2.29.1.

### Excluded (non-goals)
- Fix waves (`--fix`) keep closing with the packages they fixed.

## 4. Repository structure
```
.claude/bin/launch.py                    WP-01  pipeline_plan: manifest waves; clears only-*.json
.claude/bin/stage.py                     WP-01  close_stage: every owner of the open wave needs a state
.claude/workflows/agentic-implement.js   WP-01  the repair reopens with --only
.claude/bin/pipeline_repair.py           WP-01  the same
.claude/bin/test_acceptance_v222.py      WP-01  the reopen gate is now --only
.claude/bin/test_cycle_b.py              WP-01  closes with every package
.claude/bin/test_guardrail.py            WP-01  closes with every package
docs/how-it-works.md                     WP-01
.claude/bin/upgrade_notes.py             WP-01  NOTES["2.29.1"]
.claude-plugin/plugin.json               WP-01  2.29.1
.claude/flow-budget.json                 WP-01
.claude/bin/test_cycle_zr.py             AT
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| The plan's waves | `.claude/bin/launch.py:756-783` | `work_packages` built per wave | read |
| The marker | `.claude/bin/stage.py:70-76`, `.claude/bin/stage.py:436-460` | written by `--only`, removed by a plain open | read |
| The close | `.claude/bin/stage.py:462-505` | `marks`, `fix`, `judged` | read |

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · A fresh run plans every package
  - Expected: after the reproduction, `pipeline-plan`'s wave 1 is `["WP-01", "WP-02"]` and `only-1.json` is gone.
  - Must not: narrow a wave from a marker.
  - Check: `test_cycle_zr.py`. Fails before the change.
  - WP: WP-01

- AC-002 · A close without a package's state fails
  - Expected: `open-stage 1` then `close-stage 1 WP-02=done` exits 3 with `WP-01: no state given`; after `open-stage 1 --only WP-02`, `close-stage 1 WP-02=done` exits 0; a `--fix` close is not held to it.
  - Check: `test_cycle_zr.py`.
  - WP: WP-01

- AC-003 · The repair reopens with --only
  - Expected: both engines' gates in `a wave blocked by the acceptance tests is repaired and resumed` hold `open-stage 1 --only WP-02`, and the run ends OK.
  - Check: `test_cycle_zr.py`.
  - WP: WP-01

- AC-004 · The note
  - Expected: `NOTES["2.29.1"]` names 272.
  - Check: `test_cycle_zr.py`.
  - WP: WP-01

### Work packages

#### WP-01 · The fix
- Wave: 1. Files: section 4. ACs: AC-001 .. AC-004.
- Patterns to mirror: `.claude/bin/stage.py:462-505`.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_cycle_zr.py`; the whole suite.

```json wp-manifest
{
  "maintainer": true,
  "flow_version": "2.29.1",
  "stack": ["python", "typescript"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(node .claude/bin/test_workflow.mjs)"],
  "acceptance": {"files": [".claude/bin/test_cycle_zr.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_zr.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": ["docs/assets/"], "codemap": null},
  "pins": {"untouched": [{"file": "acceptance/test_docs.py", "reason": "it checks only that README links docs/how-it-works.md, which stays"}, {"file": "bench/acceptance/test_acceptance_bench.py", "reason": "it reads the version from plugin.json, whatever it is"}, {"file": "bench/test_bench.py", "reason": "it writes its own plugin.json in a temp dir"}]},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [],
     "files": [".claude/bin/launch.py", ".claude/bin/stage.py", ".claude/workflows/agentic-implement.js", ".claude/bin/pipeline_repair.py", ".claude/bin/test_acceptance_v222.py", ".claude/bin/test_cycle_b.py", ".claude/bin/test_guardrail.py", "docs/how-it-works.md", ".claude/bin/upgrade_notes.py", ".claude-plugin/plugin.json", ".claude/flow-budget.json"],
     "acs": ["AC-001", "AC-002", "AC-003", "AC-004"], "mirror": [".claude/bin/stage.py:462-505"]}
  ]
}
```

## 10. Decisions

| Decision | Discarded | Why |
|---|---|---|
| Plan from the manifest and clear the markers at pipeline-plan | Only clear them | Both: the plan never depends on state left by another run |
| The close needs every owner's state | Compare with the ledger | The ledger survives runs, so a package done in an earlier run would pass unlaunched |
| The repair reopens with --only | Exempt the repair's close | One rule for every wave close; the ledger shows the others done after the failed close |

## 11. Risks and open questions
- A hand-run `close-stage N` with part of the wave now fails: name every package, or open with `--only`.
- Rollback: install 2.29.0.

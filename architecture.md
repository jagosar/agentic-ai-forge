# Architecture: a criterion that reads a later wave's file is a validate error unless the plan declares it in `reach` (issue 265; lot 270; agentic-flow 2.29.0)
Type: change · Size: standard

Executed by hand by the maintainer: the tests were written first, then the code; this plan records it.

## 1. Goal

`validate` warns when a criterion names, in backticks, a file of a package in a later wave than every package that answers for it (design 0060). In xmm-next cycle 40 (2.28.1) two such warnings went unread and the run blocked in wave 2. After this change:
- The finding is an **error**, unless the manifest's new `reach` list declares it: `{"ac", "file", "reason"}`, the reason saying how the test tolerates the missing file (a skip until the writer's wave).
- The rule is dated (design 0079): `RULES_SINCE["reach"] = "2.29.0"`. A plan written before, or with no `flow_version`, keeps the warning.
- `reach` is checked for shape: a list of objects with non-empty `ac`, `file` and `reason`.

## 2. Scope

### Included
- `plan_rules`: `RULES_SINCE["reach"]`, `reach_findings(manifest, findings)`, the shape check in `version_errors`.
- `cmd_validate`: reach errors refuse the plan ("Invalid manifest:", exit 1); the rest stay warnings.
- `architect.md` (the `reach` field), `MANIFEST_FIELDS`, `how-it-works.md`, a note, the budget.

### Excluded (non-goals)
- Checking that the test really tolerates the file: the reason is the architect's word, read by the plan reviewer.
- The pipeline stages: they never read `architecture.md`'s text, so the rule is `validate`'s alone, as the warning was.

## 3. Stack
Python 3.9+, standard library; no annotations (the flow's style, which wins over `.claude/rules/agentic/python.md`).

## 4. Repository structure
```
.claude/bin/plan_rules.py          WP-01  RULES_SINCE["reach"], reach_findings, the reach shape check
.claude/bin/agentic.py             WP-01  cmd_validate refuses reach errors
.claude/bin/test_definitions.py    WP-02  MANIFEST_FIELDS gains reach
.claude/commands/architect.md      WP-02  the reach field; self-validation rule 8 says validate refuses
docs/how-it-works.md               WP-02  the wave reach bullet
.claude/bin/upgrade_notes.py       WP-02  a line in NOTES["2.29.0"]
.claude/flow-budget.json           WP-02  measured code_lines and prompt_bytes; 0083 in the why
.claude/bin/test_cycle_zq.py       AT
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| The finding's text | `.claude/bin/manifest_check.py:205-224` | `"{ac} ({owner}, wave N) names {path}, a file of {other} in wave M: …"`; manifest_check is at 799 lines, so it is parsed, not changed | read |
| Dated rules | `.claude/bin/plan_rules.py:1-30` | `written_before(manifest, rule)` | read |
| validate | `.claude/bin/agentic.py:224-246` | Errors go to stderr after "Invalid manifest:", exit 1 | read |
| The warning's tests | `.claude/bin/test_cycle_u.py:25-70` | Plans without flow_version: they keep the warning | read |

## 6. Contracts between modules

```python
# .claude/bin/plan_rules.py
RULES_SINCE = {"pins": "2.28.0", "reach": "2.29.0"}
def reach_findings(manifest, findings):  # -> (errors, warnings)
    """findings: wave_reach_warnings's texts. Those declared in reach (by AC and file) drop out; for a plan written
    before the rule the rest are warnings, else errors, each followed by how to fix it."""
# A declared file is a bare path, without :lines (the finding's path has its line range stripped). A reach entry
# that matches no finding is accepted silently.
# version_errors(manifest) also returns 'reach: a list of {"ac", "file", "reason"}, each a non-empty string.'
```

## 7. Conventions
- Mirror the modules; lines ≤120. Archived as `docs/architecture/0083-wave-reach-error.md`.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · A new plan is refused; a declared or older plan is not
  - Expected: a plan with `flow_version` 2.29.0 whose AC-001 reads `src/c.py` (wave 2) exits 1 with the finding and `reach` on stderr; with `reach` declaring AC-001 and `src/c.py`, exit 0 and no finding; with `flow_version` 2.28.1 or none, exit 0 and the warning.
  - Must not: refuse a plan written before 2.29.0.
  - Check: `test_cycle_zq.py`. Fails before the change.
  - WP: WP-01

- AC-002 · The shape of reach
  - Expected: a well-formed list gives no `reach` error; `"x"`, an entry without `reason`, or an empty `ac` give exactly one.
  - Check: `test_cycle_zq.py`.
  - WP: WP-01

- AC-003 · Docs and note
  - Expected: architect.md documents `reach`; `NOTES["2.29.0"]` names 265.
  - Must not: drop the 261-263 notes.
  - Check: `test_cycle_zq.py`; `test_definitions.py`.
  - WP: WP-02

### Work packages

#### WP-01 · The error
- Wave: 1. Files: `plan_rules.py`, `agentic.py`. ACs: AC-001, AC-002.
- Patterns to mirror: `.claude/bin/plan_rules.py:1-30`.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_cycle_zq.py`; `python3 -m unittest discover -s .claude/bin -p test_cycle_u.py`.

#### WP-02 · Docs
- Wave: 2. Files: as section 4. ACs: AC-003.
- Patterns to mirror: `.claude/commands/architect.md:233`.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_definitions.py`; `python3 -m unittest discover -s .claude/bin -p test_lean.py`.

```json wp-manifest
{
  "maintainer": true,
  "flow_version": "2.29.0",
  "stack": ["python"],
  "allow_bash": ["Bash(python3 -m unittest:*)"],
  "acceptance": {"files": [".claude/bin/test_cycle_zq.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_zq.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": ["docs/assets/"], "codemap": null},
  "pins": {"untouched": [{"file": "acceptance/test_docs.py", "reason": "it checks only that README links docs/how-it-works.md, which stays"}]},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [], "files": [".claude/bin/plan_rules.py", ".claude/bin/agentic.py"],
     "acs": ["AC-001", "AC-002"], "mirror": [".claude/bin/plan_rules.py:1-30"]},
    {"id": "WP-02", "wave": 2, "depends_on": ["WP-01"],
     "files": [".claude/bin/test_definitions.py", ".claude/commands/architect.md", "docs/how-it-works.md", ".claude/bin/upgrade_notes.py", ".claude/flow-budget.json"],
     "acs": ["AC-003"], "mirror": [".claude/commands/architect.md:233"]}
  ]
}
```

## 10. Decisions

| Decision | Discarded | Why |
|---|---|---|
| Error unless declared in `reach` (user) | A plain error | Some plans read a later file on purpose, with a test that skips until then |
| Dated by flow_version | Error for every plan | An upgrade never refuses an approved plan (design 0079) |
| Parse the finding's text | Change manifest_check | It is at 799 of 800 lines |

## 11. Risks and open questions
- A change to the finding's wording in manifest_check breaks the parse; `test_cycle_zq.py` would fail.
- Rollback: install 2.28.1.

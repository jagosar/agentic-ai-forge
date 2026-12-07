# Architecture: the architect reproduces first, scans for conflicts and designs contested contracts twice (issues 62, 61 and 63; agentic-flow 2.24.15)
Type: change · Size: small

## 1. Goal

Three items of the roadmap change how `/architect` writes a plan:
- **#62.** A fix plan starts from a command that reproduces the exact symptom, already run, with its output. That command goes in section 1 as `Reproduction:`, before any hypothesis. Section 10 then lists 3 to 5 falsifiable hypotheses, each with how it was tested.
- **#61.** When packages share a wave, the plan carries a `Conflict scan` annex. It has one row for each pair of packages that share a contract, and one row for each package's tests against its own code. Each row records the ruling, before wave 1.
- **#63.** In a large plan, each contested section-6 contract is designed twice. Section 10 says which design won, and why.

The architect's instructions say all three. `validate` turns each into a warning, never an error, so a plan that skips one is told.

## 2. Scope

### Included

- `architect.md`: the fix row, and self-validation items 6 and 7.
- `manifest_check.plan_shape_warnings`, printed by `validate`.
- Release 2.24.15.

### Excluded (non-goals)

- Errors instead of warnings.
- The bench measurement the roadmap asks for. It cannot run in this session, so it is left to a person.

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| `complexity_warnings` gives validate's advice, and `cmd_validate` prints each warning | `.claude/bin/manifest_check.py:107-130`, `.claude/bin/agentic.py:211-226` | `plan_shape_warnings(manifest, text)` is printed beside it | read |
| The architect's type table and self-validation list | `.claude/commands/architect.md:23-36`, `.claude/commands/architect.md:233-243` | Gain the three rules | read |

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · `validate` warns on the three shapes
  - Scenario: a `Repo` with WP-01 and WP-02 in wave 1. The plan's text starts with `Type: fix · Size: large`. It has no `Reproduction:` line, no `Conflict scan` heading, and does not contain the words `designed twice`.
  - Expected:
    - `validate` exits 0;
    - it prints three `warning:` lines holding `Reproduction:`, `conflict scan` and `designed twice`;
    - with all three present, none of the three warnings is printed.
  - Must not: turn any of them into an error.
  - Check: `test_cycle_m.py`.
  - WP: WP-01

- AC-002 · The architect is told
  - Expected: `architect.md` holds `Reproduction:`, `falsifiable`, `Conflict scan` and `designed twice`.
  - Check: `test_cycle_m.py`.
  - WP: WP-01

- AC-003 · Docs and release 2.24.15
  - Expected:
    - the plugin's version is at least 2.24.15;
    - the release notes name `61`, `62` and `63`;
    - the docs hold `Conflict scan`;
    - `quality` exits 0.
  - WP: WP-02

### Work packages

#### WP-01 · The architect's rules and validate's warnings

- Wave: 1.
- Files: `.claude/commands/architect.md`, `.claude/bin/manifest_check.py`, `.claude/bin/agentic.py`.
- ACs: AC-001, AC-002.
- Patterns to mirror: `.claude/bin/manifest_check.py:107-130`.

#### WP-02 · Docs and release 2.24.15

- Wave: 2.
- Files: `docs/how-it-works.md`, `.claude-plugin/plugin.json`, `.claude/bin/upgrade.py`, `.claude/flow-budget.json`, `.claude/bin/test_acceptance_v222.py`.
- ACs: AC-003.
- Patterns to mirror: `.claude/bin/upgrade.py:156-163`.

```json wp-manifest
{
  "maintainer": true,
  "stack": ["python"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(python3 .claude/bin/agentic.py quality)"],
  "acceptance": {"files": [".claude/bin/test_cycle_m.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_m.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": ["docs/assets/"], "codemap": null},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [], "files": [".claude/commands/architect.md", ".claude/bin/manifest_check.py", ".claude/bin/agentic.py"],
     "acs": ["AC-001", "AC-002"], "mirror": [".claude/bin/manifest_check.py:107-130"]},
    {"id": "WP-02", "wave": 2, "depends_on": ["WP-01"], "files": ["docs/how-it-works.md", ".claude-plugin/plugin.json", ".claude/bin/upgrade.py", ".claude/flow-budget.json", ".claude/bin/test_acceptance_v222.py"],
     "acs": ["AC-003"], "mirror": [".claude/bin/upgrade.py:156-163"]}
  ]
}
```

## 10. Decisions

All of these were taken in auto mode, at the user's request.

| Decision | Discarded | Why |
|---|---|---|
| Rules in the architect's instructions, plus validate warnings | Errors | A small plan has nothing to scan, and a refactor has no symptom. Warnings inform without blocking |
| The three roadmap items in one small cycle | Three cycles | They change the same two files and none touches the engines |
| No bench run | Before-and-after bench | The bench needs real model runs, which this session cannot pay for. Left to a person |

## 11. Risks and open questions

- The text patterns can miss a differently worded section, which gives a false warning. That is harmless.
- Rollback: install 2.24.14.

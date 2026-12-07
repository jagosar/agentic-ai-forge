# Architecture: shortcut markers and a debt ledger (issue 67; agentic-flow 2.24.16)
Type: feature · Size: small

## 1. Goal

A shortcut taken on purpose is marked where it lives, as a comment: `shortcut: <limit>, <when to upgrade>`. `agentic.py debt` turns those markers into a debt ledger. Two rules keep the markers honest:

- When a stage closes, a new marker that lacks either part is refused, like the other shortcuts in `core.SHORTCUT_RES`.
- The implementer is told to mark each known limit it leaves in place.

## 2. Scope

### Included

- `debt.py`, which provides `markers` and `render`.
- `agentic.py debt [--json]`. It exits 3 when a marker is malformed.
- A malformed-marker entry in `SHORTCUT_RES`.
- Implementer rule 7.
- Registration: `INSTALL_BIN` and the command count in `test_definitions`.
- Release 2.24.16.

### Excluded (non-goals)

Writing the ledger to a file. The command prints it, and the person decides where it goes.

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| `SHORTCUT_RES` and `shortcut_problems` check what a stage's change adds to a code file | `.claude/bin/core.py:146-160`, `.claude/bin/core.py:186-196` | The malformed marker becomes one more entry | read |
| `source_files(root)` lists the repository's files | `.claude/bin/core.py:352-356` | The ledger scans the code files among them | read |
| The implementer's rules | `.claude/agents/implementer.md:15-27` | Rule 7 is added | read |

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · The ledger lists well-formed markers and reports malformed ones
  - Scenario: a repository with these code files:
    - `src/a.py` holding `# shortcut: loads the whole file, stream it past 10 MB`;
    - `src/b.js` holding `// shortcut: later`;
    - `README.md` holding a marker, which does not count because it is not a code file.
  - Expected:
    - `debt --json` exits 3;
    - its `shortcuts` list has one entry, `src/a.py:1`, with the limit `loads the whole file`;
    - its `malformed` list has one entry, `src/b.js:1`;
    - without `src/b.js`, `debt` exits 0 and prints `# Debt ledger`.
  - Check: `test_cycle_n.py`.
  - WP: WP-01

- AC-002 · A new malformed marker is refused when a stage closes
  - Action: `core.shortcut_problems("src/a.py", "", "# shortcut: later\n")`.
  - Expected:
    - it holds `a shortcut marker without its limit and when to upgrade`;
    - a well-formed marker gives `[]`;
    - the text `"shortcut: x"` inside a string, with no comment marker, gives `[]`.
  - Check: `test_cycle_n.py`.
  - WP: WP-01

- AC-003 · Docs and release 2.24.16
  - Expected:
    - `plugin.json` is at version 2.24.16 or later;
    - the release notes name `67`;
    - the docs hold `debt`;
    - `implementer.md` holds `shortcut:`;
    - `INSTALL_BIN` names `debt`;
    - `agentic.py quality` exits 0.
  - WP: WP-02

### Work packages

#### WP-01 · The markers and the ledger

- Wave: 1.
- Files: `.claude/bin/debt.py`, `.claude/bin/core.py`, `.claude/bin/agentic.py`, `.claude/bin/installer.py`, `.claude/bin/test_definitions.py`, `.claude/agents/implementer.md`.
- ACs: AC-001, AC-002.
- Patterns to mirror: `.claude/bin/core.py:146-160`.

#### WP-02 · Docs and release 2.24.16

- Wave: 2.
- Files: `docs/how-it-works.md`, `.claude-plugin/plugin.json`, `.claude/bin/upgrade.py`, `.claude/flow-budget.json`, `.claude/bin/test_acceptance_v222.py`.
- ACs: AC-003.
- Patterns to mirror: `.claude/bin/upgrade.py:156-163`.

```json wp-manifest
{
  "maintainer": true,
  "stack": ["python"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(python3 .claude/bin/agentic.py quality)"],
  "acceptance": {"files": [".claude/bin/test_cycle_n.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_n.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": ["docs/assets/"], "codemap": null},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [], "files": [".claude/bin/debt.py", ".claude/bin/core.py", ".claude/bin/agentic.py", ".claude/bin/installer.py", ".claude/bin/test_definitions.py", ".claude/agents/implementer.md"],
     "acs": ["AC-001", "AC-002"], "mirror": [".claude/bin/core.py:146-160"]},
    {"id": "WP-02", "wave": 2, "depends_on": ["WP-01"], "files": ["docs/how-it-works.md", ".claude-plugin/plugin.json", ".claude/bin/upgrade.py", ".claude/flow-budget.json", ".claude/bin/test_acceptance_v222.py"],
     "acs": ["AC-003"], "mirror": [".claude/bin/upgrade.py:156-163"]}
  ]
}
```

## 10. Decisions

All of these were taken in auto mode, at the user's request.

| Decision | Discarded | Why |
|---|---|---|
| The marker lives in a comment, as `shortcut: <limit>, <when>` | A separate file listing the debt | A marker next to the code cannot drift away from it |
| A malformed new marker is refused when a stage closes | Prompt only | It turns a written rule into a check (#188's direction) |
| The ledger is printed, not written to a file | A `docs/DEBT.md` kept up to date | No new file to maintain; the receipt or the retro can quote it |
| Version 2.24.16 | 2.25.0 | Additive |

## 11. Risks and open questions

A marker written in an unusual comment style is not seen. That is harmless: it simply stays unlisted. Rollback: install 2.24.15.

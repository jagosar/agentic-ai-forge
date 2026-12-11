# Architecture: validate warns when two packages of one wave share a compilation unit, and a sibling's compile error is not a blocker (issue 240; lot 257; agentic-flow 2.28.0)
Type: fix · Size: standard

## 1. Goal

In xmm-next cycle 36, two packages of one wave edited files of the same Go package. A compile error in one package's file broke the other's `go vet` and `go test`, and that package could not fix it: the file was outside its zone. After this change:
- `validate` warns, once per wave and unit, when two or more packages of one wave own files of the same compilation unit: a Go package (the folder of `.go` files), a TypeScript or Svelte project (the nearest `tsconfig.json`), a Rust crate (the nearest `Cargo.toml`) or a C# project (the nearest folder with a `.csproj`). The architect can merge them or move one to another wave.
- The implementer's brief says that a compile or type error in a file outside its zone, in a unit shared with a sibling, is not its to fix: it lists it in `not_checked`, not as `BLOCKED`.

Hypotheses (why a sibling's error blocks the other):
1. The plan put two packages of one wave in one Go package: confirmed by the report.
2. The implementer treats any failing check of its validation as its own: its brief has no rule for a sibling's file.
3. validate has no view of compilation units: confirmed, no such check exists.

Reproduction: a manifest with WP-01 owning `svc/a.go` and WP-02 owning `svc/b.go`, both in wave 1. `agentic.py validate` prints no warning today.

## 2. Scope

### Included
- A new module `units_scan.py` with `shared_unit_warnings`, called from `cmd_validate`.
- The installer's list, `implementer.md` step 6, `docs/how-it-works.md`, a line in `NOTES["2.28.0"]`.

### Excluded (non-goals)
- An error: it stays a warning (the user chose a warning plus the brief rule).
- Other units (Java modules, Python packages): not detected.
- Changing how the flow attributes a failure.

## 3. Stack
Python 3.9+, standard library only. No annotations.

## 4. Repository structure
```
.claude/bin/units_scan.py         WP-01  new: unit_of, shared_unit_warnings
.claude/bin/agentic.py            WP-02  cmd_validate prints shared_unit_warnings
.claude/bin/installer.py          WP-02  INSTALL_BIN gains units_scan
.claude/agents/implementer.md     WP-02  step 6: a sibling's compile error goes in not_checked
docs/how-it-works.md              WP-02  one sentence near the validate warnings
.claude/bin/upgrade.py            WP-02  a line in NOTES["2.28.0"]
.claude/flow-budget.json          WP-02
.claude/bin/test_cycle_zi.py      AT
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| A scan module beside manifest_check | `.claude/bin/pins_scan.py:1-30` | Module docstring naming the design; imports only `core` and the standard library | read |
| validate's warnings | `.claude/bin/agentic.py:222-235` | Add `+ shared_unit_warnings(manifest)` to the printed list; import it beside the other imports (`.claude/bin/agentic.py:108-125`) | read |
| A warning over the packages, grouped by wave | `.claude/bin/manifest_check.py:110-133` | `wp.get("wave")` an int; ids via `wp["id"]`; folders end in `/` | read |
| Folder entries expanded on disk | `.claude/bin/manifest_check.py:138-145` | `ROOT / entry`, `rglob("*")`, `is_file()` | read |
| The installer's list | `.claude/bin/installer.py:20-23` | Append `units_scan` | read |
| The implementer's step 6 and `not_checked` | `.claude/agents/implementer.md:66` | One sentence after "…lists the check for a person." | read |
| Test helper | `.claude/bin/test_agentic.py:46-75` | `Repo(manifest)`, `repo.write(rel, text)`, `repo.run("validate")` | read |
| `manifest_check.py` is at 797 of 800 lines | `.claude/bin/manifest_check.py:1-20` | That is why the check is a new module | read |

## 5. Data model
None.

## 6. Contracts between modules

```python
# .claude/bin/units_scan.py
TS_SUFFIXES = (".ts", ".tsx", ".mts", ".cts", ".svelte")

def unit_of(rel):  # str (a relative file path) -> (kind, folder) or None
    """('go', parent folder) for .go; ('ts', the nearest folder holding tsconfig.json) for TS_SUFFIXES;
    ('rust', the nearest folder holding Cargo.toml) for .rs; ('csharp', the nearest folder holding a *.csproj) for
    .cs. The search walks up from the file's folder to the repository root, inclusive; None when nothing is found or
    the suffix is none of those. folder is a relative POSIX path, '.' for the root."""

def shared_unit_warnings(manifest):  # -> list of str
    """One warning per (wave, unit) that two or more packages of that wave own files of, sorted by wave then folder:
    f"wave {wave}: {', '.join(sorted(ids))} own files of the same {label} ({folder}/): a compile error in one blocks "
    "the others' checks; merge them or put them in different waves"
    where label is 'Go package', 'TypeScript project', 'Rust crate' or 'C# project'. A file entry counts as it is,
    even if it does not exist yet; a folder entry counts the files under it on disk. Packages without an int wave or
    a files list are skipped."""
```

## 7. Conventions
- Mirror the modules' style; lines ≤120, functions ≤60.
- No annotations, against `.claude/rules/agentic/python.md`: the flow's code runs on Python 3.9 and has none (plan wins).
- A unit at the repository root prints `(./)`.
- Tests named `test_ac_00N_<behaviour>`.
- Release on `release/2.28`; archived as `docs/architecture/0075-shared-units.md`.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · Two packages of one wave in one Go package are warned once
  - Scenario: a `Repo` with WP-01 `["svc/a.go"]`, WP-02 `["svc/b.go"]`, wave 1, and WP-03 `["src/c.py"]`, wave 2.
  - Action: `agentic.py validate`.
  - Expected: exit 0 and exactly one line starting `warning: wave 1: WP-01, WP-02 own files of the same Go package (svc/)`.
  - Must not: warn when WP-02 is in wave 2, or when it owns `other/b.go`.
  - Check: `test_cycle_zi.py`. Fails before the change.
  - WP: WP-01

- AC-002 · TS, Rust and C# units come from their markers
  - Expected:
    - With `web/tsconfig.json` on disk, WP-01 `["web/src/a.ts"]` and WP-02 `["web/lib/"]` holding `web/lib/x.svelte`, both wave 1 → one warning naming `TypeScript project (web/)`. Without the tsconfig → none.
    - `crate/Cargo.toml` on disk, WP-01 `["crate/src/a.rs"]`, WP-02 `["crate/src/b.rs"]`, wave 1 → `Rust crate (crate/)`.
    - `app/App.csproj` on disk, WP-01 `["app/A.cs"]`, WP-02 `["app/B.cs"]`, wave 1 → `C# project (app/)`.
  - Must not: count a folder entry with no such file under it.
  - Check: `test_cycle_zi.py`.
  - WP: WP-01

- AC-003 · The brief and docs
  - Expected: `implementer.md` step 6 has a sentence holding `sibling`, `not_checked` and `BLOCKED`; `docs/how-it-works.md` mentions `compilation unit`; `units_scan` is in `installer.INSTALL_BIN`; `NOTES["2.28.0"]` names 240 and keeps 242, 252, 255 and 256.
  - Must not: drop the older notes.
  - Check: `test_cycle_zi.py` (docs parts skipped outside the flow's repo).
  - WP: WP-02

### Work packages

#### WP-01 · The scan

- Wave: 1. Files: `.claude/bin/units_scan.py`. ACs: AC-001, AC-002.
- Patterns to mirror: `.claude/bin/pins_scan.py:1-30`, `.claude/bin/manifest_check.py:110-133`.
- Gotchas:
  - Imports: `from core import ROOT` and the standard library only.
  - The walk stops at `ROOT`; guard `OSError` on disk reads (a vanished folder) and skip the entry.
  - One package with two files in one unit is no warning: count distinct package ids.
  - `C#`: a folder holds a project when `any(folder.glob("*.csproj"))`.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_cycle_zi.py -k ac_001 -k ac_002`.

#### WP-02 · Wiring, brief and docs

- Wave: 2: it imports `units_scan` in `agentic.py` (every `agentic.py` call fails until the module exists), and the budget counts WP-01's code.
- Files: `.claude/bin/agentic.py`, `.claude/bin/installer.py`, `.claude/agents/implementer.md`, `docs/how-it-works.md`, `.claude/bin/upgrade.py`, `.claude/flow-budget.json`. ACs: AC-003.
- Patterns to mirror: `.claude/bin/agentic.py:222-235`, `.claude/bin/installer.py:20-23`, `.claude/bin/upgrade.py:156-166`.
- Gotchas: `code_lines` and `prompt_bytes` to the values `test_lean.py` prints, appending "; 0075 (issue 240: …)" to the `why`.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_lean.py`; `python3 -m unittest discover -s .claude/bin -p test_definitions.py`; `python3 -m unittest discover -s .claude/bin -p test_cycle_zi.py -k ac_003`.

```json wp-manifest
{
  "maintainer": true,
  "stack": ["python"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(python3 .claude/bin/agentic.py quality)"],
  "acceptance": {"files": [".claude/bin/test_cycle_zi.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_zi.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": ["docs/assets/"], "codemap": null},
  "pins": {"untouched": [{"file": "acceptance/test_docs.py", "reason": "it checks only that README links docs/how-it-works.md, which stays"}]},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [], "files": [".claude/bin/units_scan.py"],
     "acs": ["AC-001", "AC-002"], "mirror": [".claude/bin/pins_scan.py:1-30", ".claude/bin/manifest_check.py:110-133"]},
    {"id": "WP-02", "wave": 2, "depends_on": ["WP-01"],
     "files": [".claude/bin/agentic.py", ".claude/bin/installer.py", ".claude/agents/implementer.md", "docs/how-it-works.md", ".claude/bin/upgrade.py", ".claude/flow-budget.json"],
     "acs": ["AC-003"], "mirror": [".claude/bin/agentic.py:222-235", ".claude/bin/installer.py:20-23", ".claude/bin/upgrade.py:156-166"]}
  ]
}
```

## 9. Test strategy
- `test_cycle_zi.py` written first; `Repo` writes the files and markers; `validate`'s stdout is read.
- Executed by hand by the maintainer.

## 10. Decisions

| Decision | Discarded | Why |
|---|---|---|
| Warning plus brief rule (user) | Only one of them | The warning prevents it at design time; the rule keeps a run going when the plan still shares a unit |
| Go, TS/Svelte, Rust and C# (user) | Go and TS only | Deterministic markers; cheap to add |
| A new module | Inside manifest_check | That file is at 797 of 800 lines |
| Printed by `cmd_validate` beside the other warnings | Inside `complexity_warnings` | Keeps manifest_check untouched |

## 11. Risks and open questions
- A large folder entry costs an `rglob`; the same as the type-check warning of design 0070.
- Go test files (`_test.go`) of an external test package (`package x_test`) share the folder but compile apart; they are still counted. A false warning, never an error.
- Rollback: install 2.27.5.

## Annex A · Conflict scan

| Pair | Shared contract | Conflict |
|---|---|---|
| WP-01 · WP-02 | `shared_unit_warnings(manifest)` | WP-02 imports it: wave 2, by implementation |

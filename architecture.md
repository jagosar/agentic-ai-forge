# Architecture: P0 of #244: lint and security findings go by path only; validate --finished for a plan whose cycle already ran (issues 277, 276; agentic-flow 2.31.0)
Type: fix · Size: small

Executed by hand by the maintainer, tests first: `test_cycle_zx.py` and `test_cycle_zy.py` failed on main 9695dd6 and pass with the fix.

Reproduction: on 9695dd6, `_suspects` with `[acceptance/vehicle_ac003_test.go:45] - G104` in the security phase returned `{"WP-03": ...}`; `agentic.py validate` on a plan whose mirror names a deleted file exited 1 with `WP-01: mirror points to a file that does not exist: src/gone.py`, and the installer reported that as a failed install.

## 1. Goal

Issue 277: `verification.attribute` reads `AC-NNN` anywhere in a failing line, so 4 gosec findings in `acceptance/vehicle_ac003_test.go` sent package AC-003's owner to a fix cycle for a file it cannot write (the "ac003" in the path). After this change the `lint` and `security` phases attribute by file path only, as `quality` already did: such a finding is the acceptance zone's (`at_suspects`). The `tests`, `acceptance`, `build` and `types` phases still attribute by criterion too.

Narrowed after the final code review (user's choice): blanking criterion numbers read in zone paths in the test phases was both incomplete (Go prints base names, pytest's JUnit dotted module names, Go package paths have no extension) and regressive (a test in `acceptance/test_ac003.py` without the AC in its name became unowned, so the 0076 retry could hide a regression; a type error in an acceptance file over a symbol a package did not export stopped reaching that package). The racy harness self-test of the issue stays open on #277: from the output alone it cannot be told from a real regression of WP-03.

Issue 276: after a cycle, the plan left in `architecture.md` points at a tree the cycle changed (mirrors deleted or shortened, 4b ranges, pins hits), so the installer's post-install `validate` (and xmm-next's update script) failed on a finished plan. After this change `validate --finished` keeps shape errors as errors and turns every finding that `references=True` adds (in the manifest and in section 4b), and the reach errors, into warnings prefixed `finished plan: `. A 4b row's shape (its Source) still fails. The installer uses it.

## 2. Scope

### Included
- `verification.py`: `PATH_ONLY_PHASES`; `_suspects` attributes by criterion only outside them.
- `agentic.py`: `finished_warnings(dirty)`, `validate [--finished]`, the usage text.
- `installer.py`: post-install `validate --finished`.
- how-it-works, `NOTES["2.31.0"]`, `plugin.json` 2.31.0, the budget.

### Excluded (non-goals)
- Changing xmm-next's update script (another repo): the note says to pass `--finished`.
- Recording that a plan is finished in the plan itself: the caller knows.
- A failing test of the acceptance zone that is the harness's own fault (#277's self-test): stays open.
- Lint lines without a failure word reaching `at_suspects` (pre-existing in `zone_lines`).

## 3. Stack
Python 3.9+, standard library only, `unittest`. See section 7 for the style.

## 4. Repository structure
```
.claude/bin/verification.py     WP-01  PATH_ONLY_PHASES
.claude/bin/agentic.py          WP-01  finished_warnings; validate [--finished]
.claude/bin/installer.py        WP-01  validate --finished after install; validate_line counts its warnings
.claude/bin/upgrade_notes.py    WP-01  NOTES["2.31.0"]
.claude-plugin/plugin.json      WP-01  2.31.0
.claude/flow-budget.json        WP-01  code_lines from test_lean; 0087 in the why
docs/how-it-works.md            WP-01  attribution and finished plans
.claude/bin/test_cycle_zx.py    AT     issue 277
.claude/bin/test_cycle_zy.py    AT     issue 276
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| Attribution of a failing line | `.claude/bin/verification.py:474-493` | Paths first (`FINDING_PATH_RE`, `owns`), then `AC-NNN` through each package's `acs` | read |
| Suspects per phase | `.claude/bin/verification.py:756-776` | `_suspects` calls `attribute` and `own_lines` per failing phase | read |
| 4b provenance | `.claude/bin/manifest_check.py:721-738` | `provenance_problems(text, references, dirty)` -> (errors, warnings) | read |
| validate | `.claude/bin/agentic.py:234-271` | `require_valid`, `moved_mirror_warnings`, `plan_provenance`, `reach_findings` | read |
| Installer's check | `.claude/bin/installer.py:248-291` | `install_report` runs `agentic.py validate` in the target and reports its output | read |

## 6. Contracts between modules

```python
# .claude/bin/verification.py
PATH_ONLY_PHASES = ("quality", "lint", "security")
# _suspects: attribute(manifest, scan, by_criteria=phase not in PATH_ONLY_PHASES); attribute itself is unchanged
# .claude/bin/agentic.py
def finished_warnings(dirty):  # -> (manifest, warnings). Shape errors exit 1 (require_valid, plan_provenance with
#   references=False); what validate(references=True) and provenance_problems(references=True) add is "finished plan: <it>"
# validate [--finished]; any other argument: exit 1, "Usage: validate [--finished]"
# With --finished, cmd_validate turns reach_findings' errors into "finished plan: <error>" warnings. The warnings
# plain validate already prints without references (moved mirrors, 4b's Source column) stay unprefixed.
```

## 7. Conventions
The flow's own style wins over `.claude/rules/agentic/python.md`: no type annotations, standard library only, lines up to 120, functions up to 60 and files up to 800 lines (`.claude/quality-baseline.json`).

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · A lint or security finding in an acceptance file is the zone's
  - Scenario: a plan whose WP-03 answers for AC-003.
  - Action: `_suspects` with a security line and a lint line in `acceptance/vehicle_ac003_test.go`.
  - Expected: no package; for the security line the acceptance zone's suspects hold that file. A `tests` failure `test_ac_003_saves`, an `acceptance` line `vehicle_ac003_test.go:30:` and a `types` error in `acceptance/ac003.spec.ts` still give WP-03.
  - Must not: send WP-03 to a fix cycle for a lint or security finding in the zone's file; stop attributing test, build or type failures by criterion.
  - Check: `test_cycle_zx.py`. Fails before the change.
  - WP: WP-01

- AC-002 · Non-test phases go by path only
  - Scenario: WP-01 answers for AC-001; WP-03 owns `src/c.py`.
  - Action: `_suspects` with one failing `lint` line and one `security` line.
  - Expected: a lint line in `src/c.py` that mentions `test_ac_001` gives WP-03 (the path's owner), not WP-01; a security line with no file gives `{}`.
  - Must not: attribute by an `AC-NNN` in a lint, security, types or build line.
  - Check: `test_cycle_zx.py`.
  - WP: WP-01

- AC-003 · A finished plan's references only warn
  - Scenario: a mirror at a deleted file, a mirror range past a shortened file, a 4b `read` row at a deleted file, or an undeclared wave reach in a plan of 2.29.0.
  - Action: `agentic.py validate`, then `agentic.py validate --finished`.
  - Expected: the first exits 1; the second exits 0, prints `Manifest valid.` and a `warning: finished plan: ` line naming the file.
  - Must not: hide the finding.
  - Check: `test_cycle_zy.py`. Fails before the change.
  - WP: WP-01

- AC-004 · Shape still fails
  - Expected: overlapping zones, or a 4b row whose Source is neither read nor inferred, exit 1 with `--finished`; `validate --done` exits non-zero with `validate [--finished]`.
  - Must not: let `--finished` pass a malformed plan.
  - Check: `test_cycle_zy.py`.
  - WP: WP-01

- AC-005 · The installer validates as finished
  - Scenario: a target whose `architecture.md` has a mirror at a deleted file.
  - Action: install into it.
  - Expected: the install report says `validate: OK (1 finished-plan warning: WP-01: mirror points to a file that does not exist: src/gone.py)`.
  - Must not: report a finished plan as a failed validate, or hide its findings behind a bare `validate: OK`.
  - Check: `test_cycle_zy.py`.
  - WP: WP-01

### Work packages

#### WP-01 · Attribution and finished plans
- Wave: 1. Files: section 4. ACs: AC-001 .. AC-005.
- Patterns to mirror: `.claude/bin/verification.py:474-493`, `.claude/bin/agentic.py:234-271`.
- Gotchas: `verification.py` is close to the 800-line file limit (section 7).
- Validation: `python3 -m unittest discover -s .claude/bin -p "test_cycle_z[xy].py"`; the full verify.

```json wp-manifest
{
  "maintainer": true,
  "flow_version": "2.31.0",
  "stack": ["python"],
  "allow_bash": ["Bash(python3 -m unittest:*)"],
  "acceptance": {"files": [".claude/bin/test_cycle_zx.py", ".claude/bin/test_cycle_zy.py"], "command": "python3 -m unittest discover -s .claude/bin -p \"test_cycle_z[xy].py\""},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": ["docs/assets/"], "codemap": null},
  "pins": {"literals": ["Usage: validate"], "untouched": [{"file": "acceptance/test_docs.py", "reason": "it checks only that README links docs/how-it-works.md, which stays"}, {"file": "bench/acceptance/test_acceptance_bench.py", "reason": "it reads the version from plugin.json, whatever it is"}, {"file": "bench/test_bench.py", "reason": "it writes its own plugin.json in a temp dir"}]},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [],
     "files": [".claude/bin/verification.py", ".claude/bin/agentic.py", ".claude/bin/installer.py", ".claude/bin/upgrade_notes.py", ".claude-plugin/plugin.json", ".claude/flow-budget.json", "docs/how-it-works.md"],
     "acs": ["AC-001", "AC-002", "AC-003", "AC-004", "AC-005"], "mirror": [".claude/bin/verification.py:474-493", ".claude/bin/agentic.py:234-271"]}
  ]
}
```

## 10. Decisions

| Decision | Discarded | Why |
|---|---|---|
| Lint and security go by path only (user's choice after the final review) | Blank criterion numbers read in zone paths in every phase (the first version) | Incomplete for Go and JUnit output and regressive for the 0076 retry and type errors; the gosec case needs only the path |
| Build and types keep the criterion | Path only there too | A type error in an acceptance file over a symbol a package did not export belongs to that package |
| `--finished` flag, the installer passes it (user's choice) | Detect a finished plan from the run history | The caller knows; history can be missing after a fresh clone |
| Findings added by `references=True` become warnings | A list of rules to relax | Future reference rules are covered without a new list |

## 11. Risks and open questions
- #277's racy harness self-test still blames the package whose criterion the file's name carries.
- A real defect in a mirror of a plan not yet run is hidden only if the caller passes `--finished`; `/architect` and the engines never do.
- Rollback: install 2.30.0.

# Architecture: the flow's own suite checks each release once, and calls quality once (issue 224; agentic-flow 2.27.2)
Type: refactor · Size: standard

## 1. Goal

The flow's own test suite repeats the same release boilerplate in every per-cycle file (#224). Measured on this branch (2.27.1):
- 39 files in `.claude/bin` have a release test; 37 carry generic lines, plus the v222 pin (`test_lean_hook.py` and `test_upgrade.py` have none).
- 34 of them run `agentic.py quality` on the repository (`cwd=ROOT`), although `test_definitions.test_quality_is_green` already does.
- 32 read `test_acceptance_v222.py` to check that no stale version is pinned.
- `test_acceptance_v222.py:229` pins the current version, so every release edits that file.

After this change:
- One new file, `.claude/bin/test_releases.py`, holds the generic checks once:
  - the 2.x tail of `upgrade.NOTES` (from the newest key to the end) is strictly descending, and from 2.13.0 upward each key is directly above its predecessor: a patch `X.Y.Z` with `Z > 0` above `X.Y.(Z-1)`, a `X.Y.0` above some `X.(Y-1).N`. This keeps what the `keys[keys.index(...) + 1]` lines checked, a dropped note included;
  - `docs/how-it-works.md` holds no `upgrade.NOTES` key from 2.12.0 upward (it legitimately names `1.1.4`, an old baseline format); this replaces each release test's `assertNotIn("<its version>", works)` for every version at once;
  - no `plugin[` line of a test pins a version older than the current one.
- In each release test, the generic lines go and the release's own checks stay: the issues its note names, and the doc text it asserts.
- `test_acceptance_v222.py` compares the version with the newest note, so no release edits it again.
- Only `test_definitions` runs `quality` on the repository.

Behaviour does not change, and the existing suite is the acceptance.

## 2. Scope

### Included
- `.claude/bin/test_releases.py` (new).
- The release tests of the files listed in section 4, with the generic lines removed.
- `test_acceptance_v222.py`: its version pin follows the newest note.
- Docs and release 2.27.2.

### Excluded (non-goals)
- Moving each `test_cycle_*.py` into its module's test file (the user's choice).
- `quality` calls on temporary repos (`test_quality_limits.py`, `test_quality.py`), which test quality itself.
- `acceptance/` and `qa/` at the repository root.
- Any production code.

## 3. Stack
Python 3.9+ (standard library only).

## 4. Repository structure
```
.claude/bin/test_releases.py             AT     the generic release checks (new)
.claude/bin/test_acceptance_v222.py      WP-01  the version pin follows the newest note
.claude/bin/test_cycle_b.py .. test_cycle_m.py (12 files)            WP-02  generic lines removed
.claude/bin/test_cycle_n.py, test_cycle_p.py .. test_cycle_za.py (13 files)   WP-03  generic lines removed
.claude/bin/test_failure_evidence.py, test_faster_runs.py, test_fix_cycle4.py, test_fix_routing.py,
  test_outside_zone.py, test_owner_split_v2.py, test_pinned_conflict.py, test_qa_baseline.py,
  test_quality_limits.py, test_release_claims.py, test_short_outputs.py, test_upgrade.py, test_worktree_hook.py
                                         WP-04  generic lines removed
docs/how-it-works.md                     WP-05  the release checks, one sentence
.claude-plugin/plugin.json               WP-05  2.27.2
.claude/bin/upgrade.py                   WP-05  NOTES["2.27.2"]
.claude/flow-budget.json                 WP-05
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| A typical release test: version `>=`, key order, issues in the note, doc text, no version in the docs, the stale v222 pin, `quality` | `.claude/bin/test_cycle_b.py:213-230`, `.claude/bin/test_fix_cycle4.py:199-216` | Remove the version `>=` (and the `plugin =` read when nothing else uses it), the `keys[keys.index(...) + 1]` line, the `assertNotIn("<version>", works)` line, the `stale`/`old` lines and the `quality` call; keep the rest | read |
| The one repository-wide quality check | `.claude/bin/test_definitions.py:490-493` | Stays the only `quality` on ROOT | read |
| The version equals the newest note | `.claude/bin/test_definitions.py:442-447` | Unchanged; `test_releases` does not repeat it | read |
| The v222 pin | `.claude/bin/test_acceptance_v222.py:225-231` | `assertEqual(plugin["version"], <the newest note>)` | read |
| The notes: 1.1.0 .. 2.11.0 ascending, then the newest down to 2.12.0 and 2.2.0 .. 2.0.0 | `.claude/bin/upgrade.py:147-160`, `.claude/bin/upgrade.py:555-600` | The tail from the newest key to the end is strictly descending | read |
| Release tests carry `@FLOW_REPO_ONLY` | `.claude/bin/test_cycle_za.py:111-112` | `test_releases.py` too | read |

## 5. Data model
None.

## 6. Contracts between modules
None cross a package boundary. `test_releases.py` reads `upgrade.NOTES`, `docs/how-it-works.md` and the `test_*.py` files of `.claude/bin`.

## 7. Conventions
- A release test left with no assertion of its own is removed whole, with its class if the class is left empty, and with imports no longer used.
- Never weaken a remaining assertion.
- Lines of at most 120 characters.
- Archived by the maintainer (this session), after implementation and before the PR, as `docs/architecture/0067-release-checks-once.md`, with its line in `docs/architecture/README.md`.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · The suite is green before and after, with the generic checks in one place
  - Expected:
    - `python3 -m unittest discover -s .claude/bin -p "test_*.py"` passes;
    - `test_releases.py` exposes its checks as functions that return a list of problem strings (empty when fine): `notes_out_of_order(keys) -> list[str]`, `pinned_versions(doc_text, keys) -> list[str]`, `stale_pins(texts_by_file, current) -> list[str]`, where `current` is the newest `upgrade.NOTES` key by version tuple (as `test_definitions.py:445`);
    - its own tests run them on crafted inputs: a tail out of order, a dropped note (2.24.5 missing between 2.24.6 and 2.24.4), docs holding `2.27.2` or `2.24.4`, and a `plugin[` line pinning a version older than `current` each give a non-empty result; the real repository gives empty results;
    - crafted versions in `test_releases.py` are never written whole (`"2.24." + "4"`), and `stale_pins` on the real repository skips `test_releases.py`, so a version bump never makes it flag itself;
    - `grep -l 'agentic.py"), "quality"], cwd=ROOT' .claude/bin/test_*.py` lists nothing (the one check left in `test_definitions` uses `AGENTIC`);
    - `grep -l '"test_acceptance_v222.py").read_text' .claude/bin/test_*.py` lists only `test_releases.py`.
  - Must not: remove an assertion that names an issue or a doc text.
  - Check: the existing suite and `test_releases.py`.
  - WP: WP-01

### Work packages

#### WP-01 · The v222 pin follows the newest note

- Wave: 1.
- Files: `.claude/bin/test_acceptance_v222.py`.
- ACs: AC-001.
- Patterns to mirror: `.claude/bin/test_definitions.py:442-447`.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_acceptance_v222.py`.

#### WP-02 · Generic lines out of test_cycle_b .. test_cycle_m

- Wave: 1.
- Files: `test_cycle_b.py` to `test_cycle_m.py` (12 files, `.claude/bin/`).
- ACs: AC-001.
- Patterns to mirror: `.claude/bin/test_cycle_b.py:213-230`.
- Validation: `python3 -m unittest discover -s .claude/bin -p "test_cycle_*.py"`.

#### WP-03 · Generic lines out of test_cycle_n .. test_cycle_za

- Wave: 1.
- Files: `test_cycle_n.py`, `test_cycle_p.py` to `test_cycle_z.py`, `test_cycle_za.py` (13 files, `.claude/bin/`).
- ACs: AC-001.
- Patterns to mirror: `.claude/bin/test_cycle_b.py:213-230`.
- Validation: `python3 -m unittest discover -s .claude/bin -p "test_cycle_*.py"`.

#### WP-04 · Generic lines out of the other release tests

- Wave: 1.
- Files: the 13 files of WP-04's line in section 4.
- ACs: AC-001.
- Patterns to mirror: `.claude/bin/test_fix_cycle4.py:199-216`.
- Gotchas:
  - `test_quality_limits.py` and `test_upgrade.py` also test quality and upgrade on temporary repos; touch only their release tests. `test_upgrade.py` has nothing to remove: no edit expected. `test_failure_evidence.py`, `test_fix_routing.py`, `test_quality_limits.py` and `test_release_claims.py` have the `keys[...] + 1` line and the `assertNotIn("<version>", works)` line: remove both.
  - In `test_release_claims.py`, `class ReleaseTests` is about releasing claims: the version test is `ReleaseFileTests`.
- Validation: `python3 -m unittest discover -s .claude/bin -p "test_*.py"`.

#### WP-05 · Docs and release 2.27.2

- Wave: 2.
- Files: `docs/how-it-works.md`, `.claude-plugin/plugin.json`, `.claude/bin/upgrade.py`, `.claude/flow-budget.json`.
- ACs: AC-001.
- Patterns to mirror: `.claude/bin/upgrade.py:150-160`.
- Edits:
  - `NOTES["2.27.2"]`: one entry naming #224 and design 0067: the flow's own suite checks the release generics once (`test_releases.py`) and runs `quality` once.
  - `how-it-works.md`: one sentence where the repository's own tests are described, naming `test_releases.py`.
  - `.claude/flow-budget.json`: `code_lines` measured after the other packages (`test_lean.py` counts `upgrade.py`), with a `why` naming 2.27.2.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_lean.py`.

```json wp-manifest
{
  "maintainer": true,
  "stack": ["python"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(python3 .claude/bin/agentic.py quality)"],
  "acceptance": {"files": [".claude/bin/test_releases.py"], "command": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": ["docs/assets/"], "codemap": null},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [], "files": [".claude/bin/test_acceptance_v222.py"],
     "acs": ["AC-001"], "mirror": [".claude/bin/test_definitions.py:442-447"]},
    {"id": "WP-02", "wave": 1, "depends_on": [], "files": [".claude/bin/test_cycle_b.py", ".claude/bin/test_cycle_c.py", ".claude/bin/test_cycle_d.py", ".claude/bin/test_cycle_e.py", ".claude/bin/test_cycle_f.py", ".claude/bin/test_cycle_g.py", ".claude/bin/test_cycle_h.py", ".claude/bin/test_cycle_i.py", ".claude/bin/test_cycle_j.py", ".claude/bin/test_cycle_k.py", ".claude/bin/test_cycle_l.py", ".claude/bin/test_cycle_m.py"],
     "acs": ["AC-001"], "mirror": [".claude/bin/test_cycle_b.py:213-230"]},
    {"id": "WP-03", "wave": 1, "depends_on": [], "files": [".claude/bin/test_cycle_n.py", ".claude/bin/test_cycle_p.py", ".claude/bin/test_cycle_q.py", ".claude/bin/test_cycle_r.py", ".claude/bin/test_cycle_s.py", ".claude/bin/test_cycle_t.py", ".claude/bin/test_cycle_u.py", ".claude/bin/test_cycle_v.py", ".claude/bin/test_cycle_w.py", ".claude/bin/test_cycle_x.py", ".claude/bin/test_cycle_y.py", ".claude/bin/test_cycle_z.py", ".claude/bin/test_cycle_za.py"],
     "acs": ["AC-001"], "mirror": [".claude/bin/test_cycle_b.py:213-230"]},
    {"id": "WP-04", "wave": 1, "depends_on": [], "files": [".claude/bin/test_failure_evidence.py", ".claude/bin/test_faster_runs.py", ".claude/bin/test_fix_cycle4.py", ".claude/bin/test_fix_routing.py", ".claude/bin/test_outside_zone.py", ".claude/bin/test_owner_split_v2.py", ".claude/bin/test_pinned_conflict.py", ".claude/bin/test_qa_baseline.py", ".claude/bin/test_quality_limits.py", ".claude/bin/test_release_claims.py", ".claude/bin/test_short_outputs.py", ".claude/bin/test_upgrade.py", ".claude/bin/test_worktree_hook.py"],
     "acs": ["AC-001"], "mirror": [".claude/bin/test_fix_cycle4.py:199-216"]},
    {"id": "WP-05", "wave": 2, "depends_on": ["WP-01"], "files": ["docs/how-it-works.md", ".claude-plugin/plugin.json", ".claude/bin/upgrade.py", ".claude/flow-budget.json"],
     "acs": ["AC-001"], "mirror": [".claude/bin/upgrade.py:150-160"]}
  ]
}
```

## 9. Test strategy
- Refactor: the existing suite is green before and after.
- `test_releases.py` tests its own check functions on crafted inputs (AC-001).
- The full suite's time is measured before and after (`time python3 -m unittest discover -s .claude/bin -p "test_*.py"`).
- The plan is executed by hand.

## 10. Decisions

| Decision | Discarded | Why |
|---|---|---|
| Keep the per-cycle files; remove only the generic lines (user's choice) | Move each cycle's tests into its module's test file | A much larger diff, and the archived designs name the cycle files as their checks |
| Keep each release's issue and doc assertions | One check that every note names some issue | 16 older notes name no issue number; the per-release assertions are the precise ones |
| The v222 pin follows the newest note | Keep a pinned version | Every release edited that file only to move the pin |
| Version 2.27.2 | No release | The repository releases on every merge to main |

## 11. Risks and open questions
- A removed generic line could have been the only check of something. `test_releases.py` covers the order, the docs pin and stale pins, and `test_definitions` covers the version and quality.
- The time saved is not measured yet; it will be measured before and after.
- Rollback: revert the merge.

## Annex A · Conflict scan

| Pair | Shared contract | Conflict |
|---|---|---|
| WP-01 .. WP-04 | None: each owns disjoint test files | None |
| Each package's tests · its code | The remaining assertions of each release test | Kept unchanged |

# Architecture: the plan names the package that builds what acceptance reads, and STALE BUILD holds only that package and later waves (issue 252; lot 257; agentic-flow 2.28.0)
Type: fix · Size: standard

## 1. Goal

`acceptance.build` (design 0065) makes the stop gate refuse a finished package with `STALE BUILD` when the build output acceptance reads is older than its sources. It holds every package, in every wave, and tells each one to run the build. In xmm-next run `wf_7f5a6720-940` (2.27.3), the plan built the SPA only in wave 3 (WP-04). Every wave-1 package was refused with `STALE BUILD` and told to run a build the plan forbade it, and WP-01 and WP-05 ended `BLOCKER`.

After this change:
- `acceptance.build.by` (optional) names the package that builds the output.
- When the build is stale, the stop gate lets through, without running acceptance, a package in a wave before the builder's, and any other package of the builder's wave. It holds, as today, the builder and every package of a later wave.
- The `STALE BUILD` line names the builder and its wave.
- `validate` rejects a `by` that is not a package of the manifest, and warns when `build` has no `by`. Without `by`, behaviour is unchanged.

Reproduction: a manifest with `acceptance.build` and packages in waves 1 and 2, the output older than its sources. WP-01 (wave 1) reports `DONE`, and the hook refuses it with `STALE BUILD`, although only WP-03 (wave 2) builds.

## 2. Scope

### Included
- `stage.stale_build` (the text) and `stage.gate_check` (who is held).
- `manifest_check`: the `by` error and the missing-`by` warning.
- Docs: `architect.md` (the `acceptance.build` bullet), `docs/how-it-works.md` (the stop gate paragraph), a line in `NOTES["2.28.0"]`.

### Excluded (non-goals)
- `agentic.py acceptance` keeps refusing to run on a stale build for everyone (exit 3). Only its text changes: it names the builder.
- The flow never builds; the verification phases are unchanged.
- Several builders, or one per output: one `by`.

## 3. Stack
Python 3.9+, standard library only. No annotations (the hook's path).

## 4. Repository structure
```
.claude/bin/stage.py              WP-01  stale_build names the builder; build_waits; gate_check lets earlier waves through
.claude/bin/manifest_check.py     WP-02  build_errors(at, table) checks by; build_by_warnings
.claude/commands/architect.md     WP-03  the acceptance.build bullet gains by
docs/how-it-works.md              WP-03  the stop gate paragraph
.claude/bin/upgrade.py            WP-03  a line in NOTES["2.28.0"]
.claude/flow-budget.json          WP-03
.claude/bin/test_cycle_zh.py      AT
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| The stale check and its text | `.claude/bin/stage.py:359-375` | `how` is the clause after `; `; keep the start `STALE BUILD: <src> is newer than the newest build output (<out>)` and `STALE BUILD: no build output in` | read |
| The agent command that prints it and exits 3 | `.claude/bin/stage.py:377-385` | Unchanged | read |
| The stop gate | `.claude/bin/stage.py:545-575` | The stale hold sits after `unchanged_since_stage`; a package let through returns `None` before `acceptance_argv` | read |
| The refusal around the line | `.claude/bin/guardrail.py:345-352` | Unchanged: it keys on `failing[0].startswith("STALE BUILD")` | read |
| Packages by id | `.claude/bin/core.py:251-252` | `wps(manifest)`, already imported in stage.py (`.claude/bin/stage.py:15-22`) | read |
| The build validation | `.claude/bin/manifest_check.py:273-282`, `.claude/bin/manifest_check.py:291-302` | `build_errors(at)` is called in `package_errors(manifest, table, …)`, where `table` is `{id: wp}` | read |
| Warnings chain | `.claude/bin/manifest_check.py:110-160` | `complexity_warnings` returns `warnings + type_check_warnings(manifest)`; add `+ build_by_warnings(manifest)`. The file is 787 lines (limit 800): stay compact | read |
| Tests that pin today's behaviour | `.claude/bin/test_cycle_z.py:1-135` | Must stay green: the `STALE` prefix, exit 3, the gate refusing WP-01 with no `by`, the validate error counted once, a build without `by` validating with exit 0 | read |
| Test fixtures | `.claude/bin/test_agentic.py:34-42`, `.claude/bin/test_faster_runs.py:28-29` | `MANIFEST`: WP-01 and WP-02 in wave 1, WP-03 in wave 2; `SCOPED`, `ACCEPTANCE` | read |
| Docs | `.claude/commands/architect.md:219`, `docs/how-it-works.md:417` | One clause each | read |
| Release notes | `.claude/bin/upgrade.py:156-164` | One more line in `NOTES["2.28.0"]` | read |

## 5. Data model

```
"acceptance": {"build": {"outputs": ["next/bin/"], "sources": ["web/src/"], "by": "WP-04"}}
```
`by`: optional, a work package id of the same manifest.

## 6. Contracts between modules

```python
# .claude/bin/stage.py
def stale_build(manifest):  # -> str or None
    """As today, but when build.by names a package of the manifest, the clause after '; ' is
    f"{by} builds it in wave {wave}: packages before that wave need not run acceptance; after it, run the build "
    f"({command}) before acceptance."  (so an earlier-wave agent is not told to run a build its plan forbids)
    Without by (or a by that names no package), the clause is today's: f"run the build ({command}) before acceptance."""

def build_waits(manifest, owner_id):  # -> bool
    """True when acceptance.build is a dict whose by names a package of the manifest, owner_id is another package of
    the manifest, and both have int (not bool) waves with owner's wave <= the builder's. False otherwise (no by, AT, QA…)."""

# gate_check: `if stale and build_waits(manifest, owner_id): return None` before the stale refusal; no denial counted,
# acceptance not run.

# .claude/bin/manifest_check.py
def build_errors(at, table):  # -> list of str
    """Today's shape error, plus, when build is a dict with "by" and by is not a key of table, exactly:
    "acceptance: 'build.by' must name a work package of this manifest." """

def build_by_warnings(manifest):  # -> list of str
    """When acceptance.build is a dict without "by", exactly one warning:
    "acceptance.build has no 'by': name the package that builds the output, so STALE BUILD does not hold the packages "
    "of earlier waves." Else []."""
```

## 7. Conventions
- Mirror the modules' style; lines ≤120, functions ≤60, files ≤800.
- Tests named `test_ac_00N_<behaviour>`.
- Release on `release/2.28`; archived by the maintainer as `docs/architecture/0074-build-by.md`.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · Before the builder's wave, a stale build does not hold a package
  - Scenario: `BuildCase` of `test_cycle_z.py` with `build` plus `"by": "WP-03"` (wave 2); the output older than its source.
  - Action: WP-01 (wave 1) reports `DONE` through the hook.
  - Expected: exit 0, no `STALE BUILD` in stderr, no denial in `gate.json` for WP-01, and the acceptance command did not run (`calls("acc")` unchanged).
  - Must not: hold WP-01 because a later wave builds.
  - Check: `test_cycle_zh.py`. Fails before the change.
  - WP: WP-01

- AC-002 · The builder and later waves are held, and the line names the builder
  - Scenario: as AC-001.
  - Expected:
    - WP-03 (the builder) reports `DONE` → exit 2, stderr holds `STALE BUILD: src/a.py is newer than the newest build output (out/app.js); WP-03 builds it in wave 2`.
    - With `"by": "WP-01"`: WP-02 (same wave, not the builder) → exit 0 without `STALE BUILD`; WP-03 (later) → exit 2 with `WP-01 builds it in wave 1`.
    - `agentic.py acceptance` → exit 3 with the same line.
  - Must not: change behaviour or text without `by` (`test_cycle_z.py` stays green).
  - Check: `test_cycle_zh.py`.
  - WP: WP-01

- AC-003 · validate checks `by`
  - Expected: `by: "WP-09"` → not valid, the `build.by` error once; `by: "WP-03"` → valid, no `has no 'by'` warning; no `by` → valid, the `has no 'by'` warning once.
  - Must not: reject a build without `by`.
  - Check: `test_cycle_zh.py`.
  - WP: WP-02

- AC-004 · Docs and note
  - Expected: `architect.md`'s `acceptance.build` bullet holds `"by"`; `docs/how-it-works.md` holds `acceptance.build.by`; `NOTES["2.28.0"]` names 252 and keeps 242, 255 and 256.
  - Must not: drop 242, 255 or 256, or the `STALE BUILD` and `AT=1` texts older tests read.
  - Check: `test_cycle_zh.py`, skipped outside the flow's repo.
  - WP: WP-03

### Work packages

#### WP-01 · Who a stale build holds

- Wave: 1. Files: `.claude/bin/stage.py`. ACs: AC-001, AC-002.
- Contracts: `stale_build`, `build_waits`, the `gate_check` change (section 6).
- Patterns to mirror: `.claude/bin/stage.py:359-375`, `.claude/bin/stage.py:545-575`.
- Gotchas:
  - `build["by"]` may be absent, not a string, or name no package: then today's text and `build_waits` False.
  - A wave may be missing or not an int in a bad manifest: `build_waits` False (fail to today's behaviour).
  - The let-through goes before the stale denial and counts no denial.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_cycle_zh.py -k ac_00[12]`; `python3 -m unittest discover -s .claude/bin -p test_cycle_z.py`.

#### WP-02 · validate

- Wave: 1. Files: `.claude/bin/manifest_check.py`. ACs: AC-003.
- Contracts: `build_errors(at, table)`, `build_by_warnings` (section 6); the call in `package_errors` passes `table`; `complexity_warnings` appends `build_by_warnings(manifest)`.
- Patterns to mirror: `.claude/bin/manifest_check.py:273-282`, `.claude/bin/manifest_check.py:146-160`.
- Gotchas: the file is at 787 of 800 lines (keep docstrings to one line if needed); the shape error still comes once (a bad shape returns before the `by` check); a `by` that is not a string gives the `build.by` error, never an exception; `build_by_warnings` copes with no `acceptance` or a non-dict one (`test_manifest_check.py:82-84`).
- Validation: `python3 -m unittest discover -s .claude/bin -p test_cycle_zh.py -k ac_003`; `python3 -m unittest discover -s .claude/bin -p test_manifest_check.py`; `python3 -m unittest discover -s .claude/bin -p test_cycle_z.py`.

#### WP-03 · Docs and note

- Wave: 2 (the budget counts WP-01's and WP-02's code). Files: `.claude/commands/architect.md`, `docs/how-it-works.md`, `.claude/bin/upgrade.py`, `.claude/flow-budget.json`. ACs: AC-004.
- Patterns to mirror: `.claude/commands/architect.md:219`, `.claude/bin/upgrade.py:156-164`.
- Gotchas: keep the texts older tests read: an `architect.md` line holding `acceptance.build`, `outputs` and `sources` (`test_cycle_z.py:159`), `STALE BUILD` in how-it-works (`:163`), and `AT=1` in the `- **Stop gate:**` paragraph (`test_failure_evidence.py:237-238`). Set `code_lines` and `prompt_bytes` to what `test_lean.py` prints after this WP's edits, appending "; 0074 (issue 252: …)" to the `why`.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_lean.py`; `python3 -m unittest discover -s .claude/bin -p test_cycle_z.py`; `python3 -m unittest discover -s .claude/bin -p test_failure_evidence.py`; `python3 -m unittest discover -s .claude/bin -p test_cycle_zh.py -k ac_004`.

```json wp-manifest
{
  "maintainer": true,
  "stack": ["python"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(python3 .claude/bin/agentic.py quality)"],
  "acceptance": {"files": [".claude/bin/test_cycle_zh.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_zh.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": ["docs/assets/"], "codemap": null},
  "pins": {"untouched": [{"file": "acceptance/test_docs.py", "reason": "it checks only that README links docs/how-it-works.md, which stays"}]},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [], "files": [".claude/bin/stage.py"],
     "acs": ["AC-001", "AC-002"], "mirror": [".claude/bin/stage.py:359-375", ".claude/bin/stage.py:545-575"]},
    {"id": "WP-02", "wave": 1, "depends_on": [], "files": [".claude/bin/manifest_check.py"],
     "acs": ["AC-003"], "mirror": [".claude/bin/manifest_check.py:273-282", ".claude/bin/manifest_check.py:146-160"]},
    {"id": "WP-03", "wave": 2, "depends_on": ["WP-01", "WP-02"],
     "files": [".claude/commands/architect.md", "docs/how-it-works.md", ".claude/bin/upgrade.py", ".claude/flow-budget.json"],
     "acs": ["AC-004"], "mirror": [".claude/commands/architect.md:219", ".claude/bin/upgrade.py:156-164"]}
  ]
}
```

## 9. Test strategy
- `test_cycle_zh.py` written first, reusing `BuildCase` from `test_cycle_z.py` with a `by`.
- The plan is executed by hand by the maintainer.

## 10. Decisions

| Decision | Discarded | Why |
|---|---|---|
| Earlier waves let through without running acceptance (user) | Run acceptance without the hold | Tests against an old build cannot judge the package and would give confusing failures; verification runs the whole suite |
| The builder's peers let through (user) | Hold the whole wave | The builder builds during that wave |
| No `by`: a warning (user) | An error | Existing plans keep validating; behaviour unchanged |
| `agentic.py acceptance` still refuses on a stale build | Run it for earlier waves | It has no package; its output would read an old build |

## 11. Risks and open questions
- A package before the builder's wave is not checked by acceptance at its stop gate; its failures surface at verification, attributed as today.
- Rollback: install 2.27.5.

## Annex A · Conflict scan

| Pair | Shared contract | Conflict |
|---|---|---|
| WP-01 · WP-02 | `acceptance.build.by` (section 5) | None: WP-01 reads it, WP-02 validates it; same wave by signature |
| WP-01 · existing tests | `test_cycle_z.py` | Kept green: without `by` nothing changes |

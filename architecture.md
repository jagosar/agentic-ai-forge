# Architecture: each package gets its own failure, every finding names its owner, and claimed paths are read as the flow reads paths (issues 157, 158, 159; agentic-flow 2.24.1)
Type: fix · Size: standard

## 1. Goal

Three bugs from the xmm-test-tool nightly, cycle 4 (Windows, Go and PowerShell). **#157:** a verification failed on `quality` in two files of two packages, and both engines gave each suspect package the same evidence with every failing line. WP-01 fixed the other package's file too, and the run stopped for writing outside its ownership. **#159:** only the confirmed review findings go through the path-by-path ownership of design 0035; advisory, refuted and waived findings keep the reviewer's `wp`, which can name a package that is not in the plan (`WP-03`). **#158:** the flow reported "the doc-updater claims changes that are not on disk" when the change was on disk; the comparison accepts a claimed path only if it equals the path `close-stage` saw or ends in `/` plus it, and a Windows path such as `C:\...\next\README.md` never does. That this was the cause of that run is not confirmed (the report's `files` was not available); the comparison is wrong for such paths either way. With the user's decision, the stop gate also holds each implementer to the quality limits of its own files, as it already does for the test-author and QA (design 0029): the long lines of #157 would then have been refused at the package's report.

## 2. Scope

### Included

- `verify`: each suspect package gets `lines`, the failing lines that name its files or criteria.
- Both engines: a verification defect's evidence is the package's own lines, plus a note naming the other suspect packages.
- Both engines: advisory, refuted and waived findings get the `wp` of the package that owns their file (`wp_from` keeps the reviewer's), or `null`.
- Both engines: the doc-updater's claimed paths are compared after the flow's path normalisation.
- The stop gate: a finished implementer report is refused, at most twice (the counter the acceptance gate already uses), when its package's files are over the quality limits.
- Release 2.24.1.

### Excluded (non-goals)

- A shell write to another package's file refused when it happens (#154 (a)); it stays a separate issue.
- Ownership by zone (`AT`, `QA`, `DOCS`) for a finding no package owns: it gets `null` (the plan the engines hold has only the packages' files).
- Splitting an advisory, refuted or waived finding into parts, as `split_by_owner` does with confirmed ones: they are records, not work.

## 3. Stack

Python 3.9+ (standard library only) and the Node.js the CI uses for `test_workflow.mjs`. No new dependency.

- Unit and acceptance: `python3 -m unittest discover -s .claude/bin -p "test_*.py"`
- The workflow: `node .claude/bin/test_workflow.mjs`
- Quality limits: `python3 .claude/bin/agentic.py quality`

## 4. Repository structure

```
.claude/bin/verification.py            WP-01  verify: suspects[wp]["lines"]; zone_quality_lines for a package
.claude/bin/findings.py                WP-01  verification_evidence, owned, claims_unseen
.claude/bin/test_fix_157_159.py        WP-01  new: unit cases of the three functions and of verify's lines
.claude/bin/test_quality_limits.py     WP-01  its expected suspects gain `lines` (lines 66, 90)
.claude/bin/test_failure_evidence.py   WP-01  its expected suspects gain `lines` (line 80)
.claude/bin/pipeline.py                WP-02  the three call sites
.claude/workflows/agentic-implement.js WP-02  mirrors and the three call sites
.claude/bin/conformance.json           WP-02  three scenarios (Annex A)
.claude/bin/test_pipeline.py           WP-02  summarize: review_wps
.claude/bin/test_workflow.mjs          WP-02  summarize: reviewWps
.claude/bin/stage.py                   WP-03  zone_gate_check for a package
.claude/bin/guardrail.py               WP-03  report_gate: the package's quality refusal
.claude/bin/test_zone_gate.py          WP-03  its WP-01 case now expects a measurement (line 74)
docs/how-it-works.md                   WP-04
.claude-plugin/plugin.json             WP-04  2.24.1
.claude/bin/upgrade.py                 WP-04  NOTES["2.24.1"]
.claude/flow-budget.json               WP-04
.claude/bin/test_acceptance_v222.py    WP-04  its version pin (line 229)
.claude/bin/test_fix_cycle4.py         AT     the acceptance tests of this design
.claude/quality-baseline.json          by hand, only if a stored size must move
.claude/flow-history.json              by hand, last commit
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| `verify` builds `suspects` from each blocking phase's `_scan` through `attribute`; quality lines are attributed by path only | `.claude/bin/verification.py:471-483` | `lines` is added in the same loop, from the same `scan` | read |
| `attribute(manifest, lines, by_criteria)` normalises `\` to `/`, removes the root, and matches whole paths and whole criteria | `.claude/bin/verification.py:360-378` | A line is a package's when the same matching finds one of its attributed files or criteria in that one line | read |
| `zone_quality_lines(manifest, owner_id)` measures only a zone's files against the baseline; `[]` for any other owner | `.claude/bin/verification.py:394-404` | It also accepts a package id, measuring that package's `files` | read |
| `zone_gate_check(owner_id, status)`: statuses from `ZONE_GATE_STATUSES`, the shared denial counter, fails open on any error | `.claude/bin/stage.py:458-476` | A package uses the same function; its statuses are `GATE_STATUSES` | read |
| `report_gate` runs `gate_check` for a package and returns; the zone check only runs for AT and QA | `.claude/bin/guardrail.py:289-308` | For a package, the quality check runs when `gate_check` lets the report through | read |
| `GATE_STATUSES`, `ZONE_GATE_STATUSES` (a dict per zone) | `.claude/bin/core.py:59-60` | Unchanged: `zone_gate_check` branches on `WP_ID_RE` and uses `GATE_STATUSES` for a package | read |
| A test asserts that a package's `DONE` costs no quality measurement | `.claude/bin/test_zone_gate.py:70-78` | WP-03 changes that case: a package's report is now measured | read |
| `without_cleared` removes QA-cleared phases from `suspects[wp]["phases"]` | `.claude/bin/pipeline.py:32-41` | `lines` of a phase no longer in `phases` are left out of the evidence | read |
| `fix --all` sends advisory findings to packages by their `wp` | `.claude/bin/launch.py:391-397` | With `owned`, an advisory on a package's file goes to that package; an unowned one (`null`) goes to none | read |
| Both engines build one evidence string for every suspect | `.claude/bin/pipeline.py:193-206`, `.claude/workflows/agentic-implement.js:438-448` | Replaced by `verification_evidence` / `verificationEvidence` | read |
| `_without_root`, `_paths`, `_owner_of`, `ASCII_LOWER` in `findings.py`, and their JS mirrors `noRoot`, `pathsOf`, `ownerOf`, `lowAscii` | `.claude/bin/findings.py:119-163`, `.claude/workflows/agentic-implement.js:181-202` | The new functions reuse them; nothing new normalises paths | read |
| `split_by_owner` corrects `wp` and records `wp_from` | `.claude/bin/findings.py:166-215` | `owned` mirrors its correction without its parts | read |
| Where the engines record a review axis | `.claude/bin/pipeline.py:541-551`, `.claude/workflows/agentic-implement.js:736-750` | `refuted` and `advisory` go through `owned`; `waived` too where it is recorded | read |
| `unchanged_claims` / `unchangedClaims` and `changed_by` / `changedBy` | `.claude/bin/pipeline.py:150-160`, `.claude/workflows/agentic-implement.js:340-350` | `changed_by` stays; the comparison becomes `claims_unseen` / `claimsUnseen` with the plan's `root` | read |
| The plan both engines hold has `owners` (package → files) and `root` | `.claude/bin/launch.py:690-692` | `plan.root` and `plan.owners` in the JS; `self.plan.get(...)` in Python | read |
| Three tests compare `suspects` as whole dicts | `.claude/bin/test_quality_limits.py:60-92`, `.claude/bin/test_failure_evidence.py:75-82` | Their expected dicts gain `lines`; nothing else in them changes | inferred |
| The JS review record filters with `refuted.includes(f)`, an identity comparison | `.claude/workflows/agentic-implement.js:740-746` | `ownedBy` runs on the lists those filters produced, never before them | read |
| The conformance summary and `review_axes` | `.claude/bin/test_pipeline.py:158-201`, `.claude/bin/test_workflow.mjs:549-590` | `review_wps` / `reviewWps` is added to both and compared | read |
| `pipeline.py` has 779 lines under an 800 limit, `agentic-implement.js` 1037 under its stored 1067 | `.claude/quality-baseline.json:22-60` | Logic goes in `findings.py`; each engine only calls it | read |

What must not change: confirmed findings and their split; `verify`'s other keys; the acceptance gate; the evidence of a defect when `lines` is missing (older output, existing scenarios).

## 5. Data model

```
verify JSON:  "suspects": {"WP-01": {"phases": [...], "files": [...], "acs": [...],
                                      "lines": ["quality: FAIL file src/a.py exceeds its long_lines allowance", ...]}}
              lines: "<phase>: <line>", in phase order then line order, each once, at most SUSPECT_MAX_LINES (20)
finding (advisory, refuted, waived):  "wp": "<owning package>" | null, "wp_from": "<reviewer's wp>" (only when changed)
```

## 6. Contracts between modules

### C1 · `verify`'s `suspects[wp]["lines"]` (WP-01)

For each blocking phase, the lines of its `scan` (the same list `attribute` reads), each once, that name, on that line alone, one of the files or criteria `attribute` found for that package, prefixed with the phase name and `": "`. Matching is `attribute`'s: run `attribute(manifest, [line], by_criteria)` on the line and keep it when the package is in the result. At most `SUSPECT_MAX_LINES = 20` per package.

### C2 · `findings.verification_evidence(verification, wp, plan_wps)` → str (WP-01; mirrored as `verificationEvidence`)

- `verification` is `verify`'s JSON; `wp` a suspect package; `plan_wps` the packages of the plan (`self.plan["wave_of"]` keys; `plan.wave_of` in JS).
- When `verification["suspects"][wp]["lines"]` is a non-empty list: those of its lines whose `<phase>: ` prefix names a phase still in `suspects[wp]["phases"]` (QA may have cleared some), joined with `\n`; when none is left, the fallback below; then, when other suspects are packages of the plan, a line `Other failing lines belong to <WP-02, WP-03>: leave their files alone.` (sorted, comma-separated). The own lines are cut so that the whole stays within 1500 characters with the note kept whole.
- Otherwise today's evidence, unchanged: for each blocking phase (`status` `regression` or `fails`), `<name>: ` and its failing lines (`new_failures`, else `failing_lines`, else `tail`) joined with `\n`; all phases joined with `\n`; cut to 1500.

### C3 · `findings.owned(findings, owners, root)` → list (WP-01; mirrored as `ownedBy`)

When `owners` is empty or not a dict, the input is returned unchanged (a plan without owners keeps today's behaviour, as in the default conformance plan). Otherwise, for each dict: the paths of `file` (`_paths`); the first path a package owns (`_owner_of`) gives the new `wp`; with no owned path, the reviewer's `wp` when it is a key of `owners`, else `None`. When the new `wp` differs from the reviewer's, a copy with `wp` and `wp_from` (the reviewer's); otherwise the same object. Non-dicts are kept as they are. Never splits.

### C4 · `findings.claims_unseen(claimed, seen, root)` → list (WP-01; mirrored as `claimsUnseen`)

`claimed` the report's `files`, `seen` the paths `changed_by` returned. A claim is seen when, after `_without_root(claim, root)`, a leading `./` removed and `ASCII_LOWER` applied, it equals a seen path (ASCII-lowered) or ends with `/` plus it. Returns the claims not seen, as written. Non-string claims are dropped.

### C5 · The engines (WP-02)

- `verification_defects`: each defect's `evidence` is `verification_evidence(v, wp, plan_wps)`.
- The review record: `refuted` and `advisory` of each axis, and `standards.waived`, go through `owned(items, plan owners, plan root)`.
- `unchanged_claims(report, out, ident)` returns `claims_unseen(report["files"], changed_by(out, ident), plan root)` with today's guards.
- The conformance summary gains `review_wps` (`reviewWps`): for the last review, `{"<axis>.<kind>": [wp, ...]}` for each of `confirmed`, `refuted`, `advisory` and (standards) `waived`, in order; a kind absent from the record (a scoped re-review records `addressed` and `new` instead) is left out. It is added to the compared keys of `test_pipeline.py:224-230`.

### C6 · The package's quality gate (WP-03)

- `zone_gate_check` branches on `WP_ID_RE`: a package uses `GATE_STATUSES`; AT and QA keep `ZONE_GATE_STATUSES`. `core.py` does not change.
- `zone_quality_lines(manifest, owner_id)` measures a package's `files` when `owner_id` is a package of the manifest.
- `report_gate`: for a package (`WP_ID_RE.fullmatch`), when `gate_check` returns `None`, `zone_gate_check(owner_id, status)` runs; a list refuses the report with `"{owner}: the report says {status} but files of your package are over the quality limits (denial {n} of {GATE_MAX_DENIALS}):"` and the lines, then `"Bring those files within the limits (shorter lines, smaller functions, a large file split in two) without changing what they do, and submit the report again."` The denial counter is the package's, shared with the acceptance gate.

## 7. Conventions

- Mirror the surrounding code: plain functions with a docstring that states the rule; the JS mirror carries a comment naming its Python twin.
- A gate that cannot decide lets the report through (fails open), as `zone_gate_check` does.
- CI runs Python 3.9: no `X | None` in annotations.
- Functions within 60 lines, files within their limits, lines within 120 characters.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · Each suspect package gets only its own failing lines (#157)
  - Scenario: a temporary repo (`test_agentic.Repo`, packages WP-01 `src/a.py`, WP-02 `src/b/`) whose `verify.tests` prints `FAIL file src/a.py exceeds its long_lines allowance` and `FAIL file src/b/x.py exceeds its long_lines allowance` and exits 1; no baseline.
  - Action: `agentic.py verify`.
  - Expected: `suspects["WP-01"]["lines"] == ["tests: FAIL file src/a.py exceeds its long_lines allowance"]` and WP-02's holds only its line. `verification_evidence` for WP-01 contains WP-01's line and `Other failing lines belong to WP-02`, and not `src/b/x.py`.
  - Must not: change the evidence when `lines` is absent (today's string, character for character).
  - Check: `test_fix_cycle4.py`, `test_ac_001_*`
  - WP: WP-01

- AC-002 · Both engines give each package its own evidence
  - Scenario: Annex A, scenario 1.
  - Action: both engines run it.
  - Expected: they agree on every compared key; WP-01's fix prompt contains `src/a.py` and `Other failing lines belong to WP-02` and not `src/b/x.py`; WP-02's the reverse.
  - Must not: change any existing scenario's prompts.
  - Check: `test_fix_cycle4.py`, `test_ac_002_*`
  - WP: WP-02

- AC-003 · Every finding of the review names its owner (#159)
  - Scenario: owners `{"WP-01": ["src/a.py"], "WP-04": ["web/"]}`, root `C:/repo`; findings with `wp` `WP-03` on `web/Logs.svelte`, `wp` `WP-01` on `src/a.py`, `wp` `WP-03` on `docs/x.md`, `wp` `WP-01` on `README.md`, and a string.
  - Action: `findings.owned`.
  - Expected: `wp` `WP-04` with `wp_from` `WP-03`; the second is the same object; `wp` `None` with `wp_from` `WP-03`; the fourth is the same object (`WP-01` is a package); the string is kept. A `file` `C:\repo\web\Logs.svelte` gives `WP-04` too.
  - Must not: split a finding into several.
  - Check: `test_fix_cycle4.py`, `test_ac_003_*`
  - WP: WP-01

- AC-004 · Both engines record the owner of advisory, refuted and waived findings
  - Scenario: Annex A, scenario 2.
  - Action: both engines run it.
  - Expected: they agree on `review_wps`; the advisory finding on `src/c.py` reported with `wp` `WP-09` is recorded with `WP-03`; the refuted one on an unowned file with `null`.
  - Must not: change `review_axes` of any scenario.
  - Check: `test_fix_cycle4.py`, `test_ac_004_*`
  - WP: WP-02

- AC-005 · A claimed path is read as the flow reads paths (#158)
  - Scenario: seen `["next/README.md"]`, root `C:/Repo`.
  - Action: `findings.claims_unseen` on `["C:\\Repo\\next\\README.md"]`, `["c:\\repo\\Next\\ReadMe.md"]`, `["./next/README.md"]`, `["D:\\other\\next\\READMEX.md"]`, `[5]`.
  - Expected: `[]`, `[]`, `[]`, `["D:\\other\\next\\READMEX.md"]`, `[]`.
  - Must not: count `next/README.md.bak` or `xnext/README.md` as seen.
  - Check: `test_fix_cycle4.py`, `test_ac_005_*`; the engines' path is checked by AC-006
  - WP: WP-01

- AC-006 · No false ghost in either engine
  - Scenario: Annex A, scenario 3.
  - Action: both engines run it.
  - Expected: no `documentation` pending item about claims; the engines agree.
  - Must not: hide the existing ghost scenario (`the doc-updater claims changes that are not on disk` still reports its item).
  - Check: `test_fix_cycle4.py`, `test_ac_006_*`
  - WP: WP-02

- AC-007 · The stop gate holds a package to the quality limits of its files
  - Scenario: a temporary repo with a quality baseline (`agentic.py quality --init`), an acceptance command that passes, WP-01 owning `src/a.py`; then `src/a.py` gains a line of 130 characters.
  - Action: a finished report of WP-01 through `agentic.py hook`, three times; and once with status `BLOCKED`.
  - Expected: the first two are refused (exit 2) with `files of your package are over the quality limits` and a line naming `src/a.py`; the third is let through (two denials); `BLOCKED` is never refused. A file of WP-02 over the limits does not refuse WP-01.
  - Must not: refuse a package whose files are within the limits; refuse when there is no quality baseline.
  - Check: `test_fix_cycle4.py`, `test_ac_007_*`
  - WP: WP-03

- AC-008 · Release 2.24.1
  - Scenario: the repository after the change.
  - Action: read the release files; run `agentic.py quality`.
  - Expected: plugin version at least 2.24.1; the key after `"2.24.1"` in `upgrade.NOTES` is `"2.24.0"`, and its text names issues 157, 158 and 159; `docs/how-it-works.md` names `wp_from` and `lines` for suspects and not `2.24.1`; `quality` exits 0.
  - Must not: leave `test_acceptance_v222.py`'s exact pin on the old version.
  - Check: `test_fix_cycle4.py`, `test_ac_008_*` (the flow's own repo only)
  - WP: WP-04

### Work packages

#### WP-01 · The shared functions and verify's lines

- Wave: 1.
- Files: `.claude/bin/verification.py`, `.claude/bin/findings.py`, `.claude/bin/test_fix_157_159.py`, `.claude/bin/test_quality_limits.py`, `.claude/bin/test_failure_evidence.py`.
- Implements C1 to C4 (Python), and C6's `zone_quality_lines` for a package.
- ACs: AC-001, AC-003, AC-005.
- Patterns to mirror: `.claude/bin/findings.py:166-215`; `.claude/bin/verification.py:471-483`; `.claude/bin/verification.py:394-404`.
- Gotchas: `attribute` normalises the root away; call it per line, not on the joined text, or every line matches every package. `owned` must return the same object when nothing changes, as `split_by_owner` does.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_fix_157_159.py`; `python3 -m unittest discover -s .claude/bin -p test_fix_cycle4.py -k ac_001 -k ac_003 -k ac_005`; `python3 .claude/bin/agentic.py quality`.

#### WP-02 · Both engines

- Wave: 2 (the Python engine imports and runs WP-01's functions).
- Files: `.claude/bin/pipeline.py`, `.claude/workflows/agentic-implement.js`, `.claude/bin/conformance.json`, `.claude/bin/test_pipeline.py`, `.claude/bin/test_workflow.mjs`.
- Implements C5 and the JS mirrors of C2 to C4. Consumes C2 to C4 by implementation.
- ACs: AC-002, AC-004, AC-006.
- Patterns to mirror: `.claude/workflows/agentic-implement.js:181-212` (mirrors of findings.py); `.claude/bin/pipeline.py:541-551`; `.claude/bin/test_pipeline.py:195-201`.
- Gotchas: `ownedBy` runs after the `refuted.includes(f)` filters (identity comparison). `pipeline.py` has 21 lines of room under its limit; the logic stays in `findings.py`. The JS mirrors must give byte-identical prompts.
- Validation: `node .claude/bin/test_workflow.mjs`; `python3 -m unittest discover -s .claude/bin -p test_pipeline.py`; the AC-002, AC-004 and AC-006 tests.

#### WP-03 · The package's quality gate

- Wave: 2 (it runs WP-01's `zone_quality_lines` for a package).
- Files: `.claude/bin/stage.py`, `.claude/bin/guardrail.py`, `.claude/bin/test_zone_gate.py`.
- Implements C6 (consumes `zone_quality_lines` for a package by implementation).
- ACs: AC-007.
- Patterns to mirror: `.claude/bin/stage.py:458-476`; `.claude/bin/guardrail.py:289-308`.
- Gotchas: `test_zone_gate.py`'s `("WP-01", "DONE")` case passes today only because `zone_gate_check` catches the mocked error; rewrite it to assert that a package's finished report is measured (a patched `zone_quality_lines` returning one line gives a refusal). The acceptance gate's denial and the quality gate's share one counter, so a package is refused at most twice in all; the quality check runs only when the acceptance gate let the report through.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_fix_cycle4.py -k ac_007`; `python3 -m unittest discover -s .claude/bin -p test_guardrail.py`; `python3 -m unittest discover -s .claude/bin -p test_zone_gate.py`.

#### WP-04 · Documentation and release 2.24.1

- Wave: 3.
- Files: `docs/how-it-works.md`, `.claude-plugin/plugin.json`, `.claude/bin/upgrade.py`, `.claude/flow-budget.json`, `.claude/bin/test_acceptance_v222.py`.
- ACs: AC-008.
- Patterns to mirror: `.claude/bin/upgrade.py:156-163`.
- Validation: `python3 -m unittest discover -s .claude/bin -p "test_*.py"`, all green; `node .claude/bin/test_workflow.mjs`; `python3 .claude/bin/agentic.py quality`.

```json wp-manifest
{
  "maintainer": true,
  "stack": ["python", "typescript"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(node .claude/bin/test_workflow.mjs)", "Bash(python3 .claude/bin/agentic.py quality)"],
  "acceptance": {"files": [".claude/bin/test_fix_cycle4.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_fix_cycle4.py"},
  "verify": {"build": "python3 -m unittest discover -s bench -p \"test_*.py\"", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s bench/acceptance", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": ["docs/assets/"], "codemap": null},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [], "files": [".claude/bin/verification.py", ".claude/bin/findings.py", ".claude/bin/test_fix_157_159.py", ".claude/bin/test_quality_limits.py", ".claude/bin/test_failure_evidence.py"],
     "acs": ["AC-001", "AC-003", "AC-005"], "mirror": [".claude/bin/findings.py:166-215", ".claude/bin/verification.py:471-483", ".claude/bin/verification.py:394-404"]},
    {"id": "WP-02", "wave": 2, "depends_on": ["WP-01"], "files": [".claude/bin/pipeline.py", ".claude/workflows/agentic-implement.js", ".claude/bin/conformance.json", ".claude/bin/test_pipeline.py", ".claude/bin/test_workflow.mjs"],
     "acs": ["AC-002", "AC-004", "AC-006"], "mirror": [".claude/workflows/agentic-implement.js:181-212", ".claude/bin/pipeline.py:541-551", ".claude/bin/test_pipeline.py:195-201"]},
    {"id": "WP-03", "wave": 2, "depends_on": ["WP-01"], "files": [".claude/bin/stage.py", ".claude/bin/guardrail.py", ".claude/bin/test_zone_gate.py"],
     "acs": ["AC-007"], "mirror": [".claude/bin/stage.py:458-476", ".claude/bin/guardrail.py:289-308"]},
    {"id": "WP-04", "wave": 3, "depends_on": ["WP-01", "WP-02", "WP-03"], "files": ["docs/how-it-works.md", ".claude-plugin/plugin.json", ".claude/bin/upgrade.py", ".claude/flow-budget.json", ".claude/bin/test_acceptance_v222.py"],
     "acs": ["AC-008"], "mirror": [".claude/bin/upgrade.py:156-163"]}
  ]
}
```

## 9. Test strategy

- Unit: `test_fix_157_159.py` (WP-01); the engines' mirrors are compared through conformance.
- Acceptance: `test_fix_cycle4.py`, written first; AC-001, AC-003 and AC-005 fail on `main` because of each bug.
- Executed by hand (`"maintainer": true`).

## 10. Decisions

| Decision | Discarded | Why |
|---|---|---|
| `verify` computes each package's lines; the engines only pick them | Each engine filters lines itself | One deterministic implementation; the engines stay small and equal |
| Evidence falls back to today's string without `lines` | Requiring `lines` | Existing scenarios and older output keep working |
| A note names the other packages | Their lines | The package knows the failure is shared without being shown files it must not touch |
| Unowned findings get `null` (user: "null or the zone") | The zone | The engines' plan holds packages' files only |
| `claims_unseen` folds ASCII case on every system | Only on Windows | The engines do not know the system; two claimed files that differ only in case are not a real case |
| The quality gate shares the acceptance gate's counter | A counter of its own | At most two refusals per package, as today |
| One design and one release for the three bugs (user's choice) | One per bug | The same files in both engines |

## 11. Risks and open questions

- #158's cause in the field run is not confirmed; if the warning comes back with relative paths, it is another cause.
- The quality gate compares with the baseline, so violations the baseline already stored stay allowed; a package is refused only for new ones.
- **The size budget**: `code_lines` is measured at 9281 in `flow-budget.json`; every package adds code, so `test_lean`'s budget test is red from wave 1 until WP-04 raises it. That failure is expected until then.
- **Quality room in the engines**: `agentic-implement.js` has 30 lines under its stored size and `pipeline.py` 21 under 800; if the mirrors need more, the person executing the plan raises the stored size in `.claude/quality-baseline.json` by hand (no package may), and says so in the PR.
- Rollback: install 2.24.0.

## Annex A · Conformance scenarios

Scenarios 1 and 2 add to the plan `"owners": {"WP-01": ["src/a.py"], "WP-02": ["src/b/"], "WP-03": ["src/c.py"]}` and `"root": "C:/repo"`; `wave_of` is the default plan's.

1. `verification evidence goes to each package`: the first `verify` exits 3 with `suspects` `{"WP-01": {"phases": ["quality"], "files": ["src/a.py"], "acs": [], "lines": ["quality: FAIL file src/a.py exceeds its long_lines allowance"]}, "WP-02": {"phases": ["quality"], "files": ["src/b/x.py"], "acs": [], "lines": ["quality: FAIL file src/b/x.py exceeds its long_lines allowance"]}}` and a blocking `quality` phase whose `failing_lines` hold both lines; the second entry of `verify` is `null` (the default passing output).
2. `advisory and refuted findings name their owner`: the Standards reviewer reports an advisory (`tier` `finish`) finding with `wp` `WP-09` on `src/c.py` and a reflex (`tier` `reflex`, `severity` `high`) finding with `wp` `WP-09` (not in the plan) on `tools/x.py`, which no package owns, that the verifier refutes with confidence 0.9.
3. `a claimed Windows path is the file close-stage saw`: `docs` on, `codemap` `docs/CODEMAP.md`, the plan's `root` `C:/repo`; `close-stage docs` prints `DOCS: 1 file(s) changed: next/README.md\nRESULT: OK`; the doc-updater reports `files` `["C:\\repo\\next\\README.md"]`.

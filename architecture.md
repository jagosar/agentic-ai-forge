# Architecture: the reviewers read the diff per package from files, and the result records what they read (issue 249; lot 257; agentic-flow 2.28.0)
Type: fix · Size: standard

## 1. Goal

In xmm-next cycle 38 (`wf_a88a28be-ea0`, 2.27.3), the reviewer's `git diff` output was cut 17 times (about 202 k characters) on a 124-file diff, and most of it went unread: long Bash outputs are cut for flow agents since 2.24.0 (#156). After this change:
- `open-stage review` writes one diff file per package, `.claude/state/runs/review/<WP>.diff` (its files against `HEAD`, new files included), and `.claude/state/runs/review/index.json` listing them with their line counts.
- Both reviewers read those files with the Read tool in parts, instead of `git diff`, and report the diff files they read whole in a new optional `diffs_read`.
- Both engines record `review.diffs_read` (`{"spec": [...], "standards": [...]}`) in the result, and the receipt lists, per axis, the package diffs that axis did not read, so a thin review is visible.

Hypotheses:
1. The reviewer's diff reads go through Bash and are cut by the output limit: confirmed by the report (17 cuts) and `reviewer.md:24` ("`git diff`").
2. No file holds the review diff, so the Read tool cannot page it: confirmed, only fix diffs exist (`write_fix_diffs` in stage.py).
3. Nothing records how much a reviewer read: confirmed, the review record has no such field.

Reproduction: a 124-file diff of more than 200 k characters; the reviewer runs `git diff`, its output is cut, and the result says nothing about what was read.

## 2. Scope

### Included
- `stage.open_stage` for `review`: `write_review_diffs`.
- `reviewer.md`, `standards-reviewer.md` step 2.
- The reviewer and standards-reviewer schemas (JS and `pipeline-spec.json`): optional `diffs_read`.
- Both engines' full review record: `diffs_read`. The conformance harnesses summarise it.
- `receipt.py`: the unread diffs per axis.
- Docs, a note, the budget and the JS quality allowance.

### Excluded (non-goals)
- One reviewer per package (the user chose one reviewer per axis with files).
- The scoped re-review: it already reads the fix diffs from files.
- Failing a run on a thin review: it is reported, not blocking.

## 3. Stack
Python 3.9+ (standard library, no annotations: the flow's code has none, against `.claude/rules/agentic/python.md`; the plan wins) and Node for the native workflow.

## 4. Repository structure
```
.claude/bin/stage.py                     WP-01  write_review_diffs; open_stage calls it for review
.claude/bin/receipt.py                   WP-01  risks.review_unread
.claude/agents/reviewer.md               WP-02  step 2
.claude/agents/standards-reviewer.md     WP-02  step 2
.claude/workflows/agentic-implement.js   WP-02  DIFFS_READ in both schemas; run.review.diffs_read
.claude/workflows/pipeline-spec.json     WP-02  diffs_read in both schemas
.claude/bin/pipeline.py                  WP-02  run["review"]["diffs_read"]
.claude/bin/pipeline_parts.py            WP-02  diffs_read(spec_r, std_r)
.claude/bin/test_pipeline.py             WP-02  summarize: review_diffs_read
.claude/bin/test_workflow.mjs            WP-02  summarize: review_diffs_read
.claude/bin/conformance.json             WP-02  a scenario
.claude/quality-baseline.json            maintainer  the JS allowance (lines 1390 → 1400), never owned by a package
docs/how-it-works.md                     WP-03
.claude/bin/upgrade.py                   WP-03
.claude/flow-budget.json                 WP-03
.claude/bin/test_cycle_zl.py             AT
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| Fix diffs written per package from two trees | `.claude/bin/stage.py:523-549` | `git diff --no-color --no-ext-diff <before> <after> -- <files>` | read |
| The working tree as a git tree, new files included | `.claude/bin/stage.py:77-95` | `git_tree()` → a tree hash or None | read |
| open_stage | `.claude/bin/stage.py:436-455` | Snapshot under a quiet stdout; prints `{"stage", "owners"}` | read |
| Reviewer step 2 | `.claude/agents/reviewer.md:24`, `.claude/agents/standards-reviewer.md:21` | Today: "Review the integrated diff (`git diff`, `git status`)…" | read |
| The schemas | `.claude/workflows/agentic-implement.js:68-80`, `.claude/workflows/pipeline-spec.json:295-300`, `.claude/workflows/pipeline-spec.json:423-428` | `.claude/bin/test_workflow.mjs:689-701` checks the JS schemas equal the spec's | read |
| The full review record | `.claude/workflows/agentic-implement.js:1040-1050`, `.claude/bin/pipeline.py:538-545` | `opened`, `callers` keys at the end; add `diffs_read` there | read |
| Harness summaries | `.claude/bin/test_pipeline.py:160-200`, `.claude/bin/test_workflow.mjs:683-690` | Keys compared across engines in `.claude/bin/test_pipeline.py:246` | read |
| Receipt | `.claude/bin/receipt.py:60-82` | `risks` dict; never raises on missing keys | read |
| JS allowance | `.claude/quality-baseline.json:54-57` | `lines` 1390 (+30 growth = 1420; the file is at 1420) | read |
| Release notes | `.claude/bin/upgrade.py:156-166` | 800 lines: shorten a note to make room | read |

## 5. Data model

```
.claude/state/runs/review/index.json: [{"wp": "WP-01", "path": ".claude/state/runs/review/WP-01.diff", "lines": 412}, ...]
reviewer report: + "diffs_read": [".claude/state/runs/review/WP-01.diff", ...]   (optional)
result.review: + "diffs_read": {"spec": [...], "standards": [...]}
receipt.risks: + "review_unread": {"spec": [paths not read], "standards": [...]}   (only axes with some)
```

## 6. Contracts between modules

```python
# .claude/bin/stage.py
REVIEW_DIFFS = STATE / "runs" / "review"
def write_review_diffs(manifest):  # -> list of index entries
    """Empties REVIEW_DIFFS, then for each package whose files differ from HEAD (git_tree() of the working state),
    writes <WP>.diff and index.json (section 5). No git, or git failing → an empty index, never an exception."""
# open_stage(manifest, "review") calls it inside its quiet block.

# .claude/bin/pipeline_parts.py (and in JS)
def diffs_read(spec_r, std_r):  # -> {"spec": list, "standards": list}: each report's diffs_read, [] when not a list

# .claude/bin/receipt.py
# risks["review_unread"]: for each axis, index paths not in result.review.diffs_read[axis]; {} when no index, no
# review record, or a record without diffs_read (a scoped re-review overwrites the full one without it). The index is
# read from core.STATE / "runs/review/index.json" inside receipt.py; build_receipt keeps its signature.
```

## 7. Conventions
- Mirror the modules' style; lines ≤120, functions ≤60, files ≤800.
- Tests named `test_ac_00N_<behaviour>`.
- Release on `release/2.28`; archived as `docs/architecture/0078-review-diffs.md`.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · open-stage review writes the diffs per package
  - Scenario: a `Repo` (MANIFEST) with a commit, then `src/a.py` changed and a new `src/b/x.py`.
  - Action: `open-stage review`.
  - Expected: `index.json` lists WP-01 and WP-02 with their paths and line counts; `WP-01.diff` holds `src/a.py`; `WP-02.diff` holds `src/b/x.py` (a new file); no entry for WP-03.
  - Must not: keep a diff from an earlier open; fail without git.
  - Check: `test_cycle_zl.py`. Fails before the change.
  - WP: WP-01

- AC-002 · The receipt shows what a reviewer did not read
  - Expected: with an index of WP-01 and WP-02 and `review.diffs_read = {"spec": [WP-01's path], "standards": [both]}`, `risks.review_unread` is `{"spec": [WP-02's path]}`.
  - Must not: raise without an index or a review; report every diff as unread after a scoped re-review (`review.scoped`, no `diffs_read`).
  - Check: `test_cycle_zl.py`.
  - WP: WP-01

- AC-003 · Both engines record diffs_read, and the reviewers are told to read the files
  - Scenario: conformance `the reviewers' diff reads are recorded`: the reviewer reports `diffs_read: ["a.diff"]`.
  - Expected: both engines agree, and their `review_diffs_read` is `{"spec": ["a.diff"], "standards": []}`. Both agent files' step 2 names `.claude/state/runs/review/index.json` and `diffs_read`. The JS schemas equal the spec's.
  - Must not: make `diffs_read` required.
  - Check: `test_cycle_zl.py`; `node .claude/bin/test_workflow.mjs`.
  - WP: WP-02

- AC-004 · Docs and note
  - Expected: `docs/how-it-works.md` holds `runs/review/index.json`; `NOTES["2.28.0"]` names 249 and keeps 239-242, 252, 255, 256.
  - Must not: drop older notes.
  - Check: `test_cycle_zl.py`, skipped outside the flow's repo.
  - WP: WP-03

### Work packages

#### WP-01 · The diff files and the receipt

- Wave: 1. Files: `.claude/bin/stage.py`, `.claude/bin/receipt.py`. ACs: AC-001, AC-002.
- Patterns to mirror: `.claude/bin/stage.py:523-549`, `.claude/bin/receipt.py:60-82`.
- Gotchas: `subprocess.run([...], cwd=ROOT, capture_output=True)` with `errors="replace"`; the package files come from `wps(manifest)`, a folder entry ending in `/` passes to git as is; the receipt reads the index from `STATE`.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_cycle_zl.py -k ac_001 -k ac_002`; `python3 -m unittest discover -s .claude/bin -p test_receipt*.py`.

#### WP-02 · Reviewers, schemas and engines

- Wave: 1. Files: the agent files, the JS, `pipeline-spec.json`, `pipeline.py`, `pipeline_parts.py`, both harnesses, `conformance.json`. ACs: AC-003.
- Patterns to mirror: `.claude/workflows/agentic-implement.js:1040-1050`, `.claude/bin/pipeline.py:538-545`.
- Gotchas: `"review_diffs_read"` joins the compared keys of `test_pipeline.py:247-251`; the JS is at its 1420-line allowance, so before wave 1 the maintainer raises `quality-baseline.json` `lines` for it from 1390 to 1400 by hand (no package may own that file; the user approved such raises in design 0069) and keep long lines ≤64; pipeline.py at 798 of 800: no new line there (extend the record's last line).
- Validation: `python3 -m unittest discover -s .claude/bin -p test_pipeline.py`; `node .claude/bin/test_workflow.mjs`; `python3 -m unittest discover -s .claude/bin -p test_cycle_zl.py -k ac_003`; `python3 .claude/bin/agentic.py quality`.

#### WP-03 · Docs and note

- Wave: 2. Files: `docs/how-it-works.md`, `.claude/bin/upgrade.py`, `.claude/flow-budget.json`. ACs: AC-004.
- Patterns to mirror: `.claude/bin/upgrade.py:156-166`.
- Gotchas: upgrade.py at 800 lines; budget from `test_lean.py`, appending "; 0078 (issue 249: …)".
- Validation: `python3 -m unittest discover -s .claude/bin -p test_lean.py`; `python3 -m unittest discover -s .claude/bin -p test_cycle_zl.py -k ac_004`.

```json wp-manifest
{
  "maintainer": true,
  "stack": ["python", "typescript"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(node .claude/bin/test_workflow.mjs)", "Bash(python3 .claude/bin/agentic.py quality)"],
  "acceptance": {"files": [".claude/bin/test_cycle_zl.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_zl.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": ["docs/assets/"], "codemap": null},
  "pins": {"untouched": [{"file": "acceptance/test_docs.py", "reason": "it checks only that README links docs/how-it-works.md, which stays"}]},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [], "files": [".claude/bin/stage.py", ".claude/bin/receipt.py"],
     "acs": ["AC-001", "AC-002"], "mirror": [".claude/bin/stage.py:523-549", ".claude/bin/receipt.py:60-82"]},
    {"id": "WP-02", "wave": 1, "depends_on": [],
     "files": [".claude/agents/reviewer.md", ".claude/agents/standards-reviewer.md", ".claude/workflows/agentic-implement.js", ".claude/workflows/pipeline-spec.json", ".claude/bin/pipeline.py", ".claude/bin/pipeline_parts.py", ".claude/bin/test_pipeline.py", ".claude/bin/test_workflow.mjs", ".claude/bin/conformance.json"],
     "acs": ["AC-003"], "mirror": [".claude/workflows/agentic-implement.js:1040-1050", ".claude/bin/pipeline.py:538-545"]},
    {"id": "WP-03", "wave": 2, "depends_on": ["WP-01", "WP-02"],
     "files": ["docs/how-it-works.md", ".claude/bin/upgrade.py", ".claude/flow-budget.json"],
     "acs": ["AC-004"], "mirror": [".claude/bin/upgrade.py:156-166"]}
  ]
}
```

## 9. Test strategy
- `test_cycle_zl.py` first: a `Repo` with git for the diffs, `receipt.build_receipt` with a temp index, the conformance helper, the agent files.
- Executed by hand by the maintainer.

## 10. Decisions

| Decision | Discarded | Why |
|---|---|---|
| Per-package diff files, one reviewer per axis (user) | One reviewer per package | Same agent calls; cross-package problems stay visible |
| Written at `open-stage review` | A new command | The engines already open the review stage before the reviewers run; no new gate |
| The receipt computes the unread diffs from the index | The engines read the index | The engines cannot read disk; the receipt runs where the index is |
| JS allowance 1390 → 1400 | Compress unrelated code | The JS is at its limit; the user approved this kind of raise in design 0069 |

## 11. Risks and open questions
- A reviewer that does not report `diffs_read` shows every diff as unread in the receipt: a visible signal, never a stop.
- Rollback: install 2.27.5.

## Annex A · Conflict scan

| Pair | Shared contract | Conflict |
|---|---|---|
| WP-01 · WP-02 | the index path and `diffs_read` (section 5) | None: WP-01 writes and reads the files, WP-02 names them in prompts and records the field |

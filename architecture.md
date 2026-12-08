# Architecture: validate warns about criteria a package cannot pass in its wave, and the docs run when only reflex findings are left (issues 204 and 206; agentic-flow 2.24.22)
Type: change · Size: standard

## 1. Goal

Two lessons from the xmm-test-tool nightly evaluation.

- **#204:** a plan can give a criterion to a package that cannot pass it within its wave. For example, an SPA criterion is owned by a package in wave 1, while the package that builds the SPA runs in wave 2. Today `validate` says nothing. After this change it warns (never an error) when a criterion's block in section 8 names a file owned by a package in a later wave than every owner of that criterion. Only what the plan already says is used (the user's choice): the criterion's text and the manifest's `acs`, `files` and `wave`. No new field.
- **#206:** after the fix cap, the only findings left in run 4 were Standards width findings. The run stayed `REVIEW` and the doc-updater was skipped, because both engines document only an `OK` run (`.claude/workflows/agentic-implement.js:1264`, `.claude/bin/pipeline.py:694`). After this change, both engines also document a run whose blocking pending items are all `reflex`, with no implementation defect still to fix and QA not `BLOCKER` (the user's choice). The result stays `REVIEW`.

## 2. Scope

### Included
- `manifest_check.wave_reach_warnings`, printed by `validate` with the other warnings.
- `findings.docs_safe` and its JS twin, used where both engines decide `docs`.
- Two conformance scenarios.
- `architect.md` self-validation note, `implement.md` line, release 2.24.22.

### Excluded (non-goals)
- A field declaring which package builds which artefact (the user chose "deducible only").
- Paths the criterion does not write in backticks, and globs.
- Documenting a run with a floor item, a design defect, a QA `BLOCKER` or a stop.

## 3. Stack
Python 3.9+ (standard library only), and the Node.js the CI uses for `test_workflow.mjs`.

## 4. Repository structure
```
.claude/bin/manifest_check.py            WP-01  wave_reach_warnings
.claude/bin/agentic.py                   WP-01  validate prints it
.claude/commands/architect.md            WP-01  self-validation note
.claude/bin/findings.py                  WP-02  docs_safe
.claude/bin/pipeline.py                  WP-02  docs when OK or docs_safe
.claude/workflows/agentic-implement.js   WP-02  docsSafe, the same
.claude/bin/conformance.json             WP-02  two scenarios
.claude/commands/implement.md            WP-02  the documentation line
docs/how-it-works.md                     WP-03
.claude-plugin/plugin.json               WP-03  2.24.22
.claude/bin/upgrade.py                   WP-03  NOTES["2.24.22"]
.claude/flow-budget.json                 WP-03
.claude/bin/test_acceptance_v222.py      WP-03  its version pin
.claude/bin/test_cycle_u.py              AT
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| `plan_shape_warnings(manifest, text)` returns advice strings; `validate` prints each as `warning: ...` | `.claude/bin/manifest_check.py:139-158`, `.claude/bin/agentic.py:220-227` | `wave_reach_warnings(manifest, text)` is added to that sum, after `plan_shape_warnings` | read |
| `split`, `blocks`, `subsections` and `AC_RE` cut section 8 into criteria blocks, outside fences | `.claude/bin/brief.py:12`, `.claude/bin/brief.py:18-54` | Reuse them; `manifest_check` already imports `split` (`.claude/bin/manifest_check.py:20`) | read |
| `owns(pattern, path)`: an exact path, or a prefix when the pattern ends in `/` | `.claude/bin/core.py:288-290` | A path's owner is the package with a file that owns it | read |
| The decision to document, in both engines | `.claude/bin/pipeline.py:690-700`, `.claude/workflows/agentic-implement.js:1257-1269` | `docs = plan.docs and (result == "OK" or docs_safe(...))`; `result` is not changed | read |
| `tier_of` and `blocks` (floor blocks; reflex blocks unless waived; finish never) | `.claude/bin/findings.py:36-42`, `.claude/bin/findings.py:72-77`, `.claude/workflows/agentic-implement.js:156-169` | `docs_safe` reuses them | read |
| At the fix cap, a defect goes to pending as `fix limit reached`, keeping its tier | `.claude/workflows/agentic-implement.js:547-554` | Those items are what #206 saw | read |
| Scenarios with a reflex finding and the `re_review` answers that keep it open | `.claude/bin/conformance.json:1067-1093`, `.claude/bin/test_pipeline.py:143-150` | The new scenarios mirror them, with `"plan": {"docs": true}` as at `.claude/bin/conformance.json:461-466` | read |

## 5. Data model
No new data.

## 6. Contracts between modules

```python
# .claude/bin/manifest_check.py
def wave_reach_warnings(manifest, text):
    """validate's advice (design 0060, issue 204). Criteria blocks: blocks(chunk, AC_LINE_RE) on each
    subsections(body) chunk of section 8 whose heading holds "Acceptance criteria". In each block, each path written in backticks that a package owns (owns(), the manifest's files) whose wave is later
    than the latest wave of the criterion's owners (the packages of wps(manifest) whose `acs` list it; AT, QA and
    DOCS have no wave and never count) gives one warning, naming the owner with the latest wave (the first in
    manifest order on a tie):
    "AC-NNN (WP-NN, wave N) names <path>, a file of WP-MM in wave M: its owner cannot pass it before wave M".
    A path token is a backticked text without spaces that holds a '/' or a '.'; a ':N' or ':N-M' suffix is
    dropped before owns(). A criterion with no owner, a path
    owned by no package or by one of the criterion's owners, and fenced lines give nothing. One warning per
    (criterion, path), in order. [] when text is empty or has no section 8. Pure."""
# .claude/bin/findings.py
def docs_safe(impl_defects, qa_status, pending, blocking):  # blocking: Pipeline.blocking
    """True when only reflex items keep a run from OK (design 0060, issue 206): qa_status is not "BLOCKER",
    every impl defect has tier "reflex", and every pending item that blocks has tier "reflex"."""
```

- JS, next to `blocks`, wrapped at 120 characters (`blocks` is called without waivers, as at the decision point today):

```js
const docsSafe = (implDefects, qaStatus, pending) => qaStatus !== 'BLOCKER' &&
  implDefects.every(d => tierOf(d) === 'reflex') && pending.every(p => !blocks(p) || tierOf(p) === 'reflex')
```

- The decision, replacing the existing `docs` line in each engine:

```python
                docs = plan.get("docs") and (run["result"] == "OK" or docs_safe(
                    impl, qa["status"], run["pending"], self.blocking))
```

```js
    const docs = plan.docs && (run.result === 'OK' || docsSafe(implDefects, qa.status, run.pending))
```

  When the docs run on a `REVIEW` run, the result stays `REVIEW`.

## 7. Conventions
- Mirror each module's style.
- The same behaviour in both engines.
- Lines of at most 120 characters.
- Tests named `test_ac_00N_<behaviour>`.
- Archived by hand as `docs/architecture/0060-wave-reach-and-reflex-docs.md`.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · validate warns about a criterion a package cannot pass in its wave (#204)
  - Scenario: a temporary repo (`test_agentic.Repo`) whose manifest has WP-01 (wave 1, `src/a.py`, `acs: ["AC-001"]`) and WP-03 (wave 2, `src/c.py`). Its section 8 holds `- AC-001 · t` with the line `  - Check: reads `src/c.py``.
  - Action: `agentic.py validate`.
  - Expected:
    - exit 0;
    - a line `warning: AC-001 (WP-01, wave 1) names src/c.py, a file of WP-03 in wave 2: ...`;
    - no such warning when the criterion names `src/a.py`, or when WP-03 is in wave 1.
  - Must not:
    - be an error;
    - warn about a path that appears only in a later `#### WP-NN` section of the plan (a second fixture puts
      `src/c.py` only in WP-03's work-package block).
  - Check: `test_cycle_u.py`. It fails on `main`, where no such warning exists.
  - WP: WP-01

- AC-002 · Only reflex findings left: the docs still run, and the run stays REVIEW (#206)
  - Scenario: the conformance scenario `reflex findings at the fix limit still get documentation`.
    - The plan has `docs: true`.
    - The Standards reviewer reports one `reflex` finding on WP-02 every time.
    - Its re-review answers `NOT_ADDRESSED`, so the finding reaches the fix limit.
  - Expected:
    - both engines agree (`test_pipeline.py`'s comparison);
    - `result` is `REVIEW`;
    - the agents include `doc-updater:doc-updater`;
    - `pending` holds `fix limit reached`.
  - Must not: document the run of the second new scenario, `a floor finding at the fix limit gets no documentation`, which is the same with a `floor` finding (`high` severity, `tier: "floor"`).
  - Check: `test_cycle_u.py`, running both engines as `.claude/bin/test_cycle_t.py:128-135` does, plus `findings.docs_safe` cases: a reflex-only list is true; a floor item, a QA `BLOCKER` or a floor impl defect each make it false.
  - WP: WP-02

- AC-003 · Docs and release 2.24.22
  - Expected:
    - the version is at least 2.24.22;
    - `NOTES["2.24.22"]` sits directly before `"2.24.21"` and names `204` and `206`;
    - `docs/how-it-works.md` holds `reflex` next to "doc-updater" on one line, and does not hold `2.24.22`;
    - no `plugin[` line in `test_acceptance_v222.py` names `2.24.21`;
    - `architect.md`'s Self-validation section holds a line with `later wave`, and `implement.md`'s line starting
      `- **Documentation` holds `reflex`;
    - `quality` exits 0.
  - Must not: pin the version in the docs.
  - Check: `test_cycle_u.py`, skipped outside the flow's repo.
  - WP: WP-03

### Work packages

#### WP-01 · The wave-reach warning

- Wave: 1.
- Files:
  - `.claude/bin/manifest_check.py`;
  - `.claude/bin/agentic.py`;
  - `.claude/commands/architect.md`.
- ACs: AC-001.
- Patterns to mirror: `.claude/bin/manifest_check.py:139-158`, `.claude/bin/brief.py:18-54`.
- Gotchas:
  - `split` keys sections by number (`"8"`); a plan without one gives no warning.
  - `manifest_check.py:34` already has its own `AC_RE` (`AC-\d+`, used with `fullmatch` on `acs`): import brief's as
    `from brief import AC_RE as AC_LINE_RE, blocks, split, subsections` and keep the local one.
  - `manifest_check.py` has no long-line allowance: wrap the docstring at 120 characters. `agentic.py:108`, the
    `from manifest_check import` line, is near 120: reflow it when adding `wave_reach_warnings`.
  - `architect.md` gains one sentence in its self-validation list: a criterion should not name files of a later wave.
- Validation:
  - `python3 -m unittest discover -s .claude/bin -p test_agentic.py`;
  - `python3 -m unittest discover -s .claude/bin -p test_cycle_u.py -k ac_001`.

#### WP-02 · Docs when only reflex items are left

- Wave: 1.
- Files:
  - `.claude/bin/findings.py`;
  - `.claude/bin/pipeline.py`;
  - `.claude/workflows/agentic-implement.js`;
  - `.claude/bin/conformance.json`;
  - `.claude/commands/implement.md`.
- ACs: AC-002.
- Patterns to mirror: `.claude/bin/findings.py:72-77`, `.claude/bin/conformance.json:1067-1093`.
- Gotchas:
  - `Pipeline.judge` may be at most 73 lines (`.claude/quality-baseline.json`); the two-line replacement makes it 71.
    `pipeline.py:18-21` imports `docs_safe` from `findings`, within 120 characters.
  - The JS comment at `.claude/workflows/agentic-implement.js:584` ("only with accepted code") is reworded in place.
  - Python's `docs_safe` takes `blocking` and the JS twin does not: each mirrors its engine's `tier_of`/`blocks`.
  - The JS file has 1284 lines against a limit of 1290 (6 left) and no room for a new long line: use the wrapped forms of section 6.
  - `implement.md:70` (the documentation summary line) says the docs also run when only reflex findings are left.
- Validation:
  - `node .claude/bin/test_workflow.mjs`;
  - `python3 -m unittest discover -s .claude/bin -p test_pipeline.py`.

#### WP-03 · Docs and release 2.24.22

- Wave: 2.
- Files:
  - `docs/how-it-works.md`;
  - `.claude-plugin/plugin.json`;
  - `.claude/bin/upgrade.py`;
  - `.claude/flow-budget.json`;
  - `.claude/bin/test_acceptance_v222.py`.
- ACs: AC-003.
- Patterns to mirror: `.claude/bin/upgrade.py:156-161`.
- `.claude/flow-budget.json`: `code_lines` and `prompt_bytes` from `test_lean.code_lines(ROOT)` and `test_lean.prompt_bytes(ROOT)` after the other packages, with a `why` naming 2.24.22 and issues 204 and 206.
- `docs/how-it-works.md:442` ("only with accepted code") is rewritten: the docs also run when only reflex findings are left, naming `reflex` and the doc-updater on that line.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_lean.py`, and `python3 -m unittest discover -s .claude/bin -p test_cycle_u.py -k ac_003`.

```json wp-manifest
{
  "maintainer": true,
  "stack": ["python", "typescript"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(node .claude/bin/test_workflow.mjs)", "Bash(python3 .claude/bin/agentic.py quality)"],
  "acceptance": {"files": [".claude/bin/test_cycle_u.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_u.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": ["docs/assets/"], "codemap": null},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [], "files": [".claude/bin/manifest_check.py", ".claude/bin/agentic.py", ".claude/commands/architect.md"],
     "acs": ["AC-001"], "mirror": [".claude/bin/manifest_check.py:139-158", ".claude/bin/brief.py:18-54"]},
    {"id": "WP-02", "wave": 1, "depends_on": [], "files": [".claude/bin/findings.py", ".claude/bin/pipeline.py", ".claude/workflows/agentic-implement.js", ".claude/bin/conformance.json", ".claude/commands/implement.md"],
     "acs": ["AC-002"], "mirror": [".claude/bin/findings.py:72-77", ".claude/bin/conformance.json:1067-1093"]},
    {"id": "WP-03", "wave": 2, "depends_on": ["WP-01", "WP-02"], "files": ["docs/how-it-works.md", ".claude-plugin/plugin.json", ".claude/bin/upgrade.py", ".claude/flow-budget.json", ".claude/bin/test_acceptance_v222.py"],
     "acs": ["AC-003"], "mirror": [".claude/bin/upgrade.py:156-161"]}
  ]
}
```

## 9. Test strategy
A temporary repo for `validate`, two conformance scenarios and `docs_safe` cases for the docs decision, and the release checks. `test_cycle_u.py` is written first. The plan is executed by hand.

## 10. Decisions

| Decision | Discarded | Why |
|---|---|---|
| Deduce from the criterion's text and the manifest (user's choice) | A field naming who builds what | No new field to keep in sync |
| A warning, never an error | An error | A test can name a later file and still pass (it may only check it is absent) |
| Docs when every blocking item is reflex (user's choice) | Any `REVIEW`; a list of "safe" item types | Reflex findings are style; behaviour is accepted. Floor items, design defects and a QA BLOCKER may mean the behaviour is wrong |
| The result stays `REVIEW` | `OK` | The reflex findings are still open for a person |
| `acceptance conflict` items (a reflex finding an acceptance test pins) allow the docs too | Excluding them | They are reflex findings; the conflict is about style text, not behaviour |
| Version 2.24.22 | 2.25.0 | Advice and a narrower gate |

## 11. Risks and open questions
- The warning only sees paths in backticks. A criterion that names a later file in plain words is not caught.
- A waived reflex item does not block, so it never prevents the docs, as today.
- `.claude/agents/doc-updater.md` still says "code that has just been accepted": the behaviour it documents is
  accepted; only style findings are open. Left as is.
- Rollback: install 2.24.21.

## Annex A · Conflict scan

| Pair | Shared contract | Conflict |
|---|---|---|
| WP-01 · WP-02 | None | None: validate's advice and the docs decision touch different files |
| WP-02's code · existing scenarios | Scenarios with `docs: true` that end `REVIEW` with a floor item | Unchanged: `docs_safe` is false for them |

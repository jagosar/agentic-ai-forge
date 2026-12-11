# Architecture: a type-checker's file positions reach attribution when a phase reads a report, and validate warns when TypeScript or Svelte packages have no type phase (issue 246; agentic-flow 2.27.5)
Type: fix · Size: small

## 1. Goal

#246 is the first P1 item of roadmap #244. In xmm-next nightly cycle 38 (`wf_14b9d938-8ef`, 2.27.3), a verify failure whose failing line was `nightly-next checks.svelte-check passes npm run check failed` named no file. It got no suspect, no fix cycle ran, and the run ended `REVIEW`. Yet the svelte-check output named the files (`src/…/SavedColumns.svelte`).

**Cause (read in the code, not confirmed against that run's data):**
- When the manifest declares a report for a phase (`reports`), `verification.scan_lines` (`verification.py:351-359`) reads the failing tests from the report instead of the console.
- `reports._message` (`reports.py:63-73`) keeps only the **first line** of each failure's message, at most 200 characters.
- The line in the run fits that pattern: a test name followed by the message's first line. The type-checker's paths sit further down the message, or only in the console, so attribution never sees them.
- Without a report, the console already keeps them.
- Whether xmm-next declares `reports` is not known. If it does not, this plan does not cover that run.

**After this change (the user's choices):**
- When a phase reads a report, the lines attribution reads also hold one line per file position:
  - each failing test's own positions, from its whole failure text (message attribute, text and the case's `stack-trace`, `system-out`, `system-err` and `output` children), written right after that test's `FAILED` line;
  - and, **before** the first `FAILED` line, the positions of the console lines that are not a passing test's.
  - A position is `<path>:<line>[:<col>]` or `<path>(<line>,<col>)`; the line written is `at <path>:<line>`, with `\` turned into `/`.
- A phase that already failed at baseline keeps, for attribution, only its new failures (`_classify`). It now also keeps the position lines that follow a kept new failure, until the next `FAILED` line. The console's positions are dropped in that case: they cannot be tied to a new failure.
- The stop gate reads the same scan (`own_failure`), so a position line can name a package's file there too. That is intended: it is a failing test's own text.
- A position line carries no failure word, so `failure_lines`, the baseline comparison, ignores it. It changes which package is blamed, never which failures count.
- `validate` warns, without blocking, when packages own `.ts`, `.tsx` or `.svelte` files and the manifest's `verify` has no `types` phase.

Reproduction: on `main` (2.27.4), `scan_lines` with an NUnit report whose only failure has the message `npm run check failed` followed by `src/lib/Saved.svelte:12:5 Type error`, and a console holding `src/lib/Other.svelte:3:1`, returns one line, `FAILED nightly-next checks > svelte-check passes npm run check failed`, with no path (read in `reports._message` and `scan_lines`; re-run as AC-001's test first).

## 2. Scope

### Included
- `reports.failure_positions(path)`: new.
- `verification.scan_lines`: adds the position lines in report mode.
- `manifest_check.type_check_warnings`: called by `complexity_warnings`.
- Docs and release 2.27.5.

### Excluded (non-goals)
- Changing `failed_tests` or `failure_text`, whose shape `test_reports.py` pins.
- Console mode: it already keeps those lines.
- Requiring a type phase (the user chose a warning).
- Parsing a type-checker's message text.

## 3. Stack
Python 3.9+ (standard library only).

## 4. Repository structure
```
.claude/bin/reports.py                   WP-01  failure_positions
.claude/bin/verification.py              WP-01  scan_lines adds position lines when a report is read
.claude/bin/manifest_check.py            WP-02  type_check_warnings
docs/how-it-works.md                     WP-03
.claude-plugin/plugin.json               WP-03  2.27.5
.claude/bin/upgrade.py                   WP-03  NOTES["2.27.5"]
.claude/flow-budget.json                 WP-03
.claude/bin/test_cycle_zd.py             AT
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| Report or console: what attribution and comparison read | `.claude/bin/verification.py:351-359` | In report mode, return `failure_text(tests) + position_lines` | read |
| The console lines kept when no report is read (passing lines dropped) | `.claude/bin/verification.py:361-382` | The same `PASS_LINE_RE` filter applies to the console's position lines | read |
| Comparison reads only lines with a failure word | `.claude/bin/verification.py:336-344` | Position lines (`at <path>:<line>`) do not match `FAILURE_LINE_RE` unless the path holds such a word | read |
| Attribution reads every scan line, strips the repo's absolute prefix and backslashes | `.claude/bin/verification.py:431-449` | Positions may be absolute or Windows paths | read |
| The report parser: first line of the message only | `.claude/bin/reports.py:63-73`, `.claude/bin/reports.py:76-98`, `.claude/bin/reports.py:99-113` | `failure_positions` walks the same failing cases but reads their whole text | read |
| Report tests pin `failed_tests`' shape and the baseline's `failures` | `.claude/bin/test_reports.py:30-35`, `.claude/bin/test_reports.py:107-131` | Unchanged; the baseline test has no position, so its `failures` stay the same | read |
| A phase that failed at baseline keeps only its new failure lines for attribution | `.claude/bin/verification.py:673-695` | Also keep the `at …` lines that follow a kept new failure, up to the next `FAILED` line | read |
| The stop gate reads the scan for a package's own failures | `.claude/bin/stage.py:565-575` | Position lines reach it too (intended) | read |
| validate's warnings | `.claude/bin/manifest_check.py:108-131`, `.claude/bin/agentic.py:221-231` | `complexity_warnings` appends `type_check_warnings(manifest)` | read |
| The release notes, 2.x newest first | `.claude/bin/upgrade.py:150-160` | `NOTES["2.27.5"]` directly above `"2.27.4"` | read |

## 5. Data model
None.

## 6. Contracts between modules

```python
# .claude/bin/reports.py
POSITION_TEXT_RE = re.compile(r"([\w./\\:-]*[\w-]\.[A-Za-z]\w*)(?::(\d+)(?::\d+)?|\((\d+),\d+\))")
def failure_positions(path):
    """Design 0070 (issue 246): {test name: ["<path>:<line>", ...]} for every failing test of the report at `path`,
    the name as failed_tests writes it, the positions from the whole failure text (each failure or error child's
    message attribute and text, and the case's stack-trace, system-out, system-err and output children), in order,
    without repeats, "\\" turned into "/". Two failing tests with the same name share one entry (their positions
    merged). {} when the report is missing, larger than MAX_REPORT_BYTES or unreadable
    (the checks failed_tests makes)."""

# .claude/bin/verification.py
MAX_POSITION_LINES = 40  # position lines added to a report's scan
def position_lines(texts):
    """The positions in those lines (POSITION_TEXT_RE), as "at <path>:<line>", without repeats, in order."""
# scan_lines, report read: first position_lines(console lines that are not PASS_LINE_RE), then for each failing test
#   its failure_text line followed by "at <p>" for its positions (de-duplicated per test, not across tests); at most
#   MAX_POSITION_LINES position lines in all. The console's lines come before any FAILED line, so the regression rule
#   (keep the "at" lines after a kept new failure, up to the next FAILED line) drops them by itself.

# .claude/bin/manifest_check.py
TYPED_SUFFIXES = (".ts", ".tsx", ".svelte")
def type_check_warnings(manifest):
    """One warning, or []: packages own a file entry ending in TYPED_SUFFIXES (a `files` that is not a list, or
    entries that are not strings, are skipped; a `verify` that is missing or not a dict counts as having no "types"),
    and `verify` has no "types" command:
    "<ids, sorted, joined by ', '>: own TypeScript or Svelte files and verify has no 'types' phase: a type error is
     then attributed only when the tests' output names the file (add verify.types, e.g. npm run check)"
    A folder entry counts when a file under it (ROOT / entry, rglob) ends in TYPED_SUFFIXES.""" 
```

## 7. Conventions
- Mirror each module's style.
- Lines of at most 120 characters.
- Tests named `test_ac_00N_<behaviour>`.
- Archived by the maintainer after implementation as `docs/architecture/0070-type-check-positions.md`, with its line in `docs/architecture/README.md`.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · A report-reading phase gives attribution the type-checker's positions (#246)
  - Scenario: a `test_agentic.Repo` whose manifest has `verify.tests` writing `r.xml` and `reports: {"tests": "r.xml"}`. WP-01 owns `src/lib/`.
    - The report's only failure is NUnit `test-case` `svelte-check passes` (suite `nightly-next checks`), with `<message>npm run check failed\nsrc/lib/Saved.svelte:12:5 Type error</message>`.
    - The console prints `C:\repo\src\lib\Other.svelte(3,1): error TS2322` and `PASSED src/lib/ok.svelte:1`.
  - Action: `agentic.py verify`.
  - Expected:
    - `suspects` holds `WP-01`, with `src/lib/` among its files;
    - the tests phase's failure lines (`failing_lines`) do not hold `at src/lib/Saved.svelte:12`;
    - `verification.scan_lines` holds `at src/lib/Saved.svelte:12`, and a line naming `src/lib/Other.svelte` with `3`;
    - it holds nothing from the `PASSED` line.
  - Must not:
    - change `scan_lines` in console mode;
    - add more than `MAX_POSITION_LINES` position lines: a report with 60 positions gives 40.
  - Also: a baseline whose tests phase already failed with another test, then the same verify: `suspects` still holds `WP-01` (the regression keeps the new failure's position lines), and the regression's scan holds no line naming `src/lib/Other.svelte`.
  - Check: `test_cycle_zd.py`. It fails on `main`.
  - WP: WP-01

- AC-002 · validate warns when TypeScript or Svelte packages have no type phase (#246)
  - Expected:
    - a manifest whose WP-01 owns `src/app.ts` and whose `verify` has `tests` but no `types` prints one `warning:` line naming `WP-01` and `'types' phase`, and exits 0;
    - with `verify.types` set, no such warning appears;
    - a package that owns only `.py` files gets no such warning.
  - Must not: make validate fail.
  - Check: `test_cycle_zd.py`. It fails on `main`.
  - WP: WP-02

- AC-003 · Docs and release 2.27.5
  - Expected:
    - the version is at least 2.27.5, and the notes of 2.27.5 name `246`;
    - `docs/how-it-works.md` has a line holding `reports` and `position`.
  - Check: `test_cycle_zd.py`, skipped outside the flow's repo.
  - WP: WP-03

### Work packages

#### WP-01 · Positions in a report's scan

- Wave: 1.
- Files: `.claude/bin/reports.py`, `.claude/bin/verification.py`.
- ACs: AC-001.
- Patterns to mirror: `.claude/bin/reports.py:63-98`, `.claude/bin/verification.py:351-359`.
- Gotchas:
  - `verification.py` has 737 lines (limit 800); neither file is in the quality baseline, so no new line over 120 characters.
  - Strip `ROOT` from absolute positions is not needed: `attribute` does it.
  - `failure_positions` returns `{}` on any parse error (`ET.ParseError`, `OSError`, `ValueError`).
  - `reports.py` imports `re` for `POSITION_TEXT_RE`; `verification.py` imports `POSITION_TEXT_RE` and `failure_positions` from `reports`.
- Validation:
  - `python3 -m unittest discover -s .claude/bin -p test_reports.py`;
  - `python3 -m unittest discover -s .claude/bin -p test_cycle_zd.py -k ac_001`.

#### WP-02 · The validate warning

- Wave: 1.
- Files: `.claude/bin/manifest_check.py`.
- ACs: AC-002.
- Patterns to mirror: `.claude/bin/manifest_check.py:108-131`.
- Gotchas: `manifest_check.py` has 761 lines (limit 800).
- Validation: `python3 -m unittest discover -s .claude/bin -p test_cycle_zd.py -k ac_002`.

#### WP-03 · Docs and release 2.27.5

- Wave: 2.
- Files: `docs/how-it-works.md`, `.claude-plugin/plugin.json`, `.claude/bin/upgrade.py`, `.claude/flow-budget.json`.
- ACs: AC-003.
- Patterns to mirror: `.claude/bin/upgrade.py:150-160`.
- Edits:
  - **`how-it-works.md`:** next to the paragraph on `reports`, one sentence on the position lines; next to validate's warnings, the type-phase warning.
  - **`NOTES["2.27.5"]`:** one entry naming #246.
  - **`flow-budget.json`:** the values `test_lean.py` prints, with a `why` naming 2.27.5.
- Validation:
  - `python3 -m unittest discover -s .claude/bin -p test_lean.py`;
  - `python3 -m unittest discover -s .claude/bin -p test_cycle_zd.py -k ac_003`.

```json wp-manifest
{
  "maintainer": true,
  "stack": ["python"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(python3 .claude/bin/agentic.py quality)"],
  "acceptance": {"files": [".claude/bin/test_cycle_zd.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_zd.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": ["docs/assets/"], "codemap": null},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [], "files": [".claude/bin/reports.py", ".claude/bin/verification.py"],
     "acs": ["AC-001"], "mirror": [".claude/bin/reports.py:63-98", ".claude/bin/verification.py:351-359"]},
    {"id": "WP-02", "wave": 1, "depends_on": [], "files": [".claude/bin/manifest_check.py"],
     "acs": ["AC-002"], "mirror": [".claude/bin/manifest_check.py:108-131"]},
    {"id": "WP-03", "wave": 2, "depends_on": ["WP-01", "WP-02"], "files": ["docs/how-it-works.md", ".claude-plugin/plugin.json", ".claude/bin/upgrade.py", ".claude/flow-budget.json"],
     "acs": ["AC-003"], "mirror": [".claude/bin/upgrade.py:150-160"]}
  ]
}
```

## 9. Test strategy
- Temporary repos with a written report for the scan.
- A temporary manifest for validate.
- `test_cycle_zd.py` is written first.
- The plan is executed by hand.

## 10. Decisions

| Decision | Discarded | Why |
|---|---|---|
| Position lines added to a report's scan (user's choice) | Keep the whole message | The whole message would change the failure lines the baseline compares |
| Positions from the report's whole failure text and the console | Only the report | The type-checker's output may reach only the console |
| A warning in validate (user's choice) | An error | xmm-next runs its type check inside `verify.tests` |
| Version 2.27.5 | 2.28.0 | A fix and a warning |

## 11. Risks and open questions
- The cause is read in the code, not confirmed with the run's data. If xmm-next has no report declared, this fix does not cover that run.
- A path that holds a failure word (`src/errors.ts`) makes its position line count as a failure in the comparison. A baseline taken on 2.27.5 reads the same way, so it is stable; a baseline taken on 2.27.4 is re-taken at the next run's start.
- Python's `File "x.py", line 12` traceback form is not matched; pytest and most runners also print `path:line`.
- `POSITION_TEXT_RE` also matches `host.name:8080`; such a line names no package's file, so it changes nothing.
- An absolute path outside this repo's root (another checkout) is not matched by `attribute`.
- Rollback: install 2.27.4.

## Annex A · Conflict scan

| Pair | Shared contract | Conflict |
|---|---|---|
| WP-01 · WP-02 | None | Disjoint files |
| WP-01 · existing tests | `failed_tests` and the baseline's `failures` (`test_reports.py`) | Unchanged |

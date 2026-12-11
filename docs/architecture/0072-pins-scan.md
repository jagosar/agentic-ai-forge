# Architecture: validate scans the tests for every non-code file and declared literal the plan changes, and refuses a hit no package owns and nobody declared (issue 242; agentic-flow 2.28.0, lot 257)
Type: feature · Size: standard

## 1. Goal

This is the second item of lot #257. In xmm-next cycles 30-34, about 6 runs stopped on old tests that pinned what the cycle changed: catalog row counts, side-nav labels, arm ids, the layout of generated code, and exact self-test counts. Today the check is only an instruction. `architect.md:60` and `plan-reviewer.md:32` say "grep `acceptance/`, `qa/` and the test folders for every file and literal the plan changes". It is done by hand, and it misses hits.

After this change (the user's choices):
- `validate`, when it checks references (the architect's and the plan reviewer's runs, not a run's start), scans every test file of the repository. A test file is one that `TEST_PATH_RE` matches, or one in the acceptance or QA zone. The scan looks for:
  - **(a) files:** every existing **non-code** file a package owns (docs, JSON, YAML, CI files, templates: any suffix outside `PIN_CODE_SUFFIXES`), named by its repository path; or by its bare file name when that name is unique in the repository and the file is not under `.claude/` (the flow's own files are hidden from `source_files()`, so their names would look unique);
  - **(b) literals:** every string of the new manifest key `pins.literals`, the old values the plan changes, which the architect lists (labels, counts, ids, markers).
- Each hit in a test file that no package owns is an error, unless `pins.untouched` lists that file with a reason. A test in the acceptance or QA zone counts as not owned, so the architect declares it, for example "the test-author updates it in wave 0".
- The error names the test, what it names (the file or the literal) and the package that changes it.

Measured with a prototype on this repository's plan 0071: 36 test files scanned, 4 hits, all real pins. One of them is `acceptance/test_docs.py`, which caps `docs/how-to/README.md` at 260 lines, and that cap broke that plan's first verification. Code files were left out because tests that only run or import a module are not pins; with them, `agentic.py` alone gave 9 hits, none of them pins.

Reproduction: on `main` (2.27.5), `validate` on a manifest whose package owns `docs/guide.md`, with `tests/test_docs.py` reading `docs/guide.md`, prints `Manifest valid.` and nothing else.

## 2. Scope

### Included
- A new `pins_scan.py`: the scan and its errors.
- `manifest_check.validate`: calls it when `references` is true; checks the shape of `pins`.
- `architect.md` and `plan-reviewer.md`: the `pins` key, and the sweep pointing to validate's errors.
- Docs, and the line in `NOTES["2.28.0"]`.

### Excluded (non-goals)
- Code files (`.py`, `.ts` and the rest): a test that runs or imports a module is not a pin, and a pin of a code line is found at review (`agentic.py pinned`, #145).
- Folder entries: their files are not known before the run. Their old values go in `pins.literals`.
- The flow's own `.claude/` tests (`SKIP_DIRS`): the scan reads the project's tests.
- Deriving the literals from the code: the plan names them.

## 3. Stack
Python 3.9+ (standard library only).

## 4. Repository structure
```
.claude/bin/pins_scan.py                 WP-01  PIN_CODE_SUFFIXES, test_files, pin_hits, pins_errors (new)
.claude/bin/manifest_check.py            WP-02  validate calls pins_errors; pins_shape_errors
.claude/bin/installer.py                 WP-02  INSTALL_BIN gains pins_scan
.claude/bin/test_definitions.py          WP-03  MANIFEST_FIELDS gains "pins", with its docs
.claude/commands/architect.md            WP-03  the pins key and the sweep
.claude/agents/plan-reviewer.md          WP-03  check 15 reads validate's pins errors
docs/how-it-works.md                     WP-03
.claude/bin/upgrade.py                   WP-03  a line in NOTES["2.28.0"]
.claude/flow-budget.json                 WP-03
.claude/bin/test_cycle_zf.py             AT
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| validate's families of errors, and its `references` flag | `.claude/bin/manifest_check.py:87-100` | `errors += pins_shape_errors(manifest)`; `if references: errors += pins_errors(manifest)` | read |
| `manifest_check.py` has 785 lines (limit 800) | `.claude/bin/manifest_check.py:1-785` | The scan lives in `pins_scan.py`; `pins_shape_errors` too, imported with `pins_errors` | read |
| The repository's files, without dependencies and `.claude/` | `.claude/bin/core.py:374-384`, `.claude/bin/core.py:81-82` | `source_files()` | read |
| What a test file is | `.claude/bin/core.py:135-136` | `TEST_PATH_RE`, or a path in `at_entity(manifest)["files"]` or `qa_entity(manifest)["files"]` (`owns`) | read |
| The acceptance-zone pins at review, for code lines | `.claude/bin/repo_scan.py:379-421` | Mirror its tolerance: an unreadable file is skipped | read |
| The repository's test files, zones included | `.claude/bin/manifest_check.py:755-768` | `test_files` mirrors `test_numbers` | read |
| A suffix list already in core, with another meaning | `.claude/bin/core.py:161` | The new constant is `PIN_CODE_SUFFIXES`, not `CODE_SUFFIXES` | read |
| A shape check with one error per entry | `.claude/bin/manifest_check.py:632-646` | `pins_shape_errors` mirrors `waiver_errors` | read |
| The architect's and the reviewer's sweep | `.claude/commands/architect.md:60`, `.claude/agents/plan-reviewer.md:32` | Both point to validate's `pins:` errors | read |
| Every manifest field is documented in `/architect` | `.claude/bin/test_definitions.py:49-51`, `.claude/bin/test_definitions.py:265-269` | `"pins"` joins `MANIFEST_FIELDS`; `architect.md` holds `` `pins` `` | read |
| Every non-test module is installed | `.claude/bin/installer.py:19-23` | `pins_scan` joins `INSTALL_BIN` | read |

## 5. Data model
```json
"pins": {
  "literals": ["Catalog (42)", "arm-7"],
  "untouched": [{"file": "acceptance/test_nav.py", "reason": "the test-author updates it in wave 0"}]
}
```
- `pins` is optional. `literals`: a list of strings of at least 3 characters. `untouched`: a list of `{"file", "reason"}`, both non-empty strings, `file` a repository path.

## 6. Contracts between modules

```python
# .claude/bin/pins_scan.py  (imports core and the standard library only)
PIN_CODE_SUFFIXES = (".py", ".pyi", ".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx", ".svelte", ".vue", ".go", ".rs", ".java",
                 ".kt", ".cs", ".rb", ".php", ".swift", ".ps1", ".psm1", ".sh", ".c", ".h", ".cpp")
MIN_LITERAL = 3

def test_files(manifest, files):
    """[repository path] of the test files among `files`: matched by TEST_PATH_RE, or owned (owns) by the
    acceptance or QA zone; sorted. Mirrors manifest_check.test_numbers."""

def pin_hits(manifest, texts=None, files=None):
    """[{"test", "names", "wp"}]: each test file that names a changed non-code file or a declared literal, once per
    (test, names). `names` is the changed file's repository path (however the test named it) or the literal itself.
    files: the repository's files (default source_files()); a changed file exists when it is in `files`.
    texts: {test path: text}; its keys are the test list (default: test_files(manifest, files), each read with
    utf-8 and errors="replace", an unreadable one skipped).
    A changed file: an entry of a package's files that is in `files` (not a folder) and whose suffix is not in
    PIN_CODE_SUFFIXES; a test names it by its repository path, not preceded by [\\w./-] nor followed by [\\w.-]
    (a root package.json is not named by web/package.json), or, when the file is not under ".claude/" and no other
    file in `files` has its name, by that name alone (not preceded or followed by [\\w.-]); a test never hits
    itself. A literal: each string of pins.literals, found as a plain case-sensitive substring; its "wp" is null.
    It returns [] before listing any file (no git call) when no package entry is a non-folder with a suffix outside
    PIN_CODE_SUFFIXES and there is no literal. Sorted by test, then names."""

def pins_errors(manifest):
    """One error per hit whose test is not owned (owns) by any package's files and not in pins.untouched:
    "pins: <test> names <names> (changed by <wp>), and no package owns it: assign it to the package that updates
     it, or list it in pins.untouched with the reason it stays"; for a literal the line is
    "pins: <test> names '<literal>' (a literal the plan changes), and no package owns it: ..." with the same ending."""

def pins_shape_errors(manifest):
    """[] without pins; else one error per malformed part:
    "pins: must be {\\"literals\\": [...], \\"untouched\\": [...]}." (not a dict, or another key);
    "pins.literals[<i>]: a string of at least 3 characters.";
    "pins.untouched[<i>]: {\\"file\\", \\"reason\\"}, both non-empty strings."."""
```

## 7. Conventions
- Mirror each module's style.
- Lines of at most 120 characters.
- Tests named `test_ac_00N_<behaviour>`.
- Release: on `release/2.28`; this item adds a line to `NOTES["2.28.0"]`, and the version is unchanged.
- Archived by the maintainer as `docs/architecture/0072-pins-scan.md`, with its line in `docs/architecture/README.md`.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · A test that names a changed non-code file or a declared literal is a hit (#242)
  - Scenario: `pin_hits` with `texts` given, and a manifest:
    - WP-01 owns `docs/guide.md`, `src/app.py` and `src/views/` (the first two exist);
    - `pins.literals` holds `Catalog (42)`.
  - Expected:
    - `tests/test_docs.py` reading `docs/guide.md` is a hit, with `names` `docs/guide.md` and `wp` `WP-01`;
    - `tests/test_other.py` holding `"guide.md"` is a hit when no other file is named `guide.md`, and not when `notes/guide.md` also exists;
    - `tests/test_nav.py` holding `Catalog (42)` is a hit with `wp` null;
    - `tests/test_app.py` holding `src/app.py` is not a hit (a code file);
    - nothing is a hit for `src/views/`;
    - `test_files(manifest, files)` never lists `docs/guide.md`.
  - Must not:
    - match `myguide.md` or `guide.md5` for `guide.md`;
    - name a root `package.json` (owned by WP-01) in a test that holds only `web/package.json`;
    - list files when nothing qualifies (a manifest with only `src/app.py` gives [] without calling `source_files`).
  - Check: `test_cycle_zf.py`. It fails on `main`.
  - WP: WP-01

- AC-002 · validate refuses an unassigned hit and accepts an owned or declared one (#242)
  - Scenario: a `test_agentic.Repo` whose manifest gives WP-01 `docs/guide.md`, with `docs/guide.md` and `tests/test_docs.py` (which reads `docs/guide.md`) on disk.
  - Expected:
    - `validate` exits 1, with one line starting `pins: tests/test_docs.py names docs/guide.md (changed by WP-01)`;
    - with `tests/test_docs.py` added to WP-01's files, it exits 0;
    - with `"pins": {"untouched": [{"file": "tests/test_docs.py", "reason": "it pins the new title"}]}` instead, it exits 0;
    - an acceptance-zone test (`acceptance/test_docs.py`) is a hit too, unless it is declared.
  - Must not: scan when `references` is false (a run's `pipeline-plan` stays fast and unchanged).
  - Check: `test_cycle_zf.py`. It fails on `main`.
  - WP: WP-02

- AC-003 · The shape of `pins` is checked (#242)
  - Expected: `pins_shape_errors` gives, for each of these, its error from section 6 once (validate adds them through WP-02):
    - `"pins": []`;
    - `{"other": 1}`;
    - `{"literals": ["ab"]}`;
    - `{"literals": [3]}`;
    - `{"untouched": [{"file": "x"}]}`;
    - `{"untouched": ["x"]}`.
    - A valid `pins` passes.
  - Must not: report the same malformed part twice.
  - Check: `test_cycle_zf.py`. It fails on `main`.
  - WP: WP-01

- AC-004 · Docs
  - Expected:
    - `architect.md` has a line holding `` `pins` ``, `literals` and `untouched`, and the sweep line names `validate`;
    - `plan-reviewer.md`'s check 15 names `pins:`;
    - `docs/how-it-works.md` holds `pins.literals`;
    - `NOTES["2.28.0"]` names `242`.
  - Must not: remove the grep instruction from check 15, or the text of item 1 (`history.jsonl`, `first_run_ok_rate`, `255`, `256`).
  - Check: `test_cycle_zf.py`, skipped outside the flow's repo.
  - WP: WP-03

### Work packages

#### WP-01 · The scan

- Wave: 1.
- Files: `.claude/bin/pins_scan.py`.
- ACs: AC-001, AC-003.
- Patterns to mirror: `.claude/bin/repo_scan.py:379-421`, `.claude/bin/manifest_check.py:632-646`.
- Gotchas:
  - Read files with `encoding="utf-8", errors="replace"`; skip an `OSError`.
  - The file-name uniqueness counts `source_files()`' names.
  - A literal is matched as a plain substring, case-sensitive.
  - `pins_scan` imports only `core` and the standard library.
- Gotcha: `test_install`'s shipped-modules test fails until WP-02 adds `pins_scan` to `INSTALL_BIN`, and `test_lean` until WP-03: not regressions.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_cycle_zf.py -k ac_001 -k ac_003`.

#### WP-02 · validate and the wiring

- Wave: 2 (it runs WP-01's code).
- Depends on: WP-01.
- Files: `.claude/bin/manifest_check.py`, `.claude/bin/installer.py`.
- ACs: AC-002.
- Patterns to mirror: `.claude/bin/manifest_check.py:87-100`.
- Gotchas:
  - `manifest_check.py` may grow by 15 lines at most (limit 800); the import line and two calls are enough.
  - `test_lean.test_the_flow_stays_within_its_budget` is red from wave 1 until WP-03 updates the budget: not a regression.
- Validation:
  - `python3 -m unittest discover -s .claude/bin -p test_manifest_check.py`;
  - `python3 -m unittest discover -s .claude/bin -p test_cycle_zf.py -k ac_002`.

#### WP-03 · Docs

- Wave: 3.
- Files:
  - `.claude/commands/architect.md`;
  - `.claude/agents/plan-reviewer.md`;
  - `docs/how-it-works.md`;
  - `.claude/bin/upgrade.py`;
  - `.claude/flow-budget.json`;
  - `.claude/bin/test_definitions.py`.
- ACs: AC-004.
- Patterns to mirror: `.claude/commands/architect.md:60`, `.claude/commands/architect.md:232`.
- Edits:
  - **`architect.md`:**
    - the sweep line (60) says that `validate` lists the tests that name a changed non-code file or a declared literal (`pins:` errors), and that each one is assigned to a package or declared in `pins.untouched`;
    - a manifest bullet after `waivers` defines `pins` (`literals`, `untouched`).
  - **`test_definitions.py`:** `MANIFEST_FIELDS` gains `"pins"`, together with its bullet in `architect.md`.
  - **`plan-reviewer.md`:** check 15 reads validate's `pins:` errors and checks that `pins.literals` holds the old values the plan changes.
  - **`how-it-works.md`:** a paragraph on the scan.
  - **`NOTES["2.28.0"]`:** a line naming #242.
  - **`flow-budget.json`:** the values `test_lean.py` prints after every other edit, with a `why` naming #242.
- Validation:
  - `python3 -m unittest discover -s .claude/bin -p test_definitions.py`;
  - `python3 -m unittest discover -s .claude/bin -p test_lean.py`;
  - `python3 -m unittest discover -s .claude/bin -p test_cycle_zf.py -k ac_004`.

```json wp-manifest
{
  "maintainer": true,
  "stack": ["python"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(python3 .claude/bin/agentic.py quality)"],
  "acceptance": {"files": [".claude/bin/test_cycle_zf.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_zf.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": ["docs/assets/"], "codemap": null},
  "pins": {"untouched": [{"file": "acceptance/test_docs.py", "reason": "it checks that README links to docs/how-it-works.md; this plan adds a paragraph and keeps the file"}]},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [], "files": [".claude/bin/pins_scan.py"],
     "acs": ["AC-001", "AC-003"], "mirror": [".claude/bin/repo_scan.py:379-421", ".claude/bin/manifest_check.py:632-646"]},
    {"id": "WP-02", "wave": 2, "depends_on": ["WP-01"], "files": [".claude/bin/manifest_check.py", ".claude/bin/installer.py"],
     "acs": ["AC-002"], "mirror": [".claude/bin/manifest_check.py:87-100"]},
    {"id": "WP-03", "wave": 3, "depends_on": ["WP-02"], "files": [".claude/commands/architect.md", ".claude/agents/plan-reviewer.md", "docs/how-it-works.md", ".claude/bin/upgrade.py", ".claude/flow-budget.json", ".claude/bin/test_definitions.py"],
     "acs": ["AC-004"], "mirror": [".claude/commands/architect.md:60", ".claude/commands/architect.md:232"]}
  ]
}
```

## 9. Test strategy
- Pure tests of `pin_hits` with given texts.
- Temporary repos for `validate`.
- `test_cycle_zf.py` is written first.
- The plan is executed by hand by the maintainer, package by package in wave order.

## 10. Decisions

| Decision | Discarded | Why |
|---|---|---|
| Non-code files and declared literals (user's choice) | Files only | Labels, counts and ids were half of the field cases |
| Code files left out | Every file | A test that runs or imports a module is not a pin; the prototype gave 9 false hits for `agentic.py` |
| A bare file name only when unique | Always, or never | `README.md` would hit every test of every README; `architect.md` is read by name, not path |
| An error unless owned or declared (user's choice) | A warning | The cycles 30-34 stops came from hits nobody listed |
| Every test file (user's choice) | Only acceptance and QA | Old pins live in the project's own tests too |
| Acceptance- and QA-zone tests count as not owned | As owned by AT and QA | Old acceptance tests are where the runs stopped; the architect says who updates them |
| Only when references are checked | Always | A run's start validates without references and must stay fast |
| The scan in a new module | In `manifest_check.py` | It is at 785 of 800 lines |

## 11. Risks and open questions
- A large repository's tests are read once per `validate`: not measured beyond this repository's 36 test files.
- A literal too common (e.g. `ok`) is refused below 3 characters but can still be noisy at 3 or more; the architect picks distinctive ones.
- `SKIP_DIRS` hides `.claude/`: the flow's own tests are not scanned, in this repository or any other, and a `.claude/` file is matched by its path only.
- In-process `validate` calls (the flow's own tests) pay the scan only when the plan changes a non-code file or declares a literal.
- The `docs` zone is `docs/assets/` only: README and CHANGELOG are not touched; the maintainer runs this plan by hand.
- Rollback: install 2.27.5.

## Annex A · Conflict scan

| Pair | Shared contract | Conflict |
|---|---|---|
| WP-01 · WP-02 | `pins_errors`, `pins_shape_errors` | Fixed in section 6 |
| Waves 1-2 · existing tests | `test_install` (shipped modules) red until WP-02, `test_lean` (budget) red until WP-03 | Expected; listed in the gotchas |
| WP-03 · item 1's tests | `test_cycle_ze.py` checks `history.jsonl`, `first_run_ok_rate` and the notes' `255`/`256` | WP-03 adds text, never replaces it |

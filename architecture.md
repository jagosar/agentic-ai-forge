# Architecture: package D of #244, second part: failure paths named anywhere in a report reach attribution, implementers' concerns need a verdict with evidence, the review's read diffs documented (issues 310, 311, 307; agentic-flow 2.38.0)
Type: change · Size: standard

Executed by hand by the maintainer, tests first: each test of `test_cycle_zzf.py` fails on main 9f891fb and passes with the change.

## 1. Goal

Package D's two late items from xmm-next cycle 51, plus one documentation item from package E.

- **#310:** verification stopped with "no work package owns the failure". The failing test was a repo-wide check (AC-1598), which no package lists in its `acs`. Its report message named four files that WP-07 owned. The cause is in how a report becomes scan lines:
  - `scan_lines` builds one line per failing test from the **first line** of its message, cut to 200 characters (`reports._message`);
  - `with_positions` adds only `path:line` positions.
  - So a file named without a line number, later in the message, never reaches `attribute()`.
  - The fix: for a failing test that no package owns (nothing in its name matches a package's files or criteria), the repo paths named anywhere in its whole failure text are added as `at <path>` lines.
- **#311:** the implementers marked 7 of their own verdicts as doubtful (`DONE_WITH_CONCERNS`). The reviewer weighed and dropped them, and a hand audit later found 79 of 92 rows wrong. Each concern now needs a verdict from the Spec reviewer:
  - **confirmed**, and also reported as a finding;
  - or **dismissed**, with evidence: a `file:line` read, or a command and its output.
  - A concern left without a verdict with evidence becomes a `needs validation` item for a person.
- **#307:** the docs and `/implement`'s presentation step do not name `review.diffs_read` or the `review unread` pending item.

Reproduction on 9f891fb:
- **#310:** a JUnit report whose failing test `AC-1598 EveryServer` has the message `=== RUN …\n  next/internal/e2e/ported/c51g3/a_test.go fails` gives scan lines with no `next/internal/…` path. `attribute` then returns `{}`.
- **#311:** a review report with no verdict leaves the concern as a `concern` item, with no `needs validation` item. The review prompt asks for no `concern_verdicts`.
- **#307:** `implement.md` does not contain `diffs_read`.

## 2. Scope

### Included
- `reports.py`: `paths_in(text)`. `failure_positions(path, bare_for=())` adds the bare paths of the tests named in `bare_for`.
- `verification.scan_lines`: passes the failing tests no package owns as `bare_for`.
- **#311:**
  - Both engines list the concerns with ids, read `concern_verdicts` from the Spec review, and apply them with `concern_verdicts` / `concernVerdicts`.
  - The prompt: `CONCERNS_PROMPT` in `pipeline_parts.py` and its JS twin.
  - The reviewer schema (spec and JS) gets an optional `concern_verdicts`.
  - `reviewer.md` explains the verdicts.
  - The conformance scenario "concerns go to pending and to the reviewer" gets a dismissing verdict, so its pending stays `concern`. A new scenario covers a concern with no verdict.
  - `test_pipeline.py:740-745`: with the fake reviewers, which give no verdict, the concerns now show up as `needs validation` items of kind `concern`.
- **#307:** `implement.md`'s presentation step and `how-it-works.md`.
- `.claude/quality-baseline.json`: the JS `lines` allowance goes from 1460 to 1480 (the user's decision).
- The release files: `NOTES["2.38.0"]`, `plugin.json`, the budget.

### Excluded (non-goals)
- Bare paths for tests that a package already owns: the plan keeps their attribution as it is.
- A concern raised in a fix cycle after the last full review gets no review verdict, and becomes `needs validation` when the run ends (see section 6).
- #312, #300, #305: package E.

## 3. Stack
- Python 3.9+ standard library and `unittest`.
- Node 18+.
- See section 7.

## 4. Repository structure
```
.claude/bin/reports.py                WP-01  paths_in, failure_positions(bare_for)
.claude/bin/verification.py           WP-01  scan_lines passes the unowned failing tests
.claude/bin/pipeline_parts.py         WP-01  CONCERNS_PROMPT with ids, concern_verdicts, CONCERN_FACT, CONCERN_CHECK
.claude/bin/pipeline.py               WP-01  review(): ids in the prompt, verdicts applied; the pending view
.claude/bin/pipeline_repair.py        WP-01  UNREAD_KEYS gains concern_verdicts
.claude/workflows/agentic-implement.js WP-01 the same, REVIEW_SCHEMA.concern_verdicts
.claude/workflows/pipeline-spec.json  WP-01  schemas.reviewer.properties.concern_verdicts
.claude/agents/reviewer.md            WP-01  concern verdicts
.claude/bin/conformance.json          AT     done by the maintainer, tests first: the concerns scenario has a dismissing verdict; a new scenario with no verdict
.claude/bin/test_pipeline.py          WP-01  the installed-run concern test (lines 740-745) expects needs validation of kind concern
.claude/commands/implement.md         WP-01  diffs_read, review unread, concern verdicts
docs/how-it-works.md                  WP-01
.claude/bin/upgrade_notes.py          WP-01  NOTES["2.38.0"]
.claude-plugin/plugin.json            WP-01  2.38.0
.claude/flow-budget.json              WP-01  measured by test_lean.code_lines / prompt_bytes, with a why
.claude/quality-baseline.json         maintainer (outside the run)  agentic-implement.js lines 1460 -> 1480
.claude/bin/test_cycle_zzf.py         AT
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| A report's message: first line, 200 characters | `.claude/bin/reports.py:63-75` | `_one_line`, `_message` | read |
| The whole failure text and its positions | `.claude/bin/reports.py:120-162` | `positions_in`, `_case_text`, `failure_positions(path)` | read |
| Report scan lines | `.claude/bin/verification.py:377-400` | `scan_lines`, `with_positions(tests, positions, console)` adds `at <pos>`, at most `MAX_POSITION_LINES` (40) | read |
| Attribution | `.claude/bin/verification.py:476-494` | `attribute(manifest, lines)`: a package's file by path, or its `AC-NNN` in the text | read |
| Concerns (JS) | `.claude/workflows/agentic-implement.js:499-506` | `concernPending` also holds `tests not run` items (type `needs validation`); today the review prompt lists every item of the list (JS lines 1055-1056 and `.claude/bin/pipeline.py:507-508`): this plan narrows it to type `concern` on purpose | read |
| Concerns collected and sent (JS) | `.claude/workflows/agentic-implement.js:1053-1065` | the review prompt's `concerns` part | read |
| Concerns (Python) | `.claude/bin/pipeline.py:503-515` | `concern_pending`, `CONCERNS_PROMPT` | read |
| Concern items | `.claude/bin/pipeline_parts.py:129-130` | `CONCERNS_PROMPT`; `concern_item` at 230-232 | read |
| The pending view | `.claude/bin/pipeline.py:171-173` | `pending_now()` (JS `pendingNow`, lines 572-574) builds `run.pending` from the buckets; `stop()` (Python lines 87-89, JS 559-561) does not rebuild it | read |
| The unread re-read | `.claude/bin/pipeline_repair.py:63-80` | `read_unread` merges `UNREAD_KEYS` (line 26) from the re-read | read |
| Needs-validation items | `.claude/workflows/agentic-implement.js:496-497` | `needsItem(source, i)`: wp, file, line, kind, claim, fact, how_to_check | read |
| The reviewer schema | `.claude/workflows/agentic-implement.js:71-75`, `.claude/workflows/pipeline-spec.json` `schemas.reviewer` | The JS schema equals the spec's (test_workflow.mjs checks it) | read |
| Unread diffs | `.claude/workflows/agentic-implement.js:1035-1050` | `review unread` pending item (high), `review.diffs_read.{spec,standards}` | read |
| The presentation step | `.claude/commands/implement.md:55-90` | One bullet per result field | read |

## 5. Data model
No new data. Pending items gain `verdict` and `evidence` on a concern, and the `needs validation` item of kind `concern`.

## 6. Contracts between modules

```python
# reports.py
BARE_PATH_RE = re.compile(r"(?<![\w.\\/:-])((?:[\w.-]+[\\/])+[\w.-]*\w\.[A-Za-z]\w*)(?![\w.]|:\d|\(\d)")
#   a relative path with a directory and an extension, not part of a longer path or URL, not followed by a position
def paths_in(text):  # -> ["dir/file.ext", ...]: "/" for "\\", in order, without repeats
def failure_positions(path, bare_for=()):  # as before; a test whose name is in bare_for also gets paths_in of its
#   whole failure text, after its positions, without repeats
# verification.scan_lines(manifest, key, console): bare_for = the failing tests' names for which
#   attribute(manifest, [name]) is {} (no package's file or criterion in the name)
# pipeline_parts.py
CONCERN_FACT = "the review gave this concern no verdict with evidence"
CONCERN_CHECK = "check the package's work against the concern by hand"
def concerns_prompt(pending):  # -> "" when concern_ids(pending) is empty, else CONCERNS_PROMPT with them as compact JSON
def concern_ids(pending):  # -> [{"id": "C1", "wp", "problem"}, ...] for the items of type "concern" with no "verdict",
#   numbered in order
def concern_verdicts(pending, verdicts, findings=()):  # -> a new list; each item concern_ids lists, by its id:
#   verdict "confirmed" and a Spec finding on the concern's wp in findings -> the item plus "verdict": "confirmed";
#   verdict "dismissed" with a non-blank evidence -> the item plus "verdict": "dismissed", "evidence";
#   anything else -> {"type": "needs validation", "source": "reviewer", "wp", "file": None, "kind": "concern",
#   "claim": the concern's problem, "problem": the same, "fact": CONCERN_FACT, "how_to_check": CONCERN_CHECK}.
#   Other items are unchanged. verdicts that are not a list count as [].
```
- **The concerns prompt** (`CONCERNS_PROMPT`, the same text in JS):
  ```
  \nThe implementers finished with these concerns about the correctness of their own work, as JSON:\n{items}\nReturn a verdict for each one in concern_verdicts, by its id: confirmed (and report it as a finding with its severity) or dismissed, with evidence (a file:line you read, or a command you ran and its output). A concern you cannot settle either way gets no verdict: it goes to a person.
  ```
  `{items}` is `concern_ids(pending)` as compact JSON.
- **Engines, the review:** `{concerns}` is `concerns_prompt(concern_pending)` (JS `concernsPrompt(concernPending)`), so only type-`concern` items with no verdict are listed, and nothing is added when there is none. After the full review's Spec report, with the unread re-read already merged, one unconditional line: `concern_pending = concern_verdicts(concern_pending, spec_r.get("concern_verdicts"))` (with no unverdicted concern it changes nothing). JS `concernPending` is a `const`: replace its contents (`concernPending.splice(0, concernPending.length, ...concernVerdicts(concernPending, specR.concern_verdicts))`). For an id with several verdicts (the first report and the re-read), the last one wins, in both engines. Re-reviews do not apply verdicts.
- **Engines, the pending view:** `pending_now()` / `pendingNow()` list `concern_verdicts(concern_pending, [])` in place of `concern_pending`. A concern with no verdict yet when pending is built (one that came after the last full review) is listed as the `needs validation` item; the list itself keeps the concern, so a later review still sees it. `stop()` does not rebuild pending (`pipeline.py:87-89`, JS 559-561), so a run that stops before its first `pending_now()` records no concern, as today: out of scope (section 11).
- **The unread re-read:** `concern_verdicts` joins the merged keys: `UNREAD_KEYS` in `pipeline_repair.py:26` and the `both(...)` merge in JS `readUnread` (line 1045-1046), so the re-read's verdicts count too.
- **`scan_lines`:** the name given to `attribute(manifest, [name])` is `failed_tests`' `test["name"]`, the key `failure_positions` uses; `attribute` keeps its default `by_criteria=True` for every phase (a criterion in the name is ownership).
- **Schema:** `concern_verdicts: {type: array, items: {type: object, required: [id, verdict, evidence], properties: {id: string, verdict: {enum: [confirmed, dismissed]}, evidence: string}}}`, not required at the top.

## 7. Conventions
- No type annotations; standard library only.
- Lines up to 120 characters, functions up to 60 lines, files up to 800 lines, nesting up to 4.
- `verification.py` is at 800 lines: reword the 3-line docstring of `scan_lines` to 2 lines.
- `pipeline.py` is at 799 lines: the prompt's 2 lines become 1 (`concerns_prompt`), the verdicts add 1, and line 173 wraps (+1): 800. The new names are imported on line 30. The logic lives in `pipeline_parts.py` (298 lines).
- The JS allowance is 1480 + 30 lines; the maintainer raises it in `.claude/quality-baseline.json` before the work (done).
- JS literals equal their Python and spec texts.
- `docs/how-it-works.md` gets added text only.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · A path named anywhere in an unowned failure reaches attribution
  - Expected:
    - `paths_in` of the message plus `; see C:\repo\next\b.go:12, next/c.go:7, https://x.io/a.html and README` gives only `["next/internal/e2e/ported/c51g3/a_test.go"]`;
    - in a repo whose report has a failing `AC-1598 EveryServer` with that message, and WP-07 owns `next/internal/e2e/ported/c51g3/`, `verify` gives `suspects` with `WP-07`;
    - when the test's name holds a criterion of WP-01 (`AC-001 …`), the bare path adds nothing, and `WP-07` is not a suspect.
  - Must not:
    - add bare paths for an owned test;
    - add more than `MAX_POSITION_LINES` lines (`test_ac_001_bare_paths_share_the_position_budget`).
  - Check: `test_cycle_zzf.py`.
  - WP: WP-01

- AC-002 · A concern needs a verdict with evidence
  - Expected:
    - `concern_verdicts` on concerns C1, C2 and C3 with verdicts `confirmed`, `dismissed` with evidence `src/a.py:12 bounds it`, and `dismissed` with evidence `" "` gives two concerns with their verdicts, and one `needs validation` item of kind `concern` whose claim is C3's problem;
    - a `tests not run` item is unchanged;
    - the conformance scenario "a concern without a verdict goes to a person" ends `OK` with pending `["needs validation"]` in both engines;
    - "concerns go to pending and to the reviewer" keeps pending `["concern"]`;
    - the converted item keeps `problem`;
    - the review prompt holds `"id":"C1"` and `concern_verdicts`;
    - `reviewer.md` holds `concern_verdicts`;
    - the reviewer schema has an optional `concern_verdicts`, equal in the JS and the spec.
  - Must not:
    - drop a concern;
    - block the run with a concern item: no severity.
  - Check: `test_cycle_zzf.py`.
  - WP: WP-01

- AC-003 · The review's reads are presented
  - Expected:
    - `implement.md` holds `review.diffs_read`, `review unread` and `concern_verdicts`;
    - `how-it-works.md` holds `review.diffs_read`.
  - Must not: reword existing how-it-works text.
  - Check: `test_cycle_zzf.py`.
  - WP: WP-01

- AC-004 · Release 2.38.0
  - Expected:
    - `plugin.json` is 2.38.0;
    - `NOTES["2.38.0"]` names 310, 311 and 307.
  - Must not: put a version number in how-it-works.
  - Check: `test_cycle_zzf.py`.
  - WP: WP-01

### Work packages

#### WP-01 · Unowned failures attributed by their whole text, concern verdicts, the review's reads documented
- Wave: 1. Files: section 4. ACs: AC-001 .. AC-004.
- Patterns to mirror: `.claude/bin/reports.py:120-162`, `.claude/bin/pipeline_parts.py:230-232`.
- Gotchas:
  - `verification.py` is at 800 lines;
  - the two engines must produce the same pending items;
  - the reviewer's report from the unread re-read is merged before the verdicts are applied.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_cycle_zzf.py`, and the full verify.

```json wp-manifest
{
  "maintainer": true,
  "flow_version": "2.37.0",
  "stack": ["python", "typescript"],
  "allow_bash": ["Bash(python3 -m unittest:*)"],
  "acceptance": {"files": [".claude/bin/test_cycle_zzf.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_zzf.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": [], "codemap": null},
  "pins": {"literals": ["2.37.0", "leave it out if the code is right"], "untouched": [{"file": "acceptance/test_docs.py", "reason": "it checks only that README links docs/how-it-works.md, which stays"}, {"file": "bench/acceptance/test_acceptance_bench.py", "reason": "it reads the version from plugin.json, whatever it is"}, {"file": "bench/test_bench.py", "reason": "it writes its own plugin.json in a temp dir"}]},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [],
     "files": [".claude/bin/reports.py", ".claude/bin/verification.py", ".claude/bin/pipeline_parts.py", ".claude/bin/pipeline.py", ".claude/bin/pipeline_repair.py", ".claude/workflows/agentic-implement.js", ".claude/workflows/pipeline-spec.json", ".claude/agents/reviewer.md", ".claude/bin/conformance.json", ".claude/bin/test_pipeline.py", ".claude/commands/implement.md", "docs/how-it-works.md", ".claude/bin/upgrade_notes.py", ".claude-plugin/plugin.json", ".claude/flow-budget.json"],
     "acs": ["AC-001", "AC-002", "AC-003", "AC-004"], "mirror": [".claude/bin/reports.py:120-162", ".claude/bin/pipeline_parts.py:230-232"]}
  ]
}
```

## 9. Test strategy
- Acceptance: `test_cycle_zzf.py` (written first), and the conformance scenarios, which both engines run (`test_pipeline.py` compares them).
- The full `agentic.py verify`.

## 10. Decisions

| Decision | Discarded | Why |
|---|---|---|
| #310: bare paths only for a failing test that no package owns | For every failing test | An owned test already has its owner. A file named in its message (a fixture, an expected path) would add owners that did not break it. |
| #310: a bare path needs a directory and an extension (decided without asking) | Any file name | `a.go` alone would match words and messages too often. |
| #311: a verdict with evidence; no verdict means `needs validation` (user's choice) | Every concern to a person | The reviewer settles most of them, and a person sees only the doubtful ones. |
| #311: the verdicts come from the full review's Spec axis only | Re-reviews too | A re-review judges findings by fingerprint, not concerns. A later concern goes to a person at the end. |
| #311: ids `C1…` in the prompt | Matching by text | The reviewer may paraphrase the concern. |
| #311: unverdicted concerns shown as `needs validation` in the pending view | A conversion at each run end | Python records pending at six places and JS at others; one view gives both engines the same items wherever pending is built. |
| #311: the review lists only type-`concern` items | Every item of the list, `tests not run` included | Those already go to a person; a verdict on them means nothing. |
| #307 joins this release (user's choice) | Package E | Documentation only. |
| JS allowance +20 (user's choice) | Moving code out | As in 2.34.0 and 2.35.0. |

## 11. Risks and open questions
- #310: a message that names a file only by its base name (no directory) is still not attributed.
- #310: in a security phase with a report, a bare path line counts as a finding line, because security reads paths. Reports on security are not known to be in use; not measured.
- #311: a run that stops before any `pending_now()` call (for example verification with no owner, before the review) records no concern item at all, as in 2.37.0; the implementers' reports in `work_packages` still hold them.
- #311: pending recorded between the review and the verdicts (`pipeline_repair.py:71`, JS 1077) lists a dismissed concern as `needs validation` if the run stops right there (the reviewer wrote outside its zone). Both engines do the same.
- #311: the verdict depends on the reviewer filling `concern_verdicts`. Without it, every concern goes to a person, which is the safe side.
- `docs/architecture/0094-package-d-concerns.md` is the maintainer's archive copy of this plan.
- Code review (fixed):
  - a path at the end of a sentence (`…a_test.go.`) is found;
  - an `at <path>` line the flow adds is never a failure line, even with `errors` or `fail` in the path (`reports.AT_ONLY_RE`);
  - the JS prompt inserts the concerns with a function, so `$&` in a concern stays as written;
  - `confirmed` counts only with a Spec finding on the concern's package (`findings` argument), else the concern goes to a person.
- Rollback: install 2.37.0.

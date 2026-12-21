# Architecture: package E of #244: acceptance and QA test repairs next to the fix cycle, the review split into groups of packages, the docs skip reason recorded, failure-path verdicts traced (issues 315, 317, 316, 318; agentic-flow 2.39.0)
Type: change · Size: standard

Executed by hand by the maintainer, tests first: each test of `test_cycle_zzg.py` fails on main 978d4c7 and passes with the change.

## 1. Goal

Four gaps from xmm-next cycle 52, the first run on 2.37.0.

- **#315:** verification put 3 acceptance files in `at_suspects`, with 4 lint findings. Nothing went back to the test-author, because other packages were suspects for other failures. The AT and QA test repairs run only when **no** package is a suspect (`agentic-implement.js:1370-1372`, `pipeline.py:659-662`). The lint and security findings in both zones' tests are now repaired **next to** the package fix cycle, and the cycle's own verification checks everything once. A test that fails, instead, waits for that verification: the package's defect may be what fails it.
- **#317:** one reviewer per axis does not read a large plan. In c52 the Spec reviewer skipped WP-08 to WP-12 of 13 packages even after the re-read, and the Standards reviewer read none. When the package diffs exceed 4 packages or 1500 lines, each axis now runs one call per **group of packages**, in parallel:
  - each group gets only its diffs and its packages' concerns;
  - the unread re-read runs per group;
  - the reports merge as one per axis.
- **#316:** docs were skipped with no reason, because the run's only blockers were `review unread` items. The result now records `docs: {"skipped": "<reason>"}`. The rule for when docs run does not change.
- **#318:** the #302 failure-path check leaves no trace.
  - The Spec reviewer now returns `failure_paths`, one verdict per external read it saw.
  - `open-stage review` counts, per package diff, the added lines that read from outside the process.
  - When some exist and no verdict was recorded, a non-blocking `failure paths not recorded` item goes to pending.

Reproduction on 978d4c7:
- **#315:** a verification with a package suspect and `at_suspects` runs the fix cycle with no test-author call.
- **#317:** a review of 6 package diffs makes one Spec call and one Standards call.
- **#316:** a run that ends `REVIEW` on a `review unread` item has `docs: null`.
- **#318:** the review index has no `reads`, and the reviewer schema has no `failure_paths`.

## 2. Scope

### Included
- **#315, both engines:** the side repairs before the fix cycle.
  - `side_findings` and `close_refused` in `pipeline_parts.py`; `SIDES`, `SIDE_REPAIR`, `RepairMixin.side_repairs` and `most_groups` in `pipeline_repair.py`, called from `failed_verification`; `cycle_cost` in `pipeline.py`.
  - JS: `sideFindings`, `SIDES`, `SIDE_REPAIR`, `sideRepairs`, `cycleCost`, `mostGroups`.
- **#317, both engines:**
  - `review_calls`, `review_groups`, `group_suffix`, `merge_reviews` and `concerns_prompt(pending, wps)` in `pipeline_parts.py`;
  - the full review moves from `pipeline.py` to `pipeline_repair.py` (`RepairMixin.review`), to make room;
  - JS: `reviewGroups`, `groupSuffix`, `mergeReviews`;
  - the spec's prompt templates do not change: the group text is appended to the rendered prompt;
  - `reviewer.md` and `standards-reviewer.md` say what a grouped call reviews.
- **#316:** `findings.docs_skip_reason`, JS `docsSkipReason`, and `run.docs = {"skipped": reason}`.
- **#318:**
  - `stage.write_review_diffs` adds `reads` to each index entry (`READ_CALL_RE`);
  - `failure_path_item` in `pipeline_parts.py`, JS `failurePathItem`;
  - the reviewer schema gets an optional `failure_paths`;
  - `run.review.failure_paths`;
  - `reviewer.md`.
- **Conformance:** new scenarios, written by the maintainer, tests first:
  - a package suspect with AT suspects;
  - a package suspect with a lint finding in a QA test;
  - a grouped review;
  - a docs skip;
  - failure paths not recorded;
  - a failing acceptance test that waits for the fix;
  - the side repair once per run;
  - a side repair that does not fit the budget;
  - a grouped re-read with a concern.
- `implement.md` presents `docs.skipped`, `review.failure_paths` and the new item. `how-it-works.md` gets added text.
- `.claude/quality-baseline.json`: the JS allowance goes from 1480 to 1600 lines (the user's decision, done by the maintainer).
- The release: `NOTES["2.39.0"]`, `plugin.json`, the budget.

### Excluded (non-goals)
- Letting docs run when the only blockers are `review unread` items (the user's choice: record the reason only).
- Grouping the re-review. It covers the fixed packages only.
- Choosing the group thresholds from usage data: 4 packages and 1500 lines are not measured. c45 failed with 8 packages; nothing smaller has been observed to fail.

## 3. Stack
- Python 3.9+ standard library and `unittest`.
- Node 18+.

## 4. Repository structure
```
.claude/bin/pipeline_parts.py         WP-01  review_groups, group_suffix, merge_reviews, concerns_prompt(wps), failure_path_item
.claude/bin/pipeline_repair.py        WP-01  review (moved from pipeline.py, grouped), side_repairs, docs_now, most_groups
.claude/bin/pipeline.py               WP-01  review removed (now in the mixin); failed_verification calls side_repairs; docs skip
.claude/bin/findings.py               WP-01  docs_skip_reason
.claude/bin/stage.py                  WP-01  READ_CALL_RE, reads in the review index
.claude/workflows/agentic-implement.js WP-01 the same in JS
.claude/workflows/pipeline-spec.json  WP-01  failure_paths in the reviewer schema
.claude/agents/reviewer.md            WP-01  grouped calls, failure_paths
.claude/agents/standards-reviewer.md  WP-01  grouped calls
.claude/commands/implement.md         WP-01  docs.skipped, review.failure_paths, failure paths not recorded
docs/how-it-works.md                  WP-01
.claude/bin/upgrade_notes.py          WP-01  NOTES["2.39.0"]
.claude-plugin/plugin.json            WP-01  2.39.0
.claude/flow-budget.json              WP-01  measured by test_lean, with a why
.claude/bin/conformance.json          maintainer (outside the run)  the new scenarios (written)
.claude/bin/test_pipeline.py          maintainer (outside the run)  docs_skipped in the scenario summary (written)
.claude/bin/test_workflow.mjs         maintainer (outside the run)  the same key (written)
.claude/bin/test_cycle_zzg.py         AT
.claude/quality-baseline.json         maintainer (outside the run)  JS lines 1480 -> 1600
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| The failed verification | `.claude/bin/pipeline.py:638-671` | `if not defects:` QA then AT repair; else the fix cycle (JS `failedVerification` at 1342-1380) | read |
| The AT repair | `.claude/bin/pipeline_repair.py:260-287` | once per run, `fits_qa_repair`, open, test-author, close `--expect green --fix`, then `full_verify` (JS `repairAtTests`, 1309-1327) | read |
| The QA repair | `.claude/bin/pipeline_repair.py:230-258` | once per run; its implementation defects run a fix cycle, else `full_verify` (JS `repairQaTests`, 1278-1300) | read |
| The full review | `.claude/bin/pipeline.py:504-547` | two reports in parallel, `read_unread`, verdicts, record per axis (JS `fullReview`, 1075-1130) | read |
| The unread re-read | `.claude/bin/pipeline_repair.py:63-86` | per axis over all diffs; `UNREAD_KEYS` merged (JS `readUnread`, 1062-1073) | read |
| The review index | `.claude/bin/stage.py:555-573` | `write_review_diffs`: `{wp, path, lines}` per package diff; `open-stage review` returns it as `diffs` (line 458) | read |
| Concerns prompt | `.claude/bin/pipeline_parts.py:243-253` | `concern_ids`, `concerns_prompt(pending)` (design 0094); `CONCERNS_PROMPT` at 129-133 | read |
| Close of the acceptance stage | `.claude/bin/stage.py:495-510` | without `--expect`, `close-stage acceptance` checks ownership and states only; with `--expect green --fix` it runs this run's acceptance files | read |
| Function allowances | `.claude/quality-baseline.json:108-111` | `Pipeline.judge` 73 lines (measures 72), JS `runAfterPlan` 128 (measures 128) | read |
| docs rule | `.claude/bin/findings.py:80-84` | `docs_safe` (JS `docsSafe`, 196-197); the run end at `.claude/bin/pipeline.py:715-730` (JS 1485-1500) | read |
| Reviewer prompts | `.claude/workflows/pipeline-spec.json:22-30` | `prompts.reviewer`, `prompts.standards_reviewer`; JS literals equal them | read |

## 5. Data model
- Review index entry: `{wp, path, lines, reads}`.
- `run.review.failure_paths`: `[{read, verdict, file, line?}]`, of the last full review. A scoped re-review replaces `run.review`, so it copies the list from the review before it.
- `run.docs`: `{"skipped": "<reason>"}` when the plan has docs and the run reaches its end after QA without running them (`pipeline.py:715-730`). A run that ends earlier keeps `docs: null`. When the QA close itself then fails, the stopped run may carry `skipped` too: harmless, its `failed_stage` is `qa`.
- A new pending type, `failure paths not recorded`, with no severity.

## 6. Contracts between modules

```python
# pipeline_parts.py
REVIEW_GROUP_WPS, REVIEW_GROUP_LINES = 4, 1500
def review_groups(diffs, most=None):  # -> list of lists of index entries, in order. The next entry starts a new group
#   when the current one already holds REVIEW_GROUP_WPS entries, or when it is not empty and the entry would take its
#   lines past REVIEW_GROUP_LINES (so an entry over the limit sits alone). No diffs -> [[]]. most: the groups the budget
#   pays for (most_groups); more than that are joined into contiguous groups of ceil(len(diffs) / most) entries.
GROUP_PROMPT = ("\nThis review is split by package: review only {wps} in this call, and read their diffs: {paths}. "
                "Other calls cover the other packages.")
def group_suffix(groups, group):  # "" when len(groups) == 1; else GROUP_PROMPT with {wps} and {paths} as compact
#   JSON arrays (the group's wp ids and diff paths), and, for the first group, UNOWNED_PROMPT: it also reviews the
#   changed files no package owns
def merge_reviews(reports):  # one report: the first's keys, with findings, diffs_read, needs_validation,
#   concern_verdicts and failure_paths concatenated in group order; status "FAIL" when any is
def concerns_prompt(pending, wps=None):  # as before; with wps, only the concerns of those packages, ids still
#   numbered over every open concern, so they are unique across groups. The engines give group 1 also the concerns
#   of packages that have no diff, so every concern is shown once (JS concernsPrompt(pending, wps))
def failure_path_item(groups, reports):  # {"type": "failure paths not recorded", "source": "reviewer", "reads": n,
#   "problem": ...} when n > 0; n sums the reads of the groups whose own Spec report has no failure_paths, so one
#   group's verdicts never hide another's missing ones; else None. An entry without "reads" counts 0.
def side_findings(found):  # {"files", "lines"} or None: the lines that start with "lint: " or "security: " and match no
#   lint_scan.MISSING_SYMBOL_RE (the package's code owes a missing symbol), and the suspects' files they name ("\\" as "/")
def close_refused(output):  # True when a close-stage found writes outside the zone or any of OTHER_CLOSE_FAILURES
# findings.py
def docs_skip_reason(impl_defects, qa_status, pending, blocking):  # the first that holds:
#   "QA blocker" when qa_status == "BLOCKER";
#   "open implementation defects: <wp ids>" for impl defects that are not reflex;
#   "blocking pending: <types>" for pending items that block and are not reflex.
#   The ids and types are sorted, unique and joined with ", ".
#   None when docs_safe would be True.
# stage.py
READ_CALL_RE  # an added diff line (starts with "+", not "+++") that calls out of the process: subprocess\.,
#   Popen(, exec.Command(, execFile(, spawn(, execSync(, "ssh" or 'ssh' or "adb" or 'adb' as a quoted argument,
#   requests.(get|post|put|delete|request)(, urlopen(, http.(Get|Post|NewRequest)(, fetch(, axios., Invoke-WebRequest,
#   Invoke-RestMethod, Start-Process, net.Dial(. An import line alone does not count.
# write_review_diffs: each entry gains "reads": the count of such lines
# pipeline_repair.py (RepairMixin)
def review(self, post):  # moved from pipeline.py, with the groups
def side_repairs(self, verification, eligible):  # -> a stop, or None. For QA, then for AT (SIDES): when side_findings of
#   its suspects is not None, the zone was not side-repaired in this run, and cycle_cost(eligible) + 1 fits the calls left:
#   open its stage, call its agent with SIDE_REPAIR (label "<agent> (lint repair)"), close it with no --expect, and record
#   it in qa_test_repairs / at_test_repairs. A close that is lost or close_refused stops the run with SIDE_REFUSED,
#   whatever the agent reported. The once-per-run repairs of failing tests (repair_qa_tests, repair_at_tests) do not
#   change and stay available for the verification after the fix.
def most_groups(self):  # None without max_agent_calls; else max(1, (calls left - QA - docs) // 2)
# pipeline.py: cycle_cost(defects) is the "needed" of budget_for_cycle, extracted; while no review has run, the
#   reviewers count is review_calls(len(plan["wave_of"])). budget_at_start and fits_repair count the first review the
#   same way, in place of their literal 2
# pipeline_parts.py: review_calls(packages) = 2 * ceil(packages / REVIEW_GROUP_WPS), at least 2
```

**Engines, the side repairs (#315).** In `failed_verification` / `failedVerification`, when `defects` is not empty:
1. `eligible = split_by_limit(defects)` and `run.pending`, as today. When nothing is eligible the run ends, with no side repair.
2. `side_repairs(run.verification, eligible)`; a stop ends the run.
3. Then `scope_next` and the fix cycle, as today. No `full_verify` runs in between.

**Where the new code goes (function allowances).** `Pipeline.judge` and JS `runAfterPlan` are at their line allowance. The docs decision becomes one call there, `docs = self.docs_now(impl, qa)` / `const docs = docsNow(open, qa.status)`. That helper lives in `RepairMixin` (JS: beside `docsSafe`'s callers, outside `runAfterPlan`). It decides with `docs_safe` as today, and sets `run.docs = {"skipped": ...}` when the plan has docs and they do not run. The moved `review` stays under 60 lines because the grouped calls and re-reads go into a helper, `_first_reviews(post, callers)` (JS `firstReviews`). It returns the merged Spec and Standards reports, or a stop.

**Engines, the grouped review (#317).** `groups = review_groups(diffs)`, where `diffs` is the `open-stage review` JSON's `diffs` (`post[1]`).
- **Prompts.** Group `g` gets today's rendered prompt of each axis, plus `group_suffix(groups, g)` appended at the end. The spec templates gain no placeholder, because `launch.run_review` and the bench scenarios render them too. The Spec prompt's concerns are `concerns_prompt(pending, wps of g)`.
- **Calls.**
  - Every group of both axes runs in one parallel batch, in this order: Spec group 1..N, then Standards group 1..N. The re-reads keep the same order.
  - Labels:
    - with one group: `reviewer` and `standards-reviewer`, as today;
    - with several: `reviewer (group N)` and `standards-reviewer (group N)`, numbered from 1.
  - A missing report stops the run with today's text.
- **Re-read and merge.** `unread_pending` / `unreadPending` is reset once, before all groups. Then each group and axis calls `_read_unread(report, label, agent_type, group_diff_paths, group_prompt)`, whose JS twin is `readUnread(r, agentType, schema, groupDiffs, first, label)`. It reads only that group's diffs. Its call's label is the group label plus ` (unread diffs)`, and a pending item names that group's diffs. Then each axis merges with `merge_reviews`, and `run.pending = pending_now()` is set once. The rest of the review is unchanged: concern verdicts, verifiers, the record and `diffs_read`. The failure-path item is appended after the reset and before `run.pending` is set. `UNREAD_KEYS` and the JS merge in `readUnread` gain `failure_paths`, so verdicts given in the re-read count.
- **One group:** the prompts, labels and calls are exactly today's.

**Engines, the docs skip (#316).** At the run's end (`pipeline.py:715-730`, JS 1485-1500), when `plan.docs` is set and docs do not run: `run.docs = {"skipped": docs_skip_reason(impl, qa.status, run.pending, blocking)}`.

**Engines, failure paths (#318).**
- After the merge, `run.review.failure_paths = spec.failure_paths || []`.
- `item = failure_path_item(groups, reports)`. If there is one, it goes to `unread_pending` / `unreadPending`, the review-coverage bucket that every full review resets.

**Schema** (spec and JS): `failure_paths: {type: array, items: {type: object, required: [read, verdict, file], properties: {read: string, verdict: string, file: string, line: integer}}}`, not required.

## 7. Conventions
- No type annotations; standard library only.
- Lines up to 120 characters, functions up to 60 lines, files up to 800 lines, nesting up to 4.
- `pipeline.py` is at 800 lines. Moving `review` out frees about 40 lines.
- The JS allowance is 1600 + 30 lines, already raised; the file is at 1510. Its `long_lines` allowance stays 64, already used up: new JS lines are at most 120 characters.
- JS literals equal the spec and Python texts.
- `how-it-works.md` gets added text only.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · The AT and QA test repairs run next to the package fix cycle
  - Expected:
    - the conformance scenario "an acceptance-file finding beside a package defect goes to the test-author in the same fix" has, in both engines:
      - the gates `open-stage acceptance` and `close-stage acceptance AT=done@1 --fix` (no `--expect`) before the fix wave;
      - a test-author prompt that holds `Lint or security findings` and only the lint line;
      - an agent call `test-author:test-author (lint repair)`;
      - `at_test_repairs` with its files;
      - `fix_cycles` 1;
      - result `OK`.
    - "a QA-test finding beside a package defect goes to QA in the same fix" (a lint line, with a Windows path) runs a call `qa:qa (lint repair)`, one fix cycle, and ends `OK`;
    - `side_findings` gives None for a missing symbol, a `tests:` line or a line that names no file of the zone;
    - `close_refused` sees `OUTSIDE OWNERSHIP` and `CONTENT NOT ALLOWED`;
    - "a failing acceptance test beside a package defect waits for the fix" makes no test-author call before the fix; the repair of old tests runs after it;
    - "a side repair that would starve the fix cycle is skipped" (`max_agent_calls` 9) makes no repair, and its fix cycle runs;
    - "the side repair of acceptance tests runs once per run" has one `at_test_repairs` entry over two fix cycles.
  - Must not:
    - run `full_verify` between the side repairs and the fix cycle;
    - repeat a repair already made in the run.
  - Check: `test_cycle_zzg.py`.
  - WP: WP-01

- AC-002 · A large review is split into groups of packages
  - Expected:
    - `review_groups` gives 2 groups for 6 entries of 100 lines (4 + 2), and 4 groups for `[1000, 600, 2000, 10]` lines (`[1000]`, `[600]`, `[2000]`, `[10]`);
    - `group_suffix` is `""` for one group;
    - `merge_reviews` concatenates the findings of 2 reports;
    - the scenario "a review of six packages is split in two groups" makes the calls `reviewer (group 1)`, `reviewer (group 2)`, `standards-reviewer (group 1)` and `standards-reviewer (group 2)`, with prompts that name only their group's packages, in both engines;
    - the scenario "a grouped review re-reads only its group's diffs" (6 diffs, none of WP-01, which has a concern) shows the concern in group 1 only, and makes one re-read, `reviewer (group 2) (unread diffs)`, that names only WP-06's and WP-07's diffs;
    - 4 entries of 1000 lines with `most` 2 give 2 groups of 2; only the first group's suffix names the files of no package;
    - `review_calls` gives 2 for 3 packages and 8 for 13;
    - the existing scenarios keep the labels `reviewer` and `standards-reviewer`.
  - Must not:
    - change the prompts of a one-group review;
    - drop the findings of any group.
  - Check: `test_cycle_zzg.py`.
  - WP: WP-01

- AC-003 · A docs skip records its reason
  - Expected:
    - `docs_skip_reason` gives `"blocking pending: review unread"` for a pending `review unread` item, `"QA blocker"` for a QA BLOCKER, and None when `docs_safe` holds;
    - the scenario "docs skipped on review coverage record why" ends `REVIEW` with `docs` `{"skipped": "blocking pending: review unread"}` in both engines.
  - Must not: run docs in that case.
  - Check: `test_cycle_zzg.py`.
  - WP: WP-01

- AC-004 · The failure-path check leaves a trace
  - Expected:
    - in a repo with a package diff that adds `subprocess.run(["ssh", "x"])`, the review index entry has `reads` 1;
    - `failure_path_item` with reads 2 and no `failure_paths` gives the item; with one verdict, or with entries that have no `reads`, it gives None; with a verdict in group 1 only, it counts group 2's reads;
    - `failure_paths` is one of `UNREAD_KEYS`;
    - the scenario "failure paths not recorded" has that pending item and ends `OK` (non-blocking);
    - `reviewer.md` holds `failure_paths`;
    - the reviewer schema has an optional `failure_paths`, the same in JS and the spec.
  - Must not: block the run.
  - Check: `test_cycle_zzg.py`.
  - WP: WP-01

- AC-005 · Release 2.39.0
  - Expected:
    - `plugin.json` is 2.39.0;
    - `NOTES["2.39.0"]` names 315, 317, 316 and 318;
    - `implement.md` holds `docs.skipped` and `review.failure_paths`.
  - Check: `test_cycle_zzg.py`.
  - WP: WP-01

### Work packages

#### WP-01 · Side repairs, grouped review, docs skip reason, failure-path trace
- Wave: 1. Files: section 4. ACs: AC-001 .. AC-005.
- Patterns to mirror: `.claude/bin/pipeline_repair.py:230-287`, `.claude/bin/pipeline_parts.py:243-253`.
- Gotchas:
  - `pipeline.py` is at 800 lines;
  - both engines must make the same calls in the same order;
  - the side repairs record `at_test_repairs` / `qa_test_repairs` as today.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_cycle_zzg.py`, and the full verify.

```json wp-manifest
{
  "maintainer": true,
  "flow_version": "2.38.0",
  "stack": ["python", "typescript"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(node .claude/bin/test_workflow.mjs:*)"],
  "acceptance": {"files": [".claude/bin/test_cycle_zzg.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_zzg.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": [], "codemap": null},
  "pins": {"literals": ["2.38.0"], "untouched": [{"file": "acceptance/test_docs.py", "reason": "it checks only that README links docs/how-it-works.md, which stays"}, {"file": "bench/acceptance/test_acceptance_bench.py", "reason": "it reads the version from plugin.json, whatever it is"}, {"file": "bench/test_bench.py", "reason": "it writes its own plugin.json in a temp dir"}]},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [],
     "files": [".claude/bin/pipeline_parts.py", ".claude/bin/pipeline_repair.py", ".claude/bin/pipeline.py", ".claude/bin/findings.py", ".claude/bin/stage.py", ".claude/workflows/agentic-implement.js", ".claude/workflows/pipeline-spec.json", ".claude/agents/reviewer.md", ".claude/agents/standards-reviewer.md", ".claude/commands/implement.md", "docs/how-it-works.md", ".claude/bin/upgrade_notes.py", ".claude-plugin/plugin.json", ".claude/flow-budget.json"],
     "acs": ["AC-001", "AC-002", "AC-003", "AC-004", "AC-005"], "mirror": [".claude/bin/pipeline_repair.py:230-287", ".claude/bin/pipeline_parts.py:243-253"]}
  ]
}
```

## 9. Test strategy
- Acceptance: `test_cycle_zzg.py`, written first, and the new conformance scenarios, which both engines run (`test_pipeline.py` compares them).
- The full `agentic.py verify`.

## 10. Decisions

| Decision | Discarded | Why |
|---|---|---|
| #315: side repairs before the fix cycle, one verify after both (as the issue proposes) | A separate verify per repair | The zones are disjoint, and the cycle's own verification checks both. |
| #317: groups on both axes (user's choice) | Spec only | In c52 the Standards reviewer read none of the 13 diffs. |
| #317: at most 4 packages and 1500 lines per group (user's choice) | Measured thresholds | Not measured; the constants are named so the values can change. |
| #317: one group keeps today's prompts and labels | Always label groups | No change for small plans, and the existing conformance scenarios stand. |
| #317: the group text is appended to the prompt | A `{group}` placeholder | `run-review` and the bench render the same templates and would print it. |
| #315: side repairs only after `split_by_limit`, and only when the cycle still fits the budget | Repairing first | A repair must not spend the calls the fix cycle needs. |
| #316: record the reason only (user's choice) | Docs run on review-coverage blockers | Docs would describe code the review did not read. |
| #318: a deterministic scan decides whether verdicts were due (user's choice) | Trusting an empty list | An empty list cannot tell "no reads" from "not applied". |
| #318: the item goes in the review-coverage bucket | A new bucket | Every full review resets that bucket, so the item follows the latest review. |
| The full review moves to `pipeline_repair.py` | Splitting `pipeline.py` otherwise | `pipeline.py` is at 800 lines, and the mixin already holds the review's re-read. |
| JS allowance +120 (user's choice) | Moving JS code | The workflow is one script. |

## 11. Risks and open questions
- #317: more reviewer calls on large plans, up to 2 per group. `usage` shows the cost.
- #317: a finding that spans two groups is reported from each side, or from neither.
- #318: `READ_CALL_RE` is a list. A read written another way is not counted, and a match in a comment is counted.
- #317: under a tight `max_agent_calls`, joined groups can again be too large to be read whole; the unread check still holds the run from `OK`.
- #315: QA's failing tests are not repaired beside a package defect, only its lint findings (the issue asked for both): the package's defect may be what fails them, and QA's one repair would be spent on it.
- Code review (fixed): QA's side repair covered failing tests and could spend QA's only repair, or reopen a test left red on purpose; a split review left unowned files to nobody; the failure-path item looked at the merged report only; the test-author could be sent a missing symbol; long diffs could split past the budget; a BLOCKED side repair hid forbidden changes; a defect out of budget never left pending (that bucket is gone).
- `docs/architecture/0095-package-e.md` is the maintainer's archive copy of this plan.
- Rollback: install 2.38.0.

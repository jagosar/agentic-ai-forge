# Architecture: the split findings of #244's package I and the cost of the review: a blocked part of a split finding is handed over to the package that can fix it, and the review's groups and calls are recorded (issues 332, 334, 324; agentic-flow 2.42.0)
Type: fix · Size: standard

Executed by hand by the maintainer, tests first: each test of `test_cycle_zzk.py` fails on release/2.42 a470a4e, except those that guard what already works. It ships in the same version as design 0098, which is not released yet.

## 1. Goal
- **#332:** in a fix wave, a package answered `BLOCKED` to its part of a split finding, whose fix belonged to another package of a later wave, and the run stopped before that wave. (a) A finding whose `fix` names files is split by those, not by the files its evidence mentions. (b) A `BLOCKED` part is handed over to a sibling part's package, and the run goes on.
- **#334 (the user's decision: "solo medir"):** the result and the receipt say how many groups the review had, how large, and how many agent calls it took. The thresholds do not change.
- **#324, a fault of 2.41.0:** a test that failed before the run counted as a regression when the line shown held an id or a date. A later line replaces the first one only when it names a test.

## 2. Scope

### Included
- `findings.py`, `pipeline_parts.py`, `pipeline.py`, `pipeline_repair.py` and `agentic-implement.js` (#332, #334).
- `receipt.py`; `reports.py` and `verification.py` (#324).
- Texts: `implement.md`, `how-it-works.md`; the notes of 2.42.0; the budget.

### Excluded (non-goals)
- Handing over what is not a split part: a finding given to one package stops the run when it is `BLOCKED`, as today.
- A new kind of blocker ("other package"): any `BLOCKED` of a split part counts, but `acceptance` and `flaky`, which have their own meaning.
- #333, the stale build of a fix wave: it was planned here and taken out (section 10).
- Changing the size or the number of the review groups (#334).

## 3. Stack
Python 3.9+ standard library and `unittest`; Node 18+.

## 4. Repository structure
```
.claude/bin/findings.py                WP-01  split_by_owner
.claude/bin/pipeline_parts.py          WP-01  handed_over, wave_states
.claude/bin/pipeline.py                WP-01  launch_wave, fix_cycle, re_review, review_stage
.claude/bin/pipeline_repair.py         WP-01  _first_reviews records the groups
.claude/workflows/agentic-implement.js WP-01  the same in JS
.claude/bin/receipt.py                 WP-01  handed over, the review's groups and calls
.claude/bin/reports.py                 WP-01  _message, known_lines, NAMED_RE, MESSAGE_FORM
.claude/bin/verification.py            WP-01  message_form
.claude/bin/test_cycle_zzi.py          maintainer (outside the run)  the tests of #324
.claude/commands/implement.md          WP-01  handed_over, review_cost
docs/how-it-works.md                   WP-01
.claude/bin/upgrade_notes.py           WP-01  more notes in "2.42.0"
.claude/flow-budget.json               WP-01  measured by test_lean
.claude/bin/test_cycle_zzk.py          AT
.claude/bin/conformance.json           maintainer (outside the run)  new scenarios
.claude/bin/test_pipeline.py           maintainer (outside the run)  handed_over, review_cost in the summary; a verdict per finding
.claude/bin/test_workflow.mjs          maintainer (outside the run)  the same
.claude/bin/test_owner_split.py        maintainer (outside the run)  one test pins the split by evidence beside a fix that names files
.claude/flow-history.json              maintainer (last commit)
docs/architecture/0099-split-parts.md    maintainer (archive copy), with its row in docs/architecture/README.md
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| Who gets a part | `.claude/bin/findings.py:235-270` | the packages that own a path of `file`, or whose files `evidence` or `fix` name (JS 287-324) | read |
| A part | `.claude/bin/findings.py:273-287` | `split_from` holds the original's fingerprint; the original keeps its own | read |
| The states of a wave | `.claude/bin/pipeline_parts.py:168-181` | BLOCKED is `blocker` unless flaky (JS `waveStates`) | read |
| A wave's launch and close | `.claude/bin/pipeline.py:329-363` | `defects_by_wp` holds the whole cycle's defects, not only this wave's | read |
| The stop | `.claude/bin/pipeline.py:415-420` | a close that is not good ends the run (JS 811-816) | read |
| A fix cycle | `.claude/bin/pipeline.py:431-457` | | read |
| The groups | `.claude/bin/pipeline_repair.py:122-148` | `groups` of `{"wp", "path", "lines"}` | read |

## 5. Data model
- `run.handed_over`: `[{"wp", "to": [packages], "findings": [fingerprints], "fix_cycle", "blocker"}]`, one per package and cycle; `blocker` is the report's.
- `run.review_cost`: `{"groups": [{"wps": n, "lines": n}], "calls": n}`. `groups` is the full review's, one entry even when it is not split (`{"wps": 0, "lines": 0}` with no diffs), `[]` before any review. `calls` counts every agent call made inside `review_stage` (JS `reviewStage`): reviewers, unread diffs asked again, verifiers and re-reviews; not the test-file repair after it.

## 6. Contracts between modules

```python
# findings.py
def split_by_owner(findings, owners, root):  # same signature. The text searched for OTHER packages' files is `fix` when
#   it names a file of any package (the finding's own too), else `evidence`, as when a fix says "one named constant" and
#   only the evidence says where. A path of `file` counts as today. The original's `scope` is searched in both, as today
# pipeline_parts.py
def handed_over(by_wp, wp_ids, reports, gone):  # {wp: sorted packages} of the packages of this wave whose BLOCKED does not stop
#   the run. by_wp: the cycle's defects per package; gone: the packages of the cycle's earlier waves whose report was not DONE. A package
#   qualifies when its report is BLOCKED, its blocker's `in` is neither "acceptance" nor "flaky" (with evidence or not), and EVERY defect
#   it was given has a `split_from` and a sibling in by_wp: a defect of another package whose `split_from` or
#   `fingerprint` is that value. The sibling's package is not in `gone` and, when it is in this wave, its report is DONE
#   or DONE_WITH_CONCERNS. Each defect takes the first such package in id order
def wave_states(wp_ids, reports, fix_count=None, handed=()):  # a package in `handed` is "done"
# reports.py
NAMED_RE  # a line that names what failed: "--- FAIL", "FAIL" as a word, "FAILED <test>", "ERROR: <test> (", "ERROR <file>.py", "[-]", a cross, "panic:"
MESSAGE_FORM = 3  # written with a baseline's phase read from a report; another form is compared phase by phase
def _message(node):  # the first line when it holds a marker (MARKER_RE) or no later line names a failure; else the
#   first line that names one, without pytest's " - <message>"
def known_lines(path):  # one line per line that names a failure
# receipt.py: risks["handed_over"], the list of the result; metrics review_groups, review_group_lines, review_calls (None
#   without review_cost)
```

**Hand-over, both engines.** In a fix wave, after the reports are in, `handed_over` is asked. Its packages close as `done` and are added to `run.handed_over`. The cycle's `gone` gains every package of the wave whose report is not DONE or DONE_WITH_CONCERNS (handed over or flaky), so no later part goes to it. A wave with any other blocker stops as today. The re-review does not change: the reviewer judges the part in its own files, as every scoped finding, and what it does not call ADDRESSED stays open. The next cycle gives it out again; alone, it has no sibling, and a `BLOCKED` stops the run as today.

## 7. Conventions
No type annotations; lines up to 120 characters, functions up to 60 lines, files up to 800. `agentic-implement.js` stays within 1630 lines and 64 long lines, and `runAfterPlan` within its allowance: it is at 1629, so make room first. The engines' texts are identical.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · A finding is split by the files its fix names
  - Expected: with `fix` naming only its own file and `evidence` naming one of WP-02, no part for WP-02. With `fix` naming a file of WP-03 and `evidence` one of WP-02, one part, WP-03's. With a `fix` that names no file, the parts come from the evidence, as today. A path of `file` always gives its part.
  - Must not: change a finding that is not split today.
  - Check: `test_cycle_zzk.py`; both engines through the scenarios.
  - WP: WP-01

- AC-002 · A blocked part is handed over
  - Expected, in both engines:
    - "a blocked split part is handed over to its sibling": WP-01 (wave 1) is `BLOCKED` on its part, WP-03 (wave 2) fixes the original; the run ends `OK`, with one fix cycle and `handed_over` from WP-01 to WP-03;
    - "a handed over part the reviewer keeps open stops the run": the re-review says NOT_ADDRESSED of the part and ADDRESSED of the original; the second cycle gives it to WP-01 alone, which is `BLOCKED` again: stops at fix wave 1;
    - "a blocked split part whose sibling is blocked too stops the run": stops at fix wave 2;
    - "a split part blocked by the acceptance tests stops the run": stops at fix wave 1.
  - Must not: hand over a package that also got a defect of its own; end `OK` with any part the reviewer did not call ADDRESSED.
  - Check: `test_cycle_zzk.py`, `test_pipeline.py`.
  - WP: WP-01

- AC-003 · The review's cost is recorded
  - Expected: "a review of six packages is split in two groups" gives `groups` of 4 and 2 packages with their lines, and `calls` 4; a run whose finding is verified and re-reviewed counts those calls too. The receipt's metrics give `review_groups` (the number), `review_group_lines` (the list) and `review_calls`.
  - Must not: change a group.
  - Check: `test_cycle_zzk.py`, `test_pipeline.py`.
  - WP: WP-01

- AC-004 · Release
  - Expected: the notes of 2.42.0 name `#332` and `#334` besides those of design 0098, each with its prefix; `version-check` passes.
  - Must not: name a version in how-it-works.
  - Check: `test_cycle_zzk.py`.
  - WP: WP-01

- AC-005 · An old failure whose values change is not new
  - Expected: a case that fails at baseline with "order total is wrong" and "expected id 7 but got a81f-1700000001", and later with another id, is a pre-existing failure. A new "--- FAIL: TestNew" inside a case that already failed is still a regression.
  - Must not: hide a new failure that a line names.
  - Check: `test_cycle_zzi.py`.
  - WP: WP-01

### Work packages

#### WP-01 · Package I
- Wave: 1. Files: section 4. ACs: AC-001 .. AC-005.
- Patterns to mirror: `.claude/bin/pipeline_parts.py:155-181`, `.claude/bin/findings.py:235-287`.
- Gotchas:
  - a package handed over keeps its `BLOCKED` report in `run.work_packages`;
  - `pipeline.py` is at 774 of 800 lines: the new logic goes in `pipeline_parts.py`;
  - `launch_wave` is called with the whole cycle's defects: only the wave's packages have reports.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_cycle_zzk.py`, `test_pipeline.py`, `node .claude/bin/test_workflow.mjs`, and the full verify.

```json wp-manifest
{
  "maintainer": true,
  "flow_version": "2.42.0",
  "stack": ["python", "typescript"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(node .claude/bin/test_workflow.mjs:*)"],
  "acceptance": {"files": [".claude/bin/test_cycle_zzk.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_zzk.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": [], "codemap": null},
  "pins": {"literals": [], "untouched": [{"file": "acceptance/test_docs.py", "reason": "it checks links, headings and lengths of the guides; how-it-works only gains text"}]},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [],
     "files": [".claude/bin/findings.py", ".claude/bin/pipeline_parts.py", ".claude/bin/pipeline.py", ".claude/bin/pipeline_repair.py", ".claude/workflows/agentic-implement.js", ".claude/bin/receipt.py", ".claude/bin/reports.py", ".claude/bin/verification.py", ".claude/commands/implement.md", "docs/how-it-works.md", ".claude/bin/upgrade_notes.py", ".claude/flow-budget.json"],
     "acs": ["AC-001", "AC-002", "AC-003", "AC-004", "AC-005"], "mirror": [".claude/bin/pipeline_parts.py:155-181", ".claude/bin/findings.py:235-287"]}
  ]
}
```

## 9. Test strategy
`test_cycle_zzk.py` and the conformance scenarios first; `test_pipeline.py` compares both engines; then every suite.

## 10. Decisions
| Decision | Discarded | Why |
|---|---|---|
| #332: the evidence counts only when the fix names no file | Never reading the evidence (the issue's proposal) | The case of #141 is a constant repeated in two files whose fix says "one named constant": only the evidence names them. Without it that finding would go to one package, and no sibling would exist to hand it over to. |
| #332: a part is handed over whatever its blocker says | A new blocker kind | The agent does not know the finding was split; the siblings are a fact the engine has. |
| #332: the reviewer alone closes a part | Closing it with its sibling | Reviewer's finding: a constant repeated in two files would end `OK` with one of them unfixed. |
| #332: `handed_over` is a record of the result, not a pending item | A pending item | Nobody has to act: if the sibling does not fix it, the finding itself ends in pending. |
| #333 left out of this version | Shipping it | Four plan reviews and two code reviews kept finding serious cases; the last one: a build whose generated files were up to date passes for one that writes nothing git sees, and then stops the run. The work is on the branch `wip/333-rebuild`. |
| #334: measure (user's choice) | A cap of 5 groups | About 20 of the 40 calls were verifiers, which follow the findings, not the groups. |
| Same version as design 0098 (user's choice) | A patch of its own | One release a day. |

## 11. Risks and open questions
- #324: a first line that itself holds a changing value looks new, as before 2.41.0. A report with one case per command whose inner runner prints its failures in a form `NAMED_RE` does not know shows its first line again.
- #332: a fix that names one file by its path and another only by its name gives no part to the second one's package.
- #334: `calls` counts what the engines launch; the tokens are in the usage record.
- Rollback: install 2.41.0.

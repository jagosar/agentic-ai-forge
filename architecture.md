# Architecture: an acceptance test that is wrong no longer stops a fix wave, and the receipt counts the verifications that ran (issues 338 and 339; agentic-flow 2.45.1)
Type: fix · Size: standard

Executed by hand by the maintainer, tests first: each test of `test_cycle_zzo.py` fails on main 140576d, except those that guard what already works.

## 1. Goal
- **#338:** in a fix wave a package answered `BLOCKED` with `blocker.in: "acceptance"`: the test itself was wrong, and it may not edit it. The run stopped before the review and QA, and the person finished by hand. In an implement wave the flow already sends such a case to the test-author. From now on it does so in a fix cycle too, once per cycle, and the verification that follows every fix decides.
- **#339:** the receipt counted two verifications of a run that made one. It adds one to the failed ones, as if a good one always followed; a run that stops in the fix after a failed verification has none. It will count those the engines recorded.

Reproduction: `test_pipeline.run_scenario` on "a fix wave blocked by the acceptance tests is not repaired", main 140576d, gives `REVIEW`, `fix wave 1`, "the fix ended with blockers or writes outside ownership", with no reviewer and no QA; its `verifications` are `{"mode": "full", "full": 1, "scoped": 0}`, and `receipt.build_receipt` of that record, with its one failure, says 2.

## 2. Scope

### Included
- Both engines: the repair in a fix cycle. The receipt's count.
- The texts that say "never in a fix wave"; the notes; the budget.

### Excluded (non-goals)
- Relaunching the package after the repair: the verification, and the re-review of its defect, say whether anything is left, and the next cycle gives it out.
- The repair in implement waves, of old tests (`at_test_repairs`) and of confirmed findings: they stay as they are.
- An audit of the repaired test: no repair has one today.
- #333.

## 3. Stack
Python 3.9+ standard library and `unittest`; Node 18+.

## 4. Repository structure
```
.claude/bin/pipeline_repair.py         WP-01  repair_acceptance split; the repair of a fix cycle
.claude/bin/pipeline.py                WP-01  launch_wave marks them; run_waves repairs before the verify; fix_cycle starts clean
.claude/bin/pipeline_parts.py          WP-01  tests_blocked
.claude/workflows/agentic-implement.js WP-01  the same in JS
.claude/bin/receipt.py                 WP-01  the count of verifications
.claude/commands/implement.md          WP-01  acceptance_repairs in a fix cycle
docs/how-it-works.md                   WP-01  the glossary entry
.claude/bin/upgrade_notes.py           WP-01  the notes of 2.45.1
.claude-plugin/plugin.json             WP-01  version
.claude/flow-budget.json               WP-01  measured by test_lean, with its why
.claude/bin/test_cycle_zzo.py          AT
.claude/bin/conformance.json           maintainer (outside the run)  one scenario changes its end, and new ones
.claude/bin/test_acceptance_v222.py    maintainer (outside the run)  its case of a fix wave now needs a budget that does not pay
.claude/bin/test_cycle_i.py            maintainer (outside the run)  the same scenario
.claude/bin/test_cycle_zzk.py          maintainer (outside the run)  a split part blocked by the tests goes on
.claude/bin/test_receipt.py            maintainer (outside the run)  the count of a record that has none
.claude/flow-history.json              maintainer (last commit)
docs/architecture/0104-fix-wave-tests.md   maintainer (archive copy), with its row in docs/architecture/README.md
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| The repair of an implement wave | `.claude/bin/pipeline_repair.py:167-216` | open the acceptance stage, the test-author, close it, relaunch the blocked (JS 840-878) | read |
| A wave's launch and its marks | `.claude/bin/pipeline.py:330-363` | a handed over package is marked `done` (JS 711-743) | read |
| The waves of a cycle | `.claude/bin/pipeline.py:391-433` | the close carries the next open; after the last one, `verify_tail` (JS 791-830) | read |
| A fix cycle | `.claude/bin/pipeline.py:435-459` | it empties `not_done` before its waves | read |
| The marks | `.claude/bin/pipeline_parts.py:195-207` | a flaky claim and a handed over package close as `done` | read |
| Why it was left out | `docs/architecture/0032-rules-in-briefs.md:426` | "a fix wave has its own cap and history" | read |
| The fixer is already told | `.claude/workflows/agentic-implement.js:428-433` | the fix prompt carries the same sentence on `blocker.in "acceptance"` | read |
| Tests that pin the stop | `.claude/bin/test_acceptance_v222.py:189-200`, `.claude/bin/test_cycle_i.py:59-63`, `.claude/bin/test_cycle_zzk.py:69-78` | they change with the behaviour | read |
| The count | `.claude/bin/receipt.py:103-127` | `len(verification_failures) + 1` | read |
| What the engines record | `.claude/bin/pipeline_repair.py:480-487` | `verifications` counts, full and scoped, each verification that answered | read |

## 5. Data model
An entry of `acceptance_repairs` made in a fix cycle: `{"wave", "wps", "test_author", "fix_cycle"}`. `wave` is the last of the cycle. The entries of implement waves have no `fix_cycle`, as today.

## 6. Contracts between modules

```python
# pipeline_parts.py
def tests_blocked(wp_ids, reports):  # sorted packages whose report is BLOCKED with blocker.in "acceptance", whatever the others
#   answered. acceptance_blocked, of the implement waves, uses it
# pipeline_repair.py (RepairMixin)
def await_tests(self, wp_ids, reports):  # in a fix wave: the packages of tests_blocked, added to self.awaiting_tests and given
#   back. launch_wave marks them "done"
def repair_tests(self, wave, wps, where, fix_cycle=None):  # the common part of both repairs: opens the acceptance stage, asks the
#   test-author with each package's blocker, closes the stage and records it. {"stopped"} when any of it fails, else None. The stage it records is
#   "acceptance repair (wave N)" in both cases; it does not touch repaired_waves, which is of the implement waves
def repair_after_fixes(self, wave, defects):  # None when nothing waits; else empties self.awaiting_tests and gives {"stopped"} when
#   the budget does not pay, or repair_tests' answer. defects: the cycle's, by package
# receipt.py
def _verifications(result):  # full + scoped of result["verifications"]; without that record, the failures plus one, as today
```

**In a fix cycle.**
1. `fix_cycle` empties `awaiting_tests`.
2. `launch_wave`: a package in `await_tests` closes as `done`, like a handed over one. Any other blocker in the wave still closes it as failed, and the run stops as today: writes outside ownership too.
3. After the close of the cycle's **last** wave, and before `verify_tail`, `repair_after_fixes`: one call to the test-author for all the packages that wait. A later wave of the cycle is not held by them.
4. When the acceptance stage cannot be opened, the run stops at `fix wave N` with "the acceptance stage could not be reopened to repair the tests". When the test-author does not answer `DONE`, or the close of the acceptance stage fails, the run stops at `fix wave N` with "the test-author could not repair the acceptance tests", the text it has in an implement wave (code `acceptance-not-repaired`).
5. When the run already had its review, each of those packages gets a pending item (`repaired_item`: `needs validation`, from the test-author, kind `repaired test`): the re-review and QA read the packages' diffs, not this one. Before the first review there is none: the full review comes later.
6. Then the verification runs, as after any fix. A test still red, or a defect the re-review does not call ADDRESSED, goes to the next cycle or to the person, within the cap of cycles.

The package keeps its `BLOCKED` report and is not "done" for a sibling's part (`not_done`), as today.

**The budget** (`max_agent_calls`) is looked at once, in `repair_after_fixes`, when every package of the cycle has been called: it has to pay for the test-author and for what `cycle_cost` counts after the packages (the reviewers this cycle's findings need, QA and the documentation). When it does not, the run stops at `fix wave N` with the text of today, "the fix ended with blockers or writes outside ownership".

**The texts are the same in both engines:** the prompt is `test_author_repair`, unchanged, with `wave` the last of the cycle.

## 7. Conventions
No type annotations; lines up to 120 characters, functions up to 60 lines, files up to 800. `agentic-implement.js` stays within 1630 lines and 64 long lines: it is at 1629, so make room first. `how-it-works.md` names no version. The prompt bytes do not rise.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · A wrong acceptance test is repaired in a fix cycle
  - Expected, in both engines:
    - "a fix wave blocked by the acceptance tests is repaired": the close is `WP-02=done@1 --fix`; then the acceptance stage opens, the test-author repairs and it closes; then the verification passes and the run ends `OK` with its review and QA; `acceptance_repairs` has the entry with `fix_cycle` 1; WP-02 is called once in the cycle.
    - Two packages of two waves of the same cycle, both blocked so: one call to the test-author, after the last wave, with both blockers.
    - A split part blocked by the tests goes on in the same way.
  - Must not: launch the package again in that cycle; repair before the last wave has closed.
  - Check: `test_cycle_zzo.py`, `test_pipeline.py`, `test_workflow.mjs`.
  - WP: WP-01

- AC-002 · What it does not cover stops as today
  - Expected: a package with another blocker beside it, writes outside ownership, and a budget one call short stop at the fix wave; with that call more, a cycle of two waves is repaired. A package that waits in wave 1 while wave 2 stops on another blocker stops too. They end with the text of today, no call to the test-author and `acceptance_repairs` empty. A test-author that answers `BLOCKER`, or whose close fails, stops with "could not repair". A second cycle blocked again gets its own repair, and the cap of cycles ends it.
  - Must not: end `OK` with a red test or a defect nobody called ADDRESSED; change an implement wave.
  - Check: `test_cycle_zzo.py`, `test_acceptance_v222.py`.
  - WP: WP-01

- AC-003 · The receipt counts what ran
  - Expected: a run with one failed verification that stopped in its fix wave says 1; one with a full and a scoped one says 2; one stopped before any says 0; a record with no count says the failures plus one.
  - Must not: count a verification that gave no answer.
  - Check: `test_cycle_zzo.py`, `test_receipt.py`.
  - WP: WP-01

- AC-004 · Texts and release
  - Expected: `implement.md` says "the wave, the packages and the test-author's status; with `fix_cycle`, after the fixes of that cycle, whose packages are not relaunched. At most one per wave, or per fix cycle", and how-it-works the same in its entry; the notes of 2.45.1 are all `fix:` and name `#338` and `#339`; `version-check` passes.
  - Must not: raise the prompt bytes.
  - Check: `test_cycle_zzo.py`, `test_lean.py`.
  - WP: WP-01

### Work packages

#### WP-01 · The repair and the count
- Wave: 1. Files: section 4. ACs: AC-001 .. AC-004.
- Patterns to mirror: `.claude/bin/pipeline_repair.py:167-204`, `.claude/bin/pipeline_repair.py:322-330`.
- Gotchas:
  - a stop for the budget comes after the wave closed the package as `done@N`: its report is still `BLOCKED`, and that is what the person reads;
  - two scenarios change their name with their end: "a fix wave blocked by the acceptance tests is repaired" and "a split part blocked by the acceptance tests goes on"; the tests that looked for a stop use "a repair in a fix cycle that does not fit the budget stops";
  - `implement.md` pays for its sentence in the same bullet;
  - `awaiting_tests` is filled in `launch_wave`, before the close: if that close fails the run stops and nothing is repaired;
  - the simulators of the conformance accept any close: a scenario that must stop needs its `gate_fail`;
  - `repair_acceptance` calls `launch_wave` with no defects: `await_tests` applies only with defects;
  - `test_cycle_zp.py:42-45` asks for "once per wave" in the glossary entry and "At most one per wave" in `implement.md`, and `test_acceptance_v222.py:222` for a single line with `acceptance_repairs` there: the texts keep them;
  - the report in `run.work_packages` is what `repair_tests` reads the blockers from.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_cycle_zzo.py`, the same with `test_pipeline.py`, `node .claude/bin/test_workflow.mjs`, and the full verify.

```json wp-manifest
{
  "maintainer": true,
  "flow_version": "2.45.0",
  "stack": ["python", "typescript"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(node .claude/bin/test_workflow.mjs:*)"],
  "acceptance": {"files": [".claude/bin/test_cycle_zzo.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_zzo.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": [], "codemap": null},
  "pins": {"literals": [], "untouched": [
    {"file": "acceptance/test_docs.py", "reason": "it checks headings, links and lengths; how-it-works changes one entry"},
    {"file": "bench/acceptance/test_acceptance_bench.py", "reason": "it reads the version from plugin.json"},
    {"file": "bench/test_bench.py", "reason": "it writes a plugin.json of its own in a temporary folder"}]},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [],
     "files": [".claude/bin/pipeline_repair.py", ".claude/bin/pipeline.py", ".claude/bin/pipeline_parts.py", ".claude/workflows/agentic-implement.js", ".claude/bin/receipt.py", ".claude/commands/implement.md", "docs/how-it-works.md", ".claude/bin/upgrade_notes.py", ".claude-plugin/plugin.json", ".claude/flow-budget.json"],
     "acs": ["AC-001", "AC-002", "AC-003", "AC-004"], "mirror": [".claude/bin/pipeline_repair.py:167-204", ".claude/bin/pipeline_repair.py:322-330"]}
  ]
}
```

## 9. Test strategy
`test_cycle_zzo.py` and the conformance scenarios first; `test_pipeline.py` compares both engines; then every suite, those of `bench` too, by hand.

## 10. Decisions
| Decision | Discarded | Why |
|---|---|---|
| #338 is reversed from design 0032: a fix cycle repairs too | Leaving it out | The reason was the cap and the history of a fix wave: without a relaunch, no attempt is added and no diff is written twice. |
| No relaunch | As in an implement wave | The package said its part is done; the verification and the re-review check it. A second launch in the same attempt would overwrite the diff the reviewer reads. |
| A pending item for a test repaired after the review (found by the code review) | Giving its diff to the re-review and QA | It would change the prompts of both and QA's `kept` mode for a rare case; the person who approves the commit can read one diff. |
| One repair per cycle, after its last wave | One per wave | A test-author call and a stage less, and the later waves do not wait. |
| #339: read the engines' count | Not adding one when the run stopped | The engines already count every verification that answers. |
| A PATCH (user's choice of scope) | 2.46.0 | Only fixes, and one of them stops the runs of a consumer. |

## 11. Risks and open questions
- A test-author that weakens the test passes the verification. After the first review no judge reads that change, so a person has to: the pending item says so. It does not hold the run.
- #339's cause comes from reading the code: the run's record was not available. If the field record has a `verifications` of its own that says 1, the receipt will say 1.
- With `scoped_until_final` the verification after the repair is a scoped one, and the full one comes at the end.
- Rollback: install 2.45.0.

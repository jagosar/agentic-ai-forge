# Architecture: the test-author fixes the confirmed findings on its own files (issue 176; agentic-flow 2.24.8)
Type: fix · Size: standard

## 1. Goal

In cycles 21 and 26 of the xmm-test-tool nightly, a confirmed review finding on a test-author file had no package owner. The file was in the acceptance zone. The finding became a `no WP` pending item and the run ended in `REVIEW`.

After this change, both engines check right after the review and before QA (a clean-context re-review then checks the fix against its diff). When a confirmed Standards or Spec finding names a file of the acceptance zone and no package, the engine reopens the acceptance stage, once per run. The test-author fixes those findings and the stage closes with the whole acceptance suite green (`--expect green`). QA then judges the repaired tests, and the findings no longer stop the run.

If the test-author cannot fix them, they stay `no WP` pending items, as today. If its fix leaves the acceptance tests red, the run stops with that reason.

## 2. Scope

### Included

- Both engines: the test-file repair after the review, once per run, within the budget.
- `pipeline-plan` gives the acceptance zone (`at_files`).
- A new prompt `test_author_findings` in the spec, and its JS twin.
- The result's `test_file_repairs`.
- `pipeline.py` sits at 796 of its 800 allowed lines, so the existing acceptance repair moves to a new module `pipeline_repair.py` (a mixin class), next to the new one. Its behaviour does not change.
- Release 2.24.8.

### Excluded (non-goals)

- Findings on files that belong to no zone at all, such as a root README: they stay `no WP`.
- Issue 180 and the enhancements, which need a design decision with the user.

## 3. Stack

Python 3.9+ (standard library only) and the Node.js the CI uses for `test_workflow.mjs`.

- Unit and acceptance: `python3 -m unittest discover -s .claude/bin -p "test_*.py"`
- The workflow: `node .claude/bin/test_workflow.mjs`
- Quality limits: `python3 .claude/bin/agentic.py quality`

## 4. Repository structure

```
.claude/bin/pipeline_repair.py           WP-01  new: RepairMixin (repair_acceptance, fits_repair moved; repair_test_files)
.claude/bin/pipeline.py                  WP-01  Pipeline(RepairMixin); the call after the review; the run's test_file_repairs
.claude/bin/launch.py                    WP-01  pipeline-plan gives at_files
.claude/bin/installer.py                 WP-01  INSTALL_BIN gains pipeline_repair
.claude/workflows/pipeline-spec.json     WP-01  the prompt test_author_findings
.claude/workflows/agentic-implement.js   WP-01  repairTestFiles, the same rules
.claude/bin/conformance.json             WP-01  plan.at_files; three scenarios (Annex B)
.claude/bin/test_pipeline.py             WP-01  test_file_repairs in summarize
.claude/bin/test_workflow.mjs            WP-01  test_file_repairs in the --dump summary
.claude/bin/stage.py                     WP-01  write_fix_diffs reads entities, so AT's diff is written
docs/how-it-works.md                     WP-02
.claude-plugin/plugin.json               WP-02  2.24.8
.claude/bin/upgrade.py                   WP-02  NOTES["2.24.8"]
.claude/flow-budget.json                 WP-02
.claude/bin/test_acceptance_v222.py      WP-02  its version pin (line 229)
.claude/bin/test_cycle_f.py              AT     the acceptance tests of this design
.claude/quality-baseline.json            by hand: agentic-implement.js's stored lines, before wave 1 (section 11)
.claude/flow-history.json                by hand, last commit
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| The acceptance repair, once per run (`self.repaired`), and its budget check | `.claude/bin/pipeline.py:409-449`, `.claude/workflows/agentic-implement.js:673-714` | Moved into `RepairMixin` with the same behaviour; its three lines over 120 characters (414, 436, 439) are rewrapped, since a new file has no long-line allowance | read |
| `close_review` closes the review and opens QA's stage in one call, before `judge` sees the findings | `.claude/bin/pipeline.py:609-616`, `.claude/workflows/agentic-implement.js:905-915` | The repair reopens QA afterwards | read |
| `judge` takes the review's confirmed findings, then QA; a finding whose `wp` is not a package becomes `no WP` | `.claude/bin/pipeline.py:684-710`, `.claude/workflows/agentic-implement.js:1080-1095` | The repair runs between `review_stage` and `qa_stage` | read |
| `owned(findings, owners, root)` names a finding by the zone that owns its first path; JS `ownedBy` and `ownerOf` | `.claude/bin/findings.py:267-290`, `.claude/workflows/agentic-implement.js:210-222` | Called with `{"AT": at_files}` to pick the acceptance files | read |
| `pipeline_plan` builds the plan JSON (`owners`, `root`); `at_entity` falls back to `["acceptance/"]` even with no `acceptance` section | `.claude/bin/launch.py:689-706`, `.claude/bin/core.py:254-257` | Gains `at_files`: `at_entity(manifest)["files"]` when `at_entity(manifest)["command"]` is set, else `[]` | read |
| `close-stage ... --expect green` runs the whole acceptance command and fails unless it passes; `--fix` with `ID=state@N` writes `runs/<ID>.fix-<N>.diff`, but `write_fix_diffs` only reads packages' files (`wps`) | `.claude/bin/stage.py:325-372`, `.claude/bin/stage.py:384-405` | `write_fix_diffs` reads `entities(manifest)` so the test-author's diff is written too | read |
| `re_review` calls each axis with the `re_review` prompt, the fingerprints and the fix diffs, by `RE_REVIEW_SCHEMA` | `.claude/bin/pipeline.py:556-595` | The test-file re-review reuses that call form | read |
| Prompts live in `pipeline-spec.json` for the Python engine; the JS writes the same text inline | `.claude/workflows/pipeline-spec.json`, `.claude/workflows/agentic-implement.js:693-697` | `test_author_findings` goes in both, word for word | read |
| The run's initial keys, the conformance summaries and the keys both engines must agree on | `.claude/bin/pipeline.py:69-74`, `.claude/workflows/agentic-implement.js:386`, `.claude/bin/test_pipeline.py:170-182`, `.claude/bin/test_pipeline.py:238-242`, `.claude/bin/test_workflow.mjs:600-620` | Gain `test_file_repairs` | read |
| `INSTALL_BIN` lists the shipped modules | `.claude/bin/installer.py:18-21` | Add `pipeline_repair` | read |
| `pipeline.py` at 796 lines (limit 800), `Pipeline.judge` at about 67 lines against a stored 73; `agentic-implement.js` at 1124 lines against 1130 (stored 1100) | `.claude/quality-baseline.json:54-57` | The mixin frees room; the call in `judge` stays within 6 lines; the JS stored size is raised by hand | read |

## 5. Data model

```
plan (pipeline-plan JSON) gains: "at_files": ["acceptance/"]   # [] when the manifest has no acceptance command
result gains: "test_file_repairs": [{"findings": 1, "test_author": "DONE", "addressed": 1}]   # [] when none ran
```

The prompt `test_author_findings` (spec and JS, the same text):

```
"Fix these confirmed review findings on your acceptance files (your brief is {brief}), as JSON:\n{findings}\nFix only what each finding names, in your zone. Do not weaken what a criterion checks and do not touch production code. Run the acceptance command before you report: it must pass."
```
(one string: the only line breaks are the two `\n`). `{findings}` is the compacted list of the original findings, as the reviewer confirmed them (not the copies `owned()` relabels).

## 6. Contracts between modules

### C1 · RepairMixin (WP-01, `pipeline_repair.py`)

```python
class RepairMixin:
    def repair_acceptance(self, wave, wp_ids, output)   # moved from Pipeline, unchanged
    def fits_repair(self, wave, blocked)                # moved, unchanged
    def repair_test_files(self, confirmed)              # -> {"confirmed": [...]} or {"stopped": result}
```

`repair_test_files(confirmed)`:
1. Return `{"confirmed": confirmed}` unchanged when any of these holds:
   - the plan has no `at_files`;
   - the repair already ran in this run (`self.test_files_repaired`);
   - no candidate is found: the candidates are the confirmed findings whose `wp` is not a package, `owned(candidates, {"AT": at_files}, root)` names `AT`;
   - the budget does not pay for 1 test-author call, one re-review call per axis with AT findings, QA and the docs call (counted like `fits_repair` when `max_agent_calls` is set).
2. Otherwise set `self.test_files_repaired = True` and run `seq_retry(["open-stage acceptance"], "open-stage acceptance")`. If it fails: stop at `review` with `the acceptance stage could not be reopened to fix its findings`.
3. Call `test-author` with the label `test-author (findings)` and the prompt `test_author_findings` (`brief("AT")`, the AT findings compacted).
4. Close the stage:
   - `close-stage acceptance AT=done@1 --expect green --fix` when the status is `DONE` (`--fix` writes the test-author's diff, `runs/AT.fix-1.diff`);
   - `close-stage acceptance AT=blocker` otherwise.
5. Append `{"stage": "acceptance findings", "ok": ok(close), "check": close and close["output"]}` to `run["stages"]`, on every path, as `repair_acceptance` does. When the status is `DONE` and the close failed, stop at `review` with `the test-author's fix did not pass the close of the acceptance stage (see stages)` (the close fails on red acceptance tests or on writes outside the zone).
6. Re-review (only when the status is `DONE` and the close passed), with a clean context, following the issue-176 decision as revised by the user:
   - run `seq(["open-stage review"], "open-stage review")`; if it fails, stop at `review` with `the review stage could not be opened`;
   - for each axis (`spec`, `standards`) with AT findings, call `REVIEW_SOURCES[axis]` with label `"<source> (test files)"`, the prompt `re_review`, `findings` = that axis's AT findings compacted, `diffs` = `.claude/state/runs/AT.fix-1.diff`, `rules` as in `re_review`, entity `REVIEW`, schema `RE_REVIEW_SCHEMA`; the calls run in parallel;
   - a finding whose fingerprint gets `ADDRESSED` leaves `confirmed`; any other verdict, or a missing report, keeps it (it becomes a `no WP` pending item); a report's `new_findings` go to `new_pending`, as in `re_review`;
   - close with `seq(["close-stage review REVIEW=<fail if any AT finding kept, else pass>", "open-stage qa"], "close-stage review")`; if the close fails, stop at `review` with `files changed during the review stage (the reviewer must not write)`.
7. When there was no re-review (status not `DONE`), reopen QA alone: `seq_retry(["open-stage qa"], "open-stage qa")`; if it fails, stop at `review` with `the stage could not be opened`. `close_review` already opened QA's stage (`.claude/bin/pipeline.py:613`), so its snapshot predates the test-author's edits; reopening takes a fresh one either way.
8. Take the addressed findings out of `self.last_confirmed[axis]`, `run["review"][axis]["confirmed"]` and `run["review"]["confirmed"]` (so a later `re_review` does not bring them back). Append `{"findings": n, "test_author": status, "addressed": k}` to `run["test_file_repairs"]` (`k` = findings the re-review marked `ADDRESSED`, 0 without one), and return `{"confirmed": confirmed minus the addressed findings}`.

Split it into helpers so no function passes 60 lines: `repair_test_files` (steps 1-5, 7, 8), `re_review_test_files(at_findings)` (step 6, returning the addressed findings or a stop) and `forget_addressed(addressed)` (step 8's removals); JS: `repairTestFiles`, `reReviewTestFiles`, `forgetAddressed`.

`Pipeline` inherits `RepairMixin`. `__init__` sets `self.test_files_repaired = False`, and `run` gains `"test_file_repairs": []`. `judge` calls the method right after a review that did not stop.

### C2 · Native engine (WP-01)

`repairTestFiles(confirmed)` follows the same rules, texts, labels (stage `'acceptance findings'`) and gate commands, and removes the addressed findings from `lastConfirmed` and `run.review` the same way; its stop texts are the Python ones. A `let testFilesRepaired = false` sits beside `repaired`. The JS picks the AT findings with `ownerOf` over `pathsOf(f.file, str(plan.root))` against `{ AT: plan.at_files }`.

## 7. Conventions

- Mirror the surrounding code. JS mirrors name their Python twin in a comment.
- CI runs Python 3.9. Functions stay within 60 lines and lines within 120 characters. New functions have no type annotations, as the surrounding code (an exception to the Python rules' annotations line).

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · A confirmed finding on an acceptance file is fixed by the test-author (#176)
  - Scenario: Annex B, scenario 1.
  - Action: both engines run it.
  - Expected:
    - both engines agree on `result`, `failed_stage`, `detail`, `gates`, `gate_calls`, `agents` and `test_file_repairs`;
    - the agents include `test-author:test-author (findings)` and `standards-reviewer:standards-reviewer (test files)`;
    - the gates include, in order, `open-stage acceptance`, `close-stage acceptance AT=done@1 --expect green --fix`, `open-stage review`, `close-stage review REVIEW=pass` and `open-stage qa`;
    - `pending` has no `no WP` item;
    - `test_file_repairs` is `[{"findings": 1, "test_author": "DONE", "addressed": 1}]`;
    - the result is `OK`.
  - Must not: repair when the plan has no `at_files` (scenario 4) or no acceptance command (scenario 5); repair a second time in a run (scenario 6); repair a finding on a file of a package (scenario 7).
  - Check: `test_cycle_f.py`, `test_ac_001_*`; fails on `main`
  - WP: WP-01

- AC-002 · A test-author that cannot fix them leaves them pending, and a fix that breaks the tests stops the run
  - Scenario: Annex B, scenarios 2 and 3.
  - Action: both engines run them.
  - Expected:
    - scenario 2 closes with `close-stage acceptance AT=blocker`, then `open-stage qa` again, its `pending` holds `no WP`, and the result is `REVIEW`;
    - scenario 3 stops at `review` with `the test-author's fix did not pass the close of the acceptance stage`;
    - scenario 8 (the re-review says `NOT_ADDRESSED`) keeps the finding as `no WP`, closes the review with `REVIEW=fail`, and ends `REVIEW`.
  - Must not: drop the findings when the test-author reports `BLOCKER`.
  - Check: `test_cycle_f.py`, `test_ac_002_*`
  - WP: WP-01

- AC-003 · The acceptance repair still works after its move
  - Scenario: the existing conformance scenarios on the acceptance repair (`a wave blocked by the acceptance tests is repaired and resumed` and the four that follow it).
  - Action: both engines run them.
  - Expected: they agree with each other and pass as before; `pipeline.Pipeline` is a `pipeline_repair.RepairMixin`; `pipeline-plan` gives `at_files`.
  - Must not: change any existing scenario's result.
  - Check: `test_cycle_f.py`, `test_ac_003_*`
  - WP: WP-01

- AC-004 · Docs and release 2.24.8
  - Scenario: the repository after the change.
  - Action: read the release files and docs; run `agentic.py quality`.
  - Expected:
    - the plugin version is at least 2.24.8;
    - the key after `"2.24.8"` in `upgrade.NOTES` is `"2.24.7"`, and that note names 176;
    - `docs/how-it-works.md` names `test_file_repairs` and does not name `2.24.8`;
    - `quality` exits 0.
  - Must not: leave `test_acceptance_v222.py`'s exact pin on the old version.
  - Check: `test_cycle_f.py`, `test_ac_004_*` (the flow's own repo only)
  - WP: WP-02

### Work packages

#### WP-01 · The test-file repair in both engines

- Wave: 1.
- Files: `.claude/bin/pipeline_repair.py`, `.claude/bin/stage.py`, `.claude/bin/pipeline.py`, `.claude/bin/launch.py`, `.claude/bin/installer.py`, `.claude/workflows/pipeline-spec.json`, `.claude/workflows/agentic-implement.js`, `.claude/bin/conformance.json`, `.claude/bin/test_pipeline.py`, `.claude/bin/test_workflow.mjs`.
- Implements C1, C2.
- ACs: AC-001, AC-002, AC-003.
- Patterns to mirror: `.claude/bin/pipeline.py:409-449`; `.claude/workflows/agentic-implement.js:673-712`; `.claude/bin/findings.py:267-290`.
- Gotchas:
  - `pipeline_repair.py` must not import `pipeline` (circular). The mixin relies on `self.call`, `self.step`, `self.ok`, `self.seq_retry`, `self.close_seq`, `self.stop` and `self.launch_wave`.
  - The mixin imports what the moved methods use (`render`, `brief`, `compact`, `acceptance_blocked`, `LOST`, `AXES` from `pipeline_parts`; `owned` from `findings`).
  - `pipeline.py` keeps re-exporting everything it re-exports today.
  - Every new JS line stays within 120 characters: the file has 64 long lines, the maximum.
  - The conformance plan gains `"at_files": ["acceptance/"]`.
  - `test_pipeline.py`'s check that the spec carries every prompt the engines use must see `test_author_findings`, its key list at lines 238-242 gains `test_file_repairs`, and the `{brief}` check and list at lines 250-252 gain `test_author_findings`.
  - The call in `judge` stays within 6 lines (its stored allowance).
  - conformance.json is written with `json.dumps(indent=2, ensure_ascii=False)` plus a newline.
- Validation: `node .claude/bin/test_workflow.mjs`; `python3 -m unittest discover -s .claude/bin -p test_pipeline.py`; `python3 -m unittest discover -s .claude/bin -p test_acceptance_v222.py`; `python3 -m unittest discover -s .claude/bin -p test_install.py`; `python3 -m unittest discover -s .claude/bin -p test_cycle_f.py -k ac_001 -k ac_002 -k ac_003`.

#### WP-02 · Docs and release 2.24.8

- Wave: 2.
- Files: `docs/how-it-works.md`, `.claude-plugin/plugin.json`, `.claude/bin/upgrade.py`, `.claude/flow-budget.json`, `.claude/bin/test_acceptance_v222.py`.
- ACs: AC-004.
- Patterns to mirror: `.claude/bin/upgrade.py:156-164`.
- Gotchas:
  - `NOTES["2.24.8"]` goes directly above `"2.24.7"`, after the `"2.11.0"` block (the dict is not in version order).
  - Old versions in acceptance files are written split (`"2.24." + "7"`).
  - Measure the budget last with `test_lean.code_lines(root)` and `prompt_bytes(root)`, then run `agentic.py flow-history` in the last commit.
- Validation (by hand; no agent runs this plan): `python3 -m unittest discover -s .claude/bin -p "test_*.py"`; `python3 -m unittest discover -s acceptance`; `python3 -m unittest discover -s qa`; `node .claude/bin/test_workflow.mjs`; `python3 .claude/bin/agentic.py quality`.

```json wp-manifest
{
  "maintainer": true,
  "stack": ["python", "typescript"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(node .claude/bin/test_workflow.mjs)", "Bash(python3 .claude/bin/agentic.py quality)"],
  "acceptance": {"files": [".claude/bin/test_cycle_f.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_f.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": ["docs/assets/"], "codemap": null},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [], "files": [".claude/bin/pipeline_repair.py", ".claude/bin/stage.py", ".claude/bin/pipeline.py", ".claude/bin/launch.py", ".claude/bin/installer.py", ".claude/workflows/pipeline-spec.json", ".claude/workflows/agentic-implement.js", ".claude/bin/conformance.json", ".claude/bin/test_pipeline.py", ".claude/bin/test_workflow.mjs"],
     "acs": ["AC-001", "AC-002", "AC-003"], "mirror": [".claude/bin/pipeline.py:409-449", ".claude/workflows/agentic-implement.js:673-712", ".claude/bin/findings.py:267-290"]},
    {"id": "WP-02", "wave": 2, "depends_on": ["WP-01"], "files": ["docs/how-it-works.md", ".claude-plugin/plugin.json", ".claude/bin/upgrade.py", ".claude/flow-budget.json", ".claude/bin/test_acceptance_v222.py"],
     "acs": ["AC-004"], "mirror": [".claude/bin/upgrade.py:156-164"]}
  ]
}
```

## 9. Test strategy

- Unit: the conformance scenarios (WP-01).
- Acceptance: `test_cycle_f.py`, written first; AC-001 fails on `main`.
- The plan is executed by hand (`"maintainer": true`). The new tests also run with `.claude/rules` moved away, as in a CI clone.

## 10. Decisions

| Decision | Discarded | Why |
|---|---|---|
| The test-author fixes the confirmed findings on its files, once per run (user's choice) | A non-blocking pending item | The findings are real and the test-author owns the files; a person had to fix them by hand |
| Standards and Spec findings (user's choice) | Standards only | A Spec finding on a test file is also the test-author's, and ends the same way today |
| Checked by the acceptance suite green, a clean-context re-review of those findings against the test-author's diff, and QA (the user first chose no re-review, then took it on the recommendation drawn from the multi-agent harness article: "verification is a seat") | Acceptance green and QA only | Without the re-review, a test-author reporting DONE without fixing a finding would pass while the tests stay green; the re-review reuses the existing prompt and schema |
| Run between the review and QA | Inside the fix cycle | The fix cycle launches packages by wave; the test-author is a stage of its own, as in the acceptance repair |
| The acceptance repair moves to a mixin module | Squeezing pipeline.py | `pipeline.py` is at 796 of 800 lines; moving both repairs keeps them together |
| Version 2.24.8 | 2.25.0 | A fix |

## 11. Risks and open questions

- The re-review sees only the test-author's diff of its zone; a finding whose fix needed production code stays pending, as it should.
- `agentic-implement.js` will exceed its allowance of 1130 lines. Before wave 1, the person executing the plan raises its stored `lines` in `.claude/quality-baseline.json` from 1100 to 1130, which gives an allowance of 1160, and says so in the PR.
- `test_lean`'s budget check is red between wave 1 and WP-02.
- Rollback: install 2.24.7.

## Annex B · Conformance scenarios

All use the conformance plan with `at_files` `["acceptance/"]`. The finding is
`{"wp": null, "file": "acceptance/test_x.py", "line": 3, "problem": "AT-PROBLEM", "evidence": "e", "provenance": "read", "tier": "reflex", "rule": "No magic numbers"}`
in the first Standards report. The second Standards report, if any, is `PASS`.

1. `a confirmed finding on an acceptance file is fixed by the test-author`: the test-author's answers are the wave-0 answer, then `{"status": "DONE", "coverage": [], "blocker": null}`; the Standards re-review answers `ADDRESSED` for the finding's fingerprint.
2. `a test-author that cannot fix its findings leaves them pending`: the same, with the second answer `{"status": "BLOCKER", "coverage": [], "blocker": "x"}`.
3. `a test-author fix that breaks the tests stops the run`: scenario 1, with `gate_fail` `[{"prefix": "close-stage acceptance AT=done@1", "exit_code": 3, "output": "ACCEPTANCE (green): STILL FAILING"}]` (the harness matches by prefix; `AT=done` alone would also hit wave 0's close).
4. `no test-file repair without an acceptance zone`: scenario 1, with the plan's `at_files` `[]`. The finding stays `no WP` and the result is `REVIEW`.
5. `no test-file repair without an acceptance command`: scenario 4 with the plan's `acceptance` `false` too (pipeline-plan gives `at_files` `[]` then). The same outcome.
6. `the test-file repair runs once per run`: scenario 1 plus a confirmed WP-02 finding that starts a fix cycle, with the test-file re-review answering `NOT_ADDRESSED`, so the acceptance-file finding is still open at the next review. The test-author's findings call happens once; the finding stays `no WP`.
7. `a finding on a package's file is not the test-author's`: scenario 1 with the finding's `wp` `WP-01` and file `src/a.py`. No test-author call; WP-01's fix cycle runs.
8. `a re-review that keeps a test-file finding`: scenario 1 with the re-review answering `NOT_ADDRESSED`.

Scenario 1's finding has a line, so `check_pins` sends a `pinned acceptance/test_x.py:3` gate call before the repair: the ACs check the gates' order, not an exact list.

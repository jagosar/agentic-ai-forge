# Architecture: an old acceptance test no package owns goes to the test-author, and the test-file repair's close runs only this run's acceptance files (issues 226 and 227; agentic-flow 2.26.1)
Type: fix · Size: standard

## 1. Goal

Two bugs from xmm-test-tool nightly cycles 32-33 (batch #232).

- **#226:** an **old** acceptance test that no package of the run owns fails at verification. Both engines stop with `NO_OWNER`, and the run has no fix cycle. It happened 3 times (cycle 32 run `wf_0b2e1ff0-2d6`, cycle 33 runs `wf_0800a6f4-251` and run 4), and each time the test was fixed by hand. In 2.25.0, design 0062 gave QA's zone its own repair; the acceptance zone has none.
- **#227:** the test-file repair (design 0046) closes its stage with `close-stage acceptance AT=done@1 --expect green --fix`, which runs the **whole** acceptance command (`stage.py:413-414`) after the test-author edited one file. In cycle 33 run `wf_b9175722-d27` that took about 23 minutes, passed the 1400 s worker timeout, and the run ended `REVIEW`. The whole suite had already passed at the verification just before.

After this change (the user's choices):
- `verify` reports `at_suspects`: failing lines, outside the quality phase, that name a file of the acceptance zone. When no package owns a failure, both engines send the test-author a repair limited to those tests, once per run.
  - The test-author may change a test only where `architecture.md` changed the behaviour it reads, and names that section in the test.
  - Otherwise it reports `BLOCKED` and the run stops as today.
  - After a repair it reports `DONE`, the stage closes green on this run's acceptance files, and verify runs again.
- A `close-stage acceptance ... --expect green --fix` runs `files_command` on this run's acceptance files, as the `--expect red` close already does. Without `files_command`, it runs the whole command, as today.

Reproduction:
- **#226:** on `main` (2.26.0), a verification whose only failing line names `acceptance/test_old.py`, with `suspects` empty and no QA zone file, ends the run with `NO_OWNER`, and no test-author call is made.
- **#227:** on `main`, in a temporary repo with `files_command`, `close-stage acceptance AT=done@1 --expect green --fix` runs the whole acceptance command.

## 2. Scope

### Included
- `verification`: `at_suspects`, built by the same code that builds `qa_suspects`.
- `stage.close_stage`: the scoped green close with `--fix`.
- Both engines: `repairAtTests` / `repair_at_tests`, the prompt `at_repair`, and `at_test_repairs` in the record.
- The summaries, two conformance scenarios, the `test-author.md` line, `how-it-works.md`, and release 2.26.1.

### Excluded (non-goals)
- Attributing an old test's failure to the package that changed the behaviour (the user chose the test-author).
- #228-#231 of the batch.
- Repairing the acceptance zone more than once per run.

## 3. Stack
Python 3.9+ (standard library only), and the Node.js the CI uses for `test_workflow.mjs`.

## 4. Repository structure
```
.claude/bin/verification.py              WP-01  zone_lines (qa_lines generalised), at_suspects in verify's JSON
.claude/bin/stage.py                     WP-01  the --fix green close runs this run's acceptance files
.claude/bin/pipeline.py                  WP-02  failed_verification tries repair_at_tests; at_test_repairs; the flag
.claude/bin/pipeline_repair.py           WP-02  repair_at_tests
.claude/workflows/agentic-implement.js   WP-02  repairAtTests, the same
.claude/workflows/pipeline-spec.json     WP-02  prompt at_repair
.claude/bin/conformance.json             WP-02  two scenarios
.claude/bin/test_pipeline.py             WP-02  summary: at_test_repairs
.claude/bin/test_workflow.mjs            WP-02  the same
.claude/bin/test_faster_runs.py          WP-02  the verify bound counts at_test_repairs
.claude/agents/test-author.md            WP-02  the repair of old tests
docs/how-it-works.md                     WP-03
.claude/commands/implement.md            WP-03  at_test_repairs in the run record
.claude-plugin/plugin.json               WP-03  2.26.1
.claude/bin/upgrade.py                   WP-03  NOTES["2.26.1"]
.claude/flow-budget.json                 WP-03
.claude/bin/test_acceptance_v222.py      WP-03  its version pin
.claude/bin/test_cycle_y.py              AT
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| `_suspects` builds `qa_suspects` with `qa_lines`, for every blocking phase but quality; verify prints them | `.claude/bin/verification.py:698-736`, `.claude/bin/verification.py:661-668` | `qa_lines(manifest, found, phase, scan)` becomes `zone_lines(manifest, found, phase, scan, zone)`; `_suspects` also fills `at_suspects` with `at_entity(manifest)["files"]`; verify's JSON gains `"at_suspects"` | read |
| The close of the acceptance stage runs acceptance with `files_command` only for `--expect red` | `.claude/bin/stage.py:412-418` | `argv = acceptance_argv(manifest, files) if expect == "red" or fix else None` (`fix` is the `--fix` flag `close_stage` already reads) | read |
| QA's test repair, once per run, in both engines | `.claude/workflows/agentic-implement.js:1161-1190`, `.claude/bin/pipeline_repair.py:162-196` | `repairAtTests` / `repair_at_tests` mirror its shape: flag, budget check, open the stage, one call, close, record, verify again | read |
| The test-file repair: `open-stage acceptance` with `seqRetry`, the test-author call with `AT_SCHEMA`, the close by status | `.claude/workflows/agentic-implement.js:855-870`, `.claude/bin/pipeline_repair.py:82-100` | The AT repair opens, calls and closes the same way (`AT=done@1 --expect green --fix`, or `AT=blocker`) | read |
| `failedVerification` tries QA's repair before the `NO_OWNER` stop | `.claude/workflows/agentic-implement.js:1232-1236`, `.claude/bin/pipeline.py:643-646` | `const repaired = await repairQaTests(v) \|\| await repairAtTests(v)`; Python: `self.repair_qa_tests(v) or self.repair_at_tests(v)` | read |
| The run record and the summaries of `qa_test_repairs` | `.claude/workflows/agentic-implement.js:454`, `.claude/bin/pipeline.py:76-79`, `.claude/bin/test_pipeline.py:183-184`, `.claude/bin/test_pipeline.py:249`, `.claude/bin/test_workflow.mjs:632` | `at_test_repairs` goes beside it, with `{files, status}` in the summaries and the compared keys | read |
| The spec's prompts; `test_pipeline` checks that the briefed prompts carry `{brief}` | `.claude/workflows/pipeline-spec.json:20-26`, `.claude/bin/test_pipeline.py:258-264` | `at_repair` carries `{brief}`, `{failing}` and no `{rules}` (the test-author's prompts carry none) | read |
| The QA repair's scenario, and the world's test-author answers (`decl["test_author"]`, a list picks per call) | `.claude/bin/conformance.json:3874-3900`, `.claude/bin/test_pipeline.py:103-107` | The two new scenarios mirror it | read |
| `test_faster_runs` bounds the verify steps of every conformance scenario by `1 + fix_cycles + len(qa_test_repairs)` | `.claude/bin/test_faster_runs.py:381-400` | The bound gains `+ len(run.get("at_test_repairs") or [])`: an AT repair verifies once more | read |
| `/implement` documents every run-record key | `.claude/commands/implement.md:80` | `at_test_repairs` gets its line beside `qa_test_repairs` | read |
| The scoped close reaches the edited old test through the files changed since the stage opened | `.claude/bin/stage.py:302-310` | `live_run_files` picks up `acceptance/test_old.py`; it is then written into this run's files | read |
| Line budgets: the JS file has 1365 lines against 1370 (stored 1340); `pipeline.py` 784 of 800 | `.claude/quality-baseline.json:54-57` | The maintainer raises the JS file's stored lines to 1360 by hand before WP-02 (section 10) | read |

## 5. Data model
- verify's JSON: `"at_suspects": {}` or `{"phases": [...], "files": [...], "lines": [...]}`, the same shape as `qa_suspects`.
- The run record: `"at_test_repairs": [{"files": [...], "status": "DONE" | "BLOCKED" | None}]`.

## 6. Contracts between modules

```python
# .claude/bin/verification.py
def zone_lines(manifest, found, phase, scan, zone):
    """qa_lines generalised: adds to `found` the failing lines of a phase that name a file of `zone` (a list of
    file patterns), {"phases", "files", "lines"}, at most SUSPECT_MAX_LINES lines. qa_lines is removed."""
# _suspects returns (suspects, zone_suspects, qa_suspects, at_suspects); at_suspects uses at_entity(manifest)["files"].
```

- **The AT repair**, in both engines: `repairAtTests(v)` (JS) and `repair_at_tests(verification)` (Python, `RepairMixin`).
  - It returns `null`/`None` (the stop goes ahead) when the repair already ran in this run, when `v.at_suspects` has no files, or when a `max_agent_calls` budget cannot pay 2 calls plus the docs: it reuses `fits_qa_repair` / `fitsQaRepair` as they are (the same cost).
  - Otherwise:
    1. Set the once-per-run flag (`atTestsRepaired` / `self.at_tests_repaired`).
    2. `open-stage acceptance` (with retry, as the test-file repair). On failure: stop `verification`, "the acceptance stage could not be opened to repair its tests".
    3. Call the test-author, label `test-author (old tests)`, prompt `at_repair` (brief, failing = compact `{files, lines}`), schema AT.
    4. Close: `close-stage acceptance AT=done@1 --expect green --fix` when the status is `DONE`, else `close-stage acceptance AT=blocker`.
    5. Append `{files, status}` to `at_test_repairs`.
    6. When `DONE` and the close is ok: `seq(WAVE_TAIL, 'verify')` and `again` with its steps.
    7. When `DONE` and the close fails: stop `verification`, "the test-author's repair of old tests did not pass the close of the acceptance stage".
    8. Otherwise (`BLOCKED`, or no report): return `null`/`None`, so the caller stops with `NO_OWNER` as today.
  - Return shapes, as `repair_qa_tests` / `repairQaTests`: Python `("again", steps)`, `("end", self.stop(...))` or `None`; JS `{again: true, post}`, `{end}` or `null`.
  - It adds no `run.stages` entry (as the QA repair).
  - The two stop texts are the same in both engines; in Python they are constants in `pipeline_repair.py` beside `QA_NOT_OPENED` (line 19), in the JS they are written as the QA repair writes its own: `AT_NOT_OPENED` = "the acceptance stage could not be opened to repair its tests" and `AT_REPAIR_FAILED` = "the test-author's repair of old tests did not pass the close of the acceptance stage".
- **`at_repair` prompt** (the spec and the JS, the same text):

```text
Some acceptance tests of your zone that no package of this run owns fail at verification (your brief is {brief}), as JSON:
{failing}
Change a test only where architecture.md changed the behaviour it reads, and name that section in the test or its docstring. If the test still describes what the plan wants, do not change it: report BLOCKED with the behaviour it shows. Do not touch production code. Run the acceptance command on these tests before you report: they must pass.
```

## 7. Conventions
- Mirror each module's style.
- The same texts and behaviour in both engines.
- Lines of at most 120 characters, and no new long line in the JS.
- Tests named `test_ac_00N_<behaviour>`.
- Archived by hand as `docs/architecture/0064-old-tests-and-scoped-close.md`.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · verify names failing tests of the acceptance zone (#226)
  - Scenario: `test_agentic.Repo`, whose `verify.tests` prints `FAILED acceptance/test_old.py::test_x` and exits 1; `acceptance/test_old.py` exists.
  - Expected:
    - `at_suspects` is `{"phases": ["tests"], "files": ["acceptance/test_old.py"], "lines": ["tests: FAILED acceptance/test_old.py::test_x"]}`;
    - `qa_suspects` is `{}`;
    - a line naming `qa/test_x.py` still fills `qa_suspects` and not `at_suspects`.
  - Must not: put an acceptance file in `suspects`.
  - Check: `test_cycle_y.py`. It fails on `main`, where `at_suspects` does not exist.
  - WP: WP-01

- AC-002 · The green close of the test-file repair runs only this run's acceptance files (#227)
  - Scenario: `test_agentic.Repo` with:
    - `acceptance.command` = `<python> acc.py ALL`;
    - `files_command` = `<python> acc.py {files}`, where `acc.py` writes its arguments to `acc-ran.txt`;
    - a recorded run file `acceptance/test_new.py`.
  - Action: `open-stage acceptance`, edit `acceptance/test_new.py`, then `close-stage acceptance AT=done@1 --expect green --fix`.
  - Expected: `acc-ran.txt` holds `acceptance/test_new.py` and not `ALL`.
  - Must not: scope a green close without `--fix`, or one when the manifest has no `files_command` (then it runs `ALL`).
  - Check: `test_cycle_y.py`. It fails on `main`, where `ALL` runs.
  - WP: WP-01

- AC-003 · An old acceptance test no package owns goes to the test-author, once (#226)
  - Scenarios (conformance, both engines agree):
    - `an old acceptance test is repaired by the test-author`:
      - the first verify fails with `suspects: {}` and `at_suspects` naming `acceptance/test_old.py`;
      - the test-author answers `DONE`;
      - the next verify is green;
      - expected: `result` `OK`; the agents include `test-author:test-author (old tests)`; its prompt holds `acceptance/test_old.py`; the gates hold `close-stage acceptance AT=done@1 --expect green --fix`; `at_test_repairs` is `[{"files": ["acceptance/test_old.py"], "status": "DONE"}]`.
    - `the test-author keeps an old test that still holds`:
      - the same, with the test-author answering `BLOCKED`;
      - `decl["test_author"]` is a list in both scenarios: `DONE` first (the wave-0 writer), then the repair's answer;
      - expected: `failed_stage` `verification`, `detail` starting with the `NO_OWNER` text, the gates hold `close-stage acceptance AT=blocker`, and there is one test-author (old tests) call.
  - Must not:
    - change the scenarios `verification fails with no owner` or `a red test in QA's zone is repaired by QA`;
    - repair twice in a run.
  - Check: `test_cycle_y.py`.
  - WP: WP-02

- AC-004 · Docs and release 2.26.1
  - Expected:
    - the version is at least 2.26.1;
    - `keys[keys.index("2.26.1") + 1] == "2.26.0"` over `list(upgrade.NOTES)`, and the notes name `226` and `227`;
    - `docs/how-it-works.md` holds `at_test_repairs` and does not hold `2.26.1`;
    - `test-author.md` holds `old tests`;
    - no `plugin[` line in `test_acceptance_v222.py` names `2.26.0`;
    - `quality` exits 0.
  - Must not: pin the version in the docs.
  - Check: `test_cycle_y.py`, skipped outside the flow's repo.
  - WP: WP-03

### Work packages

#### WP-01 · at_suspects and the scoped green close

- Wave: 1.
- Files: `.claude/bin/verification.py`, `.claude/bin/stage.py`.
- ACs: AC-001, AC-002.
- Patterns to mirror: `.claude/bin/verification.py:698-736`, `.claude/bin/stage.py:412-418`.
- Gotchas:
  - `stage.close_stage` already has the `fix` flag from `--fix`; reuse it.
  - The wave-0 `--expect red` close keeps its behaviour.
  - The scoped green close reaches the edited old test only through `live_run_files` (`stage.py:302-310`), which also writes it into this run's files. Keep it so.
  - `verification.py` is not in `quality-baseline.json`: no new line over 120 characters.
- Validation:
  - `python3 -m unittest discover -s .claude/bin -p test_cycle_w.py`;
  - `python3 -m unittest discover -s .claude/bin -p test_faster_runs.py`;
  - `python3 -m unittest discover -s .claude/bin -p test_quality_limits.py`;
  - `python3 -m unittest discover -s .claude/bin -p test_cycle_y.py -k ac_001 -k ac_002`.

#### WP-02 · The test-author's repair of old tests, in both engines

- Wave: 1.
- Files:
  - `.claude/bin/pipeline.py`;
  - `.claude/bin/pipeline_repair.py`;
  - `.claude/workflows/agentic-implement.js`;
  - `.claude/workflows/pipeline-spec.json`;
  - `.claude/bin/conformance.json`;
  - `.claude/bin/test_pipeline.py`;
  - `.claude/bin/test_workflow.mjs`;
  - `.claude/bin/test_faster_runs.py`;
  - `.claude/agents/test-author.md`.
- ACs: AC-003.
- Patterns to mirror: `.claude/bin/pipeline_repair.py:162-196`, `.claude/workflows/agentic-implement.js:855-870`.
- Gotchas:
  - Precondition: the JS file's stored lines is 1360 (`grep -A2 'agentic-implement.js' .claude/quality-baseline.json` shows it).
  - `pipeline.py` has 16 lines left (784 of 800): the method goes in `pipeline_repair.py`; `pipeline.py` gains the flag, the record key and the `or` call only.
  - `test-author.md` gains one paragraph on the repair of old tests, holding "old tests".
  - `test_faster_runs.py:388`: the bound gains `+ len(run.get("at_test_repairs") or [])`, or the new DONE scenario fails it.
  - `test_pipeline.py:258`: add `at_repair` to the `briefed` tuple.
  - `test_workflow.mjs` is not in `quality-baseline.json`: no new line over 120 characters.
  - `test_faster_runs.py:417` fails if a line of `test-author.md` holds `Run the acceptance command` or `` `acceptance.command` ``: do not copy the `at_repair` prompt into the paragraph.
  - `test_faster_runs.py:390` allows at most 2 `--expect` steps per scenario; the DONE scenario uses exactly 2 (the red close of wave 0 and the AT green close). Add no other test-file repair to it.
  - The JS room is about 25 lines (limit 1390 once stored is 1360): the function, the prompt, the flag, the record key and the `||` call must fit.
- Validation:
  - `node .claude/bin/test_workflow.mjs`;
  - `python3 -m unittest discover -s .claude/bin -p test_pipeline.py`;
  - `python3 -m unittest discover -s .claude/bin -p test_faster_runs.py`;
  - `python3 -m unittest discover -s .claude/bin -p test_cycle_y.py -k ac_003`.

#### WP-03 · Docs and release 2.26.1

- Wave: 2.
- Files:
  - `docs/how-it-works.md`;
  - `.claude/commands/implement.md`;
  - `.claude-plugin/plugin.json`;
  - `.claude/bin/upgrade.py`;
  - `.claude/flow-budget.json`;
  - `.claude/bin/test_acceptance_v222.py`.
- ACs: AC-004.
- Patterns to mirror: `.claude/bin/upgrade.py:156-161`.
- `how-it-works.md`: the paragraph on QA's red tests gains the AT repair (`at_suspects`, `at_test_repairs`) and the scoped green close.
- `implement.md`: a line for `at_test_repairs` after the `qa_test_repairs` one (line 80).
- `.claude/flow-budget.json`: measured after the other packages and this package's `upgrade.py` edit, with a `why` naming 2.26.1.
- Validation:
  - `python3 -m unittest discover -s .claude/bin -p test_lean.py`;
  - `python3 -m unittest discover -s .claude/bin -p test_cycle_y.py -k ac_004`.

```json wp-manifest
{
  "maintainer": true,
  "stack": ["python", "typescript"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(node .claude/bin/test_workflow.mjs)", "Bash(python3 .claude/bin/agentic.py quality)"],
  "acceptance": {"files": [".claude/bin/test_cycle_y.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_y.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": ["docs/assets/"], "codemap": null},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [], "files": [".claude/bin/verification.py", ".claude/bin/stage.py"],
     "acs": ["AC-001", "AC-002"], "mirror": [".claude/bin/verification.py:698-736", ".claude/bin/stage.py:412-418"]},
    {"id": "WP-02", "wave": 1, "depends_on": [], "files": [".claude/bin/pipeline.py", ".claude/bin/pipeline_repair.py", ".claude/workflows/agentic-implement.js", ".claude/workflows/pipeline-spec.json", ".claude/bin/conformance.json", ".claude/bin/test_pipeline.py", ".claude/bin/test_workflow.mjs", ".claude/bin/test_faster_runs.py", ".claude/agents/test-author.md"],
     "acs": ["AC-003"], "mirror": [".claude/bin/pipeline_repair.py:162-196", ".claude/workflows/agentic-implement.js:855-870"]},
    {"id": "WP-03", "wave": 2, "depends_on": ["WP-01", "WP-02"], "files": ["docs/how-it-works.md", ".claude/commands/implement.md", ".claude-plugin/plugin.json", ".claude/bin/upgrade.py", ".claude/flow-budget.json", ".claude/bin/test_acceptance_v222.py"],
     "acs": ["AC-004"], "mirror": [".claude/bin/upgrade.py:156-161"]}
  ]
}
```

## 9. Test strategy
- Wave 0, before any package: the maintainer raises the JS file's stored lines to 1360 by hand; check: `grep -A2 'agentic-implement.js' .claude/quality-baseline.json` shows 1360. WP-02 does not start before it.
- Temporary repos for `at_suspects` and the close.
- Two conformance scenarios for the engines.
- `test_cycle_y.py` is written first.
- The plan is executed by hand.

## 10. Decisions

| Decision | Discarded | Why |
|---|---|---|
| The test-author repairs an old test, once per run (user's choice) | Give it to the package whose change the test reads | Packages cannot edit acceptance tests, and that attribution would be a guess |
| The test-author may change a test only where the plan changed the behaviour it reads, naming the section | Free repair | The acceptance tests are the run's judge: a repair must not weaken one the plan still wants |
| `BLOCKED` stops the run as today | A fix cycle for the packages | The test-author found that the test still holds; a person decides who is wrong |
| The `--fix` green close runs this run's acceptance files (user's choice) | Only the files edited in the stage | The run's files include the edited ones and the other tests of this run, and the whole suite passed at verification |
| `zone_lines` generalises `qa_lines` | A second copy | One function for both zones |
| QA's repair is tried first | AT first | It keeps 2.25.0's behaviour for QA's tests |
| The JS file's stored lines raised from 1340 to 1360 by hand | Freeing lines first | About 20 JS lines are needed; no new long line |
| Version 2.26.1 | 2.27.0 | Two fixes |

## 11. Risks and open questions
- The test-author may judge wrongly that the plan changed a behaviour. The repair is limited to the named tests, the section must be cited in the test, and the next verify runs the whole suite.
- The cycle-32 case "AC-1112 failed under 4 workers" is load-flaky, not outdated. The test-author should answer `BLOCKED` there; #185's flaky blocker covers packages, not old tests.
- WP-02 is blocked until the JS file's stored lines is 1360.
- Rollback: install 2.26.0.

## Annex A · Conflict scan

| Pair | Shared contract | Conflict |
|---|---|---|
| WP-01 · WP-02 | `at_suspects` in verify's JSON, and the scoped green close the AT repair uses | Shape fixed in section 6; the test worlds supply verify's answers and the close's |
| WP-01's code · existing tests | `qa_suspects` (`test_cycle_w.py`), the red close (`test_faster_runs.py`) | Unchanged behaviour |

# Architecture: verification that costs less and does not stop for nothing (issues 167, 220, 221, 155; agentic-flow 2.25.0)
Type: change · Size: large

## 1. Goal

Release 2.25.0 (batch #222), chosen by the user from the open issues and from a retro of an xmm-test-tool run on flow 2.24.9. The retro's report is `docs/retro/2026-12-08-per-file-test-runner.md` in that repository.

Four changes. Each keeps today's safety and removes a cost or a stop that the retro showed for nothing.

1. **#167, first step: verify cuts on a regression.** In the retro, acceptance ran for 936 s after the tests had already failed. After this change, once a verify phase blocks (status `regression` or `fails`), the following phases are not run. They are recorded as skipped, with the phase that cut them. A pre-existing failure does not cut, the `quality` phase always runs, and `baseline` is never cut.
2. **#220: a red test in QA's zone goes back to QA.** Today a failing test in QA's zone that no package owns stops the run with `NO_OWNER`. After this change, `verify` reports those lines in `qa_suspects`. Both engines send QA a repair limited to those tests, once per run, then verify again. The failure stops the run as today only when the repair was already used or QA's repair does not fix it.
3. **#221: mechanical findings are re-checked before the result.** A pending reflex finding on a `quality` limit (line width, function length, file length) is checked against the current file, with no model, through a new gate command `agentic.py mechanical`. One that holds now is closed: it moves from `pending` to `mechanical_closed`.
4. **#155, measurement only: cache writes are counted on their own.** Today both counters add `cache_creation_input_tokens` into `input` (`launch.py:215`, `workflow_usage.py:64`). Every usage record and total gains `cache_write`, a part of `input`, which itself does not change. The receipt shows `cache_read` and `cache_write`.

Reproduction:
- **(1):** `test_agentic.Repo`, with `verify` = `tests` failing and acceptance writing a marker file. On `main`, `verify` runs acceptance: the marker exists and the acceptance phase has a `status`.
- **(2):** the conformance scenario `verification fails with no owner` stops with `NO_OWNER`. A verification whose `qa_suspects` names `qa/test_x.py` also stops on `main`.
- **(3):** on `main`, a pending `fix limit reached` reflex item on "no line over 120 characters" stays pending after the line is shortened.
- **(4):** on `main`, `launch.usage_of` returns no `cache_write`.

## 2. Scope

### Included
- `verification.run_phases` / `verify`: the cut, `cut_after`, and `qa_suspects`.
- Both engines: the QA test repair (`qa_test_repairs`), the mechanical re-check (`mechanical_closed`), and the new prompt `qa_repair`.
- `mechanical.py` and `agentic.py mechanical`, in `SEQ_COMMANDS` and in the install list.
- `cache_write` in the usage records, the totals, the usage line and the receipt.
- Conformance scenarios, `qa.md`, `implement.md` and `how-it-works.md` lines, and release 2.25.0.

### Excluded (non-goals)
- The rest of #167: a smoke set during the waves, or the whole suite once.
- Repairing QA's tests more than once per run, or during a fix wave.
- Re-checking findings that are not mechanical, or using a model to do it.
- Changing what `input` counts, or turning prompt caching on or off (#155's other parts).

## 3. Stack
Python 3.9+ (standard library only), and the Node.js the CI uses for `test_workflow.mjs`.

## 4. Repository structure
```
.claude/bin/verification.py              WP-01  run_phases(classify=), verify's cut, cut_after, qa_suspects
.claude/bin/test_failure_evidence.py     WP-01  the acceptance-after-a-failure test, split
.claude/bin/pipeline.py                  WP-02  failed_verification calls repair_qa_tests; close_mechanical before the result
.claude/bin/pipeline_repair.py           WP-02  repair_qa_tests
.claude/bin/findings.py                  WP-02  mechanical_kind, mechanical_args
.claude/workflows/agentic-implement.js   WP-02  the same in the native engine
.claude/workflows/pipeline-spec.json     WP-02  prompt qa_repair
.claude/bin/conformance.json             WP-02  scenarios
.claude/bin/test_pipeline.py             WP-02  summary: qa_test_repairs, mechanical_closed
.claude/bin/test_workflow.mjs            WP-02  the same
.claude/agents/qa.md                     WP-02  the repair prompt
.claude/commands/implement.md            WP-02  report lines
.claude/bin/mechanical.py                WP-03  new: check(items)
.claude/bin/agentic.py                   WP-03  the mechanical command
.claude/bin/installer.py                 WP-03  INSTALL_BIN gains mechanical
.claude/bin/test_definitions.py          WP-03  the command count, 42 to 43
.claude/bin/launch.py                    WP-04  usage_of gains cache_write; SEQ_COMMANDS gains mechanical
.claude/bin/core.py                      WP-04  usage_summary and usage_line
.claude/bin/workflow_usage.py            WP-04  cache_write
.claude/bin/receipt.py                   WP-04  metrics cache_read, cache_write
.claude/bin/test_launcher.py             WP-04  its usage record now has cache_write
.claude/bin/test_native_usage.py         WP-04  the same
.claude/bin/test_workflow_usage.py       WP-04  the same
docs/how-it-works.md                     WP-05
.claude-plugin/plugin.json               WP-05  2.25.0
.claude/bin/upgrade.py                   WP-05  NOTES["2.25.0"]
.claude/flow-budget.json                 WP-05
.claude/bin/test_acceptance_v222.py      WP-05  its version pin
.claude/bin/test_cycle_w.py              AT
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| `run_phases` runs `VERIFY_PHASES` in one sequential loop, a missing command gives `{"name", "skipped": True}`, then appends the `quality` phase; `baseline` calls it too | `.claude/bin/verification.py:398-410`, `.claude/bin/verification.py:584` | Gains `classify=None`; only `verify` passes it, so `baseline` never cuts | read |
| `verify` applies `retry_flaky` and classifies every phase after the loop, then appends acceptance unconditionally | `.claude/bin/verification.py:600-654` | The classification body (lines 608-629) moves into a function called per phase from the loop | read |
| `acceptance_phase` | `.claude/bin/verification.py:416-424` | Not run after a cut: `{"name": "acceptance", "skipped": True, "cut_after": <phase>}` instead | read |
| Consumers of `skipped` test it for truth; no consumer reads a skipped phase's status | `.claude/bin/receipt.py:30`, `.claude/bin/findings.py:242`, `.claude/bin/findings.py:501`, `.claude/workflows/agentic-implement.js:379` | A cut phase is `skipped: True` plus `cut_after`; nothing else changes for them | read |
| `attribute` names packages by file or AC; `zone_files` and `zone_suspects` cover the quality phase only; `ZONES` holds AT and QA | `.claude/bin/verification.py:426-473`, `.claude/bin/verification.py:633-645` | `qa_suspects` is a new key, built from the failing lines of every non-quality phase that name a file of `qa_entity(manifest)["files"]` | read |
| `FINDING_PATH_RE`, a path inside a line | `.claude/bin/verification.py:337` | Reused to find paths in a failing line | read |
| `failedVerification` / `failed_verification`: triage, owners, then the `NO_OWNER` stop | `.claude/workflows/agentic-implement.js:1137-1168`, `.claude/bin/pipeline.py:619-647` | The repair is tried right before the stop, when no defect has an owner | read |
| The test-file repair, once per run, as a mixin and its JS twin | `.claude/bin/pipeline_repair.py:1-20`, `.claude/bin/pipeline_repair.py:82-112`, `.claude/workflows/agentic-implement.js:830-860` | `repair_qa_tests` mirrors its shape: a once-per-run flag, open and close the stage, one call, a record | read |
| Re-verify after a repair or a fix: `seq(WAVE_TAIL, 'verify')` | `.claude/workflows/agentic-implement.js:417`, `.claude/workflows/agentic-implement.js:687`, `.claude/bin/pipeline.py:373` | The repair returns `again` with that seq's steps as `post` | read |
| QA's re-check prompt in the spec, and its Python call | `.claude/workflows/pipeline-spec.json:25`, `.claude/bin/pipeline.py:606-610` | `qa_repair` sits after it, with `{failing}` and `{rules}` | read |
| The run record, `pendingNow` and its buckets, and the end after QA | `.claude/workflows/agentic-implement.js:441`, `.claude/workflows/agentic-implement.js:521-527`, `.claude/workflows/agentic-implement.js:1252-1276`, `.claude/bin/pipeline.py:72-76`, `.claude/bin/pipeline.py:163-175`, `.claude/bin/pipeline.py:680-706` | The record gains `qa_test_repairs: []` and `mechanical_closed: []`; the mechanical check runs right after `run.pending = pendingNow()` at JS 1264 and Python 691 | read |
| The `pinned` gate: a safe path regex, one command through `seq`, JSON on its last line, exit 0 | `.claude/workflows/agentic-implement.js:333-341`, `.claude/workflows/agentic-implement.js:1051-1064`, `.claude/bin/findings.py:29`, `.claude/bin/findings.py:414-447`, `.claude/bin/repo_scan.py:412-421` | `mechanical` mirrors it | read |
| `quality.measure`, `check`, the allowances and `limits_of`; `quality_state` reads the baseline | `.claude/bin/quality.py:58-60`, `.claude/bin/quality.py:199-262`, `.claude/bin/verification.py:220-234` | `mechanical.check` measures one file and reads `check`'s violations | read |
| `usage_of` and `workflow_usage` add cache writes into `input` | `.claude/bin/launch.py:208-218`, `.claude/bin/workflow_usage.py:53-69` | Both gain `cache_write`, and `input` keeps its value | read |
| `usage_summary`, `usage_line`; the receipt's metrics | `.claude/bin/core.py:447-454`, `.claude/bin/receipt.py:45-56` | `cache_write` joins the summed keys and the line; the metrics gain `cache_read` and `cache_write` from `usage.total` | read |
| `SEQ_COMMANDS`; the install list | `.claude/bin/launch.py:56-57`, `.claude/bin/installer.py:20-22` | `mechanical` joins both | read |
| The JS file stores 1260 lines and 64 long lines; it has 1288 lines | `.claude/quality-baseline.json:54-57` | Section 10: the stored lines go to 1320; no new long line | read |
| `pipeline.py` has 775 lines against an 800 allowance; `Pipeline.judge` may be at most 73 lines | `.claude/quality-baseline.json:22-25`, `.claude/quality-baseline.json:104-107` | The repair goes in `pipeline_repair.py`, the helpers in `findings.py`; `pipeline.py` gains only the calls | read |
| `verification fails with no owner` | `.claude/bin/conformance.json:92-103` | Unchanged: its verification has no `qa_suspects` | read |
| `test_ac_004_every_blocking_phase_lists_its_failing_lines` makes `tests` fail (no baseline: `fails`) and expects acceptance's `status` and `failing_lines` | `.claude/bin/test_failure_evidence.py:133-140` | WP-01 splits it: `tests` failing gives acceptance `cut_after: "tests"`; `tests` passing with acceptance failing keeps today's acceptance assertions | read |
| `usage_line` indexes the record's keys; old `usage.jsonl` records have no `cache_write` | `.claude/bin/core.py:452-454`, `.claude/bin/test_launcher.py:114-124` | Read with `r.get("cache_write") or 0`; the line still starts with `in ` | read |
| The test-file repair's budget check | `.claude/bin/pipeline_repair.py:75-80`, `.claude/workflows/agentic-implement.js:786-791` | The QA repair checks `1 + 1 + (docs ? 1 : 0) <= max_agent_calls - agent_calls` (the repair, the QA pass after it, the docs) when a budget is set | read |

## 5. Data model

```python
# verify's JSON
{"phases": [..., {"name": "acceptance", "skipped": True, "cut_after": "tests"}],
 "qa_suspects": {"phases": ["tests"], "files": ["qa/test_x.py"], "lines": ["tests: FAIL qa/test_x.py::t ..."]}}
# qa_suspects is {} when no failing line names a file of QA's zone
# the run record
"qa_test_repairs": [{"files": ["qa/test_x.py"], "status": "PASS" | "FAIL" | "BLOCKER" | None, "defects": 0}],
"mechanical_closed": [<the pending items closed>]
# usage records and totals
{"input": ..., "cache_read": ..., "cache_write": ..., "output": ..., "turns": ..., "cost_usd": ...}
```

## 6. Contracts between modules

```python
# .claude/bin/verification.py
def run_phases(manifest, by, started, classify=None):
    """classify(phase) -> (phase, blocks): the phase as classify returns it (retry_flaky gives a new dict) and
    whether it blocks; run_phases keeps the returned phase. With it, after the first blocking phase the remaining
    VERIFY_PHASES, configured or not, are appended as {"name", "skipped": True, "cut_after": <that phase>}; the quality phase is
    always appended and classified. Without it (baseline), as today."""
# verify: classify = retry_flaky, then today's status rules (lines 608-629); blocks = status in
#   ("regression", "fails"). After a cut, acceptance is
#   {"name": "acceptance", "skipped": True, "cut_after": <phase>} and is not run.
#   qa_suspects: for every phase with status regression or fails other than quality, each failing line
#   (failure_lines of its scan, with backslashes made "/" and the repo root prefix removed, as attribute does at
#   line 431) holding a FINDING_PATH_RE path owned by qa_entity(manifest)["files"] adds the phase,
#   the path and "<phase>: <line>" (at most SUSPECT_MAX_LINES lines). {} when none.

# .claude/bin/mechanical.py
KINDS = ("width", "function", "file")
def check(items, root=ROOT):
    """items: ["<path>:<line>:<kind>"]. Returns {"closed": [...], "kept": [...]}, each item once, in order.
    width: closed when quality.check reports no long_lines violation for the file AND line <line> is at most
           limits["line_chars"] characters (or the file has fewer lines); line 0: the first condition only.
    function: closed when quality.check reports no "FAIL function <path>::" violation.
    file: closed when quality.check reports no "FAIL file <path> exceeds its lines allowance".
    The baseline is verification.quality_state() or {}; limits from quality.limits_of. A missing file, a bad item
    or an unknown kind: kept."""
# agentic.py mechanical ITEM...: prints json.dumps(check(items)) on one line, exit 0 whatever happens.

# .claude/bin/findings.py
def mechanical_kind(item, blocking):
    """'width' | 'function' | 'file' | None: a reflex item (tier_of) with a string `file` matching PIN_PATH whose
    `rule` matches, first that holds: width r'character|line length|width'; function r'function' and r'lines?';
    file r'\\bfile' and r'lines?' (case-insensitive)."""
def mechanical_key(item, blocking):
    """'<file>:<line or 0>:<kind>' for an item with a kind, else None: the argument the gate gets and the key its
    answer names."""
def mechanical_args(items, blocking):
    """[mechanical_key(i)] for the items with a kind, each once, in order."""
```

- **QA test repair**, both engines: `repair_qa_tests(v)` (Python, `RepairMixin`) and `repairQaTests(v)` (JS). It is called in `failed_verification` when no defect has an owner, right before the `NO_OWNER` stop.
  - It returns `None`/`null` (the stop goes ahead) when the repair already ran in this run, or when `v.qa_suspects` has no files.
  - It also returns `None`/`null` when a `max_agent_calls` budget is set and `1 + 1 + (docs ? 1 : 0)` exceeds the calls left (as `fits_test_files`).
  - Otherwise:
    1. Set the once-per-run flag.
    2. `seq(['open-stage qa'])`. On failure: stop `verification`, "the QA stage could not be opened to repair its tests".
    3. Call QA with label `qa (test repair)`, the prompt `qa_repair` (failing = compact `{files, lines}`, rules) and QA's schema.
    4. `close-stage qa QA=pass|fail`, `pass` only when the report's status is `PASS`. On failure: stop `verification`, "files changed during the QA test repair outside its zone".
    5. Append `{files, status, defects}` to `qa_test_repairs`, `defects` being the report's whole defects list. The report does not replace `run.qa` and is not a `qa_passes` entry: QA's own pass still runs after the review.
    6. Then:
       - If the report has blocking implementation defects of a package, they go through `split_by_limit` and a fix cycle, as in `failed_verification`. Its other defects (design, no package) stay in the record for the person; QA's own pass reports them again if they hold.
       - Otherwise, `seq(WAVE_TAIL, 'verify')` runs.
       - Either way the result is `again` with the new `post`.
- **`qa_repair` prompt** (the spec and the JS, the same text):

```text
Repair the tests of your zone that fail at verification, according to architecture.md. The failing files and lines, as JSON:
{failing}
If a test is wrong (a limit too tight, a wrong expectation), fix it. If it shows a real defect in the code, leave it red, list it in red_tests and report the defect. Run only these tests and the full suite again; do not repeat the rest of your pass.{rules}
```

- **Mechanical re-check**, both engines: `closeMechanical()` / `close_mechanical()`, right after `run.pending = pendingNow()` at the end after QA.
  1. `args = mechanical_args(run.pending, blocking)` (JS: `mechanicalArgs(run.pending)`, with `mechanicalKey`/`mechanicalKind` twins). When it is empty, nothing happens.
  2. Otherwise one gate call, `mechanical <args joined by spaces>`, is made; its last JSON line is read.
  3. Items whose `mechanical_key` is in `closed` are removed from the buckets (`limitPending`, `conflictPending`, `newPending`, `qaPending`) and appended to `mechanical_closed`. The JS buckets that are `const` arrays are changed in place (`splice`); `qaPending` is reassigned. Then `run.pending = pendingNow()`.
  4. A failed or unreadable answer closes nothing.

## 7. Conventions
- Mirror each module's style.
- The same texts and behaviour in both engines.
- Lines of at most 120 characters: no new long line anywhere, and the JS keeps its 64.
- Tests named `test_ac_0NN_<behaviour>`.
- Archived by hand as `docs/architecture/0062-verification-costs-less.md`.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · verify cuts after a blocking phase (#167)
  - Scenario: `test_agentic.Repo`.
    - `verify` = `{"lint": <exit 0>, "tests": <exit 1, prints "FAIL src/a.py">}`.
    - The acceptance command writes `acc-ran.txt` and exits 0.
    - A baseline was taken while `tests` passed, and `quality --init` was run (as `test_quality.py:372` does), so the quality phase exists.
  - Action: `agentic.py verify`.
  - Expected:
    - exit 3;
    - the `tests` phase has status `regression`;
    - `acceptance` is `{"name": "acceptance", "skipped": true, "cut_after": "tests"}`;
    - `acc-ran.txt` does not exist;
    - `security` and the phases after `tests` are skipped with `cut_after`;
    - `blocking` is `["tests"]`.
  - Must not:
    - cut after a `pre-existing failure` (same repo, baseline taken while `tests` failed with the same line: acceptance runs);
    - cut in `baseline`;
    - drop the `quality` phase.
  - Check: `test_cycle_w.py`. It fails on `main`, where acceptance runs.
  - WP: WP-01

- AC-002 · verify names QA's failing tests (#220)
  - Scenario: `test_agentic.Repo`.
    - `verify` = `{"tests": <prints "FAIL qa/test_x.py::test_a timeout", exits 1>}`.
    - `qa/test_x.py` exists.
  - Expected:
    - `qa_suspects` is `{"phases": ["tests"], "files": ["qa/test_x.py"], "lines": ["tests: FAIL qa/test_x.py::test_a timeout"]}`;
    - `suspects` is `{}`;
    - with no line naming a QA file, `qa_suspects` is `{}`.
  - Must not: put a QA file in `suspects` or in `zone_suspects`.
  - Check: `test_cycle_w.py`.
  - WP: WP-01

- AC-003 · A red test in QA's zone goes back to QA, once (#220)
  - Scenario: conformance `a red test in QA's zone is repaired by QA`.
    - The first verification fails with `suspects: {}` and `qa_suspects` naming `qa/test_x.py`.
    - QA's repair answers PASS.
    - The next verification is green.
  - Expected:
    - both engines agree;
    - `result` is `OK`;
    - the agents include `qa:qa (test repair)`;
    - the repair's prompt holds `qa/test_x.py`;
    - `qa_test_repairs` has one entry with status `PASS`.
  - Must not:
    - repair twice (scenario `the QA test repair runs once per run`: the second failure stops with `NO_OWNER`);
    - change `verification fails with no owner`.
  - Check: `test_cycle_w.py`.
  - WP: WP-02

- AC-004 · Mechanical findings that hold are closed before the result (#221)
  - Scenario: conformance `a mechanical finding that now holds is closed`.
    - A Standards reflex finding with rule "no line over 120 characters" on `src/b/x.py` line 3 reaches the fix limit.
    - The `mechanical` gate answers `{"closed": ["src/b/x.py:3:width"], "kept": []}`.
  - Expected:
    - both engines agree;
    - the gates include `mechanical src/b/x.py:3:width`;
    - `pending` has no `fix limit reached`;
    - `mechanical_closed` has the item;
    - `result` is `OK`.
  - Also:
    - `mechanical.check` closes a width item whose line is short, keeps one whose line is long, and keeps an item on a missing file;
    - `findings.mechanical_kind` gives `width` for "Lines of at most 120 characters" and `None` for "No magic numbers".
  - Must not: call the gate when no pending item is mechanical (every existing scenario keeps its gates).
  - Check: `test_cycle_w.py`.
  - WP: WP-02 (engines), WP-03 (`mechanical.check` and the command)

- AC-005 · Cache writes are counted on their own (#155)
  - Expected:
    - `launch.usage_of` and `workflow_usage` give `cache_write` = the sum of `cache_creation_input_tokens`;
    - `input` keeps its value;
    - `usage_summary` totals it;
    - `usage_line` returns `in {input} · cache {cache_read} · write {cache_write} · out {output} · ${cost}`, with
      `cache_write` read as `r.get("cache_write") or 0` (an older record has none);
    - `receipt.build_receipt({"usage": {"total": {"cache_read": 5, "cache_write": 7}}})["metrics"]` has `cache_read` 5 and `cache_write` 7.
  - Must not: change `input`.
  - Check: `test_cycle_w.py`.
  - WP: WP-04

- AC-006 · Docs and release 2.25.0
  - Expected:
    - the version is at least 2.25.0;
    - `keys[keys.index("2.25.0") + 1] == "2.24.23"` over `list(upgrade.NOTES)`, and its notes name `167`, `220`, `221` and `155`;
    - `docs/how-it-works.md` holds `cut_after`, `qa_test_repairs`, `mechanical_closed` and `cache_write`, and does not hold `2.25.0`;
    - no `plugin[` line in `test_acceptance_v222.py` names `2.24.23`;
    - `quality` exits 0.
  - Must not: pin the version in the docs.
  - Check: `test_cycle_w.py`, skipped outside the flow's repo.
  - WP: WP-05

### Work packages

#### WP-01 · verify: the cut and qa_suspects

- Wave: 1.
- Files: `.claude/bin/verification.py`, `.claude/bin/test_failure_evidence.py`.
- Contracts: implements `run_phases(classify=)`, the cut and `qa_suspects`. Consumed by signature by WP-02.
- ACs: AC-001, AC-002.
- Patterns to mirror: `.claude/bin/verification.py:398-410`, `.claude/bin/verification.py:464-473`.
- Gotchas:
  - `retry_flaky` must run before classification, inside the loop, exactly as today.
  - The `quality` phase is classified like any phase and never cut. A blocking `quality` cuts nothing: it runs last.
  - `test_quality.py:366-400` expects `quality` in `blocking` after a regression.
  - `test_agentic.py:496-498` expects the six names in order: the skipped entries keep the order.
- Validation:
  - `python3 -m unittest discover -s .claude/bin -p test_agentic.py`;
  - `python3 -m unittest discover -s .claude/bin -p test_quality.py`;
  - `python3 -m unittest discover -s .claude/bin -p test_failure_evidence.py`;
  - `python3 -m unittest discover -s .claude/bin -p test_cycle_w.py -k ac_001 -k ac_002`.

#### WP-02 · Engines: the QA test repair and the mechanical re-check

- Wave: 1.
- Files:
  - `.claude/bin/pipeline.py`;
  - `.claude/bin/pipeline_repair.py`;
  - `.claude/bin/findings.py`;
  - `.claude/workflows/agentic-implement.js`;
  - `.claude/workflows/pipeline-spec.json`;
  - `.claude/bin/conformance.json`;
  - `.claude/bin/test_pipeline.py`;
  - `.claude/bin/test_workflow.mjs`;
  - `.claude/agents/qa.md`;
  - `.claude/commands/implement.md`.
- Contracts: implements the repair, the re-check, `mechanical_kind` and `mechanical_args`. Consumes `qa_suspects` and the `mechanical` command by signature.
- ACs: AC-003, AC-004.
- Patterns to mirror: `.claude/bin/pipeline_repair.py:82-112`, `.claude/workflows/agentic-implement.js:1051-1064`.
- Gotchas:
  - `.claude/quality-baseline.json` is never owned. Before WP-02 runs, the maintainer sets the JS file's stored `lines` to 1320 by hand (section 10); check: `grep -A2 'agentic-implement.js' .claude/quality-baseline.json` shows `"lines": 1320`. Its `long_lines` stays 64, so WP-02 adds no long line.
  - Keep the text "security and green acceptance" in the workflow (`test_cycle_p.py:102` checks it).
  - `implement.md` keeps exactly one line starting `- **Usage` (`test_native_usage.py:243`).
  - `pipeline.py` has 775 lines against 800, and `Pipeline.judge` 71 against 73. `repair_qa_tests` and `close_mechanical` are `RepairMixin` methods in `pipeline_repair.py`; `failed_verification` gains the repair call and `judge` exactly one line (`self.close_mechanical()`).
  - `test_pipeline.py` (751 lines) and `test_workflow.mjs` (762) have no stored allowance: each stays at most 800 lines.
  - In the conformance world, the QA repair and QA's own pass take answers from the same `qa` list, in call order (`test_pipeline.py:129-131`): the AC-003 scenario lists the repair's answer first.
  - Summaries: `qa_test_repairs` as `[{files, status}]`, and `mechanical_closed` as `[item type]`, both in `test_pipeline.py` (summary and compared keys) and `test_workflow.mjs`.
  - The test world answers `mechanical` only through `gate_fail` (prefix `mechanical`). Elsewhere it answers nothing usable, which closes nothing.
  - `qa.md` gains one line on the repair prompt. `implement.md` gains report lines for `qa_test_repairs`, `mechanical_closed` and a phase's `cut_after`.
- Validation:
  - `node .claude/bin/test_workflow.mjs`;
  - `python3 -m unittest discover -s .claude/bin -p test_pipeline.py`;
  - `python3 -m unittest discover -s .claude/bin -p test_cycle_w.py -k ac_003 -k ac_004`.

#### WP-03 · The mechanical gate command

- Wave: 1.
- Files:
  - `.claude/bin/mechanical.py`;
  - `.claude/bin/agentic.py`;
  - `.claude/bin/installer.py`;
  - `.claude/bin/test_definitions.py`.
- Contracts: implements `mechanical.check` and `agentic.py mechanical`.
- ACs: AC-004 (the checks of `mechanical.check`).
- Patterns to mirror: `.claude/bin/repo_scan.py:412-421`, `.claude/bin/quality.py:199-262`.
- Gotchas:
  - Import `quality` and `verification.quality_state` lazily inside `check`, as `agentic.py` imports its siblings.
  - Never raise.
  - Add the command to `agentic.py`'s `COMMANDS` table and to its module docstring's `Subcommands:` list
    (`test_definitions.py:507` compares them), and move `test_definitions.py:510`'s count from 42 to 43
    (comment `0062: mechanical`).
  - `mechanical_args` callers pass at most 40 items (`PIN_MAX_ARGS`, `findings.py`); `check` handles any number.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_cycle_w.py -k ac_004`.

#### WP-04 · cache_write

- Wave: 1.
- Files:
  - `.claude/bin/launch.py`;
  - `.claude/bin/core.py`;
  - `.claude/bin/workflow_usage.py`;
  - `.claude/bin/receipt.py`;
  - `.claude/bin/test_launcher.py`;
  - `.claude/bin/test_native_usage.py`;
  - `.claude/bin/test_workflow_usage.py`.
- Contracts: implements AC-005, and adds `"mechanical"` to `SEQ_COMMANDS` for WP-02 and WP-03.
- ACs: AC-005.
- Patterns to mirror: `.claude/bin/launch.py:208-218`, `.claude/bin/workflow_usage.py:53-69`.
- Gotchas: the existing usage tests compare whole dicts, so they gain `cache_write` with the value their fixtures imply (`test_native_usage.py:35-48`, `test_launcher.py:114-124`).
- Validation:
  - `python3 -m unittest discover -s .claude/bin -p test_launcher.py`;
  - `python3 -m unittest discover -s .claude/bin -p test_native_usage.py`;
  - `python3 -m unittest discover -s .claude/bin -p test_workflow_usage.py`;
  - `python3 -m unittest discover -s .claude/bin -p test_cycle_w.py -k ac_005`.

#### WP-05 · Docs and release 2.25.0

- Wave: 2.
- Files:
  - `docs/how-it-works.md`;
  - `.claude-plugin/plugin.json`;
  - `.claude/bin/upgrade.py`;
  - `.claude/flow-budget.json`;
  - `.claude/bin/test_acceptance_v222.py`.
- ACs: AC-006.
- Patterns to mirror: `.claude/bin/upgrade.py:156-161`.
- `how-it-works.md`: the verification paragraph (cut and `cut_after`, and line 179's "verification still runs the whole command, once per cycle", which becomes "unless an earlier phase blocked"), the fix paragraph (`qa_test_repairs`), the glossary's reflex or pending entry (`mechanical_closed`), and the usage paragraph (`cache_write`).
- `.claude/flow-budget.json`: measure after every other package and after this package's own `upgrade.py` edit, with a `why` naming 2.25.0.
- Validation:
  - `python3 -m unittest discover -s .claude/bin -p test_lean.py`;
  - `python3 -m unittest discover -s .claude/bin -p test_cycle_w.py -k ac_006`.

```json wp-manifest
{
  "maintainer": true,
  "stack": ["python", "typescript"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(node .claude/bin/test_workflow.mjs)", "Bash(python3 .claude/bin/agentic.py quality)"],
  "acceptance": {"files": [".claude/bin/test_cycle_w.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_w.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": ["docs/assets/"], "codemap": null},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [], "files": [".claude/bin/verification.py", ".claude/bin/test_failure_evidence.py"],
     "acs": ["AC-001", "AC-002"], "mirror": [".claude/bin/verification.py:398-410", ".claude/bin/verification.py:464-473"]},
    {"id": "WP-02", "wave": 1, "depends_on": [], "files": [".claude/bin/pipeline.py", ".claude/bin/pipeline_repair.py", ".claude/bin/findings.py", ".claude/workflows/agentic-implement.js", ".claude/workflows/pipeline-spec.json", ".claude/bin/conformance.json", ".claude/bin/test_pipeline.py", ".claude/bin/test_workflow.mjs", ".claude/agents/qa.md", ".claude/commands/implement.md"],
     "acs": ["AC-003", "AC-004"], "mirror": [".claude/bin/pipeline_repair.py:82-112", ".claude/workflows/agentic-implement.js:1051-1064"]},
    {"id": "WP-03", "wave": 1, "depends_on": [], "files": [".claude/bin/mechanical.py", ".claude/bin/agentic.py", ".claude/bin/installer.py", ".claude/bin/test_definitions.py"],
     "acs": ["AC-004"], "mirror": [".claude/bin/repo_scan.py:412-421", ".claude/bin/quality.py:199-262"]},
    {"id": "WP-04", "wave": 1, "depends_on": [], "files": [".claude/bin/launch.py", ".claude/bin/core.py", ".claude/bin/workflow_usage.py", ".claude/bin/receipt.py", ".claude/bin/test_launcher.py", ".claude/bin/test_native_usage.py", ".claude/bin/test_workflow_usage.py"],
     "acs": ["AC-005"], "mirror": [".claude/bin/launch.py:208-218", ".claude/bin/workflow_usage.py:53-69"]},
    {"id": "WP-05", "wave": 2, "depends_on": ["WP-01", "WP-02", "WP-03", "WP-04"], "files": ["docs/how-it-works.md", ".claude-plugin/plugin.json", ".claude/bin/upgrade.py", ".claude/flow-budget.json", ".claude/bin/test_acceptance_v222.py"],
     "acs": ["AC-006"], "mirror": [".claude/bin/upgrade.py:156-161"]}
  ]
}
```

## 9. Test strategy
- Before WP-02: the maintainer raises the JS file's stored `lines` to 1320 in `.claude/quality-baseline.json` by hand, and the plan's `baseline` is taken after that.
- Temporary repos for `verify`, `mechanical` and the usage records.
- Conformance scenarios run on both engines for the repair and the re-check.
- `test_cycle_w.py` is written first.
- The plan is executed by hand.

## 10. Decisions

| Decision | Discarded | Why |
|---|---|---|
| Cut every phase after the first blocking one (user's choice) | Cut only acceptance | The phases are ordered from cheap to expensive; the next verify after the fix runs them all |
| The cut only in `verify`, never in `baseline` | Both | The baseline must know every phase's state to tell a regression from a pre-existing failure |
| A pre-existing failure does not cut | Cut on any failure | It does not block, so the later phases still say something new |
| `quality` never cut | Cut it too | It is cheap, deterministic and runs last |
| QA repair once per run (user's choice) | Every fix cycle | It bounds the cost and rules out a loop, as the test-file repair does |
| `qa_suspects`, a new key | Reuse `zone_suspects` | `zone_suspects` means "quality lines over a limit"; mixing them would change what it says |
| Mechanical = the `quality` limits (user's choice) | Line width only | The same limits the reviewers get in `quality_limits_text`; `quality` already measures all three |
| Kind deduced from the finding's `rule` text | A new field in Standards' schema | No schema or prompt change; a rule the regex misses stays pending, as today |
| A missing file keeps the item | Close it | Deleting a file is not evidence that the finding was fixed |
| The JS file's stored lines raised from 1260 to 1320 by hand | Moving logic out of the workflow file | The workflow is one script, and both engines' new behaviour needs about 35 JS lines; the long-line count stays at 64 |
| `cache_write` beside `input`, `input` unchanged | Take it out of `input` | Earlier receipts and budgets stay comparable |
| Version 2.25.0 | 2.24.24 | It changes what verify runs and how a failure is routed |

Contracts designed twice:
- **The cut.** A: `run_phases(classify=)` classifies each phase as it runs and cuts in the loop. B: `verify` runs the phases one by one itself, leaving `run_phases` to `baseline`. A is chosen: one loop for both callers, and the baseline path is untouched because it passes no `classify`.
- **The QA repair's place.** A: in `failed_verification`, right before the `NO_OWNER` stop, then re-verify. B: let the run go on to the review and give QA's own pass the failing lines. A is chosen: B would review and QA-check code whose verification is red, and QA's full pass costs far more than a repair of named tests.

## 11. Risks and open questions
- With the cut, a fix cycle sees the evidence of the first blocking phase only. A package whose failure was in a later phase is found at the next verify, which can cost it one more of its fix attempts. Rollback: install 2.24.23.
- The rule-text regex can miss a mechanical finding worded differently. It then stays pending, as today.
- QA's repair can turn a test green by loosening it. The repair runs in QA's zone and the next verify runs the whole suite, but the decision is QA's. The record (`qa_test_repairs`) shows it for the person.
- How the retro's long-line findings stayed in its result was not reproduced here (#221). The re-check closes them whatever the path.
- `qa_suspects` needs a failing line that names the file (pytest's `FAILED qa/test_x.py::t`, Pester's script path). A runner that prints only a test's name (unittest's `FAIL: t (test_x.T)`) gives none, and the run stops with `NO_OWNER` as today.

## Annex A · Conflict scan

| Pair | Shared contract | Conflict |
|---|---|---|
| WP-01 · WP-02 | `qa_suspects` in verify's JSON | WP-02 reads `files` and `lines` only; the test world supplies them through `verify` answers |
| WP-02 · WP-03 | The `mechanical` command's argument and answer format | Fixed in section 6; the conformance scenario supplies the answer |
| WP-03 · WP-04 | `SEQ_COMMANDS` (WP-04's file) gains `mechanical` | Written by WP-04 only |
| WP-01's code · existing tests | `test_agentic.py:496-498`, `test_quality.py:366-400` | Kept: order and the quality phase unchanged |
| WP-04's code · existing tests | The whole-dict usage tests | WP-04 owns and updates them |

# Architecture: verify and baseline print a bounded JSON, and save-result accepts any path to the result and unwraps the Workflow's result (issues 203 and 205; agentic-flow 2.24.18)
Type: fix · Size: standard

## 1. Goal

**Issue 203.** In run 2 of the xmm-test-tool nightly, verification had 12 failures. The gatekeeper's answer to `verify` came back `[truncated]`, the workflow could not parse it, and the run stopped with "no usable result" before the fix cycle. The workflow has no disk access, so it only gets what the gatekeeper's Bash answer carries. That answer is cut once it is long enough. Claude Code cuts a Bash output at a size it sets; this run's limit was not measured.

After this change, `verify` and `baseline` write their whole JSON to `.claude/state/runs/verify.json` and `.claude/state/runs/baseline-full.json` (never to `BASELINE`, `.claude/state/baseline.json`, which verify reads its known failures from) and print a version bounded to `PRINT_MAX_CHARS` (12000). To fit, it trims the long lists step by step. When it trims, it says so: `"trimmed": true` and `"full": "<path>"`.

Reproduction: 12 failing tests, each with a 300-character line, across two packages. This gives a verify JSON of about 30,000 characters: the 8-line tail of each phase, 10 failing lines per phase, and 20 own lines per suspect. This figure is computed from the caps in `verification.py:43-48`, not measured on a real run.

**Issue 205.** `save-result` refuses an absolute path to `.agentic-result.json`. It also saves the Workflow tool's wrapper (`{summary, agentCount, logs, result: {...}}`) instead of the run's result. After this change, it accepts any spelling that resolves to `ROOT/.agentic-result.json`. When it finds the wrapper, it saves the `result` object, keeping `summary` and `agentCount` under `workflow`.

## 2. Scope

### Included

- `verification.py`:
  - `PRINT_MAX_CHARS`;
  - `bounded(data, full_path)`;
  - `verify` and `baseline` write the full JSON and print the bounded one.
- `agentic.py`: the path check and the unwrapping in `cmd_save_result`.
- Release 2.24.18.

### Excluded (non-goals)

- Raising Claude Code's output limit through its settings. Whether a cloud session or the classifier honours such a setting is not verified.
- The engines. They read the same keys, and a trimmed list is simply shorter.

## 4. Repository structure

```
.claude/bin/verification.py              WP-01  PRINT_MAX_CHARS, bounded; verify and baseline print it
.claude/bin/agentic.py                   WP-01  save-result: any path to the result file; unwrap the Workflow wrapper
.claude/bin/test_bounded_json.py         WP-01  new: unit tests of bounded
docs/how-it-works.md                     WP-02
.claude-plugin/plugin.json               WP-02  2.24.18
.claude/bin/upgrade.py                   WP-02  NOTES["2.24.18"]
.claude/flow-budget.json                 WP-02
.claude/bin/test_acceptance_v222.py      WP-02  its version pin
.claude/bin/test_cycle_q.py              AT
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| The caps that size the verify JSON: `MAX_FAILING_LINES` 10, `SUSPECT_MAX_LINES` 20, `MAX_TAIL_LINE` 300 | `.claude/bin/verification.py:43-48` | `bounded` trims below them only when the whole JSON is too long | read |
| `baseline` and `verify` print their JSON at the end | `.claude/bin/verification.py:541`, `.claude/bin/verification.py:596-599` | Each writes the full JSON to its file, then prints `bounded(...)` | read |
| The workflow reads verify's JSON from the gatekeeper's text (`lastJson(v.output)`); its consumers use `phases[].failing_lines`, `new_failures`, `tail`, `suspects[wp].lines`, `blocking` and `ok`, and cope with a missing `tail` or `lines` (`p.tail || []`, `.get(...) or []`) | `.claude/workflows/agentic-implement.js:1206`, `.claude/workflows/agentic-implement.js:543-558`, `.claude/bin/findings.py:240-264` | Steps 3-4 may remove `tail` and `lines`; failing_lines and new_failures are never shortened (QA triage, design 0036) | read |
| `save-result` accepts only the exact relative name, and saves `data` as it came | `.claude/bin/agentic.py:310-331`, `.claude/bin/installer.py:35` | Resolve the path and compare it with `ROOT / RESULT_FILE`; unwrap a dict `result` | read |

## 6. Contracts between modules

```python
# .claude/bin/verification.py
PRINT_MAX_CHARS = 12000  # the printed verify/baseline JSON; the gatekeeper's Bash answer is cut beyond its limit
def bounded(data, full_path):
    """The JSON text of `data`, within PRINT_MAX_CHARS. When it is too long, these steps run one after another,
    stopping at the first that fits:
    1. each phase's tail goes down to 3 lines;
    2. each suspect's lines go down to 5;
    3. tails are removed;
    4. suspects' lines are removed;
    5. every remaining string longer than 120 characters is cut to 120.
    If it still does not fit, it is printed as it is (over the budget), still marked trimmed.
    failing_lines and new_failures are never shortened: QA's triage clears a phase only when its list is shorter
    than QA_TRIAGE_MAX_LINES (10), and a shorter list could hide failures.
    A trimmed text holds "trimmed": true and "full": full_path, the POSIX path relative to ROOT; an untrimmed one has
    neither key. The full file is written with indent=2. Never drops ok, blocking, preexisting_failures, suspects'
    keys, phases' names and statuses."""
```

```python
# .claude/bin/agentic.py, cmd_save_result
# accepts FILE when (ROOT / FILE).resolve() == (ROOT / RESULT_FILE).resolve(); an absolute path counts the same.
# Workflow wrapper: when data["result"] is a dict and data has "summary", "agentCount" or "logs", the saved record is
# data["result"], with "workflow": {"summary": ..., "agentCount": ...} added. The unwrapping happens before usage and
# timings are added, so both land on the run's record.
```

## 7. Conventions

Mirror each module's style, no annotations. Lines are at most 120 characters. Tests are named `test_ac_00N_<behaviour>`. The design is archived by hand as `docs/architecture/0056-bounded-verify-save-result.md`.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · A long verify answer still parses (#203)
  - Scenario: a `Repo(MANIFEST)` (WP-01 owns `src/a.py`, WP-02 owns `src/b/`). Its `verify.tests` prints 40 failing lines of 280 characters each, the even ones naming `src/a.py` and the odd ones `src/b/x.py`, and exits 1.
  - Action: `agentic.py verify`.
  - Expected:
    - exit 3;
    - stdout's last JSON line is at most 12000 characters and parses;
    - it holds `"trimmed": true`, `"full": ".claude/state/runs/verify.json"`, `ok: false`, `blocking: ["tests"]`, and suspects `WP-01` and `WP-02`;
    - `.claude/state/runs/verify.json` holds the untrimmed JSON, longer than 12000 characters.
  - Must not: drop `blocking` or the suspects' keys, shorten `failing_lines` below what verify gives (QA triage relies on it), or trim a short answer: with one short failure there is no `trimmed` key.
  - Check: `test_cycle_q.py`. Fails on `main`: the line is longer than 12000 characters.
  - WP: WP-01

- AC-002 · `save-result` accepts any path to the result, and unwraps the Workflow's result (#205)
  - Scenario: a `Repo`.
  - Action:
    - (a) write `.agentic-result.json` holding `{"summary": "s", "agentCount": 3, "logs": [], "result": {"result": "OK", "fix_cycles": 0}}` and run `save-result <absolute path>`;
    - (b) save a plain record `{"result": "REVIEW"}` through the relative name;
    - (c) try `save-result other.json`.
  - Expected:
    - (a) exits 0; `.claude/state/runs/workflow-result.json` has `result` `OK`, `fix_cycles` 0 and `workflow.agentCount` 3, and no `logs`; the source file is deleted;
    - (b) is saved as it came;
    - (c) still exits 1.
  - Must not: accept a file that is not the result file, or unwrap a record whose `result` is a string.
  - Check: `test_cycle_q.py`. Fails on `main`, because (a) is refused.
  - WP: WP-01

- AC-003 · Docs and release 2.24.18
  - Expected:
    - `plugin.json` version is at least 2.24.18;
    - `NOTES["2.24.18"]` sits directly before `"2.24.17"` and names `203` and `205`;
    - the docs hold `PRINT_MAX_CHARS` or `trimmed`, and do not hold `2.24.18`;
    - `test_acceptance_v222.py:229` pins `"2.24.18"`;
    - `quality` exits 0.
  - Must not: pin a version in the docs.
  - Check: `test_cycle_q.py`, skipped outside the flow's repo.
  - WP: WP-02

### Work packages

#### WP-01 · The bounded JSON and save-result

- Wave: 1.
- Files: `.claude/bin/verification.py`, `.claude/bin/agentic.py`, `.claude/bin/test_bounded_json.py`.
- ACs: AC-001, AC-002.
- Patterns to mirror: `.claude/bin/verification.py:596-599`, `.claude/bin/agentic.py:310-331`.
- Gotchas:
  - `bounded` works on a deep copy, so the full file keeps everything.
  - `ensure_ascii=False`, as today.
  - `quality`: `verify` is close to 60 lines, so add the file write in a helper.
  - Do not touch `.claude/flow-budget.json`: WP-02 raises it (`test_lean` is red in between).
- Validation:
  - `python3 -m unittest discover -s .claude/bin -p test_bounded_json.py`;
  - `python3 -m unittest discover -s .claude/bin -p test_cycle_q.py -k ac_001 -k ac_002`;
  - `python3 -m unittest discover -s .claude/bin -p test_agentic.py`.

#### WP-02 · Docs and release 2.24.18

- Wave: 2.
- Files: `docs/how-it-works.md`, `.claude-plugin/plugin.json`, `.claude/bin/upgrade.py`, `.claude/flow-budget.json`, `.claude/bin/test_acceptance_v222.py`.
- ACs: AC-003.
- Patterns to mirror: `.claude/bin/upgrade.py:156-163`.

```json wp-manifest
{
  "maintainer": true,
  "stack": ["python"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(node .claude/bin/test_workflow.mjs)", "Bash(python3 .claude/bin/agentic.py quality)"],
  "acceptance": {"files": [".claude/bin/test_cycle_q.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_q.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": ["docs/assets/"], "codemap": null},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [], "files": [".claude/bin/verification.py", ".claude/bin/agentic.py", ".claude/bin/test_bounded_json.py"],
     "acs": ["AC-001", "AC-002"], "mirror": [".claude/bin/verification.py:596-599", ".claude/bin/agentic.py:310-331"]},
    {"id": "WP-02", "wave": 2, "depends_on": ["WP-01"], "files": ["docs/how-it-works.md", ".claude-plugin/plugin.json", ".claude/bin/upgrade.py", ".claude/flow-budget.json", ".claude/bin/test_acceptance_v222.py"],
     "acs": ["AC-003"], "mirror": [".claude/bin/upgrade.py:156-163"]}
  ]
}
```

## 10. Decisions

| Decision | Discarded | Why |
|---|---|---|
| Print a bounded JSON and keep the whole one in a file | Print only a path | The workflow has no disk; it only gets the gatekeeper's text |
| Raise no Claude Code output setting | Set a larger Bash output limit | Whether the setting is honoured, or what it costs the agents' context, was not verified |
| A 12000-character budget | Exactly the tool's limit | The limit is not measured, and `seq` wraps verify's answer with other steps, escaped once more |
| Hypotheses tested for #203. H1, the answer is cut by size: consistent with `[truncated]` in the report. H2, the gatekeeper paraphrases: no, the output was cut, not rewritten. H3, the JSON is invalid: no, it is produced by `json.dumps` | | H1 holds |
| Unwrap only a dict `result` next to the wrapper's keys | Unwrap any `result` | A run's own `result` is the string OK or REVIEW |
| Version 2.24.18 | | Fixes |

## 11. Risks and open questions

- Claude Code's real cut limit is not measured. If it is below about 14000 characters for a `seq` answer, the budget must go down.
- A trimmed answer gives the fix cycle fewer evidence lines. The full file keeps them all, for a person.
- Rollback: install 2.24.17.

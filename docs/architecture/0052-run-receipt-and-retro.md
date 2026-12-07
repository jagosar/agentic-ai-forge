# Architecture: a run receipt and a retro command (issues 187 and 65; agentic-flow 2.24.14)
Type: feature · Size: standard

## 1. Goal

This design covers two linked issues:
- **#187, the receipt:** a short summary of a finished run, built only from what the harness recorded, never from what an agent claimed.
- **#65, the retro:** a `/retro` command that analyses a finished run along four axes: cost and time, repeated work, stumbles, and plan adherence. Every finding cites `path:line`. A mechanical mistake becomes a proposed deterministic check, not a prompt line.

The receipt is the retro's deterministic base:
- `agentic.py receipt` reads `.claude/state/runs/workflow-result.json` with no model and prints the receipt, in Markdown or, with `--json`, as data.
- `/retro` runs `agentic.py receipt --json`, hands the JSON to four analyst subagents running in parallel, and writes their findings to `docs/retro/<date>-<slug>.md`.

## 2. Scope

### Included

- A new module, `receipt.py`, with `build_receipt(result, plan_title)` and `render_receipt(receipt)`.
- `agentic.py receipt [--json] [FILE]`.
- `.claude/commands/retro.md`, with `model: sonnet`.
- Registration:
  - `INSTALL_BIN` gains `receipt`;
  - `test_definitions.COMMANDS` gains `retro`.
- `/implement` presents the receipt first.
- Release 2.24.14.

### Excluded (non-goals)

- A retro that changes code or opens issues by itself: it writes a report, and a person decides.
- A before-and-after measurement with the bench.

## 3. Stack

Python 3.9+ (standard library only).

## 4. Repository structure

```
.claude/bin/receipt.py                   WP-01  new: build_receipt, render_receipt
.claude/bin/agentic.py                   WP-01  the receipt command and its usage line
.claude/bin/installer.py                 WP-01  INSTALL_BIN gains receipt
.claude/bin/test_receipt.py              WP-01  new: unit tests
.claude/commands/retro.md                WP-01  new: the /retro command
.claude/commands/implement.md            WP-01  the presentation starts with the receipt
.claude/bin/test_definitions.py          WP-01  COMMANDS gains retro: sonnet
docs/how-it-works.md                     WP-02
.claude-plugin/plugin.json               WP-02  2.24.14
.claude/bin/upgrade.py                   WP-02  NOTES["2.24.14"]
.claude/flow-budget.json                 WP-02
.claude/bin/test_acceptance_v222.py      WP-02  its version pin
.claude/bin/test_cycle_l.py              AT
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| `save-result` writes the run to `.claude/state/runs/workflow-result.json`, with `timings` and, when it can read them, `usage` (`total`, `by_agent`) | `.claude/bin/agentic.py:291-326`, `.claude/bin/core.py:444-447` | The receipt's input | read |
| The command table and the usage text | `.claude/bin/agentic.py:18-48`, `.claude/bin/agentic.py:470-485` | `receipt` is added to both | read |
| `INSTALL_BIN` | `.claude/bin/installer.py:19-22` | Gains `receipt` | read |
| A test checks the frontmatter model of each of the flow's commands | `.claude/bin/test_definitions.py:47`, `.claude/bin/test_definitions.py:256-262` | `COMMANDS` gains `"retro": "sonnet"` | read |
| The run keys the receipt reads: `result`, `failed_stage`, `detail`, `work_packages` (reports with `files`), `verification` (`phases`, `flaky`), `pending`, `not_checked`, `flaky_claims`, `test_file_repairs`, `acceptance_repairs`, `gate_timeouts`, `environment_retries`, `fix_cycles`, `verification_failures`, `agent_calls`, `timings` (`gaps`), `usage` | `.claude/workflows/agentic-implement.js:392` | Read defensively: an older result may lack any of them | read |

## 6. Contracts between modules

```python
# .claude/bin/receipt.py
BLOCKING_SEVERITIES = ("critical", "high")
def build_receipt(result, plan_title=None):
    """A dict built only from the run's record. Never raises on a missing or ill-typed key. Its keys:
    - goal: plan_title;
    - result, failed_stage, detail;
    - changed: {wp: [files]}, from the reports;
    - verified: the phase names whose status is ok;
    - flaky: [{phase, tests}];
    - not_verified: the skipped or timed-out phases, and the not_checked entries as "agent:label: item";
    - risks: {pending: {type: count}, flaky_claims, repairs, gate_timeouts, environment_retries, gaps};
    - approval_needed: [{type, problem or test}], one for each pending item with tier floor or a blocking severity;
    - metrics:
      - agent_calls, fix_cycles;
      - verifications: failures + 1;
      - accepted_packages: reports with DONE or DONE_WITH_CONCERNS;
      - tokens: usage.total input + output, or None;
      - tokens_per_accepted_package: tokens // accepted_packages, when both are known."""
def render_receipt(receipt):
    """The receipt as Markdown: "# Run receipt", then the sections Goal, Result, Changed, Verified, Not verified,
    Risks, Approval needed and Metrics, in that order. An empty section says "none"."""
```

```text
agentic.py receipt [--json] [FILE]
  FILE defaults to .claude/state/runs/workflow-result.json; the goal is the first heading of architecture.md.
  Exit 1 with a message when the file is missing or not a JSON object. Prints the Markdown, or the JSON with --json.
```

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · The receipt is built from the record alone (#187)
  - Scenario: a run record with:
    - `result: REVIEW`;
    - two reports: WP-01 `DONE` with `files: ["src/a.py"]`, and WP-02 `BLOCKED`;
    - verification phases `tests` (status ok) and `lint` (skipped), and `flaky: [{"phase": "tests", "tests": ["e2e_a"]}]`;
    - two pending items: a `flaky test` with tier `floor`, and a `no WP` with severity `low`;
    - `not_checked: [{"agent": "qa", "label": "QA", "items": ["perf"]}]`;
    - `usage.total: {input: 900, output: 100}`.
  - Action: `receipt.build_receipt(record, "X")`.
  - Expected:
    - `changed` is `{"WP-01": ["src/a.py"]}`;
    - `verified` holds `tests`;
    - `not_verified` holds `lint` and `qa:QA: perf`;
    - `risks.pending` is `{"flaky test": 1, "no WP": 1}`;
    - `approval_needed` has one item;
    - the metrics hold `accepted_packages` 1, `tokens` 1000 and `tokens_per_accepted_package` 1000;
    - `render_receipt` starts with `# Run receipt` and holds the eight section names.
  - Must not:
    - count a blocked package as accepted;
    - raise on an empty record: `{}` gives a receipt whose sections say "none".
  - Check: `test_cycle_l.py`.
  - WP: WP-01

- AC-002 · `agentic.py receipt`
  - Scenario: a `Repo` with a record in `.claude/state/runs/workflow-result.json`.
  - Expected:
    - `receipt` exits 0 and prints `# Run receipt`;
    - `receipt --json` prints JSON with a `metrics` key;
    - with no record, it exits 1.
  - Check: `test_cycle_l.py`.
  - WP: WP-01

- AC-003 · The `/retro` command
  - Expected:
    - `.claude/commands/retro.md`:
      - has `model: sonnet`;
      - holds `agentic.py receipt --json`;
      - names the four axes: `cost and time`, `repeated work`, `stumbles` and `plan adherence`;
      - requires `path:line`;
      - writes to `docs/retro/`;
      - turns a mechanical mistake into a proposed deterministic check.
    - `implement.md` holds `agentic.py receipt`.
    - `installer.INSTALL_BIN` names `receipt`.
  - Check: `test_cycle_l.py`.
  - WP: WP-01

- AC-004 · Docs and release 2.24.14
  - Expected:
    - `plugin.json` version is at least 2.24.14;
    - `NOTES["2.24.14"]` comes directly before `"2.24.13"` and names `65` and `187`;
    - the docs hold `receipt` and `/retro`, and do not hold `2.24.14`;
    - no stale version pin;
    - `agentic.py quality` exits 0.
  - WP: WP-02

### Work packages

#### WP-01 · The receipt and /retro

- Wave: 1.
- Files: `.claude/bin/receipt.py`, `.claude/bin/agentic.py`, `.claude/bin/installer.py`, `.claude/bin/test_receipt.py`, `.claude/commands/retro.md`, `.claude/commands/implement.md`, `.claude/bin/test_definitions.py`.
- ACs: AC-001, AC-002, AC-003.
- Patterns to mirror: `.claude/bin/agentic.py:291-326`.

#### WP-02 · Docs and release 2.24.14

- Wave: 2.
- Files: `docs/how-it-works.md`, `.claude-plugin/plugin.json`, `.claude/bin/upgrade.py`, `.claude/flow-budget.json`, `.claude/bin/test_acceptance_v222.py`.
- ACs: AC-004.
- Patterns to mirror: `.claude/bin/upgrade.py:156-163`.

```json wp-manifest
{
  "maintainer": true,
  "stack": ["python"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(node .claude/bin/test_workflow.mjs)", "Bash(python3 .claude/bin/agentic.py quality)"],
  "acceptance": {"files": [".claude/bin/test_cycle_l.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_l.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": ["docs/assets/"], "codemap": null},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [], "files": [".claude/bin/receipt.py", ".claude/bin/agentic.py", ".claude/bin/installer.py", ".claude/bin/test_receipt.py", ".claude/commands/retro.md", ".claude/commands/implement.md", ".claude/bin/test_definitions.py"],
     "acs": ["AC-001", "AC-002", "AC-003"], "mirror": [".claude/bin/agentic.py:291-326"]},
    {"id": "WP-02", "wave": 2, "depends_on": ["WP-01"], "files": ["docs/how-it-works.md", ".claude-plugin/plugin.json", ".claude/bin/upgrade.py", ".claude/flow-budget.json", ".claude/bin/test_acceptance_v222.py"],
     "acs": ["AC-004"], "mirror": [".claude/bin/upgrade.py:156-163"]}
  ]
}
```

## 10. Decisions

All of these were taken in auto mode, at the user's request.

| Decision | Discarded | Why |
|---|---|---|
| The receipt and the retro in one cycle, with the retro built on the receipt | Two separate cycles | The retro needs the same deterministic facts |
| The receipt reads only the run's record, with no model | Asking an agent to summarise | It shows what the harness can prove (the "Harness Engineering" article, section 12) |
| Cost is measured as tokens per accepted package, plus the number of verifications (the comment on #187) | Dollars | Tokens are recorded whenever usage is; the price per model changes |
| `/retro` writes a report and proposes checks; a person turns them into issues | Opening issues itself | Opening an issue acts outside the repository, and Results→Issues owns that |
| `/retro` runs on Sonnet, and its analysts are subagents | Opus | The analysis reads JSON and the state files, and the person decides afterwards |
| Version 2.24.14 | 2.25.0 | The change only adds things |

## 11. Risks and open questions

- The retro is only as good as the analysts' prompts. The receipt's numbers keep it grounded.
- Rollback: install 2.24.13.

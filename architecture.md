# Architecture: agents are told where to claim from and never run the flow in the background, and validate warns when a suite nears its timeout (issues 231 and 228; agentic-flow 2.27.1)
Type: fix · Size: standard

## 1. Goal

Three agent-environment problems from xmm-test-tool nightly cycles 32-33 (batch #232).

- **#231, part 1:** an agent whose shell starts outside the repository cannot claim its zone. Running `python3 .claude/bin/agentic.py claim X` fails, because the file is not found from that directory. The hook does not recognise an absolute Windows path (`C:\...\agentic.py claim X`) as a claim either (`CLAIM_RE`, `guardrail.py:34`). The agent's next write is then refused with "First of all, run ... claim", which gives no hint about the working directory.
- **#231, part 2:** QA started `agentic.py suite` in the background and could not stop it, because subagents have no `TaskStop`.
- **#228:** nothing warns that a suite is getting close to its timeout. In cycle 33 the acceptance suite took about 5500 s against a 1400 s worker timeout and a 1500 s gate. A worker was killed, and the run ended `REVIEW` after the time was already spent.

After this change (the user's choices):
- The claim pattern accepts an absolute path to `agentic.py`, including a Windows one or a quoted one.
- When the agent's shell (`cwd` in the hook's input) is outside the repository, the "claim first" refusal names that directory and the repository root to `cd` to.
- The hook refuses a Bash call with `run_in_background` that runs `agentic.py`, from any subagent (`agent_id`) or package (`AGENTIC_WP`), not only the flow's agent types: no subagent can stop a background task.
- `validate`, which `/implement` runs before launching, reads the last run's command log and warns for each command that took at least 80 % of its limit. The limit is the one the command was really cut at: `min(command_timeout_s, budget_s())`, or `GATE_TIMEOUT_S` for a gate's run.

Reproduction: on `main` (2.27.0), run through the hook (`Repo.run("hook")`, a QA agent `q1`):
- `python3 C:\repo\.claude\bin\agentic.py claim QA` exits 2 with `First of all, run ... claim <ID>` and leaves no claim: the hook did not read it as a claim.
- The same refusal names no directory.
- A Bash call `agentic.py suite` with `run_in_background: true` from QA passes.
- `validate` prints no warning after a logged acceptance run of 850 s with `command_timeout_s` at 900.

## 2. Scope

### Included
- `guardrail.py`: `CLAIM_RE`, the background refusal, and the cwd hint in `require_claim`.
- `core.py`: `outside_repo_hint(cwd)`, `FLOW_COMMAND_RE` and `BACKGROUND_REFUSAL`.
- `command_log.py`: `suite_time_warnings()`.
- `agentic.py`: `validate` prints those warnings.
- Docs and release 2.27.1.

### Excluded (non-goals)
- Projecting times from per-file timings: the flow does not record them.
- Refusing other commands run in the background (a test server the agent stops itself).
- Changing the worker timeout of the fallback engine.
- #224, which gets its own plan.

## 3. Stack
Python 3.9+ (standard library only).

## 4. Repository structure
```
.claude/bin/guardrail.py                 WP-01  CLAIM_RE, the background refusal, the cwd hint in require_claim
.claude/bin/core.py                      WP-01  outside_repo_hint, FLOW_COMMAND_RE, BACKGROUND_REFUSAL
.claude/bin/command_log.py               WP-02  suite_time_warnings, NEAR_TIMEOUT_SHARE
.claude/bin/agentic.py                   WP-02  validate prints suite_time_warnings
docs/how-it-works.md                     WP-03
.claude-plugin/plugin.json               WP-03  2.27.1
.claude/bin/upgrade.py                   WP-03  NOTES["2.27.1"]
.claude/flow-budget.json                 WP-03
.claude/bin/test_acceptance_v222.py      WP-03  its version pin
.claude/bin/test_cycle_za.py             AT
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| The claim pattern; the hook reads a claim by `fullmatch` | `.claude/bin/guardrail.py:34`, `.claude/bin/guardrail.py:311-322` | The script part also matches `[\w./\\:-]*` and a quoted path ending in `agentic.py` | read |
| The checks for everyone, before the claim | `.claude/bin/guardrail.py:297-309` | The background refusal goes here, after the `release` refusal, for `agent_id or owner_id` | read |
| The claim requirement | `.claude/bin/guardrail.py:364-369` | Its block text gains `outside_repo_hint(data.get("cwd"))` at the end | read |
| `guard` passes the hook's input `data` (with `cwd`) | `.claude/bin/guardrail.py:475-497` | Unchanged | read |
| `guardrail.py` has 791 lines (limit 800) and is not in the quality baseline | `.claude/bin/guardrail.py:1-791` | At most 9 lines more; the hint lives in `core.py` | read |
| The command log: one JSON line per run, with `command`, `seconds`, `exit`, `cached` and `by` | `.claude/bin/command_log.py:144-149`, `.claude/bin/command_log.py:150-178`, `.claude/bin/command_log.py:213-227` | `suite_time_warnings` reads `_lines()` | read |
| The log is emptied when a run starts (`pipeline-plan`), after `/implement`'s validate | `.claude/bin/command_log.py:189-197`, `.claude/bin/agentic.py:238-244`, `.claude/commands/implement.md:21` | So validate still sees the last run's log | read |
| `command_timeout_s` and the existing timeout warning | `.claude/bin/command_log.py:35-41`, `.claude/bin/command_log.py:78-85` | Mirror `timeout_warnings` | read |
| `validate` prints warnings | `.claude/bin/agentic.py:221-231` | Add `+ command_log.suite_time_warnings()` | read |
| The gate's timeout | `.claude/bin/core.py:58` | `GATE_TIMEOUT_S` for callers starting with `gate:` | read |
| Hook tests: `bash_payload`, `Repo.run("hook", stdin=...)` | `.claude/bin/test_agentic.py:96-100`, `.claude/bin/test_release_claims.py:23-36` | The AT tests mirror them | read |
| The release notes, 2.x newest first | `.claude/bin/upgrade.py:156-170` | `NOTES["2.27.1"]` before `"2.27.0"` | read |

## 5. Data model
No new data. The warnings read `.claude/state/commands.jsonl` as it is.

## 6. Contracts between modules

```python
# .claude/bin/core.py
def outside_repo_hint(cwd):
    """Design 0066 (issue 231): "" when cwd is empty, cannot be resolved (OSError, RuntimeError, ValueError), or is
    inside ROOT (both resolved).
    Otherwise, with <cwd> as given and <ROOT> resolved:
    " Your shell is in <cwd>, outside the repository: run `cd \"<ROOT>\"` first, then the claim." """

FLOW_COMMAND_RE = re.compile(r"(?<![\w.-])agentic\.py(?![\w.-])")  # not .agentic-tmp/, agentic-ai-forge, agentic/
BACKGROUND_REFUSAL = ("run the flow's commands (agentic.py) in the foreground: a subagent cannot stop a background "
                      "task. Run it again without run_in_background.")

# .claude/bin/command_log.py
NEAR_TIMEOUT_SHARE = 0.8  # a starting value, not measured

def suite_time_warnings():
    """Design 0066 (issue 228): one warning per command of the last run's log whose longest non-cached run took at
    least NEAR_TIMEOUT_SHARE of its limit (GATE_TIMEOUT_S when `by` starts with "gate:", else
    min(command_timeout_s(), budget_s()), the cut a command really gets). Runs are grouped by (command, limit); each
    group gives at most one warning, from its longest run, in the order of the group's first line. Only lines with a string `command` and a number in `seconds` count (step lines have no `command`, raw
    agent runs have `seconds` null); `by` defaults to "". The warning:
    "<command> took <s> s in the last run (<by>), <p> % of its <limit> s limit: raise command_timeout_s in
    .claude/agentic.json, or scope the suite (acceptance.files_command, scoped_tests)"
    <s>, <limit> and <p> are rounded with round(); <p> is 100 * s / limit. No log, or no line that counts: []."""
```

- `CLAIM_RE` (guardrail), split over two lines to stay within 120 characters: the script part becomes `(?:"[^"]*agentic(?:\.py)?"|'[^']*agentic(?:\.py)?'|[\w./\\:-]*agentic(?:\.py)?)`. The rest of the pattern is unchanged.
- The background refusal (guardrail, `universal_checks`): when `tool == "Bash"`, `agent_id or owner_id`, `tinput.get("run_in_background")` is true and `FLOW_COMMAND_RE.search(command)`, `block(BACKGROUND_REFUSAL)`.

- `require_claim`'s text: today's sentence followed by `outside_repo_hint(data.get("cwd"))`.

## 7. Conventions
- Mirror each module's style.
- Lines of at most 120 characters.
- Tests named `test_ac_00N_<behaviour>`.
- Archived by hand as `docs/architecture/0066-agent-cwd-background-and-suite-time.md`, with its line in `docs/architecture/README.md`.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · An absolute path to agentic.py claims, and the claim refusal names the directory (#231)
  - Scenario: `test_release_claims.Case`.
  - Action:
    - an agent (`q1`, qa) runs `python3 C:\repo\.claude\bin\agentic.py claim QA`;
    - an agent (`q2`, qa) runs `python3 "C:\my repo\.claude\bin\agentic.py" claim QA`;
    - an agent (`i1`, implementer) with no claim writes a file, with `cwd` `/elsewhere`.
  - Expected:
    - `q1` holds `QA`;
    - `q2` is refused with `was already claimed` (its claim was read);
    - `i1` is refused with `First of all, run`, `Your shell is in /elsewhere` and the repository's root.
  - Must not: add the hint when `cwd` is inside the repository, or when it is missing.
  - Check: `test_cycle_za.py`. It fails on `main`.
  - WP: WP-01

- AC-002 · A flow command in the background is refused to the flow's agents (#231)
  - Scenario: a temporary repo with the manifest.
  - Action: QA (`q1`) claims `QA`, then makes a Bash call `python3 .claude/bin/agentic.py suite` with `run_in_background: true`.
  - Expected: exit 2, stderr holds `in the foreground` and `run_in_background`.
  - Must not:
    - refuse the same call without `run_in_background`;
    - refuse it from the main thread (no `agent_id`, no `AGENTIC_WP`);
    - refuse another command in the background (`python3 server.py`, and `python3 server.py > .agentic-tmp/server.log 2>&1`).
  - Check: `test_cycle_za.py`. It fails on `main`.
  - WP: WP-01

- AC-003 · validate warns when the last run's suite neared its timeout (#228)
  - Scenario: a temporary repo with the manifest (`test_agentic.Repo(MANIFEST)`, which copies the flow's `.claude/settings.json`: `BASH_MAX_TIMEOUT_MS` 1800000, so `budget_s()` is 1740), `command_timeout_s` at its default of 900 (so the limit is 900), whose `.claude/state/commands.jsonl` holds:
    - an acceptance run `{"command": "python3 acc.py", "seconds": 850, "by": "verify", "cached": false}`;
    - a step line `{"step": "verify", "seconds": 600}`;
    - a raw agent run `{"command": "python3 acc.py x", "seconds": null, "by": "raw:WP-01"}`;
    - a gate run `{"command": "python3 acc.py a.py", "seconds": 700, "by": "gate:WP-01", "cached": false}`;
    - a cached line `{"command": "python3 acc.py", "seconds": 0.0, "by": "agent", "cached": true}`;
    - a run `{"command": "python3 t.py", "seconds": 100, "by": "verify", "cached": false}`.
  - Action: `agentic.py validate`.
  - Expected:
    - exit 0;
    - one line `warning: python3 acc.py took 850 s in the last run (verify), 94 % of its 900 s limit: ...`;
    - one line `warning: python3 acc.py a.py took 700 s in the last run (gate:WP-01), 83 % of its 840 s limit: ...`;
    - no line for the 100 s run.
  - Must not:
    - warn without a log;
    - warn on a line whose `seconds` is `null` (a raw agent run);
    - make validate fail.
  - Check: `test_cycle_za.py`. It fails on `main`.
  - WP: WP-02

- AC-004 · Docs and release 2.27.1
  - Expected:
    - the version is at least 2.27.1;
    - `keys[keys.index("2.27.1") + 1] == "2.27.0"` over `list(upgrade.NOTES)`, and the notes name `231` and `228`;
    - `docs/how-it-works.md` holds `run_in_background` and `80 %`, and does not hold `2.27.1`;
    - no `plugin[` line in `test_acceptance_v222.py` names `2.27.0` (written `"2.27." + "0"` in the test);
    - `quality` exits 0.
  - Must not: pin the version in the docs.
  - Check: `test_cycle_za.py`, skipped outside the flow's repo.
  - WP: WP-03

### Work packages

#### WP-01 · Claims from anywhere, and no flow command in the background

- Wave: 1.
- Files: `.claude/bin/guardrail.py`, `.claude/bin/core.py`.
- ACs: AC-001, AC-002.
- Patterns to mirror: `.claude/bin/guardrail.py:297-309`, `.claude/bin/guardrail.py:364-369`.
- Gotchas:
  - `guardrail.py` may grow by 9 lines at most (800): the regex and the text live in `core.py`; the check is 2 lines, the claim pattern 1 more, the hint 1, the import 0 to 1.
  - The background check reads the raw command (`tinput["command"]`) and uses `re.search`.
  - `outside_repo_hint` resolves both paths, with `Path(cwd).resolve()` inside a `try` (`OSError` gives "").
  - Neither file is in the quality baseline: no new line over 120 characters.
- Validation:
  - `python3 -m unittest discover -s .claude/bin -p test_guardrail.py`;
  - `python3 -m unittest discover -s .claude/bin -p test_release_claims.py`;
  - `python3 -m unittest discover -s .claude/bin -p test_cycle_za.py -k ac_001 -k ac_002`.

#### WP-02 · The suite-time warning

- Wave: 1.
- Files: `.claude/bin/command_log.py`, `.claude/bin/agentic.py`.
- ACs: AC-003.
- Patterns to mirror: `.claude/bin/command_log.py:78-85`, `.claude/bin/agentic.py:221-231`.
- Gotchas:
  - Import `GATE_TIMEOUT_S` from `core`.
  - A bad `command_timeout_s` already dies in `command_timeout_s()`. Call it once.
  - `agentic.py` is in the quality baseline: no new long line.
- Validation:
  - `python3 -m unittest discover -s .claude/bin -p test_command_log.py`;
  - `python3 -m unittest discover -s .claude/bin -p test_cycle_za.py -k ac_003`.

#### WP-03 · Docs and release 2.27.1

- Wave: 2.
- Files:
  - `docs/how-it-works.md`;
  - `.claude-plugin/plugin.json`;
  - `.claude/bin/upgrade.py`;
  - `.claude/flow-budget.json`;
  - `.claude/bin/test_acceptance_v222.py`.
- ACs: AC-004.
- Patterns to mirror: `.claude/bin/upgrade.py:156-170`.
- Edits:
  - `how-it-works.md`: the background refusal and the claim hint next to the hook's rules, and the 80 % warning next to `command_timeout_s`.
  - `.claude/flow-budget.json`: measured after the other packages, with a `why` naming 2.27.1.
- Validation:
  - `python3 -m unittest discover -s .claude/bin -p test_lean.py`;
  - `python3 -m unittest discover -s .claude/bin -p test_cycle_za.py -k ac_004`.

```json wp-manifest
{
  "maintainer": true,
  "stack": ["python"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(python3 .claude/bin/agentic.py quality)"],
  "acceptance": {"files": [".claude/bin/test_cycle_za.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_za.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": ["docs/assets/"], "codemap": null},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [], "files": [".claude/bin/guardrail.py", ".claude/bin/core.py"],
     "acs": ["AC-001", "AC-002"], "mirror": [".claude/bin/guardrail.py:297-309", ".claude/bin/guardrail.py:364-369"]},
    {"id": "WP-02", "wave": 1, "depends_on": [], "files": [".claude/bin/command_log.py", ".claude/bin/agentic.py"],
     "acs": ["AC-003"], "mirror": [".claude/bin/command_log.py:78-85", ".claude/bin/agentic.py:221-231"]},
    {"id": "WP-03", "wave": 2, "depends_on": ["WP-01", "WP-02"], "files": ["docs/how-it-works.md", ".claude-plugin/plugin.json", ".claude/bin/upgrade.py", ".claude/flow-budget.json", ".claude/bin/test_acceptance_v222.py"],
     "acs": ["AC-004"], "mirror": [".claude/bin/upgrade.py:156-170"]}
  ]
}
```

## 9. Test strategy
- Hook tests through `Repo.run("hook")` with crafted payloads (`cwd`, `run_in_background`).
- A hand-written `commands.jsonl` for the warning.
- `test_cycle_za.py` is written first.
- The plan is executed by hand.

## 10. Decisions

| Decision | Discarded | Why |
|---|---|---|
| The hook refuses a flow command in the background (user's choice) | Instructions only | A subagent cannot stop the task once started; a rule in a prompt can be ignored |
| The refusal covers `agentic.py` only | Every background command | An agent may start and stop a server of its own; the flow's commands are the ones it waits on |
| A cwd hint plus absolute paths in the claim pattern (user's choice) | Hint only | On Windows the agent's natural fix is an absolute path, which the hook did not read as a claim |
| The hint lives in `core.py` | In `guardrail.py` | `guardrail.py` is at 791 of 800 lines |
| Warn at 80 % of the limit, from the last run's log (user's choice) | Projecting from per-file times | The flow does not record per-file times; 80 % is a starting value, not measured |
| The warning is printed by `validate` | `pipeline-plan` | `pipeline-plan` empties the log first; `/implement` runs validate before launching |
| Version 2.27.1 | 2.28.0 | Fixes and one warning, no new key |

## 11. Risks and open questions
- Between waves 1 and 2, `test_lean.py` fails on the code budget that WP-03 raises: not a regression.
- An agent in a linked worktree has a `cwd` outside `ROOT` and is told to `cd` to the main checkout; the hook already treats a worktree's writes through the main checkout's root (`hook.py`). Accepted.
- A run interrupted before verification leaves only short runs in the log: no warning. That is accepted.
- The warning reads the commands as the last run displayed them; a renamed command warns once more under its old text.
- Rollback: install 2.27.0.

## Annex A · Conflict scan

| Pair | Shared contract | Conflict |
|---|---|---|
| WP-01 · WP-02 | None | Disjoint files |
| WP-01 · existing tests | "First of all, run", "was already claimed" | Kept as prefixes |

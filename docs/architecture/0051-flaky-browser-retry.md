# Architecture: verification retries the failing browser tests once, and the test-author rehearses them (issue 168; agentic-flow 2.24.13)
Type: feature · Size: standard

## 1. Goal

Browser (end-to-end) acceptance tests cost a whole run each time one of them fails for its own reasons, and a single intermittent failure ends the run in `REVIEW`.

After this change, a manifest can declare a `retry` setting with two fields:
- `pattern`: a regular expression over a failing test's name;
- `command`: a command with a `{tests}` word.

When a verify phase fails, its report was read, and every failing test's name matches `pattern`, verification runs `command` once with those tests. If the retry passes, the phase counts as passed and is marked `flaky` with the test names, so a pass on retry is visible rather than silently green. If the retry fails, the phase stays failed, and the attempt is recorded.

The test-author's instructions also change. When the plan's acceptance tests drive a browser, the test-author rehearses them against the code as it is, to catch selector and timing errors early. In a greenfield cycle only the harness can be checked, and the instructions say so.

## 2. Scope

### Included

- `verification.py`: `retry_flaky`, applied to the failing verify phases; the verify JSON gains `flaky`.
- `manifest_check.py`: `retry_errors`. `retry` is optional, needs `pattern` (a regex that compiles) and `command` (with `{tests}` as a word of its own), and needs a `reports` entry.
- `architect.md`: the `retry` bullet. `test-author.md`: the rehearsal rule. `implement.md`: the `flaky` phases in the presentation.
- Release 2.24.13.

### Excluded (non-goals)

- A retry without a report: the test names are unknown.
- Retrying the acceptance phase, the baseline, or a test whose name does not match.
- The engines: a retried phase that passes is simply a passing phase in the verify JSON they read.

## 3. Stack

Python 3.9+ (standard library only).

## 4. Repository structure

```
.claude/bin/verification.py              WP-01  TESTS_TOKEN, retry_flaky; verify applies it and prints `flaky`
.claude/bin/manifest_check.py            WP-01  retry_errors in validate
.claude/bin/test_flaky_retry.py          WP-01  new: unit tests
.claude/commands/architect.md            WP-01  the `retry` bullet
.claude/agents/test-author.md            WP-01  the rehearsal rule
.claude/commands/implement.md            WP-01  the presentation names `flaky`
docs/how-it-works.md                     WP-02
.claude-plugin/plugin.json               WP-02  2.24.13
.claude/bin/upgrade.py                   WP-02  NOTES["2.24.13"]
.claude/flow-budget.json                 WP-02
.claude/bin/test_acceptance_v222.py      WP-02  its version pin
.claude/bin/test_cycle_k.py              AT     the acceptance tests of this design
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| `verify` runs the phases, then sets each one's status from `passed` and the baseline, and prints the JSON | `.claude/bin/verification.py:502-552` | `retry_flaky` runs on each failed, non-skipped phase before the statuses are set | read |
| `run_phase` returns the phase with `report` set to `read` when a report was parsed | `.claude/bin/verification.py:345-352` | A retry needs `report == "read"` | read |
| `failed_tests(path)` gives the failing tests (`name`, `file`, `message`) of a JUnit or NUnit report; `report_path(manifest, key)` gives the report's path | `.claude/bin/reports.py:99-114`, `.claude/bin/reports.py:27-31` | The names come from there | read |
| `run_command` runs a list of arguments without a shell; `acceptance_argv` expands a `{files}` word | `.claude/bin/verification.py:58-95`, `.claude/bin/verification.py:140-148` | `{tests}` is expanded the same way | read |
| `report_errors` validates the optional `reports` field | `.claude/bin/manifest_check.py:278-295` | `retry_errors` follows its style and is added to `validate` | read |
| The architect's `reports` bullet | `.claude/commands/architect.md:222` | The `retry` bullet goes after it | read |
| The test-author's "red for the right reason" rule | `.claude/agents/test-author.md:23` | The rehearsal rule goes after it | read |

## 6. Contracts between modules

```python
# .claude/bin/verification.py
TESTS_TOKEN = "{tests}"
def retry_flaky(manifest, phase, started):
    """The phase after one retry of its failing tests (design 0051), or the phase unchanged. The retry runs only
    when manifest["retry"] is a dict, the phase failed, its report was read, and every failing test's name matches
    retry["pattern"]. It runs retry["command"] with TESTS_TOKEN replaced by the names, in the time left. The phase
    gains `retry`: {"tests", "exit"}. When the retry exits 0, it also gains `passed`: True and `flaky`: the names.
    Never raises on a bad pattern: no retry."""
# verify(): JSON gains "flaky": [{"phase", "tests"}] for each phase that passed on retry.
```

```python
# .claude/bin/manifest_check.py
def retry_errors(manifest):
    """retry: optional. It must be an object with:
    - "pattern": a regex string that compiles;
    - "command": a string whose words include {tests} on its own.
    The manifest must also declare a `reports` entry for a verify phase."""
```

## 7. Conventions

- Mirror the module's style: no annotations, short functions.
- Lines of at most 120 characters.
- Tests are named `test_ac_00N_<behaviour>`.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · A failing browser test that passes on retry is flaky, not a failure (#168)
  - Scenario: a `Repo` whose `verify.tests` runs a script that writes a JUnit report with one failing test, `e2e_login`, and exits 1. Its `reports` holds `{"tests": "junit.xml"}`, and its `retry` holds:
    - `pattern`: `^e2e_`;
    - `command`: a script that writes its arguments to `.claude/state/retried.txt` and exits 0, followed by `{tests}`.
    
    The acceptance command passes.
  - Action: `agentic.py verify`.
  - Expected:
    - exit 0;
    - the JSON's `flaky` is `[{"phase": "tests", "tests": ["e2e_login"]}]`;
    - the `tests` phase has `retry.exit` 0;
    - `retried.txt` holds `e2e_login`.
  - Must not: retry when a failing test does not match the pattern (exit 3, and no `retried.txt`), or turn a failing retry into a pass (exit 3, `retry.exit` 1).
  - Check: `test_cycle_k.py`. Fails on `main` (exit 3).
  - WP: WP-01

- AC-002 · `validate` checks `retry`; the texts name it
  - Expected:
    - `validate` exits 1 for each of these, with a message holding `retry`:
      - `retry` without `pattern`;
      - `pattern` `(`;
      - a command without `{tests}`;
      - no `reports`.
    - `validate` exits 0 for a valid `retry` with `reports`.
    - `architect.md` has a bullet starting `- **\`retry\``.
    - `test-author.md` holds `rehearse`.
    - `implement.md` holds `flaky` and `retry`.
  - Check: `test_cycle_k.py`.
  - WP: WP-01

- AC-003 · Docs and release 2.24.13
  - Expected:
    - `plugin.json` version is at least 2.24.13;
    - `NOTES["2.24.13"]` comes directly before `"2.24.12"` and names `168`;
    - the docs hold `retry` and `flaky`, and do not hold `2.24.13`;
    - no stale version pin;
    - `agentic.py quality` exits 0.
  - WP: WP-02

### Work packages

#### WP-01 · The retry and its validation

- Wave: 1.
- Files: `.claude/bin/verification.py`, `.claude/bin/manifest_check.py`, `.claude/bin/test_flaky_retry.py`, `.claude/commands/architect.md`, `.claude/agents/test-author.md`, `.claude/commands/implement.md`.
- ACs: AC-001, AC-002.
- Patterns to mirror:
  - `.claude/bin/verification.py:140-148`;
  - `.claude/bin/manifest_check.py:278-295`.
- Validation:
  - `python3 -m unittest discover -s .claude/bin -p test_flaky_retry.py`;
  - `python3 -m unittest discover -s .claude/bin -p test_cycle_k.py -k ac_001 -k ac_002`.

#### WP-02 · Docs and release 2.24.13

- Wave: 2.
- Files: `docs/how-it-works.md`, `.claude-plugin/plugin.json`, `.claude/bin/upgrade.py`, `.claude/flow-budget.json`, `.claude/bin/test_acceptance_v222.py`.
- ACs: AC-003.
- Patterns to mirror: `.claude/bin/upgrade.py:156-163`.

```json wp-manifest
{
  "maintainer": true,
  "stack": ["python"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(node .claude/bin/test_workflow.mjs)", "Bash(python3 .claude/bin/agentic.py quality)"],
  "acceptance": {"files": [".claude/bin/test_cycle_k.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_k.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": ["docs/assets/"], "codemap": null},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [], "files": [".claude/bin/verification.py", ".claude/bin/manifest_check.py", ".claude/bin/test_flaky_retry.py", ".claude/commands/architect.md", ".claude/agents/test-author.md", ".claude/commands/implement.md"],
     "acs": ["AC-001", "AC-002"], "mirror": [".claude/bin/verification.py:140-148", ".claude/bin/manifest_check.py:278-295"]},
    {"id": "WP-02", "wave": 2, "depends_on": ["WP-01"], "files": ["docs/how-it-works.md", ".claude-plugin/plugin.json", ".claude/bin/upgrade.py", ".claude/flow-budget.json", ".claude/bin/test_acceptance_v222.py"],
     "acs": ["AC-003"], "mirror": [".claude/bin/upgrade.py:156-163"]}
  ]
}
```

## 9. Test strategy

`test_cycle_k.py` is written first. The unit tests go in `test_flaky_retry.py`. The plan is executed by hand.

## 10. Decisions

All of these were taken in auto mode, at the user's request.

| Decision | Discarded | Why |
|---|---|---|
| A manifest `retry` with a name pattern and a `{tests}` command | A fixed "browser test" detection | Only the project knows which tests drive a browser, and which runner reruns them by name |
| Only when the report was read, and every failing name matches | Also from console lines; a partial retry | Without names there is nothing safe to rerun. If any failure is not flaky-prone, the phase fails anyway |
| A pass on retry is `flaky` in the verify JSON, not silent | Silently green | The issue asks for flakiness to stay visible |
| Retry in verify only | Also in the baseline and the stop gate | The baseline records the state of the repository; the stop gate reruns with the scoped command already |
| The test-author rehearses browser tests (a prompt rule) | A deterministic rehearsal step | The flow cannot tell which acceptance tests drive a browser without the plan saying so |
| Version 2.24.13 | 2.25.0 | An optional field; behaviour without it is unchanged |

## 11. Risks and open questions

- A real defect that fails intermittently can pass on retry. It stays visible as `flaky` in the result.
- Rollback: install 2.24.12.

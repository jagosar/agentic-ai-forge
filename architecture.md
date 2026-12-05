# Architecture: verification never replays a failure, and packages never run the whole suite (issues 174, 175; agentic-flow 2.24.6)
Type: fix · Size: standard

## 1. Goal

From the xmm-test-tool nightly, cycles 8, 25 and 27. Packages ran the whole suite during their wave, because the brief's "Commands you may run" block (design 0043) listed every `verify` command and the hook let a whole `verify` command through (#175). Running under load, the suite failed. The command cache (design 0037) stored that failure, and verification replayed it in 0 s with no output to attribute, so the fix branch never started (#174).

After this change:
- `verify` and `baseline` run again any cached result that is not 0. Other callers, such as the wave-0 red check and the stop gate, keep reusing results.
- The brief's block lists `agentic.py acceptance` and the manifest's `allow_bash` rules, not the `verify` commands.
- The hook sends a package or the test-author that types a whole `verify` command to `agentic.py acceptance`, as it already does for the whole acceptance command.

## 2. Scope

### Included

- `command_log.run_logged`: a cached non-zero result is not replayed for `by` `verify` or `baseline`.
- `brief.commands_block`: no `verify` commands. Its text says that the hook refuses whole suite runs.
- `guardrail.whole_suite_rule`: a writer (`WP-NN`, `AT`) that types a whole `verify` command is refused.
- `implementer.md`: says the same. `architect.md`: a package's validation never names a whole `verify` command.
- Release 2.24.6.

### Excluded (non-goals)

- Why the replays of cycles 8, 25 and 27 came back with no output. A cached entry stores `tail`, `lines` and `scan`, and the run records were not available. Verification no longer replays a failure, so the question no longer affects a run.
- QA's rules: QA keeps `agentic.py suite`.
- The remaining bugs of #170 (cycles E and F).

## 3. Stack

Python 3.9+ (standard library only). No new dependency.

- Unit and acceptance: `python3 -m unittest discover -s .claude/bin -p "test_*.py"`
- Quality limits: `python3 .claude/bin/agentic.py quality`

## 4. Repository structure

```
.claude/bin/command_log.py               WP-01  run_logged: verify and baseline never replay a failure
.claude/bin/test_command_log.py          WP-01  unit tests
.claude/bin/brief.py                     WP-02  commands_block without verify
.claude/bin/guardrail.py                 WP-02  whole_suite_rule refuses a writer's whole verify command
.claude/agents/implementer.md            WP-02  step 6
.claude/commands/architect.md            WP-02  the "WP validation" line
.claude/bin/test_brief_commands.py       WP-02  its verify pin
.claude/bin/test_cycle_c.py              WP-02  its AC-004 pin (design 0043's acceptance file)
.claude/bin/test_faster_runs.py          WP-02  its cache pin and its whole-verify pin (design 0037's acceptance file)
docs/how-it-works.md                     WP-03
.claude-plugin/plugin.json               WP-03  2.24.6
.claude/bin/upgrade.py                   WP-03  NOTES["2.24.6"]
.claude/flow-budget.json                 WP-03
.claude/bin/test_acceptance_v222.py      WP-03  its version pin (line 229)
.claude/bin/test_cycle_d.py              AT     the acceptance tests of this design
.claude/flow-history.json                by hand, last commit
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| `run_logged` replays a stored result for the same key, argv and tree. Only 124, 126 and 127 are never stored. `by` names the caller: `verify`, `baseline`, `agent`, `gate:<ID>`, `acceptance` | `.claude/bin/command_log.py:143-170`, `.claude/bin/command_log.py:21` | A hit whose `code` is not 0 is ignored when `by` is `verify` or `baseline`; the command runs and its result replaces the entry | read |
| The callers and their `by` values | `.claude/bin/verification.py:150-160`, `.claude/bin/verification.py:345-358`, `.claude/bin/stage.py:293`, `.claude/bin/stage.py:307`, `.claude/bin/stage.py:447` | verify's acceptance phase uses `by="verify"`; QA's `suite` uses `agent` and still replays verify's fresh result | read |
| `whole_suite_rule` refuses a writer's whole acceptance command and QA's whole acceptance or `verify.tests`; it counts any other whole run | `.claude/bin/guardrail.py:364-397` | A writer's whole `verify` command (any phase) is refused with the acceptance message | read |
| `commands_block` lists `verify` and `allow_bash`; `write_briefs` adds it to a package's brief | `.claude/bin/brief.py:84-95`, `.claude/bin/launch.py:268-278` | `verify` leaves the JSON; the text changes | read |
| implementer.md step 6 names the block | `.claude/agents/implementer.md:65` | The sentence changes | read |
| architect.md's "WP validation" line | `.claude/commands/architect.md:175` | Gains: never a whole `verify` command | read |
| Tests that pin the old behaviour | `.claude/bin/test_faster_runs.py:103-114`, `.claude/bin/test_faster_runs.py:264-272`, `.claude/bin/test_faster_runs.py:281-300`, `.claude/bin/test_cycle_c.py:153-164`, `.claude/bin/test_brief_commands.py:14-20` | Updated by WP-02 (section 6, C3) | read |
| The docs paragraph on auto mode and the brief's block, and the one on the command cache and the hook's whole-command refusals | `docs/how-it-works.md:163`, `docs/how-it-works.md:177` | WP-03 updates both; pins to keep: `auto mode` (`.claude/bin/test_cycle_c.py:186-188`), `end of their brief` (`.claude/bin/test_acceptance_v222.py:238`), `agentic.py suite`, `files_command`, `timings` (`.claude/bin/test_faster_runs.py:447`) | read |

## 5. Data model

No new data. `REPLAY_FRESH_CALLERS = ("verify", "baseline")` in `command_log.py`.

## 6. Contracts between modules

### C1 · Cache (WP-01)

`run_logged(manifest, key, cmd, by, timeout=None)`: when the stored entry's `code` is not 0 and `by in REPLAY_FRESH_CALLERS`, the command runs as if nothing were stored. Its new result is stored under the same rules as today, replacing the entry. Every other behaviour is unchanged.

### C2 · Brief and hook (WP-02)

- `commands_block(manifest)`: `""` when `allow_bash` is empty and `verify` has no phase other than `tests`. Otherwise the text below (a Python string: its line breaks are spaces except the `\n` shown), then a fenced JSON block holding `json.dumps({"verify": <verify without "tests">, "allow_bash": [...]}, indent=2)` (a missing key written empty):

  ```
  \n### Commands you may run\n\nRun your package's own tests (a file or a selection, within these rules) and
  `python3 .claude/bin/agentic.py acceptance`, the acceptance tests of this run, and the build, type and lint commands below;
  do not invent another form of them. The whole test suite (`verify.tests` as it is) runs at verification after the wave:
  the hook refuses it here.
  A command outside these rules, such as inline `powershell -Command`, can be refused (auto mode judges it); list a
  check you could not run in `not_checked`.\n\n
  ```

- `whole_suite_rule`: a writer whose `head` equals `verify.tests` (`whole(verify.get("tests"))`, as QA's rule reads it) is refused with: `"{owner}: command blocked, the whole suite runs at verification after the wave: run your own tests (a file or a selection) or `{AGENT_ACCEPTANCE}`: {cmd}"`. The `build`, `types` and `lint` commands stay allowed: some have no smaller form, and a package must leave no new warnings. QA's rule and the counting of other whole runs stay as they are.
- implementer.md step 6: replace the sentence added in 0043 with: `Run your checks with the commands your brief lists under "Commands you may run": your own tests and `agentic.py acceptance`; never the whole `verify.tests` suite, which the hook refuses; the build, type and lint commands are allowed.`
- architect.md line 175: `- **WP validation:** the commands it must pass before saying `DONE`: its own tests (a file or a selection), `agentic.py acceptance` and, if needed, the build, type or lint commands; never the whole `verify.tests` suite (the hook refuses it in a wave).`

### C3 · Pinned tests (WP-02)

- `test_faster_runs.py`:
  - **Lines 103-114:** the replay is shown with a passing command (`counter("t", 0)`). A new assertion checks that a failing command (`counter("t", 1, ...)`) run twice by `verify` runs twice.
  - **Line 269:** `acceptance --all` on a red tree, then `verify`: verify now runs the failing acceptance command again, so `counts` becomes `(3, 1)`. Lines 270-272 stay: `suite` (`by="agent"`) reuses verify's fresh results.
  - **Lines 295-300:** a writer's whole `verify.tests` (`T`) exits 2 with `the whole suite runs at verification`. A refused command is not logged, so the raw-line assertion becomes `[]`, and line 300's count becomes 0.
- `test_cycle_c.py:153-160`: the block holds `Bash(python3 -m pytest:*)` and `agentic.py acceptance`, and does not hold `python3 -m pytest -q`.
- `test_brief_commands.py:16-20`: the JSON is `{"verify": {<phases other than tests>}, "allow_bash": [...]}`. A manifest whose `verify` holds only `tests`, with no `allow_bash`, gives `""`. In `test_the_slice_itself_carries_no_block` (lines 22-26), add `allow_bash` to the manifest so the test still proves something.

## 7. Conventions

- Mirror the surrounding code: plain functions with a docstring that states the rule.
- CI runs Python 3.9. Functions stay within 60 lines, lines within 120 characters.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · Verification never replays a failure (#174)
  - Scenario: a temporary repo (`test_agentic.Repo`) whose `verify.tests` runs a script that counts its runs and exits 1.
  - Action: `agentic.py verify` twice on the same tree.
  - Expected: the script ran twice; neither `tests` phase is `cached`.
  - Must not: rerun a passing command (a script that exits 0 runs once and the second phase is `cached`); stop the stop gate or an agent's `acceptance` from reusing a stored failure (an `agentic.py acceptance` run twice on the same red tree runs once).
  - Check: `test_cycle_d.py`, `test_ac_001_*`; fails on `main`
  - WP: WP-01

- AC-002 · Packages are not told to run, and cannot run, the whole suite (#175)
  - Scenario: a temporary repo whose manifest has `verify` `{"tests": "<PY> t.py"}` and `allow_bash` `["Bash(python3 -m unittest:*)"]`.
  - Action: `agentic.py briefs`; the hook for `<PY> t.py` as `WP-01`, as `AT` and as `QA`.
  - Expected: WP-01's brief block holds `Bash(python3 -m unittest:*)` and `agentic.py acceptance` and not `t.py`. The hook exits 2 for `WP-01` and `AT` with `the whole suite runs at verification`, and for `QA` with `agentic.py suite`.
  - Must not: refuse a subset (`<PY> t.py -k one`), a command with no owner, `agentic.py acceptance`, or a writer's whole `verify.lint` (a manifest with `lint` `<PY> lint.py`: the hook exits 0 and the block lists it).
  - Check: `test_cycle_d.py`, `test_ac_002_*`; fails on `main`
  - WP: WP-02

- AC-003 · Docs and release 2.24.6
  - Scenario: the repository after the change.
  - Action: read the release files, the docs and architect.md; run `agentic.py quality`.
  - Expected:
    - the plugin version is at least 2.24.6;
    - the key after `"2.24.6"` in `upgrade.NOTES` is `"2.24.5"`, and its note names 174 and 175;
    - `docs/how-it-works.md` says verification never replays a failure, and does not name `2.24.6`;
    - architect.md's "WP validation" line names `never a whole`;
    - `quality` exits 0.
  - Must not: leave `test_acceptance_v222.py`'s exact pin on the old version.
  - Check: `test_cycle_d.py`, `test_ac_003_*` (the flow's own repo only)
  - WP: WP-03

### Work packages

#### WP-01 · Verification never replays a failure

- Wave: 1.
- Files: `.claude/bin/command_log.py`, `.claude/bin/test_command_log.py`.
- Implements C1.
- ACs: AC-001.
- Patterns to mirror: `.claude/bin/command_log.py:143-170`.
- Gotchas: the pins in `test_faster_runs.py` (lines 103-114 and 269) are changed by WP-02 (C3), which runs after this package, so that file is red between the two.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_command_log.py`; `python3 -m unittest discover -s .claude/bin -p test_agentic.py`; `python3 -m unittest discover -s .claude/bin -p test_quality.py`; `python3 -m unittest discover -s .claude/bin -p test_runner_reports.py`; `python3 -m unittest discover -s .claude/bin -p test_cycle_d.py -k ac_001`.

#### WP-02 · Brief and hook

- Wave: 2 (its pins in `test_faster_runs.py` need WP-01's cache change).
- Files: `.claude/bin/brief.py`, `.claude/bin/guardrail.py`, `.claude/agents/implementer.md`, `.claude/commands/architect.md`, `.claude/bin/test_brief_commands.py`, `.claude/bin/test_cycle_c.py`, `.claude/bin/test_faster_runs.py`.
- Implements C2, C3.
- ACs: AC-002.
- Patterns to mirror: `.claude/bin/guardrail.py:375-397`; `.claude/bin/brief.py:84-95`.
- Gotchas: `guardrail.py` has 778 lines (limit 800). Keep the `AGENT_ACCEPTANCE` constant.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_brief_commands.py`; `python3 -m unittest discover -s .claude/bin -p test_faster_runs.py`; `python3 -m unittest discover -s .claude/bin -p test_cycle_c.py`; `python3 -m unittest discover -s .claude/bin -p test_definitions.py`; `python3 -m unittest discover -s .claude/bin -p test_cycle_d.py -k ac_002`.

#### WP-03 · Docs and release 2.24.6

- Wave: 3.
- Files: `docs/how-it-works.md`, `.claude-plugin/plugin.json`, `.claude/bin/upgrade.py`, `.claude/flow-budget.json`, `.claude/bin/test_acceptance_v222.py`.
- ACs: AC-003.
- Patterns to mirror: `.claude/bin/upgrade.py:156-164`.
- Gotchas:
  - `NOTES["2.24.6"]` goes directly above `"2.24.5"`.
  - Old versions in acceptance files are written split (`"2.24." + "5"`).
  - Measure the budget last with `test_lean.code_lines(root)` and `test_lean.prompt_bytes(root)` (implementer.md and architect.md move `prompt_bytes`), write it with its why, then `python3 .claude/bin/agentic.py flow-history` in the last commit.
- Validation (the maintainer runs it by hand; the whole suites are allowed there, since no agent runs this plan): `python3 -m unittest discover -s .claude/bin -p "test_*.py"`; `python3 -m unittest discover -s acceptance`; `python3 -m unittest discover -s qa`; `python3 .claude/bin/agentic.py quality`.

```json wp-manifest
{
  "maintainer": true,
  "stack": ["python"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(python3 .claude/bin/agentic.py quality)"],
  "acceptance": {"files": [".claude/bin/test_cycle_d.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_d.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": ["docs/assets/"], "codemap": null},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [], "files": [".claude/bin/command_log.py", ".claude/bin/test_command_log.py"],
     "acs": ["AC-001"], "mirror": [".claude/bin/command_log.py:143-170"]},
    {"id": "WP-02", "wave": 2, "depends_on": ["WP-01"], "files": [".claude/bin/brief.py", ".claude/bin/guardrail.py", ".claude/agents/implementer.md", ".claude/commands/architect.md", ".claude/bin/test_brief_commands.py", ".claude/bin/test_cycle_c.py", ".claude/bin/test_faster_runs.py"],
     "acs": ["AC-002"], "mirror": [".claude/bin/guardrail.py:375-397", ".claude/bin/brief.py:84-95"]},
    {"id": "WP-03", "wave": 3, "depends_on": ["WP-01", "WP-02"], "files": ["docs/how-it-works.md", ".claude-plugin/plugin.json", ".claude/bin/upgrade.py", ".claude/flow-budget.json", ".claude/bin/test_acceptance_v222.py"],
     "acs": ["AC-003"], "mirror": [".claude/bin/upgrade.py:156-164"]}
  ]
}
```

## 9. Test strategy

- Unit: `test_command_log.py` (WP-01), `test_brief_commands.py` (WP-02).
- Acceptance: `test_cycle_d.py`, written first. AC-001 and AC-002 fail on `main`.
- Executed by hand (`"maintainer": true`). The new tests also run with `.claude/rules` moved away, as in a CI clone.

## 10. Decisions

| Decision | Discarded | Why |
|---|---|---|
| verify and baseline never replay a failure; other callers do (user's choice) | Never store a failure | The wave-0 red check and the stop gate reuse a red result by design (0037); only the verdict that attributes defects must be fresh |
| The block lists `allow_bash`, the non-test `verify` commands and `agentic.py acceptance`; the hook refuses a writer's whole `verify.tests` (user's choice) | Only the brief | The brief alone told agents nothing they could not override; design 0037 already refuses the whole acceptance command the same way |
| WP-02 after WP-01 | Both in wave 1 | WP-02 owns `test_faster_runs.py`, whose cache pins only hold with WP-01's change |
| Only `verify.tests` is refused and left out of the block | Every `verify` phase | Build, type and lint commands often have no smaller form, and a package must leave no new warnings; the issue is the test suite under load |
| This narrows design 0043's block | Keep `verify.tests` in it | 0043 listed `verify` so agents would not invent command forms (#118); the `allow_bash` prefix rules still give the exact forms, and the whole suite is the verification's job |
| Version 2.24.6 | 2.25.0 | Fixes |

## 11. Risks and open questions

- A project whose package validation was the whole `verify.tests` command (allowed until now) now has it refused in a wave. The refusal names what to run instead, and architect.md stops writing such validations.
- The cause of the empty replays in #174 is not known (section 2).
- Rollback: install 2.24.5.

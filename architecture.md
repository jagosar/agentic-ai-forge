# Architecture: long command outputs stay out of the agents' context (agentic-flow 2.24.0)
Type: change · Size: standard

## 1. Goal

Every line a command prints in an agent's Bash call stays in that agent's context and is read again, from the prompt cache, on every later turn of the agent. Today no agent of the flow is told to keep that output short: an implementer runs its package's validation commands (unit tests, lint, build) with their whole output, and QA its own tests. Claude Code's own limit only cuts above about 30,000 characters. After this change a PostToolUse hook of the flow cuts a long Bash output of a flow agent to its failing lines and its end, saves the whole output to a file the agent can read, and logs each cut; the run's `timings` say per agent how many outputs were cut and how many characters left the context. The common rules ask every agent to use quiet flags in the first place. How much this weighs in a run is not measured yet: the counts this change adds, beside `usage.by_agent.cache_read`, are the measure.

## 2. Scope

### Included

- `.claude/bin/outputs.py` (new): the PostToolUse/PostToolUseFailure hook for Bash.
- `.claude/settings.json`: its two hook entries; `install` ships the module.
- `command_log`: the cut log lines, `timings.outputs`, and `reset` also empties the saved outputs.
- The common rules (`rules-library/common.md` and its installed copy): quiet flags and filtered output.
- `/implement`: how `timings.outputs` is presented; `docs/how-it-works.md`; release 2.24.0.

### Excluded (non-goals)

- Claude Code's own `bashOutputMaxChars` (user's choice: it would also cut the user's main session, shows the first 2,000 characters, and its effect in subagents is not documented).
- Cutting the output of Read, Grep or Glob.
- Cutting the main thread's, the gatekeeper's or any agent's that has not claimed a zone of the flow.
- Re-using a session across fix attempts (point 2 of the analysis: decided later with `cache_read` data).

## 3. Stack

Python 3.9+ (standard library only) and the Node.js the CI uses for `test_workflow.mjs`. No new dependency.

- Unit and acceptance: `python3 -m unittest discover -s .claude/bin -p "test_*.py"`
- The workflow: `node .claude/bin/test_workflow.mjs`
- Quality limits: `python3 .claude/bin/agentic.py quality`

## 4. Repository structure

```
.claude/bin/outputs.py                  WP-01  new: the hook
.claude/bin/test_outputs.py             WP-01  new: unit cases
.claude/bin/installer.py                WP-01  INSTALL_BIN gains outputs
.claude/bin/command_log.py              WP-01  log_output; timings()["outputs"]; reset() empties OUTPUTS_DIR
.claude/rules-library/common.md         WP-02  a "Commands" section
.claude/rules/agentic/common.md         WP-02  the same text (the installed copy, kept identical)
.claude/commands/implement.md           WP-02  timings.outputs
docs/how-it-works.md                    WP-03
.claude-plugin/plugin.json              WP-03  2.24.0
.claude/bin/upgrade.py                  WP-03  NOTES["2.24.0"]
.claude/flow-budget.json                WP-03
.claude/bin/test_acceptance_v222.py     WP-03  its version pin (line 229)
.claude/bin/test_short_outputs.py       AT     the acceptance tests of this design
.claude/settings.json                   by hand (never owned): PostToolUse and PostToolUseFailure entries, matcher Bash
.claude/flow-history.json               by hand, last commit (`agentic.py flow-history`)
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| `waiting.py` is the model of a light observer hook: standard library and `compat` only, never `agentic.py`; always exits 0; prints nothing on stdout unless it means to | `.claude/bin/waiting.py:1-20` | `outputs.py` follows it; it imports anything heavier only on the long-output path | read |
| `waiting.handle(payload, state_dir, now)` returns early for the main session (no `agent_id`) and reads `claims.json` for who an agent is | `.claude/bin/waiting.py:60-75` | The owner of a call is `AGENTIC_WP`, else `claims.json[agent_id]`; no owner means no cut | read |
| `waiting.main` reads stdin, catches every exception, prints a stderr line and exits 0 | `.claude/bin/waiting.py:106-113` | Same shape in `outputs.main` | read |
| `hook.choose_root(raw, project, env)` picks the root a call belongs to (a fallback agent's, or the session's remembered worktree) | `.claude/bin/hook.py:108-127` | `outputs.main` uses it, so the saved output and the log land in the same `.claude/state` the run reads; `hook.py` imports only the standard library | read |
| The flow's hooks in `settings.json`: PostToolUse and PostToolUseFailure each have one `waiting.py` entry, matcher `*`, command ending in `\|\| true` | `.claude/settings.json:37-58` | Two new entries, matcher `Bash`, command `python3 "$CLAUDE_PROJECT_DIR/.claude/bin/outputs.py" \|\| true` | read |
| `install` adds each entry of the other events once, by command, next to the project's own | `.claude/bin/installer.py:96-105` | No installer logic changes; only `INSTALL_BIN` (`.claude/bin/installer.py:19-22`), or installed projects run a missing module | read |
| A test requires every PostToolUse command of an installed project to end in `\|\| true` | `.claude/bin/test_agentic.py:1182-1189` | The new command ends in `\|\| true` | read |
| `FAILURE_LINE_RE` and `MAX_TAIL_LINE` (300) | `.claude/bin/verification.py:24-47` | The cut keeps the lines `FAILURE_LINE_RE` matches, each at most `MAX_TAIL_LINE` characters | read |
| `command_log` writes to `core.STATE`, fixed at import from `CLAUDE_PROJECT_DIR` (`.claude/bin/core.py:40-42`); `_append(line)` appends one JSON line under `compat.locked` and never raises; `reset()` empties the log and the cache; `timings()` builds steps and commands | `.claude/bin/command_log.py:77-171` | `log_output` takes the state folder as an argument, so the hook writes where `choose_root` sent it; `timings()` gains `outputs` only when an output was logged; `reset()` also removes the outputs folder | read |
| Two tests pin the empty `timings` as `{"seconds": 0.0, "steps": [], "commands": []}` | `.claude/bin/test_agentic.py:740-745`, `.claude/bin/test_faster_runs.py:330-340` | `outputs` is absent when nothing was logged, so both stay valid unchanged | read |
| The `REVIEW` claim is shared by several reviewers at once | `.claude/bin/guardrail.py:120-130` | Two calls can save as `REVIEW` at the same moment: a file is created exclusively, never overwritten | read |
| `waiting._read` reads a state file under `compat.locked`, required on Windows | `.claude/bin/waiting.py:25-35` | `claims.json` is read the same way | read |
| The PostToolUse output Claude Code reads. The hooks page says "`updatedToolOutput`: Replaces the tool's output with the provided value before it is sent to Claude", that Bash "returns an object with `stdout`, `stderr`, `interrupted`, and `isImage` fields", and that "a value that doesn't match the tool's output schema is ignored and the original output is used"; the changelog says PostToolUse hooks "can now replace tool output for all tools via hookSpecificOutput.updatedToolOutput (previously MCP-only)", with no version | Claude Code docs, `code.claude.com/docs/en/hooks` and `/changelog` (read through the docs agent in this design session) | The contract of C1; checked against the docs, not against a running Claude Code (section 11) | inferred |
| For a failed call the hooks page says "`tool_response` is the error text as a string"; a reviewer recalls the PostToolUseFailure input as an `error` string instead. The docs do not say `updatedToolOutput` applies to PostToolUseFailure, nor which Bash exits count as failures | Claude Code docs, hooks page | The hook reads `error`, else a string `tool_response`; on PostToolUseFailure it only logs | inferred |
| The common rules are installed as an identical copy | `.claude/rules-library/common.md:55-59` | Both files change together; `rules-sync` keeps them equal | read |
| `/implement` presents `timings` in one bullet | `.claude/commands/implement.md:61` | `outputs` is described in that bullet | read |

What must not change: the PreToolUse guard and `waiting.py`; the output of the main thread, of the gatekeeper and of `agentic.py` commands; `timings`' existing keys, and its shape when no output was logged.

## 5. Data model

```
.claude/state/outputs/<owner>-<n>.txt      the whole output of one cut call: stdout, then stderr after a line "--- stderr ---"
                                          n starts at 1 + the highest n of that owner's files there (1 when none); the file is created
                                          exclusively (open mode "x"), and on FileExistsError n grows by one, so no file is overwritten;
                                          at most OUTPUTS_MAX_FILES files in the folder, all owners together (the oldest by modification time removed)
.claude/state/commands.jsonl, a new line:  {"output": "<owner>", "event": "PostToolUse" | "PostToolUseFailure",
                                            "lines": 210, "chars": 18000, "kept_chars": 3100, "cut": true}
run result:  "timings": {..., "outputs": [{"owner": "WP-01", "cut": 2, "not_cut": 1, "chars_saved": 29800}, ...]}
             sorted by chars_saved, descending; the key is absent when nothing was logged
```

Constants of `outputs.py`: `OUTPUT_MAX_LINES = 80`, `OUTPUT_MAX_CHARS = 8000`, `FAILING_SHOWN = 40`, `TAIL_SHOWN = 20`, `OUTPUTS_MAX_FILES = 50`. `OUTPUTS_DIR = ".claude/state/outputs"` (relative to the root), defined once in `outputs.py`; `command_log.reset()` imports it. `OWNER_RE = ^[A-Za-z0-9_-]+$`: an owner that does not match is no owner.

## 6. Contracts between modules

### C1 · `outputs.trim(payload, env, root) -> dict | None` (WP-01)

- `payload` is the hook's JSON object; `env` a mapping (the process environment in `main`); `root` the project root.
- The owner is `env["AGENTIC_WP"]` when set, else `claims.json[payload["agent_id"]]` under `root/.claude/state`. No owner, or one that does not match `OWNER_RE`: returns `None`.
- The text of a call: `text = stdout.rstrip("\n")`, plus `"\n--- stderr ---\n" + stderr.rstrip("\n")` when `stderr.strip()` is not empty. `lines = len(text.splitlines())`, `chars = len(text)`. The thresholds, the failing lines and the tail are all taken from that text (a runner such as `unittest` prints everything on stderr).
- Returns `None` (nothing printed, nothing saved, nothing logged) when: the tool is not `Bash`; the command contains `agentic.py`; the text has at most `OUTPUT_MAX_LINES` lines and at most `OUTPUT_MAX_CHARS` characters.
- `hook_event_name == "PostToolUse"` and `tool_response` a dict with a string `stdout`: the text is saved to the next file of C2, a `cut: true` line is logged, and it returns
  `{"hookSpecificOutput": {"hookEventName": "PostToolUse", "updatedToolOutput": {"stdout": <shown>, "stderr": "", "interrupted": <as received>, "isImage": <as received, false if missing>}}}`.
  `<shown>` is: first the line `[agentic] output cut: <N> lines, <C> characters. The whole output is in <path>; read or grep it if you need more.` (`<path>` repo-relative, forward slashes), then, in their original order and without repeating a line position, the first `FAILING_SHOWN` lines that `FAILURE_LINE_RE` matches and the last `TAIL_SHOWN` lines, each cut to `MAX_TAIL_LINE` characters, joined with `\n`. `kept_chars = len(<shown>)`, header included.
- `hook_event_name == "PostToolUseFailure"`: the text is the string in `error`, else a string `tool_response`. When it is long, nothing is saved or printed and a `cut: false` line is logged with its lines and characters. Returns `None`.
- Any other shape: `None`.

### C2 · Saved outputs and the log (WP-01)

```python
# outputs.py
def save(root, owner, text)    # -> the repo-relative path written; removes the oldest beyond OUTPUTS_MAX_FILES
# command_log.py
def log_output(state_dir, owner, event, lines, chars, kept_chars, cut)   # one line in state_dir/commands.jsonl; never raises
```
`log_output` writes under `state_dir`, not under `core.STATE`, with the same lock as `_append`. `claims.json` is read under `compat.locked`, as `waiting._read` does. `timings()["outputs"]` groups the `output` lines by owner: `cut` and `not_cut` count them, `chars_saved` sums `chars - kept_chars` of the cut ones: characters the agent did not receive *if Claude Code honoured the replacement* (section 11). `reset()` also removes `STATE / "outputs"`.

`outputs.main()` reads stdin, resolves the root with `hook.choose_root(raw, project, os.environ)` where `project` is `CLAUDE_PROJECT_DIR` (else the folder two levels above the script), calls `trim`, prints the JSON when it returns one, and exits 0 on every path, any exception included (one stderr line `[agentic outputs] <Type>: <message>`).

## 7. Conventions

- Mirror `waiting.py`: plain functions, a docstring that states the rule, constants with a comment that says why.
- A hook that observes never blocks: exit 0, nothing on stdout unless it replaces the output.
- No new dependency. CI runs Python 3.9: no `X | None` in annotations.
- Functions within 60 lines, files within 800, lines within 120 characters (`agentic.py quality`).

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · A long output of a flow agent is cut to its failing lines and its end
  - Scenario: a temporary root whose `.claude/state/claims.json` maps agent `ag1` to `WP-01`; a PostToolUse payload for `ag1`, tool `Bash`, command `pytest -q`, stdout of 200 lines `line 1` .. `line 200` where lines 50, 120 and 150 also contain `FAILED`, stderr `ERROR: boom`, `interrupted: false`.
  - Action: `outputs.trim(payload, {}, root)`.
  - Expected: the text has 202 lines (200, `--- stderr ---`, `ERROR: boom`); `updatedToolOutput.stdout` starts with `[agentic] output cut: 202 lines,` and names `.claude/state/outputs/WP-01-1.txt`; after the header it holds, in order, the `FAILED` lines 50, 120 and 150 and the last 20 lines of the text (lines 183-200, `--- stderr ---`, `ERROR: boom`), 24 lines in all; `stderr` is `""`, `interrupted` is `false`; the file holds the whole text; the state folder's `commands.jsonl` has one line with `"output": "WP-01"`, `"cut": true`. The 24 lines count the header. A second long call writes `WP-01-2.txt`.
  - Must not: cut a text of 80 lines and 8000 characters or less; cut for a payload without `agent_id` and without `AGENTIC_WP`, for an agent that has not claimed, for an owner `../x`, or for a command containing `agentic.py`.
  - Check: `test_short_outputs.py`, `test_ac_001_*`
  - WP: WP-01

- AC-002 · The fallback agents, long lines and the file cap
  - Scenario: a temporary root; payloads without `agent_id`.
  - Action: `trim` with `{"AGENTIC_WP": "QA"}` on a 100-line output; on a one-line output of 20,000 characters; 55 long outputs in a row.
  - Expected: the first writes `QA-1.txt`; the second is cut too (`QA-2.txt`; its shown line is at most 300 characters); after the 55 more (57 cuts in all) exactly 50 files are under `.claude/state/outputs/`, the newest is `QA-57.txt`, and `QA-1.txt` .. `QA-7.txt` are gone.
  - Also: two files already named `REVIEW-1.txt` and `REVIEW-2.txt` (the second written by another agent after the first scan) make the next `REVIEW` cut write `REVIEW-3.txt` and leave both untouched.
  - Must not: raise, or print, for a payload that is not a dict, a `tool_response` that is a list, or a missing `stdout`.
  - Check: `test_short_outputs.py`, `test_ac_002_*`
  - WP: WP-01

- AC-003 · A long failure is counted, not cut
  - Scenario: `claims.json` maps `ag1` to `WP-02`; a PostToolUseFailure payload whose `error` is a string of 150 lines; another whose `tool_response` is such a string and has no `error`.
  - Action: `trim` on each.
  - Expected: `None` both times; no file under `outputs/`; `commands.jsonl` has two lines with `"output": "WP-02"`, `"event": "PostToolUseFailure"`, `"lines": 150`, `"cut": false`.
  - Must not: log a short failure.
  - Check: `test_short_outputs.py`, `test_ac_003_*`
  - WP: WP-01

- AC-004 · The hook never stops a call
  - Scenario: the script run as Claude Code runs it, `python3 .claude/bin/outputs.py`, with `CLAUDE_PROJECT_DIR` a temporary root.
  - Action: stdin `not json`; then an empty object; then a long output of a claimed agent.
  - Expected: every run exits 0; the first two print nothing on stdout; the third prints one JSON object whose `hookSpecificOutput.hookEventName` is `PostToolUse`.
  - Must not: exit with any other code.
  - Check: `test_short_outputs.py`, `test_ac_004_*`
  - WP: WP-01

- AC-005 · The run's timings count the cuts
  - Scenario: a temporary repo (`test_agentic.Repo`); `pipeline-plan`; two long PostToolUse calls of `WP-01` and one long PostToolUseFailure of `WP-02`, each through `python3 .claude/bin/outputs.py` as a subprocess with `CLAUDE_PROJECT_DIR` set to the repo and `AGENTIC_WP` to the owner.
  - Action: `save-result` with `{"result": "OK"}`; then `pipeline-plan` again.
  - Expected: `timings.outputs` is `[{"owner": "WP-01", "cut": 2, "not_cut": 0, "chars_saved": <sum>}, {"owner": "WP-02", "cut": 0, "not_cut": 1, "chars_saved": 0}]`; after the second `pipeline-plan`, `.claude/state/outputs/` does not exist.
  - Must not: change `timings.steps` or `timings.commands`, or write outside the repo's `.claude/state`.
  - Check: `test_short_outputs.py`, `test_ac_005_*`
  - WP: WP-01

- AC-006 · Installed once, in every project
  - Scenario: the flow's `settings.json`; a project with its own PostToolUse entry.
  - Action: read the flow's settings; `install` into the project twice.
  - Expected: PostToolUse and PostToolUseFailure each have exactly one entry with matcher `Bash` whose command runs `outputs.py` and ends in `|| true`; after two installs the project has each once, its own entry kept, and `.claude/bin/outputs.py`.
  - Must not: remove or change the `waiting.py` entries.
  - Check: `test_short_outputs.py`, `test_ac_006_*`
  - WP: WP-01

- AC-007 · The agents are told
  - Scenario: the rule and command files.
  - Action: read them.
  - Expected: `.claude/rules-library/common.md` has a `## Commands` section with a line containing `-q`, `tail -n 80` and `.claude/state/outputs/`; `.claude/rules/agentic/common.md` is identical to it; `.claude/commands/implement.md` has exactly one line with `` `timings` ``, and it mentions `outputs` and `chars_saved`.
  - Must not: drop a line other tests pin: `## Before saying DONE` in `common.md`, and `repeats` in `implement.md`'s `timings` line.
  - Check: `test_short_outputs.py`, `test_ac_007_*`
  - WP: WP-02

- AC-008 · Release 2.24.0
  - Scenario: the repository after the change.
  - Action: read the release files; run `agentic.py quality`.
  - Expected: plugin version at least 2.24.0; in `upgrade.NOTES` the key after `"2.24.0"` is `"2.23.0"`, and its text names `.claude/state/outputs/`; `docs/how-it-works.md` names `outputs.py` and `chars_saved` and not `2.24.0`; `quality` exits 0.
  - Must not: leave the exact pin of `test_acceptance_v222.py` on the old version.
  - Check: `test_short_outputs.py`, `test_ac_008_*` (the flow's own repo only)
  - WP: WP-03

### Work packages

#### WP-01 · The hook, its log and its install

- Wave: 1.
- Files: `.claude/bin/outputs.py`, `.claude/bin/test_outputs.py`, `.claude/bin/installer.py`, `.claude/bin/command_log.py`; and, by hand because no package may own it, the two entries in `.claude/settings.json`.
- Implements C1 and C2.
- ACs: AC-001 to AC-006.
- Patterns to mirror: `.claude/bin/waiting.py:60-75` (the owner and the early return), `.claude/bin/waiting.py:106-113` (`main`), `.claude/bin/command_log.py:121-171` (`reset`, `timings`).
- Gotchas: import `verification` (for `FAILURE_LINE_RE`, `MAX_TAIL_LINE`) and `command_log` only on the long-output path, so the hook that runs after every Bash call of every session stays short; `hook.choose_root` needs the raw bytes of stdin; the gatekeeper never claims, so it is never cut, which keeps the JSON of `agentic.py seq` whole.
- Imports: `import compat`, `from hook import choose_root`; lazily `from verification import FAILURE_LINE_RE, MAX_TAIL_LINE` and `import command_log`.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_outputs.py`; `python3 -m unittest discover -s .claude/bin -p test_short_outputs.py -k ac_001 -k ac_002 -k ac_003 -k ac_004 -k ac_005 -k ac_006`; `python3 .claude/bin/agentic.py quality`.
- Before wave 1 starts, the person executing the plan adds the two entries to `.claude/settings.json` (no package may own it).

#### WP-02 · The rule and /implement

- Wave: 1.
- Files: `.claude/rules-library/common.md`, `.claude/rules/agentic/common.md`, `.claude/commands/implement.md`.
- Consumes C1 by signature (what the cut shows and where the file goes).
- ACs: AC-007.
- Patterns to mirror: `.claude/rules-library/common.md:55-59`; `.claude/commands/implement.md:61`.
- Text: a `## Commands` section before `## Before saying DONE`: run tests, builds and linters with their quiet or summary flags (`-q`, `--silent`, `--reporter=dot`) and filter a long output (`| tail -n 80`, `grep`), because every printed line stays in your context; the flow cuts a Bash output over 80 lines to its failing lines and its end and saves the whole of it under `.claude/state/outputs/`, where you can read or grep it. In `/implement`'s `timings` bullet: `outputs`, per agent the outputs cut and `chars_saved`; a `not_cut` above 0 means long failures reached the agent whole.
- Validation: `python3 -m unittest discover -s .claude/bin -p "test_*.py"`: only other packages' criteria in `test_short_outputs.py` and `test_lean`'s budget may be red.

#### WP-03 · Documentation and release 2.24.0

- Wave: 2.
- Files: `docs/how-it-works.md`, `.claude-plugin/plugin.json`, `.claude/bin/upgrade.py`, `.claude/flow-budget.json`, `.claude/bin/test_acceptance_v222.py`.
- ACs: AC-008.
- Patterns to mirror: `.claude/bin/upgrade.py:156-170`; `docs/how-it-works.md:169`.
- Gotchas: the note goes directly above `"2.23.0"`; `how-it-works.md` names no version; the budget is measured last; `flow-history.json` is regenerated last, on a full clone.
- Validation: `python3 -m unittest discover -s .claude/bin -p "test_*.py"`, all green; `node .claude/bin/test_workflow.mjs`; `python3 .claude/bin/agentic.py quality`.

```json wp-manifest
{
  "maintainer": true,
  "stack": ["python", "typescript"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(node .claude/bin/test_workflow.mjs)", "Bash(python3 .claude/bin/agentic.py quality)"],
  "acceptance": {"files": [".claude/bin/test_short_outputs.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_short_outputs.py"},
  "verify": {"build": "python3 -m unittest discover -s bench -p \"test_*.py\"", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s bench/acceptance", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": ["docs/assets/"], "codemap": null},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [], "files": [".claude/bin/outputs.py", ".claude/bin/test_outputs.py", ".claude/bin/installer.py", ".claude/bin/command_log.py"],
     "acs": ["AC-001", "AC-002", "AC-003", "AC-004", "AC-005", "AC-006"], "mirror": [".claude/bin/waiting.py:60-75", ".claude/bin/waiting.py:106-113", ".claude/bin/command_log.py:121-171"]},
    {"id": "WP-02", "wave": 1, "depends_on": [], "files": [".claude/rules-library/common.md", ".claude/rules/agentic/common.md", ".claude/commands/implement.md"],
     "acs": ["AC-007"], "mirror": [".claude/rules-library/common.md:55-59", ".claude/commands/implement.md:61"]},
    {"id": "WP-03", "wave": 2, "depends_on": ["WP-01", "WP-02"], "files": ["docs/how-it-works.md", ".claude-plugin/plugin.json", ".claude/bin/upgrade.py", ".claude/flow-budget.json", ".claude/bin/test_acceptance_v222.py"],
     "acs": ["AC-008"], "mirror": [".claude/bin/upgrade.py:156-170", "docs/how-it-works.md:169"]}
  ]
}
```

## 9. Test strategy

- Unit: `test_outputs.py` (WP-01), `unittest`, temporary roots, payloads built in the test.
- Acceptance: `test_short_outputs.py`, written before the code.
- No test can run a real Claude Code: that it honours `updatedToolOutput` for a subagent's Bash call is checked in the first real run (section 11).
- Executed by hand (`"maintainer": true`).

## 10. Decisions

| Decision | Discarded | Why |
|---|---|---|
| A PostToolUse hook of the flow cuts the output (user's choice) | `bashOutputMaxChars` in the project's settings; instructions only | Only the flow's agents are touched; the agent sees the failure, not the first 2,000 characters; the cut is deterministic and counted |
| 80 lines or 8000 characters (user's choice for the lines) | 200 lines; a configurable value | The value the analysis proposed; the character limit catches one huge line |
| 40 failing lines and the last 20 | The first lines | The same 40 the agents' `agentic.py acceptance` shows; a summary is usually at the end |
| The owner comes from the claim (or `AGENTIC_WP`) | The `agent_type` | Every agent with a zone claims first; the gatekeeper and other subagents never claim, so their output is never touched |
| On a failed call the hook only counts | Replacing it too | The docs do not say `updatedToolOutput` applies to PostToolUseFailure; the count shows how many long failures still reach an agent |
| Cut counts in `timings.outputs` (user's choice) | `cache_read` alone | Ties a change in `cache_read` to the cuts that made it |
| Saved outputs are emptied with the run's log | Kept | They belong to one run, like the cache |
| `timings.outputs` only when an output was logged | Always present, `[]` when empty | The empty `timings` other tests pin keeps its shape |
| A saved file is created exclusively | Counting the files | Reviewers share the `REVIEW` claim and can save at the same moment |
| Version 2.24.0 | 2.23.1 | A new hook |

## 11. Risks and open questions

- **Not checked against a running Claude Code**: the replacement format comes from the docs (4b quotes them); a value Claude Code does not accept is ignored and the agent sees the whole output, as today, while `chars_saved` would still count it. The first real run must be checked in an agent's transcript before `chars_saved` is trusted.
- **Failing runs are probably never cut.** A failing test run exits non-zero and most likely arrives as a PostToolUseFailure, which is only counted; those are the main target. Claude Code already keeps a failure's output inline to about 10,000 characters as a head-and-tail excerpt (tools reference). What this change cuts for sure is a long *passing* output (a verbose green run, a long build log). `not_cut` measures the rest; the remedy, if it is large, is a later change.
- **The flow's own agents read the file**: an agent that needs more than the failing lines spends a Read or a grep; that is the trade.
- **A command whose useful line is neither a failure nor at the end** (a long log with the answer in the middle) is shown without it; the file has it.
- **How much this saves** is not measured.
- **Rollback**: remove the two settings entries (or install 2.23.0); nothing else depends on the hook.

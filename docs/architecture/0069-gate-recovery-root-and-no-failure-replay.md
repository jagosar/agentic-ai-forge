# Architecture: the workflow recovers a seq answer the gatekeeper garbled, the hook keeps agentic.py at the root and unrepeated, and no failure is replayed from the cache (issues 247, 184 and 248; agentic-flow 2.27.4)
Type: fix · Size: standard

## 1. Goal

These are the P0 items of roadmap #244. Each one stops runs on 2.27.3.

- **#247: "no usable result".** In two xmm-next runs (`wf_7f5a6720-940`, `wf_17f260fd-a60`), the haiku gatekeeper got a valid exit-3 `seq` JSON. It ran the same state-changing command a second time, then returned a wrapped or shortened copy. The workflow's `lastJson` found no parsable line, `seq()` returned `null`, and the run stopped with the generic `LOST` text.
- **#184: a `cd` in the orchestrator breaks the run.** The gatekeeper runs `python3 .claude/bin/agentic.py ...`, a relative path, from the directory it inherits. After a `cd` into a subfolder, Python cannot find the script. This was seen on 2.27.3 at `close-stage`.
- **#248: a cached failure is replayed.** After the test-author fixed a test inside its stage, its acceptance rerun was served the earlier failure from the cache. Today only `verify` and `baseline` are never replayed a failure (`REPLAY_FRESH_CALLERS`).

After this change (the user's choices):
- **#247:**
  - `seq` accepts `--tag N` and saves `{"tag", "run"}` with the payload in `runs/seq.json`.
  - A new read-only command, `seq-result --tag N`, prints that saved payload (bounded as `seq` prints it) only when the tag and the run id match. Otherwise it exits 3.
  - When a multi-command reply has no readable JSON and its exit code is 0, 1 or 3, the workflow makes one `seq-result` call and uses its answer.
  - If that also fails, the stop names the cause: the exit code, the reply's size, "no JSON line the workflow could read", and that the saved result was not this call's.
- **#184, the gatekeeper's directory (the user's revised choice):** a subagent's `cd` does not persist between its Bash calls (Claude Code's sub-agents docs), so the gatekeeper cannot be told to `cd` first. Instead:
  - `/implement` passes the absolute root in the workflow's args (`{"root": "<abs>"}`, from `$CLAUDE_PROJECT_DIR` or `git rev-parse --show-toplevel`).
  - Every gate then sends `cd "<root>" && python3 .claude/bin/agentic.py …`. Claude Code's permissions docs say a compound command runs without a prompt when each part is allowed, and a `cd` into the working directory is read-only.
  - Without `root` (an older launch), the command stays relative, as today.
- **#247 and #184, in the hook:**
  - It refuses an agent's second identical state-changing `agentic.py` command.
  - It refuses a relative `python3 .claude/bin/agentic.py` command whose effective directory lacks that path, naming the compound form to use. The effective directory is the `cd` target when the command starts with `cd "<dir>" &&`, otherwise the caller's `cwd`.
- **#248:** a stored failure is never replayed to anyone, except to the `--expect red` close of an acceptance stage, where red is the expected result.

Reproduction: on `main` (2.27.3), these were read in the code and in the tests' worlds; they are re-run as tests before any fix:
- `test_workflow.mjs`'s `garbleOn: 'close-stage 1 '` world ends `wave 1` with `the gatekeeper returned no usable result (a timeout or garbled output)` and nothing else. No recovery call is made.
- The hook lets through a Bash call `python3 .claude/bin/agentic.py seq close-stage 1 WP-01=done` repeated by the same `agent_id`.
- The hook lets through `python3 .claude/bin/agentic.py open-stage 1` with `cwd` set to a subfolder.
- A probe that makes `run_logged` never replay a failure fails five existing tests, listed in 4b. Today those tests pin the replay.

## 2. Scope

### Included
- `launch.py`: `seq --tag`; `seq_result`.
- `agentic.py`: the `seq-result` command.
- `agentic-implement.js`: `--tag`, the recovery call, and the stop's reason.
- A new `gate_guard.py`, called from `guardrail.universal_checks`: the repeat guard and the root check.
- `gatekeeper.md`: rule 1 also accepts `cd "<dir>" && python3 .claude/bin/agentic.py …`.
- `implement.md`: `args` carry `root`.
- `command_log.run_logged` and `verification.acceptance_result`: no replay of a failure, except to the red close.
- Docs and release 2.27.4.

### Excluded (non-goals)
- Moving the gatekeeper to another model.
- Recovery for single-command gates: they save no result.
- The Python engine's gate. It runs `agentic.py` itself, so it never receives a paraphrased copy.
- The third #247 case (a verify output cut mid-string). Its data is pending, and the recovery may cover it.

## 3. Stack
Python 3.9+ (standard library only), and Node.js for `test_workflow.mjs`.

## 4. Repository structure
```
.claude/bin/command_log.py               WP-01  run_logged(..., replay_failure=False)
.claude/bin/verification.py              WP-01  acceptance_result passes replay_failure for --expect red
.claude/bin/test_command_log.py          WP-01  replay test: only the red close gets a failure
.claude/bin/test_cycle_d.py              WP-01  an agent no longer reuses a red acceptance
.claude/bin/test_faster_runs.py          WP-01  ac_005/ac_006: a failure is run again
.claude/bin/gate_guard.py                WP-02  repeated_state_command, misplaced_flow_command (new)
.claude/bin/guardrail.py                 WP-02  universal_checks calls them
.claude/agents/gatekeeper.md             WP-02  rule 1 accepts the cd-prefixed form
.claude/bin/installer.py                 WP-02  INSTALL_BIN gains gate_guard
.claude/bin/launch.py                    WP-03  seq --tag; seq_result
.claude/bin/agentic.py                   WP-03  seq-result
.claude/workflows/agentic-implement.js   WP-03  --tag, recovery, the stop's reason, the cd-prefixed gate
.claude/commands/implement.md            WP-03  args carry root
.claude/bin/test_workflow.mjs            WP-03  the world answers seq-result; garble tests
.claude/bin/test_definitions.py          WP-03  44 commands
docs/how-it-works.md                     WP-04
.claude-plugin/plugin.json               WP-04  2.27.4
.claude/bin/upgrade.py                   WP-04  NOTES["2.27.4"]
.claude/flow-budget.json                 WP-04
.claude/bin/test_cycle_zc.py             AT
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| The replay rule | `.claude/bin/command_log.py:28`, `.claude/bin/command_log.py:170-198` | `if hit is not None and hit["code"] != 0 and not replay_failure: hit = None`; `REPLAY_FRESH_CALLERS` goes | read |
| The acceptance runs that reach `run_logged` | `.claude/bin/verification.py:173-190` | `acceptance_result(..., expect, ...)` passes `replay_failure=(expect == "red")` | read |
| Tests that pin the old replay (WP-01 updates each) | `.claude/bin/test_command_log.py:79-90`, `.claude/bin/test_cycle_d.py:42-45`, `.claude/bin/test_faster_runs.py:238-252`, `.claude/bin/test_faster_runs.py:255-277` | `test_command_log`: the fresh-callers loop becomes "every caller without replay_failure runs a failure again", a stored success is still replayed to all, and `replay_failure=True` replays a failure. `test_cycle_d:42-45`: two agent runs of a red acceptance run it twice. `test_faster_runs` ac_005: the second report on the same tree reruns (`calls` 2, message "the same tree: a failure is run again"), then counts shift by one. ac_006: the second `acceptance` is not `(reused)` and `calls` has two entries; after `verify`, counts are (4, 1); `suite` reruns the failing acceptance (acc +1), reuses the passing tests, and prints `(reused)` once | read |
| A test pins the docs' replay phrase | `.claude/bin/test_cycle_d.py:95-97` | `how-it-works.md` keeps the words "never replays a failure" (WP-04) | read |
| JS tests that pin today's prompts and counts (WP-03 updates each) | `.claude/bin/test_workflow.mjs:244-248`, `.claude/bin/test_workflow.mjs:374-377`, `.claude/bin/test_workflow.mjs:413-418` | The first two compare the prompt with the tag stripped (`--tag \d+ ` removed); the third: a garbled prepare makes call 1, its recovery call 2, the retry 3 and its recovery 4 (`gateCalls` 4) | read |
| The docstring lists every subcommand | `.claude/bin/test_definitions.py:508-511` | `agentic.py`'s `Subcommands:` gains `seq-result` | read |
| `seq`: runs the steps, saves `seq.json`, prints a bounded line | `.claude/bin/launch.py:512-541`, `.claude/bin/repo_scan.py:289-300` | `--tag N` (digits) is the first two tokens; the saved payload gains `"tag"` and `"run": command_log.run_id()`; the printed line is unchanged | read |
| The commands table | `.claude/bin/agentic.py:541-560` | `"seq-result": cmd_seq_result`; `.claude/bin/test_definitions.py:511` counts 44 | read |
| The workflow's `gate`, `lastJson`, `seq`, `seqRetry` | `.claude/workflows/agentic-implement.js:112-150` | Multi-command `seq` sends `seq --tag ${++seqTag} a + b`; on an unreadable reply with exit 0/1/3, one `gate('seq-result --tag N')` | read |
| `LOST` and its stops | `.claude/workflows/agentic-implement.js:439-440`, `.claude/workflows/agentic-implement.js:723`, `.claude/workflows/agentic-implement.js:792`, `.claude/workflows/agentic-implement.js:948`, `.claude/workflows/agentic-implement.js:955`, `.claude/workflows/agentic-implement.js:1275`, `.claude/workflows/agentic-implement.js:1332` | `lost()` returns `LOST` plus ` (<reason>)` when the last seq recorded one | read |
| The test world's gatekeeper | `.claude/bin/test_workflow.mjs:30-70`, `.claude/bin/test_workflow.mjs:413-432` | Strip `--tag N` before splitting; answer `seq-result` with the saved steps when `scenario.recover` is set | read |
| The hook's checks for everyone | `.claude/bin/guardrail.py:297-312` | Two calls into `gate_guard`, after the `release` refusal | read |
| `guardrail.py` has 794 lines (limit 800) | `.claude/bin/guardrail.py:1-794` | The logic lives in `gate_guard.py` | read |
| Hooks run from `$CLAUDE_PROJECT_DIR`, whatever the agent's cwd | `.claude/settings.json:1-20` | The hook can judge a `cwd` from outside it | read |
| The gatekeeper's rules | `.claude/agents/gatekeeper.md:12-20` | Rule 1 accepts the `cd "<dir>" && python3 .claude/bin/agentic.py` form; rule 2 is unchanged | read |
| Every non-test module must be installed | `.claude/bin/installer.py:19-23`, `.claude/bin/test_install.py:380-387` | `gate_guard` joins `INSTALL_BIN` | read |
| The hook path may not import heavy modules | `.claude/bin/test_hook_path.py:19-21` | `gate_guard` imports only `core` and the standard library | read |
| The workflow's launch args | `.claude/commands/implement.md:29-31` | `args`: `{ "root": "<abs root>" }`, plus `start_wave` when given | read |
| The release notes | `.claude/bin/upgrade.py:150-160` | `NOTES["2.27.4"]` directly above `"2.27.3"` (line 156), not at the dict's top | read |

## 5. Data model
- `runs/seq.json`: the payload as today, plus `"tag": <int or null>` and `"run": <run id or null>`.
- `.claude/state/agent-commands.json`: `{agent_id: [command, ...]}`, at most 50 agents kept (the oldest dropped).

## 6. Contracts between modules

```python
# .claude/bin/command_log.py
def run_logged(manifest, key, cmd, by, timeout=None, replay_failure=False):
    """As today, except that a stored result whose code is not 0 is replayed only when replay_failure is True
    (design 0069, issue 248)."""

# .claude/bin/launch.py
def seq(steps):          # steps may start with "--tag", "<digits>"; the tag is saved, never printed in a step
def seq_result(args):    # seq-result --tag N: prints the saved payload (bounded_seq) and exits as seq did (0 if ok,
                         # else the first failing step's code), only when its tag is N and its run is run_id() and
                         # not None (a saved run of null never matches); otherwise prints
                         # "no saved seq result for tag N in this run" and exits 3.

# .claude/bin/gate_guard.py
STATE_COMMANDS = ("seq", "open-stage", "close-stage", "verify", "baseline")
def repeated_state_command(agent_id, command):
    """None, or the refusal text when this agent already ran the same state-changing agentic.py command (the
    first word after agentic.py in STATE_COMMANDS). Records the command when it is not refused."""
    # Refusal: "this exact command already ran in this call: return its first result; close-stage, open-stage and
    #           verify change state and are never run twice."
def misplaced_flow_command(command, cwd):
    """None, or the refusal text when the command runs `.claude/bin/agentic.py` by its relative path and
    <dir>/.claude/bin/agentic.py does not exist, where <dir> is the `cd` target when the command starts with
    `cd "<dir>" &&` (or an unquoted path), else cwd. No cwd and no cd prefix: None."""
    # Refusal: "Your shell is in <dir>, not the repository root: run it as `cd \"<ROOT>\" && <the command>`."
```

- `guardrail.universal_checks` gains a `cwd` parameter (`guard` passes `data.get("cwd")`). For a Bash call: `misplaced_flow_command` for every caller (no `cwd`: no check), then `repeated_state_command` only when `agent_id` is set; `block(text)` when either returns text. The repeat guard records a command when it does not refuse it; a later refusal by `require_claim` or `bash_rules` still counts it as run (an accepted imprecision: the gatekeeper has no zone, so neither applies to it).
- `seq`: reads `run_id()` after the steps ran (the prepare `seq` runs `pipeline-plan`, which writes a new id). The printed line and `seq-result`'s line are `bounded_seq` of the payload without `tag` and `run`, with the same `full` path, so both are the same line.
- The workflow:
  - **The gate's command:** `const ROOT = typeof opts.root === 'string' && opts.root.startsWith('/') || /^[A-Za-z]:[\\/]/.test(opts.root || '') ? opts.root : null`; `AGENTIC` is `cd "${ROOT}" && python3 .claude/bin/agentic.py` when `ROOT` is set, else today's relative form. The gate prompt still says "Run exactly this command".
  - **`seq()`:** multi-command calls send `seq --tag ${n} …`, where `n` is a counter starting at 1 per run. The recorded gates keep the commands without the tag.
  - **Recovery:** when the reply exists, its exit code is in `ANSWERED` and its JSON has no `steps`, one `gate('seq-result --tag n')`. If that reply's JSON has `steps`, use it. Otherwise set `lostWhy` to `the reply had exit <code> and <length> characters but no JSON line the workflow could read; the saved result was not this call's` and return `null`.
  - **`lostWhy`** is reset to `null` at the start of every `seq()` call.
  - **The two JS test titles** (AC-004 checks them by name): `'a garbled seq reply is recovered from seq-result'` and `'an unrecoverable garbled reply names its cause'`.
  - **`lost()`:** returns `LOST` followed by ` (${lostWhy})` when `lostWhy` is set, and every `stop(…, LOST)` uses `lost()`.
  - A timeout (exit 124) and a lost agent keep today's behaviour.

## 7. Conventions
- Mirror each module's style.
- Lines of at most 120 characters; no new long line in the JS.
- Tests named `test_ac_00N_<behaviour>`.
- Before WP-03, the maintainer raises the JS file's stored lines in `quality-baseline.json` from 1360 to 1390 by hand (the user's choice). Check: `grep -A2 'agentic-implement.js' .claude/quality-baseline.json` shows 1390.
- Archived by the maintainer after implementation as `docs/architecture/0069-gate-recovery-root-and-no-failure-replay.md`, with its line in `docs/architecture/README.md`.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · No stored failure is replayed, except to the red close (#248)
  - Scenario: `test_command_log`'s `run_as(by, stored)` with a stored result of code 1 (it patches the run); `acceptance_result` is exercised in a `test_faster_runs.Case` repo through `Case.py(...)`, so the ledger it writes is the temporary repo's.
  - Expected:
    - `agent`, `gate:WP-01`, `verify` and `acceptance` with `replay_failure=False` all run the command again;
    - `acceptance_result(manifest, "red")` replays it;
    - a stored success is still replayed to every caller.
  - Must not: replay a failure to `acceptance_result(manifest, "green")`.
  - Check: `test_cycle_zc.py`. It fails on `main`.
  - WP: WP-01

- AC-002 · The hook refuses a repeated state-changing command and a misplaced relative one (#247, #184)
  - Scenario: a `test_agentic.Repo`, through `Repo.run("hook")`.
  - Expected:
    - the same `agent_id` sending `python3 .claude/bin/agentic.py seq close-stage 1 WP-01=done` twice: the first passes, the second exits 2 with `already ran in this call`;
    - `python3 .claude/bin/agentic.py open-stage 1` with `cwd` `<repo>/src`: exit 2, with `Your shell is in` and the repo's resolved root.
  - Must not:
    - refuse a repeated `agentic.py acceptance`, `agentic.py suite` or `agentic.py seq-result --tag 3` (not state-changing);
    - refuse `cd "<repo>" && python3 .claude/bin/agentic.py open-stage 1` sent with `cwd` `<repo>/src`;
    - refuse a repeat by another `agent_id`;
    - refuse a command from the root, or one that runs `agentic.py` by an absolute path.
  - Check: `test_cycle_zc.py`. It fails on `main`.
  - WP: WP-02

- AC-003 · `seq --tag` and `seq-result` (#247)
  - Scenario: a `test_faster_runs.Case` repo; the run id comes from `command_log.reset()` run inside the repo through `Case.py(...)`.
  - Action:
    1. `agentic.py seq --tag 7 codemap + docs-check`;
    2. `agentic.py seq-result --tag 7`;
    3. `agentic.py seq-result --tag 8`;
    4. a new run id, then `seq-result --tag 7`.
  - Expected:
    - the saved `seq.json` has `"tag": 7` and the run id;
    - the second step prints the same JSON line as the first, and exits with the same code;
    - the third and fourth exit 3 with `no saved seq result for tag`.
  - Must not: print the tag inside a step's `cmd`.
  - Check: `test_cycle_zc.py`. It fails on `main`.
  - WP: WP-03

- AC-004 · The workflow recovers a garbled seq reply, and names the cause when it cannot (#247)
  - Scenario: `node .claude/bin/test_workflow.mjs`.
    - a world where the reply to `close-stage 1 …` is garbled (exit 3, the text `Command: … Exit code: 3`) but `seq-result` returns the real steps;
    - a world where both are garbled (both exit 3, no JSON);
    - a world launched with `args.root` = `/abs/repo`: every gatekeeper prompt ends with `cd "/abs/repo" && python3 .claude/bin/agentic.py …`.
  - Expected:
    - the first run continues past wave 1, with one `seq-result --tag` call recorded;
    - the second ends `wave 1`, its `detail` starts with the `LOST` text and holds `no JSON line the workflow could read`;
    - no `close-stage` is sent twice in either world;
    - `test_cycle_zc.py` runs `node .claude/bin/test_workflow.mjs` and asserts that these two tests exist and pass.
  - Must not:
    - make a recovery call after a timeout (exit 124);
    - change the conformance scenarios' summaries (the gates keep no tag).
  - Check: `test_cycle_zc.py` and `test_workflow.mjs`.
  - WP: WP-03

- AC-005 · Docs and release 2.27.4
  - Expected:
    - the version is at least 2.27.4, and the notes of 2.27.4 name `247`, `184` and `248`;
    - `gatekeeper.md` holds `cd "` and `&& python3 .claude/bin/agentic.py`;
    - `implement.md` holds `"root"`;
    - `docs/how-it-works.md` holds `seq-result`, `gate_guard.py` and `never replays a failure`, and has a line holding both `--expect red` and `replay`.
  - Must not: pin the version in the docs (test_releases checks it).
  - Check: `test_cycle_zc.py`, skipped outside the flow's repo.
  - WP: WP-04

### Work packages

#### WP-01 · No failure replayed from the cache

- Wave: 1.
- Files:
  - `.claude/bin/command_log.py`;
  - `.claude/bin/verification.py`;
  - `.claude/bin/test_command_log.py`;
  - `.claude/bin/test_cycle_d.py`;
  - `.claude/bin/test_faster_runs.py`.
- ACs: AC-001.
- Patterns to mirror: `.claude/bin/command_log.py:170-198`.
- Gotchas:
  - `stage.agent_acceptance` and `gate_check` call `run_logged` directly and get the default (`False`).
  - The updates of each pinned test are in 4b's first row; no other assertion changes.
- Validation:
  - `python3 -m unittest discover -s .claude/bin -p test_command_log.py`;
  - `python3 -m unittest discover -s .claude/bin -p test_cycle_d.py`;
  - `python3 -m unittest discover -s .claude/bin -p test_faster_runs.py`;
  - `python3 -m unittest discover -s .claude/bin -p test_cycle_zc.py -k ac_001`.

#### WP-02 · The hook's repeat guard and root check

- Wave: 1.
- Files:
  - `.claude/bin/gate_guard.py`;
  - `.claude/bin/guardrail.py`;
  - `.claude/agents/gatekeeper.md`;
  - `.claude/bin/installer.py`.
- ACs: AC-002.
- Patterns to mirror: `.claude/bin/guardrail.py:297-312`.
- Gotchas:
  - `guardrail.py` may grow by 6 lines at most.
  - `gate_guard` stores its record with `core.locked_json` under `STATE`, and fails open on `OSError`: a guard that cannot read or write its record never blocks.
  - The relative path is matched as `python3?\s+\.claude/bin/agentic\.py\b` at the start of the command or after `;`, `&&` or `|`.
- Validation:
  - `python3 -m unittest discover -s .claude/bin -p test_guardrail.py`;
  - `python3 -m unittest discover -s .claude/bin -p test_cycle_zc.py -k ac_002`.

#### WP-03 · seq --tag, seq-result and the workflow's recovery

- Wave: 1.
- Files:
  - `.claude/bin/launch.py`;
  - `.claude/bin/agentic.py`;
  - `.claude/workflows/agentic-implement.js`;
  - `.claude/bin/test_workflow.mjs`;
  - `.claude/bin/test_definitions.py`;
  - `.claude/commands/implement.md`.
- ACs: AC-003, AC-004.
- Patterns to mirror:
  - `.claude/bin/launch.py:512-541`;
  - `.claude/workflows/agentic-implement.js:112-150`.
- Gotchas:
  - The JS limit is 1420 once the stored size is 1390.
  - `launch.py` and `agentic.py` keep their long-line counts.
  - The test world strips `--tag N` before it records the gates.
- Validation:
  - `node .claude/bin/test_workflow.mjs`;
  - `python3 -m unittest discover -s .claude/bin -p test_pipeline.py`;
  - `python3 -m unittest discover -s .claude/bin -p test_definitions.py`;
  - `python3 -m unittest discover -s .claude/bin -p test_cycle_zc.py -k ac_003 -k ac_004`.

#### WP-04 · Docs and release 2.27.4

- Wave: 2.
- Files: `docs/how-it-works.md`, `.claude-plugin/plugin.json`, `.claude/bin/upgrade.py`, `.claude/flow-budget.json`.
- ACs: AC-005.
- Patterns to mirror: `.claude/bin/upgrade.py:150-160`.
- Edits:
  - **`how-it-works.md`:**
    - the recovery through `seq-result`;
    - the hook's two refusals;
    - the rule that a failure is never replayed except to the red close;
    - `gate_guard.py` in the module tree.
  - **`NOTES["2.27.4"]`:** three entries, naming #247, #184 and #248.
  - `how-it-works.md` keeps the phrase "never replays a failure" (pinned by `test_cycle_d.py:97`).
  - **`flow-budget.json`:** the values `test_lean.py` prints once the other packages are in, with a `why` naming 2.27.4.
- Validation:
  - `python3 -m unittest discover -s .claude/bin -p test_lean.py`;
  - `python3 -m unittest discover -s .claude/bin -p test_cycle_zc.py -k ac_005`.

```json wp-manifest
{
  "maintainer": true,
  "stack": ["python", "typescript"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(node .claude/bin/test_workflow.mjs)", "Bash(python3 .claude/bin/agentic.py quality)"],
  "acceptance": {"files": [".claude/bin/test_cycle_zc.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_zc.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": ["docs/assets/"], "codemap": null},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [], "files": [".claude/bin/command_log.py", ".claude/bin/verification.py", ".claude/bin/test_command_log.py", ".claude/bin/test_cycle_d.py", ".claude/bin/test_faster_runs.py"],
     "acs": ["AC-001"], "mirror": [".claude/bin/command_log.py:170-198"]},
    {"id": "WP-02", "wave": 1, "depends_on": [], "files": [".claude/bin/gate_guard.py", ".claude/bin/guardrail.py", ".claude/agents/gatekeeper.md", ".claude/bin/installer.py"],
     "acs": ["AC-002"], "mirror": [".claude/bin/guardrail.py:297-312"]},
    {"id": "WP-03", "wave": 1, "depends_on": [], "files": [".claude/bin/launch.py", ".claude/bin/agentic.py", ".claude/workflows/agentic-implement.js", ".claude/bin/test_workflow.mjs", ".claude/bin/test_definitions.py", ".claude/commands/implement.md"],
     "acs": ["AC-003", "AC-004"], "mirror": [".claude/bin/launch.py:512-541", ".claude/workflows/agentic-implement.js:112-150"]},
    {"id": "WP-04", "wave": 2, "depends_on": ["WP-01", "WP-02", "WP-03"], "files": ["docs/how-it-works.md", ".claude-plugin/plugin.json", ".claude/bin/upgrade.py", ".claude/flow-budget.json"],
     "acs": ["AC-005"], "mirror": [".claude/bin/upgrade.py:150-160"]}
  ]
}
```

## 9. Test strategy
- Gate before wave 1: the maintainer raises the JS file's stored lines to 1390 and checks it with the grep of section 7.
- Temporary repos for the cache, the hook and `seq`.
- The JS test world for the recovery.
- `test_cycle_zc.py` is written first.
- The plan is executed by hand.

## 10. Decisions

| Decision | Discarded | Why |
|---|---|---|
| A read-only `seq-result` recovery call, with a tag and the run id (user's choice) | Read seq.json from the workflow | The workflow has no disk |
| The tag keeps a stale `seq.json` from being taken as this call's | Comparing the step commands | The same `seq verify + …` repeats across fix cycles |
| The hook refuses a repeated state-changing command per `agent_id` (user's choice) | A rule in `gatekeeper.md` only | The rule already says not to repeat, and haiku repeated anyway |
| Every gate sends `cd "<root>" && python3 .claude/bin/agentic.py …` with the root from `/implement`'s args (user's revised choice) | The hook refuses and the gatekeeper runs `cd` alone; the hook rewrites the command (`updatedInput`) | A subagent's `cd` does not persist between Bash calls; a rewrite is more mechanism in the hook, and its behaviour in auto mode is not documented |
| No failure replayed, except to the red close (user's choice) | None at all | The wave-0 close would rerun the suite for a red result it already has |
| The JS file's stored lines raised to 1390 by hand (user's choice) | Make room first | About 20 lines are needed |
| Version 2.27.4 | 2.28.0 | Fixes |

## 11. Risks and open questions
- The permissions docs show the `Bash(cmd *)` rule form; the flow's rule is `Bash(python3 .claude/bin/agentic.py:*)`. That the compound `cd "<root>" && …` runs without a prompt under it is documented in principle, not tested here. If it prompts, the run waits for the person; the hook's misplaced-path text names the cause. When the `cd` is refused, the run stops with the hook's text, which names the cause.
- Agents and gates now rerun a failing acceptance command on an unchanged tree. It costs time, but always gives a current answer.
- The third #247 case (a cut verify output) is not reproduced.
- Rollback: install 2.27.3.

## Annex A · Conflict scan

| Pair | Shared contract | Conflict |
|---|---|---|
| WP-01 · WP-03 | None | Disjoint files |
| WP-02 · WP-03 | `seq` is a state command for the guard; `seq-result` is not | Fixed in section 6 |
| Each package's tests · its code | The pinned replay tests (WP-01), the garble tests and command count (WP-03) | Owned and listed in 4b |

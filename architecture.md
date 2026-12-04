# Architecture: a timed-out gatekeeper call stops with its reason, status names quiet agents, a resumed run frees the stopped agents' claims, and the implementer is told the commands it may run (issues 150, 161, 118; agentic-flow 2.24.5)
Type: fix · Size: standard

## 1. Goal

Cycle C of issue 170. (150) A host that suspended mid-run left agents hung, and nothing in the result said so. After this change, a gatekeeper Bash call that timed out (exit 124) is never retried, because the command may have run. The run closes `REVIEW` with that reason. `agentic.py status` also lists the agents of a run that have made no tool call for 15 minutes, and the guide explains how to keep the computer awake. There is no watchdog. (161 follow-up) A resumed run no longer needs a person to free the stopped agents' claims. `/implement` runs `agentic.py release` before relaunching, and `run-pipeline` does the same when it resumes; agents still cannot run it. (118) An implementer in auto mode invented an inline `powershell -Command` test run, which the classifier blocked. Its brief now ends with the exact commands it may run, and the docs say which rule forms auto mode keeps.

## 2. Scope

### Included

- Both engines: a step that exited 124 in `seq_retry`/`seqRetry` is not retried. It is recorded in the result's `gate_timeouts`, and every later stop's detail names it. In the native engine, a multi-command gatekeeper reply with exit 124 and no readable JSON becomes a step with exit 124.
- The hook records each flow agent's last tool call, and `status` shows the quiet ones.
- A keep-awake note in the guide.
- `/implement` and `run-pipeline` free every claim when they resume. The texts that said only a person frees a claim are updated.
- The brief of each package ends with the manifest's `verify` commands and `allow_bash` rules. `implementer.md` tells the implementer to run only those.
- How-it-works covers auto mode and `sync-permissions`.
- Release 2.24.5.

### Excluded (non-goals)

- A watchdog, or any automatic restart of a quiet agent (the user's choice).
- Retrying a gatekeeper call that timed out (the user's choice).
- Keeping the computer awake from the flow itself.
- Changing what `sync-permissions` writes. Auto mode keeps narrow rules like the ones it writes, and the classifier still judges an inline `-Command` (section 10).
- Rewriting the archived design 0040. This design records that its "a person's decision" rule now includes `/implement` when it resumes.

## 3. Stack

Python 3.9+ (standard library only) and the Node.js the CI uses for `test_workflow.mjs`. No new dependency.

- Unit and acceptance: `python3 -m unittest discover -s .claude/bin -p "test_*.py"`
- The workflow: `node .claude/bin/test_workflow.mjs`
- Quality limits: `python3 .claude/bin/agentic.py quality`

## 4. Repository structure

```
.claude/bin/pipeline_parts.py            WP-01  gate_timeout_note
.claude/bin/pipeline.py                  WP-01  seq_retry: no retry on 124; gate_timeouts; stop() appends the note
.claude/workflows/agentic-implement.js   WP-01  the same; seq turns an unreadable 124 reply into a step
.claude/bin/conformance.json             WP-01  one scenario (Annex B)
.claude/bin/test_workflow.mjs            WP-01  harness option gateTimeoutOn, a test, gate_timeouts in the --dump summary
.claude/bin/test_pipeline.py             WP-01  gate_timeouts in summarize
.claude/bin/idle.py                      WP-02  new: quiet_agents, describe
.claude/bin/test_idle.py                 WP-02  new: unit tests
.claude/bin/guardrail.py                 WP-02  record_hook_seen keeps each flow agent's last call; the release texts
.claude/bin/core.py                      WP-02  ledger_render: the "Quiet agents" section
.claude/bin/installer.py                 WP-02  INSTALL_BIN gains idle
.claude/bin/test_release_claims.py       WP-02  its refusal text pin (line 21)
.claude/bin/launch.py                    WP-03  run_pipeline frees every claim when it resumes
.claude/commands/implement.md            WP-03  release before a resumed launch
.claude/bin/brief.py                     WP-04  the commands block at the end of a package's brief
.claude/agents/implementer.md            WP-04  run only the brief's commands
.claude/bin/test_brief_commands.py       WP-04  new: unit tests
docs/how-it-works.md                     WP-05
docs/how-to/README.md                    WP-05  keep-awake and quiet agents (same line count)
.claude-plugin/plugin.json               WP-05  2.24.5
.claude/bin/upgrade.py                   WP-05  NOTES["2.24.5"]
.claude/flow-budget.json                 WP-05
.claude/bin/test_acceptance_v222.py      WP-05  its version pin (line 229)
.claude/bin/test_cycle_c.py              AT     the acceptance tests of this design
.claude/quality-baseline.json            by hand: agentic-implement.js's stored lines, before wave 1 (section 11)
.claude/flow-history.json                by hand, last commit
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| `seq_retry` retries once when the reply was lost or the last step exited outside 0, 1, 3 with no JSON (which includes 124), recording `environment_retries` | `.claude/bin/pipeline.py:98-110` | A last step with exit 124 returns at once, with no retry and no `environment_retries` entry | read |
| The native `seq` returns `null` for an unreadable multi-command reply; `seqRetry` mirrors `seq_retry` | `.claude/workflows/agentic-implement.js:117-138` | `seq` keeps a 124 reply as a step | read |
| The `stop` helpers in both engines | `.claude/bin/pipeline.py:75-76`, `.claude/workflows/agentic-implement.js:434` | They append `gate_timeout_note` | read |
| The run's initial keys in both engines | `.claude/bin/pipeline.py:69-74`, `.claude/workflows/agentic-implement.js:372` | Both gain `gate_timeouts: []` | read |
| How `prepare` reads its `seq_retry` result (a failed first step means `HOOKS_DEAD`; a failed `pipeline-plan` means an invalid manifest) | `.claude/bin/pipeline.py:207-222`, `.claude/workflows/agentic-implement.js:747-758` | `pipeline-plan failed: the manifest is not valid` only when that step exited 1 (agentic.py's refusal); any other failure says `pipeline-plan produced no readable output`; the note added by `stop` names a timeout | read |
| Where `open-stage acceptance` goes through `seq_retry` and its stop detail (wave 0); the acceptance-repair reopen also uses it | `.claude/bin/pipeline.py:260-262`, `.claude/workflows/agentic-implement.js:1004-1005`, `.claude/workflows/agentic-implement.js:669-670` | The conformance scenario uses wave 0's; every stop gets the note, the repair's included | read |
| The cross-engine summaries compared by conformance | `.claude/bin/test_pipeline.py:158-182`, `.claude/bin/test_workflow.mjs:575-610` | Both gain `gate_timeouts` | read |
| The sentence on who frees a claim in the docs | `docs/how-it-works.md:159` | WP-05 rewrites it (resuming frees them) | read |
| The harness answers gatekeeper calls; `garble` and `lost` simulate broken replies | `.claude/bin/test_workflow.mjs:30-36`, `.claude/bin/test_workflow.mjs:52-68`, `.claude/bin/test_workflow.mjs:390-393` | `gateTimeoutOn` mirrors `garbleOn` | read |
| gatekeeper.md: on a timeout, return exit 124 and do not run the command again | `.claude/agents/gatekeeper.md:24-31` | Unchanged | read |
| `record_hook_seen` writes the heartbeat (`ts`, `guarded_ts` for flow agents, `sessions`) under a lock | `.claude/bin/guardrail.py:493-512` | Gains `agents` | read |
| `is_flow_agent(data)` tells a flow agent's call apart | `.claude/bin/guardrail.py:485-491` | Reused | read |
| `ledger_render` lists the waiting agents first, from `waiting.py`, and hides the section if that module fails | `.claude/bin/core.py:452-470` | The quiet agents follow the same pattern | read |
| `waiting.py`: an observer module, standard library and `compat` only (`compat.locked` to read under the lock), `describe(w, now)` for a line | `.claude/bin/waiting.py:1-30` | `idle.py` mirrors it, with the same imports | read |
| Claims are `{agent_id: zone}` in `.claude/state/claims.json`; `release_claims(ids)` frees them (all when `ids` is empty) | `.claude/bin/core.py:44`, `.claude/bin/core.py:392-393`, `.claude/bin/guardrail.py:197-206` | Reused by `run_pipeline` | read |
| The refusal texts that say only a person frees a claim | `.claude/bin/guardrail.py:178-183`, `.claude/bin/guardrail.py:304-306` | Replaced by C4's texts | read |
| `cmd_release` prints `Released {id} (agent {a}).` and notes the ledger | `.claude/bin/agentic.py:188-199` | `run_pipeline` prints the same line | read |
| `run_pipeline` reads `--resume`/`--start-wave` | `.claude/bin/launch.py:604-617` | It frees the claims right after that | read |
| `/implement` passes `start_wave` to the workflow; its resume note tells a person to run release | `.claude/commands/implement.md:25-30`, `.claude/commands/implement.md:52` | Changed: C5 | read |
| A package brief ends with its manifest entry as JSON, then the rules | `.claude/bin/brief.py:84-107`, `.claude/bin/launch.py:268-284` | The commands block goes between them | read |
| `test_brief.py` pins the WP's JSON block with `assertIn`; `test_brief_rules.py` pins the end of the brief | `.claude/bin/test_brief.py:165-170`, `.claude/bin/test_brief_rules.py:36-38` | Both stay green: the block is added before the rules | read |
| implementer.md step 6: a check that cannot run goes to `not_checked`, not `BLOCKED` | `.claude/agents/implementer.md:65` | The new sentence goes in this step | read |
| `sync-permissions` writes each verify command exactly and as a `:*` prefix, and only exactly for inline PowerShell code | `.claude/bin/installer.py:117-137` | Unchanged | read |
| `INSTALL_BIN` lists the shipped modules | `.claude/bin/installer.py:18-21` | Add `idle` | read |
| Tests that pin texts this plan changes | `.claude/bin/test_release_claims.py:21`, `.claude/bin/test_release_claims.py:40-50`, `.claude/bin/test_acceptance_v222.py:229`, `acceptance/test_docs.py:155-160` | `PERSON` becomes C4's refusal start (WP-02); the claim refusal keeps `was already claimed` and `agentic.py release QA`; the README keeps ≤ 260 lines and no versions or counts | read |
| File sizes: `pipeline.py` 789 lines (limit 800); `agentic-implement.js` 1100 against 1073 + 30 | `.claude/quality-baseline.json:54-57` | Python helpers go in `pipeline_parts.py`; the JS stored size is raised by hand before wave 1 | read |

## 5. Data model

```
result (both engines): "gate_timeouts": ["prepare", "open-stage 2"]   # labels whose gatekeeper call timed out

.claude/state/hook-seen.json gains:
  "agents": {"<agent_id or AGENTIC_WP>": {"ts": 1796379450.6, "tool": "Bash", "command": "pytest -q"}}
  # written for flow agents only; entries older than 24 h are dropped on each write

quiet agent (idle.quiet_agents item):
  {"id": "WP-01", "agent": "a1b2", "idle_s": 3720, "tool": "Bash", "command": "pytest -q"}
```

Constants: `idle.IDLE_AFTER_S = 900`, `guardrail.AGENT_SEEN_KEEP_S = 86400`.

## 6. Contracts between modules

### C1 · Timed-out gatekeeper calls (WP-01)

```python
# pipeline_parts.py
GATE_TIMEOUT_NOTE = ("; the gatekeeper's Bash call timed out (exit 124) at {labels} and was not retried, since the "
                     "command may have run: check `agentic.py status` before resuming")
def gate_timeout_note(labels)     # "" when labels is empty, else GATE_TIMEOUT_NOTE with ", ".join(labels)
```
- `seq_retry` / `seqRetry`: when the last step's `exit_code` is 124, append `label` to `run["gate_timeouts"]`, log `"{label}: the gatekeeper timed out (exit 124), not retried"`, and return the result unchanged.
- `stop` in both engines: `detail + gate_timeout_note(run["gate_timeouts"])`. The JS mirror is `gateTimeoutNote(labels)` with the same text.
- `prepare` in both engines: the hook step's `HOOKS_DEAD` stop applies only when its `exit_code` is not 124; a step with exit 124 at index 0 (the whole prepare call timed out) stops `prepare` with `LOST` (plus the note). The invalid-manifest detail only when the `pipeline-plan` step's `exit_code` is 1.
- `test_pipeline.summarize` and `test_workflow.mjs`'s `--dump` summary gain `gate_timeouts` (as the result has it).
- Native `seq`, multi-command: when the gatekeeper answered `exit_code` 124 and its output holds no readable `steps`, return `{ steps: [{ cmd: 'seq ' + cmds.join(' + '), exit_code: 124, output: String(g.output || '') }] }`.

### C2 · Last call per agent (WP-02, `guardrail.py`)

`record_hook_seen`: for a flow agent's call (`is_flow_agent(data)`), the key is `data["agent_id"]` if it is a non-empty string, else `os.environ["AGENTIC_WP"]` if set. It writes `new["agents"][key] = {"ts": now, "tool": tool name, "command": command[:HOOK_SEEN_COMMAND_CHARS]}` and drops entries whose `ts` is older than `AGENT_SEEN_KEEP_S`. Other calls keep `agents` as it was.

### C3 · Quiet agents (WP-02, `idle.py`)

```python
IDLE_AFTER_S = 900
def quiet_agents(state_dir, now) -> list   # items as in section 5, oldest first
def describe(item) -> str
```
- Candidates: every `{agent_id: zone}` in `state_dir/claims.json`, and every ledger entry (`state_dir/ledger.json`) with `state` `running` (key = the entry's id, as the fallback's `AGENTIC_WP`; its `agent` is that same key, so `(agent …)` is left out).
- A candidate is quiet when `hook-seen.json`'s `agents[key]` exists and `now - ts >= IDLE_AFTER_S`.
- Malformed or missing files give `[]`. It imports only the standard library and `compat`, like `waiting.py`.
- `describe`: `"WP-01 (agent a1b2): no tool call for 1 h 02 min; last: Bash `pytest -q`; a long command, or a hung agent (a suspended computer stops agents)"`. The duration is `{m} min` under an hour, else `{h} h {mm} min`. The `last:` part names the tool alone when there is no command. `(agent …)` is left out when the key equals the zone.
- `core.ledger_render`: after `## Waiting for you`, a `## Quiet agents` section with one `- {describe(item)}` line per item, shown only when there are items. It loads `sibling("idle")` inside the same `try` pattern as `waiting`.

### C4 · Who frees a claim (WP-02, `guardrail.py` texts)

- The hook refusal text becomes `"freeing a claim is for the main thread (a person, or /implement when it resumes a run): report BLOCKER and name the claim; agents never run agentic.py release."`
- The claim conflict text becomes `"{wanted} was already claimed by another agent in this stage. If that agent was stopped (a resumed run), /implement frees it when it resumes, or a person runs `python3 .claude/bin/agentic.py release {wanted}`: report BLOCKER and say so."`

### C5 · Resuming frees the claims (WP-03)

- `launch.release_on_resume(start_wave)`: when `start_wave` is not `None`, it calls `sibling("guardrail").release_claims([])`. `run_pipeline` calls it right after `start_wave` is settled (`.claude/bin/launch.py:615`), before `pipeline_module()`. It prints `Released {id} (agent {a}).` for each pair and notes the ledger with `ledger_update(id, note="claim released on resume")`.
- `implement.md`, section 2: when a wave was given (a resumed run), first ask the user to confirm in `/workflows` that no `agentic-implement` run is still running (the main thread cannot see it). Then run `python3 .claude/bin/agentic.py release` (every claim of the stopped run), then launch. The resume note of section 3 (line 52) says the same.

### C6 · The commands in a package's brief (WP-04)

`brief.commands_block(manifest) -> str`. It returns `""` when the manifest has neither `verify` nor `allow_bash`. Otherwise:

```
\n### Commands you may run\n\nRun your checks with these commands, `python3 .claude/bin/agentic.py acceptance` and your package's
validation commands; do not invent another form of them. A command outside them, such as inline
`powershell -Command`, can be refused (auto mode judges it); list a check you could not run in `not_checked`.\n\n
```json\n{"verify": {...}, "allow_bash": [...]}\n```\n
```
The JSON is `json.dumps({"verify": manifest.get("verify", {}), "allow_bash": manifest.get("allow_bash", [])}, indent=2)`: a missing key is written empty, never `null`.

`slice_architecture` appends it after the package's JSON tail, for WP ids only, not `AT`. A plan that cannot be sliced (it returns the whole text) gets no block. `implementer.md` step 6 gains: `Run your checks with the commands your brief lists under "Commands you may run", `agentic.py acceptance` and your package's validation commands; do not invent another form of them.`

## 7. Conventions

- Mirror the surrounding code: plain functions with a docstring that states the rule. JS mirrors name their Python twin in a comment.
- CI runs Python 3.9, so no `X | None`. Functions stay within 60 lines and lines within 120 characters.
- An observer that cannot read its files shows nothing and never fails `status`.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · A gatekeeper call that timed out is not retried and the stop names it (#150)
  - Scenario: Annex B's scenario.
  - Action: both engines run it.
  - Expected: both engines stop at `wave 0` with `result` `REVIEW`; the detail starts with `the acceptance stage could not be opened` and contains `timed out (exit 124) at open-stage acceptance and was not retried`; `gate_timeouts` is `["open-stage acceptance"]`; `open-stage acceptance` is called once; `environment_retries` is `[]`.
  - Must not: stop retrying a reply that was lost or garbled (the existing `garble` test still retries once); add a note when nothing timed out.
  - Check: `test_cycle_c.py`, `test_ac_001_*`, running the scenario in both engines as `.claude/bin/test_acceptance_v222.py:79-102` does, and `node .claude/bin/test_workflow.mjs` (skipped without Node); fails on `main`
  - WP: WP-01

- AC-002 · status lists the quiet agents of a run (#150)
  - Scenario: a temporary repo (`test_agentic.Repo`); a hook call as agent `a1` (`agent_type` `qa`) runs `python3 .claude/bin/agentic.py claim QA`, then `hook-seen.json`'s `agents.a1.ts` is set to 20 minutes ago.
  - Action: `agentic.py status`.
  - Expected: a `## Quiet agents` section with a line naming `QA`, `a1`, `20 min` and `claim QA`.
  - Must not: list an agent whose last call is 5 minutes old, or an agent with no claim; fail when `hook-seen.json` is missing or malformed.
  - Check: `test_cycle_c.py`, `test_ac_002_*`
  - WP: WP-02

- AC-003 · Resuming frees the stopped agents' claims (#161)
  - Scenario: a temporary repo with claims `{"i1": "WP-01", "q1": "QA"}`.
  - Action: the hook refusal for an agent running `agentic.py release`; `implement.md`'s text; `python3 -c "import launch; launch.release_on_resume(2)"` and `launch.release_on_resume(None)` run as subprocesses in the temporary repo, with `.claude/bin` on `PYTHONPATH` and `CLAUDE_PROJECT_DIR` set to it (so `core.ROOT` is the temporary repo).
  - Expected: the refusal names `/implement when it resumes`; `implement.md`'s section 2 tells it to run `python3 .claude/bin/agentic.py release` before a resumed launch; after `release_on_resume(2)`, `claims.json` is `{}` and the output has `Released WP-01 (agent i1).`.
  - Must not: let an agent run release; free claims with `release_on_resume(None)` (a fresh run).
  - Check: `test_cycle_c.py`, `test_ac_003_*`
  - WP: WP-03

- AC-004 · A package's brief lists the commands it may run (#118)
  - Scenario: a temporary repo whose manifest has `verify` `{"tests": "python3 -m pytest -q"}` and `allow_bash` `["Bash(python3 -m pytest:*)"]`, and a plan that can be sliced.
  - Action: `agentic.py briefs`.
  - Expected: `.claude/state/briefs/WP-01.md` contains `### Commands you may run` and both commands, before the rules; `AT.md` does not; `implementer.md` names `Commands you may run`.
  - Must not: add the block when the manifest has neither `verify` nor `allow_bash`.
  - Check: `test_cycle_c.py`, `test_ac_004_*`
  - WP: WP-04

- AC-005 · Docs and release 2.24.5
  - Scenario: the repository after the change.
  - Action: read the release files and docs; run `agentic.py quality`.
  - Expected: plugin version at least 2.24.5; the key after `"2.24.5"` in `upgrade.NOTES` is `"2.24.4"` and names 150, 161 and 118; `docs/how-it-works.md` names `gate_timeouts`, `Quiet agents` and `auto mode`; `docs/how-to/README.md` names `Quiet agents` and a keep-awake command (`caffeinate`), and has at most 260 lines; neither names `2.24.5`; `quality` exits 0.
  - Must not: leave `test_acceptance_v222.py`'s exact pin on the old version.
  - Check: `test_cycle_c.py`, `test_ac_005_*` (the flow's own repo only)
  - WP: WP-05

### Work packages

#### WP-01 · Timed-out gatekeeper calls

- Wave: 1.
- Files: `.claude/bin/pipeline_parts.py`, `.claude/bin/pipeline.py`, `.claude/workflows/agentic-implement.js`, `.claude/bin/conformance.json`, `.claude/bin/test_workflow.mjs`, `.claude/bin/test_pipeline.py`.
- Implements C1.
- ACs: AC-001.
- Patterns to mirror: `.claude/bin/pipeline.py:98-110`; `.claude/workflows/agentic-implement.js:117-138`; `.claude/bin/test_workflow.mjs:390-393`.
- Gotchas:
  - `agentic-implement.js` is at its 64 allowed lines over 120 characters: every new JS line, the note text and the 124 step included, stays within 120.
  - `pipeline.py` has 789 lines against 800, so about 10 lines for every change there: the note and any helper live in `pipeline_parts.py` and are re-exported in pipeline.py's list.
  - `gate_timeouts` goes in both engines' initial run.
  - The harness option `gateTimeoutOn: '<text>'` returns `{ exit_code: 124, output: 'Command timed out' }` for a gatekeeper command containing that text. Add a node test `a gatekeeper timeout is not retried` with `gateTimeoutOn: 'pipeline-plan'`: one gatekeeper call for prepare, `failed_stage` `prepare`, a detail starting with `LOST`'s text and containing `timed out (exit 124) at prepare`.
  - conformance.json is written with `json.dumps(indent=2, ensure_ascii=False)` plus a newline.
- Validation: `node .claude/bin/test_workflow.mjs`; `python3 -m unittest discover -s .claude/bin -p test_pipeline.py`; `python3 -m unittest discover -s .claude/bin -p test_cycle_c.py -k ac_001`.

#### WP-02 · Quiet agents and who frees a claim

- Wave: 1.
- Files: `.claude/bin/idle.py`, `.claude/bin/test_idle.py`, `.claude/bin/guardrail.py`, `.claude/bin/core.py`, `.claude/bin/installer.py`, `.claude/bin/test_release_claims.py`.
- Implements C2, C3, C4.
- ACs: AC-002.
- Patterns to mirror: `.claude/bin/waiting.py:1-30`; `.claude/bin/guardrail.py:493-512`; `.claude/bin/core.py:452-470`; `.claude/bin/guardrail.py:215-222` (the hook already loads the manifest per call: the `agents` write adds no second load).
- Gotchas:
  - The hook runs on every tool call: keep the heartbeat write a dict update, with no new file reads.
  - Change `test_release_claims.py:21` to `"freeing a claim is for the main thread"`.
  - `guardrail.py` has 765 lines (limit 800).
- Validation: `python3 -m unittest discover -s .claude/bin -p test_idle.py`; `python3 -m unittest discover -s .claude/bin -p test_release_claims.py`; `python3 -m unittest discover -s .claude/bin -p test_agentic.py`; `python3 -m unittest discover -s .claude/bin -p test_cycle_c.py -k ac_002`.

#### WP-03 · Resuming frees the claims

- Wave: 1.
- Files: `.claude/bin/launch.py`, `.claude/commands/implement.md`.
- Implements C5. Consumes `guardrail.release_claims` (existing) by implementation.
- ACs: AC-003.
- Patterns to mirror: `.claude/bin/agentic.py:188-199`; `.claude/bin/launch.py:604-617`.
- Gotchas: release only when `start_wave` is not `None`. A fresh run's claims are emptied by its own stages.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_launcher.py`; `python3 -m unittest discover -s .claude/bin -p test_cycle_c.py -k ac_003`.

#### WP-04 · The commands in a package's brief

- Wave: 1.
- Files: `.claude/bin/brief.py`, `.claude/agents/implementer.md`, `.claude/bin/test_brief_commands.py`.
- Implements C6.
- ACs: AC-004.
- Patterns to mirror: `.claude/bin/brief.py:84-107`.
- Gotchas: `test_brief.py:169` pins the WP's JSON block with `assertIn`, so keep that block as it is and add the commands after it; `test_definitions.py` checks agent definitions, so run it.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_brief_commands.py`; `python3 -m unittest discover -s .claude/bin -p test_brief.py`; `python3 -m unittest discover -s .claude/bin -p test_definitions.py`; `python3 -m unittest discover -s .claude/bin -p test_cycle_c.py -k ac_004`.

#### WP-05 · Docs and release 2.24.5

- Wave: 2.
- Files: `docs/how-it-works.md`, `docs/how-to/README.md`, `.claude-plugin/plugin.json`, `.claude/bin/upgrade.py`, `.claude/flow-budget.json`, `.claude/bin/test_acceptance_v222.py`.
- ACs: AC-005.
- Patterns to mirror: `.claude/bin/upgrade.py:156-163`.
- Text:
  - README, "Is it stuck?" bullet (same line): the `Quiet agents` section of `status`. Keep the computer awake for a long run: macOS `caffeinate -i`, Linux `systemd-inhibit`, Windows `powercfg /change standby-timeout-ac 0`.
  - how-it-works: `idle.py` in the module tree (`docs/how-it-works.md:364`); `gate_timeouts` and why there is no retry; the quiet-agents check; resuming frees claims (rewrite the sentence at `docs/how-it-works.md:159`, which says the flow never frees a claim by itself).
  - how-it-works, auto mode, from Claude Code's permission-modes page: allow rules resolve before the classifier, except protected paths and critical removals. Broad rules such as `Bash(python*)` are dropped in auto mode, while narrow ones stay. Inline `powershell -Command` is allowed only as the exact command, so the brief lists the commands.
- Gotchas:
  - README stays at 260 lines or fewer and names no version or count (`acceptance/test_docs.py:155-160`).
  - `NOTES["2.24.5"]` goes directly above `"2.24.4"`.
  - Acceptance files write old versions split (`"2.24." + "4"`).
  - The budget is measured last, and `flow-history.json` after it. `test_lean.py` is red from wave 1 until this package raises the budget.
- Validation: `python3 -m unittest discover -s .claude/bin -p "test_*.py"`; `python3 -m unittest discover -s acceptance`; `python3 -m unittest discover -s qa`; `python3 -m unittest discover -s bench -p "test_*.py"`; `node .claude/bin/test_workflow.mjs`; `python3 .claude/bin/agentic.py quality`.

```json wp-manifest
{
  "maintainer": true,
  "stack": ["python", "typescript"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(node .claude/bin/test_workflow.mjs)", "Bash(python3 .claude/bin/agentic.py quality)"],
  "acceptance": {"files": [".claude/bin/test_cycle_c.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_c.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": ["docs/assets/"], "codemap": null},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [], "files": [".claude/bin/pipeline_parts.py", ".claude/bin/pipeline.py", ".claude/workflows/agentic-implement.js", ".claude/bin/conformance.json", ".claude/bin/test_workflow.mjs", ".claude/bin/test_pipeline.py"],
     "acs": ["AC-001"], "mirror": [".claude/bin/pipeline.py:98-110", ".claude/workflows/agentic-implement.js:117-138", ".claude/bin/test_workflow.mjs:390-393"]},
    {"id": "WP-02", "wave": 1, "depends_on": [], "files": [".claude/bin/idle.py", ".claude/bin/test_idle.py", ".claude/bin/guardrail.py", ".claude/bin/core.py", ".claude/bin/installer.py", ".claude/bin/test_release_claims.py"],
     "acs": ["AC-002"], "mirror": [".claude/bin/waiting.py:1-30", ".claude/bin/guardrail.py:493-512", ".claude/bin/core.py:452-470", ".claude/bin/guardrail.py:215-222"]},
    {"id": "WP-03", "wave": 1, "depends_on": [], "files": [".claude/bin/launch.py", ".claude/commands/implement.md"],
     "acs": ["AC-003"], "mirror": [".claude/bin/agentic.py:188-199", ".claude/bin/launch.py:604-617"]},
    {"id": "WP-04", "wave": 1, "depends_on": [], "files": [".claude/bin/brief.py", ".claude/agents/implementer.md", ".claude/bin/test_brief_commands.py"],
     "acs": ["AC-004"], "mirror": [".claude/bin/brief.py:84-107"]},
    {"id": "WP-05", "wave": 2, "depends_on": ["WP-01", "WP-02", "WP-03", "WP-04"], "files": ["docs/how-it-works.md", "docs/how-to/README.md", ".claude-plugin/plugin.json", ".claude/bin/upgrade.py", ".claude/flow-budget.json", ".claude/bin/test_acceptance_v222.py"],
     "acs": ["AC-005"], "mirror": [".claude/bin/upgrade.py:156-163"]}
  ]
}
```

## 9. Test strategy

- Unit: `test_idle.py` (WP-02), `test_brief_commands.py` (WP-04), the node test (WP-01).
- Acceptance: `test_cycle_c.py`, written first. AC-001 fails on `main`.
- Executed by hand (`"maintainer": true`). The new tests also run with `.claude/rules` moved away, as in a CI clone.

## 10. Decisions

| Decision | Discarded | Why |
|---|---|---|
| A gatekeeper exit 124 is not retried and stops with its reason (user's choice) | Retrying it as an environment error | The command may have run (an `open-stage` or `close-stage` changes state); repeating it can corrupt the stage record |
| `status` shows agents quiet for 15 minutes (user's choice) | A watchdog that restarts them; a configurable threshold | The flow cannot tell a long test from a hang; a person decides with the last command in view |
| Resuming frees every claim, in both engines (user's choice) | Only the native engine | The same failure exists in both. Agents still cannot run release. This widens design 0040's "a person's decision" to `/implement` when it resumes |
| The brief carries the exact commands; `sync-permissions` is unchanged | New permission forms for auto mode | Claude Code's permission-modes page: matching allow rules resolve before the classifier, narrow rules stay in auto mode, and broad ones (`Bash(python*)`) are dropped. The field failure was an invented inline `-Command`, not a missing rule |
| Keep-awake is documented, not done by the flow | Starting `caffeinate`/`powercfg` from `/implement` | Platform-specific and outside the repo; the person decides |
| Version 2.24.5 | 2.25.0 | Fixes |

## 11. Risks and open questions

- The suspend case of issue 150 has not been reproduced. What a hung Workflow subagent returns after a resume is not known. This design names the timeout and shows the quiet agents, but it does not fix the hang itself.
- Whether the auto-mode classifier blocks an ordinary command that an allow rule matches: the docs imply it does not, but do not say so directly. Not measured.
- A quiet agent may be running a long command, and the line says so.
- `agentic-implement.js` has 1100 lines against an allowance of 1103. The person executing the plan raises its stored `lines` in `.claude/quality-baseline.json` from 1073 to 1100 before wave 1 (an allowance of 1130), and says so in the PR.
- Rollback: install 2.24.4.

## Annex B · Conformance scenario

`a gatekeeper timeout at a stage open is not retried`: the first `open-stage acceptance` call answers exit 124 with output `Command timed out` (`gate_fail` with prefix `open-stage acceptance`, `exit_code` 124, `output` `Command timed out`, `times` 1). Both engines stop at `wave 0` with today's detail (`.claude/bin/pipeline.py:260-262`), followed by the gate-timeout note.

# Architecture: a person can free a stopped agent's claim, and tests stop what they start (issues 161, 162; agentic-flow 2.24.2)
Type: fix · Size: small

## 1. Goal

Two problems from the xmm-test-tool field runs (agentic-flow 2.23.0, Windows 11, PowerShell 5.1). **#161:** a workflow run was stopped while QA held its claim; on resume the call that opens the stage, the only place that empties `.claude/state/claims.json`, was served from the workflow's cache, so the new QA agent's `claim QA` was refused ("QA was already claimed by another agent in this stage") and the run ended `REVIEW` without QA, twice. The flow cannot tell whether a claim's holder is still alive, so it cannot free the claim by itself; a person can. A new `agentic.py release [ID]` frees a claim, only from the main thread or a terminal, never from an agent, and the refusal and `/implement` name it. **#162:** a QA test started a background server and never stopped it; QA piped the run into `tail`, the server inherited the pipe, and the Bash call never returned, five times. The common test rules, QA and the test-author now say: a process a test starts is stopped in that test or its clean-up, and a command that may leave one is not piped without a timeout.

## 2. Scope

### Included

- `agentic.py release [ID]` and `guardrail.release_claims(ids)`.
- The hook refuses `agentic.py release` from any agent (with an `agent_id`, or a fallback agent's `AGENTIC_WP`).
- The `claim` refusal names `release` for a stopped holder.
- `/implement`: what to do when a resumed run's agent cannot claim.
- The common rules (`## Tests`, `## Commands`), `qa.md` and `test-author.md`: background processes and pipes.
- Release 2.24.2.

### Excluded (non-goals)

- Freeing a claim automatically (a holder silent for a while may be running a long test; two agents would then share a zone).
- Re-opening the stage on resume (the workflow's cache is not the flow's to control).
- Issues 157, 158 and 159: fixed in 2.24.1 (`main` `6a82c56`).

## 3. Stack

Python 3.9+ (standard library only). No new dependency.

- Unit and acceptance: `python3 -m unittest discover -s .claude/bin -p "test_*.py"`
- The workflow: `node .claude/bin/test_workflow.mjs`
- Quality limits: `python3 .claude/bin/agentic.py quality`

## 4. Repository structure

```
.claude/bin/guardrail.py             WP-01  release_claims; RELEASE_RE refused in universal_checks; the claim message
.claude/bin/agentic.py               WP-01  cmd_release, COMMANDS, the Subcommands docstring
.claude/bin/test_definitions.py      WP-01  the pinned number of commands (line 510): 40
.claude/rules-library/common.md      WP-02  ## Tests and ## Commands
.claude/agents/qa.md                 WP-02  Execution and Clean-up
.claude/agents/test-author.md        WP-02  rule 5
.claude/commands/implement.md        WP-02  the resume procedure
docs/how-it-works.md                 WP-03
docs/how-to/README.md                WP-03  release beside stop
.claude-plugin/plugin.json           WP-03  2.24.2
.claude/bin/upgrade.py               WP-03  NOTES["2.24.2"]
.claude/flow-budget.json             WP-03
.claude/bin/test_acceptance_v222.py  WP-03  its version pin (line 229)
.claude/bin/test_release_claims.py   AT     the acceptance tests of this design
.claude/flow-history.json            by hand, last commit
```

`.claude/rules/agentic/common.md` is the git-ignored copy `rules-sync` writes from the library; it is not owned and is refreshed with `agentic.py rules-sync`.

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| `claim(agent_id, wanted, agent_type)` refuses an id another agent holds, through `with_claims(update)`, and blocks with the conflict message | `.claude/bin/guardrail.py:155-185` | `release_claims` uses `with_claims` the same way; the message gains one sentence | read |
| `with_claims(fn)` is `locked_json(CLAIMS, fn)`: `fn(claims)` returns the new dict or None | `.claude/bin/core.py:389-390` | | read |
| `CLAIM_RE` matches the claim command in any spelling (`python3`, `sh`, a path) | `.claude/bin/guardrail.py:27` | `RELEASE_RE` mirrors it for `release` | read |
| `universal_checks` runs for every Bash call; `agent_id or owner_id` marks an agent | `.claude/bin/guardrail.py:265-274` | The release refusal goes there, so an agent that has not claimed (the stuck one) is refused too | read |
| `cmd_claim`, `cmd_mark`: a command validates its arguments with `die("Uso: ...")` and checks ids with `entities(require_valid())` | `.claude/bin/agentic.py:149-180` | `cmd_release` mirrors them | read |
| The `Subcommands:` docstring lists every command; a test pins the list and the count (39) | `.claude/bin/agentic.py:55-59`, `.claude/bin/test_definitions.py:506-510` | `release` is added to both; the count becomes 40 | read |
| A test checks that the installed `.claude/rules/agentic/common.md`, when present, equals the library's | `.claude/bin/test_short_outputs.py:225-232` | After editing the library, run `agentic.py rules-sync` at once | read |
| A test checks that every `agentic.py` command a document cites exists | `.claude/bin/test_definitions.py:524-532` | `implement.md` citing `release` is red until WP-01 adds the command | read |
| A test checks the claim refusal contains `was already claimed` | `.claude/bin/test_guardrail.py:330-338` | The sentence stays; one is appended | read |
| The common rules' `## Tests` and `## Commands`; a test pins the Commands line with `-q`, `tail -n 80` and `.claude/state/outputs/` | `.claude/rules-library/common.md:39-58`, `.claude/bin/test_short_outputs.py:225-235` | That line stays; a new one follows it | read |
| QA's process steps 5 (Execution) and 7 (Clean-up) | `.claude/agents/qa.md:37-39` | The rule goes in step 7 and step 5 | read |
| The test-author's rule 5 | `.claude/agents/test-author.md:23` | The rule follows it as a new rule | read |
| `/implement` presents the run's status first | `.claude/commands/implement.md:49-53` | The resume procedure goes after the Status bullet | read |

What must not change: `claim`'s behaviour and its existing sentence; the hook's other refusals; the `## Commands` line a test pins.

## 5. Data model

No new data. `claims.json` stays `{agent_id: zone}`; `release` removes entries.

## 6. Contracts between modules

### C1 · `guardrail.release_claims(ids)` → list of (agent_id, zone) (WP-01)

Removes from `claims.json` every entry whose zone is in `ids`, or every entry when `ids` is empty, under the claims lock; returns the removed pairs in the order the file held them. `with_claims` returns the data from before the change and creates a missing file: the removed pairs are collected inside `fn`, and `fn` returns `None` when nothing matches, so the file is not rewritten. Never raises for a missing or empty file (returns `[]`).

### C2 · `agentic.py release [ID...]` (WP-01)

- It always calls `require_valid()` (an invalid or missing manifest stops it, as every command that reads ids). Each `ID` must be a manifest entity (`entities(require_valid())`, which holds the packages, `AT`, `QA`, `REVIEW`, `DOCS`); otherwise `die(f"{ID} does not exist in the manifest.")`.
- Its `Subcommands:` docstring line, after `stop`: `  release [ID...]     Frees the claims of those ids (all, without one): only for an agent that was stopped.`
- Prints one line per freed claim, `Released <zone> (agent <agent_id>).`, or `Nothing to release.`; exits 0.
- Adds a ledger note to each freed zone: `note="claim released by hand"`, state unchanged (`ledger_update(zone, note=...)`).

### C3 · The hook (WP-01)

- `RELEASE_RE = re.compile(r"(?:^|[\s;&|(])(?:(?:python3?|sh)\s+)?[\w./\\-]*agentic(?:\.py)?\s+release(?![\w-])")` (a `\` in the class: Windows paths).
- It is matched against the command with each quoted string replaced: a quoted string whose content is only a path to the script (`fullmatch` of `[\w./\\-]*agentic(?:\.py)?`) becomes that content without its quotes; any other quoted string becomes `''` (through `QUOTED_RE`, `.claude/bin/guardrail.py`). So `python3 ".claude/bin/agentic.py" release QA` is matched, while `release-notes` and `grep -rn "agentic.py release" .` are not.
- In `universal_checks`, a Bash command matching it from an agent (`agent_id or owner_id`) is blocked with `"freeing a claim is a person's decision: report BLOCKER and name the claim; only the main thread or a terminal runs agentic.py release."`
- `claim`'s conflict message becomes `"{wanted} was already claimed by another agent in this stage. If that agent was stopped (a resumed run), the person running the flow frees it with `python3 .claude/bin/agentic.py release {wanted}`: report BLOCKER and say so."`

## 7. Conventions

- Mirror `agentic.py`'s command handlers and `guardrail.py`'s refusals: one-line docstrings that state the rule, `die`/`block` with a message the reader can act on.
- CI runs Python 3.9: no `X | None` in annotations. Functions within 60 lines, lines within 120 characters.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · A person frees a stopped agent's claim, and the new agent can claim (#161)
  - Scenario: a temporary repo (`test_agentic.Repo`); agent `q1` (type `qa`) claims `QA` through the hook.
  - Action: agent `q2` (type `qa`) claims `QA`; `agentic.py release QA` from the main thread; `q2` claims `QA` again.
  - Expected: the first `q2` claim exits 2 with `was already claimed` and `agentic.py release QA`; `release` prints `Released QA (agent q1).` and exits 0; the second `q2` claim exits 0 and `claims.json` maps `q2` to `QA` and holds no `q1`.
  - Must not: free another zone's claim (an implementer's `WP-01` claim made before stays).
  - Check: `test_release_claims.py`, `test_ac_001_*`; fails on `main` (no `release` command)
  - WP: WP-01

- AC-002 · `release` without an id frees every claim, and refuses an unknown id
  - Scenario: claims for `WP-01`, `WP-02` and `QA`.
  - Action: `agentic.py release`; then `agentic.py release`; then `agentic.py release WP-99`.
  - Expected: the first prints three `Released` lines and leaves `claims.json` empty; the second prints `Nothing to release.` and exits 0; the third exits 1 with `WP-99 does not exist in the manifest.`
  - Must not: fail on a missing `claims.json` (the call may create an empty one).
  - Check: `test_release_claims.py`, `test_ac_002_*`
  - WP: WP-01

- AC-003 · No agent can run `release`
  - Scenario: a temporary repo.
  - Action: Bash calls through `agentic.py hook`: `python3 .claude/bin/agentic.py release QA` with an `agent_id` and no claim; the same with `AGENTIC_WP=WP-01`; `cd x && agentic.py release` with an `agent_id`; `python3 ".claude/bin/agentic.py" release QA` and `python3 .claude\bin\agentic.py release` with an `agent_id`; `python3 .claude/bin/agentic.py release QA` with no `agent_id` and no `AGENTIC_WP`.
  - Expected: the first five exit 2 with `freeing a claim is a person's decision`; the last exits 0.
  - Must not: refuse `agentic.py claim QA`, `agentic.py status`, `agentic.py release-notes`, `echo release` or `grep -rn "agentic.py release" .` from an agent.
  - Check: `test_release_claims.py`, `test_ac_003_*`
  - WP: WP-01

- AC-004 · The agents are told to stop what their tests start (#162)
  - Scenario: the rule and agent files.
  - Action: read them.
  - Expected: `.claude/rules-library/common.md`'s `## Tests` has a line containing `background` and `cleanup`; its `## Commands` keeps the pinned line and has a line containing `background` and `timeout`; `qa.md` and `test-author.md` each have a line containing `background` and `stop`; `.claude/commands/implement.md` has a line containing `agentic.py release`.
  - Must not: drop `## Before saying DONE`, or the Commands line `test_short_outputs.py` pins.
  - Check: `test_release_claims.py`, `test_ac_004_*` (the `implement.md` part in the flow's own repo only)
  - WP: WP-02

- AC-005 · Release 2.24.2
  - Scenario: the repository after the change.
  - Action: read the release files; run `agentic.py quality`.
  - Expected: plugin version at least 2.24.2; the key after `"2.24.2"` in `upgrade.NOTES` is `"2.24.1"`, and its text names `agentic.py release` and issues 161 and 162; `docs/how-it-works.md` names `agentic.py release` and not `2.24.2`; `quality` exits 0.
  - Must not: leave `test_acceptance_v222.py`'s exact pin on the old version.
  - Check: `test_release_claims.py`, `test_ac_005_*` (the flow's own repo only)
  - WP: WP-03

### Work packages

#### WP-01 · `release` and its guard

- Wave: 1.
- Files: `.claude/bin/guardrail.py`, `.claude/bin/agentic.py`, `.claude/bin/test_definitions.py`.
- Implements C1 to C3.
- ACs: AC-001, AC-002, AC-003.
- Patterns to mirror: `.claude/bin/guardrail.py:155-185` (`claim`); `.claude/bin/agentic.py:149-180` (`cmd_claim`, `cmd_mark`); `.claude/bin/guardrail.py:265-274` (`universal_checks`).
- Gotchas: the stuck agent has an `agent_id` but no owner (its claim failed), so the refusal must use `agent_id or owner_id`, not the zone rules; `release` is not a `seq` step; `agentic.py`'s `Subcommands:` docstring must list it or `test_definitions` fails.
- Imports: `from core import with_claims, ledger_update` (already imported where needed); `release_claims` is imported by `agentic.py` from `guardrail`.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_release_claims.py -k ac_001 -k ac_002 -k ac_003`; `python3 -m unittest discover -s .claude/bin -p test_guardrail.py`; `python3 -m unittest discover -s .claude/bin -p test_definitions.py`.

#### WP-02 · The rules and the agents

- Wave: 1.
- Files: `.claude/rules-library/common.md`, `.claude/agents/qa.md`, `.claude/agents/test-author.md`, `.claude/commands/implement.md`.
- Consumes C2 by signature (the command and what it prints).
- ACs: AC-004.
- Patterns to mirror: `.claude/rules-library/common.md:39-58`; `.claude/agents/qa.md:37-39`; `.claude/commands/implement.md:49-53`.
- Text to convey: in `## Tests`, a process a test starts (a server, a watcher, a child of the test) is stopped in that test or its cleanup block, and the test waits for it to end. In `## Commands`, after the pinned line: a command that may leave a background process is not piped (`| tail`, `| grep`), because the process keeps the pipe open and the call never returns; write its output to a file and read the end, or give it an explicit timeout. In `qa.md` step 5 and step 7, and as a new test-author rule after rule 5: stop every background process a test starts. In `/implement`, after the Status bullet: when a resumed run's agent reports that its zone `was already claimed`, the agent that held it was stopped; run `python3 .claude/bin/agentic.py release <ID>` from the main thread and resume the run.
- Gotchas: run `python3 .claude/bin/agentic.py rules-sync` right after editing the library file, or `test_short_outputs.py` finds the installed copy out of date.
- Validation: `python3 .claude/bin/agentic.py rules-sync`; `python3 -m unittest discover -s .claude/bin -p test_release_claims.py -k ac_004`; `python3 -m unittest discover -s .claude/bin -p test_short_outputs.py`.

#### WP-03 · Documentation and release 2.24.2

- Wave: 2.
- Files: `docs/how-it-works.md`, `docs/how-to/README.md`, `.claude-plugin/plugin.json`, `.claude/bin/upgrade.py`, `.claude/flow-budget.json`, `.claude/bin/test_acceptance_v222.py`.
- ACs: AC-005.
- Text: `docs/how-to/README.md` names `agentic.py release` beside `stop` in its command list (lines 185-190), within its 260 lines; `how-it-works.md` says when a person runs it. `test_acceptance_v222.py:229` becomes `"2.24.2"`; the acceptance file writes the old version as `"2.24." + "1"` (as `.claude/bin/test_fix_cycle4.py:212-214` does).
- Patterns to mirror: `.claude/bin/upgrade.py:156-163`.
- Gotchas: the note goes directly above `"2.24.1"`; the budget is measured last and its `why` names 2.24.2, design 0040, `release` and the rules text; `flow-history.json` is regenerated last.
- Validation: `python3 -m unittest discover -s .claude/bin -p "test_*.py"`, all green; `python3 -m unittest discover -s acceptance`; `python3 -m unittest discover -s qa`; `node .claude/bin/test_workflow.mjs`; `python3 .claude/bin/agentic.py quality`.

```json wp-manifest
{
  "maintainer": true,
  "stack": ["python", "typescript"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(node .claude/bin/test_workflow.mjs)", "Bash(python3 .claude/bin/agentic.py quality)"],
  "acceptance": {"files": [".claude/bin/test_release_claims.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_release_claims.py"},
  "verify": {"build": "python3 -m unittest discover -s bench -p \"test_*.py\"", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s bench/acceptance", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": ["docs/assets/"], "codemap": null},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [], "files": [".claude/bin/guardrail.py", ".claude/bin/agentic.py", ".claude/bin/test_definitions.py"],
     "acs": ["AC-001", "AC-002", "AC-003"], "mirror": [".claude/bin/guardrail.py:155-185", ".claude/bin/agentic.py:149-180", ".claude/bin/guardrail.py:265-274"]},
    {"id": "WP-02", "wave": 1, "depends_on": [], "files": [".claude/rules-library/common.md", ".claude/agents/qa.md", ".claude/agents/test-author.md", ".claude/commands/implement.md"],
     "acs": ["AC-004"], "mirror": [".claude/rules-library/common.md:39-58", ".claude/agents/qa.md:37-39", ".claude/commands/implement.md:49-53"]},
    {"id": "WP-03", "wave": 2, "depends_on": ["WP-01", "WP-02"], "files": ["docs/how-it-works.md", "docs/how-to/README.md", ".claude-plugin/plugin.json", ".claude/bin/upgrade.py", ".claude/flow-budget.json", ".claude/bin/test_acceptance_v222.py"],
     "acs": ["AC-005"], "mirror": [".claude/bin/upgrade.py:156-163"]}
  ]
}
```

## 9. Test strategy

- Acceptance: `test_release_claims.py`, written first; AC-001 fails on `main`.
- WP-01's own cases sit in the acceptance file's scenarios and in `test_guardrail.py`'s existing claim test, which keeps passing.
- Expected red until their owners land: `test_definitions`' cited-commands check while `implement.md` names `release` before WP-01; `test_lean`'s budget until WP-03.
- Executed by hand (`"maintainer": true`).

## 10. Decisions

| Decision | Discarded | Why |
|---|---|---|
| A person frees the claim with `agentic.py release` (user's choice) | `claim` taking over a silent holder's claim; re-opening the stage on resume | The flow cannot tell a stopped agent from one in a long test; the cache is not the flow's |
| `release` without an id frees every claim (recommended default; the question was not answered) | An id always required | A wave of implementers stopped at once needs one call |
| The refusal for agents uses `agent_id or owner_id` | The zone rules (`bash_rules`) | The stuck agent has no zone: its claim was refused |
| #161 and #162 in one design and one release (user: "all at once") | Two cycles | Small, disjoint files |
| #157, #158, #159 left out | Re-doing them | Already fixed in 2.24.1 |

## 11. Risks and open questions

- `release` frees a claim a live agent still holds if a person runs it at the wrong time; the agent then writes under a zone another agent may also claim. The refusal text and `/implement` tie it to a stopped run.
- The rules for #162 only instruct; a test that leaves a process behind is still possible. Detecting a hung agent is #150.
- Rollback: install 2.24.1.

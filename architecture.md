# Architecture: a relaunch can run only the blocked packages of its first wave (`only_wps`) (issue 239; lot 257; agentic-flow 2.28.0)
Type: change · Size: standard

## 1. Goal

In xmm-next cycle 35 (`wf_4e52b2e5-73b`), one package of a six-package wave was blocked. Relaunching with `start_wave N` reran all six; what worked was a manual `release`, marking the done ones done, and `run-wave 2 WP-06`. After this change:
- `/implement` takes `only_wps` beside `start_wave` (the native workflow's `args.only_wps`, the fallback's `run-pipeline --start-wave N --only WP-06,WP-07`).
- In the first wave of that relaunch, only those packages are launched and closed. Later waves, verification, review and QA run as usual.
- `open-stage N --only <ids>` opens that wave for those packages and refuses (exit 3, nothing opened) when an id is not a package of wave N, or when another package of wave N is not `done` in the ledger. The engines send it for that first wave.
- The relaunch hint of a stopped run (RELAUNCH, both engines) mentions `only_wps`.

## 2. Scope

### Included
- `stage.open_stage`, `stage.stage_owners` and the `open-stage` command (`--only`).
- Both engines (`agentic-implement.js`, `pipeline.py` with helpers in `pipeline_parts.py`), `launch.run_pipeline` (`--only`), the conformance harness and a scenario.
- Docs: `implement.md`, `docs/how-it-works.md`, a note in `NOTES["2.28.0"]`.

### Excluded (non-goals)
- Choosing the packages automatically from the ledger.
- `only_wps` without `start_wave`: ignored.
- Fix waves: unchanged.

## 3. Stack
Python 3.9+ (standard library, no annotations: the flow's code has none, against `.claude/rules/agentic/python.md`; the plan wins) and Node for the native workflow.

## 4. Repository structure
```
.claude/bin/stage.py                     WP-01  open_stage(manifest, label, only=None)
.claude/bin/agentic.py                   WP-01  cmd_open_stage parses --only; docstring
.claude/workflows/agentic-implement.js   WP-02  onlyWps; first wave filtered; open-stage --only
.claude/bin/pipeline.py                  WP-02  only_wps; same
.claude/bin/pipeline_parts.py            WP-02  open_command, first_wave_only; RELAUNCH text
.claude/bin/launch.py                    WP-02  run-pipeline --only
.claude/bin/test_pipeline.py             WP-02  the harness passes args.only_wps
.claude/bin/conformance.json             WP-02  a scenario
.claude/commands/implement.md            WP-03
docs/how-it-works.md                     WP-03
.claude/bin/upgrade.py                   WP-03
.claude/flow-budget.json                 WP-03
.claude/bin/test_cycle_zk.py             AT
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| open_stage | `.claude/bin/stage.py:422-432` | Prints `{"stage", "owners"}` and exits 0, or 3 when there are no owners | read |
| The ledger | `.claude/bin/stage.py:457-463` | `ledger_read()` → `{id: {"state": …}}`; a closed wave marks each package's state (`done`, `blocker`…) | read |
| Wave packages | `.claude/bin/stage.py:70-74` | `[wp for wp in wps(manifest).values() if wp["wave"] == int(label)]` | read |
| The command | `.claude/bin/agentic.py:255-258`, `.claude/bin/agentic.py:8-14` | `open-stage L`; add ` [--only ID,ID]` to the usage and docstring line | read |
| JS args and first-wave open | `.claude/workflows/agentic-implement.js:17-22`, `.claude/workflows/agentic-implement.js:723-736`, `.claude/workflows/agentic-implement.js:1347-1350` | `runWaves(waves, plan.work_packages, null, false)`; the loop opens `open-stage ${wave}` when `!opened` | read |
| Python twin | `.claude/bin/pipeline.py:44-56`, `.claude/bin/pipeline.py:374-384`, `.claude/bin/pipeline.py:255-260` | 795 of 800 lines: logic goes to pipeline_parts; at most +2 lines here | read |
| RELAUNCH | `.claude/bin/pipeline_parts.py:61-64`, `.claude/workflows/agentic-implement.js:447-448` | Same text in both; `.claude/bin/test_cycle_e.py:36` pins a substring that must stay | read |
| Fallback CLI | `.claude/bin/launch.py:673-690`, `.claude/bin/launch.py:714-716` | `run-pipeline [--start-wave N] [--resume]` | read |
| Harness | `.claude/bin/test_pipeline.py:224-228`, `.claude/bin/test_pipeline.py:385-387`, `.claude/bin/test_workflow.mjs:683` | Python passes `start_wave` from `decl.args`; JS passes `decl.args` whole | read |
| A start_wave scenario | `.claude/bin/test_workflow.mjs:263-270` | `{"name": "start_wave skips…", "args": {"start_wave": 2}}`; MANIFEST waves: WP-01, WP-02 in 1, WP-03 in 2 | read |

## 5. Data model
`args.only_wps`: a list of package ids (strings). Used only with `start_wave`.

## 6. Contracts between modules

```python
# .claude/bin/stage.py
def open_stage(manifest, label, only=None):
    """As today; with only (a list of ids, wave labels only): exit 3 and print
    "open-stage: --only: <id> is not a package of wave <N>" for an id outside the wave, or
    "open-stage: --only: <id> of wave <N> is <state>, not done: relaunch it too" for another package of the wave whose
    ledger state is not "done" (missing → "not run"). Otherwise it records the ids in .claude/state/only-<N>.json
    (a plain open of that wave removes the file), owners are only those ids, and the snapshot is taken."""
def stage_owners(manifest, label):
    """As today; for a wave with only-<N>.json, only those packages: the close then refuses a relaunched package's
    write into a done package's files."""
# agentic.py: open-stage N --only WP-06,WP-07 → open_stage(manifest, label, ["WP-06", "WP-07"])

# .claude/bin/pipeline_parts.py (and the same in JS)
def open_command(wave, only):  # -> "open-stage N" or "open-stage N --only A,B"
def first_wave_only(by_wave, start_wave, only):  # -> by_wave with by_wave[start_wave] filtered to only, in its order;
                                                 #    unchanged when only is empty or start_wave is None
RELAUNCH = <today's text> + ", and with `only_wps` listing the blocked packages when the others of that wave are done"
```
The engines: `only` is `args.only_wps` filtered to strings, empty unless `start_wave` is set; the first wave's open is `open_command(startWave, only)` (not a fix wave); `launch.run_pipeline` accepts `--only A,B` after `--start-wave N`.

## 7. Conventions
- Mirror the modules' style; lines ≤120, functions ≤60, files ≤800 (JS ≤1420).
- Tests named `test_ac_00N_<behaviour>`.
- Release on `release/2.28`; archived as `docs/architecture/0077-only-wps.md`.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · open-stage --only checks the ledger
  - Scenario: a `Repo` (MANIFEST: WP-01, WP-02 in wave 1). The ledger marks WP-01 `done` and WP-02 `blocker` (by `open-stage 1` then `close-stage 1 WP-01=done WP-02=blocker`).
  - Expected: `open-stage 1 --only WP-02` → exit 0, owners `["WP-02"]`; `open-stage 1 --only WP-01` → exit 3 with `WP-02 of wave 1 is blocker, not done`; `open-stage 1 --only WP-03` → exit 3 with `WP-03 is not a package of wave 1`.
  - Also: after `open-stage 1 --only WP-02`, a write to `src/a.py` (WP-01's) makes `close-stage 1 WP-02=done` exit 3 naming it.
  - Must not: change `open-stage 1` without `--only`.
  - Check: `test_cycle_zk.py`. Fails before the change.
  - WP: WP-01

- AC-002 · Both engines run only those packages in the first wave
  - Scenario: conformance `only_wps relaunches only the blocked packages of the first wave`, `args: {"start_wave": 1, "only_wps": ["WP-02"]}`.
  - Expected: both engines agree; the gates hold `open-stage 1 --only WP-02` and a close of wave 1 naming WP-02 and not WP-01; no implementer call for WP-01 in wave 1; WP-03 runs in wave 2; the result is `OK`.
  - Must not: filter a later wave or a fix wave.
  - Check: `test_cycle_zk.py`.
  - WP: WP-02

- AC-003 · The relaunch hint and the fallback CLI
  - Expected: `pipeline_parts.RELAUNCH` holds `only_wps` and today's `no \`start_wave\` if it stopped at prepare, baseline or wave 0`; the JS holds the same text; `run-pipeline --start-wave 1 --only WP-02,WP-03` parses (no usage error) and `--only` without `--start-wave` is a usage error.
  - Must not: change `run-pipeline --start-wave N`; put an id that is not `[\w-]+` on the gate's command line (both engines drop it).
  - Check: `test_cycle_zk.py` (`launch` parsing through a helper `pipeline_args(args)` → `(start_wave, only, resume)`).
  - WP: WP-02

- AC-004 · Docs and note
  - Expected: `implement.md` names `only_wps`; `docs/how-it-works.md` names `--only`; `NOTES["2.28.0"]` names 239 and keeps 240-242, 252, 255, 256.
  - Must not: drop older notes.
  - Check: `test_cycle_zk.py`, skipped outside the flow's repo.
  - WP: WP-03

### Work packages

#### WP-01 · open-stage --only

- Wave: 1. Files: `.claude/bin/stage.py`, `.claude/bin/agentic.py`. ACs: AC-001.
- Patterns to mirror: `.claude/bin/stage.py:422-432`.
- Gotchas: `--only` only for a wave label; the ids are comma-separated; gate_reset only the opened ids.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_cycle_zk.py -k ac_001`; `python3 -m unittest discover -s .claude/bin -p test_definitions.py`.

#### WP-02 · The engines

- Wave: 1 (they send the command string; its behaviour is WP-01's). Files: `.claude/workflows/agentic-implement.js`, `.claude/bin/pipeline.py`, `.claude/bin/pipeline_parts.py`, `.claude/bin/launch.py`, `.claude/bin/test_pipeline.py`, `.claude/bin/conformance.json`. ACs: AC-002, AC-003.
- Patterns to mirror: `.claude/workflows/agentic-implement.js:723-736`, `.claude/bin/pipeline.py:374-384`.
- Gotchas: the JS is at 1414 of its 1420-line allowance and 64 long lines: keep the additions within it; pipeline.py ≤800 lines; launch.py is at 780 of 800; the scenario's simulated gates answer `open-stage 1 --only WP-02` as any open; the budget at start counts only the relaunched packages of the first wave.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_pipeline.py`; `node .claude/bin/test_workflow.mjs`; `python3 -m unittest discover -s .claude/bin -p test_cycle_zk.py -k ac_002 -k ac_003`; `python3 -m unittest discover -s .claude/bin -p test_cycle_e.py`.

#### WP-03 · Docs and note

- Wave: 2 (the budget counts the code). Files: `.claude/commands/implement.md`, `docs/how-it-works.md`, `.claude/bin/upgrade.py`, `.claude/flow-budget.json`. ACs: AC-004.
- Patterns to mirror: `.claude/commands/implement.md:31-35`, `.claude/bin/upgrade.py:156-166`.
- Gotchas: upgrade.py is at 800 lines: shorten the first 2.28.0 note to make room, keeping 240-242, 252, 255 and 256. Budget from `test_lean.py`, appending "; 0077 (issue 239: …)".
- Validation: `python3 -m unittest discover -s .claude/bin -p test_lean.py`; `python3 -m unittest discover -s .claude/bin -p test_cycle_zk.py -k ac_004`.

```json wp-manifest
{
  "maintainer": true,
  "stack": ["python", "typescript"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(node .claude/bin/test_workflow.mjs)", "Bash(python3 .claude/bin/agentic.py quality)"],
  "acceptance": {"files": [".claude/bin/test_cycle_zk.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_zk.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": ["docs/assets/"], "codemap": null},
  "pins": {"untouched": [{"file": "acceptance/test_docs.py", "reason": "it checks only that README links docs/how-it-works.md, which stays"}]},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [], "files": [".claude/bin/stage.py", ".claude/bin/agentic.py"],
     "acs": ["AC-001"], "mirror": [".claude/bin/stage.py:422-432"]},
    {"id": "WP-02", "wave": 1, "depends_on": [],
     "files": [".claude/workflows/agentic-implement.js", ".claude/bin/pipeline.py", ".claude/bin/pipeline_parts.py", ".claude/bin/launch.py", ".claude/bin/test_pipeline.py", ".claude/bin/conformance.json"],
     "acs": ["AC-002", "AC-003"], "mirror": [".claude/workflows/agentic-implement.js:723-736", ".claude/bin/pipeline.py:374-384"]},
    {"id": "WP-03", "wave": 2, "depends_on": ["WP-01", "WP-02"],
     "files": [".claude/commands/implement.md", "docs/how-it-works.md", ".claude/bin/upgrade.py", ".claude/flow-budget.json"],
     "acs": ["AC-004"], "mirror": [".claude/commands/implement.md:31-35", ".claude/bin/upgrade.py:156-166"]}
  ]
}
```

## 9. Test strategy
- `test_cycle_zk.py` first: `Repo` runs of `open-stage --only`, the conformance helper of `test_cycle_c.py`, the parsing helper, the docs.
- Executed by hand by the maintainer.

## 10. Decisions

| Decision | Discarded | Why |
|---|---|---|
| An explicit `only_wps` (user) | Automatic from the ledger | A resume keeps doing what it does; the person names what to rerun |
| The ledger check in `open-stage --only` | Trust the argument | A package named done but never done would skip its code; the gate refuses before any agent runs |
| Logic in `pipeline_parts` | In `pipeline.py` | pipeline.py is at 795 of 800 lines |

## 11. Risks and open questions
- A package done in the stopped run whose files were changed afterwards by hand is not rerun; verification judges it.
- An acceptance repair reopens the wave with a plain `open-stage N`, which drops the `--only` record: intended, the repair relaunches the blocked packages it names.
- Rollback: install 2.27.5.

## Annex A · Conflict scan

| Pair | Shared contract | Conflict |
|---|---|---|
| WP-01 · WP-02 | the `open-stage N --only A,B` command line | None: WP-02 sends it, WP-01 parses it; same wave by signature |

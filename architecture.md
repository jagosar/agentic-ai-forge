# Architecture: a plan revision keeps the run's acceptance files, the gate skips a package that changed nothing, and a repository's own toolchain is named in the plan (issues 237 and 118; agentic-flow 2.27.3)
Type: fix · Size: standard

## 1. Goal

- **#237:** in an xmm-test-tool nightly, fix-cycle stop gates reran the whole acceptance suite three times (2720 s), although the fix packages had changed no file. There are two causes, confirmed by reading:
  - `stored_run_files` (`stage.py:292-300`) ties the run's acceptance files to the hash of `architecture.md`. A design revision during the run drops the list, so `run_files` returns `[]` and the gate runs the whole command.
  - The result cache's key includes `architecture.md`, so the same revision also stops the gate from replaying verification's stored result.
- **#118 (toolchain case):** an implementer could not find the repository's own Go toolchain (`tools/go/bin/go.exe`, which only appears inside a project script) and skipped compiling. The implementer's brief already carries section 3, Stack (`brief.py:14`), but the architect did not write the toolchain there.

After this change (the user's choices):
- `pipeline-plan`, which starts every run (the native engine calls it, and so does the fallback engine's prepare step, `pipeline.py:222`), writes a new run id. The run's acceptance files are recorded with it, and they stay valid while the run id matches, even if the plan changes. Without a run id, or when it differs, the plan hash still decides, as today.
- The stop gate lets a finished report through without running anything when none of the package's files changed since its stage opened. The next verification still runs the suite.
- `/architect` says: a toolchain the repository carries is named in section 3 by its path, and the `verify` and `allow_bash` commands call it by that path.

Reproduction:
- **#237:** on `main` (2.27.2), in a temporary repo with `files_command`, close wave 0, append a line to `architecture.md`, then run `agentic.py acceptance`. Run on this branch: `acc.py` received `''` (no file arguments) and the output did not say `of this run`: the whole command ran.
- **#237:** a `DONE` report of WP-01 whose files are unchanged since `open-stage 1` runs the acceptance command through the gate.

## 2. Scope

### Included
- `command_log.reset`: writes the run id.
- `stage.py`: run files keyed by run id, and the gate's skip.
- `architect.md`: the toolchain rule.
- Docs and release 2.27.3.

### Excluded (non-goals)
- Leaving `architecture.md` out of the cache key: the flow's own tests read it.
- Keeping the run id across a resume: a resumed run calls `pipeline-plan` again and gets a new id.
- A `toolchain` manifest key (the user chose the architect rule).
- The classifier's refusals of allowed commands (#118's other cases).

## 3. Stack
Python 3.9+ (standard library only).

## 4. Repository structure
```
.claude/bin/command_log.py               WP-01  reset writes the run id; run_id()
.claude/bin/core.py                      WP-01  RUN_ID path
.claude/bin/stage.py                     WP-01  run files keyed by run id; the gate's skip
.claude/bin/test_faster_runs.py          WP-01  the stored record's check ignores "run"
.claude/bin/test_guardrail.py            WP-01  the cap test changes a file of WP-01 after open-stage 1
.claude/commands/architect.md            WP-03  the toolchain rule
docs/how-it-works.md                     WP-03
.claude-plugin/plugin.json               WP-03  2.27.3
.claude/bin/upgrade.py                   WP-03  NOTES["2.27.3"]
.claude/flow-budget.json                 WP-03
.claude/bin/test_cycle_zb.py             AT
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| The run's acceptance files are stored with the plan's hash and dropped for another plan | `.claude/bin/stage.py:285-300`, `.claude/bin/stage.py:320-322` | Add `"run": run_id()`; accept the stored list when its run id equals the current one (both non-empty), else compare the plan hash as today | read |
| `run_files` returns `[]` for another plan, and the gate then runs the whole command | `.claude/bin/stage.py:312-318`, `.claude/bin/stage.py:525-545` | Unchanged | read |
| A run starts in `pipeline-plan`, which calls `command_log.reset()` | `.claude/bin/agentic.py:238-244`, `.claude/bin/command_log.py:211-220` | `reset` also writes a new run id (`uuid.uuid4().hex`) to `STATE / "run-id"` | read |
| The stop gate | `.claude/bin/stage.py:525-560` | After the denial cap and before the stale-build check: when the package's files are unchanged since its stage's snapshot, return None | read |
| The stage snapshot: `snapshot-<label>.json`, `{path: sha1}` from `digest()` at `open-stage` | `.claude/bin/stage.py:62-68`, `.claude/bin/stage.py:94-104` | Compare the package's owned paths (`owns(f, p)` over the package's `files`) in the snapshot and in `digest()` now | read |
| A package's stage label | `.claude/bin/core.py:448-452` | `stage_of(owner_id)` | read |
| The gate's tests | `.claude/bin/test_faster_runs.py:48-91`, `.claude/bin/test_faster_runs.py:238-252` | `Case`, `wave_zero`, `counter`, `report` | read |
| Tests that pin the old behaviour | `.claude/bin/test_faster_runs.py:214-215`, `.claude/bin/test_guardrail.py:228-240` | The first compares `plan` and `files` only; the second writes `src/a.py` after `open-stage 1`, so the gate runs and counts `denial 1 of 2` | read |
| Both engines start a run with `pipeline-plan` | `.claude/bin/agentic.py:238-244`, `.claude/bin/pipeline.py:222` | One run id per run, in both engines | read |
| `check_stage` leaves out ignored and build-output paths when it compares snapshots | `.claude/bin/stage.py:213-219` | `unchanged_since_stage` filters the same way | read |
| The architect's `allow_bash` and `verify` bullets | `.claude/commands/architect.md:221-222` | The toolchain rule goes after them | read |
| The release notes, 2.x newest first | `.claude/bin/upgrade.py:150-160` | `NOTES["2.27.3"]` before `"2.27.2"` | read |

## 5. Data model
- `.claude/state/run-id`: one line, a hex id.
- `.claude/state/acceptance-files.json`: `{"plan": <sha256>, "run": <run id or null>, "files": [...]}`.

## 6. Contracts between modules

```python
# .claude/bin/core.py
RUN_ID = STATE / "run-id"  # the current native run's id, written when pipeline-plan starts it (design 0068)

# .claude/bin/command_log.py
def run_id():
    """Design 0068 (issue 237): the current run's id, or None when no run wrote one or it cannot be read."""
# reset() also writes a new id: STATE.mkdir(parents=True, exist_ok=True); RUN_ID.write_text(uuid.uuid4().hex),
# in its own try (OSError is ignored).

# .claude/bin/stage.py
def stored_run_files():
    """The files recorded for this run, or None. Kept when the record's run id equals run_id() (both not None),
    so a plan revised during the run keeps them; otherwise only when the plan's hash matches, as before."""

def unchanged_since_stage(manifest, owner_id):
    """Design 0068 (issue 237): True when the package's files (its manifest `files`, matched with owns) have the
    same content as in its stage's snapshot (snapshot-<stage_of(owner_id)>.json), paths added or removed included,
    leaving out the paths check_stage leaves out (DEFAULT_IGNORE plus the manifest's ignore, and build outputs,
    unless the path is tracked). False when the snapshot cannot be read or digest() fails (OSError, ValueError,
    subprocess.CalledProcessError)."""
```

- `write_run_files(files)` writes `{"plan": plan_hash(), "run": run_id(), "files": files}`; both callers (`record_run_files` and `open_stage`) get it unchanged.
- `stage.py` imports `run_id` from `command_log` (as `command_log.run_id`) and `stage_of` from `core`.
- `gate_check`: after the denial cap check, `if unchanged_since_stage(manifest, owner_id): return None`, before `stale_build`. Nothing runs and no denial is counted.

## 7. Conventions
- Mirror each module's style.
- Lines of at most 120 characters.
- Tests named `test_ac_00N_<behaviour>`.
- Archived by the maintainer (this session) after implementation and before the PR, as `docs/architecture/0068-run-id-gate-skip-and-toolchain.md`, with its line in `docs/architecture/README.md`.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · A plan revision during a run keeps the run's acceptance files (#237)
  - Scenario: `test_faster_runs.Case` (a repo with `files_command`).
    1. `agentic.py pipeline-plan` (a run id is written);
    2. wave 0 closed with `acceptance/test_new.py`;
    3. a line appended to `architecture.md`;
    4. `AGENTIC_NO_CACHE=1`.
  - Action: `agentic.py acceptance`.
  - Expected: `acc.py` receives `acceptance/test_new.py`, and the output holds `of this run`.
  - Must not:
    - keep the list for a stored record whose run id differs from the current one and whose plan hash differs: the whole command runs;
    - change the behaviour without a run id: a revised plan with no `run-id` file runs the whole command, as today.
  - Check: `test_cycle_zb.py`. It fails on `main`.
  - WP: WP-01

- AC-002 · `reset` writes a new run id each time (#237)
  - Action: in a `test_faster_runs.Case` repo, through `Case.py(...)` (the flow's modules imported against the temporary repo): `command_log.reset()` twice.
  - Expected: `run_id()` returns a 32-character hex id after each reset, and the two ids differ.
  - Must not: fail when no state folder exists yet (`reset` creates it).
  - Check: `test_cycle_zb.py`.
  - WP: WP-01

- AC-003 · The gate skips a package whose files did not change since its stage opened (#237)
  - Scenario: the `Case` repo, wave 0 closed (red), `open-stage 1`.
  - Action: a `DONE` report of WP-01 through the hook, with WP-01's files unchanged.
  - Expected:
    - exit 0;
    - no acceptance run was logged by `gate:WP-01` (`commands.jsonl`);
    - no denial was counted.
  - Must not:
    - skip after WP-01 changed one of its files: the gate runs and refuses (exit 2);
    - skip because another package's file changed: only WP-01's own files decide;
    - skip when the snapshot is missing (the test deletes `.claude/state/snapshot-1.json`).
  - Check: `test_cycle_zb.py`. It fails on `main`.
  - WP: WP-01

- AC-004 · Docs and release 2.27.3
  - Expected:
    - the version is at least 2.27.3, and the notes of 2.27.3 name `237` and `118`;
    - `architect.md` has a line holding `toolchain`, `section 3` and `allow_bash`;
    - `docs/how-it-works.md` holds `run id` and `changed no file`, and not `2.27.3`;
    - `quality` exits 0.
  - Must not: pin the version in the docs.
  - Check: `test_cycle_zb.py`, skipped outside the flow's repo (no `quality` call: `test_definitions` runs it).
  - WP: WP-03

### Work packages

#### WP-01 · The run id, run files by run id, and the gate's skip

- Wave: 1.
- Files: `.claude/bin/command_log.py`, `.claude/bin/core.py`, `.claude/bin/stage.py`, `.claude/bin/test_faster_runs.py`, `.claude/bin/test_guardrail.py`.
- ACs: AC-001, AC-002, AC-003.
- Patterns to mirror: `.claude/bin/command_log.py:211-220`, `.claude/bin/stage.py:285-322`, `.claude/bin/stage.py:525-560`.
- Gotchas:
  - `stage.py` has 576 lines (limit 800); none of the three modules is in the quality baseline: no new line over 120 characters.
  - `digest()` hashes the tracked files; compare only the package's paths.
  - Keep `unchanged_since_stage` inside the gate's `try`.
  - `test_faster_runs.py:214-215` compares `plan` and `files` only; `test_guardrail.py:228-240` writes `src/a.py` after `open-stage 1`.
- Validation:
  - `python3 -m unittest discover -s .claude/bin -p test_command_log.py`;
  - `python3 -m unittest discover -s .claude/bin -p test_faster_runs.py`;
  - `python3 -m unittest discover -s .claude/bin -p test_guardrail.py`;
  - `python3 -m unittest discover -s .claude/bin -p test_cycle_zb.py -k ac_001 -k ac_002 -k ac_003`.

#### WP-03 · The toolchain rule, docs and release 2.27.3

- Wave: 2.
- Files: `.claude/commands/architect.md`, `docs/how-it-works.md`, `.claude-plugin/plugin.json`, `.claude/bin/upgrade.py`, `.claude/flow-budget.json`.
- ACs: AC-004.
- Patterns to mirror: `.claude/bin/upgrade.py:150-160`, `.claude/commands/architect.md:221-222`.
- Edits:
  - `architect.md`, after the `verify` bullet: "A toolchain the repository carries (for example `tools/go/bin/go`) is named in section 3 by its path, and the `verify` and `allow_bash` commands call it by that path: the implementers' brief carries section 3, not the project's scripts."
  - `how-it-works.md`, next to the stop gate: the run id that keeps the run's files across a plan revision, and the gate that lets a report through when the package changed no file since its stage opened.
  - `NOTES["2.27.3"]`: two entries, naming #237 and #118.
  - `.claude/flow-budget.json`: `code_lines` and `prompt_bytes` as `test_lean.py` prints them in its failure message once the other edits are in, with a `why` naming 2.27.3.
- Validation:
  - `python3 -m unittest discover -s .claude/bin -p test_lean.py`;
  - `python3 -m unittest discover -s .claude/bin -p test_cycle_zb.py -k ac_004`.

```json wp-manifest
{
  "maintainer": true,
  "stack": ["python"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(python3 .claude/bin/agentic.py quality)"],
  "acceptance": {"files": [".claude/bin/test_cycle_zb.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_zb.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": ["docs/assets/"], "codemap": null},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [], "files": [".claude/bin/command_log.py", ".claude/bin/core.py", ".claude/bin/stage.py", ".claude/bin/test_faster_runs.py", ".claude/bin/test_guardrail.py"],
     "acs": ["AC-001", "AC-002", "AC-003"], "mirror": [".claude/bin/command_log.py:211-220", ".claude/bin/stage.py:285-322", ".claude/bin/stage.py:525-560"]},
    {"id": "WP-03", "wave": 2, "depends_on": ["WP-01"], "files": [".claude/commands/architect.md", "docs/how-it-works.md", ".claude-plugin/plugin.json", ".claude/bin/upgrade.py", ".claude/flow-budget.json"],
     "acs": ["AC-004"], "mirror": [".claude/bin/upgrade.py:150-160", ".claude/commands/architect.md:221-222"]}
  ]
}
```

## 9. Test strategy
- Temporary repos through `test_faster_runs.Case` for the run files and the gate.
- `test_cycle_zb.py` is written first.
- The plan is executed by hand.

## 10. Decisions

| Decision | Discarded | Why |
|---|---|---|
| A run id written by `pipeline-plan` (user's choice) | Ignore the hash during a run | A run id still tells two runs apart |
| The gate skips a package whose files are unchanged since its stage opened (user's choice, simple rule) | Skip only in fix attempts | Telling a fix attempt from a first one needs new state; a first attempt that changes nothing is rare, and the next verification catches it |
| A rule in `/architect` for a repository's own toolchain (user's choice) | A `toolchain` manifest key | Section 3 is already in every brief |
| `architecture.md` stays in the cache key | Leave it out | The flow's own tests read it; a skipped gate already avoids the rerun |
| One package for the run id and its readers, then the docs | Two packages in one wave | The readers need the run id's code, not only its signature (plan review); the chain is two waves on purpose |
| Version 2.27.3 | 2.28.0 | Fixes and one rule, no new key |

## 11. Risks and open questions
- A package that reports `DONE` on a first attempt without changing any file passes the gate. Its failures reach the next verification and a fix cycle. This is accepted.
- A resumed run gets a new run id, so a resume after a plan revision (stop, revise, resume) still drops the list. This is accepted.
- An unchanged package now passes before the stale-build check of design 0065: nothing it did could have made the build stale, and the next verification builds first.
- Rollback: install 2.27.2.

## Annex A · Conflict scan

| Pair | Shared contract | Conflict |
|---|---|---|
| WP-01 · WP-03 | None (WP-03 writes docs and release files) | None |
| WP-01 · existing tests | The scoped gate and the stored list (`test_faster_runs.py`) | Unchanged when the run id is absent or the files changed |

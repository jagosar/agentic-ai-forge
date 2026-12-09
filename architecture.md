# Architecture: acceptance refuses a stale build output, and a stopped agent's claim is easier to free (issues 230 and 229; agentic-flow 2.27.0)
Type: fix · Size: standard

## 1. Goal

Two bugs from the xmm-test-tool nightly cycle 32 (run `wf_cce8fe2e-09a`), batch #232.

- **#230:** WP-08 ran the SPA acceptance tests against a stale `next/bin`. The auto-mode classifier had refused its build (#118), so it reported failures that were not in the code. Packages that run acceptance read whatever the build output holds at that moment.
- **#229:** an acceptance repair could not claim `AT`, because a stopped agent still held it. The test-author may not run `release`, so the orchestrator freed it by hand.

After this change (the user's choices):
- **#230:** an optional manifest key, `acceptance.build: {"outputs": [...], "sources": [...]}`, adds a freshness check. It applies when the newest source file is newer than the newest output file, or when no output file exists. Then:
  - `agentic.py acceptance` prints a `STALE BUILD:` line and does not run the command;
  - the stop gate refuses the package's finished report with that line, as a counted denial.

  The flow never rebuilds. Without the key nothing changes.
- **#229:** on `main`, every `open-stage` already empties the claims (`stage.py:101`), and both engines open the acceptance stage before every repair. The only paths left are a stage replayed from the workflow's cache (a resume from `/workflows`) or a repair launched by hand (`implement.md:58`). The fix is defensive:
  - a test pins that reopening the stage frees a stopped agent's claim;
  - the claim refusal names both ways to free it;
  - `/implement` says a repair launched by hand opens the stage first.

Reproduction:
- **#230:** on `main` (2.26.1), in a temporary repo whose build output is older than a source, `agentic.py acceptance` runs the command.
- **#229:** on `main`, the refusal text does not name `open-stage`.

## 2. Scope

### Included
- `core.at_entity`: the `build` field.
- `stage`: `stale_build`, used by `agent_acceptance` and `gate_check`.
- `manifest_check`: validation of `acceptance.build`.
- `guardrail.claim`: the refusal text.
- Docs (`architect.md`, `implement.md`, `how-it-works.md`) and release 2.27.0.

### Excluded (non-goals)
- Running the build from the flow (the user chose the check).
- The classifier's refusal of an allowed command (#118).
- The close of a stage (`--expect red|green`) and the verification: verification runs `verify.build` before acceptance.
- `agentic.py suite` (QA's whole-suite run): QA runs after verification, which builds first.
- Taking over a claim by heuristic (the holder's inactivity).
- #228, #231 and #224 of the batch.

## 3. Stack
Python 3.9+ (standard library only).

## 4. Repository structure
```
.claude/bin/core.py                      WP-01  at_entity carries "build"
.claude/bin/stage.py                     WP-01  stale_build; agent_acceptance and gate_check use it
.claude/bin/manifest_check.py            WP-01  build_errors
.claude/bin/guardrail.py                 WP-02  the claim refusal names open-stage and release
.claude/commands/architect.md            WP-03  the acceptance.build bullet
.claude/commands/implement.md            WP-03  a repair by hand opens the stage first
docs/how-it-works.md                     WP-03
.claude-plugin/plugin.json               WP-03  2.27.0
.claude/bin/upgrade.py                   WP-03  NOTES["2.27.0"]
.claude/flow-budget.json                 WP-03
.claude/bin/test_acceptance_v222.py      WP-03  its version pin
.claude/bin/test_cycle_z.py              AT
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| `at_entity` builds the acceptance entity from the manifest | `.claude/bin/core.py:257-260` | Add `"build": at.get("build")` | read |
| The agents' acceptance run, scoped to the run's files | `.claude/bin/stage.py:338-350` | Check `stale_build` first; when stale, print the line and return 3 without running | read |
| The stop gate: a list of lines refuses, and each refusal counts in `gate_denials` | `.claude/bin/stage.py:488-512` | After the denial cap check and before the run: when stale, count a denial and return `[line]` | read |
| Every stage opening empties the claims | `.claude/bin/stage.py:94-104` | Unchanged; AC-004 pins it | read |
| `files_command` validation, called from `package_errors` | `.claude/bin/manifest_check.py:226-245`, `.claude/bin/manifest_check.py:255-258` | `build_errors(at)` mirrors it and is called next to it | read |
| The claim refusal | `.claude/bin/guardrail.py:182-185` | The new text keeps "was already claimed" and `agentic.py release {wanted}` (pinned by `.claude/bin/test_release_claims.py:45-46` and `.claude/bin/test_guardrail.py:338`) | read |
| Repo-based stage tests: `Case`, `wave_zero`, `counter`, `report` | `.claude/bin/test_faster_runs.py:44-91`, `.claude/bin/test_faster_runs.py:238-252` | The AC-001/AC-002 tests reuse them | read |
| The hook wraps the gate's lines in a refusal that says the package's tests fail | `.claude/bin/guardrail.py:337-344` | A stale build gets its own text (section 6) | read |
| Agent and gate runs replay a cached result on the same git tree, which ignores mtimes | `.claude/bin/command_log.py:27`, `.claude/bin/stage.py:75-92` | Tests that change only mtimes set `AGENTIC_NO_CACHE=1` | read |
| Claim tests through the hook | `.claude/bin/test_release_claims.py:23-47` | AC-004 mirrors them | read |
| Release tests write an old version by concatenation, so pin scanners do not trip | `.claude/bin/test_release_claims.py:127` | AC-005 writes `"2.26." + "1"` | read |
| `files_command` validation tests | `.claude/bin/test_faster_runs.py:177-200` | AC-003 mirrors them | read |
| The `files_command` bullet of the architect | `.claude/commands/architect.md:218` | The `build` bullet goes after it | read |
| `/implement` on a claim that is still held | `.claude/commands/implement.md:58` | Add the repair launched by hand | read |
| The release notes (2.x entries newest first; `"2.11.0"` sits out of order before them) | `.claude/bin/upgrade.py:156-166` | `NOTES["2.27.0"]` before `"2.26.1"` | read |

## 5. Data model
```json
"acceptance": {"files": ["acceptance/"], "command": "...",
               "build": {"outputs": ["next/bin/"], "sources": ["next/src/", "next/package.json"]}}
```
- Each entry is a relative path. An entry ending in `/` is a folder, read recursively; any other entry is a file. A path that does not exist adds nothing.

## 6. Contracts between modules

```python
# .claude/bin/stage.py
def stale_build(manifest):  # unannotated, like the module (Python 3.9)
    """Design 0065 (issue 230): None when the manifest has no acceptance.build, or when the newest file of its
    outputs is at least as new as the newest file of its sources, or when no source file exists. Otherwise one line:
      "STALE BUILD: no build output in next/bin/; run the build (<build>) before acceptance."
      "STALE BUILD: next/src/app.ts is newer than the newest build output (next/bin/main.js); run the build
       (<build>) before acceptance."
    <build> is the manifest's verify.build, or "the project's build" when it has none. Paths are relative, with
    "/", relative to the repo root (ROOT), the outputs' entries joined with ", ". Times are st_mtime. A `build` that
    is not a dict with list values gives None (the gate must not crash on an unvalidated manifest)."""

# .claude/bin/manifest_check.py
def build_errors(at):
    """acceptance.build, when given: a dict with "outputs" and "sources", each a non-empty list of relative paths
    (not absolute, no ".." part). The one error:
    "acceptance: 'build' needs 'outputs' and 'sources', non-empty lists of relative paths (a folder ends in /)." """
```

- `agent_acceptance(manifest, whole)`: when `stale_build` returns a line, print it and return 3. The command does not run and nothing is logged.
- `gate_check(owner_id, status)`: when the report is a finished one, the denials are under the cap and `stale_build` returns a line, count one denial (`{"denials": n + 1, "last": [line]}`) and return `[line]`.
- The gate's refusal in the hook (`guardrail.py:337-344`): when the first failing line starts with `STALE BUILD`, the block text is
  `{owner_id}: the report says {status} but the build output is older than its sources (denial {n} of {max}):\n  {line}\nRun the build, then `{AGENT_ACCEPTANCE}`, and submit the report again. If the build is refused, return BLOCKED and say so.`
  Any other refusal keeps today's text.
- The claim refusal (`guardrail.claim`):

```text
{wanted} was already claimed by another agent in this stage. If that agent was stopped, reopening the stage (`python3 .claude/bin/agentic.py open-stage <stage>`) or `python3 .claude/bin/agentic.py release {wanted}` from the main thread frees it: report BLOCKER and say so.
```

## 7. Conventions
- Mirror each module's style.
- Lines of at most 120 characters.
- Tests named `test_ac_00N_<behaviour>`.
- Archived by hand as `docs/architecture/0065-stale-build-and-claims.md`.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · `agentic.py acceptance` refuses a stale build output (#230)
  - Scenario: a `test_faster_runs.Case` repo whose manifest adds `"build": {"outputs": ["out/"], "sources": ["src/"]}`:
    - `out/app.js` has mtime 1000;
    - `src/a.py` has mtime 2000 (set with `os.utime`);
    - wave 0 is closed;
    - every `acceptance` run of the test sets `AGENTIC_NO_CACHE=1` (the cache key is the git tree, which ignores mtimes).
  - Action: `agentic.py acceptance`.
  - Expected:
    - exit 3;
    - stdout holds `STALE BUILD: src/a.py is newer than the newest build output (out/app.js)`;
    - `acc.py` did not run (its counter is unchanged);
    - an empty `out/` prints `STALE BUILD: no build output in out/`.
  - Must not:
    - refuse when `out/app.js` is newer (mtime 3000): the command runs;
    - refuse without the `build` key;
    - refuse when a source path does not exist.
  - Check: `test_cycle_z.py`. It fails on `main`.
  - WP: WP-01

- AC-002 · The stop gate refuses a finished report on a stale build output (#230)
  - Scenario: the AC-001 repo, stale.
  - Action: a `DONE` report of WP-01 through the hook.
  - Expected:
    - exit 2;
    - stderr holds `STALE BUILD`;
    - `.claude/state/gate.json` counts 1 denial for WP-01;
    - after two denials, a third report passes (the cap).
  - Must not: refuse a fresh build for that reason.
  - Check: `test_cycle_z.py`. It fails on `main`.
  - WP: WP-01

- AC-006 · The hook's refusal of a stale build says to run the build, not to fix the files (#230)
  - Scenario: the AC-001 repo, stale.
  - Action: a `DONE` report of WP-01 through the hook.
  - Expected: stderr holds `the build output is older than its sources` and `Run the build`, and does not hold `fix your files`.
  - Must not: change the text of any other gate refusal (a failing test still gets `fix your files`).
  - Check: `test_cycle_z.py`. It fails on `main`.
  - WP: WP-02

- AC-003 · `validate` checks `acceptance.build` (#230)
  - Expected:
    - a valid `build` passes;
    - each of a list, a missing `sources`, an empty `outputs`, `"/abs/"` and `"../x/"` gives the error text of section 6 once.
  - Must not: reject a manifest without `build`.
  - Check: `test_cycle_z.py`.
  - WP: WP-01

- AC-004 · A stopped agent's claim does not block the next agent of a reopened stage, and the refusal says how to free it (#229)
  - Scenario: `test_release_claims.Case`.
  - Action:
    1. agent `t1` (test-author) claims `AT`;
    2. agent `t2` (test-author) claims `AT` and is refused;
    3. `open-stage acceptance`;
    4. `t2` claims `AT` again.
  - Expected:
    - the refusal holds `was already claimed`, `open-stage` and `agentic.py release AT`;
    - after the reopening, `t2` succeeds and the claims are `{"t2": "AT"}`.
  - Must not: let `t2` claim `AT` while `t1` holds it in the same stage.
  - Check: `test_cycle_z.py`. The refusal text fails on `main`.
  - WP: WP-02

- AC-005 · Docs and release 2.27.0
  - Expected:
    - the version is at least 2.27.0;
    - `keys[keys.index("2.27.0") + 1] == "2.26.1"` over `list(upgrade.NOTES)`, and the notes name `229` and `230`;
    - `architect.md` has a line holding `acceptance.build`, `outputs` and `sources`;
    - the line of `implement.md` that holds `was already claimed` also holds `open-stage` and `agentic.py release`;
    - `docs/how-it-works.md` holds `STALE BUILD` and not `2.27.0`;
    - no `plugin[` line in `test_acceptance_v222.py` names `2.26.1`;
    - `quality` exits 0.
  - Must not: pin the version in the docs.
  - Check: `test_cycle_z.py`, skipped outside the flow's repo.
  - WP: WP-03

### Work packages

#### WP-01 · The freshness check of the build output

- Wave: 1.
- Files: `.claude/bin/core.py`, `.claude/bin/stage.py`, `.claude/bin/manifest_check.py`.
- ACs: AC-001, AC-002, AC-003.
- Patterns to mirror: `.claude/bin/stage.py:338-350`, `.claude/bin/stage.py:488-512`, `.claude/bin/manifest_check.py:226-245`.
- Gotchas:
  - Walk folders with `Path.rglob("*")`, files only (`is_file()`), skipping `.git/`; an `OSError` on a file skips it.
  - The gate fails open on its own errors: keep `stale_build` inside its `try`.
  - `stage.py` has 534 lines and `manifest_check.py` 743 (limit 800). Neither is in `quality-baseline.json`: no new line over 120 characters.
- Validation:
  - `python3 -m unittest discover -s .claude/bin -p test_faster_runs.py`;
  - `python3 -m unittest discover -s .claude/bin -p test_cycle_z.py -k ac_001 -k ac_002 -k ac_003`.

#### WP-02 · The claim refusal names how to free it

- Wave: 1.
- Files: `.claude/bin/guardrail.py`.
- ACs: AC-004, AC-006.
- Patterns to mirror: `.claude/bin/guardrail.py:182-185`.
- Gotchas:
  - The claim text keeps `was already claimed` and `agentic.py release {wanted}`.
  - The gate's refusal text for a stale build is in section 6; WP-01's `gate_check` returns the `STALE BUILD` line as the first failing line.
  - `guardrail.py` has 785 lines (limit 800) and is not in `quality-baseline.json`: no new line over 120 characters.
- Validation:
  - `python3 -m unittest discover -s .claude/bin -p test_release_claims.py`;
  - `python3 -m unittest discover -s .claude/bin -p test_guardrail.py`;
  - `python3 -m unittest discover -s .claude/bin -p test_cycle_z.py -k ac_004 -k ac_006`.

#### WP-03 · Docs and release 2.27.0

- Wave: 2.
- Files:
  - `.claude/commands/architect.md`;
  - `.claude/commands/implement.md`;
  - `docs/how-it-works.md`;
  - `.claude-plugin/plugin.json`;
  - `.claude/bin/upgrade.py`;
  - `.claude/flow-budget.json`;
  - `.claude/bin/test_acceptance_v222.py`.
- ACs: AC-005.
- Patterns to mirror: `.claude/bin/upgrade.py:156-166`, `.claude/commands/architect.md:218`.
- Edits:
  - `architect.md`: a bullet after `files_command`'s, saying when to declare `acceptance.build` (a build output that acceptance reads, such as a bundle) and what it does.
  - `implement.md:58`: a repair launched by hand runs `open-stage acceptance` first, which frees the claims.
  - `how-it-works.md`: next to the stop gate (line 414), the `STALE BUILD` refusal.
  - `.claude/flow-budget.json`: measured after the other packages, with a `why` naming 2.27.0.
- Gotchas:
  - `implement.md:58` keeps `agentic.py release` (pinned by `test_release_claims.py:110`).
  - `upgrade.py` has 746 lines (limit 800).
- Validation:
  - `python3 -m unittest discover -s .claude/bin -p test_lean.py`;
  - `python3 -m unittest discover -s .claude/bin -p test_cycle_z.py -k ac_005`.

```json wp-manifest
{
  "maintainer": true,
  "stack": ["python"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(python3 .claude/bin/agentic.py quality)"],
  "acceptance": {"files": [".claude/bin/test_cycle_z.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_z.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": ["docs/assets/"], "codemap": null},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [], "files": [".claude/bin/core.py", ".claude/bin/stage.py", ".claude/bin/manifest_check.py"],
     "acs": ["AC-001", "AC-002", "AC-003"], "mirror": [".claude/bin/stage.py:338-350", ".claude/bin/stage.py:488-512", ".claude/bin/manifest_check.py:226-245"]},
    {"id": "WP-02", "wave": 1, "depends_on": [], "files": [".claude/bin/guardrail.py"],
     "acs": ["AC-004", "AC-006"], "mirror": [".claude/bin/guardrail.py:182-185"]},
    {"id": "WP-03", "wave": 2, "depends_on": ["WP-01", "WP-02"], "files": [".claude/commands/architect.md", ".claude/commands/implement.md", "docs/how-it-works.md", ".claude-plugin/plugin.json", ".claude/bin/upgrade.py", ".claude/flow-budget.json", ".claude/bin/test_acceptance_v222.py"],
     "acs": ["AC-005"], "mirror": [".claude/bin/upgrade.py:156-166", ".claude/commands/architect.md:218"]}
  ]
}
```

## 9. Test strategy
- Temporary repos with fixed mtimes (`os.utime`) for the check and the gate.
- The hook's claim tests for #229.
- `test_cycle_z.py` is written first.
- The plan is executed by hand.

## 10. Decisions

| Decision | Discarded | Why |
|---|---|---|
| A freshness check, `acceptance.build: {outputs, sources}` (user's choice) | The flow rebuilds before acceptance, under a lock | It costs a build per run, and the classifier may still refuse it (#118) |
| Newest output against newest source | Oldest output | An incremental build leaves unchanged outputs with old times, so the oldest output would read as stale |
| The gate refuses a stale build and counts a denial | Let it through | The package would report failures that are not in the code; the two-denial cap keeps a refused build from stalling the run |
| The close of a stage and the verification are not checked | Check everywhere | Wave 0 is red by design, and verification runs `verify.build` first |
| #229: a defensive fix with a test (user's choice) | A heuristic takeover of the claim | The current code already empties the claims when a stage opens; the cause is a cached or by-hand path |
| Version 2.27.0 | 2.26.2 | A new manifest key |

## 11. Risks and open questions
- A clock skew between the build tool and the files would give a wrong verdict. Not measured; the line names both files.
- A large `sources` folder costs one walk per acceptance run. Not measured; the architect picks narrow paths.
- Build outputs that git ignores do not change the cache key: an acceptance result recorded on the same tree before a rebuild (the wave-0 close, a verification) can be replayed after it. The check runs before any replay, so a stale output is still refused; a fresh output may replay a result from a stale one. Not measured; out of scope.
- #229's real path in cycle 32 is not known (the run's file was not attached).
- Rollback: install 2.26.1.

## Annex A · Conflict scan

| Pair | Shared contract | Conflict |
|---|---|---|
| WP-01 · WP-03 | The `STALE BUILD` text and the key's name | Fixed in section 6 |
| WP-02 · existing tests | "was already claimed", `release {wanted}` | Kept |

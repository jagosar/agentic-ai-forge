# Architecture: the hook's root check follows a `cd` anywhere before agentic.py, resolved from the agent's directory (lot 257; agentic-flow 2.28.0)
Type: fix · Size: small

## 1. Goal

The 2.27.4 root check (`gate_guard.misplaced_flow_command`, design 0069) refuses a relative `python3 .claude/bin/agentic.py` run from a directory that lacks it. It knows only a `cd "<dir>" &&` at the very start of the command, and it resolves that directory against the hook's own working directory rather than the agent's. Two false refusals follow:
- a command that moves to the root partway through, as in `python3 - <<'EOF' … EOF\ncd ../.. && python3 .claude/bin/agentic.py quality`, run from `.claude/bin`, is refused;
- a leading relative `cd ../.. && python3 .claude/bin/agentic.py …` is resolved against the wrong directory.

The maintainer hit the first case on this branch: the hook refused a correct command.

After this change:
- For each relative `agentic.py` invocation, the effective directory is the target of the **last** `cd <dir>` that comes before it in the command, as a separate command (at the start of the command, a line, or after `;`, `&&`, `||` or `|`).
- With no such `cd`, the effective directory is the caller's `cwd`.
- A relative target resolves against `cwd`, and against the previous `cd`'s target when several come in a row.
- A target the hook cannot know does not block: one holding `$`, a backtick, `~`, or `-` alone.
- The refusal text is unchanged.

Reproduction: on this branch (2.28.0 in progress), the hook refused `cd ../.. && python3 .claude/bin/agentic.py quality`, preceded by a heredoc, with `cwd` `.claude/bin`. It answered `Your shell is in /home/user/agentic-ai-forge/.claude/bin, not the repository root …`.

## 2. Scope

### Included
- `gate_guard.misplaced_flow_command` and its helpers.
- A line in `NOTES["2.28.0"]`.

### Excluded (non-goals)
- `pushd`, subshells `( cd x; … )` and `cd` inside an `if`: a `cd` in a subshell is not followed. A command that runs agentic.py inside one is judged by `cwd`, as today.
- The repeat guard (design 0069), which is unchanged.

## 3. Stack
Python 3.9+ (standard library only).

## 4. Repository structure
```
.claude/bin/gate_guard.py                WP-01  effective_directory; misplaced_flow_command uses it
.claude/bin/upgrade.py                   WP-02  a line in NOTES["2.28.0"]
.claude/flow-budget.json                 WP-02
.claude/bin/test_cycle_zg.py             AT
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| The root check, with a leading `cd` only, resolved without `cwd` | `.claude/bin/gate_guard.py:15-17`, `.claude/bin/gate_guard.py:27-43` | Replace `CD_PREFIX_RE` with `effective_directory`; keep the refusal text and the `bare` command in it (without the `cd` that the suggestion replaces) | read |
| Tests that pin today's behaviour | `.claude/bin/test_cycle_zc.py:93-106`, `.claude/bin/test_cycle_za.py:40-53` | They must stay green: a misplaced command from `src/` is refused, a leading absolute `cd "<repo>" &&` passes, and no `cwd` and no `cd` passes | read |
| `gate_guard` is on the hook's path | `.claude/bin/gate_guard.py:1-12` | Standard library and `core` only | read |
| The release notes | `.claude/bin/upgrade.py:150-165` | One more line in `NOTES["2.28.0"]`, after #242's | read |

## 5. Data model
None.

## 6. Contracts between modules

```python
# .claude/bin/gate_guard.py
CD_RE = re.compile(r"""(?:^|\n|;|&&|\|\|?)\s*cd\s+(?:"([^"]*)"|'([^']*)'|([^\s;&|]+))""")
UNKNOWN_TARGET_RE = re.compile(r"[$`~]|^-$")

def effective_directory(command, cwd, position):
    """The directory a command runs at `position` (an index in `command`): the targets of the cd commands before it
    (CD_RE), applied in order from cwd, a relative one joined to the directory so far. None when a target matches
    UNKNOWN_TARGET_RE, or when there is neither a cwd nor an absolute target."""

def misplaced_flow_command(command, cwd):
    """None, or the refusal for the first relative agentic.py invocation (RELATIVE_RE) whose effective directory is
    known and holds no .claude/bin/agentic.py and does not resolve to ROOT. The refusal names that directory:
    'Your shell is in <dir>, not the repository root: run it as `cd "<ROOT>" && <command from that invocation>`.'"""
```

## 7. Conventions
- Mirror the module's style.
- Lines of at most 120 characters.
- Tests named `test_ac_00N_<behaviour>`.
- Release: on `release/2.28`; a line in `NOTES["2.28.0"]`.
- Archived by the maintainer as `docs/architecture/0073-gate-guard-cd.md`, with its line in `docs/architecture/README.md`.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · A `cd` to the root anywhere before agentic.py is followed, resolved from the agent's directory
  - Scenario: a `test_agentic.Repo` with `src/` and a `.claude/bin/agentic.py` file. The hook is called with `cwd` `<repo>/src`.
  - Expected (no refusal):
    - `cd .. && python3 .claude/bin/agentic.py open-stage 1` (a relative leading cd);
    - `python3 - <<'EOF'\nprint(1)\nEOF\ncd .. && python3 .claude/bin/agentic.py quality` (a cd partway through);
    - `cd /tmp; cd "<repo>" && python3 .claude/bin/agentic.py quality` (the last cd counts);
    - `cd "$ROOT" && python3 .claude/bin/agentic.py quality` (an unknown target).
  - Expected (refused, with `Your shell is in`):
    - `cd .. && python3 .claude/bin/agentic.py open-stage 1` with `cwd` `<repo>/src/deep`, where `..` is `src`;
    - `python3 .claude/bin/agentic.py open-stage 1` with `cwd` `<repo>/src`, as today.
  - Must not:
    - follow `cd` inside a word (`abcd x && …`);
    - change the refusal text's start;
    - break `test_cycle_zc.py`'s and `test_cycle_za.py`'s hook tests.
  - Check: `test_cycle_zg.py`. The first two cases fail on the code before this change.
  - WP: WP-01

- AC-002 · The note
  - Expected: `NOTES["2.28.0"]` names `gate_guard` and `cd`, and keeps #255, #256 and #242.
  - Check: `test_cycle_zg.py`, skipped outside the flow's repo.
  - WP: WP-02

### Work packages

#### WP-01 · The effective directory

- Wave: 1.
- Files: `.claude/bin/gate_guard.py`.
- ACs: AC-001.
- Patterns to mirror: `.claude/bin/gate_guard.py:27-43`.
- Gotchas:
  - `Path(cwd) / target` for a relative target. Resolve the result inside the existing `try`, which catches `OSError`, `RuntimeError` and `ValueError`.
  - Compare each `cd`'s position with the invocation's (`m.start()`), so a `cd` after the invocation is ignored.
- Validation:
  - `python3 -m unittest discover -s .claude/bin -p test_cycle_zg.py -k ac_001`;
  - `python3 -m unittest discover -s .claude/bin -p test_cycle_zc.py`;
  - `python3 -m unittest discover -s .claude/bin -p test_cycle_za.py`.

#### WP-02 · The note

- Wave: 2.
- Files: `.claude/bin/upgrade.py`, `.claude/flow-budget.json`.
- ACs: AC-002.
- Patterns to mirror: `.claude/bin/upgrade.py:150-165`.
- Validation:
  - `python3 -m unittest discover -s .claude/bin -p test_lean.py`;
  - `python3 -m unittest discover -s .claude/bin -p test_cycle_zg.py -k ac_002`.

```json wp-manifest
{
  "maintainer": true,
  "stack": ["python"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(python3 .claude/bin/agentic.py quality)"],
  "acceptance": {"files": [".claude/bin/test_cycle_zg.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_zg.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": ["docs/assets/"], "codemap": null},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [], "files": [".claude/bin/gate_guard.py"],
     "acs": ["AC-001"], "mirror": [".claude/bin/gate_guard.py:27-43"]},
    {"id": "WP-02", "wave": 2, "depends_on": ["WP-01"], "files": [".claude/bin/upgrade.py", ".claude/flow-budget.json"],
     "acs": ["AC-002"], "mirror": [".claude/bin/upgrade.py:150-165"]}
  ]
}
```

## 9. Test strategy
- Hook calls through `Repo.run("hook")` with crafted `cwd` values.
- `test_cycle_zg.py` is written first.
- The plan is executed by hand by the maintainer.

## 10. Decisions

| Decision | Discarded | Why |
|---|---|---|
| The last `cd` before the invocation | Only a leading `cd` | A command may move to the root partway through, as the maintainer's did |
| A relative target resolved from `cwd` | From the hook's directory | The hook runs from the project dir; the agent's shell does not |
| An unknown target does not block | Block it | The check exists to help; a guess would refuse correct commands |
| Subshells and `pushd` not followed | Parse the shell | A parser is out of proportion; they are judged by `cwd`, as today |

## 11. Risks and open questions
- A `cd` inside a quoted string (`echo "cd x && …"`) is read as a `cd`. That is rare, and it can only let a command through, never refuse one.
- Rollback: install 2.27.5.

## Annex A · Conflict scan

| Pair | Shared contract | Conflict |
|---|---|---|
| WP-01 · existing tests | The hook tests of designs 0066 and 0069 | Kept green (AC-001 "Must not") |

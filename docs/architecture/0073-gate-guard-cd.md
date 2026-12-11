# Architecture: the hook's root check follows a `cd` anywhere before agentic.py, resolved from the agent's directory (lot 257; agentic-flow 2.28.0)
Type: fix · Size: small

## 1. Goal

The 2.27.4 root check (`gate_guard.misplaced_flow_command`, design 0069) refuses a relative `python3 .claude/bin/agentic.py` run from a directory that lacks it. It knows only a `cd "<dir>" &&` at the very start of the command, and it resolves that directory against the hook's own working directory rather than the agent's. Two false refusals follow:
- a command that moves to the root partway through, as in `python3 - <<'EOF' … EOF\ncd ../.. && python3 .claude/bin/agentic.py quality`, run from `.claude/bin`, is refused;
- a leading relative `cd ../.. && python3 .claude/bin/agentic.py …` is resolved against the wrong directory.

The maintainer hit the first case on this branch: the hook refused a correct command.

After this change:
- The command is first **masked**: heredoc bodies and the inside of quoted strings become `x`, keeping every position. `cd` and `agentic.py` are only looked for in the masked text, so a `cd` inside `echo "a; cd x"` or inside a heredoc body is not a `cd`.
- For each relative `agentic.py` invocation, the effective directory is the result of the `cd` commands before it (at the start of the command, a line, or after `;`, `&&`, `||` or `|`), applied in order from the caller's `cwd`. With no such `cd`, it is `cwd`.
- A relative target resolves against the directory so far.
- The directory is **unknown**, and nothing is refused, when a `cd` before the invocation has no target (`cd` alone goes to `$HOME`), a target holding `$`, a backtick, a quote or a parenthesis, or a target starting with `-` (`cd -`, `cd -P /x`) or `~` (a `~` inside a name, as in the Windows short name `RUNNER~1`, is kept: amended after the Windows CI of PR #258); or when the masked text before the invocation holds `(` or `)` and a `cd` (a subshell may undo it).
- An `agentic.py` invocation at the start of a line is now checked too.
- The refusal text is unchanged.

Reproduction: on this branch (2.28.0 in progress), the hook refused `cd ../.. && python3 .claude/bin/agentic.py quality`, preceded by a heredoc, with `cwd` `.claude/bin`. It answered `Your shell is in <repo>/.claude/bin, not the repository root …`.

## 2. Scope

### Included
- `gate_guard.misplaced_flow_command` and its helpers.
- A line in `NOTES["2.28.0"]`.

### Excluded (non-goals)
- `pushd`, and `cd` inside an `if`: not followed.
- A full shell parser: the masking and the fail-open cases above are the whole model.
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
| Tests that pin today's hook behaviour | `.claude/bin/test_cycle_zc.py:93-106` | They must stay green: a misplaced command from `src/` is refused, a leading absolute `cd "<repo>" &&` passes, and no `cwd` and no `cd` passes | read |
| The claim hint of `core.py` (`First of all, run`), on the same hook path but not `gate_guard` | `.claude/bin/test_cycle_za.py:40-53` | Kept green; not touched | read |
| `gate_guard` is on the hook's path | `.claude/bin/gate_guard.py:1-12` | Standard library and `core` only | read |
| The release notes | `.claude/bin/upgrade.py:150-165` | One more line in `NOTES["2.28.0"]`, after #242's | read |

## 5. Data model
None.

## 6. Contracts between modules

```python
# .claude/bin/gate_guard.py
QUOTED_RE = re.compile(r""""(?:\\.|[^"\\])*"|'[^']*'""")
HEREDOC_RE = re.compile(r"""<<-?[ \t]*(["']?)(\w+)\1[^\n]*\n(.*?)(?:^[ \t]*\2[ \t]*$|\Z)""", re.S | re.M)
CD_RE = re.compile(r"""(?:^|\n|;|&&|\|\|)[ \t]*cd(?:[ \t]+(?:"([^"]*)"|'([^']*)'|([^\s;&|]+)))?(?![^\s;&|])""")
RELATIVE_RE = re.compile(r"(?:^|\n|;|&&|\|\|?)[ \t]*(python3?[ \t]+\.claude/bin/agentic\.py\b)")
UNKNOWN_TARGET_RE = re.compile(r"""[$`"'()]|^[-~]""")
SUBSHELL_RE = re.compile(r"[()]")

def masked(command):  # str -> str
    """command with the body of each heredoc (HEREDOC_RE group 3), then the inside of each quoted string (QUOTED_RE,
    without its quotes), replaced by 'x' character for character: len(masked(c)) == len(c) always."""

def effective_directory(command, cwd, position):  # str, str or None, int -> str or None
    """The resolved directory (str(Path.resolve())) the command runs in at `position`, an index in `command`: the cd
    commands matched by CD_RE in masked(command) before `position`, applied in order from cwd, each target read from
    the ORIGINAL command at the matched group's span and joined to the directory so far when relative. None (unknown)
    when a cd has no target group, a target matches UNKNOWN_TARGET_RE, a cd is found and SUBSHELL_RE finds a
    parenthesis in masked(command)[:position], there is neither a cwd nor an absolute first target, or resolving raises
    OSError, RuntimeError or ValueError."""

def misplaced_flow_command(command, cwd):  # str, str or None -> str or None
    """None, or the refusal for the first RELATIVE_RE match in masked(command) whose effective_directory(command, cwd,
    m.start(1)) is known, is not ROOT.resolve() and holds no .claude/bin/agentic.py. The text, as today:
    f'Your shell is in {directory}, not the repository root: run it as `cd "{root}" && {suggestion}`.'
    where directory is the effective directory and suggestion is command[m.start(1):].strip(), from the python word of
    that invocation to the end (for "cd /tmp && python3 .claude/bin/agentic.py quality" it is
    "python3 .claude/bin/agentic.py quality")."""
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
    - `cd "$ROOT" && python3 .claude/bin/agentic.py quality` and `cd -P /tmp && python3 .claude/bin/agentic.py quality` (unknown targets);
    - with `cwd` `<repo>`: `echo "a; cd x" && python3 .claude/bin/agentic.py quality` (a cd inside quotes),
      `(make; cd /tmp); python3 .claude/bin/agentic.py quality` (a subshell) and
      `cat > f <<'EOF'\ncd /tmp\nEOF\npython3 .claude/bin/agentic.py quality` (a cd inside a heredoc body).
  - Expected (refused, with `Your shell is in`):
    - `cd .. && python3 .claude/bin/agentic.py open-stage 1` with `cwd` `<repo>/src/deep`, where `..` is `src`;
    - `python3 .claude/bin/agentic.py open-stage 1` with `cwd` `<repo>/src`, as today;
    - `cd /tmp && python3 .claude/bin/agentic.py quality` with `cwd` `<repo>`: the refusal holds `Your shell is in /tmp` (resolved) and contains `&& python3 .claude/bin/agentic.py quality\``.
  - Must not:
    - follow `cd` inside a word (`abcd x && …`) or take the next line's word as the target of a bare `cd`;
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
  - No annotations: Python 3.9, and the module is on the hook's path (`hook.py:4`).
  - A `cd` after a single `|` runs in a pipeline subshell: not a separator for CD_RE (`||` is).
  - An empty heredoc (`<<EOF\nEOF`) must not mask to the end: the terminator is matched as a whole line (`re.M`).
  - Compare each `cd`'s position with the invocation's (`m.start(1)`), so a `cd` after the invocation is ignored.
  - Match on `masked(command)`, read targets and the suggestion from `command`: the lengths are equal, so the spans agree.
  - `[ \t]+` (not `\s+`) after `cd`, so a bare `cd` at a line end does not take the next line's first word.
  - An unterminated heredoc masks to the end (`\Z`); an unterminated quote is left as it is (QUOTED_RE does not match).
- Validation:
  - `python3 -m unittest discover -s .claude/bin -p test_cycle_zg.py -k ac_001`;
  - `python3 -m unittest discover -s .claude/bin -p test_cycle_zc.py`;
  - `python3 -m unittest discover -s .claude/bin -p test_cycle_za.py`.

#### WP-02 · The note

- Wave: 2.
- Files: `.claude/bin/upgrade.py`, `.claude/flow-budget.json`.
- ACs: AC-002.
- Patterns to mirror: `.claude/bin/upgrade.py:150-165`.
- Gotchas: in `.claude/flow-budget.json`, set `code_lines` to the value `test_lean.py` prints after this WP's note edit (the note counts too), appending "; 0073 (… +N code lines)" to the existing `why`. That is why WP-02 waits for WP-01 in wave 2.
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
| Mask heredoc bodies and quoted strings, fail open on parentheses | Parse the shell; read the raw text | A raw scan finds `cd` inside quotes and heredocs and adds false refusals (plan review); a parser is out of proportion |
| `agentic.py` inside quotes or a heredoc is no longer checked | Keep checking it | It is text there, not a run; failing open matches the check's purpose |

## 11. Risks and open questions
- A known but wrong directory can still refuse: a `cd` inside an `if` or a loop that did not run, or a `pushd`. Rare; the refusal names the directory, so the agent sees why.
- Quote escapes outside double quotes (`\'`) and nested heredocs are not modelled: the masking may then cover too much or too little. Either way the directory can come out wrong (a hidden `cd` to the root falls back to `cwd`), so a false refusal stays possible in those rare cases.
- Rollback: install 2.27.5.

## Annex A · Conflict scan

| Pair | Shared contract | Conflict |
|---|---|---|
| WP-01 · existing tests | The hook tests of designs 0066 and 0069 | Kept green (AC-001 "Must not") |

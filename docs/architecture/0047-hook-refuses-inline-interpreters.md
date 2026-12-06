# Architecture: the hook refuses inline interpreters and in-place edits to agents with a zone (issue 180; agentic-flow 2.24.9)
Type: fix · Size: standard

## 1. Goal

In cycle 24 of the xmm-test-tool nightly, the doc-updater edited the README through a Python script launched from Bash. Its rules forbid that (`.claude/agents/doc-updater.md:23`), but nothing enforced them. The hook's shell-write rule (design 0041) reads redirections, heredocs and the PowerShell cmdlets. It cannot see a file that `python3 -c`, `node -e` or `sed -i` writes.

After this change, the PreToolUse hook refuses a Bash command when one of its commands runs code written inline or edits a file in place, for every agent with a zone. Inline code means `python -c`, a program read from stdin, `node -e`, `deno eval`, `ruby -e`, `perl -e`, `php -r`, or `pwsh -Command`. In-place edits are `sed -i` and `perl -i`. The refusal tells the agent to write with Write or Edit, read with Read or Grep, or put the code in a script file inside its zone.

One exception: a command that is exactly one of the manifest's commands still runs. These are `acceptance.command`, a `verify` command, or an `allow_bash` rule without `:*`.

## 2. Scope

### Included

- A new module `inline_code.py`: the detection (Annex A) and the refusal message.
- `bash_rules` in `guardrail.py` calls it, after the existing rules.
- `INSTALL_BIN` ships the module.
- Unit tests of the detection.
- Docs (`how-it-works.md`) and release 2.24.9.

### Excluded (non-goals)

- A script file run by name (`python3 tools/x.py`) that writes outside the zone. The hook cannot read what a script does; `close-stage` still catches the write.
- Command substitution (`$(...)`, backticks), subshells (`( ... )`), a single `&` and wrappers other than those of Annex A (`xargs`, `find -exec`, `make`). They are not followed; `close-stage` remains the second line.
- Both engines, the conformance scenarios and the agents' prompts: unchanged.
- The main thread and agents without a zone: unchanged (no owner, no Bash rules).

## 3. Stack

Python 3.9+ (standard library only) and the Node.js the CI uses for `test_workflow.mjs`.

- Unit and acceptance: `python3 -m unittest discover -s .claude/bin -p "test_*.py"`
- The workflow: `node .claude/bin/test_workflow.mjs`
- Quality limits: `python3 .claude/bin/agentic.py quality`

## 4. Repository structure

```
.claude/bin/inline_code.py               WP-01  new: inline_program, exact_commands, inline_refusal; words, runs_code moved in
.claude/bin/manifest_check.py            WP-01  imports the moved names back from inline_code
.claude/bin/guardrail.py                 WP-01  bash_rules calls inline_refusal last
.claude/bin/installer.py                 WP-01  INSTALL_BIN gains inline_code
.claude/bin/test_inline_code.py          WP-01  new: unit tests (every row of Annex A at function level)
docs/how-it-works.md                     WP-02  one sentence after the shell-write paragraph
.claude-plugin/plugin.json               WP-02  2.24.9
.claude/bin/upgrade.py                   WP-02  NOTES["2.24.9"]
.claude/flow-budget.json                 WP-02
.claude/bin/test_acceptance_v222.py      WP-02  its version pin (line 229)
.claude/bin/test_cycle_g.py              AT     the acceptance tests of this design
.claude/flow-history.json                by hand, last commit
docs/architecture/0047-*.md, README.md   by hand, when the design is approved (archive)
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| `bash_rules` runs the forbidden patterns, the whole-suite rule and the shell-write rule, in that order; `block(msg)` prints the message to stderr and exits 2 | `.claude/bin/guardrail.py:402-408`, `.claude/bin/guardrail.py:154-156` | `inline_refusal` goes last, so a write outside the zone keeps its "outside your zone" message (`.claude/bin/test_outside_zone.py:50-58` asserts it for a `powershell -Command` that writes `src/a.py`) | read |
| `shell_write_rule` loads the manifest and catches `(ManifestError, OSError, ValueError)`; a missing entity returns | `.claude/bin/guardrail.py:410-433` | `inline_refusal` catches the same errors when it loads the manifest, and then has no exemptions | read |
| `guard` calls `bash_rules` only for an agent with an owner (`AGENTIC_WP` or a claim); the main thread and unclaimed agents return earlier | `.claude/bin/guardrail.py:465-485` | Nothing to change there | read |
| `shell_writes` is pure text: `_strip_heredocs` drops heredoc bodies and the `<<WORD` operator; `_segments` splits at `&&`, `||`, `;`, `|` and newlines outside quotes | `.claude/bin/shell_writes.py:58-91` | `inline_code` imports the private `_strip_heredocs` and `_segments` as they are (`shell_writes.py` is not in WP-01's files; section 10) | read |
| `words(text)` splits a command as a shell does, keeping Windows separators; `is_code_flag` and `runs_code(tokens)` say whether a PowerShell line runs inline code (`-Command`, `-c`, `-EncodedCommand` and their abbreviations; false after `-File`), with `CODE_SHELLS` and `FILE_FLAGS` | `.claude/bin/manifest_check.py:41-43`, `.claude/bin/manifest_check.py:60-88` | These five names **move** to `inline_code.py` unchanged; `manifest_check.py` imports them back (`from inline_code import CODE_SHELLS, FILE_FLAGS, is_code_flag, runs_code, words  # noqa: E402, F401`) so `open_ended_rule`, `code_runner_commands` and `test_code_runner_rules.py` (which imports `runs_code` and `words` from `manifest_check`) keep working | read |
| The hook's import budget (design 0025): a Bash call through the hook must not load `launch`, `installer`, `manifest_check`, `repo_scan`, `brief` or `findings`; `manifest_check` imports `brief` | `.claude/bin/test_hook_path.py:19-21`, `.claude/bin/test_lean_hook.py:25-26`, `.claude/bin/manifest_check.py:18` | `inline_code.py` imports only `re`, `shlex`, `shell_writes` and `core`; never `manifest_check`, not even lazily | read |
| Each entity's own `allow_bash` (`qa.allow_bash`, `acceptance.allow_bash`; packages and the top level through `entities`) | `.claude/bin/core.py:250-268` | `exact_commands` reads the top-level list and every entity's list | read |
| `whole_suite_rule` compares a typed command with a manifest command as word lists (`compat.split(command) == head`) | `.claude/bin/guardrail.py:375-400` | The exemption compares `words(segment)` with `words(manifest command)` the same way | read |
| The hook test pattern: a temporary `Repo(MANIFEST)`, a Bash payload on stdin, `AGENTIC_WP` in the environment, exit 2 and the message in stderr | `.claude/bin/test_outside_zone.py:39-71` | The acceptance tests and the AT mirror it | read |
| `MANIFEST` of the tests: `allow_bash` `Bash(python3 -m unittest:*)`, acceptance `{PY} acc.py`, packages WP-01..03; QA's zone is `qa/` by default | `.claude/bin/test_agentic.py:34-42` | `dict(MANIFEST, verify={...})` adds an exempt command | read |
| Unit test style for a pure module | `.claude/bin/test_shell_writes.py:1-12` | Mirrored by `test_inline_code.py` | read |
| `INSTALL_BIN` lists the shipped modules | `.claude/bin/installer.py:19-22` | Add `inline_code` | read |
| No test in `.claude/bin` sends an inline interpreter or `sed -i` through the hook with an owner (grep of `python3 -c`, `python -c`, `node -e`, `sed -i`, `perl`, `-Command` in `test_*.py`); the PowerShell hits are pure-function tests or the outside-zone case above | `.claude/bin/test_code_runner_rules.py:19-50`, `.claude/bin/test_outside_zone.py:50-58` | No existing test to update | read |
| `guardrail.py` has 781 lines and no stored size (limit 800) | `.claude/bin/guardrail.py:770-781`, `.claude/quality-baseline.json:1-5` | The call adds at most 4 lines; no entry for guardrail.py in the baseline (grep) | read |
| The release notes: a dict not in version order; `"2.24.8"` sits after the `"2.11.0"` block | `.claude/bin/upgrade.py:156-162` | `"2.24.9"` goes directly above `"2.24.8"` | read |
| The shell-write paragraph of the docs | `docs/how-it-works.md:253` | One sentence about inline code goes right after its first sentence | read |

## 5. Data model

No persistent data. Two module constants in `inline_code.py`:

```python
INLINE_REFUSAL = ("{owner}: command blocked, `{program}` runs code written inline or edits a file in place, which "
                  "the hook cannot check: write files with Write or Edit, read them with Read or Grep, or put the "
                  "code in a script file inside your zone and run it: {command}")
```

and the program tables of Annex A (names in the module are free).

## 6. Contracts between modules

```python
# .claude/bin/inline_code.py
CODE_SHELLS, FILE_FLAGS                 # moved from manifest_check.py, same values
def words(text): ...                    # moved from manifest_check.py, same body
def is_code_flag(flag): ...             # moved from manifest_check.py, same body
def runs_code(tokens): ...              # moved from manifest_check.py, same body

def inline_program(command, exempt=()):
    """The first segment of `command` (str) that runs inline code or edits a file in place and whose words are not
    one of `exempt` (a sequence of word lists), as the label of Annex A ("python3 -c", "python3 (stdin)", "node -e",
    "deno eval", "pwsh -Command", "sed -i", "perl -i", "bash (stdin)", ...), or None. The inner segments of a
    followed shell are compared with `exempt` too. Never raises: an unparsable segment is skipped."""

def exact_commands(manifest):
    """The manifest's exact commands as word lists: acceptance.command, every verify value, and every rule
    `Bash(<x>)` not ending in `:*` of the top-level allow_bash and of each entity's allow_bash (core.entities).
    Each is normalised exactly as a typed line is: continuations joined, heredocs stripped, split into segments,
    redirection words dropped; every segment's word list is added. acceptance.files_command is not one (it holds
    {files}). Skips non-strings. [] for a manifest that is not a dict."""

def inline_refusal(owner_id, command):
    """INLINE_REFUSAL formatted with owner, program and command when
    inline_program(command, exact_commands(load_manifest())) names a program; None otherwise. A manifest that cannot
    be loaded (ManifestError, OSError, ValueError) gives no exemptions. Never raises otherwise."""
```

```python
# .claude/bin/manifest_check.py: the five moved names are imported back, nothing else changes
from inline_code import CODE_SHELLS, FILE_FLAGS, is_code_flag, runs_code, words  # noqa: E402, F401
```

```python
# .claude/bin/guardrail.py, at the end of bash_rules (owner_id, cmd)
why = inline_refusal(owner_id, cmd)
if why:
    block(why)
```

Exit code and channel are `block`'s: exit 2, the message on stderr.

## 7. Conventions

- Mirror the existing modules: no type annotations (none of `shell_writes.py`, `manifest_check.py` or `guardrail.py` use them; section 4b's style beats the generic Python rule), a module docstring that names the design (0047) and the issue (180), short functions, early returns.
- Lines of at most 120 characters; a new file has no long-line allowance. Functions of at most 60 lines.
- No new dependency.
- The label of a program is its basename as typed, lower-cased, without `.exe` (`/usr/bin/python3.12` gives `python3.12 -c`). The flag part is the form Annex A names.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · An inline interpreter or an in-place edit is refused to an agent with a zone (#180)
  - Scenario: a temporary repository with the tests' `MANIFEST`; the agent is QA (`AGENTIC_WP=QA`).
  - Action: the hook receives each command of Annex A's "Refused" table as a Bash call.
  - Expected: exit 2; stderr holds `command blocked`, `Write or Edit` and the program's basename (`python3`, `node`, `sed`...). The same command with no owner exits 0.
  - Must not: pass because the text of a heredoc body or a quoted argument mentions an interpreter (those are the "Allowed" rows of AC-002); refuse only the three forms named in the issue.
  - Check: `test_cycle_g.py`, through `agentic.py hook` as in `test_outside_zone.py`. Fails on `main` (exit 0).
  - WP: WP-01

- AC-002 · Ordinary commands still pass
  - Scenario: as in AC-001.
  - Action: the hook receives each command of Annex A's "Allowed" table.
  - Expected: exit 0 for every one.
  - Must not: refuse a script run by name, a module run with `-m`, a version query, `sed` without `-i`, `pwsh -File`, a heredoc body or an echoed string that mentions an interpreter.
  - Check: `test_cycle_g.py`.
  - WP: WP-01

- AC-003 · A command that is exactly a manifest command still runs
  - Scenario: `dict(MANIFEST, verify={"lint": "pwsh -Command Invoke-ScriptAnalyzer -Path src"}, allow_bash=["Bash(python3 -m unittest:*)", "Bash(node -e 1)"])`; the agent is QA.
  - Action: the hook receives (a) `pwsh -Command Invoke-ScriptAnalyzer -Path src`, (b) the same followed by ` 2>&1 | tail -n 80`, (c) `node -e 1`, (d) `pwsh -Command Invoke-ScriptAnalyzer -Path qa`, (e) `pwsh -Command Invoke-ScriptAnalyzer -Path src; python3 -c 1`, (f) `node -e 2`.
  - Expected: exit 0 for (a), (b), (c); exit 2 with `command blocked` for (d), (e), (f). And `installer.INSTALL_BIN` names `inline_code`.
  - Must not: exempt a prefix of a manifest command, or a line that only starts with one.
  - Check: `test_cycle_g.py`.
  - WP: WP-01

- AC-004 · Docs and release 2.24.9
  - Scenario: the flow's own repository.
  - Action: read the release files; run `agentic.py quality`.
  - Expected: `plugin.json` version ≥ 2.24.9; `upgrade.NOTES` has `"2.24.9"` directly before `"2.24.8"` and its text names `180`; `docs/how-it-works.md` holds `sed -i` and `perl -i` (neither is in it today) and does not hold `2.24.9`; `test_acceptance_v222.py` pins no `"2.24.8"` beside `plugin[`; `agentic.py quality` exits 0.
  - Must not: leave the docs describing only redirections and heredocs.
  - Check: `test_cycle_g.py`, skipped outside the flow's repo.
  - WP: WP-02

### Work packages

#### WP-01 · The detection and the hook rule

- Wave: 1.
- Files: `.claude/bin/inline_code.py`, `.claude/bin/manifest_check.py`, `.claude/bin/guardrail.py`, `.claude/bin/installer.py`, `.claude/bin/test_inline_code.py`.
- Contracts: implements `inline_program`, `exact_commands`, `inline_refusal` and the call in `bash_rules`. Moves `words`, `is_code_flag`, `runs_code`, `CODE_SHELLS`, `FILE_FLAGS` from `manifest_check.py`. Consumes `shell_writes._strip_heredocs`, `shell_writes._segments`, `core.load_manifest`, `core.entities`, `core.ManifestError` (all existing).
- ACs: AC-001, AC-002, AC-003.
- Patterns to mirror:
  - `.claude/bin/shell_writes.py:22-55`: a pure entry point that never raises, walking segments, with a recursion into a shell's inner command (there `_ps_command`; here `bash -c` / `sh -c`).
  - `.claude/bin/manifest_check.py:60-88`: the program's basename without `.exe`, case-folded, and the flag scan.
  - `.claude/bin/guardrail.py:402-433`: how a rule loads the manifest and calls `block`.
  - `.claude/bin/test_shell_writes.py:1-12`: the unit-test layout.
- Gotchas:
  - Join line continuations first (`command.replace("\\\n", " ")`, as `universal_checks` does at `guardrail.py:298`), then strip heredoc bodies (`_strip_heredocs`), then split (`_segments`). The heredoc operator is gone after stripping, so `python3 - <<EOF` becomes `python3 -` and `python3 <<EOF` becomes `python3`: both are the stdin form.
  - `shlex.split` of a segment can raise `ValueError` (an unclosed quote): `words` already falls back to `split()`.
  - The hook's import budget: `inline_code.py` must not import `manifest_check`, `brief`, `launch`, `installer`, `repo_scan` or `findings`, at module level or inside a function (`test_hook_path.py`, `test_lean_hook.py`).
  - The move keeps the five names' bodies and values unchanged; `manifest_check.py` drops their definitions and imports them back.
  - Input redirection `<` and output redirections are words of the segment after `words()`: drop every word from the first one that is or starts with `<`, `>`, `1>`, `2>` or `&>` before reading the flags, so `python3 x.py > out.txt` and `python3 < x.py` are read as `python3 x.py` and `python3` (the stdin form).
  - Leading `NAME=value` words and the wrappers of Annex A are skipped before the program.
  - Shells (`bash`, `sh`, `zsh`, `dash`): a short-option word ending in `c` (`-c`, `-lc`, `-ec`) takes the next word as `<inner>`, and the detection runs on it; the inner segments are also compared with the exempt commands. A shell with no positional and no such flag, or with `-s`, reads its program from stdin: `<name> (stdin)`.
  - PowerShell: `runs_code(words)` already returns true for a bare `pwsh` and for `pwsh -NoProfile Invoke-Pester` (a positional runs code). Keep its answer; the label is `<program> -Command`.
  - The exemption compares each segment's words, so `<exact> 2>&1 | tail -n 80` passes (the pipe ends the segment; the redirection words are dropped as above) and `<exact>; python3 -c 1` does not.
  - `guardrail.py` must stay under 800 lines.
- Exact imports and APIs: in `inline_code.py`, `import re`, `import shlex`, `from shell_writes import _segments, _strip_heredocs`, `from core import ManifestError, entities, load_manifest` (with the `sys.path.insert` of `manifest_check.py:10` before them). In `manifest_check.py`, the import-back line of section 6. In `guardrail.py`, `from inline_code import inline_refusal  # noqa: E402`, next to the `shell_writes` import.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_inline_code.py`; `python3 -m unittest discover -s .claude/bin -p test_outside_zone.py`; `python3 -m unittest discover -s .claude/bin -p test_install.py`; `python3 -m unittest discover -s .claude/bin -p test_hook_path.py`; `python3 -m unittest discover -s .claude/bin -p test_lean_hook.py -k HookPathTests`; `python3 -m unittest discover -s .claude/bin -p test_code_runner_rules.py`; `python3 -m unittest discover -s .claude/bin -p test_manifest_check.py`; `python3 -m unittest discover -s .claude/bin -p test_cycle_g.py -k ac_001 -k ac_002 -k ac_003`; `python3 .claude/bin/agentic.py quality`.

#### WP-02 · Docs and release 2.24.9

- Wave: 2.
- Files: `docs/how-it-works.md`, `.claude-plugin/plugin.json`, `.claude/bin/upgrade.py`, `.claude/flow-budget.json`, `.claude/bin/test_acceptance_v222.py`.
- ACs: AC-004.
- Patterns to mirror: `.claude/bin/upgrade.py:156-162`.
- Gotchas:
  - `NOTES["2.24.9"]` goes directly above `"2.24.8"`.
  - Old versions in acceptance files are written split (`"2.24." + "8"`).
  - Measure the budget last with `test_lean.code_lines(root)` and `prompt_bytes(root)`, then run `agentic.py flow-history` in the last commit.
  - The docs sentence: after the shell-write paragraph's first sentence at `docs/how-it-works.md:253`. It says the hook also refuses inline code (`python -c`, a program on stdin, `node -e`, `deno eval`, `ruby`/`perl -e`, `php -r`, `pwsh -Command`) and in-place edits (`sed -i`, `perl -i`), unless the line is exactly a manifest command.
- Validation (by hand; no agent runs this plan): `python3 -m unittest discover -s .claude/bin -p "test_*.py"`; `python3 -m unittest discover -s acceptance`; `python3 -m unittest discover -s qa`; `node .claude/bin/test_workflow.mjs`; `python3 .claude/bin/agentic.py quality`.

```json wp-manifest
{
  "maintainer": true,
  "stack": ["python"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(node .claude/bin/test_workflow.mjs)", "Bash(python3 .claude/bin/agentic.py quality)"],
  "acceptance": {"files": [".claude/bin/test_cycle_g.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_g.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": ["docs/assets/"], "codemap": null},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [], "files": [".claude/bin/inline_code.py", ".claude/bin/manifest_check.py", ".claude/bin/guardrail.py", ".claude/bin/installer.py", ".claude/bin/test_inline_code.py"],
     "acs": ["AC-001", "AC-002", "AC-003"], "mirror": [".claude/bin/shell_writes.py:22-55", ".claude/bin/manifest_check.py:60-88", ".claude/bin/guardrail.py:402-433", ".claude/bin/test_shell_writes.py:1-12"]},
    {"id": "WP-02", "wave": 2, "depends_on": ["WP-01"], "files": ["docs/how-it-works.md", ".claude-plugin/plugin.json", ".claude/bin/upgrade.py", ".claude/flow-budget.json", ".claude/bin/test_acceptance_v222.py"],
     "acs": ["AC-004"], "mirror": [".claude/bin/upgrade.py:156-162"]}
  ]
}
```

## 9. Test strategy

- Unit: `test_inline_code.py` (WP-01), every row of Annex A against `inline_program`, plus `exact_commands` on a manifest with each kind of command.
- Acceptance: `test_cycle_g.py`, written first, through the hook; AC-001 and AC-003 (d)-(f) fail on `main`.
- The plan is executed by hand (`"maintainer": true`). The new tests also run with `.claude/rules` moved away, as in a CI clone.

## 10. Decisions

| Decision | Discarded | Why |
|---|---|---|
| Refuse inline interpreters for agents with a zone (user's choice) | Drop the rule against scripted edits | The doc-updater's rule already forbids it; the article on harness engineering argues for moving written rules into checks |
| The wide list: Python, Node, Deno, Bun, Ruby, Perl, PHP, PowerShell, followed inside `bash -c` (user's choice) | Only the three forms of the issue | Any of them edits a file the same way; `bash -c` would otherwise wrap them |
| `sed -i` and `perl -i` refused with the same message (user's choice) | Treat them as writes checked against the zone | The doc-updater's rule already names `sed -i`; Edit leaves a reviewable call |
| An exact manifest command is exempt (user's choice) | No exception | PowerShell projects may declare `-Command` lines exactly (`powershell.md:51`); the person chose them |
| Read-only inline use is refused too | Allow `python3 -c "print(...)"` | Whether inline code writes cannot be read from its text; Read, Grep or a script file serve the same need |
| A new module `inline_code.py` | Inside `guardrail.py` or `shell_writes.py` | `guardrail.py` is at 781 of 800 lines; `shell_writes.py` is documented as importing nothing of the flow, and this needs `core` |
| Move `words` and `runs_code` out of `manifest_check.py` into `inline_code.py` (found by the plan review) | Import `manifest_check` from the hook, even lazily | `manifest_check` loads `brief`; the hook's import budget (design 0025) forbids both on every Bash call |
| Import the private `_segments` and `_strip_heredocs` | Copy them, or make them public | `shell_writes.py` is not in a package's files; a copy would drift. Noted for a later rename |
| No change to the agents' prompts | A line in each agent | The refusal message itself names Write, Edit, Read and Grep; prompt bytes stay unchanged |
| Version 2.24.9 | 2.25.0 | A fix |

## 11. Risks and open questions

- The rule is text matching, like the rest of the hook's Bash rules: a determined agent can still hide code (an unknown wrapper, a script written then run). `close-stage` stays the second line of defence for writes outside the zone.
- QA and the reviewers lose `python3 -c` for quick probes; they keep Read, Grep and script files (QA in `qa/`). Not measured how often they used it.
- `test_lean`'s budget check is red between wave 1 and WP-02.
- Rollback: install 2.24.8.

## Annex A · Detection table

Program families (basename, lower-cased, `.exe` removed):

| Family | Names | Inline when (label) |
|---|---|---|
| Python | `python`, `python3`, `python3.N`, `py`, `pypy`, `pypy3` | a short-option word before the first positional or `-m` that ends in `c` (`-c`, `-Sc`) → `<name> -c`; the first positional is `-`, or there is no positional, no `-m`, no `-c` and no `-V`/`--version`/`-h`/`--help` → `<name> (stdin)` |
| Node | `node`, `bun` | `-e`, `--eval`, `-p`, `--print`, `-pe` → `<name> -e`; the stdin form → `<name> (stdin)` |
| Deno | `deno` | the first positional is `eval` → `deno eval` |
| Ruby | `ruby` | `-e` → `ruby -e` |
| Perl | `perl` | read only option clusters made of flag letters (a word starting `-I`, `-M`, `-m`, `-x`, `-C` or `-d:` is a value-taking option and is skipped, so `perl -Ilib -Mstrict x.pl` runs a script): holding `i` → `perl -i` (checked first); holding `e` or `E` → `perl -e` |
| PHP | `php` | `-r` → `php -r` |
| PowerShell | `powershell`, `pwsh` | `inline_code.runs_code(words)`, except a segment whose only other words are info flags (`-v`, `--version`, `-Version`, `-h`, `-?`, `--help`) → `<name> -Command` |
| sed | `sed` | a word `--in-place` or `--in-place=...`, or a word matching `^-[A-Za-z]*i` → `sed -i` |
| Shells | `bash`, `sh`, `zsh`, `dash` | a short-option word ending in `c` (`-c`, `-lc`): the detection runs on the next word; the stdin form or `-s` → `<name> (stdin)` |

Skipped before the program: words `NAME=value`, and the wrappers `env` (with its `NAME=value` words and options), `exec`, `time`, `nohup` (with their options), `timeout` (with its options and its first positional, the duration) and `command` (with its options; `command -v` and `command -V` only query a name, so that segment runs nothing).

The stdin form (no positional, no inline flag, no info flag; or the positional `-`) applies to Python, `node`, `bun`, `ruby`, `perl`, `php` and the shells. Info flags: `-V`, `-v`, `--version`, `-h`, `--help`.

Refused (AC-001; agent QA):

| Command | Label |
|---|---|
| `python3 -c "open('README.md','w').write('x')"` | `python3 -c` |
| `python -c 'print(1)'` | `python -c` |
| `/usr/bin/python3.12 -c 1` | `python3.12 -c` |
| `python3 -Sc 1` | `python3 -c` |
| `py -3 -c 1` | `py -c` |
| `python3 - <<'EOF'`↵`print(1)`↵`EOF` | `python3 (stdin)` |
| `python3 <<EOF`↵`print(1)`↵`EOF` | `python3 (stdin)` |
| `cat t.py \| python3` | `python3 (stdin)` |
| `node -e "require('fs').writeFileSync('README.md','x')"` | `node -e` |
| `node --eval 1` | `node -e` |
| `node -p 1` | `node -e` |
| `deno eval 1` | `deno eval` |
| `ruby -e 1` | `ruby -e` |
| `perl -e 1` | `perl -e` |
| `perl -pi -e 's/a/b/' README.md` | `perl -i` |
| `php -r 1` | `php -r` |
| `pwsh -Command "Get-Date"` | `pwsh -Command` |
| `powershell -NoProfile -EncodedCommand AAAA` | `powershell -Command` |
| `sed -i 's/a/b/' README.md` | `sed -i` |
| `sed -i.bak 's/a/b/' README.md` | `sed -i` |
| `sed --in-place 's/a/b/' README.md` | `sed -i` |
| `sed -Ei 's/a/b/' README.md` | `sed -i` |
| `bash -c "python3 -c 1"` | `python3 -c` |
| `sh -c 'node -e 1'` | `node -e` |
| `bash -lc "python3 -c 1"` | `python3 -c` |
| `bash <<'EOF'`↵`python3 -c 1`↵`EOF` | `bash (stdin)` |
| `cat run.sh \| sh` | `sh (stdin)` |
| `bash -s` | `bash (stdin)` |
| `cat t.rb \| ruby` | `ruby (stdin)` |
| `cat t.pl \| perl` | `perl (stdin)` |
| `cd src && python3 -c 1` | `python3 -c` |
| `X=1 python3 -c 1` | `python3 -c` |
| `env X=1 python3 -c 1` | `python3 -c` |
| `timeout 5 python3 -c 1` | `python3 -c` |
| `python3 \`↵`-c 1` | `python3 -c` |
| `python3 -m unittest -q 2>&1 \| tail -n 80; python3 -c 1` | `python3 -c` |

Allowed (AC-002; agent QA):

| Command |
|---|
| `python3 -m unittest -q 2>&1 \| tail -n 80` |
| `python3 .claude/bin/agentic.py acceptance` |
| `python3 qa/probe.py > .agentic-tmp/out.txt` |
| `node .claude/bin/test_workflow.mjs` |
| `python3 --version` |
| `node --version` |
| `pwsh -NoProfile -File build/Invoke-Tests.ps1 -Path qa` |
| `sed -n '1,20p' README.md` |
| `grep -c x README.md` |
| `cat > qa/t.py <<'EOF'`↵`import subprocess; subprocess.run(["python3", "-c", "1"])`↵`python3 -c 1`↵`EOF` |
| `echo "python3 -c 1"` |
| `sh -c "echo hi"` |
| `bash qa/run.sh` |
| `command -v python3` |
| `bash --version` |
| `pwsh --version` |
| `perl -Ilib -Mstrict qa/x.pl` |

## Annex B · Additions from the code review

A clean-context review of the implementation found realistic gaps; they were closed in WP-01 and are pinned in `test_inline_code.py`:

- Shell keywords that start a segment (`do`, `then`, `else`, `elif`, `if`, `while`, `until`, `!`, `{`, `}`) are skipped like `NAME=value`, so `for f in ...; do sed -i ...; done` is refused.
- Wrapper options that take a value (`timeout -k/-s`, `env -u/-C/-S`, `exec -a`, `nice -n`, `xargs -I/-n/-L/-P/-d/-E/-s/-a`) skip their value; `xargs`, `nice`, `stdbuf`, `uv run` and `poetry run` are wrappers too.
- Redirections are dropped word by word (an operator alone takes the next word as its target) and reading goes on after them, so extra words after a redirection break the exemption and `sed 2>/dev/null -i ...` is refused.
- Python reads option clusters: a `c` before a value letter (`W`, `X`, `Q`) or `m` is inline (`-c"code" arg`, `-Sc1 x`); `-Wonce x.py` runs a script. Ruby reads clusters like Perl (`-we`, `-i.bak -pe`).
- `node --test` / `--run` and `python3 -VV` are not the stdin form; `pwsh x.ps1` (a script named first) is not `-Command`.
- Shell clusters ending in `o`/`O` take a value (`-euo pipefail`); `ksh` and `fish` are shells; `awk`/`gawk -i inplace` is an in-place edit.
- A top-level `allow_bash` that is not a list gives no exemptions instead of an error.

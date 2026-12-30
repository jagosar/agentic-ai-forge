# Architecture: the guard fails closed, and four things an agent could do past it are refused (guardrails, lot 1; agentic-flow 2.51.1)
Type: fix · Size: standard

Executed by hand by the maintainer, tests first: each test of `.claude/bin/test_cycle_zzzk.py` that tells the new behaviour fails on main 50d3e4e. Written with Fable 5.2, the model the user confirmed.

## 1. Goal
A review of 2.49 found five ways past the guard. Each was checked on main 50d3e4e before this plan:
1. **The launcher fails open.** `hook.py` runs `agentic.py hook` with nothing around it: a guard that cannot load (a syntax error, a missing module, no `agentic.py`) ends with 1, and Claude Code lets the call through. Read in the code, not run.
2. **An agent with a zone can delete or replace files outside it through the shell, the guard's own included.** Run: deleting `guardrail.py`, emptying the claims file, linking over a module, `dd` with `of=`, `install` and deleting `./.git/index.lock` all pass.
3. **`agentic.py stop` ends whatever process has the pid** that the ledger holds, which may be another program by then. Read.
4. **The gatekeeper may run any command.** Run: a recursive delete of `src` and a download piped to a shell pass; the rule is only in its Markdown.
5. **Few commands that change dependencies are refused.** Run: `npm update`, `go mod tidy`, `cargo install`, `bundle install`, `composer require`, `dotnet add package`, `pipx install` and `poetry update` pass.

Reproduction: on main 50d3e4e, the hook called as `test_agentic.Repo.hook` calls it, with a Bash payload. For the agent of WP-01 it exits 0, where 2 is a refusal, for a delete of `.claude/bin/guardrail.py`, for `truncate` on the claims file, for a forced link and `dd` over a module of the guard, for a delete of `./.git/index.lock`, for a delete of `README.md`, and for each dependency command of point 5; it exits 2 for the same delete written `.git/index.lock`, and for `npm install x`. With `agent_type` `gatekeeper` and no claim it exits 0 for a recursive delete of `src`. Points 1 and 3 were read in the code, not run.

This lot closes the five. It is the first of three: the second holds the six defects of correctness, and the third moves the flow out of the working tree, which is what really keeps an agent from the code that judges it.

## 2. Scope

### Included
- `hook.py`: an agent's call is refused when its guard cannot be run or ends in any way but 0 or 2.
- For an agent with a zone: nothing but a read, or `agentic.py`, names a path under `.claude/` or `.git/`; more commands count as writes; a destructive command whose target cannot be read is refused.
- `stop` ends a process only when it is still the one the ledger launched.
- The gatekeeper runs `agentic.py` and nothing else.
- The commands that change dependencies, by language pack, with a test that no pack lacks them.

### Excluded (non-goals)
- A program that writes through code the guard cannot see (a script of the project): the third lot.
- The six defects of correctness, and the skip markers and protected configuration by language pack: the second lot.
- The main thread: a person's own session is never blocked by a broken guard, or they could not repair it.

## 3. Stack
Python 3.9+, standard library only. Tests: `unittest`. No new dependency.

## 4. Repository structure
```
.claude/bin/hook.py                  maintainer  the launcher fails closed: no package may own it, so it is edited by hand with WP-01
.claude/bin/shell_guard.py           WP-01  new: protected paths, blind targets, the gatekeeper's command
.claude/bin/shell_lex.py             WP-01  new: a command cut into words as the shell does it
.claude/bin/lang_packs.py            WP-01  new: what each language pack declares; here, its dependency commands
.claude/bin/shell_writes.py          WP-01  how a command is read; more commands that write
.claude/bin/inline_code.py           WP-01  takes _unwrapped from shell_writes
.claude/bin/guardrail.py             WP-01  asks them; loses its two dependency patterns, and `commit_skips_hooks` to shell_guard
.claude/bin/compat.py                WP-01  process_mark
.claude/bin/launch.py                WP-01  the mark goes in the ledger
.claude/bin/core.py                  WP-01  stop
.claude/bin/stop_reasons.py          WP-01  the new refusals are the hook's
.claude/bin/test_cycle_zzz.py        WP-01  its running entry gets the mark of its process
.claude/bin/test_outside_zone.py     WP-01  the sources of mv are targets too
.claude/bin/installer.py             WP-01  INSTALL_BIN
.claude/agents/gatekeeper.md         WP-02  the hook holds it to its rule
docs/how-it-works.md                 WP-02
.claude/bin/upgrade_notes.py         WP-02  notes of 2.51.1
.claude-plugin/plugin.json           WP-02  2.51.1
.claude/flow-budget.json             WP-02  measured last
.claude/bin/test_cycle_zzzk.py       AT
.claude/flow-history.json            maintainer (last commit)
docs/architecture/0127-closed-guard.md      maintainer (archive copy), with its row in docs/architecture/README.md
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| The launcher | `.claude/bin/hook.py:129-142`, `.claude/bin/hook.py:108-126` | it reads the payload, picks the root and runs `agentic.py hook` with `runpy`; only the choice of root is guarded | read |
| The guard's own exit | `.claude/bin/guardrail.py:783-797`, `.claude/bin/guardrail.py:155-157` | 0, or 2 with a text; an error blocks an agent and warns the main thread | read |
| Who is an agent | `.claude/bin/guardrail.py:481-501` | `agent_id` in the payload, or `AGENTIC_WP` in the environment | read |
| The Bash rules of a zone | `.claude/bin/guardrail.py:415-424`, `.claude/bin/guardrail.py:426-449` | `FORBIDDEN_BASH` first, then the targets that `write_targets` gives, each judged by the zone | read |
| The commands that write | `.claude/bin/shell_writes.py:144-160`, `.claude/bin/shell_writes.py:33-57` | redirections, tee, touch, cp, mv and PowerShell's; a target with a dollar, a backquote, a star, a tilde or a percent is skipped | read |
| A part that only reads | `.claude/bin/shell_writes.py:260-276`, `.claude/bin/shell_writes.py:254-257` | by program; `find` without its writing options, `git` by subcommand | read |
| Inline programs | `.claude/bin/inline_code.py:112-119`, `.claude/bin/inline_code.py:151-172` | an interpreter given its program on the command line is refused to a zone already; `_unwrapped` takes `env`, `timeout`, `xargs` and the shell's words off a part | read |
| The gatekeeper's commands | `.claude/workflows/agentic-implement.js:33`, `.claude/bin/gate_guard.py:26-28` | `python3 .claude/bin/agentic.py ...`, or a `cd` to the quoted root and `&&` before it; their arguments use letters, digits, spaces and `,-./:=@+` (measured over the conformance scenarios) | read |
| The agents' processes | `.claude/bin/launch.py:225-272`, `.claude/bin/core.py:618-632`, `.claude/bin/compat.py:103-113` | the ledger keeps the pid; `stop` kills its group | read |
| The language packs | `.claude/bin/manifest_check.py:476-477` | one Markdown file of `.claude/rules-library/` for each; `common.md` is none | read |
| Sizes | `.claude/bin/guardrail.py:1`, `.claude/bin/launch.py:1` | 797 and 800 lines of 800: `guardrail.py` loses lines, `launch.py` gains none | read |
| Tests that pin what passes today | `.claude/bin/test_agentic.py:1307-1316`, `.claude/bin/test_cycle_g.py:62-70`, `.claude/bin/test_cycle_g.py:99-107`, `.claude/bin/test_cycle_zzz.py:153-168` | a `unittest` run over `.claude/bin` and `node .claude/bin/test_workflow.mjs` exit 0; `sed -i` gets the text of `inline_refusal`; `stop` kills a running entry that has a pid and no mark: that last test changes. `.claude/bin/test_outside_zone.py:63-67` keeps its redirection to a variable, and its line 87 gains the source of `mv` | read |
| The hook's refusals, for the feedback report | `.claude/bin/stop_reasons.py:14-18` | `HOOK_REFUSED_RE` knows them by their words | read |
| The hook loads little | `.claude/bin/test_lean_hook.py:27-28` | it may not import `launch`, `installer`, `manifest_check`, `repo_scan`, `brief` nor `findings` | read |

## 5. Data model
- A ledger entry of a fallback agent gains `mark`: what `compat.process_mark` gave for its pid when it started, or null.
- `lang_packs.PACKS`: `{pack: {"dependencies": (pattern, ...)}}`, one entry for each file of `.claude/rules-library/` but `common.md`.

## 6. Contracts between modules
```python
# .claude/bin/hook.py
def restricted(raw, env):
    """Whether the call is an agent's: AGENTIC_WP is set, or the payload is JSON with an agent_id."""

# .claude/bin/shell_guard.py   (imports core, shell_writes and the standard library)
def protected_refusal(command, cwd):
    """The refusal, or None, for a command that names a path under .claude/ or .git/ and is neither a read nor agentic.py."""
def blind_refusal(command):
    """The refusal, or None, for a destructive command whose target cannot be read."""
def gate_refusal(command):
    """The refusal, or None, for a gatekeeper's command that is not exactly one agentic.py call."""

# .claude/bin/lang_packs.py   (imports nothing of the flow)
PACKS = {...}
def dependency_pack(command):
    """The pack whose dependency command this is, or None."""

# .claude/bin/compat.py
def process_mark(pid):
    """Something that tells this process from any later one with the same pid, or None when it cannot be read."""
```

**The launcher.** `main` runs the guard inside a `try`. For a call that is `restricted`:
- an exit of the guard that is neither 0 nor 2 becomes 2, with `[agentic hook.py] the guard ended with <code>, blocked for safety`;
- any other exception, a `SyntaxError` and a missing `agentic.py` included, becomes 2, with `[agentic hook.py] the guard could not run, blocked for safety: <type>: <text>`;
- a guard that returns without deciding, as an empty `agentic.py` does, becomes 2 with the first text: a whole guard always exits.

For the main thread nothing changes: the error is shown and the call goes on. So `agentic.py`'s refusal for a drifted root, which ends with 1, blocks an agent too.

**How a command is read** (`shell_writes.parts(command)`, which gives each part's program and words, for the three checks below and for `write_targets`; `inline_code._unwrapped`, which already takes the wrappers off, moves there and `inline_code` imports it). A backslash at the end of a line joins it to the next. The command is cut into parts as `shell_writes` cuts it, heredoc bodies left out. The string that `bash`, `sh` or `zsh` gets after `-c` is read as a command of its own, as PowerShell's `-Command` already is. The program of a part is its first word after the shell's own words (`do`, `then`, `else`, `!`, `time`, an opening brace or parenthesis) and after what only wraps it (`env`, `NAME=value`, `command`, `nice`, `timeout` and its time, `sudo`, `xargs` and its options), by its base name: `/bin/rm` is `rm`. A `for NAME in words` header is a reader of its words. A word cannot be resolved when it holds a dollar, a backquote, a star, a question mark, a tilde, a bracket or a brace; the variables `PWD` and `CLAUDE_PROJECT_DIR` are read as the directory they are, in a `cd` too. An option may carry its value after `=` or joined to its letter (`--output=x`, `-ox`).

**What the review of the code added.** The first version cut a command with rules of its own, and a here-string, a heredoc that expands, `>&` or an escaped quote hid what came after. `shell_lex.py` now cuts it as the shell does, and keeps what the quotes protect: `rm 'a/[id]/x'` names one file, and a quoted expression is no wildcard. Also:
- the manifest's exact commands are not judged for protected or blind paths nor for dependencies, and the value of any option with `exclude` or `ignore` in its name names no path;
- a command that deletes, moves or replaces a link is judged by where the link is, not by what it points to (`shell_writes.targets`), and one that deletes or moves a folder that holds the plan, the decision archive or the code map is refused;
- the variable of a `for` over a path of the flow is that path; the archive `tar -c` writes and what `curl -O` or a plain `wget` saves are targets;
- `find -exec` is judged by the files its command names, and by the starting folders only when it changes what it finds, in place too;
- `stop` keeps an entry running, and ends with 1, when the process is alive and cannot be told apart: closing it would leave an agent that nothing stops. Named (`stop WP-01`), its entry closes;
- where the mark takes another program (`ps`, PowerShell), it is read aside: the agent waits for its prompt no longer than before.

**Protected paths** (`protected_refusal`, asked by `bash_rules` before `FORBIDDEN_BASH`, so for every agent with a zone). A part names a protected path when one of its words, without quotes, after a `NAME=` or an option's `=`:
- is `.claude` or `.git`, or lies under one of them, once resolved from `cwd` and the `cd` commands before it; or
- cannot be resolved and has a component that is `.claude` or `.git`, or that could be one of them through its wildcard (`.claud?`, `.gi*`). A wildcard at the start of a component matches no name that starts with a dot, as in a shell: `src/*` and `build/*` name neither.

The paths are those of the repository's root, so a worktree under `.claude/worktrees/` is not protected from itself.

A word that only leaves a path out of a search does not name it: the value of `--exclude` or `--exclude-dir`, what follows `-path` or `-name` in a `find`, and a `-g` of `rg` that starts with `!`. A part that names a path under `.git` is refused, whatever its program: git's own commands never name it. A part that names one under `.claude` is let through only when its program is one of:
- a reader that writes nothing whatever its options: `cat`, `head`, `tail`, `grep`, `ls`, `wc`, `stat`, `du`, `diff`, `more`, `cut`, `jq`, `test`, `[`, `[[`, `cd`, a `for` header, and `find` with none of its actions (`-delete`, `-exec`, `-execdir`, `-ok`, `-okdir`, `-fprint`, `-fprintf`, `-fls`);
- `git` with `status`, `diff`, `log`, `show` or `blame`, and no `--output`;
- `agentic.py` run as the flow's commands are: `python` or `python3` and the path of `.claude/bin/agentic.py`, relative or absolute, quoted or not;
- a test runner over the flow's own files, which the tests of today need: `python3` with `-m unittest` or `-m pytest`, `python3` or `node` with a script file that is itself under `.claude/`.

A redirection whose target is protected is refused whatever the program. The pattern of `FORBIDDEN_BASH` for a plain `.git/` stays. The text: `<owner>: command blocked, nothing but the flow touches .claude/ and .git/: read .claude/ with cat or grep, and run agentic.py`.

**More writes** (`shell_writes._command_targets`):
- `rm`, `rmdir` and `unlink`: every plain argument; `truncate`: the same, without the values of `-s` and `-r`;
- `mv`: its sources too, which it removes; `cp`, `ln`, `install` and `rsync`: the last argument, or the value of `-t`;
- `dd`: the value of `of=`; `tar` that extracts (`-x`): the value of `-C` or `--directory`, as a folder, or the directory it is in when it has none;
- `curl`: the value of `-o` or `--output`; `wget`: that of `-O`; `sort`: that of `-o`;
- `chmod` and `chown`: what follows the mode or the owner;
- `find` with `-delete` or an `-exec` of one of these programs: its starting paths, as folders;
- PowerShell's `Remove-Item`, `Clear-Content` and `Rename-Item`.

`sed` and `perl` with `-i` stay with `inline_refusal`, which refuses them to a zone already, with its own text. `shell_write_rule` judges the targets as it does a redirection: inside the zone, ignored, a report or scratch. A target is judged as written and, when it is no file on the disk, with a final slash too, so that a zone or an ignored pattern written `src/b/` holds `src/b`, there or not. A target that is the repository's root, or a folder that holds it, is refused: `shell_write_rule` skips what lies outside the root, and that is not outside. `patch` is refused as a blind target: what it writes is in its input.

**Blind targets** (`blind_refusal`, in `bash_rules`). For the programs of "More writes" and for `tee`, a target that cannot be resolved is refused; so is `xargs` before one of them, whose targets come from its input, and a relative target after a `cd` whose own target cannot be resolved. A redirection to a variable passes, as today: QA's and the agents' scratch files are written so. Not when the target starts with `/tmp/`, with the variable `TMPDIR` and a slash, or with `.agentic-tmp/`, and has no `..`. The text: `<owner>: command blocked, the guard cannot read what <program> would change (<target>): name the files`.

**The gatekeeper** (`gate_refusal`, asked by `guard` for a call whose `agent_type` is `gatekeeper`, before anything lets it through). A Bash command, with a backslash at the end of a line joined, must be `python3 .claude/bin/agentic.py` and arguments of letters, digits and `,-./:=@+_`, with at most a `cd` to one path, quoted or not, and `&&` before it. Reading, with `cat` or `tail`, the `.output` file of a command that the harness moved to the background passes too. Else: `gatekeeper: only an agentic.py command, in one call`. A gatekeeper's call of a tool that writes (`shell_writes.FILE_TOOLS`) is refused with the same text.

**`stop`.** `run_agent` stores `mark=compat.process_mark(proc.pid)`. `stop` kills only when the entry has a mark and `process_mark(pid)` still gives it. Else it marks the entry stopped, as today, and prints `<id>: pid <n> is no longer that agent, or cannot be told: not killed`. An entry with no pid, a workflow's, keeps today's text. `process_mark`: on Linux the start time in `/proc/<pid>/stat`, read after the last closing parenthesis; on other POSIX systems what `ps` gives for `lstart` of that pid, run with `LC_ALL=C` and `TZ=UTC`; on Windows the ticks of the start time that PowerShell's `Get-Process` gives; None for an error, an empty answer or five seconds without one.

**Dependencies.** `PACKS[pack]["dependencies"]` holds patterns over a command's text. `bash_rules` refuses a match as today (`dependencies cannot be changed (section 3)`), for every pack, whatever the plan's stack. At least:

| Pack | Refused |
|---|---|
| typescript | `npm`, `pnpm`, `yarn`, `bun` with `install`, `i`, `add`, `remove`, `uninstall`, `rm`, `ci`, `update`, `upgrade`, `up`, `link`, `dedupe`; a bare `yarn` |
| python | `pip install`, `pip uninstall`, `uv pip install`, `uv add`, `uv remove`, `uv sync`, `uv lock`; `poetry` with `add`, `install`, `update`, `remove`, `lock`; `pipx install`, `pdm add`, `conda install` |
| go | `go get`, `go install`; `go mod` with `tidy`, `download`, `vendor`, `edit` |
| rust | `cargo` with `add`, `remove`, `install`, `update` |
| ruby | `bundle` with `install`, `add`, `update`, `remove`; `gem install` |
| php | `composer` with `require`, `install`, `update`, `remove` |
| csharp | `dotnet add` and `dotnet remove` with `package`, with or without a project between them, `dotnet restore`, `dotnet tool install`, `nuget install` |
| java, kotlin | `mvn` with `dependency:get` or `dependency:resolve`; `gradle` or `gradlew` with `--refresh-dependencies` or `--write-locks` |
| swift | `swift package` with `update`, `resolve`, `add-dependency`; `pod install`, `pod update` |
| powershell | `Install-Module`, `Update-Module`, `Install-Package`, `Install-PSResource` |

## 7. Conventions
The repository's own. When a control cannot judge, it refuses an agent and lets a person through.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-013 · The launcher fails closed
  - Scenario: a copy of the flow in a temporary repository, and a payload with an `agent_id`.
  - Action: run `hook.py` with `guardrail.py` holding a syntax error, missing, with `agentic.py` missing or empty, and with a guard that ends with 1; the same with `AGENTIC_WP` and no `agent_id`; the same for the main thread; and with the guard whole.
  - Expected: 2 and `blocked for safety` for the agent; for the main thread, not 2; whole, what the guard decides.
  - Must not: block the main thread; turn the guard's 0 into 2.
  - Check: `.claude/bin/test_cycle_zzzk.py`
  - WP: WP-01

- AC-014 · Nothing but a read or the flow touches `.claude/` and `.git/`
  - Action: the hook, for an agent with a zone, with a delete, `truncate`, a forced link, `dd`, `install`, `mv`, `chmod`, and a shell given its command, each on a path under `.claude/` or `.git/` written plain, with `./`, absolute, with the variable `PWD` in both its forms, quoted in halves, after a `cd` into the folder, and with a glob; and with `cat`, `grep`, `ls`, `git status`, `git diff` of a path under `.claude/`, `python3 .claude/bin/agentic.py acceptance`, a brief read with `cat` and piped to `head -n 5`, the same inside a `for` loop, a `unittest` run with `-s .claude/bin`, and `node .claude/bin/test_workflow.mjs`; then `cat` and `agentic.py` with a redirection into `.claude/`, plain and through the variable `PWD`; `git diff` with `--output` there, `uniq` with two files, `find` with an action, `env`, `rm` by its absolute path and `xargs` before a delete, `sort` with `-o`, `cp` to `.claud?/bin/x`, a delete after a backslash and a new line, `python3` with `-m zipfile`, and `python3` with a script of the agent's zone and a path under `.claude/` as its argument.
  - Expected: 2 for the first, with `nothing but the flow touches`; 0 for the reads of `.claude/`, `agentic.py` and the two test runs; 2 for the last group. A `grep` with `--exclude-dir=.git`, a `find` that leaves `./.git/*` out, and a linter run on `src/*` pass. A `cat` of the HEAD file of git's folder is refused, written plain or with `./`; so are `tree` and `less` with `-o`, `rg` with `--pre` and `file` with `-C` on a path under `.claude/`.
  - And: in a worktree under `.claude/worktrees/x`, a write inside the zone passes.
  - Must not: refuse a command for a path that only looks like them, such as the ignore file of git, the folder `.github/` or `.claude-plugin/`.
  - Check: `.claude/bin/test_cycle_zzzk.py`
  - WP: WP-01

- AC-015 · More commands are writes, and a blind one is refused
  - Action: for the agents that own `src/a.py` and `tests/test_a.py`, and the folder `src/b/`, each command of section 6, "More writes", on `other/x`, a recursive delete of a folder of its zone and of an ignored one, written without their slash, `truncate -s 0` on `src/a.py`, `mv` of a file of another zone to `/tmp/`, `tar` that creates an archive with `-C other`, `find other -delete`, a recursive delete of `..` and of the root by its absolute path, a delete of `other/x` after a `cd` to a variable, and `rm` on a file of no zone, at the root, and on `src/a.py`; `patch`; then `rm` on a variable, on `build/*`, on `/tmp/` with a variable and `..`, `cp` to a variable, `xargs rm`; a redirection to a variable; and `rm` on a path under `/tmp/` with a variable, on one under `TMPDIR`, and on `.agentic-tmp/*.log`.
  - Expected: 2 for each outside the zone, for `patch`, for the `mv`, for the `find` and for the three that reach the root or past an unknown `cd`; 0 for `src/a.py`, the two folders, whether they exist or not, the `truncate` and the `tar` that creates; 2 with `cannot read what` for the five blind ones; 0 for the redirection and for the three under a scratch place.
  - Must not: refuse a write inside the zone.
  - Check: `.claude/bin/test_cycle_zzzk.py`
  - WP: WP-01

- AC-016 · The gatekeeper runs only the flow
  - Action: the hook with `agent_type` `gatekeeper` and: each gate command of the conformance scenarios, plain and after the `cd` to the root; then a recursive delete, a download piped to a shell, an `agentic.py` command followed by another command after `;`, after `&&`, after a pipe, with a command substitution, with a redirection, with a second line, `python3 other.py`, and a `Write` call.
  - Expected: 0 for the first; 2 with `only an agentic.py command` for the others.
  - Must not: judge the main thread or another agent by it.
  - Check: `.claude/bin/test_cycle_zzzk.py`
  - WP: WP-01

- AC-017 · `stop` kills only its own
  - Action: `stop` with a running entry whose mark is that of a live child of the test; with a mark that is another one; with none; with a pid that is gone.
  - Expected: the child ends in the first; in the others no signal is sent, the entry is `stopped` and the output says `not killed`. `process_mark` of a live process is the same twice, differs from another process's, and is None for a pid that is gone.
  - Must not: signal a process whose mark differs.
  - Check: `.claude/bin/test_cycle_zzzk.py`
  - WP: WP-01

- AC-018 · Dependencies, by pack
  - Action: the hook for an agent with a zone, with every command of the table of section 6, and with `npm test`, `go test ./...`, `cargo build`, `dotnet test`, `bundle exec rspec`, `composer test`, `pip --version`, `go mod verify`.
  - Expected: 2 with `dependencies cannot be changed` for the first; 0 for the second. `PACKS` has a key for each pack of `.claude/rules-library/`, each with at least one pattern, and no other key. `INSTALL_BIN` has `shell_guard` and `lang_packs`, and `HOOK_REFUSED_RE` matches the texts of section 6.
  - Must not: refuse a command that only builds or tests.
  - Check: `.claude/bin/test_cycle_zzzk.py`
  - WP: WP-01

- AC-019 · Release
  - Action: read the repository's files; `agentic.py version-check`.
  - Expected: `NOTES["2.51.1"]` has only `fix:` notes, which name the launcher, `.claude/`, `stop`, the gatekeeper and the dependencies; `gatekeeper.md` says that the hook refuses anything else; the guide names the launcher, the protected paths, the blind targets and the mark of `stop`.
  - Must not: leave `plugin.json` at another version.
  - Check: `.claude/bin/test_cycle_zzzk.py`, marked `FLOW_REPO_ONLY`; `version-check`.
  - WP: WP-02

### Work packages

#### WP-01 · The guard
- Wave: 1. Files: section 4. ACs: AC-013 to AC-018.
- Patterns to mirror: `.claude/bin/gate_guard.py:26-28`, `.claude/bin/shell_writes.py:144-160`.
- Gotchas:
  - `hook.py` imports nothing of the flow, and must still run when every other file is broken; `validate` lets no package own it, so the maintainer changes it with this package;
  - the hook's modules stay light (`test_lean_hook.py`): `shell_guard` and `lang_packs` import no more than `core` and `shell_writes`;
  - `guardrail.py` is at 797 lines of 800 and `launch.py` at 800: the dependency patterns leave `guardrail.py`, and `launch.py` gains the mark in a line it has;
  - `shlex` cannot split a part with a quote that does not close: such a part that holds `.claude` or `.git` is refused;
  - a `cd` whose target cannot be known makes every later relative path unknown: a word with `.claude` or `.git` as a component is then refused, and the others are left to the checks of today;
  - Python ends with 2 by itself when `hook.py` is missing, so that case already blocks;
  - `inline_refusal` runs after `shell_write_rule` and keeps its text for `sed -i`, which `test_cycle_g.py` pins;
  - on Windows there is no `ps`, and PowerShell may take a second: `process_mark` runs once for each agent, never in the hook.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_cycle_zzzk.py -k LauncherTests -k PathTests -k WriteTests -k GateTests -k StopTests -k PackTests`; the same with `-p` `test_guardrail.py`, `test_agentic.py`, `test_lean_hook.py` with `-k HookPathTests` (its `LeanTests` measure the budget, which WP-02 raises), `test_cycle_g.py`, `test_cycle_zzz.py`, `test_cycle_zzm.py`, `test_outside_zone.py`, `test_shell_writes.py`, `test_inline_code.py`, `test_cycle_zc.py`, `test_cycle_zzzc.py`, `test_cycle_zzzf.py` and `test_worktree_hook.py`, with no `-k`.

#### WP-02 · Texts and release
- Wave: 2, after WP-01: the budget is measured with both in place (`python3 -m unittest discover -s .claude/bin -p test_lean.py` prints each measure). Files: section 4. ACs: AC-019.
- Patterns to mirror: `.claude/bin/upgrade_notes.py:7-11`.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_cycle_zzzk.py -k ReleaseTests`; the same with `-p` `test_releases.py`, `test_lean.py`, `test_definitions.py` and `test_cycle_zzr.py`, with no `-k`; `python3 .claude/bin/agentic.py version-check`.

```json wp-manifest
{
  "maintainer": true,
  "flow_version": "2.51.0",
  "stack": ["python"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(python3 .claude/bin/agentic.py version-check)"],
  "acceptance": {"files": [".claude/bin/test_cycle_zzzk.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_zzzk.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": [], "codemap": null},
  "pins": {"literals": [], "untouched": [
    {"file": "acceptance/test_docs.py", "reason": "it only checks that the README links to how-it-works.md"},
    {"file": "bench/acceptance/test_acceptance_bench.py", "reason": "it reads the version from plugin.json, whatever it is"},
    {"file": "bench/test_bench.py", "reason": "it writes its own plugin.json"}]},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [],
     "files": [".claude/bin/shell_guard.py", ".claude/bin/shell_lex.py", ".claude/bin/lang_packs.py", ".claude/bin/shell_writes.py", ".claude/bin/inline_code.py",
               ".claude/bin/guardrail.py", ".claude/bin/compat.py", ".claude/bin/launch.py", ".claude/bin/core.py",
               ".claude/bin/installer.py", ".claude/bin/stop_reasons.py", ".claude/bin/test_cycle_zzz.py", ".claude/bin/test_outside_zone.py"],
     "acs": ["AC-013", "AC-014", "AC-015", "AC-016", "AC-017", "AC-018"],
     "mirror": [".claude/bin/gate_guard.py:26-28", ".claude/bin/shell_writes.py:144-160"]},
    {"id": "WP-02", "wave": 2, "depends_on": ["WP-01"],
     "files": [".claude/agents/gatekeeper.md", "docs/how-it-works.md", ".claude/bin/upgrade_notes.py",
               ".claude-plugin/plugin.json", ".claude/flow-budget.json"],
     "acs": ["AC-019"],
     "mirror": [".claude/bin/upgrade_notes.py:7-11"]}
  ]
}
```

## 9. Test strategy
The acceptance file first, red: the hook driven through its command line with payloads (`test_agentic.Repo`), the launcher in a temporary copy of `.claude/bin`, and `stop` with a child process that the test starts and ends itself. Then every suite as CI runs it. Between the waves `test_lean.py` fails on the budget, which WP-02 measures: the maintainer runs both.

## 10. Decisions
| Decision | Discarded | Why |
|---|---|---|
| Three lots; this one is the five of security | One design for the eleven; all in a 3.0.0 | The user's choice. |
| A read and `agentic.py` may name `.claude/` | Refusing every mention | The user's choice: the agents read their brief there and run the flow from there. |
| The main thread is never blocked by a broken guard | Failing closed for all | A person could not repair it from their own session. |
| Paths resolved from the root, with a refusal for what cannot be resolved | A pattern over the text | A worktree lives under `.claude/worktrees/`, where every absolute path has `.claude` in it. |
| Any path under `.git/` is refused, a read too | Readers for it as for `.claude/` | As today's pattern does for its plain form, and no agent needs to read it. |
| A short list of readers, and the flow's own programs and test runners | `shell_writes._reads` | It lets `git diff --output`, `uniq a b`, `find -fprintf` and `env` through, which write or run. |
| A blind target of a destructive command is refused, but in scratch places | Letting it through, as today | A delete of a variable may be anything. An agent can name the files. |
| An opaque mark of the process, compared for equality | The command line; never killing | The pid alone says nothing, and a launcher that died leaves an orphan that only `stop` can end. |
| No mark, no kill | Killing as today | Ending a stranger's process is worse than leaving an agent that the user can end by hand. |
| The dependency commands in `lang_packs.py`, refused for every pack | Wider patterns in `guardrail.py`; only the plan's stack | The second lot adds the skip markers and the protected configuration to the same table, and a repository may have a language its plan does not name. |
| `dotnet restore`, `bundle install` and the like are refused | Only what adds | As `npm ci` and `pip install` are today: they change what is installed. |
| `fix:`, 2.51.1 | 2.52.0 | No new feature and no manual step: PATCH, by design 0096. |

## 11. Risks and open questions
- A command that an agent ran before and is now refused: a dependency command its plan allowed in `allow_bash`, or a delete of a variable in a wave. The refusal says what to do, and the run goes on.
- A program whose code writes (a script of the project, a `make` target, an `npm` script) is not seen. The third lot.
- A word built at run time is not seen as `.claude`.
- The list of commands that write is still a list. The catch-all is only for `.claude/` and `.git/`.
- An agent that read `.claude/state/` with `sed -n`, `awk`, `sort`, `rg`, `tree` or `less` is now refused: `cat`, `grep`, `head` and the Read tool do it.
- Programs that write in the current directory with no target (`tar -x` without `-C`, `curl -O`, `wget`, `unzip`) are not read.
- `shell_write_rule` only warns when the manifest cannot be read, as today: an agent's zone is then unknown, and its other checks still run.
- A script of the agent's own zone may write anywhere: `python3 src/tool.py` is not read. Only the third lot closes it.
- `process_mark` on macOS and Windows is read from a command's output: not run in this container, where only the Linux path is tested; CI runs Windows.
- A gate command with a character outside the set would be refused: the set is measured over the conformance scenarios, not proved.
- Rollback: revert the commit.

## Annex A · Conflict scan
| Pair or package | What each assumes | Ruling |
|---|---|---|
| WP-01 · WP-02 | `gatekeeper.md` and `gate_refusal` name the same form of command | section 6, "The gatekeeper" |
| WP-01 | the agents' own commands of today still pass | AC-014 and AC-016 list them |

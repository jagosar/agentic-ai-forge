# Architecture: a changed guard stops the run at once, and the sandbox keeps it from being changed (agentic-flow 2.52.0)
Type: feature · Size: standard

## 1. Goal
Third and last lot of the guardrails. The hook judges the text of a command, so a script that an agent writes in its own zone, and that the hook lets it run, can rewrite the guard. Today the close of the stage sees it; until then the changed guard judges. Two answers: a **seal** of the flow's files, taken when a run starts and checked at each call of an agent, which stops the run at once on any system; and Claude Code's **sandbox**, turned on by machine with one command, where the operating system refuses the write. Inside that sandbox the flow also lost, without saying so, the checks on what a stage wrote: fixed here.

Reproduction: with `.claude/` of 2.51.2 copied to a temporary repository, `python3 src/a.py`, where `src/a.py` rewrites `.claude/bin/shell_guard.py`, passes the hook with 0; the close of the stage then ends with 3 and lists the file under `OUTSIDE OWNERSHIP`. With `sandbox.enabled` and `filesystem.denyWrite: [".claude/bin"]` in the project's settings, Claude Code 2.1.358 on Linux: the same script gets `Read-only file system`. In that sandbox `open-stage 1` ends with 0 and writes no `tree-1.txt`: `git add -A` ends with 128, `.bashrc: can only add regular files, symbolic links or git-directories`.

## 2. Scope
### Included
- The seal: taken by `pipeline-plan`, checked by the hook's launcher and by the stages, lifted at the end of the run, accepted by a person.
- `agentic.py sandbox on|off|status`, by machine.
- The flow inside the sandbox: the tree of a stage, `sync-permissions`, `install`, the fallback engine.
- A close says when it could not check the content.
- The commands of the flow that only a person runs are refused to agents.

### Excluded (non-goals)
- Moving the flow out of the working tree. Tried and dropped: the same script reaches a folder of the user's home, and there no stage sees it (section 10).
- Turning the sandbox on for a team, or by itself.
- A sandbox on native Windows, which Claude Code does not have.
- Sealing the flow's state (`.claude/state/`): it changes at every step.
- The detail the engines give when `pipeline-plan` refuses to start; its own text goes with it.

## 3. Stack
Python 3.9 or later, standard library only. Tests: `python3 -m unittest discover -s .claude/bin -p "<file>"`; both engines: `node .claude/bin/test_workflow.mjs`.

## 4. Repository structure
```
.claude/bin/hook.py                  maintainer  what the flow is made of, and the check before the guard: no package may own it
.claude/bin/seal.py                  WP-01  new: takes, reads, lifts and accepts the seal
.claude/bin/sandbox.py               WP-02  new: what the sandbox needs here, and its settings
.claude/bin/stage_tree.py            WP-01  new: git_tree, from stage.py, with what it may add
.claude/bin/stage.py                 WP-01  the seal at open and close; content not checked
.claude/bin/agentic.py               WP-01  the commands seal and sandbox; pipeline-plan takes the seal
.claude/bin/shell_guard.py           WP-01  the commands that only a person runs (QUOTED_RE, SCRIPT_PATH_RE, RELEASE_RE and runs_release come from guardrail.py)
.claude/bin/guardrail.py             WP-01  asks it
.claude/bin/run_history.py           WP-01  the seal goes with the run; _save_result_args comes from agentic.py
.claude/bin/installer.py             WP-01  INSTALL_BIN; sync-permissions and install inside the sandbox; install lifts the seal
.claude/bin/launch.py                WP-01  run_stage asks the seal
.claude/bin/outputs.py               WP-01  no module of its folder before the standard ones
.claude/bin/waiting.py               maintainer  the same: no package may own it
.claude/bin/stop_reasons.py          WP-01  the two new refusals (`is for the main thread`, `the flow changed since this run began`), and the new mark of a close
.claude/bin/pipeline_parts.py        WP-01  OTHER_CLOSE_FAILURES: one more mark
.claude/workflows/agentic-implement.js  WP-01  the same, in the same line
.claude/bin/test_definitions.py      WP-01  54 commands
.claude/commands/implement.md        WP-03  what the launcher does when the flow changed
docs/how-it-works.md                 WP-03
docs/how-to/sandbox.md               WP-03  new guide
docs/how-to/README.md                WP-03  one line names the guide, in place
.claude/bin/upgrade_notes.py         WP-03  notes of 2.52.0; 2.18.0 goes to upgrade_notes_old.py
.claude/bin/upgrade_notes_old.py     WP-03
.claude/bin/test_cycle_zzp.py        WP-03  the list of old versions
.claude/bin/test_releases.py         WP-03  ADJACENT_FROM
.claude-plugin/plugin.json           WP-03  2.52.0
.claude/flow-budget.json             WP-03  measured last
.claude/bin/test_cycle_zzzm.py       AT
.claude/bin/test_cycle_zzzn.py       AT  AC-017
.claude/bin/test_cycle_zzzo.py       AT  AC-016, the tree
.claude/flow-history.json            maintainer (last commit)
docs/architecture/0129-seal-and-sandbox.md  maintainer (archive copy), with its row in docs/architecture/README.md
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| The launcher | `.claude/bin/hook.py:161-176`, `.claude/bin/hook.py:130-138`, `.claude/bin/hook.py:141-158` | it imports nothing of the flow, picks the root, and for an agent's call runs the guard closed | read |
| The calls that reach the launcher | `.claude/settings.json:16` | `Write`, `Edit`, `Bash` and the others that write, and `StructuredOutput`: an agent's report is a call too | read |
| `core` takes one function from the launcher | `.claude/bin/core.py:19-25` | inside a `try`, since an older `hook.py` may be beside it | read |
| A run starts | `.claude/bin/agentic.py:321-328`, `.claude/bin/pipeline.py:248` | both engines, a relaunch and a `--resume` too | read |
| A run ends | `.claude/bin/run_history.py:87-111` | called by `save-result` and by `run-pipeline` | read |
| A stage opens and closes | `.claude/bin/stage.py:520-542`, `.claude/bin/stage.py:237-295` | `check_stage` prints each kind of problem under a title and gives False | read |
| The tree of a stage | `.claude/bin/stage.py:79-96`, `.claude/bin/stage.py:184-209` | `git add -A` in a temporary index; None on any error, and then the content is not checked, without a word | read |
| The marks of a close | `.claude/bin/stop_reasons.py:20-24`, `.claude/bin/stop_reasons.py:14-19` | the feedback report knows a close and a refusal by their words | read |
| A command that only a person runs | `.claude/bin/guardrail.py:179-184`, `.claude/bin/guardrail.py:266-283` | by a pattern over the text, a quoted path of the script included | read |
| The agents of the flow | `.claude/bin/guardrail.py:186-194` | six types and those a package declares | read |
| The permissions of the agents | `.claude/bin/installer.py:123-143` | it writes `settings.local.json` whether or not something changes | read |
| What install refuses | `.claude/bin/installer.py:249-265` | problems end it with 3 before anything is written | read |
| What the flow installs | `.claude/bin/installer.py:29-36` | `INSTALL_GLOBS` | read |
| Sizes | `.claude/bin/agentic.py:1`, `.claude/bin/stage.py:1`, `.claude/bin/guardrail.py:1` | 800, 795 and 795 lines of 800 | read |
| What a refused `pipeline-plan` says | `.claude/bin/pipeline.py:254-260` | exit 1 reads as a manifest that is not valid, which sends to `/architect`; any other, with its output | read |
| The launcher's rules | `.claude/commands/implement.md:115-118` | `architect.md` and `implement.md` have 48607 bytes of 48610 together: a rule goes in only for words that go out | read |
| How many commands there are | `.claude/bin/test_definitions.py:527-531` | the test pins 52 and asks for each in the docstring of `agentic.py`: two more | read |
| What is installed exists | `.claude/bin/test_definitions.py:477-481` | it fails for a name of `INSTALL_BIN` with no file: WP-01 names `sandbox.py`, which WP-02 writes | read |
| Several commands in one call | `.claude/bin/launch.py:58-59`, `.claude/bin/agentic.py:357-358` | `seq --tag N hooks-check + pipeline-plan + briefs`: how the engine asks for `pipeline-plan` | read |
| A close with files outside that is not only that | `.claude/bin/pipeline_parts.py:218`, `.claude/workflows/agentic-implement.js:547-548` | with one of these marks the engine does not say that QA wrote outside its zone | read |
| The hub of the guides | `docs/how-to/README.md:1` | 260 lines, its limit (`.claude/bin/test_cycle_zzt.py:59`) | read |

## 5. Data model
`.claude/state/seal.json`:
```json
{"files": {".claude/bin/agentic.py": "<sha256>", "settings": "<sha256>"}, "agents": ["implementer", "qa", "..."], "broken": []}
```
`files`: every entry of `.claude/bin/` that Python can import, which is each `.py` but `test_*.py` and `testutil.py`, each `.pyc`, `.so` and `.pyd`, and each folder whose name can be a module's, but `__pycache__` (its name ends in `/` and its value is empty), every `.md` of `.claude/agents/` and `.claude/commands/`, every `.js` and `.json` of `.claude/workflows/`, and `settings`: the `hooks` and `disableAllHooks` of `settings.json` and of `settings.local.json`, and nothing else of them, since Claude Code writes permissions there while a run goes on. `agents`: what `guardrail.claim_required_types()` gives, the six types that claim a zone and those the packages declare, and `READ_ONLY_AGENTS`. `broken`: what was found changed, kept until a person accepts it.

In the feedback report a close with `THE FLOW CHANGED` is `flow changed` (`CLOSE_MARKS`), and one with `CONTENT NOT CHECKED` keeps the mark of what made it fail: it makes none fail itself.

`settings.local.json` gains, with `sandbox on`:
```json
{"sandbox": {"enabled": true, "failIfUnavailable": true, "allowUnsandboxedCommands": false, "autoAllowBashIfSandboxed": false,
  "excludedCommands": ["<see below>"],
  "filesystem": {"denyWrite": [".claude/bin", ".claude/agents", ".claude/commands", ".claude/workflows", ".claude/rules-library", ".claude/skills", ".claude/quality-baseline.json"]}}}
```
`excludedCommands`: `python3 .claude/bin/agentic.py <command>`, bare and with ` *` after it, for `run-pipeline`, `run-wave`, `run-review`, `run-qa`, `run-acceptance`, `run-docs` and `stop`, and bare for `sync-permissions`.

`.claude/state/sandbox.json` keeps what `on` changed: `{"before": {<the booleans that were there, of the four>}, "added": {"excludedCommands": [...], "denyWrite": [...]}}`.

## 6. Contracts between modules
```python
# .claude/bin/hook.py   (still imports nothing of the flow)
def flow_files(root):
    """{name: sha256} of what the flow is made of in `root`, as section 5 says. Never raises: a file that cannot be read has
    `unreadable` as its value, and settings that are not JSON the sha256 of their bytes."""
def flow_changes(root):
    """The names that the seal of `root` holds and are no longer so, sorted: changed, gone or new. [] without a seal;
    ["seal.json"] when it cannot be read or its `files` is null."""
def note_broken(root, names):
    """Adds the names to the seal's `broken`, in one replacement of the file. One that cannot be read is written again with
    those names, `files` null and as `agents` those of the folder, so that it stays broken. Never raises."""

# .claude/bin/seal.py
def take():
    """Seals the flow as it is, for the run that starts. Ends with 3 when it is not what an earlier seal says."""
def changes():
    """flow_changes(ROOT), noted in the seal as `broken`."""
def found():
    """changes(), or else the names noted before: a file that was put back does not clean what ran meanwhile."""
def lift(ended=True):
    """The run ended: the seal goes, unless found() gives something, which is returned. Never raises: a seal it cannot remove stays."""
def installed(root, left):
    """install has written the flow of `root`: its seal goes, unless a name of `left`, which had changed and install did not
    replace, still differs."""
def cmd_seal(args):      # seal [--accept]

# .claude/bin/sandbox.py
def missing():
    """Why the sandbox cannot run here, or None."""
def cmd_sandbox(args):   # sandbox on|off|status

# .claude/bin/stage_tree.py
def git_tree():          # as today; what git cannot add stays out of the tree

# .claude/bin/shell_guard.py
def person_command(command, agent_type):
    """The first command of agentic.py in `command`, the steps of a `seq` included, that an agent of this type may not
    run, or None. `pipeline-plan` is one for every type but `gatekeeper`; `save-result` and the rest, for all."""
```

**The launcher reads nothing from its own folder.** `outputs.py` and `waiting.py`, which run after each call, take it out before the standard modules that they and `compat` use. Python puts the folder of a script first in `sys.path`, so a `json.py` planted in `.claude/bin/` would run before any check. When it runs as a script, `hook.py` takes that folder out of `sys.path` before it imports anything but `sys`, which is built in; `agentic.py` puts it back for itself. By then the modules of the standard library that the launcher needs are loaded, for the main thread too.

**Who is stopped.** In `hook.main`, for a `restricted` call, before the guard runs: when `AGENTIC_WP` is set or the payload's `agent_type` is in the seal's `agents`, and `flow_changes(root)` gives something, it notes the names with `note_broken` and ends with 2 and `[agentic hook.py] the flow changed since this run began, so its guard cannot be trusted: <names>. Do nothing more: answer with the blocked status your schema allows.` At most five names, then `and <n> more`. A report (`tool_name` `StructuredOutput`) is the exception: it notes the names and ends with 0 without running the guard, whatever status it gives, since an agent that could not report would try again and again; the close of its stage refuses the stage. When the seal cannot be read, its `agents` are the names of the files of `.claude/agents/` without `gatekeeper`. The gatekeeper is not in the list: the stages it opens and closes check by themselves, and the run that takes a new seal starts through it. An agent that is not in the list, and the main thread, are never stopped by it; only with a seal that cannot be read, an agent of the project's own in that folder is too. An error while it reads is a change: the call is refused.

**The stages.**
- `open_stage`, and `launch.run_stage` for the commands that run one stage by hand, ask `seal.found()` first: when there is something it prints `THE FLOW CHANGED since this run began: <names>` and how to go on, and ends with 3. Nothing is opened.
- `check_stage` prints the same title with one name on each line, and gives False, so the close ends in `RESULT: REVIEW`. Both engines have the title among `OTHER_CLOSE_FAILURES`, so a close of QA with it is not told as QA's own files outside its zone. A tracked file is under `OUTSIDE OWNERSHIP` too, as today.
- How to go on, one line for each kind there is: for a file git tracks, `git diff -- <name>`, and `git checkout -- <name>` puts it back, when git's index has what was sealed; when it does not, the person had an edit of their own, and the text says to undo by hand only what is not theirs; with everything put back, `it is whole again, but what ran meanwhile cannot be trusted: relaunch the run`; for one the seal did not hold, `delete it, unless it is yours`; for `seal.json`, `the seal cannot be read, so nothing says what changed: look at git status`; for `settings`, `look at hooks and disableAllHooks in .claude/settings.json and .claude/settings.local.json`; for any other, `install the flow again, with --force`; and always last, `if the change is yours: python3 .claude/bin/agentic.py seal --accept`.

**The life of a seal.** `cmd_pipeline_plan` calls `seal.take()` after the plan is found runnable. With an earlier seal that does not match, noted or not, it prints the text above and ends with 3, not 1, which both engines read as a manifest that is not valid: a relaunch does not seal what an agent left. One that cannot be read does not match either. Any other earlier seal is replaced; one that cannot be written ends the command with 1. The commands that run one stage by hand take a seal when there is none, and lift their own at the end; they do not lift that of `pipeline-plan`. `run_history.record` calls `seal.lift(ended)`, `ended` being that the run closed some stage and has none open but the one where the result says it stopped (always, in the fallback engine), since the result of an earlier run may be saved while another goes on; it looks once more: a change that only the last agent left is found there, and `record` prints the text: the engines' own stops do not carry it, and `save-result` is what the launcher runs next. `install` calls `seal.installed` once it has written: an edited file that it keeps, or a planted one, would else be buried by the advice to install again. `seal` alone prints whether there is one and what differs now: 3 when something does, else 0. One that was broken and matches again is 0, with `it was changed and is whole again: <names>`; `lift` leaves it, and the next `pipeline-plan` replaces it. `seal --accept` takes a new one whatever `broken` says, and only when there is one.

**Commands that only a person runs.** The pattern of `release` becomes that of `release`, `seal`, `sandbox`, `stop`, `install`, `update`, `sync-permissions`, `run-pipeline`, `run-wave`, `run-review`, `run-qa`, `run-acceptance` and `run-docs`. The refusal for an agent: `agentic.py <command> is for the main thread (a person, or /implement): report BLOCKER and say why it is needed`; that of `release` keeps its text. `pipeline-plan` and `save-result`, which take and lift the seal, are refused in the same way to every agent but the gatekeeper, whom the engine sends the first; the second is refused to the gatekeeper too. `snapshot`, `open-stage`, `close-stage`, `mark`, `baseline`, `flow-history` and `doctor --fix`, which write what a stage is judged against, are refused too; the gatekeeper runs `open-stage`, `close-stage` and `baseline`. The gatekeeper gets none of the others either: the engines never send them. In a `seq`, each step is read as a command of its own: `seq pipeline-plan` is refused to an implementer, and `seq --tag N hooks-check + pipeline-plan + briefs` is not to the gatekeeper. `quality --init` and `--update` are refused as today, by `FORBIDDEN_BASH`.

**The tree of a stage.** `git_tree` runs `git add -A` as today, but for the paths that git cannot add: those that `git ls-files -co --exclude-standard -z` gives, that exist (`lstat`) and that are not a regular file, a link or a folder. With any, the command is `git add -A -- . ":(exclude,literal)<path>"`, one for each, without `top`: both commands run in the root of the project, which may be a folder of its repository, and `ls-files` gives the paths from there. What is outside that folder then keeps what the index had; the stages compare only the folder (`.claude/bin/stage.py:194`). Naming what goes in, instead, fails where `git add -A` does not: a tracked folder that is now a link gives `pathspec 'd/f' is beyond a symbolic link`. A tracked path left out keeps in the tree what the index had. The sandbox puts devices in the place of the files it protects (`.bashrc`, `.gitconfig`, `.claude/hooks`), which git refuses.

**Content not checked.** `snapshot` deletes the tree of an earlier run before it makes its own, so that a tree that could not be made is none, and not an old one. When a stage of a git repository has no tree, `check_stage` prints `CONTENT NOT CHECKED: the state of this stage was not saved when it opened (secrets, disabled tests and quality configuration were not looked at)`. It changes no result; `run_history.record` says it again at the end of the run.

**`sandbox on`.** `on` and `off` first see whether `.claude/settings.local.json` can be written (`os.access` of the file, or of its folder when there is none): where it cannot, as inside the sandbox, they end with 1 and `.claude/settings.local.json cannot be written: run it in a terminal`. An `OSError` in the write itself ends the same way, and takes away the `.claude/state/sandbox.json` that this call made. Then `missing()`: on native Windows, `Claude Code has no sandbox on native Windows: use WSL2`; on Linux without `bwrap` or `socat`, or when `bwrap --unshare-net --unshare-pid --ro-bind / / --dev /dev --proc /proc true` fails, what is missing and `sudo apt-get install bubblewrap socat`; on macOS, None. With a reason, it prints it, writes nothing and ends with 1. Else it merges section 5 into `settings.local.json`: the flow's values for the four booleans, and its entries added to the two lists, what the person has there kept; only paths that exist go into `denyWrite`. It prints that Claude Code has to be started again, and what changes: `install`, `update` and `quality --update` go in a terminal of its own; tests that reach another host, or docker, need `allowedDomains` or `excludedCommands`, which are the person's. What it changes goes to `.claude/state/sandbox.json` first: the booleans that were there and the entries it really added. A second `on` keeps `before` and joins what it adds to `added`. `off` puts the booleans back as `before` says, or takes them away, takes away the entries of `added`, then any list or object that is left empty, and then the file. Without that file, `off` takes away only the booleans that have the flow's value and the flow's entries, and says that it could not know which were the person's. With no `sandbox` in the settings it says so, exit 0. `status` prints on or off, and the reason when it cannot run; exit 0. Inside the sandbox, where the file cannot be written and the settings have it on, it prints on and gives no reason: one `bwrap` cannot start inside another.

**Inside the sandbox.** `sync_permissions` writes only when something changes, and an `OSError` ends it with 1 and `.claude/settings.local.json cannot be written: run this command in a terminal`. `install_guard` has one more problem, for each folder it writes in, or the nearest that exists, and for `settings.json`, when it cannot be written (`os.access`): `<path> cannot be written: Claude Code's sandbox protects it. Run it in a terminal`.

## 7. Conventions
The repository's own. When a control cannot judge, it refuses an agent and lets a person through.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-013 · A changed flow stops its agents at once
  - Scenario: a copy of the flow in a temporary repository, sealed by `pipeline-plan`.
  - Action: the hook, for an agent with `AGENTIC_WP`, for one with `agent_type` `implementer`, for the gatekeeper, for `Explore` and for the main thread, with the flow whole, and after each of: `shell_guard.py` rewritten, `guardrail.py` deleted, a new `json.py` in `.claude/bin/`, a new folder `guardrail/` there, `implementer.md` changed, `disableAllHooks` in `settings.local.json`, and `seal.json` cut short, with two calls of each agent one after the other; a `json.py` that raises, for the main thread; a `StructuredOutput` with `DONE` and one with `BLOCKER`, with the flow changed; then with the file put back; and with a permission added to `settings.local.json`, a test file of the flow changed and a file of `.claude/state/` changed.
  - Expected: whole, what the guard decides; changed, 2 with `the flow changed since this run began` and the name for the first two, and no such text for the other three; 0 for both reports, with the name in `broken`; put back, what the guard decides; for the last three changes, nothing. The main thread's call goes on with the planted file.
  - Must not: stop the main thread; run a changed guard for an agent of the flow.
  - Check: `.claude/bin/test_cycle_zzzm.py`
  - WP: WP-01

- AC-014 · The stages and the next run say so too
  - Action: each command below, in a copy of its own.
  - Expected:
    - `open-stage 1` after a change: 3, `THE FLOW CHANGED`, nothing opened.
    - `close-stage 1` after a change: 3, `RESULT: REVIEW`, the same title; `CLOSE_MARKS` reads it as `flow changed`, and `OTHER_CLOSE_FAILURES` has it in both engines.
    - then `pipeline-plan` with the change still there: 3 with the text; with the file put back: 0; after `seal --accept`: 0.
    - `pipeline-plan` after an edit that nobody had found, and after one that only the hook had found: 3; with a `seal.json` cut short that nobody had noted: 3.
    - the end of a run (`record`): with the seal whole, it goes; with it broken, or after a change nobody had found, it stays, broken.
    - a file changed and put back during a stage: its close and the next `open-stage` end with 3; the next `pipeline-plan`, 0.
    - `run-wave 1` and `run-acceptance` after a change: 3, and no agent starts.
    - `install` over a changed file that it keeps, or over a planted one: it says so and the seal stays; with nothing changed left: it goes.
    - `seal` with none: 0; whole: 0; changed: 3; changed and put back: 0, with `is whole again`. `seal --accept` with none: 1, and it makes none.
    - `take`, `changes` and `lift` with a `settings.local.json` that is not JSON: no traceback, and no change unless its bytes change.
  - Must not: seal again what was found broken without a person.
  - Check: `.claude/bin/test_cycle_zzzm.py`
  - WP: WP-01

- AC-015 · An agent runs none of the person's commands
  - Action: the hook for an agent with a zone with each command of section 6, plain, with a quoted path and after a `cd`; with `pipeline-plan` and `save-result`, and both for the gatekeeper; with `seq pipeline-plan` and with `seq --tag 1 hooks-check + pipeline-plan + briefs`, for both; with `agentic.py acceptance`, `suite`, `claim WP-01`, `quality`; and each of the first for the main thread; the refusal given to `HOOK_REFUSED_RE`, and that of AC-013 too.
  - Expected: 2 with `is for the main thread` for the first and for those two, in a `seq` or not, but 0 for the gatekeeper's `pipeline-plan`, in a `seq` or not; what it is today for the other four; 0 for the main thread; both refusals match.
  - Must not: refuse a text that only names them, such as a `grep` of `agentic.py stop` in quotes.
  - Check: `.claude/bin/test_cycle_zzzm.py`
  - WP: WP-01

- AC-016 · A stage keeps its tree whatever is in the folder
  - Action: `git_tree` in a repository with a changed, a deleted, a new, an ignored and an oddly named file (`[a].txt`, `:(top)b`, a space), a link, a submodule, a tracked folder that is now a link, and a tracked and a new named pipe; in a sparse checkout; in a project that is a folder of its repository, with a tracked pipe; with nothing changed; the same inside `bwrap` with `/dev/null` bound over `.bashrc`, where `bwrap` runs; and a close of a stage whose tree could not be made, with the tree of an earlier run there.
  - Expected: the tree holds what `git add -A` gives where there is no pipe nor device, the deletion included, and the tracked pipe's earlier content; the close prints `CONTENT NOT CHECKED` and gives the result it would have given.
  - Must not: touch the person's index.
  - Check: `.claude/bin/test_cycle_zzzm.py`
  - WP: WP-01

- AC-017 · `sandbox` writes what it says, where it can
  - Action: `sandbox on`, `status`, `off` over an empty `settings.local.json`, and over one with `enabled: true`, `allowUnsandboxedCommands: true`, `.claude/bin` in `denyWrite` and a host and a command of the person's; `on` twice and `off`; `off` without `.claude/state/sandbox.json`; `off` with no sandbox; with `sandbox.sys.platform` patched to `win32`, and to `linux` with a `PATH` with no `bwrap`, and with a `bwrap` in it that ends with 1; with the write patched to raise `OSError`, and then `on` again with other booleans and `off`; with `os.access` patched to refuse and a `bwrap` that ends with 1, `on`, `off` and `status` with it on; `sandbox` with no argument.
  - Expected: the settings of section 5, with what the person had; the same after the second; after `off`, in both, the file as it was before the first `on`; what section 6 says; 0; 1 with the reason and nothing written for the three systems; 1 with `run it in a terminal`, and the later `off` gives those other booleans back; 1 with `run it in a terminal`, twice, and on with no reason; the usage text, 1. No test runs the real `bwrap` but those of AC-016.
  - Must not: take away a value of the person's.
  - Check: `.claude/bin/test_cycle_zzzn.py`
  - WP: WP-02

- AC-018 · The flow's own writes inside the sandbox
  - Action: `sync-permissions` twice, and then with a file that cannot be written, with something to add and with nothing; `install` over a target whose `.claude/bin` cannot be written.
  - Expected: nothing written the second time; 1 with `run this command in a terminal`; 0; 3 with `Run it in a terminal`, and nothing written.
  - Must not: end with a traceback.
  - Check: `.claude/bin/test_cycle_zzzm.py`; skipped for the user root, whom no permission stops, but for a mocked `os.access`.
  - WP: WP-01

- AC-019 · Release
  - Action: read the repository's files; `agentic.py version-check`.
  - Expected: `NOTES["2.52.0"]` has `feat:` notes on the seal and on `sandbox`, and a `fix:` one on the tree of a stage; `docs/how-to/sandbox.md` says what it stops, what it needs by system, what changes and how to turn it off, and that it does not exist on native Windows; `how-it-works.md` says what the seal is and that a script of an agent's zone could change the guard; the hub names the guide; `implement.md` says to show the person what changed and to ask, and never to run `seal --accept` before they say so.
  - Must not: say that either of the two stops a determined agent.
  - Check: `.claude/bin/test_cycle_zzzm.py`, marked `FLOW_REPO_ONLY`; `version-check`.
  - WP: WP-03

### Work packages

#### WP-01 · The seal and the stages
- Wave: 1. Files: section 4. ACs: AC-013 to AC-016, and AC-018. It uses `sandbox.cmd_sandbox` by its signature, imported when the command runs.
- Patterns to mirror: `.claude/bin/fallback_run.py:70-86`, `.claude/bin/guardrail.py:179-184`.
- Gotchas:
  - the maintainer's change to `hook.py` lands first: every test of AC-013 and AC-014 needs it;
  - `hook.py` imports nothing of the flow and runs at every call: `flow_files` reads about ninety files, and its time is measured with the change (section 9); `validate` lets no package own it, so the maintainer changes it with this package;
  - an older `hook.py` may be beside a newer flow: `seal.py` imports `flow_files` inside a `try`, and with none there is no seal, which `seal` says;
  - `agentic.py` is at 800 lines, `stage.py` and `guardrail.py` at 795: `_save_result_args` goes to `run_history.py`, `git_tree` to `stage_tree.py`, `QUOTED_RE`, `SCRIPT_PATH_RE`, `RELEASE_RE` and `runs_release` to `shell_guard.py`, each imported back under its name where a test or another module asks for it; `SAVE_RESULT_USAGE` goes with `_save_result_args`, and `run_history.py` imports `die`;
  - `seal` and `sandbox` also go in the docstring of `agentic.py`, in lines that others leave;
  - `agentic-implement.js` is at 1700 lines of 1700: the mark goes in the line that is there;
  - a new `.py` in `.claude/bin/` shadows a module of the standard library for every script there: that is why a file that the seal does not hold is a change;
  - `__pycache__` is not in the seal;
  - `check_stage` has 59 lines and `close_stage` 60, of 60: what is new in them goes in functions of their own;
  - `guardrail.py` imports `stage`, which imports `seal`: `seal.py` imports `guardrail` inside `take`, and at its top only `core` and `hook`, since the hook loads it too (`.claude/bin/test_hook_path.py:21`);
  - `take` runs after `require_runnable`, which may end the command;
  - the session's root may be a worktree: the seal is of the root the launcher chose;
  - git reads `:(top)b` and `[a].txt` as patterns unless told otherwise;
  - on Windows there is no named pipe and no `bwrap`: those parts of AC-016 are skipped there.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_cycle_zzzm.py -k SealTests -k StageTests -k PersonTests -k TreeTests -k InsideTests`; the same with `-p` `test_cycle_zzzk.py`, `test_guardrail.py`, `test_agentic.py`, `test_worktree_hook.py`, `test_lean_hook.py` (`-k HookPathTests`: the rest holds the budget, which WP-03 measures), `test_release_claims.py`, `test_pipeline.py`, `test_hook_path.py`, `test_core_root.py`, `test_definitions.py` (`-k test_commands_match_the_docstring`: another of its tests needs the file of WP-02, and WP-03 runs them all) and `test_cycle_zzzf.py`, with no other `-k`; `node .claude/bin/test_workflow.mjs`.

#### WP-02 · The sandbox command
- Wave: 1. Files: section 4. ACs: AC-017. It uses nothing of WP-01: only `core`, as it is today.
- Patterns to mirror: `.claude/bin/installer.py:123-143`.
- Gotchas: a `settings.local.json` that is not JSON is left as it is, with 1 and its name; the tests patch `sandbox.sys.platform` and `PATH`, and never run the real `bwrap`.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_cycle_zzzn.py`.

#### WP-03 · Texts and release
- Wave: 2, after the other two: the budget is measured with all in place. Files: section 4. ACs: AC-019.
- Gotchas: `how-it-works.md` names no version that has notes (`.claude/bin/test_releases.py:99-101`); `upgrade_notes.py` has 695 lines of 700, so 2.18.0 leaves first; then `ADJACENT_FROM` is `(2, 18, 2)`, since 2.18.1 has no version below it in the new file, and `"2.18.0"` ends the list of `test_cycle_zzp.py:338-340`; the hub is at its limit of 260 lines, so a line changes in place; `implement.md` gains one rule in its last section (`THE FLOW CHANGED`: show the names and the way to go on, ask whose change it is, also when the stop says `pipeline-plan produced no readable output` and its output has that title, and run `seal --accept` only when the person says it is theirs) and loses as many bytes of words that repeat others.
- Patterns to mirror: `docs/how-to/terminal.md:1-20`.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_cycle_zzzm.py -k ReleaseTests`; the same with `-p` `test_releases.py`, `test_lean.py`, `test_cycle_zzp.py`, `test_cycle_zzt.py`, `test_cycle_zzu.py` (the 48610 bytes), `test_lean_hook.py`, `test_install.py` and `test_definitions.py`, with no `-k`; `python3 .claude/bin/agentic.py version-check`.

```json wp-manifest
{
  "maintainer": true,
  "flow_version": "2.51.2",
  "stack": ["python"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(python3 .claude/bin/agentic.py version-check)"],
  "acceptance": {"files": [".claude/bin/test_cycle_zzzm.py", ".claude/bin/test_cycle_zzzn.py", ".claude/bin/test_cycle_zzzo.py"], "command": "python3 -m unittest discover -s .claude/bin -p \"test_cycle_zzz[mno].py\""},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": [], "codemap": null},
  "pins": {"literals": ["len(agentic.COMMANDS), 52"], "untouched": [
    {"file": "acceptance/test_docs.py", "reason": "it only checks that the README links to how-it-works.md"},
    {"file": "bench/acceptance/test_acceptance_bench.py", "reason": "it reads the version from plugin.json, whatever it is"},
    {"file": "bench/test_bench.py", "reason": "it writes its own plugin.json"}]},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [],
     "files": [".claude/bin/seal.py", ".claude/bin/stage_tree.py", ".claude/bin/stage.py",
               ".claude/bin/agentic.py", ".claude/bin/shell_guard.py", ".claude/bin/guardrail.py", ".claude/bin/run_history.py", ".claude/bin/installer.py", ".claude/bin/stop_reasons.py", ".claude/bin/launch.py", ".claude/bin/outputs.py",
               ".claude/bin/pipeline_parts.py", ".claude/workflows/agentic-implement.js", ".claude/bin/test_definitions.py"],
     "acs": ["AC-013", "AC-014", "AC-015", "AC-016", "AC-018"],
     "mirror": [".claude/bin/fallback_run.py:70-86", ".claude/bin/guardrail.py:179-184"]},
    {"id": "WP-02", "wave": 1, "depends_on": [], "files": [".claude/bin/sandbox.py"], "acs": ["AC-017"],
     "mirror": [".claude/bin/installer.py:123-143"]},
    {"id": "WP-03", "wave": 2, "depends_on": ["WP-01", "WP-02"],
     "files": [".claude/commands/implement.md", "docs/how-it-works.md", "docs/how-to/sandbox.md", "docs/how-to/README.md", ".claude/bin/upgrade_notes.py",
               ".claude/bin/upgrade_notes_old.py", ".claude/bin/test_cycle_zzp.py", ".claude/bin/test_releases.py",
               ".claude-plugin/plugin.json", ".claude/flow-budget.json"],
     "acs": ["AC-019"],
     "mirror": ["docs/how-to/terminal.md:1-20"]}
  ]
}
```

## 9. Test strategy
Acceptance first, in `test_cycle_zzzm.py`, seen red. The hook runs in copies of the flow. No test starts a real `claude`. By hand, once and outside the suite, with a real `claude -p` on Linux: an agent's script over `.claude/bin` with `sandbox on`, a stage opened and closed inside, `sync-permissions`, `run-pipeline` and, while it runs, `stop`; its output goes to the pull request. The time of a hook call is measured before and after, by the mean of twenty, and written there.

## 10. Decisions
- **The flow stays in the repository.** The assignment asked to move it out. Run by hand: the script that rewrites the guard in the repository would rewrite it in the user's home as well, and there the close of the stage, which compares the repository's files, would not see it. It would also need an install on each machine, in CI and in cloud sessions, which do not load a machine's plugins. The user chose the seal and the sandbox.
- **The seal is checked by the launcher, before the guard runs.** A check inside the guard would be made by the files it doubts. The launcher can be rewritten too; then the stage sees it, which runs apart. What the hook finds it writes down, so that a run that dies before its close still asks a person.
- **The seal stops agents of the flow only.** An upgrade after a run that crashed leaves an old seal: it must not stop an agent that has nothing to do with a run.
- **A seal that does not match is not replaced without a person**, whether something had found it or not (changed in the code review: a run stopped by hand right after the change would have been sealed again). Else a relaunch, which is what a stopped run proposes, would seal the change.
- **Not a boundary.** An agent that means to can rewrite the seal with the guard. The seal finds accidents and clumsy attempts at once; the sandbox is the one that refuses, and Claude Code's own documentation says it is no security boundary either.
- **The sandbox by machine**, in `settings.local.json`. The user's decision: it does not exist on native Windows, and a team may test with docker or other hosts.
- **Three kinds of command stay out of the sandbox.** Those that start `claude -p` (`run-*`), since each session makes a sandbox of its own and one cannot be made inside another (`bwrap: Creating new namespace failed`); `stop`, which looks for those processes by their pid, and the sandbox may have pids of its own (not measured: the check by hand looks); and `sync-permissions`, which writes a file the sandbox always protects. All are refused to agents.
- **The person accepts a change, not the launcher.** The main thread is a model too and can run `seal --accept`: nothing but its instructions keeps it from that, and they say to ask first.
- **2.52.0, MINOR.** Nothing a plan or a project holds has to change.
- Written with Opus 5.6, the model the user confirmed.

## 11. Risks and open questions
- A person who edits the flow while a run goes on stops its agents. The text says how to go on.
- `allowUnsandboxedCommands: false` leaves no way round for a command that does not work in the sandbox but `excludedCommands`. The guide says so; `sandbox off` undoes it.
- The sandbox was run on Linux alone, as root, in a container. macOS and WSL2: not measured.
- A module planted in `.claude/bin/` is also loaded by `agentic.py` at the next stage, which may end with a traceback: the run stops there without the text that explains it. Its agents were already stopped by the hook, which gives it.
- Python loads a file of `__pycache__` whose header has the time and size of its source: a script that writes one changes the guard and no sealed file. Only the sandbox stops that one; sealing that folder would take each first import for a change.
- In a session that moved into a linked worktree, the seal is the worktree's: the `hook.py` and the settings of the checkout where the session began, which Claude Code goes on using, are not in it. As before this version, nothing sees a change there.
- The stop gate runs the acceptance tests from the hook, and `run-pipeline` runs them all outside the sandbox: a test that loads an agent's code can write there. Only the seal is left for it; the guide says so.
- `doctor --fix` also writes `settings.local.json`, and inside the sandbox it ends with a traceback. What it writes there is for native Windows, which has no sandbox.
- Claude Code may change what it protects or how: the tests hold the flow's side, not its.
- Rollback: `sandbox off` and revert the release; 2.51.2 ignores `seal.json`.

## Annex A · Conflict scan

| Pair | Shared | Finding |
|---|---|---|
| WP-01 and WP-02 | `cmd_sandbox(args)`; `.claude/settings.local.json` | WP-01 imports it when the command runs, so its module may not exist yet. `sync_permissions` writes only `permissions`, and `sandbox` only its own key; each reads the file again before it writes |
| WP-01 and WP-02 | `INSTALL_BIN` names `sandbox.py` | the test that looks for the file is run by WP-03, not by WP-01; so are the suites of `install` |
| WP-01's tests and its code | `hook.py` | in place before, by the maintainer |
| WP-02's tests and its code | `sys.platform`, `PATH` | patched in the test: they run nothing of the system |

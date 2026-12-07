# Architecture: build outputs do not stop a wave, /implement runs from the root, and a relaunch does not fail on moved line ranges (issues 183, 184, 166; agentic-flow 2.24.10)
Type: fix · Size: standard

## 1. Goal

Three bugs from the xmm-test-tool nightly:

- **#183.** In cycle 28 a package ran `go build` without `-o`. The binary it left in the module root belongs to no zone, so the whole wave ended in `REVIEW` even though all six packages did their work. After this change:
  - an untracked build output (a native binary or library) is not a change;
  - the architect declares the project's build outputs in `ignore`;
  - each package's brief says where to build.
- **#184.** The gatekeeper inherits the session's working directory. After a `cd` into a subfolder it cannot find `.claude/bin/agentic.py`, and the run stops at `prepare`. The issue does not quote the message. Reading the code, a missing script gives a reply with no JSON, so today the run stops with `LOST` ("the gatekeeper returned no usable result"), which hides the cause. After this change, `/implement` moves to the project root before anything else, and that failure stops with a message that names the real cause.
- **#166 (reopened).** `/implement` runs `agentic.py validate` before it launches. `validate` checks every `mirror` line range and every section 4b `file:line` against the working tree. When a run that already edited those files is launched again, `validate` fails and sends the person back to `/architect`. After this change, a range that no longer fits a file with uncommitted changes is a warning, not an error.

## 2. Scope

### Included

- `stage.py`: more entries in `DEFAULT_IGNORE`, and untracked executable binaries without an extension count as build outputs.
- `brief.py`: the commands block says where to build and that inline code is refused (design 0047).
- `architect.md`: the `ignore` guidance names build outputs.
- `/implement`: a sentence before the numbered pre-flight list that moves to the project root (the folder holding `.claude/bin/agentic.py`).
- The native workflow: a gatekeeper reply that could not find `agentic.py` stops prepare with `NOT_AT_ROOT`, tested in `test_workflow.mjs`. The fallback engine needs no change: it runs `agentic.py` itself with `cwd=ROOT` and an absolute path (`.claude/bin/launch.py:484`).
- `manifest_check.py` and `agentic.py validate`: a range on a file with uncommitted changes becomes a warning.
- Release 2.24.10.

### Excluded (non-goals)

- Issue 185, a flaky test in a fix cycle: it is the next cycle.
- Moving build outputs aside, or deleting them.
- Tracked binaries: git tracks them, so they still count as changes.
- Comparing ranges against the design's commit. The user chose the warning instead.

## 3. Stack

Python 3.9+ (standard library only), and the Node.js the CI uses for `test_workflow.mjs`.

- Unit and acceptance tests: `python3 -m unittest discover -s .claude/bin -p "test_*.py"`
- The workflow: `node .claude/bin/test_workflow.mjs`
- Quality limits: `python3 .claude/bin/agentic.py quality`

## 4. Repository structure

```
.claude/bin/stage.py                     WP-01  DEFAULT_IGNORE gains build outputs; is_build_output; check_stage uses it
.claude/bin/brief.py                     WP-01  COMMANDS_TEXT: where to build, inline code refused
.claude/commands/architect.md            WP-01  the `ignore` bullet names build outputs
.claude/bin/test_build_outputs.py        WP-01  new: unit tests of is_build_output
.claude/commands/implement.md            WP-02  a sentence before the pre-flight list: cd to the repository root
.claude/workflows/agentic-implement.js   WP-02  NOT_AT_ROOT; seq() keeps a missing-script reply as a step; prepare names it
.claude/bin/test_workflow.mjs            WP-02  a `missingScript` key in simulate and one test
.claude/bin/manifest_check.py            WP-03  dirty_files, range_state; a moved range is a warning
.claude/bin/agentic.py                   WP-03  validate prints the moved-range warnings
.claude/bin/test_moved_ranges.py         WP-03  new: unit tests of range_state and the warnings
docs/how-it-works.md                     WP-04
.claude-plugin/plugin.json               WP-04  2.24.10
.claude/bin/upgrade.py                   WP-04  NOTES["2.24.10"]
.claude/flow-budget.json                 WP-04
.claude/bin/test_acceptance_v222.py      WP-04  its version pin
.claude/bin/test_cycle_h.py              AT     the acceptance tests of this design
.claude/flow-history.json                by hand, last commit
docs/architecture/0048-*.md, README.md   by hand, when the design is approved (archive)
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| `DEFAULT_IGNORE` lists tool caches and `.agentic-tmp/`, but no build outputs | `.claude/bin/stage.py:30-34` | Gains `*.exe`, `*.dll`, `*.so`, `*.dylib`, `*.o`, `*.obj`, `*.a`, `*.lib` | read |
| `check_stage` counts a path as changed when its digest moved and it is tracked or not ignored (`p in tracked or not ignored(p, patterns)`); an unowned change prints `OUTSIDE OWNERSHIP` and the stage fails | `.claude/bin/stage.py:157-188` | The filter also skips `is_build_output(p)` for untracked paths; tracked paths keep counting | read |
| `ignored(path, patterns)`: a folder pattern ends in `/`; any other pattern is matched with `fnmatch` against the path and its basename | `.claude/bin/core.py:292-300` | Unchanged | read |
| The hook's shell-write rule also allows `DEFAULT_IGNORE` paths | `.claude/bin/guardrail.py:425-434` | It gains the new globs without any edit | read |
| The test pattern for stage checks: commit, `snapshot 1`, `as_agent()`, write files, `check-wave 1` gives exit 0 or 3 and the paths in stdout | `.claude/bin/test_agentic.py:1330-1363` | Mirrored by the acceptance tests of AC-001 | read |
| `COMMANDS_TEXT` and `commands_block(manifest)`: the block appears only when the manifest has `verify` (other than tests) or `allow_bash`; it still says inline `powershell -Command` "can be refused (auto mode judges it)" | `.claude/bin/brief.py:84-101` | The text is replaced (section 6) | read |
| Tests that read the commands block check only its heading and the acceptance command | `.claude/bin/test_brief_commands.py:15-27`, `.claude/bin/test_cycle_c.py:150-160` | Still hold after the change | read |
| The architect's `ignore` bullet | `.claude/commands/architect.md:221` | Gains the build outputs (section 6) | read |
| `/implement` pre-flight steps 1-7, `validate` at step 3 | `.claude/commands/implement.md:16-25` | A sentence goes before the numbered list (see the `test_definitions.py` row) | read |
| `AGENTIC = 'python3 .claude/bin/agentic.py'` is relative; `gate()` tells the gatekeeper "from the repo root" but it runs in the directory it inherits | `.claude/workflows/agentic-implement.js:22`, `.claude/workflows/agentic-implement.js:104-107` | Not changed: the permission rule is `Bash(python3 .claude/bin/agentic.py:*)` (`.claude/settings.json:4`) | read |
| Prepare is one gatekeeper call, `seq hooks-check + pipeline-plan + briefs`. `seq()` returns `null` for a reply with no JSON unless it is exit 124, which becomes a whole-call step; `seqRetry` retries a crash once; with `first` null the run stops with `LOST` | `.claude/workflows/agentic-implement.js:115-145`, `.claude/workflows/agentic-implement.js:855-864` | A missing script (`can't open file` … `agentic.py`) also becomes a whole-call step, so `hookStep` holds it and prepare stops with `NOT_AT_ROOT` | read |
| `HOOKS_DEAD`, `LOST` and `RELAUNCH` are written inline in the JS | `.claude/workflows/agentic-implement.js:366-372` | `NOT_AT_ROOT` goes next to them | read |
| The JS harness: `simulate(scenario)` answers the gatekeeper; `gateTimeoutOn` makes a whole `seq` call reply with exit 124; each test prints `ok   <name>` | `.claude/bin/test_workflow.mjs:52-62`, `.claude/bin/test_workflow.mjs:392-399` | `missingScript: true` makes every gatekeeper call reply exit 2 with Python's `can't open file` text | read |
| The fallback engine runs `agentic.py` with `cwd=ROOT` and an absolute path, so it cannot hit this | `.claude/bin/launch.py:484` | No Python change; no conformance scenario | read |
| The gatekeeper does inherit the session's directory: the field report of #184 is a `cd` in the orchestrator breaking prepare. The report does not include the gatekeeper's output, so the exact message seen is not known; another cause (the hook's heartbeat written under another root, `guardrail.py:645-660`) would give `HOOKS_DEAD` instead | issue 184 | Moving the session to the project root before launching covers both; `NOT_AT_ROOT` names the missing-script case | inferred |
| A test pins that the first numbered pre-flight step is `agentic.py hooks-check` | `.claude/bin/test_definitions.py:599-604` | The root check is a sentence before the numbered list, not a step `0.` | read |
| `mirror_errors(wp, references)` and `reference_ok(token)` count a file's lines and fail a range outside them; `provenance_problems` returns `(errors, warnings)` | `.claude/bin/manifest_check.py:361-387`, `.claude/bin/manifest_check.py:475-511` | A range that is out on a file with uncommitted changes returns no error, and becomes a warning instead | read |
| `cmd_validate` checks references, then prints `warning:` lines (complexity, provenance warnings, reused criteria, timeouts) | `.claude/bin/agentic.py:211-218` | It also prints the moved mirror ranges | read |
| Tests that pin range errors | `.claude/bin/test_field_fixes.py:126-130`, `.claude/bin/test_manifest_check.py:143-147`, `.claude/bin/test_manifest_check.py:205-215` | The first two run in-process against the flow's own repo and hold while `.gitignore` and `.claude/bin/agentic.py` are clean; the third uses `Repo` (`git init`, no commit), so no file is dirty. The new unit tests pass `dirty` explicitly instead of reading the repo's state | read |
| Sizes (wc -l): `stage.py` 480 lines, `manifest_check.py` 572 (limit 800, no stored size); `agentic-implement.js` 1215 against a stored 1215 (allowance 1245) | `.claude/quality-baseline.json:54-57` | The JS gains about 10 lines | read |

## 5. Data model

No persistent data.

## 6. Contracts between modules

```python
# .claude/bin/stage.py
DEFAULT_IGNORE  # gains "*.exe", "*.dll", "*.so", "*.dylib", "*.o", "*.obj", "*.a", "*.lib"
def is_build_output(rel):
    """True for a file at ROOT/rel with no suffix, the executable bit (os.access X_OK) and a NUL byte in its first
    8192 bytes: a native binary a build left (go build without -o). False for anything else, a missing file
    included; never raises (an OSError gives False)."""
# check_stage: changed = ... if before.get(p) != after.get(p) and (p in tracked or not (ignored(p, patterns) or
#              is_build_output(p)))
```

```python
# .claude/bin/brief.py, COMMANDS_TEXT, replacing its last sentence ("A command outside these rules, ...")
"Build into `.agentic-tmp/` (for example `go build -o .agentic-tmp/`) or into the output path the plan names: a "
"build output left in the repository outside your zone can stop the wave. Code written inline (`python -c`, "
"`node -e`, `powershell -Command`) and in-place edits (`sed -i`) are refused by the hook: write files with Write or "
"Edit. A command outside these rules can be refused (auto mode judges it); list a check you could not run in "
"`not_checked`.\n\n"
```

```markdown
<!-- .claude/commands/architect.md, the ignore bullet -->
- **`ignore` (optional):** build or test artefacts that belong to nobody, for example `["dist/", "*.log"]`. Name the project's build outputs here (`bin/`, `target/`, a binary named after the module), so a build left behind does not stop a wave; untracked native binaries and libraries (`*.exe`, `*.dll`, `*.so`, `*.o`…) are ignored by default.
```

```js
// .claude/workflows/agentic-implement.js
const NOT_AT_ROOT = 'the gatekeeper could not find .claude/bin/agentic.py: it runs in the directory the session is in, '
  + 'so launch /implement from the repository root (cd there, or start Claude Code there), then ' + RELAUNCH
// a reply naming agentic.py with "can't open file" or "No such file or directory"
const missingScript = out => ...
// seq(): a reply with no JSON that is exit 124 OR missingScript(output) becomes
//   { steps: [{ cmd: `seq ${cmds.join(' + ')}`, exit_code, output }] }   (it is otherwise null, as today)
// prepare: hookStep failed -> stop('prepare', exit 124 ? LOST : missingScript(hookStep.output) ? NOT_AT_ROOT
//   : HOOKS_DEAD, { gate: hookStep })
```

```js
// .claude/bin/test_workflow.mjs: simulate({ missingScript: true }) answers every gatekeeper call with
//   { exit_code: 2, output: "python3: can't open file '/repo/sub/.claude/bin/agentic.py': [Errno 2] No such file or directory" }
test('a gatekeeper outside the repository root stops the run with its cause', ...)
//   result.failed_stage === 'prepare', detail starts with NOT_AT_ROOT's opening words, no agent but the gatekeeper ran
```

```markdown
<!-- .claude/commands/implement.md, section 1, a sentence right under the heading, before the numbered list -->
First make sure the current directory is the project root, the folder that holds `.claude/bin/agentic.py`: if it is not, `cd` to `$CLAUDE_PROJECT_DIR` when it is set, else to the output of `git rev-parse --show-toplevel`, and check that `.claude/bin/agentic.py` exists there (if not, stop and tell the user to start Claude Code in the project's root). Every command of the flow, and the workflow's gatekeeper, runs from that root, since `.claude/bin/agentic.py` is a relative path.
```

```python
# .claude/bin/manifest_check.py
def dirty_files():
    """The paths with uncommitted changes against HEAD (`git diff --name-only --relative -z HEAD`, run with
    cwd=ROOT, staged and unstaged): a run's own edits. An empty set when git fails (no repo, no commit)."""

def range_state(rel, start, end, dirty):
    # dirty: a set of repo-relative paths. dirty_files() runs `git diff --name-only --relative -z HEAD` with cwd=ROOT,
    # so the paths are relative to ROOT even when ROOT is a subfolder of the git repo.
    """"missing" (the path leaves the repo or is not a file), "ok", "moved" (outside the file's lines, and rel is in
    dirty) or "out" (outside, rel not in dirty)."""

def moved_mirror_warnings(manifest):
    """One warning per mirror reference whose range_state is "moved", as
    f"{wp_id}: mirror {ref} no longer fits {rel}, which has uncommitted changes: not checked"."""
# One way to pass the set: validate(manifest, references=True, dirty=None) -> package_errors(..., dirty) ->
#   mirror_errors(wp, references=True, dirty=frozenset()); provenance_problems(text, references=True, dirty=None);
#   moved_mirror_warnings(manifest, dirty=None). A None `dirty` at validate, provenance_problems or
#   moved_mirror_warnings means dirty_files(); mirror_errors' default (empty) means "nothing is dirty".
# cmd_validate computes dirty_files() once and passes it to require_valid/validate, plan_provenance/
#   provenance_problems and moved_mirror_warnings (require_valid and plan_provenance gain a `dirty=None` argument).
# references=False (pipeline-plan, open-stage, briefs) never runs git.
# mirror_errors: "moved" is no error; "missing" and "out" keep today's messages.
# provenance_problems: a read row whose bad token is "moved" gives the warning
#   f"section 4b, row {n}: {token} no longer fits a file with uncommitted changes: not checked" instead of an error.
```

```python
# .claude/bin/agentic.py, cmd_validate: the printed warnings also include moved_mirror_warnings(manifest).
```

## 7. Conventions

- Mirror the module being edited: no type annotations (this goes against `.claude/rules/agentic/python.md`, which asks for them on public signatures; the existing modules have none, and section 4b's style wins by precedence), short functions, early returns, and a comment naming the design (0048) where behaviour changes.
- Lines of at most 120 characters (a new file has no long-line allowance). Functions of at most 60 lines.
- `dirty_files()` is computed once per `validate` and passed to `range_state`. Do not run git once per reference.
- Every new line of `agentic-implement.js` is at most 120 characters: the file is at its stored size, and nobody owns `quality-baseline.json`.
- The acceptance tests are named `test_ac_00N_<behaviour>`, so the validations can select them with `-k ac_00N`.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · An untracked build output does not stop a wave (#183)
  - Scenario: `Repo(MANIFEST)`. The repo commits `src/a.py` and a tracked `bin/tool.exe`, then runs `snapshot 1` and `as_agent()` (as `.claude/bin/test_agentic.py:1330-1363` does).
  - Action: write `src/a.py` (owned by WP-01). Then write these untracked files:
    - `next/xmm-next.exe`;
    - `lib/x.so`;
    - `obj/a.o`;
    - `next/xmm-next` with bytes `b"\x7fELF\x00\x01"`, mode 0o755.
    
    Then run `check-wave 1`.
  - Expected: exit 0, and stdout has no `OUTSIDE OWNERSHIP`. Then each of these, with a fresh snapshot, gives exit 3 and its path in stdout:
    - `tools/run` holding `#!/bin/sh\necho hi\n`, mode 0o755;
    - `data/blob` holding `b"\x00\x01"`, mode 0o644;
    - the tracked `bin/tool.exe`, modified.
  - Must not: ignore a text script, a non-executable file or a tracked file.
  - Check: `test_cycle_h.py`. The mode cases are skipped on Windows. Fails on `main` (exit 3).
  - WP: WP-01

- AC-002 · The brief and the architect say where builds go (#183)
  - Scenario: `brief.commands_block({"verify": {"lint": "x"}, "allow_bash": []})`, and the text of `.claude/commands/architect.md`.
  - Expected:
    - the block holds `.agentic-tmp/`, `go build -o` and `Write or Edit`;
    - the block does not hold `inline \`powershell -Command\`, can be refused`;
    - the architect's line starting with `- **\`ignore\`` holds `build outputs` and `*.exe`.
  - Must not: drop the block's existing heading or its `agentic.py acceptance` sentence.
  - Check: `test_cycle_h.py`.
  - WP: WP-01

- AC-003 · A gatekeeper outside the root stops with the real cause (#184)
  - Scenario: the JS harness with `simulate({ missingScript: true })`. Every gatekeeper call replies exit 2 with `python3: can't open file '/repo/sub/.claude/bin/agentic.py': [Errno 2] No such file or directory`.
  - Action: run `node .claude/bin/test_workflow.mjs`.
  - Expected:
    - exit 0;
    - stdout holds `ok   a gatekeeper outside the repository root stops the run with its cause`;
    - stdout still holds `ok   a gatekeeper timeout is not retried`;
    - the conformance scenarios still pass, so the `HOOKS_DEAD` scenario is unchanged;
    - in `.claude/commands/implement.md`, a line holding `git rev-parse --show-toplevel` and `cd` comes before the line holding `agentic.py validate`;
    - the first numbered pre-flight step still holds `agentic.py hooks-check`.
  - Must not: stop with `LOST` or `HOOKS_DEAD` for a missing script.
  - Check: `test_cycle_h.py` runs the harness and reads `implement.md`. It fails on `main`, where the named test does not exist.
  - WP: WP-02

- AC-004 · A range moved by the run's own edits is a warning (#166)
  - Scenario: a `Repo`. Its `architecture.md` holds the manifest, with WP-01's `mirror` set to `["src/a.py:1-3"]`, and a section 4b table with one `read` row citing `` `src/a.py:1-3` ``. `src/a.py` has 3 lines. Commit everything.
  - Action: overwrite `src/a.py` with 1 line (not committed), then run `validate`.
  - Expected:
    - exit 0;
    - stdout holds two `warning:` lines naming `src/a.py:1-3`, one for the mirror and one for section 4b, each holding `uncommitted changes`.
    
    Then three cases fail, each with exit 1:
    - commit the 1-line file and run `validate` again: stderr holds `out of range`;
    - delete `src/a.py` without committing: stderr holds `does not exist`;
    - in a repo with no commit: a 1-line `src/a.py` cited as `src/a.py:1-3` gives `out of range`.
  - Must not: accept a missing file, or an out-of-range reference on a clean file.
  - Check: `test_cycle_h.py`. Fails on `main` (exit 1).
  - WP: WP-03

- AC-005 · Docs and release 2.24.10
  - Scenario: the flow's own repository.
  - Expected:
    - `plugin.json` version is at least 2.24.10;
    - `upgrade.NOTES` has `"2.24.10"` directly before `"2.24.9"`, and its text names `183`, `184` and `166`;
    - `docs/how-it-works.md` holds `is_build_output` or `build outputs`, and does not hold `2.24.10`;
    - `test_acceptance_v222.py` pins no `"2.24.9"` beside `plugin[`;
    - `agentic.py quality` exits 0.
  - Must not: pin a version in the docs.
  - Check: `test_cycle_h.py`, skipped outside the flow's repo.
  - WP: WP-04

### Work packages

#### WP-01 · Build outputs (#183)

- Wave: 1.
- Files: `.claude/bin/stage.py`, `.claude/bin/brief.py`, `.claude/commands/architect.md`, `.claude/bin/test_build_outputs.py`.
- Contracts: implements `DEFAULT_IGNORE`, `is_build_output`, the `check_stage` filter, `COMMANDS_TEXT` and the architect bullet.
- ACs: AC-001, AC-002.
- Patterns to mirror:
  - `.claude/bin/stage.py:157-188`;
  - `.claude/bin/test_agentic.py:1330-1363`.
- Gotchas:
  - `is_build_output` runs only for untracked paths. Keep the `p in tracked or …` order, so git's files are never read.
  - Read at most 8192 bytes, with `open(..., "rb")`.
  - On Windows, `os.access(X_OK)` is true for every file; the NUL-byte test still keeps text files out.
- Validation:
  - `python3 -m unittest discover -s .claude/bin -p test_build_outputs.py`;
  - `python3 -m unittest discover -s .claude/bin -p test_agentic.py`;
  - `python3 -m unittest discover -s .claude/bin -p test_brief_commands.py`;
  - `python3 -m unittest discover -s .claude/bin -p test_cycle_h.py -k ac_001 -k ac_002`.

#### WP-02 · The repository root (#184)

- Wave: 1.
- Files: `.claude/commands/implement.md`, `.claude/workflows/agentic-implement.js`, `.claude/bin/test_workflow.mjs`.
- Contracts: implements `NOT_AT_ROOT`, `missingScript`, the `seq()` whole-call step, prepare's reason, the harness key and its test, and the sentence in `implement.md`.
- ACs: AC-003.
- Patterns to mirror:
  - `.claude/workflows/agentic-implement.js:115-145`;
  - `.claude/bin/test_workflow.mjs:392-399`.
- Gotchas:
  - `seqRetry` runs a step with exit 2 and no JSON once more. That is harmless here: the second answer is the same.
  - The conformance dump must not change. The `missingScript` key is a harness option, not a conformance scenario.
- Validation:
  - `node .claude/bin/test_workflow.mjs`;
  - `python3 -m unittest discover -s .claude/bin -p test_definitions.py`;
  - `python3 -m unittest discover -s .claude/bin -p test_pipeline.py`;
  - `python3 -m unittest discover -s .claude/bin -p test_cycle_h.py -k ac_003`.

#### WP-03 · Moved ranges (#166)

- Wave: 1.
- Files: `.claude/bin/manifest_check.py`, `.claude/bin/agentic.py`, `.claude/bin/test_moved_ranges.py`.
- Contracts: implements `dirty_files`, `range_state`, `moved_mirror_warnings`, the changes to `mirror_errors` and `provenance_problems`, and `cmd_validate`.
- ACs: AC-004.
- Patterns to mirror:
  - `.claude/bin/manifest_check.py:361-387`;
  - `.claude/bin/manifest_check.py:475-511`.
- Gotchas:
  - `mirror_errors` and `reference_ok` are called per package and per token, so pass `dirty` down instead of calling git each time. A module-level cache that `validate` fills once is acceptable.
  - `references=False` keeps today's behaviour: no lookup.
  - `manifest_check` must not be imported by the hook (design 0025); this change adds no import to `guardrail.py`.
- Validation:
  - `python3 -m unittest discover -s .claude/bin -p test_moved_ranges.py`;
  - `python3 -m unittest discover -s .claude/bin -p test_manifest_check.py`;
  - `python3 -m unittest discover -s .claude/bin -p test_field_fixes.py`;
  - `python3 -m unittest discover -s .claude/bin -p test_cycle_h.py -k ac_004`.

#### WP-04 · Docs and release 2.24.10

- Wave: 2.
- Files: `docs/how-it-works.md`, `.claude-plugin/plugin.json`, `.claude/bin/upgrade.py`, `.claude/flow-budget.json`, `.claude/bin/test_acceptance_v222.py`.
- ACs: AC-005.
- Patterns to mirror: `.claude/bin/upgrade.py:156-163`.
- Gotchas:
  - `NOTES["2.24.10"]` goes directly above `"2.24.9"`.
  - Old versions in acceptance files are written split (`"2.24." + "9"`).
  - Measure the budget last, then run `agentic.py flow-history` in the last commit.
- Validation (by hand):
  - `python3 -m unittest discover -s .claude/bin -p "test_*.py"`;
  - `python3 -m unittest discover -s acceptance`;
  - `python3 -m unittest discover -s qa`;
  - `node .claude/bin/test_workflow.mjs`;
  - `python3 .claude/bin/agentic.py quality`.

```json wp-manifest
{
  "maintainer": true,
  "stack": ["python", "typescript"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(node .claude/bin/test_workflow.mjs)", "Bash(python3 .claude/bin/agentic.py quality)"],
  "acceptance": {"files": [".claude/bin/test_cycle_h.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_h.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": ["docs/assets/"], "codemap": null},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [], "files": [".claude/bin/stage.py", ".claude/bin/brief.py", ".claude/commands/architect.md", ".claude/bin/test_build_outputs.py"],
     "acs": ["AC-001", "AC-002"], "mirror": [".claude/bin/stage.py:157-188", ".claude/bin/test_agentic.py:1330-1363"]},
    {"id": "WP-02", "wave": 1, "depends_on": [], "files": [".claude/commands/implement.md", ".claude/workflows/agentic-implement.js", ".claude/bin/test_workflow.mjs"],
     "acs": ["AC-003"], "mirror": [".claude/workflows/agentic-implement.js:115-145", ".claude/bin/test_workflow.mjs:392-399"]},
    {"id": "WP-03", "wave": 1, "depends_on": [], "files": [".claude/bin/manifest_check.py", ".claude/bin/agentic.py", ".claude/bin/test_moved_ranges.py"],
     "acs": ["AC-004"], "mirror": [".claude/bin/manifest_check.py:361-387", ".claude/bin/manifest_check.py:475-511"]},
    {"id": "WP-04", "wave": 2, "depends_on": ["WP-01", "WP-02", "WP-03"], "files": ["docs/how-it-works.md", ".claude-plugin/plugin.json", ".claude/bin/upgrade.py", ".claude/flow-budget.json", ".claude/bin/test_acceptance_v222.py"],
     "acs": ["AC-005"], "mirror": [".claude/bin/upgrade.py:156-163"]}
  ]
}
```

## 9. Test strategy

- Unit tests: `test_build_outputs.py` (WP-01), the new harness test in `test_workflow.mjs` (WP-02) and `test_moved_ranges.py` (WP-03).
- Acceptance tests: `test_cycle_h.py`, written first. AC-001, AC-003 and AC-004 fail on `main`.
- The plan is executed by hand (`"maintainer": true`). The new tests also run with `.claude/rules` moved away.

## 10. Decisions

| Decision | Discarded | Why |
|---|---|---|
| Untracked native binaries and libraries are ignored by default; the architect names other outputs; the brief says where to build (user's choice) | Guidance only; extensions only | One forgotten `-o` cost a whole wave. A binary without an extension (Go on Linux) has no glob to match |
| A build output is told apart by the executable bit plus a NUL byte | The executable bit alone | A new shell script with the executable bit is source, not output |
| `/implement` moves to the root, and the failure names its cause (user's choice) | The gatekeeper runs `cd`; absolute paths | Both would change the gatekeeper's command, which the permission rule `Bash(python3 .claude/bin/agentic.py:*)` allows only in its relative form |
| A moved range on a file with uncommitted changes is a warning (user's choice) | Compare with the design's commit; ask the architect to write paths only | It is deterministic and cheap; the design's commit may not exist, and a written rule would not stop the failure |
| The missing-script stop lives only in the native workflow (found by the plan review) | A conformance scenario in both engines | Prepare is one `seq` call whose missing-script reply has no JSON; the fallback engine runs `agentic.py` with `cwd=ROOT` and an absolute path, so it cannot hit this |
| Issue 185 goes to its own cycle | Bundle it | It changes both engines' fix routing and needs its own conformance work |
| Version 2.24.10 | 2.25.0 | These are fixes |

## 11. Risks and open questions

- An untracked binary that existed when the stage opened and is then deleted or rebuilt (`go clean`, a second build) still counts as a change: a missing file cannot be read. This is not handled here.
- A project that tracks no binaries but builds one inside a package's zone still gets that file counted as the package's change. This is harmless, as it is today.
- A plan written while the tree has uncommitted edits gets warnings, not errors, for ranges in those files. A wrong range there is caught only once the file is committed.
- The hook's shell-write rule allows `DEFAULT_IGNORE` paths, so a package can now write `*.so`, `*.a` or `*.lib` through the shell into another zone without being refused at once. `check_stage` still counts a tracked one.
- `NOT_AT_ROOT` matches Python's English error text. A localised Python is not covered (not measured).
- `test_lean`'s budget check is red between wave 1 and WP-04.
- Rollback: install 2.24.9.

## Annex A · Changes from the code review

A clean-context review of the implementation found two gaps, closed before merging:

- `missingScript` matches only Python's own `can't open file '…agentic.py'` message, and only prepare keeps such a reply as a step (`seqRetry(..., 'prepare', true)`). Other `seq` calls return `null` as before, so a traceback that mentions `agentic.py` cannot turn into a fake step.
- `is_build_output` checks the magic number of a native executable (ELF, PE `MZ`, Mach-O) instead of any NUL byte, and refuses symlinks. On Windows, where every file passes `X_OK`, a data file with no extension, or a UTF-16 text file, is not ignored.
- `dirty_files` returns an empty set when git is not installed, and `range_state` compares the path in its POSIX form.
- Known and accepted: `*.obj` also names Wavefront meshes, and the globs are case-sensitive on POSIX (`FOO.EXE` still counts).

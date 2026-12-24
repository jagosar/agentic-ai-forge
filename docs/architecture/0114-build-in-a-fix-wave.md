# Architecture: once the builder's wave is over, `agentic.py acceptance` builds a stale output itself, one package at a time, and leaves no other file changed (issue 333; agentic-flow 2.46.1, lot 3 of 3)
Type: fix · Size: standard

Executed by hand by the maintainer, tests first: each test of `.claude/bin/test_cycle_zzx.py` that tells the new behaviour fails on release/2.46.1 at lot 2. Written with the session's model; the model gate was not asked again for this delivery.

## 1. Goal
With `acceptance.build` in the manifest, acceptance reads a build output that one package builds. In a fix wave the builder's wave is long over and the output exists, but any fix makes it stale: `agentic.py acceptance` then prints `STALE BUILD` and does not run, and the guard refuses the build to the packages of the builder's wave and of earlier ones. So they fix blind, and the next verification finds what they could not see. From the close of the builder's wave on, `agentic.py acceptance` must build the output itself and then run the tests.

Design 0099 left this out because its version learnt from an earlier build whether a build changes files git sees, and one whose generated files were up to date passed for one that changes none, and later stopped the run. This design learns nothing: after each of its builds it puts back the builder's files as they were.

Reproduction: `test_cycle_zh.Repo` with `build.by` WP-02, its wave closed, and a source of WP-01 newer than the output: `agentic.py acceptance` prints `STALE BUILD: src/a.py is newer than the newest build output (out/app.js); ...` and exits 3, on release/2.46.1 at lot 2.

## 2. Scope

### Included
- A new module, `build_output.py`: when the flow may build, the build itself, what it puts back and the record of it.
- `agentic.py acceptance` (`stage.agent_acceptance`) builds when the output is stale and the builder's wave is over.
- `stage.stale_build` reads the record: a build of the flow that failed leaves the output stale; one that passed leaves it current although a bundler kept an unchanged file's old time.
- `command_log.run_logged`: a stored result is replayed only over the build output it was stored with, and a result says when the output changed under it.
- The stop gate does not judge a red whose output changed under it.
- The texts: `architect.md`, the guard's refusal, `docs/how-it-works.md`.
- The release: notes of 2.46.1, `plugin.json`, the test that pins 2.46.0, the flow's history.

### Excluded (non-goals)
- Building before the builder's wave has closed, with no `acceptance.build.by` or with no `verify.build`: as today.
- Building in the stop gate: it lets through or refuses as today.
- The engines (JS and Python): nothing changes in them.
- `agentic.py suite`, `verify` and `baseline`: they run when no package is writing, and `verify` builds first.
- Leaving test files out of the sources compared: the plan names its sources.

## 3. Stack
Python 3.9+ standard library and `unittest`. Commands: `python3 -m unittest discover -s .claude/bin -p "test_*.py"`, `python3 .claude/bin/agentic.py quality`.

## 4. Repository structure
```
.claude/bin/build_output.py       WP-01  new
.claude/bin/stage.py              WP-01  stale_build, agent_acceptance, open_stage, close_stage, gate_check
.claude/bin/command_log.py        WP-01  run_logged, _run_once, _replayable; run_fresh
.claude/bin/guardrail.py          WP-01  the text of two refusals
.claude/bin/installer.py          WP-01  INSTALL_BIN
.claude/commands/architect.md     WP-01  acceptance.build
docs/how-it-works.md              WP-01  the stop gate's entry
.claude/bin/upgrade_notes.py      WP-01  notes of 2.46.1 (issues 336, 349, 333)
.claude-plugin/plugin.json        WP-01  2.46.1
.claude/bin/test_cycle_zzp.py     WP-01  its pin of the version of plugin.json goes
.claude/flow-budget.json          WP-01  measured
.claude/bin/test_cycle_zzx.py     AT
.claude/flow-history.json         maintainer (last commit)
docs/architecture/0114-build-in-a-fix-wave.md   maintainer (archive copy), with its row in docs/architecture/README.md
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| When an output is stale | `.claude/bin/stage.py:390-409` | the newest source file is newer than the newest output file, or there is no output; the line says what to do | read |
| Who waits for the builder | `.claude/bin/stage.py:411-420` | a package of the builder's wave or an earlier one: the gate lets it through on a stale output, the guard refuses it the build | read |
| What an agent runs | `.claude/bin/stage.py:422-438` | stale: prints the line and returns 3; else runs and shows | read |
| The gate | `.claude/bin/stage.py:665-698` | stale: lets a waiting package through, refuses another; it runs inside the hook, so it prints nothing on stdout | read |
| The refusal of a stale report | `.claude/bin/guardrail.py:348-351` | adds "Run the build, then `agentic.py acceptance`"; `.claude/bin/test_cycle_z.py:98-103` pins "Run the build" for a manifest with no `by` | read |
| A stage opened after a fix wave | `.claude/bin/pipeline_repair.py:221-238` | the repair of the acceptance tests opens the acceptance stage after the last fix wave, and its agent runs acceptance: the last wave opened does not say who may write | read |
| The guard's refusal | `.claude/bin/guardrail.py:403-405` | `build_waits` and the whole build command; the file has 800 lines, its limit | read |
| A stage opens and closes | `.claude/bin/stage.py:467-489`, `.claude/bin/stage.py:491-550` | waves have a number as label; `ok` holds the close's result; `--expect red` without `--amended` is a run's wave 0 | read |
| Who may write in a stage | `.claude/bin/stage.py:212-269` | a file git sees that changed in the stage and that no owner of that stage owns is outside ownership, and stops the run | read |
| A command's run, its replay and its sharing | `.claude/bin/command_log.py:238-276` | the cache is keyed by the tree git sees; a build output is ignored by git, so it is not in the key | read |
| The store after a run | `.claude/bin/command_log.py:321-341` | `.last` for the callers that wait, the entry when the tree stood still | read |
| A lock with a deadline | `.claude/bin/compat.py:80-93` | `locked_within(fh, seconds)` yields whether it was taken; the system releases it when the process dies | read |
| A state file read and written under its lock | `.claude/bin/core.py:408-425` | `locked_json(path, fn)`: `fn` returns the new dict, or None to only read | read |
| The plan's identity | `.claude/bin/pins_scan.py:65-70` | `plan_title()`, imported inside functions: the hook does not load that module | read |
| The files git sees | `.claude/bin/stage.py:50-54` | `tracked_files()`, tracked or new and not ignored | read |
| The flow's budget | `.claude/bin/test_lean.py:44-73` | `code_lines` and `prompt_bytes` may not pass the numbers in `.claude/flow-budget.json`, which have no slack: set them to what is measured and say why | read |
| A new module is installed | `.claude/bin/installer.py:20-30` | every module of `.claude/bin` that is not a test is in `INSTALL_BIN` | read |
| The field's data | issue 333, its comments (context: nothing below depends on it) | quoted there: `git check-ignore` names the output folder, `git ls-files` lists nothing in it, `git status` is empty after a build; the sources have 375 files of the page, 23 generated by the same build and 1 public; WP-02, WP-03 and WP-05 were told `STALE BUILD` in fix wave 1 and WP-08, of wave 2, builds | inferred |

Why only the builder's files are put back: a file git sees that the build writes and the builder does not own already stopped the run in the builder's own wave, as outside ownership. In a fix wave of the builder itself its files are inside ownership, and it may be writing them: nothing is put back then.

## 5. Data model
`.claude/state/build.json`, written under its lock; unreadable or missing counts as `{}`:
- `over`: the plan's title, written by the good close of the builder's wave (a fix wave's too); null at the close of a run's wave 0 (`--expect red`, not amended). It counts only while it is the plan's title now.
- `open`: the ids of the owners of the last stage opened, of any kind (a wave's packages, those of `--only`, `AT`, `QA`...).
- `last`: the flow's last build: `{"ok": bool, "started": s, "ended": s or null}`, seconds since the epoch. Written before the build with `ok` false and `ended` null, and again after it.

`.claude/state/build.lock`: an empty file, locked during a build and the repetition of section 6.

A stored result of a command (cache entry and `.last`) gains `"outputs"`: the signature of the build output when it ended, or null with no `acceptance.build`. A result of `run_logged` carries `"rebuilt": true` when a build of the flow ran at some moment of the command.

## 6. Contracts between modules
```python
# .claude/bin/build_output.py  (imports core and compat; stage, command_log and pins_scan inside its functions)
def signature(manifest):
    """A hash of the paths and contents of the files under acceptance.build.outputs, "none" with no file; None when
    the manifest declares no well-formed acceptance.build. A file that vanishes is left out. Never raises OSError."""

def stage_opened(owners) / wave_closed(manifest, label) / run_started():
    """Write `open`; `over` when the label is the builder's wave; `over` null. A record that cannot be written is
    deleted: an old one would name other owners; with none the flow does not build, as before."""

def may_build(manifest):
    """True when the flow may build: outputs and sources well formed, `by` a package, verify.build a command, `over`
    this plan's title, `open` known, an output there already or a `last` build, and no output file that git sees, but
    one whose name starts with a dot (.gitkeep)."""

def verdict(manifest):
    """What the last build of the flow says of the output: None when it says nothing (no `last`, `over` not this
    plan's, no output file, or a newer build by someone else: `ended` is set and the newest output file is newer); "failed" when it did not
    pass or did not end; "old" when a source changed since; "current" otherwise. A source has changed when its time is
    later than `ended` for a file that no other owner has (the builder's or nobody's: the build may write it), and later than
    `started` for one of another package or of the acceptance or QA zone."""

def building():
    """True while a build of the flow runs: `last` has not ended and somebody holds the turn."""

def ran_since(start):
    """True when the flow's last build ended after `start`, or has not ended and somebody holds the turn: one that was
    killed has not ended either, and runs no more."""

@contextlib.contextmanager
def turn(seconds):
    """The build's lock, waiting at most `seconds`: yields whether it was taken, None when there are no locks here:
    then nothing is built, and `building` is false. `building` waits half a second for the lock, so two callers that only
    look do not take each other for a build."""

def build(manifest, seconds):
    """Runs verify.build once, for real, and returns its result (command_log.run_fresh). Before it, reads the files
    git sees that the builder owns, outside the outputs, with their times, unless the builder is in `open`; after it,
    passed, failed or out of time, writes back each one that differs with its old time, creates again one that is gone, and deletes
    a new one; it looks at `open` again first, and puts nothing back when the builder is there by then. Writes `last` before and after; a passed build whose files could not be put back counts as failed, with
    code 1 and the reason as its last tail line."""

# .claude/bin/command_log.py
def run_fresh(manifest, key, cmd, by, timeout):
    """_run_once with no cache entry (the flow's build: key "build", by "agent"): neither replayed, nor stored, nor shared; logged as any run."""
```
**`stage.stale_build`**: with a `verdict` of "current", None. With "failed": `STALE BUILD: the last build of <outputs> by the flow did not end well; <how>`. With "old": `STALE BUILD: a source changed after the last build of <outputs>; <how>`. With None, as today. `<how>` is "`agentic.py acceptance` builds it and runs." when `may_build`, else today's text. The module is imported inside the function, and only when `build.json` exists.

**`stage.agent_acceptance`**: when the output is stale and `may_build`:
1. takes the `turn` for what `command_log.timeout_for(0)` gives. Not taken, or with no time left to build: prints "BUILD: timed out waiting for another package's build; run it again" and returns 124;
2. looks again, inside the turn: another package may have built it. Still stale: `build` with the time left, shown with `show_run`. A code other than 0: prints the stale line and returns 3;
3. leaves the turn and runs the acceptance tests as today, with `timeout_for` the time spent so far.

After the tests, when the result is not 0 and carries `rebuilt`, another package built under them: it takes the turn, builds again if stale, and runs the tests once more inside the turn; that result is the answer. Without the turn in time, with no time for the tests or with an output that cannot be built, the first result stands. When the output is stale and not `may_build`: as today.

**`run_logged`**: `_run_once` puts in the result `outputs`, the signature after the command, and, when the key is not "build" and `ran_since` its start, `rebuilt`; a result with `rebuilt` is not stored in the cache entry, only in `.last`, whose caller sees the mark. `_replayable(entry, replay_failure, outputs)` gives a stored result only when its `outputs` (null when absent) is the signature now; `_shared` passes it on, and takes `.last` as today. A command that itself writes the outputs, the build or an acceptance that builds, is stored with what it left. With no `acceptance.build` nothing is hashed, `build_output` is not imported and everything is as today.

**`stage.gate_check`**: a stale output while `building` lets the report through; a red result with `rebuilt` lets the report through, as a command that could not be run.

**`stage.open_stage`** calls `stage_opened` with the owners it prints, only when the manifest declares `acceptance.build`, as the calls at the close; **`stage.close_stage`** calls `wave_closed` when a wave closes with `ok`, and `run_started` at a close with `--expect red` and not `--amended`.

**The guard's text**: "... builds the acceptance output (acceptance.build.by) in a later or the same wave; once that wave closed, `agentic.py acceptance` builds it: <cmd>". And the refusal of a stale report (`report_gate`) says "Run the build, then `...acceptance`" as today, or only "Run `...acceptance`" when the stale line says that the command builds it.

## 7. Conventions
The repository's own: lines of 120 characters, functions of 60 lines, files of 800. The hook path loads `stage` and `command_log`: `build_output` is imported inside functions, and only when the manifest declares `acceptance.build`. No model, no network.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-013 · A stale output is built once the builder's wave is over
  - Scenario: `by` is WP-03 of wave 2, which also owns `gen/`, and its wave closed; the output exists and is ignored by git; WP-01 changed its source.
  - Action: `agentic.py acceptance`.
  - Expected: runs `verify.build`, then acceptance over the new output; prints both; exits with acceptance's code. A later wave's package whose report is refused for the stale output is told to run `agentic.py acceptance`, not the build. A second call with nothing changed builds nothing. A build that keeps an unchanged output's old time counts as done.
  - Must not: build before that wave closed, under a plan with another title, after the wave 0 of a new run, with no `by`, with no `verify.build`, or with an output git sees: `STALE BUILD`, exit 3, as today.
  - Check: `.claude/bin/test_cycle_zzx.py`
  - WP: WP-01

- AC-014 · The build leaves no file outside its package changed
  - Scenario: the build also rewrites a tracked file of the builder, creates one and deletes one; the open wave is WP-01's.
  - Action: `agentic.py acceptance`, then the close of WP-01's wave.
  - Expected: the three are as they were, times included, and the close is OK. With the builder among the owners of the open stage nothing is put back. The same when the build fails or runs out of time, when the open stage is the acceptance tests' repair after a fix wave of the builder, and when it is the builder's wave opened with `--only` another package.
  - Must not: touch a file of WP-01 written while the build ran.
  - Check: `.claude/bin/test_cycle_zzx.py`
  - WP: WP-01

- AC-015 · A build that did not end well is never read
  - Scenario: a build that writes the output and exits 1; a record with `ended` null; a source of WP-01 written while the build ran.
  - Action: `agentic.py acceptance`, twice.
  - Expected: the failed build shows its output and the stale line, exit 3, and the next call builds again; the same after the killed one; the changed source makes the output stale for the next call. After a build by someone else, today's comparison of times decides, but after a killed one: the next call builds once more. With the output deleted, the output is built again.
  - Must not: run acceptance over that output.
  - Check: `.claude/bin/test_cycle_zzx.py`
  - WP: WP-01

- AC-016 · Two packages at once
  - Scenario: two `agentic.py acceptance` start together over a stale output; a red acceptance while a build of the flow ran; and a red one beside the record of a killed build.
  - Expected: one build; both return the result of the tests over the new output, run, shared or replayed. The red is run again inside the turn, and the second result is the answer; in the stop gate it lets the report through. Beside the killed build's record the gate refuses the red as today. While another package's build runs, the gate lets a stale report through: the output is being built, not refused.
  - Must not: refuse a report for a red read over a half-written output; run more than twice.
  - Check: `.claude/bin/test_cycle_zzx.py`
  - WP: WP-01

- AC-017 · A result is replayed only over its output
  - Scenario: a pass of acceptance stored; the output changes and the tree git sees does not.
  - Action: `run_logged` again; the same for the key "build"; the same with no `acceptance.build`.
  - Expected: the first two run again; the third replays, and hashes nothing.
  - Must not: store a pass read while the flow built; stop storing a command that writes the outputs itself.
  - Check: `.claude/bin/test_cycle_zzx.py`
  - WP: WP-01

- AC-018 · Release
  - Action: read the repository's files; `agentic.py version-check`.
  - Expected: `NOTES["2.46.1"]` has a `fix:` note for each of `#336`, `#349` and `#333`; `plugin.json` says 2.46.1; `architect.md` and `docs/how-it-works.md` say when the flow builds, and `architect.md` no longer says "The flow never builds"; `test_install.py`'s check that every module is shipped passes.
  - Must not: raise the prompt budget by more than 200 bytes.
  - Check: `.claude/bin/test_cycle_zzx.py`, marked `FLOW_REPO_ONLY`.
  - WP: WP-01

### Work packages

#### WP-01 · The flow builds the output
- Wave: 1. Files: section 4. ACs: AC-013 to AC-018.
- Patterns to mirror: `.claude/bin/run_base.py:1-49` (a small state module that never raises), `.claude/bin/stage.py:422-438`, `.claude/bin/command_log.py:238-276`.
- Gotchas:
  - an unknown time is not an old one: `ended` null means the build was killed;
  - times are compared, never the clock of another machine: `started` is `time.time()` right before the command, and files are stamped by the same system;
  - put a file back with its bytes and `os.utime(path, ns=...)`: a new time would make the generated sources newer than the output;
  - the tests of the design 0065 and 0074 files (`test_cycle_z.py`, `test_cycle_zh.py`) stay as they are: their stages never close the builder's wave;
  - `upgrade_notes.py` may not pass 700 lines (`test_cycle_zzp.py`), and has 681;
  - `guardrail.py` stays at 800 lines, and `close_stage` is at 60, its limit: its new lines go in helpers;
  - a stage's label is text and the manifest's `wave` a number: `wave_closed` compares them as text;
  - `_store` keeps every key of the result: `rebuilt` reaches a caller that waited through `.last`;
  - `stage.py` and `command_log.py` call each other's functions through the module, inside functions.
- Validation: `python3 -m unittest discover -s .claude/bin -p "test_*.py"`, `-s acceptance`, `-s qa`, `-s bench`, `-s bench/acceptance`, `node .claude/bin/test_workflow.mjs`, `python3 .claude/bin/agentic.py quality`, `python3 .claude/shared/shared_texts.py --check`.

```json wp-manifest
{
  "maintainer": true,
  "flow_version": "2.46.0",
  "stack": ["python"],
  "allow_bash": ["Bash(python3 -m unittest:*)"],
  "acceptance": {"files": [".claude/bin/test_cycle_zzx.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_zzx.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": [], "codemap": null},
  "pins": {"literals": ["The flow never builds"], "untouched": [
    {"file": "acceptance/test_docs.py", "reason": "it only checks that the README links to how-it-works.md"},
    {"file": "bench/acceptance/test_acceptance_bench.py", "reason": "it reads the version from plugin.json, whatever it is"},
    {"file": "bench/test_bench.py", "reason": "it reads the version from plugin.json, whatever it is"}]},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [],
     "files": [".claude/bin/build_output.py", ".claude/bin/stage.py", ".claude/bin/command_log.py", ".claude/bin/guardrail.py",
               ".claude/bin/installer.py", ".claude/commands/architect.md", "docs/how-it-works.md", ".claude/bin/upgrade_notes.py",
               ".claude-plugin/plugin.json", ".claude/bin/test_cycle_zzp.py", ".claude/flow-budget.json"],
     "acs": ["AC-013", "AC-014", "AC-015", "AC-016", "AC-017", "AC-018"],
     "mirror": [".claude/bin/run_base.py:1-49", ".claude/bin/stage.py:422-438", ".claude/bin/command_log.py:238-276"]}
  ]
}
```

## 9. Test strategy
The acceptance file first, red. A temporary repository (`test_agentic.Repo`) with a build that is a Python script, real stages opened and closed with `agentic.py`, and real child processes for the two callers at once. Then every suite as CI runs it, those the manifest's `verify` leaves out included.

The commands the manifest's `verify` leaves out are run by hand, all of them, before each commit.

## 10. Decisions
| Decision | Discarded | Why |
|---|---|---|
| Put the builder's files back after each build | Learning from earlier builds whether a build is clean (design 0099) | A build that finds its generated files up to date looks clean and is not: it is what stopped that design. Putting back needs no history. The next verification builds again, outside any stage, and leaves the generated files as they must be. |
| `agentic.py acceptance` builds | A build step in the engines before the fix wave | The output goes stale again with the first fix of the wave. And both engines would change. |
| | The packages type the build | They would race on the output and write the builder's generated files. |
| The lock covers the build, not the tests | One lock for both | Five packages of a fix wave would run their tests in a row. A red read while another built is repeated instead, once. |
| The mark of a build under a command comes from the build's record | Comparing the output before and after | An acceptance command that writes the output itself would never be stored, and the gate would let every red through. |
| Only a red is run again | A pass too | Every pass beside a build would wait for its turn, and the verification runs the whole command after its own build. |
| The gate does not build | Building in it | It runs in the hook, with its own time; a package that waits is let through today, and the verification follows. |
| A record per plan title, closed by the builder's wave | The mere existence of an output (the issue's proposal) | The field's repository keeps the output of its last cycle: in wave 1 of a new plan it exists too, and the builder has not worked yet. |
| The output's content goes with each stored result | Its time | A build that writes the same bytes keeps the results valid. |

## 11. Risks and open questions
Added after two code reviews, and not in the contracts above:
- `snapshot`, not `open_stage`, records who may write, so `run-wave` does too. The first wave a run opens clears `over` when it is the builder's or an earlier one: a relaunch of the same plan waits for the builder again.
- Every file of the builder is tried, its mode included. One that cannot be written now is kept in `.claude/state/build-originals.json` with a hash of what the build left in it: the next build of the same stage puts it back only if nobody has touched it since. A build that was killed is not put right: what it left cannot be told from a person's work.
- A source of another package that the build writes again alike is no change: contents are compared, not times (`last.late`). A `.gitkeep` is no output.
- A build that passes and leaves no output counts as failed. A build that ends while somebody looks at it counts as having run. The record is read under its lock. A repeated red that is again another caller's run over a build is run for real.
- A relaunch from the verification has a fix wave as its first wave: a verification of the same run in the log tells it from a relaunched wave, and `over` stays.
- Left as risks: a build whose `agentic.py` was killed may go on by itself, as any command of the flow, and write while the next one builds; and, below: the builder's own edits during another package's build. Building once more whenever the builder's files changed would close it, at the cost of one more build for almost every fix of the builder.
- A build killed by the system, not by its time limit, leaves the builder's files changed: the close of the wave reports them as outside ownership, with their paths.
- A test that reads a generated source, not the output, sees the old one until the next verification.
- In the builder's own fix wave, a source it edits while another package's build runs counts as written by the build, and the next acceptance may read the output without it. The verification builds again.
- A refactor has no red wave 0: rerun under the same title from its start the flow may build before the builder's wave of that second run closes. The build then reads the sources as they are, and a failure is told as today.
- A generated file with no owner in a repository whose plan does not give it one stops the run as today, in the builder's own wave.
- Not proved on a real run: the field's case is simulated. Issue 333 stays open until a fix wave of a project with `acceptance.build` confirms it.
- Rollback: revert the commit; `build.json` is then read by nobody.

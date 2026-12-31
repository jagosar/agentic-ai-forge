# Architecture: six controls that answered wrong or not at all (agentic-flow 2.51.2)
Type: fix · Size: standard

## 1. Goal
Second lot of the guardrails: six defects a code review found, each checked against main (7ed9472). `stop` does not stop a run of the fallback engine; a failing command with a long stderr loses its failing lines; the checks on disabled tests and on quality configuration know few languages; code in a versioned `build/` is invisible to every control; `tail -n 20` with no file waits for input until the time limit; one damaged line in `usage.jsonl` breaks every write of the ledger. This plan fixes the six, as a patch.

Reproduction: a script that calls the functions on main (7ed9472) printed, for each: `verification._run` of a program that prints `FAILED ...` and 400 lines to stderr, no `FAILED` in the 200 lines kept; `SKIP_MARKER_RE`, no match in `@Disabled`, `[Fact(Skip="x")]`, `-Skip`, `markTestSkipped(`, `XCTSkip()`, `test.fixme(`, `test.skip.each(`, `xit`; `PROTECTED_CONFIG_RE`, no match in `.rubocop.yml`, `phpunit.xml`, `detekt.yml`, `.swiftlint.yml`, `checkstyle.xml`, `jest.config.json`; `source_files` of a repository that tracks `src/a.py`, `build/tool.py`, `target/t.py` and `env/e.py`, only `src/a.py`; `waiting_program` of `tail -n 20`, `head -n 5`, `sort -k 2`, `head -c 100`, None; `usage_records` with a line cut short, `JSONDecodeError`. That `stop` misses a verifier and a gate was read in `run_agent` and `stop`, not run.

## 2. Scope
### Included
- `agentic.py stop` stops a `run-pipeline` whatever it is doing, and ends the agents the ledger does not hold.
- The last lines of each output stream of a command.
- Each language pack declares how its tests are disabled and which files configure its quality tools; a test keeps a pack from being published without them.
- Versioned `build/`, `env/`, `out/` and `target/` folders are read.
- The options of the programs that read input which take a value.
- A damaged line of usage costs only itself.

### Excluded (non-goals)
- The flow outside the working tree (lot 3, 3.0.0).
- The native workflow's stop, which Claude Code's `/workflows` does.
- Ending a command of the flow (`verify`, `close-stage`) that is running when `stop` comes: it finishes, by the user's decision.
- `dist/`, `coverage/`, `vendor/` and `node_modules/`, even versioned: generated or third-party code, by the user's decision.
- A new key of the manifest.

## 3. Stack
Python 3.9 or later, standard library only. Tests: `python3 -m unittest discover -s .claude/bin -p "<file>"`; both engines: `node .claude/bin/test_workflow.mjs`.

## 4. Repository structure
```
.claude/bin/fallback_run.py          WP-01  new: the record of a run-pipeline that runs, its stop, and its arguments (from launch.py)
.claude/bin/launch.py                WP-01  asks it before each step; registers every agent it starts
.claude/bin/core.py                  WP-01  stop; usage lines; source_files; disabled_tests, is_test_path, config_refused
.claude/bin/lang_packs.py            WP-01  extensions, skips and configs of each pack
.claude/bin/verification.py          WP-01  the last lines of each stream; the ratchet and the folders it did not see
.claude/bin/repo_scan.py             WP-01  changed_code_files hides what source_files hides
.claude/bin/guardrail.py             WP-01  disabled_tests
.claude/bin/stage.py                 WP-01  disabled_tests
.claude/bin/unrun_scan.py            WP-01  gives its test names to core
.claude/bin/open_stdin.py            WP-01  options that take a value
.claude/bin/workflow_usage.py        WP-01  appends through core
.claude/bin/installer.py             WP-01  INSTALL_BIN
docs/how-it-works.md                 WP-02
.claude/bin/upgrade_notes.py         WP-02  notes of 2.51.2; 2.17.0 goes to upgrade_notes_old.py
.claude/bin/upgrade_notes_old.py     WP-02
.claude/bin/test_cycle_zzp.py        WP-02  the list of old versions
.claude/bin/test_releases.py         WP-02  ADJACENT_FROM
.claude-plugin/plugin.json           WP-02  2.51.2
.claude/flow-budget.json             WP-02  measured last
.claude/bin/test_cycle_zzzl.py       AT
.claude/flow-history.json            maintainer (last commit)
docs/architecture/0128-wrong-answers.md     maintainer (archive copy), with its row in docs/architecture/README.md
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| What `stop` reaches | `.claude/bin/core.py:636-647`, `.claude/bin/core.py:649-669` | only the entries of the ledger that run; with none, `No agents are running` | read |
| Which agents the ledger holds | `.claude/bin/launch.py:226-272` | `tracked`: neither verifier nor test-auditor | read |
| The fallback run | `.claude/bin/launch.py:698-751`, `.claude/bin/launch.py:490-505` | a gate is a subprocess per command; `launch` raises `Halted` for a `STOPPED` agent | read |
| How a run halts | `.claude/bin/pipeline.py:239-243`, `.claude/bin/pipeline_parts.py:129-130` | `Halted` is a BaseException: `seq` and `call`, which catch Exception, let it through | read |
| A parallel wave | `.claude/bin/pipeline_parts.py:65-69` | the pool waits for every thread, then raises | read |
| A command's output | `.claude/bin/verification.py:78-103` | `out + err`, then the last 200 and the last 8 lines | read |
| Who reads those lines | `.claude/bin/verification.py:388-396`, `.claude/bin/verification.py:356-366` | the failing lines and the packages they name come from the 200 | read |
| Disabled tests | `.claude/bin/core.py:135-140`, `.claude/bin/guardrail.py:233-260`, `.claude/bin/stage.py:183-208` | a change that adds a marker to a test file is refused by the hook, and by the close of the stage | read |
| What a test file is | `.claude/bin/core.py:144-145`, `.claude/bin/unrun_scan.py:34-35` | `TEST_PATH_RE` misses `ATest.java` and `UserTests.cs`, which `TEST_NAME_RE` knows | read |
| Protected configuration | `.claude/bin/core.py:123-128`, `.claude/bin/core.py:199-208` | an existing file of the list needs `config_edit` | read |
| The packs | `.claude/bin/lang_packs.py:62-67`, `.claude/bin/repo_scan.py:18-32` | one entry for each file of `.claude/rules-library/` but `common.md`; the hook loads it only for an agent | read |
| Hidden folders | `.claude/bin/core.py:84-86`, `.claude/bin/core.py:415-425`, `.claude/bin/repo_scan.py:215-226` | any component in `SKIP_DIRS` hides the file | read |
| The quality ratchet | `.claude/bin/verification.py:250-258`, `.claude/bin/verification.py:298-318`, `.claude/bin/quality.py:246-262`, `.claude/bin/quality.py:274-281` | a file the baseline does not hold must respect the limits | read |
| Commands that wait for input | `.claude/bin/open_stdin.py:98-112` | every word with no dash counts as a file | read |
| Usage lines | `.claude/bin/core.py:569-576`, `.claude/bin/core.py:588-634`, `.claude/bin/core.py:485-497`, `.claude/bin/workflow_usage.py:130-144` | read under the lock; the ledger counts them to know which are this plan's | read |
| Sizes | `.claude/bin/launch.py:1`, `.claude/bin/verification.py:1` | both at 800 lines of 800: `launch.py` gives its arguments to `fallback_run.py`; `verification.py` gains no line | read |

## 5. Data model
`.claude/state/fallback-runs.json`, written with `core.locked_json`:
```json
{"4711": {"mark": "123456", "stop": false, "agents": {"4720": "verifier 1"}}}
```
The key is the pid of a `run-pipeline`, `mark` its `compat.process_mark`, `agents` the pids it has started and not yet waited for, with their labels. The entry goes when the run ends, however it ends.

A quality baseline gains `"versioned_folders": true`: it was measured with the folders this version makes visible.

## 6. Contracts between modules
```python
# .claude/bin/fallback_run.py   (imports core, compat and the standard library)
@contextlib.contextmanager
def registered():
    """This process as a run that `stop` can find, for the block."""
def stopping():
    """Whether `stop` has asked this process's run to end."""
@contextlib.contextmanager
def agent(proc, label):
    """An agent this run has started, for the block. Ended at once when the run is already stopping. Nothing outside a registered run."""
def stop_runs():
    """Asks every fallback run to end and ends its agents. Returns the lines to print; [] when none runs."""
def pipeline_args(args); def amended_args(args)      # moved from launch.py as they are, with AMENDED_FLAG

# .claude/bin/core.py
def is_test_path(path):
    """A test file by its folder or by its name, as each language names them."""
def disabled_tests(path, text):
    """How many marks that disable a test the text holds: those of any language, and those of the file's own pack."""
def usage_lines():
    """(the records of usage.jsonl, how many damaged lines were left out)."""
def append_usage(records):
    """Appends records under the lock, on a line of their own even after a damaged end."""

# .claude/bin/lang_packs.py
PACKS[pack] == {"extensions": (...), "dependencies": (...), "skips": (...), "configs": (...)}
def skips(path, text):
    """How many marks of the file's pack the text holds; 0 for a file of no pack."""
def is_config(name):
    """Whether a file of that name configures a quality tool of some pack."""
```

**`stop`.**
- `run_pipeline` runs inside `registered()`. Its `gate` and its `launch` ask `stopping()` first, and raise `pipeline.Halted` when it says so; `launch` asks again when the agent has ended, since `stop` may have ended it. So the run answers as today: `stopped`, `the run was stopped with agentic.py stop`.
- `run_agent` wraps the wait for its process in `agent(proc, label)`, for every agent type.
- `agentic.py stop` with no ID, before what it does today, calls `stop_runs()`. For each entry whose process is alive with the same mark: `stop` becomes true, its agents' process groups are ended, and it prints `run-pipeline (pid <n>): stopping after the step it is on`, and `; ended <labels>` when it ended some. The agents need no mark of their own: their parent has not waited for them, so their pids are still theirs. An entry whose process is gone is dropped, silently. One that cannot be told apart gets `stop` too, which harms nobody, and its agents are left to end: `run-pipeline (pid <n>): asked to stop; its agents could not be told, so they were not ended`.
- The agents of the ledger are then stopped as today. `No agents are running` is printed only when there was no run either.
- `stop <ID>` does what it does today: it ends that agent, and the run halts because of it.

**The output of a command** (`verification._run`). The last 200 lines of stdout and then the last 200 of stderr go to `scan`. The tail keeps 8 lines: the last 4 of each, and more of one when the other has fewer. The two streams are not mixed by time of arrival: a stream cut in the middle of a line would break the lines that name the failures.

**Disabled tests.** The hook and the close of a stage count `disabled_tests(path, text)`, before and after, on a file that `is_test_path` knows. The marks of today stay, for any file; a pack's are read only in files with its extensions, because `skip` is a word of many languages. At least:

| Pack | A mark | Not one |
|---|---|---|
| typescript | `it`, `test`, `describe`, `context`, `suite` with `.skip`, `.only`, `.todo`, `.fixme`, `.failing`, `.fails` or `.fail`, behind another modifier or before `.each` too; `xcontext(`, `xspecify(` | `it.skipIf(`, `test.runIf(` |
| python | those of today | `skipIf`, `skipUnless`, `skipif` |
| go | `t.Skip(`, `t.SkipNow(`, `t.Skipf(`, the same of `b` and `f` | |
| rust | `#[ignore]`, `#[ignore = "..."]` | `#[cfg(...)]` |
| ruby | `xit`, `xdescribe`, `xcontext`, `xspecify`, `xexample`; `fit`, `fdescribe`, `fcontext`; a line that begins with `skip` or `pending`; `skip: true`, `pending: true`, and the same with a text | `skip` with an `if` or an `unless` on its line; `skip = 3` |
| php | `markTestSkipped(`, `markTestIncomplete(`, `->skip(`, `->todo(` | `markTestSkippedUnless` |
| csharp | `Skip =` inside an attribute; `[Ignore]`, `[Ignore("...")]`, `[Explicit]`; `Assert.Ignore(`, `Assert.Inconclusive(`, `Assert.Skip(` | `SkipWhen =`, `SkipUnless =`, `items.Skip(3)` |
| java, kotlin | `@Disabled`, `@Ignore`, `enabled = false` in an annotation or in `config(`, `assumeTrue(false` | `@DisabledOnOs`, `@DisabledIf`, `@EnabledIf` |
| swift | `XCTSkip(`, `.disabled(` | `XCTSkipIf(`, `XCTSkipUnless(` |
| powershell | `It`, `Describe` or `Context` with `-Skip` or `-Skip:$true`; `Set-ItResult -Skipped`, `-Inconclusive`, `-Pending` | `-Skip:$cond`, `Select-Object -Skip 5` |

**Quality configuration.** `config_refused` also refuses a change to an existing file for which `lang_packs.is_config(name)` holds, compared without case. At least:

| Pack | Files |
|---|---|
| typescript | `jest.config.json`, `.mocharc` (`.js`, `.cjs`, `.json`, `.jsonc`, `.yml`, `.yaml`), `.nycrc`, `.nycrc.json`, `.c8rc.json`, `karma.conf.js`, `cypress.config.ts`, `.oxlintrc.json`, `tslint.json` |
| python | `pyrightconfig.json` |
| go | `.golangci.toml`, `.golangci.json`, `staticcheck.conf`, `revive.toml` |
| rust | `.clippy.toml`, `deny.toml`, `nextest.toml` |
| ruby | `.rubocop.yml`, `.rubocop_todo.yml`, `.rspec`, `.simplecov`, `.reek.yml`, `.standard.yml` |
| php | `phpunit.xml`, `phpstan.neon`, `psalm.xml`, `phpcs.xml`, `.phpcs.xml`, each with `.dist` too; `phpstan-baseline.neon`, `.php-cs-fixer.php`, `.php-cs-fixer.dist.php`, `ecs.php` |
| csharp | `stylecop.json`, `.globalconfig`, `xunit.runner.json`, any `.ruleset` and any `.runsettings` |
| java | `checkstyle.xml`, `pmd.xml`, `spotbugs.xml`, those names with a suffix such as `checkstyle-main.xml`, `testng.xml`, `junit-platform.properties` |
| kotlin | `detekt.yml`, `detekt.yaml`, with a suffix too, `junit-platform.properties` |
| swift | `.swiftlint.yml`, `.swiftformat`, `.swift-format`, any `.xctestplan` |
| powershell | `PSScriptAnalyzerSettings.psd1`, `PesterConfiguration.psd1` |

**Versioned folders.** `SKIP_DIRS` keeps its value. Of its names, `build`, `env`, `out` and `target` hide a file only when git tracks nothing in that folder: one tracked file in `build/` makes every file of `build/` that is not ignored visible, a new one included. A folder with a `pyvenv.cfg` in it stays hidden, whatever it holds: it is a virtual environment. Without git, the four hide as today. `source_files` and `changed_code_files` apply the same rule, from one function: `core.hidden_filter(tracked)`, which returns the test for a path.

**The ratchet and those folders.** A baseline of today was measured without them, and its project did nothing wrong. While `versioned_folders` is absent, `quality_files` leaves those folders out, as today. `quality --update`, which only a person runs, then measures them, adds what is over a limit there as `initial` does, sets the key and says `N entries of versioned build folders added`. `quality --init` sets the key. In the flow's own repository there is no such folder, and the key is set by hand.

**Commands that wait.** `_waits` skips the value of the options that take one: `head` and `tail` `-n`, `-c`, `--lines`, `--bytes`, and `tail` `-s`, `--sleep-interval`, `--pid`; `sort` `-k`, `-t`, `-S`, `-T`, `-o`, `--key`, `--field-separator`, `--buffer-size`, `--temporary-directory`, `--output`, `--parallel`, `--batch-size`, `--compress-program`; `uniq` `-f`, `-s`, `-w`, `--skip-fields`, `--skip-chars`, `--check-chars`; `nl` `-b`, `-d`, `-f`, `-h`, `-i`, `-l`, `-n`, `-s`, `-v`, `-w`; `tac` `-s`, `--separator`. A value joined to its letter or after `=` is one word already. `sort -t -` keeps its value.

**Usage.** A line of `usage.jsonl` that is no JSON object is left out. `usage_records()` gives the rest, as today. When some were left out, the ledger's Usage section ends with `<n> damaged line(s) of usage.jsonl left out`. `append_usage` begins with a new line when the file does not end in one, so that a line cut short costs only itself; `run_agent` and `record_usage` write through it. `_usage`, the count the ledger keeps, counts the good records.

## 7. Conventions
The repository's own. An answer that could not be read whole says so.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-013 · `stop` ends a fallback run
  - Scenario: a repository of the tests, with the fake CLI, and a `run-pipeline` in the background.
  - Action: `agentic.py stop` while a verifier or a test-auditor runs; while a gate runs; while two packages run in parallel; with the entry of a run whose pid is gone; with that of a live process with another mark; and with nothing running.
  - Expected: in the first three the run ends within ten seconds of the end of the step it is on, with exit 3 and `stopped` in `workflow-result.json`, no agent starts after the stop, the agent that ran is dead, and `fallback-runs.json` has no entry; a gate that runs ends by itself, with its exit code. For the pid that is gone, `No agents are running`; for the other mark, no signal is sent.
  - Must not: end a command of the flow half way; signal a process that is not an agent of that run.
  - Check: `.claude/bin/test_cycle_zzzl.py`
  - WP: WP-01

- AC-014 · A failing line survives a long stderr
  - Action: `verification.run_command` with a program that prints `FAILED tests/test_a.py::test_x` and then 400 lines to stderr, ends with 1; one that prints 400 lines to stdout and the failure to stderr; one with stdout alone.
  - Expected: `scan` holds the failing line in the first two, at most 400 lines, stdout's first; the tail holds the failing line in both, in at most 8 lines; with stdout alone, its last 200 and its last 8, as today.
  - Must not: give another order in another run.
  - Check: `.claude/bin/test_cycle_zzzl.py`
  - WP: WP-01

- AC-015 · Each pack knows its disabled tests and its configuration
  - Action: `core.disabled_tests` with each mark and each "not one" of the first table of section 6, in a file of its language; the hook, for an agent that owns the file, with a `Write` that adds `@Disabled` to `src/ATest.java` and `[Fact(Skip = "x")]` to `UserTests.cs`; and the hook with a `Write` on each file of the second table, there and not there, and with `config_edit`.
  - Expected: each mark counts, and no "not one" does; both writes are refused with `tests are not disabled`; a change to a file that is there is refused, a new one and one with `config_edit` pass. Each pack of `PACKS` has `extensions`, `dependencies`, `skips` and `configs`, none of them empty, and `PACKS` has the packs of `.claude/rules-library/`.
  - And: the close of a stage reports the same two.
  - Must not: count `skip` in a file of a language that does not use it, such as `items.skip(3)` in Rust.
  - Check: `.claude/bin/test_cycle_zzzl.py`
  - WP: WP-01

- AC-016 · A versioned build folder is read
  - Action: `source_files` and `changed_code_files` in a repository that tracks `build/tool.py`, `env/e.py`, `out/o.py`, `target/t.py`, `dist/d.js`, `vendor/v.py`, `coverage/c.js` and `node_modules/n.js`, with an untracked `build/new.py`, an ignored `build/ignored.py`, an untracked folder `lib/target/` with a file, and a tracked `venv2/env/pyvenv.cfg` beside `venv2/env/x.py`; the ratchet with a baseline without the key and a function over the limit in `build/tool.py`; `quality --update`, and the ratchet again after the function grows.
  - Expected: the first four and `build/new.py` are given; the others are not. The ratchet passes with the old baseline; the update adds the entry and the key; the function that grows then fails.
  - Must not: make an old baseline fail for code nobody changed.
  - Check: `.claude/bin/test_cycle_zzzl.py`
  - WP: WP-01

- AC-017 · A reader with options and no file waits
  - Action: `open_stdin.waiting_program` with `tail -n 20`, `head -n 5`, `sort -k 2`, `head -c 100`, `tail --lines 5`, `uniq -f 1`, `nl -w 3`; with each followed by a file; with `sort -t - f`, `ls | tail -n 5`, `tail -n 5 < f`, `head -n5 f`, `tail -n 20 -f log`.
  - Expected: the program for the first; None for the others.
  - Must not: refuse a command that names its file.
  - Check: `.claude/bin/test_cycle_zzzl.py`
  - WP: WP-01

- AC-018 · A damaged line costs only itself
  - Action: a `usage.jsonl` with a good line, a line cut short, `7`, and a good line cut at its end with no new line; then `agentic.py status`, a `ledger_update`, a `ledger_update` under another plan, and `append_usage` of one record.
  - Expected: the ledger is written each time, with the good records and `damaged line(s) of usage.jsonl left out`; the new record is read back.
  - Must not: rewrite or delete the file.
  - Check: `.claude/bin/test_cycle_zzzl.py`
  - WP: WP-01

- AC-019 · Release
  - Action: read the repository's files; `agentic.py version-check`.
  - Expected: `NOTES["2.51.2"]` has only `fix:` notes, which name `stop`, stderr, the packs, `config_edit`, the versioned folders with `quality --update`, and `usage.jsonl`; the guide says how a fallback run stops and which folders are hidden; `INSTALL_BIN` has `fallback_run`.
  - Must not: leave `plugin.json` at another version.
  - Check: `.claude/bin/test_cycle_zzzl.py`, marked `FLOW_REPO_ONLY`; `version-check`.
  - WP: WP-02

### Work packages

#### WP-01 · The controls
- Wave: 1. Files: section 4. ACs: AC-013 to AC-018.
- Patterns to mirror: `.claude/bin/core.py:671-677`, `.claude/bin/lang_packs.py:62-67`.
- Gotchas:
  - `launch.py` and `verification.py` are at 800 lines of 800, `guardrail.py` and `stage.py` at 794;
  - the hook's modules stay light (`test_lean_hook.py`): `core` imports `lang_packs` inside the functions that need it, never at the top;
  - `stop` between the start of an agent and its record: `agent` records under the lock and reads `stop` in the same write, so one of the two sees the other;
  - an agent that `stop` ended gives no report: `launch` must halt before the engine reads that as a failure, or `resuming` starts a fresh one;
  - `process_mark` of the run itself may take seconds on Windows: it is read once, before the first step;
  - the tests that import `pipeline_args` and `amended_args` from `launch` keep working: `launch` imports them;
  - `test_agentic.py` replaces `USAGE` to read it under the lock; the lock stays;
  - a git that lists an unmerged path gives it once per stage: the files stay unique;
  - Ruby's and PowerShell's marks are read line by line (`re.M`).
- Validation: `python3 -m unittest discover -s .claude/bin -p test_cycle_zzzl.py -k StopTests -k OutputTests -k PackTests -k FolderTests -k WaitTests -k UsageTests`; the same with `-p` `test_agentic.py`, `test_faster_runs.py`, `test_guardrail.py`, `test_cycle_zzzc.py`, `test_cycle_zzzk.py`, `test_cycle_zk.py`, `test_cycle_zzc.py`, `test_cycle_e.py`, `test_quality.py` and `test_repo_scan.py`, with no `-k`.

#### WP-02 · Texts and release
- Wave: 2, after WP-01: the budget is measured with both in place. Files: section 4. ACs: AC-019.
- Patterns to mirror: `.claude/bin/upgrade_notes.py:7-20`.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_cycle_zzzl.py -k ReleaseTests`; the same with `-p` `test_releases.py`, `test_lean.py`, `test_cycle_zzp.py` and `test_definitions.py`, with no `-k`; `python3 .claude/bin/agentic.py version-check`.

```json wp-manifest
{
  "maintainer": true,
  "flow_version": "2.51.1",
  "stack": ["python"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(python3 .claude/bin/agentic.py version-check)"],
  "acceptance": {"files": [".claude/bin/test_cycle_zzzl.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_zzzl.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": [], "codemap": null},
  "pins": {"literals": [], "untouched": [
    {"file": "acceptance/test_docs.py", "reason": "it only checks that the README links to how-it-works.md"},
    {"file": "bench/acceptance/test_acceptance_bench.py", "reason": "it reads the version from plugin.json, whatever it is"},
    {"file": "bench/test_bench.py", "reason": "it writes its own plugin.json"}]},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [],
     "files": [".claude/bin/fallback_run.py", ".claude/bin/launch.py", ".claude/bin/core.py", ".claude/bin/lang_packs.py",
               ".claude/bin/verification.py", ".claude/bin/repo_scan.py", ".claude/bin/guardrail.py", ".claude/bin/stage.py",
               ".claude/bin/unrun_scan.py", ".claude/bin/open_stdin.py", ".claude/bin/workflow_usage.py", ".claude/bin/installer.py"],
     "acs": ["AC-013", "AC-014", "AC-015", "AC-016", "AC-017", "AC-018"],
     "mirror": [".claude/bin/core.py:671-677", ".claude/bin/lang_packs.py:62-67"]},
    {"id": "WP-02", "wave": 2, "depends_on": ["WP-01"],
     "files": ["docs/how-it-works.md", ".claude/bin/upgrade_notes.py", ".claude/bin/upgrade_notes_old.py",
               ".claude/bin/test_cycle_zzp.py", ".claude/bin/test_releases.py", ".claude-plugin/plugin.json",
               ".claude/flow-budget.json"],
     "acs": ["AC-019"],
     "mirror": [".claude/bin/upgrade_notes.py:7-20"]}
  ]
}
```

## 9. Test strategy
Acceptance first, in `test_cycle_zzzl.py`, seen red. `run-pipeline` is run for real with the tests' fake CLI, whose agents sleep. Nothing reaches the network. On Windows the same tests run in CI.

## 10. Decisions
- **One plan for the six.** They share files (`core.py`, `launch.py`), and none needs another's decision.
- **`stop` ends agents and lets a command of the flow finish.** The user's decision. Ending `close-stage` half way would leave a stage half closed.
- **A record of its own for the run**, not an entry of the ledger: the ledger is of the plan's agents, and an install and `status` read its entries as such.
- **No marks for the agents of a run.** A process that its parent has not waited for keeps its pid, and the parent is checked by its mark.
- **The last lines of each stream, not one mixed stream.** Mixing by arrival breaks lines and changes from run to run.
- **`build`, `env`, `out` and `target` are read when versioned; `dist`, `coverage`, `vendor` and `node_modules` never.** The user's decision.
- **An old quality baseline keeps its view** until a person runs `quality --update`. The alternative, failing on upgrade, would make a patch need work.
- **A pack's marks only in its files.** `skip` and `pending` are ordinary words elsewhere.
- **A patch, 2.51.2.** Nothing a plan holds has to change. A package that changes one of the newly protected files needs `config_edit`, which the hook's refusal says; the notes name it.
- Written with Opus 5.6, the model the user confirmed.

## 11. Risks and open questions
- A project whose tests are skipped in a way the tables do not hold goes unseen, as today.
- A project whose plan owns a newly protected file without `config_edit` has its package blocked. The refusal names the file and the way out.
- On Windows `stop` ends an agent with `taskkill`; the tests of AC-013 run there in CI, not measured here.
- Rollback: revert the release; a baseline with the new key is read by 2.51.1, which ignores it.

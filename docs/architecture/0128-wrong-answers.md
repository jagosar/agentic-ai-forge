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
.claude/bin/quality.py               WP-01  extended; initial sets the key
.claude/bin/repo_scan.py             WP-01  changed_code_files hides what source_files hides
.claude/bin/guardrail.py             WP-01  disabled_tests; the refusal of a configuration names config_edit
.claude/bin/stage.py                 WP-01  disabled_tests
.claude/bin/unrun_scan.py            WP-01  gives its test names to core
.claude/bin/open_stdin.py            WP-01  options that take a value
.claude/bin/workflow_usage.py        WP-01  appends through core
.claude/bin/installer.py             WP-01  INSTALL_BIN
.claude/bin/test_cycle_zzzc.py       WP-01  `head -n 5` goes from what has its input to what waits
.claude/bin/test_cycle_zze.py        WP-01  its baseline of now gets scan_form
.claude/bin/test_agentic.py          WP-01  its usage record gets the keys that every record has
docs/how-it-works.md                 WP-02
docs/how-to/README.md                WP-02  what a stop of the fallback does (line 150), and which configuration is protected (line 223)
.claude/bin/upgrade_notes.py         WP-02  notes of 2.51.2; 2.17.0 goes to upgrade_notes_old.py
.claude/bin/upgrade_notes_old.py     WP-02
.claude/bin/test_cycle_zzp.py        WP-02  the list of old versions
.claude/bin/test_releases.py         WP-02  ADJACENT_FROM
.claude-plugin/plugin.json           WP-02  2.51.2
.claude/flow-budget.json             WP-02  measured last
.claude/bin/test_cycle_zzzl.py       AT
.claude/quality-baseline.json        maintainer  the key versioned_folders
.claude/flow-history.json            maintainer (last commit)
docs/architecture/0128-wrong-answers.md     maintainer (archive copy), with its row in docs/architecture/README.md
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| What `stop` reaches | `.claude/bin/core.py:724-741`, `.claude/bin/core.py:743-764` | only the entries of the ledger that run; with none, `No agents are running` | read |
| Which agents the ledger holds | `.claude/bin/launch.py:237-278` | `tracked`: neither verifier nor test-auditor | read |
| The fallback run | `.claude/bin/launch.py:681-740`, `.claude/bin/launch.py:496-514` | a gate is a subprocess per command; `launch` raises `Halted` for a `STOPPED` agent | read |
| How a run halts | `.claude/bin/pipeline.py:239-243`, `.claude/bin/pipeline_parts.py:129-130` | `Halted` is a BaseException: `seq` and `call`, which catch Exception, let it through | read |
| A parallel wave | `.claude/bin/pipeline_parts.py:65-69` | the pool waits for every thread, then raises | read |
| A command's output | `.claude/bin/verification.py:75-100` | `out + err`, then the last 200 and the last 8 lines | read |
| Who reads those lines | `.claude/bin/verification.py:388-396`, `.claude/bin/verification.py:356-366` | the failing lines and the packages they name come from the 200 | read |
| Disabled tests | `.claude/bin/core.py:135-140`, `.claude/bin/guardrail.py:233-261`, `.claude/bin/stage.py:184-209` | a change that adds a marker to a test file is refused by the hook, and by the close of the stage | read |
| What a test file is | `.claude/bin/core.py:144-145`, `.claude/bin/unrun_scan.py:34-35` | `TEST_PATH_RE` misses `ATest.java` and `UserTests.cs`, which `TEST_NAME_RE` knows | read |
| Protected configuration | `.claude/bin/core.py:123-128`, `.claude/bin/core.py:233-244` | an existing file of the list needs `config_edit` | read |
| The packs | `.claude/bin/lang_packs.py:126-131`, `.claude/bin/repo_scan.py:18-32` | one entry for each file of `.claude/rules-library/` but `common.md`; the hook loads it only for an agent | read |
| Hidden folders | `.claude/bin/core.py:84-86`, `.claude/bin/core.py:451-462`, `.claude/bin/repo_scan.py:210-221` | any component in `SKIP_DIRS` hides the file | read |
| The quality ratchet | `.claude/bin/verification.py:247-255`, `.claude/bin/verification.py:295-318`, `.claude/bin/quality.py:249-265`, `.claude/bin/quality.py:277-284` | a file the baseline does not hold must respect the limits | read |
| Commands that wait for input | `.claude/bin/open_stdin.py:120-135` | every word with no dash counts as a file | read |
| Usage lines | `.claude/bin/core.py:647-649`, `.claude/bin/core.py:673-722`, `.claude/bin/core.py:542-554`, `.claude/bin/workflow_usage.py:129-137` | read under the lock; the ledger counts them to know which are this plan's | read |
| A test that pins a short usage record | `.claude/bin/test_agentic.py:141-154` | it writes `{"id": "WP-01"}` and reads it back: it becomes a record with `label`, `input`, `cache_read` and `output` | read |
| A test that pins the defect of the readers | `.claude/bin/test_cycle_zzzc.py:62-85` | `head -n 5` is in the list of what has its input: it moves to that of what waits | read |
| Sizes | `.claude/bin/launch.py:1`, `.claude/bin/verification.py:1` | both at 800 lines of 800: `launch.py` gives its arguments to `fallback_run.py`; `verification.py` gains no line it does not lose: the merge of the baseline is in `quality.py` | read |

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
def ask_runs():
    """Asks every fallback run to end. Returns {pid: whether it could be told to be that run}; {} when none runs."""
def agents_of(runs):
    """The pids of the agents that the runs told apart have now."""
def end_agents(runs, closed=()):
    """Ends the agents those runs still have. Returns the lines to print; `closed`: the pids `stop` has closed and named."""
def pipeline_args(args); def amended_args(args)      # moved from launch.py as they are, with AMENDED_FLAG

# .claude/bin/core.py
def is_test_path(path):
    """A test file by its folder or by its name, as each language names them."""
def disabled_tests(path, text):
    """How many marks that disable a test the text holds: those of any language, and those of the file's own pack."""
def usage_lines():
    """(the records of usage.jsonl, how many damaged lines were left out)."""
def append_usage(records, unless=None):
    """Appends records under one lock, on a line of their own even after a damaged end, and returns how many. None when
    `unless`, given the file's text under that same lock, says so."""
def hidden_filter(root, tracked):
    """The test that tells whether a path of `root` is in a folder the controls do not read. `tracked`: git's tracked
    paths, or None without git."""

# .claude/bin/launch.py
def run_steps(groups, env=None, before=None):      # `before(results)` is called before each command; what it raises goes through

# .claude/bin/quality.py
def extended(baseline, current, wanted):
    """The baseline with the entries of `current` over a limit, as `initial` records them, for the files `wanted` accepts
    and the baseline does not hold. Nothing it holds changes."""

# .claude/bin/lang_packs.py
PACKS[pack] == {"extensions": (...), "dependencies": (...), "skips": (...), "configs": (...)}
def skips(path, text):
    """[(start, end)] of the marks of the file's pack in the text; [] for a file of no pack."""
def is_config(name):
    """Whether a file of that name configures a quality tool of some pack."""
```

**`stop`.**
- `run_pipeline` runs inside `registered()`. Its `gate` gives `run_steps` a `before` that asks `stopping()` and raises `pipeline.Halted`, so a run stops between two commands of a group too, such as `close-stage` and `open-stage`: a step is one command. Its `launch` asks before it starts an agent, and again when the agent has ended, since `stop` may have ended it. So the run answers as today (`.claude/bin/pipeline.py:239-243`): stage `stopped`, with ``the run was stopped with `agentic.py stop` ``.
- `run_agent` enters `agent(proc, label)`, for every agent type, before it writes the ledger, and leaves it once the process has been waited for.
- `agentic.py stop` with no ID goes in this order: `ask_runs()`; the agents of the ledger, as today and with today's texts; `end_agents(...)`. The order leaves no agent out: one that starts after the first step sees `stop` in `agent`, and one the ledger had not noted yet is still in the record at the third. For each entry whose process is alive with the same mark, `stop` becomes true, the process groups of the agents still in its record are ended, and it prints `run-pipeline (pid <n>): stopping after the command it is on`, and `; ended <labels>` for those that are not in `closed`. In the second step, an agent of the ledger whose pid is in `agents_of(runs)` is told apart by that, whatever its mark: it is ended and its entry closed, with today's `stopped (pid <n>)`. So the third step never ends an agent that the second said it had left. `end_agents` runs and prints before `stop` returns or exits, whatever the ledger held; the exit code is today's: 1 only when an entry of the ledger could not be told apart. The agents need no mark of their own: their parent has not waited for them, so their pids are still theirs. An entry whose process is gone, or whose pid is alive with another mark, which is another process, is dropped, and nothing is signalled or printed. One that cannot be told apart gets `stop` too, which harms nobody, and its agents are left to end: `run-pipeline (pid <n>): asked to stop; it could not be told apart, so its agents were not ended`.
- A `stop` that comes while the run is on its last command changes nothing: the run ends with the answer it had, `OK` included.
- `No agents are running` is printed only when there was no run either; an entry that was dropped is no run.
- `stop <ID>` does what it does today: it ends that agent, and the run halts because of it.

- A run that halts between the close of a wave and the next command keeps that wave as closed (`fallback_run.closed_waves`), so that `--resume` does not run it again.
- `ask_runs`, `stopping` and `agent` create no file: with no `fallback-runs.json`, there is no run.

**The output of a command** (`verification._run`). The last 200 lines of stdout and then the last 200 of stderr go to `scan`. The tail keeps 8 lines: the last 4 of each, and more of one when the other has fewer. The two streams are not mixed by time of arrival: a stream cut in the middle of a line would break the lines that name the failures.

**Disabled tests.** The hook and the close of a stage count `disabled_tests(path, text)`, before and after, on a file that `is_test_path` knows. A test file (`is_test_path`) is one that `TEST_PATH_RE` or `TEST_NAME_RE` knows, which `core` now holds both; `user_spec.rb` outside `spec/` is one too, through `_spec.rb` added to `TEST_NAME_RE`. The marks of today stay, for any file; a pack's are read only in files with its extensions, because `skip` is a word of many languages. A place in the text that both find counts once: `disabled_tests` merges the spans that overlap, those of today's expression and those of `skips`, and counts what is left, so that `t.Skipf(` turned into `t.Skip(` adds none. At least:

| Pack | A mark | Not one |
|---|---|---|
| typescript | `it`, `test`, `describe`, `context`, `suite` with `.skip`, `.only`, `.todo`, `.fixme`, `.failing`, `.fails` or `.fail`, behind another modifier or before `.each` too; `xcontext(`, `xspecify(` | `it.skipIf(`, `test.runIf(` |
| python | those of today, and `collect_ignore` | `skipIf`, `skipUnless`, `skipif`, `pytest.importorskip(` |
| go | `t.Skip(`, `t.SkipNow(`, `t.Skipf(`, the same of `b` and `f` | |
| rust | `#[ignore]`, `#[ignore = "..."]` | `#[cfg(...)]` |
| ruby | `xit`, `xdescribe`, `xcontext`, `xspecify`, `xexample`; `fit`, `fdescribe`, `fcontext`; a line that begins with `skip` or `pending`; `skip: true`, `pending: true`, and the same with a text | `skip` with an `if` or an `unless` on its line; `skip = 3` |
| php | `markTestSkipped(`, `markTestIncomplete(`, a Pest chain, `)->skip(` or `)->todo(` after the brace that closes the test | `markTestSkippedUnless`, `$query->skip(10)` |
| csharp | `Skip =` inside an attribute; `[Ignore]`, `[Ignore("...")]`, `[Explicit]`; `Assert.Ignore(`, `Assert.Inconclusive(`, `Assert.Skip(` | `SkipWhen =`, `SkipUnless =`, `items.Skip(3)` |
| java, kotlin | `@Disabled`, `@Ignore`, `enabled = false` in an annotation or in `config(`, `assumeTrue(false` | `@DisabledOnOs`, `@DisabledIf`, `@EnabledIf` |
| swift | `XCTSkip(`, `.disabled(` inside `@Test(` or `@Suite(` | `XCTSkipIf(`, `XCTSkipUnless(`, `Button("a").disabled(true)` |
| powershell | `It`, `Describe` or `Context` with `-Skip` or `-Skip:$true`; `Set-ItResult -Skipped`, `-Inconclusive`, `-Pending` | `-Skip:$cond`, `Select-Object -Skip 5` |

`extensions` is what `repo_scan.STACK_SIGNALS` holds today for each pack, without its project files (`.csproj`, `.sln`), and `STACK_SIGNALS` takes it from there, and adds `.csproj` and `.sln` back for csharp; typescript's gain `.mts` and `.cts`.

The review of the code made the marks stricter: a text inside the parentheses, the brackets or the line that hold a mark is no mark (`@SpringBootTest(properties = "a.enabled=false")`), an attribute may span lines and hold others (`[Test, Ignore]`), Ruby's metadata count only on the line of an example, before its block, and `skip` alone or with a text only; `.disabled(if: a)` and `->skip(2)` are no marks. A call that skips (`markTestSkipped(`, `XCTSkip(`, `Assert.Ignore(`, `Set-ItResult`) that a condition rules is no mark: PHPUnit, XCTest and Pester have no other form for a platform. The condition is that of its statement or of a block around it, up to the function's, read without comments nor texts; by indentation in Ruby; `if (true)` is none. `conftest.py` is a test file anywhere; in one out of the test folders only the pack's marks count, since pytest adds its own there under an option. `usage.jsonl` is read with the bytes that are no text replaced, so that they cost their line alone.

A baseline saves `scan_form: 2` with the failures of each phase: one without it kept other lines, so that phase is compared whole, not failure by failure, as an earlier change of form did (`.claude/bin/verification.py:730-756`).

**Quality configuration.** The hook takes a file for existing when it was there at the opening of the agent's stage (`core.was_there`), as the close does: one the agent has just created is its own to correct. One that git ignores is not in that tree, so the disk answers for it, as it does when git cannot. The hook's refusal (`.claude/bin/guardrail.py:233-261`) gains the way out, as its last sentence: `The plan allows it to a package with "config_edit": true.` `config_refused` also refuses a change to an existing file for which `lang_packs.is_config(name)` holds, compared without case. At least:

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

**Versioned folders.** `SKIP_DIRS` keeps its value. Of its names, `build`, `env`, `out` and `target` hide a file only when git tracks nothing in that folder: one tracked file in `build/` makes every file of `build/` that is not ignored visible, a new one included. A folder of any name with a `pyvenv.cfg` on the disk is hidden when git tracks nothing in it: it is a virtual environment. One with versioned code is not, or a file would hide it from the controls. For a name out of `SKIP_DIRS` that is new, and the notes say so. The root itself is never judged. Without git (`tracked` None), the four hide as today. `source_files` and `changed_code_files` apply the same rule through `hidden_filter`; a folder's answer is kept, so the disk is read once for each.

**The ratchet and those folders.** A baseline of today was measured without them, and its project did nothing wrong. While a baseline has no `versioned_folders`, `quality_files(state)` leaves those folders out, as today. `quality --update`, which only a person runs, then measures with them, passes the baseline through `quality.extended`, `wanted` being those folders, sets the key, and prints `<n> entries of versioned build folders added` before today's lines, `0` included; once the key is there, nothing; `tighten` adds nothing, as today. `quality --init` measures with them, and `initial` sets the key: `quality_files(None)` hides nothing that `source_files` gives. In the flow's own repository there is no such folder, and the maintainer adds the key to `.claude/quality-baseline.json`.

**Commands that wait.** `_waits` skips the value of the options that take one: `head` and `tail` `-n`, `-c`, `--lines`, `--bytes`, and `tail` `-s`, `--sleep-interval`, `--pid`; `sort` `-k`, `-t`, `-S`, `-T`, `-o`, `--key`, `--field-separator`, `--buffer-size`, `--temporary-directory`, `--output`, `--parallel`, `--batch-size`, `--compress-program`; `uniq` `-f`, `-s`, `-w`, `--skip-fields`, `--skip-chars`, `--check-chars`; `nl` `-b`, `-d`, `-f`, `-h`, `-i`, `-l`, `-n`, `-s`, `-v`, `-w`; `tac` `-s`, `--separator`. A value joined to its letter or after `=` is one word already. `sort -t -` keeps its value.

**Usage.** A line of `usage.jsonl` that is a JSON object with the keys the ledger prints (`label`, `input`, `cache_read`, `output`), and whose `input`, `cache_read`, `output`, `cost_usd`, `cache_write` and `turns` are absent, null or a number, is whole. Any other is damaged, and is left out. `usage_records()` gives the rest, as today. When some were left out, the ledger's Usage section ends with `<n> damaged line(s) of usage.jsonl left out`, `n` being those of the whole file, and the section is there for that line alone when the plan has no record of its own. The records of an earlier plan stay out of sight, as today. `append_usage` begins with a new line when the file does not end in one, so that a line cut short costs only itself; `run_agent` and `record_usage` write through it; `record_usage` gives its check of the run as `unless`, so that both stay under one lock. `_usage`, the count the ledger keeps, counts the good records.

## 7. Conventions
The repository's own. An answer that could not be read whole says so.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-013 · `stop` ends a fallback run
  - Scenario: a repository of the tests, with the fake CLI, and a `run-pipeline` in the background.
  - Action: `agentic.py stop` while a verifier or a test-auditor runs; while a gate of two commands runs its first; while two packages run in parallel; with an agent of the ledger whose mark is null; with the entry of a run whose pid is gone; with that of a live process and a null mark; with that of a live process with another mark; and with nothing running.
  - Expected: in the first three the run ends within ten seconds of the end of the step it is on, with exit 3 and `stopped` in `workflow-result.json`, no agent starts after the stop, the agent that ran is dead, and `fallback-runs.json` has no entry; the command of the gate ends by itself, with its exit code, and the second does not start. The agent with no mark of a run told apart is ended and its entry closed. With a null mark in the run, `asked to stop; it could not be told apart`, and no signal. For the pid that is gone, `No agents are running`; for the other mark, no signal is sent and the entry goes.
  - Must not: end a command of the flow half way; signal a process that is not an agent of that run.
  - Check: `.claude/bin/test_cycle_zzzl.py`
  - WP: WP-01

- AC-014 · A failing line survives a long stderr
  - Action: `verification.run_command` with a program that prints `FAILED tests/test_a.py::test_x` to stdout, then 400 lines to stderr, and ends with 1; one that prints 400 lines to stdout and the failure to stderr; one with stdout alone.
  - Expected: `scan` holds the failing line in the first two, at most 400 lines, stdout's first; the tail holds the failing line in both, in at most 8 lines; with stdout alone, its last 200 and its last 8, as today.
  - Must not: give another order in another run.
  - Check: `.claude/bin/test_cycle_zzzl.py`
  - WP: WP-01

- AC-015 · Each pack knows its disabled tests and its configuration
  - Action: `core.disabled_tests` with each mark and each "not one" of the first table of section 6, in a file of its language; the hook, for an agent that owns the file, with a `Write` that adds `@Disabled` to `src/ATest.java` and `[Fact(Skip = "x")]` to `UserTests.cs`; and the hook with a `Write` on each file of the second table, there and not there, and with `config_edit`.
  - Expected: each mark counts, and no "not one" does; both writes are refused with `tests are not disabled`; a change to a file that is there is refused, with `config_edit` in the text, a new one and one with `config_edit` pass. Each pack of `PACKS` has `extensions`, `dependencies`, `skips` and `configs`, none of them empty, and `PACKS` has the packs of `.claude/rules-library/`.
  - And: the close of a stage reports the same two.
  - Must not: count `skip` in a file of a language that does not use it, such as `items.skip(3)` in Rust.
  - Check: `.claude/bin/test_cycle_zzzl.py`
  - WP: WP-01

- AC-016 · A versioned build folder is read
  - Action: `source_files`, and `changed_code_files` after a change to every file, in a repository that tracks `build/tool.py`, `env/e.py`, `out/o.py`, `target/t.py`, `dist/d.js`, `vendor/v.py`, `coverage/c.js` and `node_modules/n.js`, with an untracked `build/new.py`, an ignored `build/ignored.py`, an untracked folder `lib/target/` with a file, and an untracked `mine/x.py` beside `mine/pyvenv.cfg`; and with a `pyvenv.cfg` written into a versioned folder; the ratchet with a baseline without the key and a function over the limit in `build/tool.py`; `quality --update`, and the ratchet again after the function grows; and `quality --init` in the same repository.
  - Expected: the first four and `build/new.py` are given; the others are not. The ratchet passes with the old baseline; the update adds the entry and the key; the function that grows then fails. `--init` records the function of `build/tool.py` and the key.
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
  - Action: a `usage.jsonl` with a good line, a line cut short, `7`, `{}`, a record whose `input` is a text, one whose `cost_usd` is, and a good line cut at its end with no new line; then `agentic.py status`, a `ledger_update`, a `ledger_update` under another plan, `append_usage` of one record, and `record_usage` of one run from two threads at once.
  - Expected: the ledger is written each time, with the good records under their own plan and none of them under the other, and with `damaged line(s) of usage.jsonl left out`; the new record is read back; the run is there once.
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
- Patterns to mirror: `.claude/bin/core.py:766-772`, `.claude/bin/lang_packs.py:126-131`.
- Gotchas:
  - `launch.py` and `verification.py` are at 800 lines of 800, `guardrail.py` and `stage.py` at 794, and `core.py`, at 690, takes most of what is new;
  - `fallback_run` imports `core`, so `core.stop` loads it inside the function, with `sibling`;
  - the hook's modules stay light (`test_lean_hook.py`): `core` imports `lang_packs` inside the functions that need it, never at the top;
  - `stop` between the start of an agent and its record: `agent` records under the lock and reads `stop` in the same write, so one of the two sees the other;
  - an agent that `stop` ended gives no report: `launch` must halt before the engine reads that as a failure, or `resuming` starts a fresh one;
  - `process_mark` of the run itself may take seconds on Windows: it is read once, before the first step;
  - an agent of the ledger that `end_agents` ends keeps its entry as running until the next `stop`, which sees its pid gone: only one that starts while `stop` runs;
  - the tests that import `pipeline_args` and `amended_args` from `launch` keep working: `launch` imports them;
  - `test_agentic.py` replaces `USAGE` to read it under the lock: the lock stays, and only its record changes;
  - a git that lists an unmerged path gives it once per stage: the files stay unique;
  - Ruby's and PowerShell's marks are read line by line (`re.M`).
- Validation: `python3 -m unittest discover -s .claude/bin -p test_cycle_zzzl.py -k StopTests -k OutputTests -k PackTests -k FolderTests -k WaitTests -k UsageTests`; the same with `-p` `test_agentic.py`, `test_faster_runs.py`, `test_guardrail.py`, `test_cycle_zzzc.py`, `test_cycle_zzzk.py`, `test_cycle_zk.py`, `test_cycle_zzc.py`, `test_cycle_e.py`, `test_quality.py`, `test_repo_scan.py`, `test_cycle_zzz.py`, `test_cycle_zv.py`, `test_workflow_usage.py`, `test_cycle_zzi.py`, `test_cycle_zzv.py` `test_cycle_zzzb.py`, `test_cycle_zzza.py`, `test_launcher.py`, `test_definitions.py`, `test_cycle_w.py`, `test_native_usage.py`, `test_review_fixes.py` and `test_lean_hook.py` (`-k HookPathTests`), with no other `-k`.

#### WP-02 · Texts and release
- Wave: 2, after WP-01: the budget is measured with both in place. Files: section 4. ACs: AC-019.
- Gotchas: with 2.17.0 in the old file, `ADJACENT_FROM` is `(2, 18, 1)`, since 2.18.0 has no version below it in the new one, and `"2.17.0"` ends the list of `test_cycle_zzp.py:338-340`; `upgrade_notes.py` has 698 lines of 700, so 2.17.0 leaves before the new notes come; `docs/how-to/README.md` is at its limit of 260 lines (`test_cycle_zzt.py:59`), so its lines 150 and 223, which speaks of linters and formatters and now of test runners too, change in place.
- Patterns to mirror: `.claude/bin/upgrade_notes.py:7-20`.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_cycle_zzzl.py -k ReleaseTests`; the same with `-p` `test_releases.py`, `test_lean.py`, `test_cycle_zzp.py`, `test_cycle_zzt.py` and `test_definitions.py`, with no `-k`; `python3 .claude/bin/agentic.py version-check`.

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
               ".claude/bin/verification.py", ".claude/bin/quality.py", ".claude/bin/repo_scan.py", ".claude/bin/guardrail.py", ".claude/bin/stage.py",
               ".claude/bin/unrun_scan.py", ".claude/bin/open_stdin.py", ".claude/bin/workflow_usage.py", ".claude/bin/installer.py", ".claude/bin/test_agentic.py", ".claude/bin/test_cycle_zzzc.py",
               ".claude/bin/test_cycle_zze.py"],
     "acs": ["AC-013", "AC-014", "AC-015", "AC-016", "AC-017", "AC-018"],
     "mirror": [".claude/bin/core.py:766-772", ".claude/bin/lang_packs.py:126-131"]},
    {"id": "WP-02", "wave": 2, "depends_on": ["WP-01"],
     "files": ["docs/how-it-works.md", "docs/how-to/README.md", ".claude/bin/upgrade_notes.py", ".claude/bin/upgrade_notes_old.py",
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
- **No marks for the agents of a run.** A process that its parent has not waited for keeps its pid, and the parent is checked by its mark. The record is left right after the wait: the moment between both is accepted (section 11).
- **The last lines of each stream, not one mixed stream.** Mixing by arrival breaks lines and changes from run to run.
- **`build`, `env`, `out` and `target` are read when versioned; `dist`, `coverage`, `vendor` and `node_modules` never.** The user's decision.
- **An old quality baseline keeps its view** until a person runs `quality --update`. The alternative, failing on upgrade, would make a patch need work.
- **A pack's marks only in its files.** `skip` and `pending` are ordinary words elsewhere.
- **A patch, 2.51.2.** Nothing a plan holds has to change. A package that changes one of the newly protected files needs `config_edit`, which the hook's refusal says; the notes name it.
- Written with Opus 5.6, the model the user confirmed.

## 11. Risks and open questions
- A project whose tests are skipped in a way the tables do not hold goes unseen, as today.
- A project whose plan owns a newly protected file without `config_edit` has its package blocked. The refusal names the file and the way out.
- Between the wait for an agent and the end of its record its pid is free: a process that took it in that moment, while `stop` reads the record, would be ended. It is the time of one write to disk.
- On Windows `stop` ends an agent with `taskkill`; the tests of AC-013 run there in CI, not measured here.
- Rollback: revert the release; a baseline with the new key is read by 2.51.1, which ignores it.

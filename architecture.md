# Architecture: a whole green stays good when all that changed since is what its command does not read (issues 387 and 384; agentic-flow 2.50.0)
Type: change · Size: standard

Executed by hand by the maintainer, tests first: each test of `.claude/bin/test_cycle_zzzi.py` that tells the new behaviour fails on main dfce553. `acceptance/test_docs.py` in AC-015 is a file of that test's own repository. Written with Opus 5.6, the model the user confirmed.

## 1. Goal
A green is kept by the whole tree, so any file voids it:
- **#387:** `qa.md` tells QA to run `agentic.py suite` after it writes its tests. Its own new test voids the green the verification left, and the whole acceptance runs again: 657 s in one run, about 840 s in another. Reproduced on main dfce553 with a test in Go, with no `scoped_tests`, and with a data file beside the test. With a Python test `suite` runs only that one, but the run then owes a whole verification, which costs the same.
- **#384:** a fix that changes only a document repeats the tests and the acceptance: about 14 minutes in one run.

Now the whole green of a command stands when every file that changed since is one that command does not read: for the acceptance command, QA's own zone; for the tests and the acceptance, the documents the plan declares, once the tests that read them pass.

## 2. Scope

### Included
- The acceptance green over changes of QA's zone, when the command names its own zone.
- The manifest's `documents`, and the tests and acceptance greens over them.
- `timings.kept`: what they spared.

### Excluded (non-goals)
- The build, types, lint and security phases: they run as today.
- The `tests` command after a QA test: it runs QA's files through `scoped_tests`, or whole, as today.
- A green of an earlier run: only those of this run count.
- A finding on layout that waits for the next fix cycle (#388), and the reuse by package (#383).
- A scoped verification, after a failed one: its command is not the whole one, so it runs as today.
- The engines: neither changes. All goes through `run_logged`.

## 3. Stack
Python 3.9+, standard library only. Tests: `unittest`. No new dependency.

## 4. Repository structure
```
.claude/bin/kept_green.py            WP-01  new: when a green stands, and the checks of `documents`
.claude/bin/command_log.py           WP-01  run_logged asks it; timings.kept
.claude/bin/reuse.py                 WP-01  the .green says where its result is; partial_plan and whole_owed ask it
.claude/bin/manifest_check.py        WP-01  the errors of `documents`
.claude/bin/agentic.py               WP-01  its warnings
.claude/bin/installer.py             WP-01  INSTALL_BIN
.claude/agents/qa.md                 WP-02  what `suite` repeats
.claude/commands/architect.md        WP-02  `documents`
.claude/commands/implement.md        WP-02  `kept`
docs/how-it-works.md                 WP-02
.claude/bin/upgrade_notes.py         WP-02  notes of 2.50.0; loses 2.16.0
.claude/bin/upgrade_notes_old.py     WP-02  gains 2.16.0
.claude/bin/test_cycle_zzp.py        WP-02  the list of the old notes
.claude/bin/test_releases.py         WP-02  ADJACENT_FROM
.claude-plugin/plugin.json           WP-02  2.50.0
.claude/flow-budget.json             WP-02  measured last
.claude/bin/test_cycle_zzzi.py       AT
.claude/flow-history.json            maintainer (last commit)
docs/architecture/0125-kept-greens.md      maintainer (archive copy), with its row in docs/architecture/README.md
```

## 4b. Existing code context

The sizes are those of main dfce553; the lines, those of the finished change.

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| How a command is run or replayed | `.claude/bin/command_log.py:260-314`, `.claude/bin/command_log.py:367-400` | the cache is keyed by the report key, the words and the tree; a green is replayed to everyone, a red one only with `replay_failure` | read |
| The last whole green of this run | `.claude/bin/reuse.py:85-105`, `.claude/bin/reuse.py:117-126` | `.green` holds `{path: sha1}`; any red of that key removes it | read |
| `suite`, its partial run and what a run owes | `.claude/bin/reuse.py:258-292`, `.claude/bin/reuse.py:172-193`, `.claude/bin/reuse.py:237-245` | one plan for both commands; in doubt, the whole | read |
| A changed test by itself | `.claude/bin/reuse.py:205-218`, `.claude/bin/scoping.py:76-81` | exit 0 and a result with `ran` | read |
| The verify phases and the acceptance | `.claude/bin/verification.py:436-443`, `.claude/bin/verification.py:189-209` | both go through `run_logged`; `verification.py` is at 800 lines of 800 | read |
| The zones | `.claude/bin/core.py:306-309`, `.claude/bin/core.py:274-276`, `.claude/bin/core.py:346-348` | a path ending in `/` owns the folder | read |
| The checks of an optional field | `.claude/bin/scoping.py:34-40`, `.claude/bin/scoping.py:43-48`, `.claude/bin/manifest_check.py:296-301` | a list of texts; `manifest_check.py` is at 797 lines and `agentic.py` at 799, of 800 | read |
| Tests that stay | `.claude/bin/test_cycle_zzzg.py:116-126` | their acceptance command, `runner.py acceptance`, names no path, so a change of QA's zone still repeats it: no test of that file changes | read |
| The old notes | `.claude/bin/test_cycle_zzp.py:336-349`, `.claude/bin/test_releases.py:18` | `upgrade_notes.py` has 694 lines of 700 | read |

## 5. Data model
- `documents` in the manifest, optional: `{"files": [...], "read_by": [...]}`. `files`: documents (`.md`, `.markdown`, `.rst`, `.adoc`), or folders ending in `/`, of which only the files with those extensions count. `read_by`: the test files that read any of them; required, `[]` when there is none.
- A `.green` gains `entry`, the name of the cache file with its result.
- A log line may have `kept`: the seconds that the green it stands on took.
- `timings` gains `kept: {"runs", "seconds"}`, only when there is one: the seconds of the greens, without taking away those of the tests of `read_by`.

## 6. Contracts between modules
```python
# .claude/bin/kept_green.py
def names_its_zone(manifest):
    """Whether the acceptance command names files of its own zone and nothing that holds QA's."""
def why_repeated(manifest, changed, files):
    """Why the acceptance command may read `changed`, files of QA's zone only, or None. files: every path of the repository."""
def of_qa(manifest, changed):  # the changed files of QA's zone
def spared(manifest, key, changed, files):
    """(the changed files of QA's zone, the changed documents) that the command of that key does not read."""
def held(manifest, key, argv, by, timeout):
    """run_logged's result of a whole command, from its last green in this run, when it does not read what changed since; else None. May run the tests of `read_by`."""
def documents_errors(manifest):  # [text], each starting with "documents: "
def documents_warnings(manifest):  # the same
```

The constants at the top of `.claude/bin/kept_green.py:14-42` are part of this contract, and so are the reasons that `why_repeated` returns.

**`names_its_zone`**: the command is told to run a path of the acceptance zone, and nothing that holds QA's. In doubt, False.
- The command has one of the only forms whose paths are read as such (`_arguments`): a runner (`PATH_RUNNERS`: pytest, unittest, jest, vitest, phpunit, rspec; not mocha, ava nor playwright, which add the files of their configuration) by itself, after a wrapper (`WRAPPERS`: npx, uvx, uv run, poetry run, bundle exec, pnpm exec) or after an interpreter's `-m`; `go test`; and a script given to its interpreter, but not one of `node_modules/` or `vendor/`. Any other, `make`, `npm run`, `docker compose run` or `python -m tox` for some, may be a task whose real command is written elsewhere: False. Only the words after the runner or the script count as paths.
- A path is a word that is no option, nor the value of one, but for the few of `PLAIN_OPTIONS`, which take no value or take the folder. So `-m acceptance`, `-k acceptance` and `--config acceptance/x.ts` are none.
- It needs its slash (`./acceptance/...`, `acceptance/`), but for the runners, which take a bare folder.
- No word of the whole command, an option's value and the script too, is the whole repository (`.`, `...`), an absolute path, one with `..`, QA's zone, inside it, a folder that holds it, or has the name of its folder; nor a glob or a regular expression (`PATTERN_RE`), but after `-p` or `--pattern`, unittest's: jest reads a glob as a regular expression, and with a bad one runs everything. The two zones do not overlap.
- Words are read without `./`, a `::` part, and a final `/`, `/...` or `/**`.

**`why_repeated`** gives why the acceptance may read some files of QA's zone, or None:
- not `names_its_zone`;
- a word of its command that is no option is part of one of those files' absolute paths, in any case: a runner may take it as a pattern;
- one of the files is in the zone by its own name, not by a folder: a runner may load it for where it is (`tests/conftest.py`);
- one of the files is under a `__mocks__` folder: jest gives it to every test;
- a file outside QA's zone has the name of its folder (the last segment of the zone) as a whole word, or in a path in any case. It looks in every file but Markdown and its like outside the acceptance zone, `.claude/`, and those that say nothing of what a command loads, unless the command names them (`SILENT_RE`: CI workflows, ignore files, `.gitattributes`, `CODEOWNERS`), and binaries. In a lock file only the zone's whole path counts, since its hashes may hold any two letters. A list of the ways to use a folder, or of the files that configure a runner, always lacked one. A comment that says `qa` repeats the acceptance too. A file that cannot be read counts as one that has it.

`suite` (`reuse.note_repeat`) prints that reason (`The acceptance runs again for files of QA's zone: ...`) when only files of that zone changed, so a project can see why nothing was spared.

**`spared`**, for the tests or the acceptance command:
- the files of QA's zone, for `acceptance` only, when `why_repeated` gives none;
- a declared document, new, changed or deleted, when no file of code (`CODE_EXTS`), of a tests folder or of a test zone, but those of `read_by`, has its name in its text, and the command itself names neither it, nor a folder that holds it, at any depth, nor the whole repository, nor its kind (`*.md`), which no `.ini`, `.cfg` nor `.toml` names either. Markdown, `.claude/`, `.json`, `.yaml` and `.toml` do not count. The case does not matter, and a file that cannot be read counts as one that has it.

**`held`** gives a result when `argv` is the whole command of that key, it has a `.green` with the same build output, whose result is still in the cache, something changed since, and every changed file is spared. When a document is among them, the files of `read_by` of that key run first, one by one: `acceptance` those of the acceptance zone, through `acceptance.files_command`, and `tests` the others, through `scoped_tests`. Each must end with 0 and show that a test ran; one whose command is the whole one is not run twice: None. They have the time that 1.1 times the green's seconds leaves of `timeout`, so the whole command still fits after them. If one does not pass, or is missing, or there is no time, None: the whole command runs, with what `run_logged`, which measures it, has left of `timeout`, and its answer is the one that counts, and a green of it is the one that later changes are compared with.
The result is the stored one, with `cached` true, 0 seconds, `kept` (the seconds of the green) and a `tail` that says `reused: a whole green of this run; since then only N file(s) that it does not read changed`.
It is not stored, nor kept as a new `.green`: the next change is compared with the last whole run.

**`run_logged`** asks `held` after its own cache and before it runs anything, with the cache on and without `replay_failure`. So it serves `suite`, `verify`, `acceptance` and the stop gate, when they run the whole command.

**`partial_plan`** leaves out, for the acceptance command, what `spared` gives of QA's zone. A document is a change like any other there: `suite` then runs both commands through `run_logged`, which knows about it. **`whole_owed`** does not owe a command whose changed files since its green are all of QA's zone and spared, over the same build output. A document that changed since is owed: QA writes none. So after a partial `suite` over a QA test, the whole verification that the run owes runs the tests, and the acceptance stands.

When a changed test does not pass by itself, `suite` counts the seconds of the whole commands that must run, and forgets their greens when they do not fit in the call: not those of an acceptance that stands.

**`documents`.** Errors: a shape other than the one of section 5; a path that is not relative or has a backslash; a folder in `read_by`; a file with another extension; a file inside the acceptance or QA's zone, or a folder that overlaps one; a test of `read_by` with no command to run it (`acceptance.files_command` for one of the acceptance zone, `verify.tests` and `scoped_tests` for the others). Warning: a file of code or of a test zone that names a declared document and is not in `read_by`: it voids the green each time.

`AGENTIC_NO_CACHE=1` turns all of it off.

## 7. Conventions
The repository's own. When in doubt, the whole command runs.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-013 · QA's own files do not repeat the acceptance
  - Scenario: a repository whose acceptance command has `acceptance/`, and with no file that names QA's folder but a CI workflow, the README and `.gitignore`; `verify` green.
  - Action: QA adds a Go test, a data file, a note, or a Python test, each alone, and runs `agentic.py suite`; then `close-stage qa QA=pass --end`, and `verify`; the same with no `scoped_tests`.
  - Expected: the tests command runs, whole or with the Python test; the acceptance one does not, in `suite` nor in `verify`; the output has `reused: a whole green of this run`; `timings.kept` counts it. After the Python test the close owes the whole, and the `verify` runs only the whole tests.
  - Must not: skip the tests command for a change of QA's zone.
  - Check: `.claude/bin/test_cycle_zzzi.py`
  - WP: WP-01

- AC-014 · In doubt, the acceptance runs
  - Action: the same with a change of code, of the acceptance zone, or of a file outside every zone beside QA's; with a file of the acceptance zone, a root `conftest.py`, a script, a `package.json`, a `pytest.ini`, a `.mocharc.yml`, a `.rspec` or a `phpunit.xml` that uses QA's folder by path or as a module; with a command that names no path, the whole repository, or a folder that holds both, `-m acceptance`, `-k acceptance`, `make acceptance`, `npm run acceptance`, `hatch run test acceptance/`, or its zone only as an option's value; with a QA file whose path has the command's word, or that is under `__mocks__`; after a red acceptance; with another build output; with the stored result gone; and with `AGENTIC_NO_CACHE=1`.
  - Expected: the whole acceptance command runs, and `suite` says why when `why_repeated` has a reason.
  - Must not: give the acceptance's green for any of them.
  - Check: `.claude/bin/test_cycle_zzzi.py`
  - WP: WP-01

- AC-015 · A document does not repeat the suites
  - Scenario: `documents` with `docs/guide.md` and the folder `manual/`, read by `acceptance/test_docs.py` and `tests/test_manual.py`; `verify` green, with `lint` too.
  - Action: change, add or delete a document, and `verify`; the same with a reader that fails, that is missing, or that counts no test; with a test that is not in `read_by` and names it; with a file of another extension in `manual/`; with a change of code beside it; and with no `documents`.
  - Expected: in the first, `lint` runs whole, each reader runs through its command, neither whole command does, and `verify` ends with 0. In the others the whole command of that reader, or both when the change is not of a reader, runs and gives the answer. With no time for the readers and the whole one, no reader runs.
  - Must not: take the kept green when a reader fails; run for ever when a reader is the whole acceptance command.
  - Check: `.claude/bin/test_cycle_zzzi.py`
  - WP: WP-01

- AC-016 · `validate` checks `documents`
  - Action: `validate` with each error of section 6, with a test that names a document and is not listed, and with a right one.
  - And: `INSTALL_BIN`, whose names have no extension, has `kept_green`.
  - Expected: exit 1 and a line that starts with `documents:` for each error; `warning: documents:` with the test's path; neither.
  - Must not: refuse a right plan, or fail for the warning alone.
  - Check: `.claude/bin/test_cycle_zzzi.py`
  - WP: WP-01

- AC-017 · Release
  - Action: read the repository's files; `agentic.py version-check`.
  - Expected: `NOTES["2.50.0"]` has a `feat:` note for `#387` and one for `#384`; `architect.md` and the guide name `documents`, `implement.md` names `kept`, and `qa.md` says that the acceptance is not repeated for QA's own files.
  - Must not: lose the note of 2.16.0; leave `plugin.json` at another version.
  - Check: `.claude/bin/test_cycle_zzzi.py`, marked `FLOW_REPO_ONLY`; `test_cycle_zzp.py` for the old note; `version-check`.
  - WP: WP-02

### Work packages

#### WP-01 · The green that stands
- Wave: 1. Files: section 4. ACs: AC-013 to AC-016.
- Patterns to mirror: `.claude/bin/reuse.py:129-141`, `.claude/bin/reuse.py:205-218`.
- Gotchas:
  - `command_log` imports `reuse` inside its functions; `kept_green` is imported the same way, and it reads `command_log.CACHE_DIR` when called;
  - a reader runs through `run_logged` with its `{files}` form; when that is the whole command, as with one acceptance file, `held` would call itself for ever, so `_readers_pass` refuses it;
  - a reader that fails removes the `.green` of its key (`forget_green`), so nothing stands on it later;
  - `manifest_check` imports `kept_green`, which takes `relative_path` from it: that import stays inside the function;
  - `tree_key` is a double in `test_cycle_zzj.py`, where there is no `.green`: `held` gives None;
- Validation: `python3 -m unittest discover -s .claude/bin -p test_cycle_zzzi.py -k KeptTests -k DocumentTests -k ManifestTests`; and `python3 -m unittest discover -s .claude/bin -p test_cycle_zzzg.py`.

#### WP-02 · Texts and release
- Wave: 2, after WP-01, whose module the test file imports. Files: section 4. ACs: AC-017. The budget is measured last.
- Patterns to mirror: `.claude/bin/upgrade_notes.py:7-14`.
- Gotchas:
  - `architect.md` and `implement.md` together are at 48603 bytes of 48610: what they gain, they must lose, and `test_cycle_zzu.py` holds the budget to what is measured;
  - `test_cycle_zzzg.py` pins `only those test files run` in `qa.md`, whose next words, that a changed fixture or helper runs the whole suite, are no longer true of QA's own files.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_cycle_zzzi.py -k ReleaseTests`; the same with `-p` `test_cycle_zzp.py`, `test_cycle_zzu.py`, `test_cycle_zzzg.py`, `test_releases.py` and `test_lean.py`, with no `-k`; `python3 -m unittest discover -s bench`, and `-s bench/acceptance`; `python3 .claude/bin/agentic.py version-check`.

```json wp-manifest
{
  "maintainer": true,
  "flow_version": "2.49.0",
  "stack": ["python"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(node .claude/bin/test_workflow.mjs:*)"],
  "acceptance": {"files": [".claude/bin/test_cycle_zzzi.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_zzzi.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": [], "codemap": null},
  "pins": {"literals": [], "untouched": [
    {"file": "acceptance/test_docs.py", "reason": "it only checks that the README links to how-it-works.md"},
    {"file": "bench/acceptance/test_acceptance_bench.py", "reason": "it reads the version from plugin.json, whatever it is"},
    {"file": "bench/test_bench.py", "reason": "it writes its own plugin.json"}]},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [],
     "files": [".claude/bin/kept_green.py", ".claude/bin/command_log.py", ".claude/bin/reuse.py", ".claude/bin/manifest_check.py",
               ".claude/bin/agentic.py", ".claude/bin/installer.py"],
     "acs": ["AC-013", "AC-014", "AC-015", "AC-016"],
     "mirror": [".claude/bin/reuse.py:129-141", ".claude/bin/reuse.py:205-218"]},
    {"id": "WP-02", "wave": 2, "depends_on": ["WP-01"],
     "files": [".claude/agents/qa.md", ".claude/commands/architect.md", ".claude/commands/implement.md", "docs/how-it-works.md",
               ".claude/bin/upgrade_notes.py", ".claude/bin/upgrade_notes_old.py", ".claude/bin/test_cycle_zzp.py",
               ".claude/bin/test_releases.py", ".claude-plugin/plugin.json", ".claude/flow-budget.json"],
     "acs": ["AC-017"],
     "mirror": [".claude/bin/upgrade_notes.py:7-14"]}
  ]
}
```

## 9. Test strategy
The acceptance file first, red: a temporary repository whose commands write down how they were called (`ReuseCase` of `test_cycle_zzzg.py`), driven through the command line. Then every suite as CI runs it.

## 10. Decisions
| Decision | Discarded | Why |
|---|---|---|
| The acceptance green stands over QA's own files, at the end of the run too | Refusing `suite` to QA; one whole run at the end; leaving it | The user's choice. Refusing would leave a data file or a changed fixture unseen, and one at the end spares nothing. It changes a decision of design 0123, that no verification takes a green of another tree. |
| Only when the command names its zone | A field in the manifest; always | The user's choice: with no declaration, and never for a command that may collect the whole repository. |
| Documents declared, with the tests that read them | Searching who names them | The user's choice: a test that goes through a folder names no document. The search is kept as a second guard. |
| Only the tests and the acceptance | Every phase | Lint reads documents, and the others were not reported as costly. |
| A path, never a bare word, but for known runners | Any word equal to the zone | `pytest -m acceptance` and `make acceptance` may run the whole repository. A project may add the slash. |
| Only known forms of a command, and any mention of QA's folder | Lists of the tasks and of the configuration to leave out | Three reviews found another one missing each time. What is not recognised costs a run, not a false green. |
| No `.txt` | Any text | `requirements.txt` and `CMakeLists.txt` are no documents. |
| One plan, `feat:`, 2.50.0 | One for each issue | Both are the same question. A new field: MINOR, by design 0096. |
| WP-02 after WP-01 | One wave | Its test file imports the new module, and the budget is measured with both in place. |

## 11. Risks and open questions
- An acceptance test that goes through every file of the repository, QA's included, without naming QA's folder, is not run again. The next verification with a change of code runs it.
- A script that takes `acceptance/` and loads QA's files by a path that it builds is not seen, nor one that ignores the path and takes the whole repository.
- One of the listed runners may take files beside those of the command in a way not known here, as mocha and playwright do. None is known.
- The 1.1 of the readers' time is not measured.
- An unstable acceptance test runs once less, so a run may no longer see it fail. It happened in one of the two runs.
- A test that reads the documents by a folder, and is not declared, is not run. That is what `read_by` is for.
- What QA wrote in the two runs is not known: the first cause is reproduced, not observed. `timings.kept` will tell.
- A project whose acceptance command is a task or a script with no path, or where some file says `qa`, gains nothing for #387. `suite` says why.
- After a partial `suite`, a fix of a document alone and another `suite`, the close may owe a verification that has nothing left to run, and again at each such close: it costs a gatekeeper call.
- A document that a configuration file reads (`package.json`, `pyproject.toml`) by its name is not found by the search, which would void every README: the plan must not declare it.
- `agentic.py` is at its 800 lines: the next change of it must first move code out.
- Rollback: revert the commit.

## Annex A · Conflict scan
| Pair or package | What each assumes | Ruling |
|---|---|---|
| WP-01 · WP-02 | the texts describe `documents` and `kept` | section 5 is what they follow |
| WP-01 | `suite` of design 0123 still gives one plan for both commands | only the acceptance's own list gets shorter |
| WP-01 | `forget_green` keeps no green after a red | `held` relies on it |

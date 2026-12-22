# Architecture: packages H and G of #244: the receipt lists every file a run changed, validate leaves the run's own tests out of the reused criteria, a warning for a slow acceptance suite with no files_command, one run for the callers that ask while it is going, and a measure of what a cache across runs would save (issues 329, 330, 328, 250; agentic-flow 2.42.0)
Type: change · Size: standard

Executed by hand by the maintainer, tests first: each test of `test_cycle_zzj.py` fails on main 5e9f381, except those that guard what already works.

## 1. Goal
**Package H, first (what the flow reports):**
- **#329:** the receipt's "Changed" lists only the files of each package's last report, because a fix's report replaces the one before. It lists instead the files each `close-stage` saw changed.
- **#330:** validated after its run, a plan is told to renumber its criteria because wave 0's own tests carry them. Those tests no longer count.

**Package G (what a run costs).** In one field run (issue 328) six packages in parallel reran the whole acceptance command on the same red tree: 12 runs of 167 to 240 s on one tree:
- **Warning (#328):** `validate` says so when the last run spent long on reruns of the whole acceptance command and the manifest has no `acceptance.files_command`.
- **Shared runs (#328):** an agent that asks for a command already running on the same tree waits for that run and takes its result.
- **Measure (#250, the user's decision: "medir primero"):** each run records which of its verify and baseline commands had already passed, on the same tree, in an earlier run, how long they took, and whether they passed again. Nothing is reused across runs.

## 2. Scope

### Included
- `receipt.py` (#329); `manifest_check.py` and `pins_scan.py` (#330).
- `command_log.py`: the three changes of package G. `compat.py`: a lock with a deadline.
- `stage.py`: the record of the cycle's own tests (#330); what `acceptance` and `suite` print for a shared run. `agentic.py`: `validate` prints the warning.
- Texts: `how-it-works.md`, `implement.md`; `NOTES["2.42.0"]`, `plugin.json`, the budget.

### Excluded (non-goals)
- Replaying to anyone a stored failure of a run that had ended before the caller asked: the rule of #248 stays, with its one exception (the red close of an acceptance stage).
- Sharing for anyone but an agent's `acceptance` and `suite`. A verification runs by itself. The stop gate runs by itself too: a wait could leave it no time, it would end in 124, and it lets a package through on 124.
- Recording QA's files and those of the repairs whose close the result does not keep (#329): the receipt says when some may be missing.
- Reusing any result across runs (#250), or changing the gatekeeper calls.

## 3. Stack
Python 3.9+ standard library and `unittest`.

## 4. Repository structure
```
.claude/bin/receipt.py            WP-01  _changed from the stages' checks, _unlisted, render_receipt
.claude/bin/manifest_check.py     WP-01  test_numbers
.claude/bin/pins_scan.py          WP-01  before_run, own_tests
.claude/bin/core.py               WP-01  OWN_TESTS
.claude/bin/compat.py             WP-01  locked_within
.claude/bin/command_log.py        WP-01  sharing, rerun_warnings, passed before
.claude/bin/stage.py              WP-01  write_run_files keeps own-tests.json; show_run
.claude/bin/agentic.py            WP-01  validate prints rerun_warnings
.claude/commands/implement.md     WP-01  timings: shared, passed_before
docs/how-it-works.md              WP-01
.claude/bin/upgrade_notes.py      WP-01  NOTES["2.42.0"]
.claude-plugin/plugin.json        WP-01  2.42.0
.claude/flow-budget.json          WP-01  measured by test_lean
.claude/bin/test_cycle_zzj.py     AT
.claude/flow-history.json         maintainer (last commit)
docs/architecture/0098-packages-h-g.md  maintainer (archive copy), with its row in docs/architecture/README.md
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| What the receipt lists today | `.claude/bin/receipt.py:46-49` | `files` of each last report, as the agent wrote them | read |
| The line of a close | `.claude/bin/stage.py:237-238` | `<id>: <n> file(s) changed: a, b`, one per owner (WP-NN, AT, DOCS), kept in `stages[].check`; with no file it ends at `changed`, with no colon. `.claude/bin/launch.py:479-522` cuts a long output from its start | read |
| Files outside every zone | `.claude/bin/pipeline_parts.py:228-237` | `outside_zone_files(output)`: the paths under `OUTSIDE OWNERSHIP`, which the owners' lines leave out | read |
| Paths with the root removed | `.claude/bin/findings.py:174-187` | `_without_root(text, root)`: "/" for "\\", a drive letter of another case too | read |
| The criterion numbers of the tests | `.claude/bin/manifest_check.py:767-783` | skips the files the plan names; the file is at 800 lines | read |
| The run's own acceptance files | `.claude/bin/stage.py:295-308` | `stored_run_files()`: None after a relaunch on an edited plan, and an amended wave 0 deletes the file (511-512), so it is not enough here. Every record goes through `write_run_files` (328-331) | read |
| New in this cycle | `.claude/bin/pins_scan.py:54-61` | `in_head()`: the same idea for the pins (#263) | read |
| The one place a manifest command runs | `.claude/bin/command_log.py:170-203` | cache hit, else clear the report, run, store, log | read |
| Who calls it | `.claude/bin/stage.py:406` | `by` is `agent` here and at `.claude/bin/stage.py:420`, `gate:<id>` at `.claude/bin/stage.py:646`, `DOCS` in lint_scan, `verify`, `baseline` or `acceptance` in verification | read |
| A run's start | `.claude/bin/command_log.py:213-227` | `reset()` empties the log and the cache; called by `pipeline-plan` | read |
| The existing warning | `.claude/bin/command_log.py:90-106` | reads the last run's log through `_lines()` | read |
| `timings` | `.claude/bin/command_log.py:308-335` | `test_command_log.py` compares whole rows: a new key appears only when it says something | read |
| Locks | `.claude/bin/compat.py:19-50` | msvcrt on Windows, flock elsewhere. `LOCK_BUSY_ERRNOS` lacks EAGAIN and EWOULDBLOCK, which a non-blocking flock raises | read |
| The text two tests pin | `docs/how-it-works.md:179` | it must keep "never replays a failure": `test_cycle_d.py` and `test_cycle_zc.py` look for it | read |
| What an agent sees | `.claude/bin/stage.py:343-349` | `(reused)` or the seconds | read |
| validate's list of warnings | `.claude/bin/agentic.py:291-299` | one line each | read |
| The unit test of replays | `.claude/bin/test_command_log.py:60-75` | it patches `_stored`, `_store`, `_append`, `run_command` | read |

## 5. Data model
- `OWN_TESTS = STATE / "own-tests.json"` (core.py): `{"plan": <first line of architecture.md>, "files": [...]}`, the files the runs of this plan wrote, for #330. `write_run_files` and the ownership check of every stage add theirs and keep those that still exist; a plan with another title starts again. A file of it that is in HEAD counts with HEAD's text. Unreadable or another plan's: empty. A write that fails is ignored: it costs a warning.
- The receipt gains `unlisted`: sentences that say which files "Changed" cannot list; `[]` when none of the known cases applies.
- `entry.with_suffix(".lock")`, beside the cache entry `<hash>.json`: an empty file, locked by the run of that entry while it goes. The system releases it when the process dies.
- `entry.with_suffix(".last")`: the result of the last run that held that lock, plus `ended` (`time.time()` right after the command ended). Written and read only with the lock held; the next run writes over it. It is there for callers that waited, never for a later one; the cache entry `.json` is written as today. The newest `CACHE_MAX_ENTRIES` are kept, as with the entries: pruning is the one deletion without the lock of that entry, and costs a rerun at most. The `.lock` files are never pruned, only removed with the folder by `reset()`: on Linux, removing a held one would let a second holder in.
- A log line of a shared run: `{"command", "tree", "seconds": 0.0, "exit", "cached": true, "shared": true, "waited": <s>, "by"}`.
- `PASSED_BEFORE = STATE / "passed-before.json"`: a list of `sha256("<command>\0<tree>")`, each once, the last to pass at the end, the newest `PASSED_KEPT` (300). `reset()`, before it deletes the log, adds to it each line of the log by `verify` or `baseline` with exit 0 and a tree, replayed or not. It does not write the file when there was no log and no file. A file that is not a list of strings reads as empty.
- A log line of an uncached run by `verify` or `baseline` whose command and tree are in that list: `"passed_before": true`.
- `timings` gains `shared` (`{"runs", "waited"}`), only when a run was shared, and `passed_before` (`{"runs", "seconds", "failed_now"}`), only when `PASSED_BEFORE` exists: then zero is an answer too. `seconds` is what those runs took this time; `failed_now` counts those that exited other than 0 now, without `NOT_STORED` (a timeout, a command that could not start). Only commands that ran are counted: a phase replayed from the same run is not.

## 6. Contracts between modules

```python
# receipt.py
CHANGED_RE  # ^(WP-\d+|AT|QA|DOCS): \d+ file\(s\) changed(?:: (.+))?$, multiline; the files are split on ", "
def _changed(result):  # {id: sorted files}: the union of the files every stages[].check names for that id. A package no
#   check names gives its last report's files, as today; one a check names, with 0 files too, never does. An id with no
#   file is left out. The paths of pipeline_parts.outside_zone_files(check) go under the key "outside any zone". Every path through findings._without_root(path, str(ROOT)), "./" removed
def _unlisted(result):  # in this order, the ones that apply; render_receipt prints each as "- <sentence>" after the files
#   a QA report, or qa_test_repairs not empty: "QA: its files are not in the record" + SEE
#   at_test_repairs not empty: "AT: its repair of old tests is not in the record" + SEE
#   a check that starts with "[truncated]" or "[trimmed]" (launch.py cut it): "the output of a stage was cut: files may
#   be missing" + SEE
#   failed_stage set, but "prepare", "baseline", "budget" or "stopped" (not stages that write): "the run stopped at <failed_stage>: files of that stage may be missing" + SEE
#   SEE = "; until the commit, `git status` shows them"
#   With no file and a sentence, "Changed" prints the sentences and no "none"
# pins_scan.py
def before_run(rel, own):  # the text a test file had before this run: HEAD's for a file in `own`, "" when HEAD has none (`git show HEAD:./<rel>` with cwd=ROOT,
#   so a project in a subfolder of its repository works; UTF-8, errors="replace"; with no git, "");
#   for any other file, the one on disk; None when it cannot be read
def own_tests():  # the set of OWN_TESTS's files when its plan is this one
def plan_title():  # the first line of architecture.md
# stage.py
def remember_tests(files):  # adds to OWN_TESTS; called by write_run_files and by check_stage with every owned changed file
# manifest_check.py
def test_numbers(manifest, text):  # own_tests() once per call; reads each file with before_run(rel, own), not from disk
# compat.py
def locked_within(fh, seconds):  # context manager: yields True holding the exclusive lock, or False when another holder
#   kept it for `seconds`. It tries at once without blocking (flock LOCK_EX | LOCK_NB; msvcrt LK_NBLCK at byte 0), then
#   every LOCK_RETRY_S; 0 or less: one try. Busy is LOCK_BUSY_ERRNOS, EAGAIN or EWOULDBLOCK; any other error is raised.
#   Called as compat.locked_within(fh, seconds)
# command_log.py
RERUN_COST_S = 600   # the seconds of agents' and gates' acceptance runs that make validate warn; not measured
SHARED_BY = "agent"  # `by` of agent_acceptance and agent_suite: the only callers that wait
WAITED_OUT = "timed out waiting for the same command, already running on this tree"
def rerun_warnings(manifest):  # [] when the manifest has acceptance.files_command or no acceptance command. Else, over
#   the last run's log (a command that _argv cannot split gives []): the lines of the whole acceptance command, compared as display(_argv(command)), not cached, with seconds, by an agent or a gate. One
#   warning when there are 2 or more and their seconds add up to RERUN_COST_S or more:
#   "agents and the stop gate ran the whole acceptance command <n> times in the last run, <s> s in all (parallel runs
#   overlap): declare acceptance.files_command, so each runs only this run's acceptance files"
def run_logged(...)  # same signature and keys; a shared result has cached True and `waited`, the seconds it waited (1 decimal)
```

**A shared run.** Every uncached run with an entry tries the entry's lock once, `compat.locked_within(fh, 0)`, whoever asks. With the lock it runs, without reading `.last`. Without it, a caller other than `SHARED_BY` runs at once, with no lock and with nothing written to `.last`. Both keep their full timeout.
1. The time asked is noted before that first try. An agent that found the lock taken waits for it, `_patience` seconds: when the command's longest run in the log fits twice in the timeout, the timeout less that run, so its own run still fits if the other one hangs; else the whole timeout.
2. When it gets the lock, it reads `.last`: that is its result, a failure too, when it exists and its `ended` is a number at or after the time asked. An older one, from a run that ended before it asked, is left alone. With no `.last` that qualifies (missing, older or with no `ended`), it reads the cache entry again, by the usual rule (a pass is replayed, a failure is not): a pass may have been stored since it first looked. Either way the result is returned with `cached` True and `waited`, without `ended`, and logged as shared.
3. That run was going when the agent asked, so its own run would have seen nearly the same. For that reason `.last` is written **also when the tree changed during the run** (the cache entry is not, as today): in a wave the tree changes all the time, and without this each waiter would run in turn.
4. `.last` is written for every exit but 124 (126 and 127 too, although the cache entry is not: the waiter's own run would end the same). After a 124 it is not: that run was cut at its own limit, which may be shorter. Then, or when the run died, the waiter runs the command itself, holding the lock, with the seconds it has left, rounded; the others still waiting share that run.
5. When the lock does not come in that time, it runs beside the other with the time left, with no lock. When less than 1 s is left, the result is code 124 with `tail` exactly `[WAITED_OUT]`, `cached` True and `waited`, the rest as in the `NO_TIME_LEFT` result; it is logged as shared.
6. The cache folder is created before the `.lock` is opened (`reset()` removes it). An `OSError` while opening or taking the lock costs the sharing: the command runs once, with no lock. An error of the run itself is not caught there, and an `OSError` while releasing the lock neither runs the command again nor loses its result. A `.last` or a cache entry that cannot be written or read costs the reuse.
7. `clear_report` runs only once the caller is going to run the command, never before it waits.

The lock covers the run, `.last`, the cache entry and the log line, in that order, so the line of a run comes before those of its sharers. `show_run` prints the shared form when the result has `waited`.

## 7. Conventions
No type annotations in the modules that have none (`compat.py` has them: keep its style); lines up to 120 characters; functions up to 60 lines, nesting up to 4.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · The receipt lists every file the run changed
  - Expected: with a wave check `WP-02: 3 file(s) changed: a.py, b.py, c.py`, a fix check `WP-02: 1 file(s) changed: b.py` and a last report that names only `b.py`, "Changed" gives the three for WP-02. AT and DOCS are listed from their checks, and what a check names outside every zone under "outside any zone". A package with no check line gives its report's files, relative and with `/`, even when the report has them absolute. With a QA report, a test-author's repair of old tests, a cut output or a stopped run, the sentence that says so.
  - Must not: raise on a stage with no check; list a package that changed nothing, whatever its report claims.
  - Check: `test_cycle_zzj.py`.
  - WP: WP-01

- AC-002 · The run's own tests do not make its criteria look reused
  - Expected: after a run that wrote `acceptance/test_x.py` with AC-001, `validate` of the plan, amended or not, says nothing about it, and still nothing after a relaunch with `start_wave` or `amended_acs`. A test of HEAD with AC-001 still warns, also when the run changed that file: only what HEAD had counts. Once the run's tests are committed, a new plan that uses their numbers is warned.
  - Must not: hide an earlier cycle's tests.
  - Check: `test_cycle_zzj.py`.
  - WP: WP-01

- AC-003 · Callers that ask while a run is going share it
  - Expected: with a run going, a second agent caller of the same command on the same tree does not start another: the command runs once, both get exit 1 and the same lines, the second with `cached` true and its log line `shared`. An agent that asks after that run ended with 1 runs it again.
    - The same when the tree changes during the run, and with three callers; when the first of three is cut, the second runs and the third shares it. When the first is cut (124), the second runs it. When another process holds the lock past the caller's timeout, the caller gets 124 and `WAITED_OUT`. A `verify` caller and a stop gate never wait, and never take a result from `.last`.
    - `acceptance` prints `(shared with a run already going, waited N s)`.
  - Must not: replay a failure that was stored before the caller asked; leave a lock behind a dead process.
  - Check: `test_cycle_zzj.py`.
  - WP: WP-01

- AC-004 · The warning
  - Expected: a log with 3 agent and gate runs of 250 s of the acceptance command gives one warning with `3 times` and `750 s`. None with `files_command`, with 599 s in all, with one run, or when the runs are cached, of `verify`, or of another command.
  - Must not: fail `validate`.
  - Check: `test_cycle_zzj.py`.
  - WP: WP-01

- AC-005 · What an earlier run had already passed is measured
  - Expected: a `verify` command that passed, then `reset()`, then the same command on the same tree: it runs again, and `timings` gives `passed_before` with 1 run; with a changed tree, 0 runs. When it now fails, `failed_now` is 1. With no earlier run, no key.
  - Must not: skip a command because an earlier run passed it.
  - Check: `test_cycle_zzj.py`.
  - WP: WP-01

- AC-006 · Release 2.42.0
  - Expected: `version-check` passes; each note has its prefix and the notes name `#329`, `#330`, `#328` and `#250`.
  - Must not: change a published note, or name a version in how-it-works.
  - Check: `test_cycle_zzj.py`.
  - WP: WP-01

### Work packages

#### WP-01 · Packages H and G
- Wave: 1. Files: section 4. ACs: AC-001 .. AC-006.
- Patterns to mirror: `.claude/bin/command_log.py:90-106`, `.claude/bin/compat.py:23-50`.
- Gotchas:
  - `test_command_log.py` patches `_stored` and `_store`: `run_logged` keeps calling them by those names;
  - `reset()` removes the cache folder, and on Windows a file another process holds open stays: it ignores errors already;
  - the lock file is not the entry: both are written while the lock is held;
  - how-it-works.md says the cache never replays a failure: keep those words and add the shared run beside them;
  - the time asked is noted before the first try at the lock;
  - `implement.md` keeps one single line with `` `timings` ``, which two tests look for: `shared` and `passed_before` go in that line;
  - open the `.lock` with an encoding or in binary: `test_quality.py` refuses a text `open` without one;
  - `manifest_check.py` is at 800 lines: what it gains, it gives up (its import of core has names on lines of their own);
  - `test_command_log.py` patches `_stored` with a dict that has no `ended`: read `.last` with `_stored` too, so that a missing `ended` means not shared.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_cycle_zzj.py`, `test_command_log.py`, `test_compat.py`, and the full verify.

```json wp-manifest
{
  "maintainer": true,
  "flow_version": "2.41.0",
  "stack": ["python"],
  "allow_bash": ["Bash(python3 -m unittest:*)"],
  "acceptance": {"files": [".claude/bin/test_cycle_zzj.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_zzj.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": [], "codemap": null},
  "pins": {"literals": ["2.41.0"], "untouched": [{"file": "acceptance/test_docs.py", "reason": "it checks links, headings and lengths of the guides; how-it-works only gains text"}, {"file": "bench/acceptance/test_acceptance_bench.py", "reason": "it reads the version from plugin.json, whatever it is"}, {"file": "bench/test_bench.py", "reason": "it writes its own plugin.json in a temp dir"}]},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [],
     "files": [".claude/bin/receipt.py", ".claude/bin/manifest_check.py", ".claude/bin/pins_scan.py", ".claude/bin/core.py", ".claude/bin/compat.py", ".claude/bin/command_log.py", ".claude/bin/stage.py", ".claude/bin/agentic.py", ".claude/commands/implement.md", "docs/how-it-works.md", ".claude/bin/upgrade_notes.py", ".claude-plugin/plugin.json", ".claude/flow-budget.json"],
     "acs": ["AC-001", "AC-002", "AC-003", "AC-004", "AC-005", "AC-006"], "mirror": [".claude/bin/command_log.py:90-106", ".claude/bin/compat.py:23-50"]}
  ]
}
```

## 9. Test strategy
`test_cycle_zzj.py` first. The sharing tests run in one process, with threads and events instead of sleeps: a lock on another open file of the same process conflicts like another process's. One test uses a real second process for the lock's release on death. Then every suite.

## 10. Decisions

| Decision | Discarded | Why |
|---|---|---|
| One release for both packages (decided without asking) | H alone, then G | At most one release a day, and 2.41.0 is out today: both reach the projects sooner in one. H comes first in the notes and in the work. |
| #329: the files each close saw | The union of the reports | Facts, not the agent's claim, and they are already in every saved result. |
| #329: say that QA's files are missing | Keeping QA's close in `stages` | Both engines would change for it; the JS file is at 1629 of 1630 lines. |
| #330: HEAD's text for the run's own files | Leaving those files out whole | An old test the run extended keeps its old numbers in the check; a committed one counts again for the next plan. |
| #250: measure only (user's choice) | Reusing passes for 24 h | The key is the content of the whole repository, `architecture.md` and docs included, so a hit needs no file changed between runs: few are expected, not measured. A pass from another day may be false when something git does not see changed; `failed_now` measures that. |
| `.last` is written even when the tree changed | Only the cache entry | Reviewer's finding: in a wave nothing would be stored, the waiters would run one after another, and a gate would let its package through on 124. |
| A shared failure counts as fresh | Sharing passes only | In the field run every shared run was red. The run was going when the caller asked. |
| Only agents wait | Gates too (the issue's field run had 2 of 12) | Reviewer's finding: a gate that waited for a run cut at 540 s would end in 124 and let a 600 s red suite through, which today it refuses. |
| A lock of the operating system | A file with a process id | The system releases it when the process dies; no stale lock to detect. |
| The warning reads the last run | A guess from the manifest | Only a run knows how long the suite takes. |

## 11. Risks and open questions
- A change in a file git ignores (a build output) made after a run started and before the caller asked is not seen by the shared result. A stored pass has the same limit today. A shared failure is new in that: the next request runs again.
- Two runs with different `{files}` are different commands and are not shared.
- An agent that waited spends that time from its own limit: after a run that died or was cut it may have too little left, and gets a 124.
- A caller that arrives as a run ends can take the lock before those that wait, which then wait for its run too.
- When `agentic.py` is killed, the command it ran can outlive it and write over the report of the waiter's run. Runs in parallel have that race today.
- A run started while another waits (`reset()`) leaves, on Linux, two lock files for one entry for a moment: two runs, no wrong result.
- A file edited and put back between the start of a run and the moment the caller asked can make the shared result differ from its own.
- #329: a relaunch with `start_wave` keeps only its own stages, so its receipt lists only what it changed. A file name with ", " in it is split. The close after the doc-updater fixes what the project's checks report is not in the record: its prompt keeps it to files it had already written.
- #329: the code map is not listed: it is generated, and no close sees it.
- #330: a commit in the middle of a run makes the run's own tests count again for the same plan. An old test the run moved has no text in HEAD at its new path, so its old numbers are not seen. An amended plan with another title is taken for a new one.
- #250: `failed_now` also counts a flaky test that failed this time.
- #330: with no git, a file the plan's runs wrote has no earlier text.
- `RERUN_COST_S` is a judgement, not a measure. The first run of a project gets no warning.
- How much sharing would have saved in the field run is not known: the issue does not say how many of the 12 overlapped.
- Rollback: install 2.41.0; `passed-before.json` is then ignored.

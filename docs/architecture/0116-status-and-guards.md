# Architecture: `status` shows the plan that is running, and a failure of an older test that names no file goes to the test-author when the run wrote acceptance tests (issues 356 and 359; agentic-flow 2.46.2, lot 2 of 2)
Type: fix · Size: small

Executed by hand by the maintainer, tests first: each test of `.claude/bin/test_cycle_zzz.py` that tells the new behaviour fails on release/2.46.2 at lot 1. Written with Opus 5.6, the model the user confirmed.

## 1. Goal
- **#356:** the ledger is one file that nothing empties. `agentic.py status` shows, beside the cycle that runs, the stages, agents and usage of every cycle before it, with a clock time and no date, and a person takes old lines for the current run. The same old entries answer `open-stage N --only`: a `done` of another plan's WP-02 passes for this plan's. The ledger must be the plan's.
- **#359:** an acceptance test of an earlier cycle checks a rule over every test file. The files this run wrote break it. Wave 0 runs only the run's own files, so it first fails at the full verification, in a line that names the old test and no file: no package, no zone, and the run stops with no owner. When the run wrote acceptance tests, the test-author must be asked once before a person is.

Reproduction: `python3 -m unittest discover -s .claude/bin -p test_cycle_zzz.py` on release/2.46.2 at lot 1, before the code: `test_ac_013_another_plan_starts_with_nothing` fails with the agents of the earlier plan in `status`, and `test_ac_015_the_files_of_the_run_are_asked_about` with an empty `at_suspects`.

## 2. Scope

### Included
- `core.ledger_read`, `ledger_update`, `ledger_stage` and `ledger_render`: the entries of the plan of now; `ledger_end`, `ledger_stopped` and `ledger_note`, for `stop`, `launch.py` and `release`: an agent of an earlier plan that still runs stays within reach.
- `verification.verify`: `at_suspects` for an acceptance failure nobody can be blamed for.
- One sentence in the repair prompt of old acceptance tests, in both engines.
- `docs/how-it-works.md`; the release (notes, version, known version pins, history).

### Excluded (non-goals)
- Running the whole acceptance command when wave 0 closes: it takes minutes in the projects that need `files_command`, and it is red by design then.
- Attributing by the content of the failing test: it says what it scans in too many ways.
- The same for a failure of `verify.tests`: only acceptance has files this run is known to have written.
- Entries of an earlier run of the same plan: a relaunch needs them (`--only`), and they are replaced as the run goes.

## 3. Stack
Python 3.9+ standard library and `unittest`; the workflow script in JavaScript, for one prompt.

## 4. Repository structure
```
.claude/bin/core.py                     WP-01  plan_title (moved here), the ledger's functions
.claude/bin/pins_scan.py                WP-01  plan_title comes from core
.claude/bin/launch.py                   WP-01  where an agent ends; the note of a freed claim
.claude/bin/agentic.py                  WP-01  cmd_release
.claude/bin/verification.py             WP-01  _print_verify
.claude/bin/scoping.py                  WP-01  run_tests_suspected (verification.py is at its size limit)
.claude/workflows/pipeline-spec.json    WP-01  at_repair
.claude/workflows/agentic-implement.js  WP-01  AT_REPAIR
docs/how-it-works.md                    WP-01  the ledger's entry; the repair of old acceptance tests
.claude/bin/upgrade_notes.py            WP-01  notes of 2.46.2 (issues 355, 358, 356, 359)
.claude-plugin/plugin.json              WP-01  2.46.2
.claude/flow-budget.json                WP-01  measured
.claude/bin/test_cycle_zzz.py           AT
.claude/bin/conformance.json            maintainer (outside the run)  one scenario
.claude/flow-history.json               maintainer (last commit)
docs/architecture/0116-status-and-guards.md   maintainer (archive copy), with its row in docs/architecture/README.md
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| The ledger is read and written | `.claude/bin/core.py:445-451`, `.claude/bin/core.py:493-500`, `.claude/bin/core.py:502-508` | one JSON object: an entry for each agent, and `_stages`; keys that begin with `_` are no agents | read |
| It is shown | `.claude/bin/core.py:543-586`, `.claude/bin/agentic.py:204-206` | stages, agents, then every line of `usage.jsonl`, which nothing empties | read |
| Who else reads it | `.claude/bin/stage.py:519-531`, `.claude/bin/stage.py:572-630`, `.claude/bin/launch.py:412-448`, `.claude/bin/core.py:588-602`, `.claude/bin/doctor.py:71-75` | the state `done` of a wave's other packages; the count of fixes; the running agents to stop | read |
| The hook writes it | `.claude/bin/guardrail.py:185-200` | a claim: `core` is loaded on that path, `pins_scan` is not (`.claude/bin/test_hook_path.py`) | read |
| Who reads the file itself | `.claude/bin/upgrade.py:87-101`, `.claude/bin/idle.py:30-36`, `.claude/bin/doctor.py:71-75` | an entry `running` refuses an install and is listed as quiet; `upgrade.py` and `idle.py` skip the keys that begin with `_`; `doctor.py` takes any object whose state is `running` | read |
| Who notes a freed claim | `.claude/bin/agentic.py:226-239`, `.claude/bin/launch.py:664-671` | `ledger_update(jid, note=…)`, with no state, before this lot | read |
| How an agent of the fallback ends | `.claude/bin/launch.py:250-271` | `stopped` in the ledger tells a stop from a missing report; then its final state is written | read |
| The plan's identity | `.claude/bin/core.py:436-441` (moved from `pins_scan.py` by this lot) | the first line of `architecture.md`: an amended plan keeps it, a new plan has its own; three features use it | read |
| The end of verify | `.claude/bin/verification.py:698-718`, `.claude/bin/verification.py:749-769` | the four suspects of the blocking phases, by the paths and criteria their lines name | read |
| The files this run wrote | `.claude/bin/stage.py:357-366` | the acceptance files of the run that still exist; [] for another plan | read |
| Who acts on it | `.claude/bin/pipeline_repair.py:484-508` | `at_suspects.files`, once per run, only when no package has a defect and QA's repair does not apply; `BLOCKER` stops as before; the close asks for green on the run's files and a full verify follows | read |
| What the test-author is told | `.claude/workflows/pipeline-spec.json:27`, `.claude/workflows/agentic-implement.js:1357` | the same text in both; it may change a test only where the plan changed what it reads | read |
| The lint side of the same suspects | `.claude/bin/pipeline_parts.py:382-388` | only lines that begin with "lint: " or "security: " | read |

## 5. Data model
- `.claude/state/ledger.json` gains `_plan`, the title of the plan its entries belong to, and `_usage`, how many lines `usage.jsonl` had when that plan's first entry was written. `_previous` holds the ledger of the plan before, without its running entries. An entry gains `earlier: true` when another plan launched it.
- No new key in verify's output: `at_suspects` has its usual `phases`, `files` and `lines`.

## 6. Contracts between modules
```python
# .claude/bin/core.py
def plan_title():  # moved from pins_scan, which imports it: the hook writes the ledger and does not load pins_scan

def ledger_read(any_plan=False):
    """The entries of the plan of now: none when `_plan` is another title. any_plan: whatever the file holds."""
def ledger_update(jid, **fields):
    """Writes an entry of this plan: one an earlier plan left under the same id is replaced whole."""
NOT_STARTED = 0  # no process has this pid
def ledger_note(jid, note):
    """Notes something on an entry the ledger holds, whichever plan's; with none, writes nothing."""
def ledger_end(jid, ended, **fields):
    """How the agent of the process `ended` did: None for a workflow's, which has none; NOT_STARTED when it could not
    start. An earlier plan's entry stays marked as its own, and one that another process holds is left alone.
    A start that failed takes any entry but a running one of an earlier plan."""
def ledger_stopped(jid, pid):
    """Whether `stop` ended that agent, whichever plan is in force now."""
```
- A write under another title, or to a ledger that is missing or empty, starts a new one: `_plan`, `_usage` (the lines `usage.jsonl` has then) and the entries whose state is `running`, each with `"earlier": true`. One under the same title keeps everything; a ledger with entries and no `_plan` (an earlier version's) keeps them and gets the title, with no `_usage`. With no `architecture.md`, or an empty first line, nothing is reset and `_plan` is not written.
- What is left of the other plan's entries is set aside in `_previous` (one plan, not a chain), and a write or a read under its title takes them up again: a branch switched and back, or a title changed and restored, loses no `done`.
- `ledger_read()` leaves out the entries marked `earlier`, so the lists of stages and agents of `status`, `--only` and the count of fixes never see them. "Quiet agents" of `status` comes from `idle.py`, and does name one that is running and quiet: somebody has to look at it. The readers of the file itself do: `upgrade.py` (it refuses to install over a live run), `doctor.running_ids` and `idle.py`, which do not change.
- `ledger_render` shows `ledger_read()` and the usage lines from `_usage` on; all of them when the file has fewer.
- `stop` reads `any_plan=True` and records `stopped` with `ledger_end`, so a second `stop` finds nothing and an install is not refused any more.
- `launch.py` asks `ledger_stopped` with its process's pid, and records how it ended with `ledger_end` and that pid: under another title the entry stays `earlier` and is no `done` of the new plan; when the new plan's agent holds the id by then, nothing is written. An agent that could not start (`NOT_STARTED`) writes its error unless an agent of an earlier plan, with a process or not, still runs under the id. With no entry under the id (the ledger was deleted meanwhile) the end is written as this plan's.
- `release` and a resumed run note the freed claim with `ledger_note`: an entry of the earlier plan stays its own, and no entry appears for a package with none.

```python
# .claude/bin/scoping.py, imported by verification
def run_tests_suspected(manifest, phases):
    """at_suspects of an acceptance failure nobody was blamed for: {"phases": ["acceptance"], "files": the acceptance
    files this run wrote, "lines": the failing lines, "acceptance: " before each, and UNNAMED}. {} when acceptance does
    not block, was cut by time, gives no failing line (one that could not run gives none), or the run wrote no file."""
UNNAMED = ("acceptance: these lines name no file of a package or of a test zone; the files listed are the ones this run "
           "wrote, one of which may break what the failing test checks")
```
`_print_verify` asks for it only when `suspects`, `zone_suspects`, `qa_suspects` and `at_suspects` are all empty and the verify is not scoped.

**The prompt**, both engines, after "report BLOCKER with the behaviour it shows.": " When a line says that the files are the ones this run wrote, find the one that breaks what the failing test checks and fix that file, not the failing test; with none, report BLOCKER."

## 7. Conventions
The repository's own. `core.py` stays loadable by the hook: `plan_title` reads one file. No model, no network.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-013 · `status` shows the plan of now
  - Scenario: a run of a plan leaves stages, agents and usage; `architecture.md` gets another title.
  - Action: `agentic.py status`, then `open-stage 1` and `status`.
  - Expected: "(none)" for stages and agents, and no usage; then only the new stage. The old plan's text amended under the same title keeps everything.
  - Expected too: with `usage.jsonl` shorter than `_usage`, all its lines; after `ledger.json` is deleted, only the usage from the next write on.
  - Expected too: back under the first title, its stages, agents, `done` states and usage.
  - Must not: lose the entries of a relaunch of the same plan; lose those of a ledger with no `_plan`; change the file by reading it; fail with no `architecture.md`.
  - Check: `.claude/bin/test_cycle_zzz.py`
  - WP: WP-01

- AC-014 · Another plan's `done` is no answer
  - Scenario: WP-01 `done` in the ledger of another plan.
  - Action: `open-stage 1 --only WP-02`; `agentic.py stop` with an agent of the other plan running.
  - Expected: the first is refused, naming WP-01; the second stops it, before and after the new plan's first write, and the ledger says `stopped`; another `stop` finds nothing running.
  - Must not: refuse with WP-01 `done` under this plan; take how the earlier plan's agent ended for this plan's WP-01; the same when the new plan already launched its WP-01, whose entry and pid stay; hide a live earlier agent behind one that could not start; hide this plan's own close of WP-01 because an earlier one was left running.
  - Check: `.claude/bin/test_cycle_zzz.py`
  - WP: WP-01

- AC-015 · A guard over every test file is asked of the test-author
  - Scenario: the run recorded `acceptance/test_new.py`; the whole acceptance command fails with `FAILED test_guard - 1 file breaks the rule`.
  - Action: `agentic.py verify`; a run in both engines with that answer.
  - Expected: `at_suspects` as in section 6; the test-author's repair runs once, then the verification; `BLOCKER` stops with no owner, as before.
  - Must not: name the run's files when any suspect exists, in a scoped verify, after a timeout or a command that could not run, with no failing line, or with no file of this run; ask twice in a run.
  - Check: `.claude/bin/test_cycle_zzz.py`, and the comparison of the two engines.
  - WP: WP-01

- AC-016 · Release
  - Action: read the repository's files; `agentic.py version-check`.
  - Expected: `version-check` and the suite's budget test pass; `NOTES["2.46.2"]` has a `fix:` note for each of `#355`, `#358`, `#356` and `#359`; `plugin.json` says 2.46.2; the guide's entry "**Ledger:**" says whose entries it holds, and the text on `at_suspects` names this case.
  - Must not: raise the prompt budget (`pipeline-spec.json` is not in it).
  - Check: `.claude/bin/test_cycle_zzz.py`, marked `FLOW_REPO_ONLY`; `agentic.py version-check` for the version; the suite's budget test.
  - WP: WP-01

### Work packages

#### WP-01 · The plan's ledger and the unnamed failure
- Wave: 1. Files: section 4. ACs: AC-013 to AC-016.
- Patterns to mirror: `.claude/bin/core.py:493-500`, `.claude/bin/verification.py:772-790`, `.claude/bin/core.py:436-441`.
- Gotchas:
  - `locked_json` returns the previous data and saves what `fn` returns: a read must return None from it, and must not create the file;
  - `ledger_render` calls `ledger_read` after each write: it must see the new title;
  - `verification` imports `stage` inside functions: `stage` imports it;
  - the JS file has no line left: the prompt's sentence goes in an existing line's place;
  - `upgrade_notes.py` may not pass 700 lines.
- Validation: `python3 -m unittest discover -s .claude/bin -p "test_*.py"`, `-s acceptance`, `-s qa`, `-s bench`, `-s bench/acceptance`, `node .claude/bin/test_workflow.mjs`, `python3 .claude/bin/agentic.py quality`, `python3 .claude/shared/shared_texts.py --check`.

```json wp-manifest
{
  "maintainer": true,
  "flow_version": "2.46.1",
  "stack": ["python", "typescript"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(node .claude/bin/test_workflow.mjs:*)"],
  "acceptance": {"files": [".claude/bin/test_cycle_zzz.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_zzz.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": [], "codemap": null},
  "pins": {"literals": [], "untouched": [
    {"file": "acceptance/test_docs.py", "reason": "it only checks that the README links to how-it-works.md"},
    {"file": "bench/acceptance/test_acceptance_bench.py", "reason": "it reads the version from plugin.json, whatever it is"},
    {"file": "bench/test_bench.py", "reason": "it reads the version from plugin.json, whatever it is"}]},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [],
     "files": [".claude/bin/core.py", ".claude/bin/pins_scan.py", ".claude/bin/launch.py", ".claude/bin/agentic.py", ".claude/bin/verification.py", ".claude/bin/scoping.py",
               ".claude/workflows/pipeline-spec.json",
               ".claude/workflows/agentic-implement.js", "docs/how-it-works.md", ".claude/bin/upgrade_notes.py",
               ".claude-plugin/plugin.json", ".claude/flow-budget.json"],
     "acs": ["AC-013", "AC-014", "AC-015", "AC-016"],
     "mirror": [".claude/bin/core.py:493-500", ".claude/bin/verification.py:772-790", ".claude/bin/core.py:436-441"]}
  ]
}
```

## 9. Test strategy
The acceptance file first, red. A temporary repository (`test_agentic.Repo`) with real commands for the ledger and verify; a conformance scenario for the repair in both engines. Then every suite as CI runs it, those the manifest's `verify` leaves out included.

## 10. Decisions
| Decision | Discarded | Why |
|---|---|---|
| The ledger belongs to the plan's title | To the run's id | A relaunch from a later wave has a new id and needs what the run before it closed. Designs 0098, 0105 and 0113 use the title for the same reason. |
| A read under another title gives nothing | Emptying the file when a run starts | `status` is asked between the approval of a plan and its run, and `run-wave` starts no run. |
| The files this run wrote, as a guess that says so | A person at once, as today; running the guards at wave 0 | One call, once per run, whose answer may be "not mine". The field's case was exactly this one. Every other failure with no name costs that call too. |
| A running agent of the earlier plan is kept, marked, and `status` does not show it | Dropping it; refusing to open a stage | Dropped, `stop` and the install guard lose a live process. A run that was interrupted leaves `running` entries nobody ends: refusing would block the next plan on them. |
| The test-author is not told to run the whole acceptance command | `acceptance --all` in the prompt | The hook refuses it to a test-author (`guardrail.py`, design 0044); the full verification that follows runs the test that failed. |
| Only acceptance | The test phase too | The flow knows which acceptance files the run wrote; of the others it knows the packages, which are blamed by name already. |

## 11. Risks and open questions
- An acceptance failure caused by production code whose line names nothing now asks the test-author first. It is told to fix only a file of the run that breaks what the failing test checks, and otherwise to answer `BLOCKER`; it could still bend a good test. The close asks for green on the run's files and the full verification follows, but no judge compares the test with its criterion afterwards.
- When the new plan launches a package (or counts a `--fix` of it, just before) whose id an earlier plan's agent still holds, that agent leaves the ledger, as it does today between two runs of one plan.
- `status` lists a live agent of an earlier plan only while it is quiet; `doctor`, `stop` and the install guard always do.
- A plan that comes back shows the usage of the plan in between, since `_usage` is a count of lines; and an id held by an agent that still runs hides what the returned plan had under it. Only one plan is set aside.
- Two plans with the same first line share the ledger, as they share the other records.
- The ledger marks a package closed as `blocked fix` (design 0115) as done, like a handed over one: the run's result says it, not `status`.
- Rollback: revert the commit.

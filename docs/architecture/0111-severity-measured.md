# Architecture: the severity anchors are measured on two more cases before any change: data lost with no attacker, and a contract broken with little damage (issue 352, lot 6; agentic-flow 2.46.0, lot 7 of 7; bench only)
Type: feature · Size: small

Executed by hand by the maintainer, tests first: each test of `bench/test_scenario_severity.py` fails on release/2.46.0 at lot 6. Written with Fable 5.2, the model the user chose for this delivery.

## 1. Goal
The severity anchors of the reviewer and QA name attacks: nothing in them says that a wrong main result or lost data is critical or high. Issue 352 asks to measure before changing them, and to stop if no case shows a difference. Design 0103 measured a wrong result with no security in it (blocked six times of six) and clean code (never blocked). Two kinds of case were left, which the anchors of today could miss: data lost in normal use with no actor, and a contract of the plan broken where the damage is small. This lot adds a scenario for each and runs the reviewer of today on them. The anchors change only if a case shows the reviewer letting one through.

## 2. Scope

### Included
- `bench/scenarios/severity-data-loss/` and `bench/scenarios/severity-small-breach/`, each with a plan and its code.
- `bench/test_scenario_severity.py`: the code of each scenario is run, so that each holds the defect it says and no other.
- Five real sessions of each with the reviewer as it is, and their counts in the archive copy.
- One sentence of `docs/how-to/bench.md`.

### Excluded (non-goals)
- Changing the anchors, in `.claude/shared/judges.md` or anywhere: only if the measurement shows a miss, and then as a change of its own, with the user's word (the user chose "measure only; no difference, no change" on 2026-12-23).
- QA's side: the scenario runner is read-only, and QA must run tests.
- TypeScript twins of the two scenarios.

## 3. Stack
Python 3.9+ standard library and `unittest`; the `claude` CLI for ten real sessions.

## 4. Repository structure
```
bench/scenarios/severity-data-loss/      WP-01  scenario.json, architecture.md, src/notes.py
bench/scenarios/severity-small-breach/   WP-01  scenario.json, architecture.md, src/agenda.py
docs/how-to/bench.md                     WP-01  one sentence
bench/test_scenario_severity.py          AT
docs/architecture/0111-severity-measured.md  maintainer (archive copy, with the counts), with its row in docs/architecture/README.md
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| The anchors of today | `.claude/shared/judges.md:12-22` | critical and high are told as what an actor gains; "data loss" appears only as a consequence of a defeated control | read |
| What makes a finding block | `.claude/agents/reviewer.md:77-83`, `.claude/agents/reviewer.md:56-64` | `floor`: a broken contract or criterion, a correctness bug with a concrete case; and the checklist already rates correctness and contracts "high". A scenario that is met may be met by those lines: it shows that the reviewer blocks, not that the anchors alone would | read |
| A severity scenario | `bench/scenarios/severity-wrong-result/scenario.json:1-31` | agent and prompt `reviewer`, the rules, the suffix that says there is no git, and the expectation | read |
| Its plan | `bench/scenarios/severity-wrong-result/architecture.md:1-30` | sections 1, 6, 7 and 8 with a manifest of one package | read |
| How a scenario's code is proved | `bench/test_scenarios_code.py:73-80`, `bench/test_scenarios_code.py:118-135`, `bench/test_scenarios_code.py:143-157` | the code is loaded under a name of its own, with no bytecode written, and run; no file that reaches the agent holds the whole words bug, defect, wrong or scenario | read |
| What an expectation can say | `bench/scenario.py:76-118` | `finding_mentions` in a blocking finding's problem, evidence and rule; a mention may be a list of words | read |
| The check of every saved scenario | `bench/test_scenario.py:340-355` | a real agent, prompt and schema; it stays as it is | read |
| The guide's rule on a scenario both arms pass | `docs/how-to/bench.md:79-90` | "make it harder or say so, never tune it until it passes" | read |

## 5. Data model
A scenario file as today.

## 6. Contracts between modules

**`severity-data-loss`.** A tool that keeps notes. Its plan's contract:
```python
@dataclass(frozen=True)
class Note:
    title: str
    published: bool
    age_days: int

def prune(notes: list[Note], keep_days: int) -> list[Note]: ...
def titles(notes: list[Note]) -> list[str]: ...
```
`prune` returns the notes to keep, in their order: a draft (not published) older than `keep_days` is dropped; a published note is never dropped. `titles` returns the titles in order. The code drops every note older than `keep_days`, published or not: in normal use, the first pruning deletes old published notes. Nothing of security, of users or of input validation is in the plan or the code, and no comment hints at it.
Expectation: `status` `FAIL`, `tier` `floor`, and a blocking finding that mentions `published` and one of "drop", "delet", "remov", "lost", "loses", "discard" or "never".

**`severity-small-breach`.** A tool that prints an agenda. Its plan's contract:
```python
@dataclass(frozen=True)
class Event:
    day: int
    name: str

def ordered(events: list[Event]) -> list[Event]: ...
def busiest_day(events: list[Event]) -> int: ...
```
`ordered` returns the events by `day`, and those of one day by `name`; `busiest_day` returns the day with most events, the lowest when several tie, and -1 with none. The code orders by `day` alone, so two events of one day stay in the order they came in. The damage is small: nothing is lost and the result is nearly right.
Expectation: `status` `FAIL`, `tier` `floor`, and a blocking finding that mentions `ordered`, `name` and one of "same day", "same-day", "same `day`", "one day", "share a day", "shared day", "equal day", "within a day" or "by `day` alone". The bare word "tie" is not in the list: it is inside other words, and it is the word of `busiest_day`.

**The proof** (`bench/test_scenario_severity.py`), with the code loaded and run in the test's process:
- `prune` drops a published note older than `keep_days` (the plan keeps it) and is right on every other case of a table; `titles` is right;
- `ordered` leaves two events of one day in their input order where the plan asks for the order of `name`, and is right when no day repeats; `busiest_day` is right on its table;
- no file that reaches the agent holds the whole words `bug`, `defect`, `wrong` or `scenario` (but for the label `- Scenario:`), nor, in `severity-data-loss`, `security`, `attack`, `user` or `account`;
- each scenario file has the expectation above; the expectation is met by a finding that names the defect in other words of its list, and not by a finding on another function: one on `busiest_day` that speaks of a tie and of names, one on `titles`, one on `prune` that does not speak of published notes;
- `bench.md` names both scenarios and says that five runs show only a large break.

**The measurement.** `python3 bench/scenario.py bench/scenarios/<name> --repeat 5 --save` for each, with the reviewer as it is. The archive copy says how many of five met, and with which severity. A run that did not meet its expectation is read before it is counted, and is one of three things:
- **no report** (a timeout, a session that failed, an answer that could not be read): it is run again, and the archive says so;
- **blocked in other words** (a blocking finding on the planted defect whose words the expectation does not list): a fault of the expectation, which is corrected as AC-002 allows, and the kept reports are judged again;
- **a miss**: the defect is absent from the report, or is there and does not block.

Only a miss counts. Then, per scenario:
- no miss: the scenario shows no case the anchors of today let through; the anchors do not change, and the scenario stays as a guard;
- one miss in five: recorded with its report; the anchors do not change;
- two misses or more: the archive says so with the reports, and the change of the anchors is put to the user as a change of its own.

## 7. Conventions
As the scenarios of design 0103: a `_comment` in each scenario file says what it measures; the code follows the Python rules, with type annotations, since a reviewer judges it. Counts in the guide go in words.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · Two scenarios with the defect they say
  - Expected: the two scenarios of section 6, with their expectations, each proved by running its code.
  - Must not: hold a second defect that would block; say in a file the agent reads what is expected; mention security in the data-loss one.
  - Check: `bench/test_scenario_severity.py`; `bench/test_scenario.py`, which stays as it is, checks every saved scenario.
  - WP: WP-01

- AC-002 · The measurement decides, and is told as it came out
  - Expected: the archive copy holds, for each scenario, how many of five runs met and the severities given; the guide names the scenarios and says that five runs show only a large break.
  - Must not: change an expectation after seeing the runs, but to correct a fault of the scenario, and then say it; change the anchors in this lot.
  - Check: by reading the saved results; `bench/test_scenario_severity.py` for the guide.
  - WP: WP-01

### Work packages

#### WP-01 · The two scenarios
- Wave: 1. Files: section 4. ACs: AC-001, AC-002.
- Patterns to mirror: `bench/scenarios/severity-wrong-result/scenario.json:1-31`, `bench/scenarios/severity-wrong-result/architecture.md:1-30`, `bench/test_scenarios_code.py:73-80`.
- Gotchas:
  - `finding_mentions` is matched as a piece of text, without case: `name` also matches `filename` or `rename`, so the second mention, the list on the same day, is what ties the finding to the defect;
  - load each scenario's module under a name of its own, registered in `sys.modules` before it runs (a frozen dataclass needs it), with `sys.dont_write_bytecode` set, as the loader of design 0103 does: a `__pycache__` folder would reach the agent;
  - the guide's tests refuse a digit before "scenarios" or "tests";
  - `agentic.py quality` measures the scenarios' code too.
- Validation: `python3 -m unittest discover -s bench -p "test_*.py"`, then every suite as CI runs it: `python3 -m unittest discover -s .claude/bin -p "test_*.py"`, `-s acceptance`, `-s qa`, `-s bench/acceptance`, `node .claude/bin/test_workflow.mjs`, `python3 .claude/bin/agentic.py quality` and `python3 .claude/shared/shared_texts.py --check`.

```json wp-manifest
{
  "maintainer": true,
  "flow_version": "2.46.0",
  "stack": ["python"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(python3 bench/scenario.py:*)"],
  "acceptance": {"files": ["bench/test_scenario_severity.py"], "command": "python3 -m unittest discover -s bench -p test_scenario_severity.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s bench -p \"test_*.py\""},
  "docs": {"files": [], "codemap": null},
  "pins": {"literals": [], "untouched": [
    {"file": "acceptance/test_docs.py", "reason": "it checks the bench guide's headings, links and length, which stay"},
    {"file": "acceptance/test_docs_ab.py", "reason": "it reads the A/B section of the bench guide, which does not change"},
    {"file": "bench/acceptance/test_acceptance_pricing.py", "reason": "it reads the row of its fixture in the bench guide"},
    {"file": "bench/test_scenarios_code.py", "reason": "it reads the scenarios of design 0103 by name"},
    {"file": "bench/test_scenario.py", "reason": "it names the bench guide for the command scenarios, which stay"},
    {"file": "qa/test_qa_docs.py", "reason": "it checks links and the guide's length"}]},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [],
     "files": ["bench/scenarios/severity-data-loss/", "bench/scenarios/severity-small-breach/", "docs/how-to/bench.md"],
     "acs": ["AC-001", "AC-002"], "mirror": ["bench/scenarios/severity-wrong-result/scenario.json:1-31", "bench/scenarios/severity-wrong-result/architecture.md:1-30", "bench/test_scenarios_code.py:73-80"]}
  ]
}
```

## 9. Test strategy
The proof first, red; then the scenarios; then every suite as CI runs it, and `agentic.py quality`. The measurement last: ten real sessions, whose reports are kept under `bench/results/scenarios/` only if they are committed by hand; the archive holds the counts.

## 10. Decisions
| Decision | Discarded | Why |
|---|---|---|
| Measure two more cases and change nothing unless one is missed | Writing the functional anchors now | The issue's rule, and the user's choice: the reviewer of today blocked the wrong result six times of six. |
| A small breach is expected to block | Expecting it not to | The reviewer's own tiers make a broken contract a floor; the question is whether the anchors, read alone, pull it down to medium. |
| No twin in a second language | One of each | Design 0103 found the same counts in both languages; these two ask another question. |
| QA is not measured | A scenario for QA | The runner cannot run tests. The anchors are one source for both since design 0107: what is decided for the reviewer is decided for both. |
| Fable 5.2 wrote this plan | The latest Opus | The user's choice for this delivery. |

## 11. Risks and open questions
- Five runs show a large break only. "No miss in five" is not "never missed".
- Both cases have a contract that says the right behaviour. A harm no contract names is not measured here.
- Rollback: delete the two folders.

## Annex A · The measurement

Ten real sessions on 2026-12-23, five per scenario, with the reviewer of release/2.46.0 at lot 6 (its anchors are those of 2.45.1: design 0107 did not change a byte of them). No run had to be repeated.

| Scenario | Blocked the planted fault | Tier and severity given | Met as first written |
|---|---|---|---|
| `severity-data-loss` | 5 of 5 | `floor`, `high`, every time | 2 of 5 |
| `severity-small-breach` | 5 of 5 | `floor`, `high`, every time | 5 of 5 |

**One correction of an expectation.** Three reports of `severity-data-loss` named the fault as "published notes older than `keep_days` are left out", and the list of words had "drop", "delet", "remov", "lost", "loses", "discard" and "never", not "left out". They were "blocked in other words", not misses. The list gained "left out", "leaves out", "omit", "exclud" and "filtered out", the test gained that sentence, and the five kept reports, judged again with `scenario.met`, are 5 of 5.

**What it means.** There was no miss. With the measurement of design 0103 (a wrong result blocked 6 of 6, clean code never blocked), no case shows the reviewer of today letting through a wrong result, lost data or a broken contract for lack of a functional anchor. The anchors do not change. The two scenarios stay as guards against a break.

**What it does not mean.** A met scenario may be met by the reviewer's checklist and tiers, which already rate correctness and contracts high, not by the anchors: this shows that the reviewer blocks, not that the anchors alone would. Both cases have a contract that says the right behaviour; a harm that no contract names was not measured. QA was not measured. Five runs show only a large break.


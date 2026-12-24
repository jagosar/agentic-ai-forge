# Architecture: a red answer reaches the workflow whole, and a lost one is asked for shorter (issue 373; agentic-flow 2.46.7)
Type: fix · Size: small

Executed by hand by the maintainer, tests first: each test of `.claude/bin/test_cycle_zzze.py` that tells the new behaviour fails on main fb91fb0. Written with Opus 5.6, the model the user confirmed.

## 1. Goal
A red verification ended a run as `gatekeeper-lost`, an environment stop that does not say what was red, although `runs/verify.json` had it whole.

The cause: Claude Code shows a command that **fails** cut to about 10000 characters, without its middle. `seq` and `seq-result` end with the exit code of the step that failed, and print up to 24000 characters in one JSON line. So a long red answer loses the middle of its JSON, a green one of the same length does not, and the recovery repeats the same text with the same exit code.

`seq` must end with 0 when it printed its answer, which already says how each step ended. The commands with a long JSON must travel through it alone too, since today they have no recovery. And the recovery must ask for less than what was lost.

Reproduction: in this session's Bash, a Python line that prints 15000 characters and ends with 3 comes back as the first and the last 5000 or so with `... [5021 characters truncated] ...` between them. In the repository, `agentic.py seq --tag 1 verify` of a red verification ends with 3.

## 2. Scope

### Included
- `seq` and `seq-result`: exit 0 with an answer.
- The workflow: `verify`, `baseline`, `after-wave` and `at-lint` alone go through `seq` with a tag.
- The recovery: a shorter answer, then a minimal one.
- The stop, when all is lost: where the whole answer is.

### Excluded (non-goals)
- The fallback engine: it runs the steps in its own process, and nothing cuts them.
- `verify` typed by a person or a CI: it still ends with 3 when it is red.
- The other lone commands (`open-stage`, `close-stage`, `callers`, `docs-check`...): their answers are short or are read by their first and last lines.
- What the gatekeeper's model does with a whole answer: it may still copy it badly, which is what the recovery is for.

## 3. Stack
Python 3.9+ standard library and `unittest`; the workflow script in JavaScript.

## 4. Repository structure
```
.claude/bin/seq_short.py                WP-01  new: the shorter forms of a saved answer
.claude/bin/launch.py                   WP-01  seq and seq_result
.claude/bin/installer.py                WP-01  INSTALL_BIN
.claude/bin/agentic.py                  WP-01  the help of seq and seq-result
.claude/workflows/agentic-implement.js  WP-01  which commands are tagged; the recovery
docs/how-it-works.md                    WP-01  the gatekeeper's answers
.claude/bin/upgrade_notes.py, upgrade_notes_old.py   WP-01  notes of 2.46.7; the oldest left moves
.claude-plugin/plugin.json              WP-01  2.46.7
.claude/flow-budget.json                WP-01  measured
.claude/bin/test_cycle_zzze.py          AT
.claude/bin/test_agentic.py, test_cycle_zc.py, test_workflow.mjs, test_cycle_zzp.py, test_releases.py   maintainer (outside the run)  the exit code, the tagged commands, the number of recovery calls, the list of old notes
.claude/flow-history.json               maintainer (last commit)
docs/architecture/0121-red-answers.md   maintainer (archive copy), with its row in docs/architecture/README.md
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| `seq` prints and ends | `.claude/bin/launch.py:524-546`, `.claude/bin/launch.py:548-549`, `.claude/bin/launch.py:549-568` | the payload has `ok` and each step's `exit_code`; the whole of it is in `runs/seq.json`; 3 when the saved answer is of another call | read |
| A long line | `.claude/bin/launch.py:512-522`, `.claude/bin/verification.py:613-625` | 24000 characters for the line, 12000 for a verification's JSON | read |
| What may be shortened | `.claude/bin/verification.py:601-610` | `failing_lines` keep their number: QA's triage clears a phase with fewer than 10, all known | read |
| Who else reads the lines, on main fb91fb0 | `.claude/workflows/agentic-implement.js:640-660`, `.claude/workflows/agentic-implement.js:1360-1375` | a package's evidence by phase; the side repairs by phase and file | read |
| Which lists the triage reads | `.claude/workflows/agentic-implement.js:384-387` | `new_failures`, else `failing_lines` | read |
| The workflow's call | `.claude/workflows/agentic-implement.js:112-138` | a tag only with several commands; any exit of 0, 1 or 3 with no JSON asks for the saved answer, once | read |
| The simulated gatekeeper | `.claude/bin/test_workflow.mjs:56-88` | keeps each tagged answer; `garbleRecovery` loses the recovery too | read |
| Tests that pin what changes | `.claude/bin/test_workflow.mjs:261-268`, `.claude/bin/test_workflow.mjs:388-397`, `.claude/bin/test_workflow.mjs:433-466`, `.claude/bin/test_agentic.py:584-598`, `.claude/bin/test_cycle_zc.py:112-129` | the lone commands, 4 calls for a garbled prepare, `seq`'s exit | read |

## 5. Data model
None.

## 6. Contracts between modules
```python
# .claude/bin/seq_short.py
SHORT, BRIEF = 9000, 2500   # characters each long JSON aims at
def shorter(payload, limit):
    """A copy of seq's {"ok", "steps"} whose long answers aim at `limit`. Pure."""
```

**Exit codes.** `seq` ends with 0 when it printed its line, whatever its steps did, and with 1 for a wrong use, as today. `seq-result --tag N` ends with 0 when it prints the saved answer, and 3 when there is none for that call.

**`seq-result --tag N [--brief]`** prints `shorter(saved, SHORT)`, or with `--brief` `shorter(saved, BRIEF)`, through `bounded_seq`. In each step whose last JSON line is
- one with `phases`, also when it fits, since the whole one was lost: a phase that is not red keeps only its name and state (with its time limit), and a red one its `new_failures`, else its `failing_lines`, else the last 3 lines of its `tail`. The short form keeps every failure of a phase, whole (300 characters at most, as `verify` writes them), so the triage decides as with the whole answer. The brief one keeps 5, then 3, then 1, and a last entry `... and N more: see <full>`: it is no known failure, so the triage never clears a phase by a cut list. The `lines` of a package, and those of `qa_suspects` and `at_suspects`, keep the first ones of each phase and one for each file, whatever slash it is written with, apart for a missing symbol, which the side repairs leave out, with an entry `<phase>: ... and N more: see <full>`: the engines choose them by phase and by file. `noted` and the findings of `security.item` are cut as the failures;
- one with `callers`, or with `findings` at its top (`at-lint`): the first rows that fit, 3 at least, with `truncated` true when any goes, and `changed` and `symbols` empty. The workflow reads no `truncated` of `at-lint`: a last finding says how many are missing.

The text before that line goes. Any other step stays as it is: a plan, or the lines of a close, are read whole. `ok`, `cmd`, `exit_code`, `blocking`, and the packages, phases and files of `suspects` never change: with many of them the JSON is longer than the limit, which is an aim.

**The workflow.** `seq` tags a call with several commands, or with one of `verify`, `baseline`, `after-wave` and `at-lint`. An answer that cannot be read is asked for with `seq-result --tag N`, and then with `--brief`. When neither can be read, the stop's cause is (new) `the reply had exit <n> and <n> characters but no JSON line the workflow could read; the saved one could not be read either: it is whole in .claude/state/runs/seq.json`. When `seq-result` ended with 3 there is none of that call, and the cause ends as today: `the saved result was not this call's` (`.claude/workflows/agentic-implement.js:127-128` on main).

## 7. Conventions
The repository's own.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-013 · seq says how its steps ended in its answer, not in its exit
  - Action: `agentic.py seq --tag 1 verify` with a red verification; `seq-result --tag 1`, with and without `--brief`, and `--tag 2`; `seq` with a wrong command.
  - Expected: 0 for the first three, with `ok` false and the step's `exit_code` 3; 3 for the tag that is not there; 1 for the wrong use.
  - Must not: change the exit of `verify` alone.
  - Check: `.claude/bin/test_cycle_zzze.py`
  - WP: WP-01

- AC-014 · A shorter answer keeps what decides
  - Scenario: a red verification of two packages with 10 failing lines of 300 characters in each of three phases, 80 callers, and 40 lint findings of the acceptance files.
  - Action: `shorter` with both limits.
  - Expected: the brief JSON fits its limit, and the short one is less than half of the whole: keeping every failure comes before its limit; `ok`, `blocking`, `exit_code` and the suspects' phases and files are those of the whole; a cut list ends with the entry that says how many are missing and where.
  - Must not: drop a failure in the short form, or a phase or a file from the lines of an owner; change the payload it gets; shorten a plan or a close; let `qa_triage` clear a phase that it does not clear with the whole answer.
  - Check: `.claude/bin/test_cycle_zzze.py`
  - WP: WP-01

- AC-015 · A red verification that is cut is still red
  - Action: the workflow with a gatekeeper that spoils the answer of the first `verify`, of it and its first recovery, and of all three.
  - Expected: the first two go to a fix cycle; the third stops at `verification` with the text of section 6. `garbleFirst` spoils one answer and `garbleRecovery: 1` the first recovery (new in the simulator). The two recovery calls are `seq-result --tag N` and `seq-result --tag N --brief`.
  - Must not: ask for the recovery when the call timed out; tag a lone `open-stage`; differ from the fallback engine in any scenario.
  - Check: `node .claude/bin/test_workflow.mjs`, named by `.claude/bin/test_cycle_zzze.py`; the comparison of the two engines.
  - WP: WP-01

- AC-016 · Release
  - Action: read the repository's files; `agentic.py version-check`.
  - Expected: `NOTES["2.46.7"]` has a `fix:` note for `#373` and no `feat:`; the guide says it; `seq_short` is in `INSTALL_BIN`; every older note is still there.
  - Must not: leave `plugin.json` at another version.
  - Check: `.claude/bin/test_cycle_zzze.py`, marked `FLOW_REPO_ONLY`; `version-check`.
  - WP: WP-01

### Work packages

#### WP-01 · Red answers
- Wave: 1. Files: section 4. ACs: AC-013 to AC-016.
- Patterns to mirror: `.claude/bin/verification.py:613-625`, `.claude/bin/launch.py:512-522`.
- Gotchas:
  - `launch.py` is at 800 lines, the JS at 1629 of 1630;
  - `at_suspects` and `qa_suspects` have `lines` too, and `security.item` has `findings`;
  - a scoped verification is told by its step's `cmd`, which never changes.
- Validation: `python3 -m unittest discover -s .claude/bin -p "test_*.py"`, `-s acceptance`, `-s qa`, `-s bench`, `-s bench/acceptance` (these two by hand and in CI), `node .claude/bin/test_workflow.mjs`, `python3 .claude/bin/agentic.py quality`, `python3 .claude/shared/shared_texts.py --check`.

```json wp-manifest
{
  "maintainer": true,
  "flow_version": "2.46.6",
  "stack": ["python", "typescript"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(node .claude/bin/test_workflow.mjs:*)"],
  "acceptance": {"files": [".claude/bin/test_cycle_zzze.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_zzze.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": [], "codemap": null},
  "pins": {"literals": [], "untouched": [
    {"file": "acceptance/test_docs.py", "reason": "it only checks that the README links to how-it-works.md"},
    {"file": "bench/acceptance/test_acceptance_bench.py", "reason": "it reads the version from plugin.json, whatever it is"},
    {"file": "bench/test_bench.py", "reason": "it reads the version from plugin.json, whatever it is"}]},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [],
     "files": [".claude/bin/seq_short.py", ".claude/bin/launch.py", ".claude/bin/installer.py",
               ".claude/bin/agentic.py", ".claude/workflows/agentic-implement.js", "docs/how-it-works.md",
               ".claude/bin/upgrade_notes.py", ".claude/bin/upgrade_notes_old.py", ".claude-plugin/plugin.json",
               ".claude/flow-budget.json"],
     "acs": ["AC-013", "AC-014", "AC-015", "AC-016"],
     "mirror": [".claude/bin/verification.py:613-625", ".claude/bin/launch.py:512-522"]}
  ]
}
```

## 9. Test strategy
The acceptance file first, red: `seq` in a temporary repository (`test_agentic.Repo`), `shorter` with built payloads, and the workflow's simulated gatekeeper. Then every suite as CI runs it.

## 10. Decisions
| Decision | Discarded | Why |
|---|---|---|
| `seq` ends with 0 when it answers | Keeping the exit and cutting every red answer to 9000 characters | The user's choice: the packages that fix would get fewer lines. The answer says how each step ended. |
| The recovery is shorter each time | The same text again | A model copies a short line better, and the first one was lost for its length. |
| A cut list says that it is cut | Cutting it in silence | QA's triage would take a short list whose lines are all known for a cleared phase. |
| Only the commands with a long JSON are tagged when alone | Every command | The others are short, and a tag would add a recovery call to each lost `open-stage`, which is repeated anyway. |
| Hypotheses tried | | (1) The answer is cut by its length alone: no, green ones of the same length arrive. (2) A command that fails is cut earlier: yes, at 10000. (3) The recovery fails for another reason: no, it prints the same with the same exit. |

## 11. Risks and open questions
- The limit for a command that ends well was not measured here: 24000 characters come from design 0058, and longer lines were seen lost there.
- The field's reply had 2233 characters: the gatekeeper's model also shortened what it saw. It can still do it with a whole answer.
- With the brief answer the triage may not clear a phase, or not find the package of a QA defect, that it would with the whole one: a fix cycle more, never a red taken for green.
- Not tried in a real run.
- Rollback: revert the commit.

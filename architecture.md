# Architecture: a file of known problems in every release, which the flow compares with a stop to say "a cause of this was fixed in X", and the feedback offer at the end of a fallback run started by a person (issue 352, lot 5's remainder; agentic-flow 2.46.0, lot 2 of 7)
Type: feature · Size: standard

Executed by hand by the maintainer, tests first: each test of `test_cycle_zzq.py` fails on release/2.46.0 at lot 1, except those that guard what already works. Written with Fable 5.2, the model the user chose for this delivery.

## 1. Goal
The feedback report gives every stop a `kind`: its stage, its code and its failing phases, the same words in every version. Nothing tells the person who hits a stop that its cause is already known, or already fixed. From now on every release carries a file of known problems, each with the kind it shows as, its issue, its status and the version that fixed it; the flow compares it with a report wherever a report is shown, read or left behind by an upgrade. Also, a fallback run that a person starts in a terminal ends with the same offer `/implement` makes; a run with nobody in front of it still leaves the local report only.

## 2. Scope

### Included
- `.claude/workflows/known-problems.json`, shipped with the flow, and `known_problems.py`, which reads and compares it.
- Its four uses: `agentic.py feedback`, `feedback --offer`, `feedback --check` and the report of an install that upgrades.
- The offer at the end of `run-pipeline` when a person is at the terminal.
- A test that keeps the file true to the release notes; the guides.

### Excluded (non-goals)
- Any request to the network: a release's file knows the versions up to its own, so a fix can be named to a maintainer who reads a report, to a person whose last report is older than the flow they now have, and by the install that brings the fix. A flow cannot learn by itself that a later version exists, so it never tells its own user to upgrade.
- A finer fingerprint than the kind: two causes can show as the same kind, and every sentence says "a cause of".
- A new field in the public form of a report; reading the form's comment.
- Changing `/implement`'s text: it already makes the offer after either engine.

## 3. Stack
Python 3.9+ standard library and `unittest`.

## 4. Repository structure
```
.claude/workflows/known-problems.json  WP-01  new
.claude/bin/known_problems.py          WP-01  new
.claude/bin/feedback_issue.py          WP-01  offer and --check use it; attended() and terminal_offer()
.claude/bin/run_history.py             WP-01  record offers at a terminal when the engine is the fallback
.claude/bin/agentic.py                 WP-01  the plain `feedback` adds the known lines
.claude/bin/installer.py               WP-01  INSTALL_BIN; install_report lists the kept stops the upgrade fixes
.claude/bin/upgrade_notes.py           WP-01  two notes of 2.46.0
.claude/flow-budget.json               WP-01  code_lines, with its why
docs/how-to/feedback.md                WP-01  "Known problems" and the fallback sentence
docs/how-to/plugin.md                  WP-01  one sentence in step 1 of a release
docs/how-it-works.md                   WP-01  the glossary entry "Feedback report"
.claude/bin/test_cycle_zzq.py          AT
docs/architecture/0106-known-problems.md  maintainer (archive copy), with its row in docs/architecture/README.md
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| The kind of a stop | `.claude/bin/feedback.py:121-128` | `[stage/]code[/phase+phase]`; None for a run that did not stop | read |
| The check of a kind's text | `.claude/bin/feedback_issue.py:54-63` | `_is_kind` | read |
| The offer | `.claude/bin/feedback_issue.py:259-277` | "" when off or not worth it; the question when the person was not asked; else the text and the link, noted | read |
| The commands | `.claude/bin/feedback_issue.py:280-290`, `.claude/bin/agentic.py:517-529` | `--check` prints `{"verdict", "fields"}`; the plain `feedback` prints `feedback.render(report)` | read |
| The intake workflow reads only the verdict | `.github/workflows/agentic-field-report.yml:40-48` | `jq -r '.verdict'`: a new key beside it changes nothing there | read |
| The fallback's end | `.claude/bin/launch.py:739-750` | the result is saved, `run_history.record(result, engine="fallback")`, a JSON line, then `RESULT:` as the last line | read |
| `launch.py` is at its limit, and a test pins its call | `.claude/bin/launch.py:1-800`, `.claude/bin/test_cycle_zzm.py:138` | 800 lines of 800, and the text `run_history.record(result, engine="fallback")` is asserted: `launch.py` does not change | read |
| The kinds of the two entries | `.claude/bin/test_cycle_zzm.py:109-115`, `.claude/bin/test_cycle_zzm.py:154-172` | those stop texts give `fix wave/fix-blocked` and `verification/no-owner[/phases]` | read |
| The record of a run | `.claude/bin/run_history.py:86-106` | it returns the report's path or None | read |
| The install's report | `.claude/bin/installer.py:308-345` | the upgrade notes are printed there, from the version the repo had to this one | read |
| Versions compared | `.claude/bin/upgrade.py:62-68` | `version_key`: a tuple, None for `dev` | read |
| What `install` copies | `.claude/bin/installer.py:26-33` | every `.claude/workflows/*.json` | read |
| The notes that name each fix | `.claude/bin/upgrade_notes.py:6-20` | `#338` is in a note of 2.45.1, `#347` in one of 2.46.0 | read |
| A test pins the offer's sentence in `/implement` | `.claude/bin/test_cycle_zzn.py:361-364` | that prompt does not change here | read |
| The guides | `docs/how-to/feedback.md:1-45`, `docs/how-to/plugin.md:118-121` | no version numbers in a guide's prose; `plugin.md` and `feedback.md` have no table in the hub | read |

## 5. Data model

`.claude/workflows/known-problems.json`:
```json
{"schema": 1, "problems": [
  {"fingerprint": "fix wave/fix-blocked", "issue": 338, "status": "fixed", "fixed_in": "2.45.1"},
  {"fingerprint": "verification/no-owner", "issue": 347, "status": "fixed", "fixed_in": "2.46.0"}
]}
```
- `fingerprint`: a kind, or its beginning up to a `/` (`verification/no-owner` covers `verification/no-owner/types`). It passes `feedback_issue._is_kind` and is not `none`.
- `issue`: a whole number above 0, of the flow's repository.
- `status`: `open` or `fixed`. `fixed_in`: a version of up to three numbers, present when and only when the status is `fixed`.
- The file is good when it is an object with `schema` 1 and a list `problems` of such entries, with no other key in an entry and no entry twice. A file that is missing, unreadable or not good counts as an empty list everywhere but in the test that reads the repository's own.

Those two entries are the real ones of today: the stops of #338 and #347, as their designs (0104, 0105) describe them.

## 6. Contracts between modules

```python
# known_problems.py
FILE = ".claude/workflows/known-problems.json"  # relative to a flow's root
def file_problems(data):  # [text]: what is wrong with a file's content; [] when it is good
def load(root=None):  # the entries of the file under root (core.ROOT by default); [] when missing, unreadable or not good
def known(kind, flow_version, entries):  # [{"issue", "status", "fixed_in", "advice"}], in the file's order, for the
#   entries whose fingerprint is `kind` or its beginning up to a "/". kind None or not a string: []
def lines(kind, flow_version, entries):  # a sentence per item of known(), for a person
def text(report):  # "" or two line breaks and the sentences of a report's kind and version, with load(): what the plain `feedback` adds
def fixed_by_upgrade(reports, old, new, entries):  # [text]: for an install; see below
```
`advice` is one of:
- `open`: the entry is open;
- `upgrade`: it is fixed in a version later than `flow_version`;
- `again`: it is fixed in `flow_version` or an earlier one, or `flow_version` is no version (`dev`, `other`).

The sentences (`{kind}` is never printed: it is the report's own word, already shown):
- `upgrade`: `A cause of this kind of stop was fixed in {fixed_in} (issue #{issue}); this report comes from {flow_version}, before that fix.` The flow that prints it holds the file that names the fix, so it normally has the fix already: the sentence does not tell the person to upgrade. The word `upgrade` is for the maintainer who reads `--check`.
- `again`: `A cause of this kind of stop was fixed in {fixed_in} (issue #{issue}), and it stopped again on {flow_version}: another cause, or a fix that did not hold.` When `flow_version` is no version, `on {flow_version}` reads `on this copy of the flow`.
- `open`: `This kind of stop is known (issue #{issue}, not fixed yet).`

**`agentic.py feedback`** (plain): the report as today, then a blank line and the sentences, when there are any: `feedback.render(report) + sibling("known_problems").text(report)`, in the statement that prints today, wrapped onto a second line to stay within 120 characters. `--json` prints the report alone, as today.

**`feedback --offer`**, after the checks of today (`off`, not worth it):
- some item's advice is `upgrade` (the stop is from before a fix this flow knows): it prints the sentences and nothing else. No question, no link, and nothing is noted: a later stop of another kind is still offered.
- else, as today; when the offer is made (state `on`), the sentences follow the report's lines, before "Where it goes".

**`feedback --check`**: with the verdict `ok`, `"known": [...]` (the items of `known()` for the fields' `kind` and `flow_version`) is added when it is not empty. A maintainer reads there that a report comes from a version before the fix (`upgrade`) or from the fixed version or a later one (`again`: the case opens again).

**`install`**, when it upgrades a repo: after the upgrade notes, the installer reads the kept reports of the target (`.claude/state/feedback/*.json`) and `fixed_by_upgrade(reports, old, new, entries)` gives one line per entry, each entry once: `this upgrade fixes a cause of a stop this repository had on {flow_version} (issue #{issue}, fixed in {fixed_in})`, under the heading `fixed for you:`. An entry is listed when all of these hold:
- it is `fixed`, and a report's kind matches it;
- `fixed_in` is later than that report's `flow_version` (a report whose version is no version is skipped);
- `fixed_in` is later than `old`, the version the repo had, when `old` is a version: an earlier upgrade already brought the rest. With `old` unknown (None, or no version) this condition is left out;
- `fixed_in` is not later than `new`; when `new` is no version (`dev`), nothing is listed.

With several reports for one entry, `{flow_version}` is the latest of theirs. `old` is `record.get("version")` and `new` is `flow_version()`, as for the notes. The entries are `load(SOURCE_ROOT)`, those of the flow that installs: `core.ROOT` follows `CLAUDE_PROJECT_DIR` and may be the target, whose file is the old one. A report that cannot be read is skipped; with no line, no heading. A dry run prints it too: it writes nothing.

```python
# feedback_issue.py
def attended(environ=None, stdin=None, stdout=None):  # True when both streams are a terminal and CI is not set to a non-empty value
def terminal_offer():  # prints offer()'s text when attended() and there is any; never raises
# run_history.py
def record(result, engine=None):  # as today; when engine is "fallback" and a report was written (feedback.record
#   returned its path), feedback_issue.terminal_offer(); with no report of this run there is no offer, or it would be of an older run's
```
`launch.run_pipeline` already calls `run_history.record(result, engine="fallback")`, and `save-result` calls it with no engine: the signature does not change. The offer is printed before the JSON line, and `RESULT:` stays the last line. Launched by `/implement` the run is in the background, not at a terminal: it prints no offer, and `/implement` makes it afterwards, as today. At a terminal the question is the same line `ASK:`, which names the two commands that keep the answer.

## 7. Conventions
No type annotations, as in the rest of the flow's code (the existing style wins over the Python rule that asks for them on public signatures); lines up to 120 characters, functions up to 60 lines, files up to 800. Guides and `how-it-works.md` name no version. Nothing here raises to its caller: a broken file of known problems costs its sentences, never a report or a result.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · The file is shipped and true
  - Expected: the repository's file is good; `INSTALL_BIN` holds `known_problems`; every `fixed` entry's version has release notes and one of them names `#<issue>`; no `fixed_in` is later than `plugin.json`'s version.
  - Must not: accept an entry with another key, a `fixed` one without `fixed_in`, an `open` one with it, a fingerprint that is no kind, or the same entry twice.
  - Check: `test_cycle_zzq.py`.
  - WP: WP-01

- AC-002 · What a kind is compared with
  - Scenario: the two entries of section 5 and an open one.
  - Action: `known_problems.known` and `lines`.
  - Expected: `verification/no-owner/types` on 2.45.0 gives `upgrade` for #347; on 2.46.0, on 2.47.1 and on `dev`, `again`; the open entry gives `open` on any version; the sentences are those of section 6.
  - Must not: match `verification/no-owner-x` or `verification` with the fingerprint `verification/no-owner`; raise on a kind that is None or a number.
  - Check: `test_cycle_zzq.py`.
  - WP: WP-01

- AC-003 · The report and the offer say it
  - Scenario: a kept report of a stop whose kind is known.
  - Action: `agentic.py feedback`, `feedback --json`, `feedback --offer`.
  - Expected: the plain report ends with the sentences; with `upgrade`, the offer is the sentences alone, in the states `on` and `ask`; with `again` or `open`, the offer of today with the sentences in it.
  - Must not: print anything when feedback is off; note an offer that was not made; change `--json`; fail when the file of known problems is broken (the offer is then today's).
  - Check: `test_cycle_zzq.py`.
  - WP: WP-01

- AC-004 · A maintainer reads it from an issue
  - Action: `feedback --check` on an issue's body.
  - Expected: `ok` with `known` for a known kind; `ok` without the key for an unknown one; `bad` and `other` as today.
  - Must not: print `known` with a verdict other than `ok`.
  - Check: `test_cycle_zzq.py`.
  - WP: WP-01

- AC-005 · An upgrade says what it fixes for this repository
  - Scenario: a target with a kept report of `fix wave/fix-blocked` on 2.44.0, upgraded from 2.44.0.
  - Action: `known_problems.fixed_by_upgrade`, and `agentic.py install` on a copy.
  - Expected: one line that names #338 and 2.45.1, under `fixed for you:`.
  - Must not: list an entry fixed in the report's version or before it, one the repo's previous version already had (a report of 2.44.0 in a repo upgraded from 2.46.0), an open one, or the same entry twice; list anything when the new version is `dev`; print the heading with no line; fail on a report that is not JSON.
  - Check: `test_cycle_zzq.py`.
  - WP: WP-01

- AC-006 · The fallback offers at a terminal only
  - Action: `feedback_issue.attended` and `terminal_offer`; `run_history.record(result, engine="fallback")` and `run_history.record(result)`.
  - Expected: `attended` is true only with both streams a terminal and no `CI`; `terminal_offer` prints the offer's text then, and nothing otherwise; the record of the fallback asks for it when a report was written, and does not when none was; the record of `save-result` (no engine) never does.
  - Must not: print after `RESULT:`; raise when a stream has no `isatty`.
  - Check: `test_cycle_zzq.py`.
  - WP: WP-01

- AC-007 · Notes and guides
  - Expected: two `feat: ` notes in `NOTES["2.46.0"]`, one for the known problems and one for the fallback's offer; `feedback.md` has a section "Known problems" and says when a fallback run offers; `plugin.md`'s release step names the file; the glossary entry names it.
  - Must not: name a version in a guide.
  - Check: `test_cycle_zzq.py`.
  - WP: WP-01

### Work packages

#### WP-01 · Known problems and the fallback's offer
- Wave: 1. Files: section 4. ACs: AC-001 .. AC-007.
- Patterns to mirror: `.claude/bin/feedback_issue.py:175-184` (a JSON file read without raising), `.claude/bin/feedback_issue.py:259-277` (the offer), `.claude/bin/upgrade.py:62-76` (versions compared).
- Gotchas:
  - `launch.py` has 800 lines and does not change; `agentic.py` has 778: its printing statement changes in place, one line longer, and the joining of the sentences lives in `known_problems.text`;
  - `known_problems` imports `core` and, inside its functions, `upgrade.version_key` and `feedback_issue._is_kind`; `feedback_issue` imports `known_problems` inside the functions that use it, so no module imports the other at its top;
  - `run_history.record` must not fail a saved result: `terminal_offer` catches `OSError` and `ValueError` (a closed stream);
  - a stream of a test is a `StringIO`: `isatty()` is False there, and an object with no `isatty` counts as no terminal;
  - `fixed_by_upgrade` gets the reports already read, so the installer reads the target's files and the function stays pure;
  - the heading and its lines go after `upgrade notes:` and only when the repo had a flow.
- Exact imports: `from core import ROOT`; in `installer.install_report`, `sibling("known_problems")` and the installer's own `SOURCE_ROOT`.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_cycle_zzq.py`, then every suite.

```json wp-manifest
{
  "maintainer": true,
  "flow_version": "2.45.1",
  "stack": ["python"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(node .claude/bin/test_workflow.mjs:*)"],
  "acceptance": {"files": [".claude/bin/test_cycle_zzq.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_zzq.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": [], "codemap": null},
  "pins": {"literals": [], "untouched": [
    {"file": "acceptance/test_docs.py", "reason": "it checks headings, links and lengths; the guides gain a section and a sentence"},
    {"file": "qa/test_qa_docs.py", "reason": "it checks links and lengths of the guides, which stay within them"}]},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [],
     "files": [".claude/workflows/known-problems.json", ".claude/bin/known_problems.py", ".claude/bin/feedback_issue.py", ".claude/bin/run_history.py", ".claude/bin/agentic.py", ".claude/bin/installer.py", ".claude/bin/upgrade_notes.py", ".claude/flow-budget.json", "docs/how-to/feedback.md", "docs/how-to/plugin.md", "docs/how-it-works.md"],
     "acs": ["AC-001", "AC-002", "AC-003", "AC-004", "AC-005", "AC-006", "AC-007"], "mirror": [".claude/bin/feedback_issue.py:175-184", ".claude/bin/feedback_issue.py:259-277", ".claude/bin/upgrade.py:62-76"]}
  ]
}
```

## 9. Test strategy
`test_cycle_zzq.py` first, red; then the code; then, by hand, every suite: `python3 -m unittest discover -s .claude/bin -p "test_*.py"`, `-s acceptance`, `-s qa`, `-s bench -p "test_*.py"`, `-s bench/acceptance`, `node .claude/bin/test_workflow.mjs` and `python3 .claude/bin/agentic.py quality`. The tests keep their state in a temporary folder and patch the module's paths; none reaches the network or a terminal.

## 10. Decisions
| Decision | Discarded | Why |
|---|---|---|
| The fingerprint is the kind, or its beginning | A hash of more facts | The kind is what a report already carries and a person can read; a hash would need a new field in the public form. |
| "A cause of", in every sentence | "Fixed in X" | Two causes can show as one kind (#347 is one cause of a stop with no owner); the flow cannot tell them apart. |
| Only `upgrade` holds back the offer | Also `open` | An open entry of a coarse kind would silence the report of another cause. |
| The upgrade tells what it fixes for this repository | Only the maintainer's side | It is the one moment a person's own machine knows both the stop and the fix. |
| No network | Fetching the newest file | The flow makes no request, by design 0102. |
| The file under `.claude/workflows/` | A new folder | `install` already copies every JSON there. |
| The offer through `run_history.record`, by the engine it is given | A call or a new argument in `launch.run_pipeline` | That file has no line left and a test pins its call; the record is where the report is written, and only the fallback passes its engine. |
| A terminal on both streams, and no `CI` | A new option | A scheduled or piped run has no terminal; nothing to remember to pass. |
| Fable 5.2 wrote this plan | The latest Opus | The user's choice for this delivery. |

## 11. Risks and open questions
- The file is kept by hand at each release. The test ties a `fixed` entry to a note that names its issue; nothing forces a new entry for a new fix.
- The stop texts of #338 and #347 give those kinds, as two tests confirm (4b); that each issue's run showed that text rests on designs 0104 and 0105, not on a field report.
- `again` on a coarse kind will often be another cause; the sentence says so.
- Rollback: revert the lot's commit; an older flow ignores the file.

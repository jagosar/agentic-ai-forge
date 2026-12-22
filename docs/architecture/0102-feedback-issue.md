# Architecture: sending the feedback report with the person's permission: after a run that stopped, the flow offers a rounded report as a prefilled public issue, and a script with no AI checks what arrives (issue 245; agentic-flow 2.45.0)
Type: feature · Size: large

Executed by hand by the maintainer, tests first: each test of `test_cycle_zzn.py` fails on release/2.44 6a3b3ed, except those that guard what already works.

## 1. Goal
Design 0101 leaves a local report after every run, and somebody has to carry it here. From now on, when a run went wrong and the person said once that the flow may offer it, the flow prints a rounded version of the report and a link to an issue of this repository already filled in. The person reads it and presses Submit with their own account: the flow sends nothing by itself. Anybody can write an issue that looks like one, so a script with no AI checks each and labels it, and a command gives a reader only the checked fields.

## 2. Scope

### Included
- `feedback_issue.py`: the public form of a report, its text, its link, the reading of an issue, the permission and when to offer.
- `agentic.py feedback --offer`, `--allow yes|never` and `--check`.
- The issue form and the workflow that labels what arrives.
- `/implement`: the offer, after the receipt. A guide: `docs/how-to/feedback.md`, with what is sent, who gets it and how to turn it off.

### Excluded (non-goals)
- Sending without the person's click: no request to the network, no `gh`, no token.
- An endpoint of our own; grouping reports; telling the person that a stop is fixed in a later version.
- The offer in the fallback engine and in unattended runs: the local report stays there.
- Any text of the model in the issue. The person may add a comment in the form; no agent reads it.

## 3. Stack
Python 3.9+ standard library and `unittest`; GitHub Actions and issue forms (YAML); Node 18+ for the suites that read the workflow.

## 4. Repository structure
```
.claude/bin/feedback_issue.py               WP-01  new: public, text, link, read_issue, offer, allow
.claude/bin/agentic.py                      WP-01  the three options of feedback, its usage and its line in the docstring
.claude/bin/core.py                         WP-01  "feedback": True in DEFAULT_CONFIG
.claude/bin/installer.py                    WP-01  feedback_issue in INSTALL_BIN
.claude/commands/implement.md               WP-01  the offer
.github/ISSUE_TEMPLATE/field-report.yml     WP-01  new: the form
.github/workflows/agentic-field-report.yml  WP-01  new: the check and the label
docs/how-to/feedback.md                     WP-01  new: the guide
docs/how-it-works.md                        WP-01  the glossary entry of the feedback report
.github/workflows/agentic-flow-ci.yml       WP-01  its paths get the form and the new workflow
.claude/bin/upgrade_notes.py                WP-01  the notes of 2.45.0
.claude-plugin/plugin.json                  WP-01  version
.claude/flow-budget.json                    WP-01  measured by test_lean, with its why
.claude/bin/test_cycle_zzn.py               AT
.claude/bin/test_definitions.py             maintainer (outside the run)  the new workflow joins the checks of the others
.claude/flow-history.json                   maintainer (last commit)
docs/architecture/0102-feedback-issue.md    maintainer (archive copy), with its row in docs/architecture/README.md
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| The report and its closed lists | `.claude/bin/feedback.py:14-65` | every value is a number or one of these words | read |
| The last report | `.claude/bin/feedback.py:338-341` | `last_report()`, None when there is none | read |
| The command | `.claude/bin/agentic.py:512-521` | `feedback [--json]` | read |
| The project's settings | `.claude/bin/core.py:104-112`, `.claude/bin/core.py:226-233` | DEFAULT_CONFIG and `agentic.json` over it | read |
| How a workflow is hardened here | `.github/workflows/agentic-flow-release.yml:1-44` | actions pinned by SHA, write permission on the job alone, no credentials kept, values through env, `if: github.repository == …` | read |
| The checks of the workflows | `.claude/bin/test_definitions.py:376-412` | it covers the CI's, the release's and a guide's, by name: the new one joins | read |
| Two pinned sentences | `.claude/bin/test_cycle_zzm.py:470-473` | the line with `agentic.py feedback` in `implement.md` and how-it-works says "nothing is sent": both keep those words | read |
| What starts the CI | `.github/workflows/agentic-flow-ci.yml:1-40` | two lists of paths, each on one line, as `.claude/bin/test_ci.py:63-66` asks: the form and the new workflow are added at their end | read |
| Files near the limit | `.claude/bin/agentic.py:1-769`, `.claude/bin/upgrade_notes.py:1-781` | 800 lines: the logic goes in `feedback_issue.py`, and the notes are short | read |
| A guide outside the hub's table | `docs/how-to/nightly-routine.md:1-10` | the hub is at 260 of 260 lines and its table is pinned: a guide can be linked from elsewhere | read |
| Where /implement shows the receipt | `.claude/commands/implement.md:55` | the sentence on the feedback report is there | read |
| What a repository made from the template keeps | `.github/workflows/reset-readme.yml:1-22` | it can only change the README: the form and the workflow stay there | read |

## 5. Data model

**The public form of a report.** An ordered set of lines `key: value`, all of them always present; `none` stands for null and for an empty list, and lists join their words with ", " in alphabetical order.

| Key | Value |
|---|---|
| `schema` | 1 |
| `flow_version`, `engine`, `os` | as in the report; a version is up to three numbers of one to four ASCII digits, `dev` or `other` |
| `stack` | the languages; `other` is added when there are more |
| `result`, `stage`, `stop_class`, `stop_code`, `kind` | as in the report |
| `previous`, `previous_stop`, `same_plan` | the result, the code, and `yes`, `no` or `none` |
| `packages`, `waves` | `0`, `1`, `2-3`, `4-7`, `8+` |
| `fix_cycles` | `0`, `1`, `2`, `3+` |
| `agent_calls` | `0`, `1-9`, `10-29`, `30-99`, `100+` |
| `minutes` | of `seconds.total`, whole minutes, rounded down: `<5`, `5-29`, `30-59`, `60-179`, `180+` |
| `tokens` | `input` plus `output` of all the agents, in one sum, each range up to the next one's start: `<100k`, `100k-499k`, `500k-1.9M`, `2M-9.9M`, `10M+` |
| `acted` | the mechanisms that acted at least once |
| `pending` | the types of the pending items |

The Python version, the counts of the review and of QA, the phases, the steps, the commands and the tokens per agent stay in the local report.

**The person's choices.** `.claude/state/feedback-choice.json` (git-ignored, local): `{"allowed": true, false or null, "offered": [{"kind", "flow_version", "at"}]}`, the newest 50. `at` is a UTC time in ISO format; `kind` is the report's subject (section 6). A file of another shape counts as no choice, and a row of another shape is skipped. The variable `AGENTIC_FEEDBACK` (`on` or `off`) wins over the file, also over a "never": a cloud session starts with no state.

## 6. Contracts between modules

```python
# feedback_issue.py
ISSUES = "https://github.com/jagosar/agentic-ai-forge/issues/new"
TEMPLATE = "field-report.yml"
URL_MAX = 7500  # encoded; what VS Code uses for the same purpose
DAYS_BETWEEN = 7
FIELDS  # ordered {key: check}: a check says whether a text is a good value of that key
def public(report):  # {key: text} of section 5, from a local report. Never raises on an ill-typed key
def render(fields):  # the lines "key: value"
def link(fields):  # ISSUES with template, title ("Field report: <subject>") and report, encoded; None past URL_MAX or
#   when read_fields(render(fields)) != fields
def read_fields(text):  # fields, or None: every key of FIELDS once, in order, each value good, and nothing else but blank lines
def read_issue(body):  # ("ok", fields), ("bad", None) or ("other", None). It reads the section under the heading "### Report" up to the
#   next "### ", without its code fence. "other": the body has no such heading. A body over 65536 characters is "bad"
def setting(environ, config, choice):  # config: agentic.json's dict, {} when there is none, None when it is unreadable or no JSON object; choice: the whole file's dict.
#   "on", "off" or "ask". The first that answers decides:
#   1. DO_NOT_TRACK set to anything but "" and "0": off
#   2. agentic.json cannot be read, or its "feedback" is anything but true (absent: true): off. The repository can only say off
#   3. AGENTIC_FEEDBACK is "on" or "off": that; another value counts as not set
#   4. the person's choice: yes is on, never is off
#   5. ask
def subject(report):  # what a report is about: its kind when the run stopped, "unfinished" when its stop_code is null or "open-items"
def worth(report, choice, now):  # now: an aware datetime. True when the run stopped (a stop_code other than null and "open-items") or the one before was
#   "unfinished", its subject was not offered yet for this flow_version, and DAYS_BETWEEN have passed since the last offer
def offer(now=None):  # the text to show, "" when there is nothing to offer (also with no link). It reads agentic.json itself:
#   core.load_config raises on a bad file or variable, and an offer never fails. See below
def allow(value):  # "yes" or "never": keeps the choice; False when it could not be written, and then the command says so and exits 1
```

**`agentic.py feedback --offer`** always exits 0, but when the command itself is refused outside the repository, and prints one of:
- nothing: no report, `off`, or not `worth` it;
- `ask`: one line that starts with `ASK:` with the question for the person and the two commands that keep the answer. It is not counted as an offer;
- `on`: the lines of the report, where they go ("a public issue of <repository>, with your GitHub account"), what a click does ("opening the link hands this text to GitHub's form; it is published only when you press Submit"), how to turn it off, and the link. The offer is noted when it is printed: the flow cannot know whether the person sent it, and says so.

An offer whose note cannot be written is made all the same. When the last one cannot be read, it counts as no choice.

**`agentic.py feedback --check`** reads an issue's body from stdin and prints JSON: `{"verdict": "ok", "fields": {...}}`, `{"verdict": "bad"}` or `{"verdict": "other"}`. Exit 0, 3 and 0. It never repeats a text it refused, and the fields it prints are built from the closed lists.

**The form** (`field-report.yml`): name "Field report"; a first block of text that says it is public and what not to write; a `textarea` with id `report`, label `Report`, required, rendered as `text`; a `textarea` with id `comment`, label `Comment`, optional, "read by people only". No label and no assignee.

**The workflow** (`agentic-field-report.yml`), on `issues: [opened, edited]`, only in this repository, one run at a time per issue (`concurrency` by its number, the newest wins):
- job `check`, permission `contents: read`: checks out the default branch with no credentials kept, takes the body from the event's file (`$GITHUB_EVENT_PATH`) with `jq` into a file, never into a variable, whose size is limited, and runs `feedback --check` on it. Its output is one word: the verdict; `bad` when the command ends in any way but 0 or 3;
- job `label`, permission `issues: write`, no checkout. It runs when `check` succeeded, and also when it failed (`!cancelled()` and its result, so not when it was skipped or cancelled), which counts as `bad`: a check that did not happen is not a pass. Its steps have a time limit shorter than the job's, so that a slow one fails. It reads the issue's labels as they are now, not as the event saw them. An `other` with none of the two labels is an ordinary issue and stays as it is; with one, it counts as `bad`. It takes off the label that is no longer true, and fails if it cannot; creates `field-report` and `field-report-check` when they are missing; and puts the one of the verdict. It uses the word and the issue's number, never the issue's text.

**What an agent may read.** The label says that the body was good when it was checked. A reader pipes the body through `feedback --check` at the moment it reads it, and uses its fields alone. The guide says so.

**`/implement`**, after the receipt: run `feedback --offer`, but not when nobody is there to read it: an offer is noted when it is made. With no output, say nothing. With `ASK:`, ask the person with AskUserQuestion, run the command of their answer, and run `--offer` again only when `--allow yes` exited 0. Otherwise show the output as it is. The model never opens the link.

## 7. Conventions
No type annotations, as in the rest of the flow's code; lines up to 120 characters, functions up to 60 lines, files up to 800. `how-it-works.md` and the guides name no version. The prompt bytes rise by the offer's text, with their why.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · The public form is rounded and closed
  - Expected: the fields of section 5 with their ranges, at both edges of each; a report with ill-typed keys gives good fields too; `read_fields(render(f)) == f` for every report of the tests of design 0101.
  - Must not: hold an exact number other than `schema`, the version and the small counts of section 5; hold a mark planted in any key of the report.
  - Check: `test_cycle_zzn.py`.
  - WP: WP-01

- AC-002 · The link carries what was shown
  - Expected: the text decoded from the link's `report` is the text printed; the link goes to ISSUES with the form's file name, and its `report` is an id of the form; the longest possible fields fit in URL_MAX.
  - Must not: make a request to the network; put anything in the title but words of the closed lists.
  - Check: `test_cycle_zzn.py`.
  - WP: WP-01

- AC-003 · Nothing is offered without permission, nor when it adds nothing
  - Expected: `ask` with no choice and `on` after `--allow yes`; the table of `setting` and of `worth`, row by row, a missing `agentic.json` and a choice file of another shape included; a second offer of the same kind and version, or within seven days, prints nothing; an OK run after an OK run prints nothing; a run after one that died is offered. `--allow` whose choice cannot be written says so and exits 1.
  - Must not: let `agentic.json` turn it on; count a question as an offer; let `--offer` exit with an error because a file cannot be read or written.
  - Check: `test_cycle_zzn.py`.
  - WP: WP-01

- AC-004 · Hostile issues give nothing to a reader
  - Expected: `ok` for the form's own body, with or without a comment, and with CRLF; `bad` for a value outside its list, a key missing, repeated, unknown or out of order, text beside the lines, a second `### Report`, invisible characters and a body too long; `other` for an issue with no report. The output holds nothing of a refused text, nor the comment.
  - Must not: repeat, cut or clean a refused text.
  - Check: `test_cycle_zzn.py`.
  - WP: WP-01

- AC-005 · The workflow gives no text to a script or a model
  - Expected: the hardening every workflow here has; no `${{ … }}` inside a `run`; the body is read only from the event's file, in the job that has no write permission; a job `check` that fails gives `field-report-check`; the job that writes has no checkout.
  - Must not: use an AI action or a secret other than the job's own token.
  - Check: `test_cycle_zzn.py`, `test_definitions.py`.
  - WP: WP-01

- AC-006 · The person knows what happens, and the release
  - Expected: `implement.md` has the offer; the guide says what is sent and what is not, that it is public with their account, who maintains it and what for, that GitHub gets the text when the link is opened, how to ask for its deletion, how to turn it off, and how an agent must read a report; how-it-works links the guide; the notes of 2.45.0 name `#245`, the strongest is `feat:`, and `version-check` passes.
  - Must not: say that a report was sent; need a manual step to upgrade.
  - Check: `test_cycle_zzn.py`.
  - WP: WP-01

### Work packages

#### WP-01 · The offer and the check
- Wave: 1. Files: section 4. ACs: AC-001 .. AC-006.
- Patterns to mirror: `.claude/bin/feedback.py:233-251` (a check that names the place and not the text), `.github/workflows/agentic-flow-release.yml:1-44` (a hardened workflow).
- Gotchas:
  - the test file reaches projects: what reads the form, the workflow or the guide needs `FLOW_REPO_ONLY`, and the new entry of `test_definitions.py` an `exists()`;
  - GitHub writes an empty optional field as `_No response_`, and a rendered field inside a fence of three backticks with its language;
  - GitHub may send the body with CRLF;
  - a value never holds a line break, a backtick or `#`: the closed lists guarantee it;
  - `sys.stdin` is read with `compat.read_stdin_text()`;
  - 7 days are counted with `now` as a parameter: the tests do not read the clock.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_cycle_zzn.py`, then the full verify.

```json wp-manifest
{
  "maintainer": true,
  "flow_version": "2.44.0",
  "stack": ["python", "typescript"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(node .claude/bin/test_workflow.mjs:*)"],
  "acceptance": {"files": [".claude/bin/test_cycle_zzn.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_zzn.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": [], "codemap": null},
  "pins": {"literals": [], "untouched": [
    {"file": "acceptance/test_docs.py", "reason": "it checks headings, links and lengths; how-it-works changes one entry"},
    {"file": "bench/acceptance/test_acceptance_bench.py", "reason": "it reads the version from plugin.json; of the CI file it asks for two lists of paths, each on one line, with the entries of bench, and the suites' commands: all stay"},
    {"file": "bench/test_bench.py", "reason": "it writes a plugin.json of its own in a temporary folder"}]},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [],
     "files": [".claude/bin/feedback_issue.py", ".claude/bin/agentic.py", ".claude/bin/core.py", ".claude/bin/installer.py", ".claude/commands/implement.md", ".github/ISSUE_TEMPLATE/field-report.yml", ".github/workflows/agentic-field-report.yml", ".github/workflows/agentic-flow-ci.yml", "docs/how-to/feedback.md", "docs/how-it-works.md", ".claude/bin/upgrade_notes.py", ".claude-plugin/plugin.json", ".claude/flow-budget.json"],
     "acs": ["AC-001", "AC-002", "AC-003", "AC-004", "AC-005", "AC-006"], "mirror": [".claude/bin/feedback.py:233-251", ".github/workflows/agentic-flow-release.yml:1-44"]}
  ]
}
```

## 9. Test strategy
`test_cycle_zzn.py` first: units on `feedback_issue.py`, the command in a temporary repo, and the YAML files read as text (the standard library has no YAML reader). Then every suite, those of `bench` too, by hand. The form, the labels and the link can only be tried on GitHub once merged: section 11.

## 10. Decisions
| Decision | Discarded | Why |
|---|---|---|
| A prefilled public issue the person submits (user's choice) | Sending it with `gh`; an endpoint | No token and no server, and the last click is a person's: neither a model nor a text in the repository can give it. |
| Only after a stop, one per kind and version, one a week (user's choice) | After every run | It is asked when it adds something. |
| Rounded, with languages and system (user's choice) | Exact numbers; no languages | The login already says who reports; the languages say where to fix. |
| A check with no AI, now (user's choice) | Reading by hand | Issues have been used to take over agents that read them. |
| The text of a report, a contract designed twice: lines `key: value` | A JSON block | A person has to read it before pressing Submit, and a line is easier to check whole: any other character makes it bad. |
| One permission, then the link with its text | A second question per report | Submit is the second question, and the person sees the text twice: here and in the form. |
| A variable for the person's choice | Only the local file | A cloud session starts with no state and would ask every time. |
| The repository can only turn it off | A key that turns it on | Who clones a repository has not agreed to anything. |
| Labels put by the workflow | Labels in the form | The form's label would say "checked" of something nobody checked. |

## 11. Risks and open questions
- **Not checked before the merge:** that GitHub fills the form from the link, how it writes the body, and the labels. After it: open one report by hand, look at its label, and fix with a PATCH if it fails. Until then, reports are not read by any agent.
- A public issue shows the person's login. An account managed by a company may not be able to open it: the local report is still there.
- A false report with good values passes the check: a report is a sign, and a fix starts from a case that is reproduced.
- The label is stale while the check of an edit runs, or if GitHub loses that run: that is why a reader runs the check again.
- A model could keep a "yes" the person did not give: the only effect is that a link is printed.
- A repository made from the template gets the form too; its workflow does nothing there.
- Rollback: `"feedback": false` in `agentic.json` or `AGENTIC_FEEDBACK=off` stops the offers at once; installing 2.44.0 removes them; in this repository, deleting the form and the workflow closes the intake.

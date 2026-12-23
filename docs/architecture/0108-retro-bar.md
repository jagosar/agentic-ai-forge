# Architecture: `/retro` proposes at most five changes, each with a recorded cost and a cause that is still there, and prefers removing to checking, checking to linking and linking to a new instruction (issue 352, the `/retro` bar; agentic-flow 2.46.0, lot 4 of 7)
Type: change · Size: small

Executed by hand by the maintainer, tests first: each test of `test_cycle_zzs.py` fails on release/2.46.0 at lot 3, except those that guard what already works. Written with Fable 5.2, the model the user chose for this delivery.

## 1. Goal
`/retro` turns every mechanical mistake of a run into a proposed check, with no limit and no order. A retro after every run would add checks and prompt lines without end: the flow would learn by getting bigger. From now on a finding becomes a proposal only when the run's record shows what it cost and its cause is still in the code, the plan or a prompt of today; a retro proposes five at most; and for each one it takes the first remedy that works of four, from removing what causes it to adding an instruction. Something rare and severe is proposed even without a recorded cost, if its cause is still there.

## 2. Scope

### Included
- `.claude/commands/retro.md`: the bar, the limit, the exemption, the order of remedies and a list of what was not proposed; its evidence line and its description.
- `docs/how-to/nightly-routine.md`: the three places that speak of proposed checks.
- The glossary entry of `docs/how-it-works.md`, the README's row, the release note and the prompt budget.

### Excluded (non-goals)
- Code that enforces the bar: the report is written by a model from the record, and a person reads it.
- Scoring a proposal in the next run ("the lesson book" of the research), and a `/retro` that opens issues.
- Changing the four axes or the analysts.

## 3. Stack
Markdown; Python 3.9+ `unittest` for the test.

## 4. Repository structure
```
.claude/commands/retro.md          WP-01  section 3, items 3 to 5, the last line, the evidence line and the description
docs/how-to/nightly-routine.md     WP-01  its three places on proposed checks (lines 21, 23 and 57-58)
docs/how-it-works.md               WP-01  the glossary entry "Run receipt and `/retro`"
README.md                          WP-01  the row of `/retro`
.claude/bin/upgrade_notes.py       WP-01  one note of 2.46.0
.claude/flow-budget.json           WP-01  prompt_bytes and code_lines (the note's lines count as code), with its why
.claude/bin/test_cycle_zzs.py      AT
docs/architecture/0108-retro-bar.md  maintainer (archive copy), with its row in docs/architecture/README.md
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| The report `/retro` writes | `.claude/commands/retro.md:27-36` | four numbered parts; the third proposes a check for each mechanical mistake | read |
| The phrases a test asks of the command | `.claude/bin/test_cycle_l.py:67-72` | `agentic.py receipt --json`, the four axes, `path:line`, `docs/retro/`, `deterministic check`, without case: they stay | read |
| The command's model and frontmatter | `.claude/commands/retro.md:1-5`, `.claude/bin/test_definitions.py:56` | `model: sonnet`; the description is one YAML line with no colon followed by a blank | read |
| What the record offers as a cost | `.claude/commands/retro.md:13-14` | the receipt's metrics, `commands.jsonl` (each step's seconds) and the fix diffs | read |
| The budgets | `.claude/bin/test_lean.py:34-73`, `.claude/bin/test_cycle_zzp.py:287` | `prompt_bytes` counts the commands and `code_lines` counts `upgrade_notes.py`, which is at its budget: both are measured again and raised, with the why; another test caps `upgrade_notes.py` at 700 lines | read |
| The nightly routine | `docs/how-to/nightly-routine.md:18-26`, `docs/how-to/nightly-routine.md:55-59` | it names what `/retro` proposes | read |
| The README's row and the glossary | `README.md:81`, `docs/how-it-works.md:438` | one line each; no version numbers | read |
| No general text names a tool or a language | `.claude/bin/test_cycle_zzl.py:119-123` | the check reads the agents and the common rules, not the commands; the new text names none anyway | read |

## 5. Data model
None.

## 6. Contracts between modules

Section 3 of `retro.md` keeps its items 1 (the receipt), 2 (the findings by axis) and its last one (what could not be checked). Item 3 becomes:

> 3. **Proposals, five at most.** A finding becomes a proposal only when it passes the bar:
>    - **Recorded cost:** it cites what it cost in this run, from the record: minutes, tokens, agent calls, a fix cycle or a stop. No figure, no proposal.
>    - **Still happening:** its cause is in the code, the plan or a prompt as they are now, and the proposal says where (`path:line`). What is already fixed is left out.
>
>    Order them by cost and keep five. Something rare and severe (lost work, a wrong result that was accepted, a secret exposed) is proposed without a cost figure and beyond the five, never when its cause is gone: say that it is the exception. A stop is not that exception: it has a cost, and competes with the rest.
>
>    For each proposal take the first remedy that works, in this order, and say why the ones before it do not:
>    1. **Remove:** delete the step, the rule or the text that causes it.
>    2. **Check:** a deterministic check, a hook, a gate or a validate rule, with where it would live and what it would refuse.
>    3. **Link:** point to the rule or the document that already says it.
>    4. **Instruct:** a new line in a prompt, only when none of the others works.
> 4. **Not proposed:** the findings that did not pass the bar or fell beyond the five, one line each with the reason, and the judgement calls that are the person's.

Item 5 is today's item 4 (what could not be checked). The command's last line becomes: `End by telling the person the report's path and its proposals, the most costly first.`

Two more lines of the command change with it:
- line 14, the evidence the analysts may read, names the flow's own files, where a cause in a prompt is shown: `... `architecture.md`, the code and the flow's own files under `.claude/`. Nothing else is evidence.`
- the description in the frontmatter ends `and writes a retro report with at most five changes to propose. Read-only on the code.` in place of `with deterministic checks to propose`: a check is now one remedy of four.

`docs/how-to/nightly-routine.md` speaks of "the checks they propose" and files an issue for "a proposed deterministic check": both become "proposals" and "a proposal of the report", so a proposal to remove, link or instruct is filed too.

## 7. Conventions
The command is a prompt: plain sentences, no tool's or language's name, no version. Guides and `how-it-works.md` name no version.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · The bar, the limit and the exemption
  - Expected: section 3 of `retro.md` holds "five at most", "Recorded cost", "No figure, no proposal", "Still happening", `path:line` in that point, the evidence line with "the flow's own files under `.claude/`", and that something rare and severe is proposed without a cost figure and beyond the five, "never when its cause is gone".
  - Must not: ask for a proposal for each mechanical mistake; count a stop as the exception; send the analyst to a command to learn what is fixed; lose a phrase `test_cycle_l.py` asks for.
  - Check: `test_cycle_zzs.py`, `test_cycle_l.py`.
  - WP: WP-01

- AC-002 · The order of the remedies
  - Expected: the four remedies are a numbered list in the order Remove, Check, Link, Instruct; "the first remedy that works"; the check keeps "where it would live and what it would refuse"; the instruction is "only when none of the others works".
  - Must not: put the instruction before any other remedy.
  - Check: `test_cycle_zzs.py`.
  - WP: WP-01

- AC-003 · What is not proposed is still said
  - Expected: an item "Not proposed" with one line per finding left out and its reason; the item on what could not be checked stays, after it; the command's last line names the proposals, the most costly first.
  - Must not: tell the person "the three most valuable proposed checks".
  - Check: `test_cycle_zzs.py`.
  - WP: WP-01

- AC-004 · Texts around it
  - Expected: the glossary entry and the README's row say five at most and the order of remedies; the nightly routine speaks of proposals; the description says "at most five changes to propose" and holds no colon followed by a blank; a `feat: ` note of 2.46.0 names `/retro`; both budgets hold with their why.
  - Must not: name a version in the glossary or the README's row.
  - Check: `test_cycle_zzs.py`, `test_lean.py`.
  - WP: WP-01

### Work packages

#### WP-01 · The bar of `/retro`
- Wave: 1. Files: section 4. ACs: AC-001 .. AC-004.
- Patterns to mirror: `.claude/commands/retro.md:27-36` (the numbered parts of the report).
- Gotchas:
  - `test_cycle_l.py` looks for "deterministic check" anywhere in the command, without case: the remedy "Check" keeps those words when the description loses them;
  - the nested list of remedies is indented three blanks under item 3, as the bar's two points are;
  - `prompt_bytes` rises by the new text and `code_lines` by the note's lines: write both measured numbers and add the design to the `why`.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_cycle_zzs.py`, then every suite.

```json wp-manifest
{
  "maintainer": true,
  "flow_version": "2.46.0",
  "stack": ["python"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(node .claude/bin/test_workflow.mjs:*)"],
  "acceptance": {"files": [".claude/bin/test_cycle_zzs.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_zzs.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": [], "codemap": null},
  "pins": {"literals": ["the three most valuable proposed checks"], "untouched": [
    {"file": "acceptance/test_docs.py", "reason": "it checks headings, links and lengths; one glossary entry and one README row change their words"},
    {"file": "qa/test_qa_docs.py", "reason": "it checks links and lengths, which stay"},
    {"file": "bench/acceptance/test_acceptance_pricing.py", "reason": "it reads a fixture's own README.md, not the repository's"},
    {"file": "bench/acceptance/test_acceptance_quality.py", "reason": "it reads a fixture's own README.md, not the repository's"}]},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [],
     "files": [".claude/commands/retro.md", "docs/how-to/nightly-routine.md", "docs/how-it-works.md", "README.md", ".claude/bin/upgrade_notes.py", ".claude/flow-budget.json"],
     "acs": ["AC-001", "AC-002", "AC-003", "AC-004"], "mirror": [".claude/commands/retro.md:27-36"]}
  ]
}
```

## 9. Test strategy
`test_cycle_zzs.py` first, red; then the text; then every suite as CI runs it: `python3 -m unittest discover -s .claude/bin -p "test_*.py"` in one process, `-s acceptance`, `-s qa`, `-s bench -p "test_*.py"`, `-s bench/acceptance`, `node .claude/bin/test_workflow.mjs`, `python3 .claude/bin/agentic.py quality` and `python3 .claude/shared/shared_texts.py --check`. No run with real agents: a retro needs a finished run of a project, and this repository has none saved; the bar is read by a person in the first real retro.

## 10. Decisions
| Decision | Discarded | Why |
|---|---|---|
| The bar in the prompt | A script that counts the proposals | The report is prose a person reads; a count would not tell a good proposal from a bad one. |
| Rare and severe is exempt from the cost figure and from the five, never from "still happening" | Exempt from the whole bar; counting a stop as severe | Lost work or a wrong result accepted may leave no figure in the record, and filtering it is the risk the research named; but a cause that is gone needs no change, and a stop always has a cost, so as an exception it would empty the limit. |
| "Still happening" is shown by a `path:line` of today | A command that says what is fixed | `agentic.py feedback` reads the last run, not the one analysed, and it also names causes that are not fixed. |
| Remove, check, link, instruct | Check first | Each proposal that adds something makes the flow larger; the order is the one the research took from a retro of another tool. |
| "Not proposed" is listed | Dropped in silence | The person can overrule the bar, and the next retro can see a finding come back. |
| The prompt budget is raised | Cutting elsewhere in this lot | The lot of the large prompts cuts far more and lowers the budget; the reason is written. |
| Fable 5.2 wrote this plan | The latest Opus | The user's choice for this delivery. |

## 11. Risks and open questions
- Not measured: whether a model keeps to five and to the order. The first retros of a real run will show it.
- "Still happening" rests on the analyst reading the code of today; a wrong "already fixed" drops a real proposal, which then appears under "Not proposed" with that reason.
- The code review found that the analysts were not asked where a cause is today, so the bar could not be applied: section 2 of the command now asks each finding for it, or for "already fixed".
- The same review found two more faults of lot 1's `path_forms.whole`, fixed in this lot's commit: a whole path with a blank in a folder was cut and blamed on another file, and a long run of `../` took quadratic time.
- Rollback: revert the lot's commit.

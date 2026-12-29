# Architecture: a finding that only changes layout opens no fix cycle, and the fixer is told what the re-review found still open (issue 388; agentic-flow 2.51.0)
Type: change · Size: standard

Executed by hand by the maintainer, tests first: each test of `.claude/bin/test_cycle_zzzj.py` that tells the new behaviour fails on main e2de4df. `README.md` in AC-015 is a path that a test gives a function, not a file. It must not go through `/implement`: the scenarios of `conformance.json` are part of the tests, and one file cannot have two owners. Written with Opus 5.6, the model the user confirmed.

## 1. Goal
In one run a change had removed a space in two existing lines. The Standards reviewer reported it as `reflex`, which blocks, and the first fix corrected one of the two lines, so there was a second cycle. Two causes:
- every breach of a written rule blocks, and the reviewer has no way to say that its fix only moves white space;
- the re-review says what is still open, and both engines keep the verdict and drop that text: the next fix gets the first finding again, unchanged.

Now such a finding is marked, does not block, and goes along with a fix that its package gets for something else. And a finding that a re-review leaves open carries what is left.

## 2. Scope

### Included
- `layout` in the findings of the Standards reviewer and in the new findings of a re-review.
- `still_open` in a finding that a re-review leaves open.
- Both engines, the prompts and the guide.

### Excluded (non-goals)
- Applying the layout fix without an agent.
- Limits of code: a line over the width, a long function or a long file still block. In a document, a line over the width is layout.
- The project's own linter and formatter: their phase blocks as today.
- Findings on the acceptance files: a layout one there is listed, and the test-author's repair does not take it.
- The Spec axis and QA: they report no layout.

## 3. Stack
Python 3.9+ and the native workflow's JavaScript, no new dependency. Tests: `unittest`, and `node .claude/bin/test_workflow.mjs`.

## 4. Repository structure
```
.claude/bin/findings.py                  WP-01  is_layout; blocks and mechanical_kind ask it
.claude/bin/kept_green.py                WP-01  takes DOCUMENT_EXTS from findings
.claude/bin/pipeline.py                  WP-01  fix_cycle, re_review, pending_now
.claude/bin/pipeline_repair.py           WP-01  review keeps the layout findings
.claude/bin/owner_change.py              WP-01  layout_for, sent_layout
.claude/bin/pipeline_parts.py            WP-01  left_open
.claude/bin/feedback.py                  WP-01  `layout` in PENDING, `layout_sent` in ACTED
.claude/bin/launch.py                    WP-01  fix_defects
.claude/workflows/agentic-implement.js   WP-01  the same, within its 1700 lines
.claude/workflows/pipeline-spec.json     WP-01  the schemas and the prompts re_review and fix
.claude/bin/conformance.json             WP-01  the scenarios `layout: ...`
.claude/bin/test_pipeline.py             WP-01  the summary has layout_sent
.claude/bin/test_workflow.mjs            WP-01  the same
.claude/agents/standards-reviewer.md     WP-02  the mark
.claude/agents/reviewer.md               WP-02  what a verdict that is NOT_ADDRESSED says
.claude/shared/judges.md                 WP-02  the same, the text the judges share
.claude/commands/implement.md            WP-02  layout_sent
docs/how-it-works.md                     WP-02
.claude/bin/upgrade_notes.py             WP-02  notes of 2.51.0
.claude-plugin/plugin.json               WP-02  2.51.0
.claude/flow-budget.json                 WP-02  measured last
.claude/bin/test_cycle_zzzj.py           AT
.claude/flow-history.json                maintainer (last commit)
docs/architecture/0126-layout-findings.md      maintainer (archive copy), with its row in docs/architecture/README.md
```

## 4b. Existing code context

The lines are those of the finished change.

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| Whether a finding blocks | `.claude/bin/findings.py:79-84`, `.claude/bin/findings.py:43-49` | `reflex` blocks unless a waiver covers it; every caller goes through `blocks` | read |
| The rules on a quality limit | `.claude/bin/findings.py:131-138` | by the words of the rule: `width`, `function`, `file` | read |
| The first review | `.claude/bin/pipeline_repair.py:80-122` | what blocks gets a verifier; the rest is `advisory`, with its package set by `owned` | read |
| The text the judges share | `.claude/shared/judges.md:40-46` | `reviewer.md` and `standards-reviewer.md` must keep it word for word (`test_cycle_zzr.py`) | read |
| A re-review | `.claude/bin/pipeline.py:549-584` | only the open findings, by fingerprint; it replaces the record, so `advisory` is lost | read |
| A fix cycle | `.claude/bin/pipeline.py:452-476`, `.claude/bin/pipeline.py:524-535` | the four callers, the judge, a failed verification, the check between waves and the hand-over, all pass here | read |
| The attempts of a package | `.claude/bin/owner_change.py:183-184`, `.claude/bin/owner_change.py:209-211` | a cycle of minor defects only does not count | read |
| What is pending | `.claude/bin/pipeline.py:186-191` | lists by kind; the result is `REVIEW` when one of them blocks | read |
| The two engines | `.claude/bin/test_pipeline.py:174-220`, `.claude/bin/test_pipeline.py:157-171` | the same scenarios and the same summary; the workflow, after the change, is at 1700 of its 1700 lines and 63 of its 64 long ones; `test_workflow.mjs` holds its schemas to the spec | read |

## 5. Data model
- `layout`, a boolean, optional, in each finding of the `standards-reviewer` schema and in each of `new_findings` of `re-review`.
- `still_open`, a text, in a confirmed finding that a re-review left open: the `evidence` of its verdict.
- A pending item of type `layout`, with the finding and its `source`: it does not block.
- The result gains `layout_sent`: `[{"fix_cycle": n, "wp", "file", "problem"}]`, `[]` when none.

## 6. Contracts between modules
```python
# .claude/bin/findings.py
DOCUMENT_EXTS = (".md", ".markdown", ".rst", ".adoc")
def is_layout(item):
    """Whether a reflex finding is marked as layout, and is not about a limit of code."""

# .claude/bin/pipeline_parts.py
def left_open(finding, said):
    """The finding with the evidence of its verdict as still_open; the same object when there is none. said: {fingerprint: verdict entry}."""

# .claude/bin/owner_change.py, OwnerMixin
def layout_for(self, by):
    """{wp: its layout findings, with the note}, of the packages of a fix cycle whose files are all that package's."""
def sent_layout(self, out):
    """Those of a package that finished its fix leave the list, recorded in layout_sent; none when the cycle stopped (out has "stopped")."""
```

**`is_layout`**: the tier is `reflex`, `layout` is exactly `true`, the finding is not of the Spec axis, no path is where white space has a meaning, and the rule is not a limit of code. The paths of `file` are split as `split_by_owner` does, without their `:line`; one of a language where white space has a meaning is never layout (`MEANINGFUL_SPACE`: Python, YAML, make files, Haskell, F#, Nim, CoffeeScript, Pug, Sass, Stylus, Haml, Slim, Bazel). The words of `rule`, or of `problem` when there is no rule, are read with `MECHANICAL_RULES`, whose `lines` is now a whole word, so that a newline is no limit: with no match, it is layout; with `width`, only when every path ends in one of `DOCUMENT_EXTS`; with `function` or `file`, never. So a wrong mark on a limit that the flow can measure changes nothing.

**`blocks`** gives False for a layout finding, and `mechanical_kind` gives None: no gatekeeper call checks it at the end. Since every decision goes through `blocks`, such a finding gets no verifier, is not a defect, and does not keep a run from `OK`, as a `new finding` of a re-review too.

**The first review** keeps the layout findings of the Standards axis, as `advisory` has them, in the list `layout`; a later first review replaces it. `pending_now` lists them last, with type `layout` and source `standards-reviewer`.

**`fix_cycle`**, after `budget_for_cycle` has passed, keeps `layout_for(by)` in `layout_by`, and the fix prompt of each package gets its defects and then those findings, each with its `source` and `note`: `Layout only: correct it along with the others. It is never a reason to answer BLOCKED.` They are not among its defects: the budget, the attempts (`fix_history`, `only_minor`), the hand-over of a split part, a security fix and what makes a package stuck never see them, and the sources of the cycle (`sources_since_qa`), which decide whether QA runs again, are those of the defects. A finding whose files are of more than one package is never given: that package may not touch the others. After the waves, `sent_layout` takes out of the list those of each package whose report is done, by fingerprint. A package that did not finish leaves them listed, and so does a cycle that stopped, since a package of a later wave still holds its report of before. A path is compared without its `:line` and a leading `./`. A plan with no `owners` gives every layout finding of a package to its fix.

**The manual fix** (`run-wave --fix`, `launch.fix_defects`) takes a layout finding of a package only beside another defect of it. A package that gets nothing else is not in the cycle. Nobody re-reviews them: `layout_sent` says that they were sent, not that they were corrected.

**`re_review`**: a finding asked about and not `ADDRESSED` gets `still_open` (`left_open`); a verdict with an empty `evidence`, or none, changes nothing, and an earlier `still_open` stays. The fingerprint does not depend on it.

**The prompts.** `re_review` ends its sentence on verdicts with: `For NOT_ADDRESSED, list in evidence every place that is still wrong: the next fix gets that list.` `fix` gains, after the defects: `Correct every place a defect names, and every other place of your change in your files that breaks the same rule. "still_open" is what the last fix left.`

**The size of the workflow.** It stays within 1700 lines and 64 long ones: what the change adds, other lines lose without changing what they do.

## 7. Conventions
The repository's own. Both engines do the same, and `conformance.json` holds them to it.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-013 · A layout finding opens no cycle
  - Scenario: the Standards reviewer reports one `reflex` finding of WP-02 with `layout` true, and nothing else is open.
  - Action: a run of each engine; the same with the finding in no package; the same as a new finding of a re-review, after a cycle for another finding.
  - Expected: `OK` with no fix cycle and no verifier, and a pending item of type `layout`; in the last, no further cycle, and a `new finding`.
  - Must not: open a cycle; ask for `mechanical`.
  - Check: `.claude/bin/test_cycle_zzzj.py`; `test_pipeline.py`; `node .claude/bin/test_workflow.mjs`
  - WP: WP-01

- AC-014 · It goes along with another fix
  - Action: the same beside a blocking finding of WP-02; the same when WP-02 does not finish its fix, and when the cycle stops at an earlier wave than WP-02's; on files of WP-01 and WP-02; beside one of WP-01 only; beside a defect of QA; with a budget of the exact calls; with a minor red test of QA and `max_fix_cycles` 1, and then a serious defect.
  - Expected: one cycle whose prompt for WP-02 has both, with the note; `layout_sent` has it and `pending` does not. When WP-02 does not finish, or the cycle stops before it, it stays listed; on two packages' files, it is not given. Beside WP-01 only, WP-02 is not launched and it stays pending. After a fix for QA alone, what runs again is what runs with no layout finding. The budget fits as without it. The serious defect still gets its fix.
  - Must not: change the calls or the attempts of a run (`agent_calls`, `fix_cycles` and the gates of the summary).
  - Check: as AC-013
  - WP: WP-01

- AC-015 · A limit of code still blocks
  - Action: `is_layout` and `blocks` with `layout` true and: a `.py`, `.yaml` or `.mk` file, a `Makefile`; a rule on the width in a `.py` file, in `README.md`, in both at once, and in `docs/a.md:12`; a rule on the lines of a function, and of a file; a rule on spacing in a `.py` file, and in a `.ts` file; a rule on a newline at the end of a file; a finding of the Spec axis; no rule, with the width in `problem`; `layout` false, `"true"` or absent; tier `floor` and `finish`.
  - Expected: layout only for the width in `README.md` and `docs/a.md:12`, and for the spacing in a `.ts` file.
  - Must not: take a limit of code, or a file where white space has a meaning, for layout. The two engines give the same in a run whose finding is on the width of a `.py` file: it blocks.
  - Check: as AC-013
  - WP: WP-01

- AC-016 · The fixer is told what is left
  - Action: a re-review answers `NOT_ADDRESSED` with `src/a.py:9 still has one space`; the same with an empty evidence, and with no verdict.
  - Expected: the prompt of the second fix has `"still_open":"src/a.py:9 still has one space"` in that finding, and so has the next re-review; with none, the finding is as before. The prompts `re_review` and `fix` have the sentences of section 6, in both engines.
  - Must not: change a fingerprint; mark a finding that was not asked about.
  - Check: as AC-013
  - WP: WP-01

- AC-017 · Release
  - Action: read the repository's files; `agentic.py version-check`.
  - Expected: `NOTES["2.51.0"]` has a `feat:` note for `#388`; `standards-reviewer.md` and the guide name `layout`, and `implement.md` `layout_sent`.
  - Must not: leave `plugin.json` at another version.
  - Check: `.claude/bin/test_cycle_zzzj.py`, marked `FLOW_REPO_ONLY`; `version-check`.
  - WP: WP-02

### Work packages

#### WP-01 · The engines
- Wave: 1. Files: section 4. ACs: AC-013 to AC-016.
- Patterns to mirror: `.claude/bin/owner_change.py:165-181`, `.claude/bin/findings.py:131-138`.
- Gotchas:
  - `findings.py` imports nothing from the flow, so `DOCUMENT_EXTS` lives there and `kept_green.py` takes it;
  - `launch.py` is at 800 lines of 800;
  - before the change `pipeline.py` is at 798 lines of 800 and the workflow at 1700 of 1700 with 64 long lines of 64: the change joins the first statement of some functions to the line that opens them;
  - `pipeline_parts.py` already has a `still_open` (design 0124), so the new function is `left_open`;
  - the workflow's schemas are copies: `test_workflow.mjs` tells a re-review by its schema, so a copy that differs from the spec makes it a full review;
  - `feedback.py` lists every pending type and every record of what the flow did: `test_cycle_zzm.py` holds them to the workflow;
  - `hand_over`, `about_security`, `minor_blocked` and `stuck_fixes` judge a package by all its defects: a layout finding among them would change their answer, so it goes only to the prompt;
- Validation: `python3 -m unittest discover -s .claude/bin -p test_cycle_zzzj.py -k LayoutTests -k RuleTests -k OpenTests`; `python3 -m unittest discover -s .claude/bin -p test_pipeline.py`; `node .claude/bin/test_workflow.mjs`.

#### WP-02 · Texts and release
- Wave: 2, after WP-01: the budget is measured with both in place (`python3 -m unittest discover -s .claude/bin -p test_lean.py` prints each measure). Files: section 4. ACs: AC-017.
- Patterns to mirror: `.claude/bin/upgrade_notes.py:7-15`.
- Gotchas:
  - `architect.md` and `implement.md` together are at 48607 bytes and must stay at most 48610: what `implement.md` gains, it must lose; its section 3 stays within 11000.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_cycle_zzzj.py -k ReleaseTests`; the same with `-p` `test_cycle_zzu.py`, `test_cycle_zzr.py`, `test_definitions.py`, `test_releases.py` and `test_lean.py`, with no `-k`; `python3 .claude/bin/agentic.py version-check`.

```json wp-manifest
{
  "maintainer": true,
  "flow_version": "2.50.0",
  "stack": ["python", "typescript"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(node .claude/bin/test_workflow.mjs:*)"],
  "acceptance": {"files": [".claude/bin/test_cycle_zzzj.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_zzzj.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": [], "codemap": null},
  "pins": {"literals": [], "untouched": [
    {"file": "acceptance/test_docs.py", "reason": "it only checks that the README links to how-it-works.md"},
    {"file": "bench/acceptance/test_acceptance_bench.py", "reason": "it reads the version from plugin.json, whatever it is"},
    {"file": "bench/test_bench.py", "reason": "it writes its own plugin.json"}]},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [],
     "files": [".claude/bin/findings.py", ".claude/bin/kept_green.py", ".claude/bin/pipeline.py", ".claude/bin/pipeline_repair.py",
               ".claude/bin/owner_change.py", ".claude/bin/pipeline_parts.py", ".claude/bin/feedback.py", ".claude/bin/launch.py", ".claude/workflows/agentic-implement.js",
               ".claude/workflows/pipeline-spec.json", ".claude/bin/conformance.json", ".claude/bin/test_pipeline.py",
               ".claude/bin/test_workflow.mjs"],
     "acs": ["AC-013", "AC-014", "AC-015", "AC-016"],
     "mirror": [".claude/bin/owner_change.py:165-181", ".claude/bin/findings.py:131-138"]},
    {"id": "WP-02", "wave": 2, "depends_on": ["WP-01"],
     "files": [".claude/agents/standards-reviewer.md", ".claude/agents/reviewer.md", ".claude/shared/judges.md", ".claude/commands/implement.md", "docs/how-it-works.md",
               ".claude/bin/upgrade_notes.py", ".claude-plugin/plugin.json", ".claude/flow-budget.json"],
     "acs": ["AC-017"],
     "mirror": [".claude/bin/upgrade_notes.py:7-15"]}
  ]
}
```

## 9. Test strategy
The acceptance file first, red: scenarios in `conformance.json`, whose names start with `layout: `, which `test_pipeline.py` runs in both engines and compares, read back by `test_cycle_zzzj.py` in the fallback. The pure functions by themselves. Then every suite as CI runs it. Between the waves `test_lean.py` fails on the budget, which WP-02 measures: the maintainer runs both.

## 10. Decisions
| Decision | Discarded | Why |
|---|---|---|
| It goes along with another fix | Only listing it; the flow applying it | The user's choice. The flow writes no production code. |
| The reviewer marks it | A comparison with git; only a prompt | The user's choice. Git only knows lines that existed, and a prompt leaves no trace. |
| A width over the limit is layout only in documents | Everywhere; never | The user's choice. In code the flow measures it, and there the mark is ignored. |
| Nobody re-reviews it | Adding it to a re-review | It would call the Standards reviewer in a cycle that had nothing for it. |
| `still_open` beside the finding | Replacing its `evidence` | The first evidence says which rule and why. |
| Room made in the workflow | A larger baseline | It was raised one version ago, and the change is small. |
| `feat:`, 2.51.0 | 2.50.1 | A new field in a schema: MINOR, by design 0096. |

## 11. Risks and open questions
- A reviewer that marks a real breach as layout keeps it from blocking. It is still listed, a linter still blocks, and the limits of code ignore the mark.
- White space can change what a program does, as in Python or a Makefile. The reviewer is told that such a finding is not layout.
- A fixer may leave a layout finding as it was, and nobody looks again: `layout_sent` says "sent".
- A layout finding on a line that an acceptance test pins is not checked as `pinned` does for confirmed ones: the stop gate refuses a fix that turns acceptance red, and the finding stays listed.
- `still_open` is what the re-review wrote: if it lists one place of two, the next fix may again leave one. The prompt of the fix asks for every place of the same rule.
- Rollback: revert the commit.

## Annex A · Conflict scan
| Pair or package | What each assumes | Ruling |
|---|---|---|
| WP-01 · WP-02 | `standards-reviewer.md` says when to mark, and `is_layout` reads the mark | section 6 |
| WP-01 | the scenarios with a `reflex` finding have no mark | none of them changes |

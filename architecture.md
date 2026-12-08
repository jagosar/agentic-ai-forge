# Architecture: project verification guides that QA follows and reports step by step (issue 190; agentic-flow 2.24.19)
Type: feature · Size: standard

## 1. Goal

Today QA works out on every run how to verify the integrated system, so a project's manual checks are lost between runs. Examples: start the dev server, use the changed screen, check the console.

After this change, the manifest can declare verification guides: Markdown files with numbered steps, in the style of a `SKILL.md`. They go in the field `"qa": {"guides": ["docs/verify/ui.md"]}`.
- `validate` checks that each guide exists inside the repository.
- `pipeline-plan` passes the list on, and the prompt of QA's first (full) pass names the guides, in both engines.
- QA's report gains `guide_steps`: one entry per step it followed, with its evidence.
- Both engines turn each of these steps into a `needs validation` item for a person:
  - a step not run;
  - a step reported without evidence;
  - a failed step that names no defect. A failed step must name the defect QA reports for it.

## 2. Scope

### Included

- `manifest_check.qa_guide_errors`, run by `validate`.
- `pipeline-plan` gains `qa_guides`.
- The QA prompt and QA's schema, in `pipeline-spec.json` and in the JS.
- `findings.guide_step_items` and its JS twin, joined to QA's baseline pending list.
- `qa.md` documents the report field; `architect.md` documents the manifest field.
- Two conformance scenarios.
- The release, 2.24.19.

### Excluded (non-goals)

- Running a guide's steps deterministically: anything that can run as a command belongs in a `verify` phase.
- Guides in the re-check prompt (`qa_recheck`): a re-check is limited to what the fixes changed.
- Making these items block: a `needs validation` item never blocks, as today.

## 3. Stack

Python 3.9+ (standard library only), and the Node.js the CI uses for `test_workflow.mjs`.

## 4. Repository structure

```
.claude/bin/manifest_check.py            WP-01  qa_guide_errors in validate
.claude/bin/launch.py                    WP-01  pipeline-plan gives qa_guides
.claude/bin/findings.py                  WP-01  guide_step_items
.claude/bin/pipeline.py                  WP-01  the QA prompt's {guides}; the baseline gains guide_step_items(qa)
.claude/workflows/pipeline-spec.json     WP-01  the qa prompt's {guides}; QA schema guide_steps
.claude/workflows/agentic-implement.js   WP-01  the same in the native engine
.claude/bin/conformance.json             WP-01  two scenarios
.claude/agents/qa.md                     WP-01  the guide_steps field
.claude/commands/architect.md            WP-01  the qa.guides field
docs/how-it-works.md                     WP-02
.claude-plugin/plugin.json               WP-02  2.24.19
.claude/bin/upgrade.py                   WP-02  NOTES["2.24.19"]
.claude/flow-budget.json                 WP-02
.claude/bin/test_acceptance_v222.py      WP-02  its version pin
.claude/bin/test_cycle_r.py              AT
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| `qa_entity` reads `manifest["qa"]`: its `files` and `allow_bash` | `.claude/bin/core.py:253-255` | `guides` is read next to them | read |
| `pipeline_plan` builds the plan JSON; `at_files` is the most recent design's added key | `.claude/bin/launch.py:689-707` | Gains `"qa_guides"` | read |
| The QA prompt in full mode: Python renders `prompts["qa"]` with `rules`, and the JS writes the same text inline | `.claude/bin/pipeline.py:596-602`, `.claude/workflows/pipeline-spec.json:24`, `.claude/workflows/agentic-implement.js:1064-1071` | A `{guides}` placeholder goes before `{rules}`: either "" or the guides sentence of section 6 | read |
| QA's report schema, with `red_tests` and `needs_validation` | `.claude/workflows/agentic-implement.js:84`, `.claude/workflows/pipeline-spec.json:529-560` | Gains `guide_steps`, not required | read |
| `red_test_items(qa)` builds pending items from a QA report, and the baseline lists join it in both engines | `.claude/bin/findings.py:331-350`, `.claude/bin/pipeline.py:680-683`, `.claude/workflows/agentic-implement.js:1229-1231` | `guide_step_items(qa)` mirrors it and is joined right after it | read |
| `needs_item` / `needsItem` shape a `needs validation` item, which never blocks | `.claude/bin/pipeline.py:144-150`, `.claude/workflows/agentic-implement.js:428` | The guide items use the same keys | read |
| QA's report section in `qa.md` | `.claude/agents/qa.md:64-72` | Gains a `guide_steps` line | read |

## 5. Data model

```python
# QA report, a new optional field
"guide_steps": [{"guide": "docs/verify/ui.md", "step": "2. click the new control", "ran": True, "passed": True,
                 "evidence": "the state changed; screenshot at qa/shots/2.png", "defect": None}]
# one pending item per step not run, reported without evidence, or failed without a defect
{"type": "needs validation", "source": "qa", "wp": None, "file": "<guide>", "kind": "guide step",
 "claim": "<guide>: <step>", "fact": "not run" | "no evidence" | "failed without a defect",
 "how_to_check": "follow <guide>, step <step>"}
```

## 6. Contracts between modules

```text
The guides sentence, the same text in pipeline-spec.json's rendering and in the JS, when qa_guides is not empty:
" Follow each of these verification guides step by step and report every step in guide_steps, with its evidence:
<path>, <path>."
```

```python
# .claude/bin/findings.py
def guide_step_items(qa):
    """One `needs validation` item per guide step that QA did not run, reported without evidence, or reported as
    failed without a defect id. [] for a report that is not a dict or has no list."""
# .claude/bin/manifest_check.py
def qa_guide_errors(manifest):
    """qa.guides is optional: a list of relative paths to existing files inside the repo, with no ".."."""
```

## 7. Conventions

- Mirror each module's style.
- The same texts in both engines.
- Lines of at most 120 characters.
- Tests named `test_ac_00N_<behaviour>`.
- Archived by hand as `docs/architecture/0057-qa-verification-guides.md`.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · QA is given the guides, and the steps it did not follow reach a person (#190)
  - Scenario: the conformance scenario `QA follows the project's verification guides`.
    - Its plan holds `qa_guides: ["docs/verify/ui.md"]`.
    - QA's report is PASS, with three steps:
      - step 1: ran, passed, with evidence;
      - step 2: `ran: false`;
      - step 3: ran, passed, with evidence `""`.
  - Expected:
    - both engines agree on `prompts`, `pending` and `result`;
    - QA's prompt holds `docs/verify/ui.md` and `guide_steps`;
    - `pending` holds two `needs validation` items;
    - `result` is `OK`, because these items never block.
  - Must not:
    - block the run;
    - name the guides in the prompt of a plan that declares none.
  - Check: `test_cycle_r.py`. It fails on `main`, where the prompt names no guides.
  - WP: WP-01

- AC-002 · A failed step needs its defect, and validate checks the field
  - Expected:
    - `findings.guide_step_items`:
      - gives one item for `{"ran": true, "passed": false, "evidence": "e"}` with no defect;
      - gives none when that step has `"defect": "D1"`;
      - gives `[]` for `None`.
    - `validate`:
      - exits 1 when `qa.guides` points to a missing file;
      - exits 1 when a path holds `..`;
      - exits 0 when the file exists.
    - With no guides in the plan, QA's prompt does not hold `guide_steps`.
    - `qa.md` holds `guide_steps`, and `architect.md` holds `guides`.
  - Must not: refuse a manifest with no `qa` section.
  - Check: `test_cycle_r.py`.
  - WP: WP-01

- AC-003 · Docs and release 2.24.19
  - Expected:
    - the version is at least 2.24.19;
    - `NOTES["2.24.19"]` sits directly before `"2.24.18"` and names `190`;
    - the docs hold `guide_steps` and do not hold `2.24.19`;
    - the version pin moves;
    - `quality` exits 0.
  - Must not: pin the version in the docs.
  - Check: `test_cycle_r.py`, skipped outside the flow's repo.
  - WP: WP-02

### Work packages

#### WP-01 · Guides in validate, the plan, the prompt and the pending list

- Wave: 1.
- Files: `.claude/bin/manifest_check.py`, `.claude/bin/launch.py`, `.claude/bin/findings.py`, `.claude/bin/pipeline.py`, `.claude/workflows/pipeline-spec.json`, `.claude/workflows/agentic-implement.js`, `.claude/bin/conformance.json`, `.claude/agents/qa.md`, `.claude/commands/architect.md`.
- ACs: AC-001, AC-002.
- Patterns to mirror: `.claude/bin/findings.py:331-350`, `.claude/bin/launch.py:689-707`.
- Gotchas:
  - The conformance `prompts` comparison checks the QA prompt word for word.
  - The JS file is close to its stored size (1260 lines): keep the new lines short.
  - Do not touch `.claude/flow-budget.json`: WP-02 owns it.
- Validation:
  - `node .claude/bin/test_workflow.mjs`;
  - `python3 -m unittest discover -s .claude/bin -p test_pipeline.py`;
  - `python3 -m unittest discover -s .claude/bin -p test_cycle_r.py -k ac_001 -k ac_002`.

#### WP-02 · Docs and release 2.24.19

- Wave: 2.
- Files: `docs/how-it-works.md`, `.claude-plugin/plugin.json`, `.claude/bin/upgrade.py`, `.claude/flow-budget.json`, `.claude/bin/test_acceptance_v222.py`.
- ACs: AC-003.
- Patterns to mirror: `.claude/bin/upgrade.py:156-163`.

```json wp-manifest
{
  "maintainer": true,
  "stack": ["python", "typescript"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(node .claude/bin/test_workflow.mjs)", "Bash(python3 .claude/bin/agentic.py quality)"],
  "acceptance": {"files": [".claude/bin/test_cycle_r.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_r.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": ["docs/assets/"], "codemap": null},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [], "files": [".claude/bin/manifest_check.py", ".claude/bin/launch.py", ".claude/bin/findings.py", ".claude/bin/pipeline.py", ".claude/workflows/pipeline-spec.json", ".claude/workflows/agentic-implement.js", ".claude/bin/conformance.json", ".claude/agents/qa.md", ".claude/commands/architect.md"],
     "acs": ["AC-001", "AC-002"], "mirror": [".claude/bin/findings.py:331-350", ".claude/bin/launch.py:689-707"]},
    {"id": "WP-02", "wave": 2, "depends_on": ["WP-01"], "files": ["docs/how-it-works.md", ".claude-plugin/plugin.json", ".claude/bin/upgrade.py", ".claude/flow-budget.json", ".claude/bin/test_acceptance_v222.py"],
     "acs": ["AC-003"], "mirror": [".claude/bin/upgrade.py:156-163"]}
  ]
}
```

## 9. Test strategy

The conformance scenarios and the AC-002 checks. `test_cycle_r.py` is written first. The plan is executed by hand.

## 10. Decisions

| Decision | Discarded | Why |
|---|---|---|
| An explicit field, `qa.guides` (user's choice) | A convention such as `.claude/skills/verify-*` | The architect decides which guides apply to the cycle |
| Steps reported in `guide_steps`, with the unrun or unevidenced ones going to a person (user's choice) | Prompt only | Otherwise nothing checks that QA followed the guides |
| `needs validation` items, which never block | Blocking items | QA may be unable to run a step for environmental reasons (no browser); the person decides |
| Guides only in the full QA pass | Also in the re-check | A re-check is limited to the fixes' diffs |
| Version 2.24.19 | 2.25.0 | Additive |

## 11. Risks and open questions

- QA can still claim a step with weak evidence. The person sees that evidence in the result.
- Rollback: install 2.24.18.

# Architecture: an opt-in verifier on another model, so the judge does not share the builder's blind spots (issue 192; agentic-flow 2.24.23)
Type: feature · Size: standard

## 1. Goal

Builders (implementers, test-author) and judges (reviewers, verifier, QA) run on the same model, Sonnet. A judge that shares its builder's training tends to share its blind spots.

This change lets the verifier run on another model. The verifier is the agent that tries to refute each serious finding before it is confirmed. The user's choices:
- **opt-in, off by default:** a new key in `.claude/agentic.json`, `"verifier_escalation": true`;
- **the verifier only:** it already runs only for blocking findings, which contains the cost;
- **Opus:** the existing `escalation_model` constant (`opus`), the same model the last fix attempt uses.

The issue asked for usage data first: findings per seat, the share of fixes that pass the re-review, the cost of an Opus verifier. That data is not in this repository and was not measured. So the switch is off by default, and the run's record carries `verifier_model`. The receipt shows it, so runs with and without the switch can be compared before anyone turns it on for good.

Nothing changes for an agent's definition: the verifier keeps `model: sonnet` in its frontmatter, and `validate`'s model rule is untouched. The model travels per call, as the escalation does (`.claude/workflows/agentic-implement.js:641-644`, `.claude/bin/pipeline.py:343-345`).

## 2. Scope

### Included
- `checked_config` validates `verifier_escalation`; `pipeline-plan` gives `verifier_model`.
- Both engines pass `model` to the verifier's calls when `verifier_model` is set, and record it in the run.
- The receipt's metrics show `verifier_model`.
- A conformance scenario, the how-to config line, release 2.24.23.

### Excluded (non-goals)
- The reviewers, the Standards reviewer and QA (the user chose the verifier only).
- A model other than `escalation_model`, and another model family: Claude Code runs Claude models only.
- Turning it on by default.
- Gathering the usage data the issue asks for: that comes from real runs with the switch on and off.

## 3. Stack
Python 3.9+ (standard library only), and the Node.js the CI uses for `test_workflow.mjs`.

## 4. Repository structure
```
.claude/bin/launch.py                    WP-01  VERIFIER_ESCALATION_ERROR, checked_config, pipeline_plan
.claude/bin/pipeline.py                  WP-01  the verifier call passes model; run records verifier_model
.claude/workflows/agentic-implement.js   WP-01  the same
.claude/bin/receipt.py                   WP-01  metrics gain verifier_model
.claude/bin/conformance.json             WP-01  scenario "the verifier runs on the escalation model"
.claude/bin/test_pipeline.py             WP-01  summary and compared keys gain verifier_model
.claude/bin/test_workflow.mjs            WP-01  summary gains verifier_model
docs/how-to/README.md                    WP-02  the escalation config line names verifier_escalation
docs/how-it-works.md                     WP-02
.claude-plugin/plugin.json               WP-02  2.24.23
.claude/bin/upgrade.py                   WP-02  NOTES["2.24.23"]
.claude/flow-budget.json                 WP-02
.claude/bin/test_acceptance_v222.py      WP-02  its version pin
.claude/bin/test_cycle_v.py              AT
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| `checked_config` dies on a bad `escalation`; `pipeline_plan` gives `escalation_model` | `.claude/bin/launch.py:703-735` | `verifier_escalation` is checked the same way (a bool, default false), and the plan gains `"verifier_model": constants.get("escalation_model") if cfg.get("verifier_escalation") else None`, independent of `escalation` | read |
| The conformance summaries and compared keys | `.claude/bin/test_pipeline.py:158-187`, `.claude/bin/test_pipeline.py:241-245`, `.claude/bin/test_workflow.mjs:629-630` | Both gain `verifier_model` (`result.get("verifier_model")` / `result.verifier_model \|\| null`), compared like `relaunch` | read |
| The verifier's call, in each engine | `.claude/workflows/agentic-implement.js:972`, `.claude/bin/pipeline.py:508-509` | JS adds `model: plan.verifier_model` to the options (`report` drops a falsy model, `.claude/workflows/agentic-implement.js:443-449`); Python passes `model=self.plan.get("verifier_model")` to `self.call` (`.claude/bin/pipeline.py:129-141`) | read |
| The run record, initialised in each engine before the plan is read | `.claude/workflows/agentic-implement.js:441`, `.claude/bin/pipeline.py:72-76`; the plan is known non-null after `.claude/workflows/agentic-implement.js:933-935` and `.claude/bin/pipeline.py:231` (`plan = self.plan`) | `verifier_model: null` in the initial record (same line), set from the plan right after those lines, never before (the plan can be null there) | read |
| The receipt's metrics | `.claude/bin/receipt.py:45-55` | Gains `"verifier_model": result.get("verifier_model")` | read |
| The escalation scenario and its test | `.claude/bin/conformance.json:1441-1446`, `.claude/bin/test_fix_cycles.py:129-140`, `.claude/bin/test_fix_cycles.py:209-224` | The new scenario mirrors it with `"plan": {"verifier_model": "opus"}`; the summary's `models` lists `verifier:verify <file>#1=opus` | read |
| The how-to config line for `escalation` | `docs/how-to/README.md:167` | Extended on the same line: the how-to hub's length is pinned by its tests | read |

## 5. Data model
- `.claude/agentic.json`: `"verifier_escalation": false` (absent means false).
- The plan: `"verifier_model": "opus" | null`.
- The run record and the receipt's metrics: `"verifier_model": "opus" | null`.

## 6. Contracts between modules

```python
# .claude/bin/launch.py
VERIFIER_ESCALATION_ERROR = "agentic.json: verifier_escalation must be true or false"
# checked_config(): dies with it when cfg.get("verifier_escalation", False) is not a bool.
# pipeline_plan(): "verifier_model": constants.get("escalation_model") if cfg.get("verifier_escalation") else None
```

- Both engines: every verifier call passes `model=<plan's verifier_model>` when it is set, and no `model` otherwise. The prompt does not change.
- Both engines: `run["verifier_model"] = plan.get("verifier_model")` (JS `plan.verifier_model || null`) once the plan is read.
- `receipt.build_receipt(...)["metrics"]["verifier_model"]`: the record's value, `None` when absent.

## 7. Conventions
- Mirror each module's style.
- The same behaviour in both engines.
- Lines of at most 120 characters.
- Tests named `test_ac_00N_<behaviour>`.
- Archived by hand as `docs/architecture/0061-verifier-on-another-model.md`.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · The switch is off by default and checked (#192)
  - Scenario: a temporary repo (`test_agentic.Repo`) with `.claude/agentic.json`, as `.claude/bin/test_fix_cycles.py:209-224` builds it.
  - Action: `agentic.py pipeline-plan`.
  - Expected:
    - with `{}`, `verifier_model` is null;
    - with `{"verifier_escalation": true}`, it is `opus`, also with `"escalation": false`;
    - with `{"verifier_escalation": "yes"}`, exit 1 and the message `VERIFIER_ESCALATION_ERROR`.
  - Must not: change `escalation_model`.
  - Check: `test_cycle_v.py`. It fails on `main`, where the plan has no `verifier_model`.
  - WP: WP-01

- AC-002 · The verifier runs on that model, in both engines, and the record says so (#192)
  - Scenario: the conformance scenario `the verifier runs on the escalation model`: `the last fix attempt escalates` with `"plan": {"escalation_model": "opus", "max_fix_cycles": 2, "verifier_model": "opus"}` (a scenario's plan is merged over the base plan, which has no `escalation_model`).
  - Expected:
    - both engines agree (`test_pipeline.py`'s comparison);
    - `models` holds an entry starting `verifier:verify ` and ending `=opus`;
    - the verifier's prompts equal those of `the last fix attempt escalates`;
    - both engines' summaries have `verifier_model` `opus`, and `null` in `the last fix attempt escalates`;
    - `receipt.build_receipt({"verifier_model": "opus"})["metrics"]["verifier_model"]` is `opus`.
  - Must not:
    - pass a model to the verifier when `verifier_model` is null;
    - change the agents' frontmatter (`verifier.md` keeps `model: sonnet`).
  - Check: `test_cycle_v.py`.
  - WP: WP-01

- AC-003 · Docs and release 2.24.23
  - Expected:
    - the version is at least 2.24.23;
    - `NOTES["2.24.23"]` sits directly before `"2.24.22"` and names `192`;
    - `docs/how-to/README.md` holds `verifier_escalation` on the line that names `escalation`;
    - `docs/how-it-works.md` holds `verifier_escalation` and does not hold `2.24.23`;
    - no `plugin[` line in `test_acceptance_v222.py` names `2.24.22`;
    - `quality` exits 0.
  - Must not: add a line to `docs/how-to/README.md`.
  - Check: `test_cycle_v.py`, skipped outside the flow's repo.
  - WP: WP-02

### Work packages

#### WP-01 · The switch, the verifier's model and the record

- Wave: 1.
- Files:
  - `.claude/bin/launch.py`;
  - `.claude/bin/pipeline.py`;
  - `.claude/workflows/agentic-implement.js`;
  - `.claude/bin/receipt.py`;
  - `.claude/bin/conformance.json`;
  - `.claude/bin/test_pipeline.py`;
  - `.claude/bin/test_workflow.mjs`.
- ACs: AC-001, AC-002.
- Patterns to mirror: `.claude/bin/launch.py:703-735`, `.claude/bin/conformance.json:1441-1446`.
- Gotchas:
  - The JS file has 1287 lines against a limit of 1290 (3 left) and no room for a new long line. The verifier call (line 972) and the run record (line 441) are already long: change them in place. The one new line, setting `run.verifier_model` after the plan, must stay under 120 characters.
  - `Pipeline.judge` may be at most 73 lines (`.claude/quality-baseline.json`). The verifier call sits in the review code, not in `judge`.
  - The summaries in `test_pipeline.py` and `test_workflow.mjs` already compare `models`; they gain `verifier_model`.
  - At `pipeline.py:508-509`, put `model=self.plan.get("verifier_model")` on a new line: appended, it passes 120.
- Validation:
  - `node .claude/bin/test_workflow.mjs`;
  - `python3 -m unittest discover -s .claude/bin -p test_pipeline.py`;
  - `python3 -m unittest discover -s .claude/bin -p test_cycle_v.py -k ac_001 -k ac_002`.

#### WP-02 · Docs and release 2.24.23

- Wave: 2.
- Files:
  - `docs/how-to/README.md`;
  - `docs/how-it-works.md`;
  - `.claude-plugin/plugin.json`;
  - `.claude/bin/upgrade.py`;
  - `.claude/flow-budget.json`;
  - `.claude/bin/test_acceptance_v222.py`.
- ACs: AC-003.
- Patterns to mirror: `.claude/bin/upgrade.py:156-161`.
- `docs/how-it-works.md`: one sentence after the escalation sentence of the fix-cycle paragraph (`docs/how-it-works.md:155`). It says that `verifier_escalation: true` in `.claude/agentic.json` runs the verifier on the escalation model (Opus), the one the last fix attempt uses, and that the result and the receipt record it.
- `.claude/flow-budget.json`: `code_lines` and `prompt_bytes` from `test_lean.code_lines(ROOT)` and `test_lean.prompt_bytes(ROOT)` after WP-01 and after this package's own `upgrade.py` edit (it is counted), with a `why` naming 2.24.23 and issue 192.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_lean.py`, and `python3 -m unittest discover -s .claude/bin -p test_cycle_v.py -k ac_003`.

```json wp-manifest
{
  "maintainer": true,
  "stack": ["python", "typescript"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(node .claude/bin/test_workflow.mjs)", "Bash(python3 .claude/bin/agentic.py quality)"],
  "acceptance": {"files": [".claude/bin/test_cycle_v.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_v.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": ["docs/assets/"], "codemap": null},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [], "files": [".claude/bin/launch.py", ".claude/bin/pipeline.py", ".claude/workflows/agentic-implement.js", ".claude/bin/receipt.py", ".claude/bin/conformance.json", ".claude/bin/test_pipeline.py", ".claude/bin/test_workflow.mjs"],
     "acs": ["AC-001", "AC-002"], "mirror": [".claude/bin/launch.py:703-735", ".claude/bin/conformance.json:1441-1446"]},
    {"id": "WP-02", "wave": 2, "depends_on": ["WP-01"], "files": ["docs/how-to/README.md", "docs/how-it-works.md", ".claude-plugin/plugin.json", ".claude/bin/upgrade.py", ".claude/flow-budget.json", ".claude/bin/test_acceptance_v222.py"],
     "acs": ["AC-003"], "mirror": [".claude/bin/upgrade.py:156-161"]}
  ]
}
```

## 9. Test strategy
A temporary repo for the config and the plan, one conformance scenario run on both engines, the receipt as a pure function, and the release checks. `test_cycle_v.py` is written first. The plan is executed by hand.

## 10. Decisions

| Decision | Discarded | Why |
|---|---|---|
| Opt-in, off by default (user's choice) | Always on | No data on cost or benefit yet |
| The verifier only (user's choice) | The reviewer, or QA | It already runs only for blocking findings, which bounds the cost; it is the "standalone skeptic" |
| `escalation_model` (opus) (user's choice) | A free model value | One model constant to keep; another family is not available in Claude Code |
| Independent of `escalation` | Tied to it | Turning off the fixes' escalation should not silently turn off the skeptic, nor the reverse |
| The model per call | `model: opus` in `verifier.md` | The frontmatter rule of `validate` stays intact, and the switch stays a config choice |
| Record `verifier_model` in the result and the receipt | Nothing | The issue's evidence comes from comparing runs |
| Version 2.24.23 | 2.25.0 | Additive and off by default |

## 11. Risks and open questions
- Cost: each verifier call on Opus costs more than on Sonnet. Not measured; the receipt's `tokens` of runs with and without the switch will show it.
- Whether an Opus verifier refutes more or fewer findings is the open question of the issue; this change only makes it measurable.
- Rollback: set `verifier_escalation` to false, or install 2.24.22.

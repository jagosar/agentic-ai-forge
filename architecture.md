# Architecture: the rest of lot 270: lint and port warnings, usage in workflow mode, QA gaps with evidence (issues 264, 266, 268, 269; agentic-flow 2.30.0)
Type: change · Size: standard

Executed by hand by the maintainer, tests first (`test_cycle_zt.py` .. `test_cycle_zw.py` failed on main 0976f55); this plan records it for the independent review.

## 1. Goal

Four findings of xmm-next cycle 40 (2.28.1), as one release:
- **#264:** golangci-lint in the MR pipeline blocked twice after a green run; verify had no lint phase. `validate` now warns when the repository configures a linter and `verify.lint` is empty, quoting the linter's command from a CI file when one runs it.
- **#266:** a package owning one new test file ported a large legacy file into it and hit the 800-line limit, with no other file to split into. `validate` now warns when a package's only file is a new test file and it mirrors a file over the line limit.
- **#268:** workflow mode recorded no per-agent usage, and a stopped run lost its tokens. `save-result --run` now appends each agent's usage to `usage.jsonl` with the run id (once per run), `agentic.py usage --run` does it for a run stopped without a result, and `stats` sums tokens per run.
- **#269:** QA reported a gap that did not exist. Each QA gap now carries the evidence QA checked; the receipt lists the gaps without it as unverified.

## 2. Scope

### Included
- `lint_scan.py` (new), `units_scan.port_warnings`, `workflow_usage.record_usage` and `usage_by_run`, `agentic.py` (validate's warnings, `usage`, `stats`, save-result), `receipt._unverified_gaps`, the QA schema (JS and spec) and `qa.md`, docs, notes, 2.30.0, the installer list, the command count.

### Excluded (non-goals)
- Running the CI's lint command, or comparing an existing `verify.lint` with CI's.
- Linter settings inside `pyproject.toml` (`[tool.ruff]`) or `package.json` (`eslintConfig`): only dedicated config files are detected.
- Cost in dollars for workflow runs (Claude Code's files carry tokens, not prices).
- Incremental usage written by the workflow while it runs (the user chose save-result plus `usage --run`).

## 3. Stack
Python 3.9+ (standard library, no annotations: the flow's style wins over `.claude/rules/agentic/python.md`) and Node for the workflow.

## 4. Repository structure
```
.claude/bin/lint_scan.py              WP-01  new: lint_warnings
.claude/bin/units_scan.py             WP-01  port_warnings
.claude/bin/workflow_usage.py         WP-01  record_usage, usage_by_run
.claude/bin/agentic.py                WP-01  validate prints both warnings; usage; stats; save-result records usage
.claude/bin/receipt.py                WP-01  risks.qa_gaps_unverified
.claude/bin/installer.py              WP-01  INSTALL_BIN gains lint_scan
.claude/bin/test_definitions.py       WP-01  46 commands
.claude/workflows/agentic-implement.js   WP-01  QA gaps: {gap, evidence}
.claude/workflows/pipeline-spec.json     WP-01  the same
.claude/agents/qa.md                  WP-01  the gaps rule
docs/how-it-works.md                  WP-01
.claude/commands/implement.md         WP-01
.claude/bin/upgrade_notes.py          WP-01  NOTES["2.30.0"]
.claude-plugin/plugin.json            WP-01  2.30.0
.claude/flow-budget.json              WP-01
.claude/bin/test_cycle_zt.py .. test_cycle_zw.py   AT
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| A scan module | `.claude/bin/units_scan.py:1-12` | Imports core and the standard library | read |
| validate's warnings | `.claude/bin/agentic.py:226-250` | One list printed as `warning:` lines | read |
| Workflow usage | `.claude/bin/workflow_usage.py:1-115` | `usage_for(run_id)` → (usage, reason) | read |
| usage.jsonl | `.claude/bin/core.py:455-470`, `.claude/bin/launch.py:265-268` | Locked append; the fallback writes one line per agent | read |
| The QA schema | `.claude/workflows/agentic-implement.js:83-95` | Mirrors `pipeline-spec.json` (`test_workflow.mjs` checks) | read |
| The receipt | `.claude/bin/receipt.py:60-100` | `risks` dict, never raises | read |

## 6. Contracts between modules

```python
lint_scan.lint_warnings(manifest, files=None)   # [] with verify.lint or no config; else one warning
units_scan.port_warnings(manifest)              # one warning per package: one new test file, a mirror over the limit
workflow_usage.record_usage(found, run_id)      # lines written to usage.jsonl, 0 when the run is already there or the
                                                # file cannot be used; checked and written under one lock; never raises
workflow_usage.usage_by_run(records)            # {run id: token totals}
# agentic.py usage --run RUN_ID: prints {"run", "total", "agents", "recorded", "missing"}; unknown run → exit 1
# QA gap: {"gap": str, "evidence": str or null}; receipt.risks.qa_gaps_unverified: gaps without evidence (old string
# gaps included)
```

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · Lint config without a lint phase warns, naming CI's command
  - Expected: `svc/.golangci.yml` and no `verify.lint` → one warning naming it; with `.gitlab-ci.yml` running `golangci-lint run --new-from-merge-base=origin/main ./...`, the warning quotes that line and the file.
  - Must not: warn with `verify.lint` set, or with no config.
  - Check: `test_cycle_zt.py`. Fails before the change.
  - WP: WP-01
- AC-002 · Other linters
  - Expected: ESLint, Ruff, RuboCop and SwiftLint configs warn too.
  - Check: `test_cycle_zt.py`.
  - WP: WP-01
- AC-003 · Note
  - Expected: `NOTES["2.30.0"]` names 264, 266, 268, 269.
  - Check: `test_cycle_zt.py`, `test_cycle_zw.py`.
  - WP: WP-01
- AC-004 · The port warning
  - Expected: one new test file mirroring a 900-line file warns `(900 lines, over the 800-line limit)`; a short mirror, two files, or a non-test file do not.
  - Check: `test_cycle_zu.py`.
  - WP: WP-01
- AC-005 · Usage in workflow mode
  - Expected: `save-result --run` writes one line per agent with `run`; `usage --run` twice writes them once; `stats.usage_by_run[run].output` is 950 in the fixture; an unknown run exits 1 with the reason.
  - Must not: record a run twice; let a damaged usage.jsonl stop save-result or stats.
  - Check: `test_cycle_zv.py`.
  - WP: WP-01
- AC-006 · QA gaps
  - Expected: gaps with null or blank evidence, and old string gaps, are in `qa_gaps_unverified`; the schema requires `gap` and `evidence`.
  - Check: `test_cycle_zw.py`.
  - WP: WP-01
- AC-007 · Prompts and docs
  - Expected: qa.md's `gaps` rule says unverified; how-it-works names `verify.lint`, `agentic.py usage --run`, `qa_gaps_unverified` and the port warning.
  - Check: `test_cycle_zw.py`.
  - WP: WP-01

### Work packages

#### WP-01 · The four changes
- Wave: 1. Files: section 4. ACs: all.
- Patterns to mirror: `.claude/bin/units_scan.py:1-12`.
- Validation: `python3 -m unittest discover -s .claude/bin -p "test_cycle_z[t-w].py"`; the whole suite.

```json wp-manifest
{
  "maintainer": true,
  "flow_version": "2.30.0",
  "stack": ["python", "typescript"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(node .claude/bin/test_workflow.mjs)"],
  "acceptance": {"files": [".claude/bin/test_cycle_zt.py", ".claude/bin/test_cycle_zu.py", ".claude/bin/test_cycle_zv.py", ".claude/bin/test_cycle_zw.py"], "command": "python3 -m unittest discover -s .claude/bin -p \"test_cycle_z[t-w].py\""},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": ["docs/assets/"], "codemap": null},
  "pins": {"untouched": [{"file": "acceptance/test_docs.py", "reason": "it checks only that README links docs/how-it-works.md, which stays"}, {"file": "bench/acceptance/test_acceptance_bench.py", "reason": "it reads the version from plugin.json, whatever it is"}, {"file": "bench/test_bench.py", "reason": "it writes its own plugin.json in a temp dir"}]},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [],
     "files": [".claude/bin/lint_scan.py", ".claude/bin/units_scan.py", ".claude/bin/workflow_usage.py", ".claude/bin/agentic.py", ".claude/bin/receipt.py", ".claude/bin/installer.py", ".claude/bin/test_definitions.py", ".claude/workflows/agentic-implement.js", ".claude/workflows/pipeline-spec.json", ".claude/agents/qa.md", "docs/how-it-works.md", ".claude/commands/implement.md", ".claude/bin/upgrade_notes.py", ".claude-plugin/plugin.json", ".claude/flow-budget.json"],
     "acs": ["AC-001", "AC-002", "AC-003", "AC-004", "AC-005", "AC-006", "AC-007"], "mirror": [".claude/bin/units_scan.py:1-12"]}
  ]
}
```

## 10. Decisions

| Decision | Discarded | Why |
|---|---|---|
| One release for the four (user) | One per issue | Fewer releases to install in xmm-next |
| Usage from save-result and `usage --run` (user) | Incremental from the workflow | Uses files Claude Code already writes; no gatekeeper calls added |
| Gaps without evidence are unverified (user) | A prompt rule only | The receipt can tell them apart, as reviewer findings already are |
| Lint and port checks are warnings | Errors | Both depend on intent (a project may lint in CI only; a port may be planned) |

## 11. Risks and open questions
- A linter config inside a vendored folder warns too; `source_files` already skips dependency folders.
- Claude Code's workflow files are undocumented (design 0027): when they move, `usage --run` says why and records nothing.
- Rollback: install 2.29.2; the `run` field it leaves in usage.jsonl lines is ignored by older code.

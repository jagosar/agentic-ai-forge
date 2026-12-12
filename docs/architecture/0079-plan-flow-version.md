# Architecture: a plan records the flow version that wrote it, and a validate rule newer than the plan only warns (issue 259; agentic-flow 2.28.1)
Type: fix · Size: standard

## 1. Goal

2.28.0 added the pins scan (#242) as a `validate` error. A plan approved under an earlier version (xmm-next's cycle 38 plan, design 0062) now fails `validate` with 4 `pins:` errors, so the post-install check of the 2.28.0 upgrade reports `FAILED` and every `/implement` on that plan is refused, although the plan did not change. After this change:
- The manifest takes an optional `flow_version` (`"2.28.1"`): the flow version `/architect` wrote the plan with. `agentic.py stack`, which the architect already runs, prints it, and `architect.md` says to copy it.
- `plan_rules.RULES_SINCE = {"pins": "2.28.0"}` dates each rule that can turn an existing plan invalid. A plan whose `flow_version` is older than a rule's version, or that has no `flow_version` (every plan written before this change), gets that rule's findings as **warnings**, not errors.
- A plan without `flow_version` also gets one warning saying so, so a new plan that forgot the key is visible.
- A `flow_version` that is not a version (`x.y.z`) is an error.

Hypotheses:
1. The pins errors come from a rule newer than the plan: confirmed, `pins_errors` (`pins_scan.py:80-93`) reports every hit whatever wrote the plan.
2. Nothing in a plan says which version wrote it: confirmed, no manifest key holds it.
3. The installer's post-install `validate` turns that into `FAILED`: confirmed, `installer.py:285-290`.

Reproduction: a `Repo` with a package owning `docs/guide.md` and an unowned `tests/test_docs.py` that reads it; no `flow_version`. `agentic.py validate` exits 1 with `pins: tests/test_docs.py names docs/guide.md …`.

## 2. Scope

### Included
- A new module `plan_rules.py` (`RULES_SINCE`, `written_before`, `version_errors`, `plan_rule_warnings`).
- `pins_scan.pins_errors` returns `[]` for a plan written before the pins rule; `manifest_check.validate` adds `version_errors`; `cmd_validate` prints `plan_rule_warnings`; `cmd_stack` prints `flow_version`.
- `architect.md` (the `flow_version` field and the stack step), the installer's list, `plugin.json` 2.28.1, a 2.28.1 note, the budget.
- The old tests that assume a pins error without `flow_version`: `test_cycle_zf.py` gets `flow_version` in its `validate` helper.

### Excluded (non-goals)
- Migrating plans (adding `pins.untouched` on upgrade).
- Dating the rules that came before 2.28.0.
- `validate` writing to `architecture.md`.

## 3. Stack
Python 3.9+ (standard library, no annotations: the flow's code has none, against `.claude/rules/agentic/python.md`; the plan wins).

## 4. Repository structure
```
.claude/bin/plan_rules.py          WP-01  new
.claude/bin/pins_scan.py           WP-01  pins_errors skips an older plan; re-exports version_errors
.claude/bin/manifest_check.py      WP-01  validate adds version_errors (no new line: the file is at 799)
.claude/bin/agentic.py             WP-01  cmd_validate prints plan_rule_warnings; cmd_stack prints flow_version
.claude/bin/installer.py           WP-01  INSTALL_BIN gains plan_rules
.claude/bin/test_cycle_zf.py       WP-01  its validate helper states flow_version "2.28.0"
.claude/bin/test_definitions.py    WP-02  MANIFEST_FIELDS gains flow_version
.claude/commands/architect.md      WP-02  the field, the stack step and the manifest example
.claude-plugin/plugin.json         WP-02  2.28.1
.claude/bin/upgrade.py             WP-02  NOTES["2.28.1"]
.claude/flow-budget.json           WP-02
.claude/bin/test_cycle_zm.py       AT
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| The pins errors | `.claude/bin/pins_scan.py:80-93` | One error per unowned, undeclared hit | read |
| Where validate calls them | `.claude/bin/manifest_check.py:23`, `.claude/bin/manifest_check.py:101` | `pins_shape_errors(manifest) + (pins_errors(manifest) if references else [])`; 799 of 800 lines | read |
| Version parsing | `.claude/bin/upgrade.py:686-692` | `version_key("2.28.0")` → `(2, 28, 0)`; None for a non-version | read |
| The installed version | `.claude/bin/installer.py:46-50` | `flow_version()` reads `plugin.json`; already imported in `.claude/bin/agentic.py:128` | read |
| validate's warnings | `.claude/bin/agentic.py:224-236` | Add `+ plan_rule_warnings(manifest)` | read |
| stack | `.claude/bin/agentic.py:428-431` | Add `"flow_version": flow_version()` to the JSON | read |
| A scan module | `.claude/bin/units_scan.py:1-12` | Docstring naming the design; imports only core, upgrade and the standard library | read |
| Old tests | `.claude/bin/test_cycle_zf.py:93-125` | The `validate` helper expects pins errors: give it `flow_version="2.28.0"` | read |
| Field docs | `.claude/commands/architect.md:215`, `.claude/commands/architect.md:233`, `.claude/commands/architect.md:65` | One bullet per field; the stack step | read |
| Documented fields | `.claude/bin/test_definitions.py:48-51` | Every field must appear in architect.md | read |
| The installer's check | `.claude/bin/installer.py:285-290` | Unchanged: it passes once validate exits 0 | read |
| Release notes | `.claude/bin/upgrade.py:155-166` | 800 lines: make room by tightening the 2.28.0 notes | read |

## 5. Data model
`"flow_version": "2.28.1"` (optional, a string `version_key` parses).

## 6. Contracts between modules

```python
# .claude/bin/plan_rules.py
RULES_SINCE = {"pins": "2.28.0"}
NO_VERSION = ("the plan has no flow_version: rules added since it was written only warn; /architect writes it from "
              "`agentic.py stack`")

def written_before(manifest, rule):  # -> bool
    """True when the plan's flow_version is missing, or older than RULES_SINCE[rule]."""

def version_errors(manifest):  # -> list of str
    """["flow_version: must be a version such as 2.28.1."] when the key is present and version_key gives None."""

# plan_rules imports only upgrade; pins_scan imports plan_rules (one way). A flow_version that is not a string version
# is not older (version_errors refuses it, so the rule keeps its errors).
# .claude/bin/pins_scan.py
def plan_rule_warnings(manifest):  # -> list of str
    """[NO_VERSION] when the key is missing, plus, for a plan written before the pins rule, each pins error text
    prefixed: f"written before {RULES_SINCE['pins']} (a warning for this plan): " + error."""

# .claude/bin/pins_scan.py
def pins_errors(manifest):  # [] when written_before(manifest, "pins"); otherwise as today
def pins_hit_lines(manifest):  # the error texts of today's pins_errors, whatever version wrote the plan
```

## 7. Conventions
- Mirror the modules' style; lines ≤120, functions ≤60, files ≤800.
- Tests named `test_ac_00N_<behaviour>`.
- On `fix/259-plan-flow-version`; archived as `docs/architecture/0079-plan-flow-version.md`.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · A plan written before the pins rule gets its hits as warnings
  - Scenario: the reproduction of section 1.
  - Expected: with no `flow_version`, `validate` exits 0 and prints `warning: ` lines holding the `pins:` hit and `written before 2.28.0`, and one holding `has no flow_version`; with `"flow_version": "2.27.5"`, exit 0 and the pins warning, no `has no flow_version`.
  - Must not: refuse the plan; hide the hit.
  - Check: `test_cycle_zm.py`. Fails before the change.
  - WP: WP-01

- AC-002 · A plan written with the rule keeps the error
  - Expected: `"flow_version": "2.28.0"` or `"2.28.1"` → exit 1 with the `pins:` error; `"flow_version": "next"` → exit 1 with `flow_version: must be a version`.
  - Must not: warn `has no flow_version`.
  - Check: `test_cycle_zm.py`; `test_cycle_zf.py` (updated) stays green.
  - WP: WP-01

- AC-003 · stack prints the version and the architect writes it
  - Expected: `agentic.py stack` JSON has `flow_version` equal to `plugin.json`'s version; `architect.md` documents `flow_version` and its stack step says to copy it; `MANIFEST_FIELDS` holds it; `plan_rules` is in `INSTALL_BIN`.
  - Check: `test_cycle_zm.py` (docs parts skipped outside the flow's repo); `test_definitions.py`.
  - WP: WP-01 (stack, installer), WP-02 (docs)

- AC-004 · Release 2.28.1
  - Expected: `plugin.json` is `2.28.1`; `NOTES["2.28.1"]` names 259 and `flow_version`; `NOTES["2.28.0"]` keeps 239-242, 249, 252, 255, 256.
  - Must not: drop older notes.
  - Check: `test_cycle_zm.py`; `test_releases.py`.
  - WP: WP-02

### Work packages

#### WP-01 · The rule dates

- Wave: 1. Files: `plan_rules.py`, `pins_scan.py`, `manifest_check.py`, `agentic.py`, `installer.py`, `test_cycle_zf.py`. ACs: AC-001, AC-002, AC-003.
- Patterns to mirror: `.claude/bin/units_scan.py:1-12`, `.claude/bin/pins_scan.py:80-93`.
- Gotchas: `from upgrade import version_key`; manifest_check at 799 lines: change line 23's import and line 101 only; the warnings recompute the hits only for an older plan.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_cycle_zm.py -k ac_001 -k ac_002 -k ac_003`; `python3 -m unittest discover -s .claude/bin -p test_cycle_zf.py`; `python3 -m unittest discover -s .claude/bin -p test_install.py`.

#### WP-02 · Docs and release

- Wave: 2 (the budget counts WP-01's code). Files: `test_definitions.py`, `architect.md`, `plugin.json`, `upgrade.py`, `flow-budget.json`. ACs: AC-003, AC-004.
- Patterns to mirror: `.claude/commands/architect.md:233`, `.claude/bin/upgrade.py:155-166`.
- Gotchas: upgrade.py at 800 lines; budget from `test_lean.py`, `why` "2.28.1: design 0079 (issue 259) …".
- Validation: `python3 -m unittest discover -s .claude/bin -p test_definitions.py`; `python3 -m unittest discover -s .claude/bin -p test_lean.py`; `python3 -m unittest discover -s .claude/bin -p test_releases.py`.

```json wp-manifest
{
  "maintainer": true,
  "flow_version": "2.28.1",
  "stack": ["python"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(python3 .claude/bin/agentic.py quality)"],
  "acceptance": {"files": [".claude/bin/test_cycle_zm.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_zm.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": ["docs/assets/"], "codemap": null},
  "pins": {"untouched": [{"file": "bench/acceptance/test_acceptance_bench.py", "reason": "it reads the version from plugin.json, whatever it is"}, {"file": "bench/test_bench.py", "reason": "it writes its own plugin.json in a temp dir"}]},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [],
     "files": [".claude/bin/plan_rules.py", ".claude/bin/pins_scan.py", ".claude/bin/manifest_check.py", ".claude/bin/agentic.py", ".claude/bin/installer.py", ".claude/bin/test_cycle_zf.py"],
     "acs": ["AC-001", "AC-002", "AC-003"], "mirror": [".claude/bin/units_scan.py:1-12", ".claude/bin/pins_scan.py:80-93"]},
    {"id": "WP-02", "wave": 2, "depends_on": ["WP-01"],
     "files": [".claude/bin/test_definitions.py", ".claude/commands/architect.md", ".claude-plugin/plugin.json", ".claude/bin/upgrade.py", ".claude/flow-budget.json"],
     "acs": ["AC-003", "AC-004"], "mirror": [".claude/commands/architect.md:233", ".claude/bin/upgrade.py:155-166"]}
  ]
}
```

## 9. Test strategy
- `test_cycle_zm.py` first: `Repo` validate runs as in `test_cycle_zf.py`, the stack output, the docs and notes.
- Executed by hand by the maintainer.

## 10. Decisions

| Decision | Discarded | Why |
|---|---|---|
| Dated rules: an older plan gets warnings (user) | Migrate plans on upgrade; only a note | No edit to an approved plan, and it covers future rules too |
| No `flow_version` counts as old, with a warning (user) | Errors | Every plan before this change has none; the warning shows a new plan that forgot it |
| `stack` prints the version for the architect (user) | validate writes it | validate never edits the plan |
| Only `pins` is dated | Date older rules | Only rules newer than existing plans break them; earlier ones already held when those plans were approved |

## 11. Risks and open questions
- A new plan that omits `flow_version` loses the pins error (warning only); the `has no flow_version` warning and the plan-reviewer show it.
- `stack` prints `dev` in a clone without `plugin.json`; a plan that copies it gets the `flow_version` error and the architect writes the real version.
- Rollback: install 2.28.0 (plans written before it fail validate again).

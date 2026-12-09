# Architecture: fix cycles verify only what they touched, and a full verify confirms every green (issue 167; agentic-flow 2.26.0)
Type: change · Size: large

## 1. Goal

Today every fix cycle re-runs the whole verification: the whole `tests` command and the whole acceptance command. That happens even when the fix touched one package. In the xmm-test-tool retro, verification took 64 % of a 62-minute run.

After this change, a project that declares `scoped_tests` in its manifest gets, in a fix cycle that follows a **failed verification**, a **scoped verify**:
- the `tests` phase runs `scoped_tests` with `{files}` replaced by the test files of the packages being fixed, plus the test files the last verification's failing lines name;
- the acceptance phase runs `acceptance.files_command` on this run's acceptance files, so the older acceptance tests stay out of the iterations;
- build, types, lint, security and quality run as today.

When a scoped verify passes, a **full verify** runs at once, so the review always starts from a fully verified tree. Fix cycles that follow review or QA defects keep the full verify, as today. A project without `scoped_tests` behaves exactly as today, and so do the 125 existing conformance scenarios.

The user chose the following:
- the flow selects the tests and passes them to the project's command;
- the full verify runs when the scoped one goes green;
- older acceptance tests run only in full verifies.

Reproduction: on `main` (2.25.0), a conformance run where verification fails on WP-01 and the fix succeeds sends `verify` twice, both full. The gates hold no scoped command.

## 2. Scope

### Included
- Manifest: a top-level `scoped_tests` key, validated like `acceptance.files_command`.
- `pipeline-plan`: `verify_scoped`.
- `agentic.py verify --scope WP...`, `verification.scoped_selection`, and the scope in verify's JSON.
- Both engines:
  - the post-fix verify of a verification-driven fix cycle is scoped;
  - a green scoped verify is confirmed by a full one;
  - a scoped failure that QA's triage clears is confirmed by a full one too.
- The test worlds match `verify` by its first word.
- Conformance scenarios, the `architect.md` manifest bullet, `how-it-works.md`, and release 2.26.0.

### Excluded (non-goals)
- Coverage-based selection (`pytest --testmon` and the like). A project may put such a tool in `scoped_tests`, but the flow still passes `{files}`.
- Scoping the post-fix verify of fix cycles that follow review or QA defects.
- Changing `baseline`, the stop gate or the QA test repair's verify.
- The flow's own suite (#224).

## 3. Stack
Python 3.9+ (standard library only), and the Node.js the CI uses for `test_workflow.mjs`.

## 4. Repository structure
```
.claude/bin/verification.py              WP-01  verify(scope=), scoped_selection, the scoped tests and acceptance argv
.claude/bin/agentic.py                   WP-01  cmd_verify parses --scope
.claude/bin/manifest_check.py            WP-01  scoped_tests_errors in validate
.claude/bin/launch.py                    WP-01  pipeline-plan gains verify_scoped
.claude/bin/test_definitions.py          WP-01  MANIFEST_FIELDS gains scoped_tests
.claude/commands/architect.md            WP-01  the scoped_tests bullet
.claude/bin/pipeline.py                  WP-02  run_waves' verify goes through verify_tail; failed_verification sets the scope
.claude/bin/pipeline_repair.py           WP-02  verify_tail
.claude/workflows/agentic-implement.js   WP-02  the same in the native engine
.claude/bin/conformance.json             WP-02  three scenarios
.claude/bin/test_pipeline.py             WP-02  the world matches verify by its first word
.claude/bin/test_workflow.mjs            WP-02  the same
docs/how-it-works.md                     WP-03
.claude-plugin/plugin.json               WP-03  2.26.0
.claude/bin/upgrade.py                   WP-03  NOTES["2.26.0"]
.claude/flow-budget.json                 WP-03
.claude/bin/test_acceptance_v222.py      WP-03  its version pin
.claude/bin/test_cycle_x.py              AT
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| `cmd_verify` ignores its arguments | `.claude/bin/agentic.py:274-275` | Parses `--scope WP...`; an unknown package id or a missing id after `--scope` dies with exit 1 | read |
| `verify(manifest)`, `run_phases` and `acceptance_phase` | `.claude/bin/verification.py:398-433`, `.claude/bin/verification.py:608-640` | `verify(manifest, scope=None)`; `run_phases` gains `overrides=None` (`{"tests": argv}`); `acceptance_phase` gains `argv=None` | read |
| `acceptance_argv(manifest, files)` puts the files in place of `{files}`, each as its own argument | `.claude/bin/verification.py:168-176` | The scoped tests argv is built the same way from `scoped_tests` | read |
| `run_files(manifest)`: this run's acceptance files, or `[]` for another plan; `stage` imports `verification`, so the import is lazy | `.claude/bin/stage.py:312-318` | The scoped acceptance uses `files_command` with these files, else the whole command | read |
| `TEST_PATH_RE` and `source_files()` | `.claude/bin/core.py:134-135`, `.claude/bin/core.py:355-365` | A package's test files are the `source_files()` its `files` own that match `TEST_PATH_RE` | read |
| `files_command_errors`: `{files}` once, as its own token, not first, not open-ended | `.claude/bin/manifest_check.py:205-224` | `scoped_tests_errors` mirrors it for the top-level key; `validate` adds it (`.claude/bin/manifest_check.py:96-99`) | read |
| Every reader of `manifest["verify"]` expects phases only | `.claude/bin/brief.py:100`, `.claude/bin/installer.py:125`, `.claude/bin/launch.py:728`, `.claude/bin/manifest_check.py:311-324` | That is why the key is top-level and not `verify.scoped`: none of them changes | read |
| The plan JSON | `.claude/bin/launch.py:722-744` | Gains `"verify_scoped": bool(manifest.get("scoped_tests"))` | read |
| `runWaves` / `run_waves` send `WAVE_TAIL` after the last wave, also in a fix cycle | `.claude/workflows/agentic-implement.js:697-731`, `.claude/bin/pipeline.py:372-412` | Both `seq(WAVE_TAIL, 'verify')` become `verifyTail()` / `self.verify_tail()`; no new lines there | read |
| `failedVerification` / `failed_verification`: triage, owners, fix cycle | `.claude/workflows/agentic-implement.js:1196-1230`, `.claude/bin/pipeline.py:621-652` | Before its `fixCycle(eligible, false)`, it sets the scope to the eligible packages; its `all_cleared` branch confirms a scoped failure with a full verify | read |
| The test worlds match `verify` exactly | `.claude/bin/test_pipeline.py:59-68`, `.claude/bin/test_workflow.mjs:35`, `.claude/bin/test_workflow.mjs:559` | Match by the first word, so `verify --scope ...` takes the same answers | read |
| `suite_steps` counts `c == "verify"` | `.claude/bin/test_faster_runs.py:375-390` | Unchanged: a scoped verify is not a whole-suite step | read |
| Line budgets: the JS file at 1350 of 1350; `pipeline.py` 780 of 800; `Pipeline.judge` 72 of 73 lines | `.claude/quality-baseline.json:54-57`, `.claude/quality-baseline.json:104-107` | The maintainer raises the JS file's stored lines to 1340 by hand before WP-02 (section 10); `judge` and `runAfterPlan` do not change | read |

## 5. Data model

```text
manifest: "scoped_tests": "python3 -m pytest -q {files}"      (optional, top level)
plan: "verify_scoped": true | false
verify's JSON: "scope": null | {"wps": ["WP-01"], "tests": ["tests/test_a.py"], "acceptance": ["acceptance/test_x.py"]}
a phase that ran scoped: "scoped": true
```

## 6. Contracts between modules

```python
# .claude/bin/verification.py
def scoped_selection(manifest, wps, previous=None):
    """(tests, acceptance) for a scoped verify. tests: sorted, each once:
       - the files of source_files() that a file pattern of one of `wps` owns and that match TEST_PATH_RE;
       - the paths (FINDING_PATH_RE, root prefix removed, backslashes as /) that match TEST_PATH_RE, exist and
         lie in no acceptance or QA zone, found in the `tests` phase of `previous` (its new_failures, else its
         failing_lines; other phases are not read): the last verify's JSON, read from
         .claude/state/runs/verify.json when None, {} when it cannot be read.
       acceptance: stage.run_files(manifest) when acceptance.files_command is set, else [] (imported lazily)."""
def verify(manifest, scope=None):
    """scope: package ids, or None for a full verify. With scope and manifest["scoped_tests"]:
       - the tests phase runs scoped_tests with {files} = the tests of scoped_selection (when that list is empty, the
         whole tests command runs, unchanged), and the phase gets "scoped": True;
       - the acceptance phase runs acceptance_argv(manifest, acceptance files) when that list is not empty (marked
         "scoped": True), else the whole command;
       - the JSON gains "scope": {"wps" (sorted, unique), "tests", "acceptance"}.
       Without scope, or without scoped_tests: as today, with "scope": None.
       A scoped run records the ledger stage "verification" as "OK (scoped)" or "REVIEW (scoped): <phases>".
       The baseline comparison, the cut after a blocking phase and the cache are unchanged."""

# .claude/bin/manifest_check.py
def scoped_tests_errors(manifest):
    """scoped_tests, when given: a non-empty string with {files} exactly once as its own token, not first, and not
       open-ended once {files} is read as *. Messages name 'scoped_tests', as files_command_errors does."""
```

- `agentic.py verify [--scope WP-NN ...]`: each id must be a package of the manifest.
- Both engines:
  - A module-level `let scopeNext = null` (Python: `self.scope_next = None` in `Pipeline.__init__`) is set to the sorted, unique ids of the eligible packages right before the fix cycle in `failedVerification` / `failed_verification`. It is `null`/`None` everywhere else.
  - `verifyTail()` (JS) / `verify_tail()` (Python, `RepairMixin`) reads `scopeNext` and resets it to `null`. When `plan.verify_scoped` is true and the scope is set, it sends `verify --scope <ids joined by spaces>` alone. If that step passes, it sends `WAVE_TAIL` (the full verify, review open, callers) and returns that. If it fails, it returns the scoped step. Otherwise it sends `WAVE_TAIL` as today.
  - In `failedVerification`, when QA's triage clears every blocking phase of a verify whose command is not exactly `verify` (scoped), the engine does not open the review. It sends `WAVE_TAIL` and returns `{again: true, post: <its steps>}` / `("again", steps)`.

## 7. Conventions
- Mirror each module's style.
- The same behaviour in both engines.
- Lines of at most 120 characters, and no new long line in the JS.
- Tests named `test_ac_00N_<behaviour>`.
- Archived by hand as `docs/architecture/0063-scoped-verify.md`.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · verify --scope runs only the touched packages' tests (#167)
  - Scenario: `test_agentic.Repo`, with:
    - `scoped_tests` = `<python> runner.py {files}`, where `runner.py` writes its arguments to `ran.txt` and exits 0;
    - `verify.tests` = `<python> runner.py ALL`;
    - `tests/test_a.py` (WP-01) and `src/b/test_b.py` (WP-02) exist.
  - Action: `agentic.py verify --scope WP-01`.
  - Expected:
    - exit 0;
    - `ran.txt` holds `tests/test_a.py` and not `src/b/test_b.py`;
    - the JSON's `scope.tests` is `["tests/test_a.py"]` and the `tests` phase has `"scoped": true`.
  - Also:
    - `agentic.py verify` (no scope) runs `ALL` and gives `"scope": null`;
    - `verify --scope WP-01` without `scoped_tests` in the manifest runs `ALL`;
    - `verify --scope WP-99` exits 1;
    - `scoped_selection` adds a test file that the `previous` JSON's failing lines name.
  - Must not:
    - change the full verify;
    - run the whole `tests` command when the selection is not empty.
  - Check: `test_cycle_x.py`. It fails on `main`, where `--scope` is ignored.
  - WP: WP-01

- AC-002 · The manifest key and the plan
  - Expected:
    - `validate` exits 1 for `scoped_tests` without `{files}`, with it twice, or with it as the first token, and 0 for `<python> runner.py {files}`;
    - `pipeline-plan` gives `verify_scoped` true with the key and false without it;
    - `test_definitions.MANIFEST_FIELDS` lists `scoped_tests`, and `architect.md` holds a `scoped_tests` bullet.
  - Must not: change what `verify`'s phases are.
  - Check: `test_cycle_x.py`.
  - WP: WP-01

- AC-003 · Fix cycles verify scoped, and a full verify confirms every green
  - Scenarios (conformance, both engines agree):
    - `a green scoped verify is confirmed by a full one`:
      - plan `{"verify_scoped": true}`;
      - verify answers: full fails with suspect WP-01, scoped passes, full passes;
      - expected: the gates hold `verify --scope WP-01`, then `verify`, `open-stage review` and `callers` as separate, consecutive entries (the worlds record one entry per command); `result` is `OK`; `fix_cycles` is 1.
    - `a red scoped verify is fixed again with a scoped verify`:
      - plan `{"verify_scoped": true}`;
      - answers: full fails (WP-01), scoped fails (WP-01), scoped passes, full passes;
      - expected: `verify --scope WP-01` appears twice; `result` is `OK`; `fix_cycles` is 2.
    - `without scoped tests every verify is full`:
      - the first scenario without `verify_scoped`;
      - expected: no gate holds `--scope`.
    - `a scoped failure that QA's triage clears is confirmed by a full one`:
      - plan `{"verify_scoped": true}`;
      - QA's first report leaves `test_d1` red for defect D1 (`red_tests`);
      - verify answers: full fails (WP-01), scoped fails with only `test_d1` failing, full passes;
      - expected: the gates hold `verify --scope WP-01`, then `verify`, `open-stage review` and `callers` (no `open-stage review` right after the scoped verify).
  - Must not: touch the existing scenarios. Checked in `test_cycle_x.py` with `test_pipeline.run_scenario` and `node test_workflow.mjs --dump`: in each of the scenarios whose plan has no `verify_scoped`, in both engines, no gate holds `--scope`.
  - Check: `test_cycle_x.py`.
  - WP: WP-02

- AC-004 · Docs and release 2.26.0
  - Expected:
    - the version is at least 2.26.0;
    - `keys[keys.index("2.26.0") + 1] == "2.25.0"` over `list(upgrade.NOTES)`, and the notes name `167`;
    - `docs/how-it-works.md` holds `scoped_tests` and `--scope`, and does not hold `2.26.0`;
    - no `plugin[` line in `test_acceptance_v222.py` names `2.25.0`;
    - `quality` exits 0.
  - Must not: pin the version in the docs.
  - Check: `test_cycle_x.py`, skipped outside the flow's repo.
  - WP: WP-03

### Work packages

#### WP-01 · verify --scope, the manifest key and the plan

- Wave: 1.
- Files:
  - `.claude/bin/verification.py`;
  - `.claude/bin/agentic.py`;
  - `.claude/bin/manifest_check.py`;
  - `.claude/bin/launch.py`;
  - `.claude/bin/test_definitions.py`;
  - `.claude/commands/architect.md`.
- ACs: AC-001, AC-002.
- Patterns to mirror: `.claude/bin/verification.py:168-176`, `.claude/bin/manifest_check.py:205-224`.
- Gotchas:
  - `verification.py` must import `stage` lazily, inside `scoped_selection`.
  - The cache keys on the argv, so a scoped run never replays a whole run's result.
  - `agentic.py`'s docstring `Subcommands:` line for `verify` names `[--scope WP...]` (`test_definitions.py:507` reads the names only).
  - `architect.md`: the new `scoped_tests` bullet says the command must write the same report as `verify.tests` when `reports.tests` is set (otherwise a scoped failure is compared by phase, not by line); and line 218's "verification still runs `command` whole" gains "except a scoped fix-cycle verify, which runs `files_command` on this run's files".
- Validation:
  - `python3 -m unittest discover -s .claude/bin -p test_agentic.py`;
  - `python3 -m unittest discover -s .claude/bin -p test_definitions.py`;
  - `python3 -m unittest discover -s .claude/bin -p test_cycle_x.py -k ac_001 -k ac_002`.

#### WP-02 · Engines: the scoped post-fix verify and its confirmation

- Wave: 1.
- Files:
  - `.claude/bin/pipeline.py`;
  - `.claude/bin/pipeline_repair.py`;
  - `.claude/workflows/agentic-implement.js`;
  - `.claude/bin/conformance.json`;
  - `.claude/bin/test_pipeline.py`;
  - `.claude/bin/test_workflow.mjs`.
- ACs: AC-003.
- Patterns to mirror: `.claude/workflows/agentic-implement.js:697-731`, `.claude/bin/pipeline_repair.py:164-193`.
- Gotchas:
  - Precondition: the JS file's stored `lines` is 1340 in `.claude/quality-baseline.json`, set by hand by the maintainer. Check: `grep -A2 'agentic-implement.js' .claude/quality-baseline.json` shows `"lines": 1340`.
  - `judge` (72 of 73 lines) and `runAfterPlan` do not change: the logic lives in `verify_tail` / `verifyTail` and in `failed_verification`.
  - The QA test repair's verify (`.claude/bin/pipeline_repair.py:192`, `.claude/workflows/agentic-implement.js:1178`) stays `seq(WAVE_TAIL, 'verify')`: it follows no package fix.
  - `pipeline.py` is at 780 of 800 lines and stores 29 long lines: the additions there (`scope_next`, setting the scope, the cleared branch) stay short and add no long line.
  - `test_workflow.mjs` has hand-written tests that compare `'verify'` exactly (`:150`, `:174`, `:364-376`, `:448-472`). They stay valid because a project without `verify_scoped` never sends `--scope`.
- Validation:
  - `node .claude/bin/test_workflow.mjs`;
  - `python3 -m unittest discover -s .claude/bin -p test_pipeline.py`;
  - `python3 -m unittest discover -s .claude/bin -p test_faster_runs.py`;
  - `python3 -m unittest discover -s .claude/bin -p test_cycle_x.py -k ac_003`.

#### WP-03 · Docs and release 2.26.0

- Wave: 2.
- Files:
  - `docs/how-it-works.md`;
  - `.claude-plugin/plugin.json`;
  - `.claude/bin/upgrade.py`;
  - `.claude/flow-budget.json`;
  - `.claude/bin/test_acceptance_v222.py`.
- ACs: AC-004.
- Patterns to mirror: `.claude/bin/upgrade.py:156-161`.
- `how-it-works.md`:
  - the verification paragraph (line 179: "verification still runs the whole command, once per cycle, unless an earlier phase blocked") gains the scoped fix-cycle verify and its confirmation;
  - the glossary gains a `scoped_tests` entry.
- `.claude/flow-budget.json`: measured after the other packages and after this package's `upgrade.py` edit, with a `why` naming 2.26.0 and #167.
- Validation:
  - `python3 -m unittest discover -s .claude/bin -p test_lean.py`;
  - `python3 -m unittest discover -s .claude/bin -p test_cycle_x.py -k ac_004`.

```json wp-manifest
{
  "maintainer": true,
  "stack": ["python", "typescript"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(node .claude/bin/test_workflow.mjs)", "Bash(python3 .claude/bin/agentic.py quality)"],
  "acceptance": {"files": [".claude/bin/test_cycle_x.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_x.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": ["docs/assets/"], "codemap": null},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [], "files": [".claude/bin/verification.py", ".claude/bin/agentic.py", ".claude/bin/manifest_check.py", ".claude/bin/launch.py", ".claude/bin/test_definitions.py", ".claude/commands/architect.md"],
     "acs": ["AC-001", "AC-002"], "mirror": [".claude/bin/verification.py:168-176", ".claude/bin/manifest_check.py:205-224"]},
    {"id": "WP-02", "wave": 1, "depends_on": [], "files": [".claude/bin/pipeline.py", ".claude/bin/pipeline_repair.py", ".claude/workflows/agentic-implement.js", ".claude/bin/conformance.json", ".claude/bin/test_pipeline.py", ".claude/bin/test_workflow.mjs"],
     "acs": ["AC-003"], "mirror": [".claude/workflows/agentic-implement.js:697-731", ".claude/bin/pipeline_repair.py:164-193"]},
    {"id": "WP-03", "wave": 2, "depends_on": ["WP-01", "WP-02"], "files": ["docs/how-it-works.md", ".claude-plugin/plugin.json", ".claude/bin/upgrade.py", ".claude/flow-budget.json", ".claude/bin/test_acceptance_v222.py"],
     "acs": ["AC-004"], "mirror": [".claude/bin/upgrade.py:156-161"]}
  ]
}
```

## 9. Test strategy
- Before WP-02: the maintainer raises the JS file's stored `lines` to 1340 by hand, and then takes the plan's baseline.
- Temporary repos for `verify --scope`, `validate` and `pipeline-plan`.
- Three conformance scenarios for the engines.
- `test_cycle_x.py` is written first.
- The plan is executed by hand.

## 10. Decisions

| Decision | Discarded | Why |
|---|---|---|
| The flow selects the tests and passes `{files}` (user's choice) | The project's own selector | The flow knows which packages it fixed and which tests failed, and can check what it ran |
| A full verify when a scoped one goes green (user's choice, after the first option was shown to collide with the open QA stage) | One full verify before the result | The review always starts from a full green, with no change around the QA stage |
| Only verification-driven fix cycles are scoped | Every fix cycle | Review and QA fixes are followed by a full verify, as today, which keeps the change small |
| Older acceptance tests only in full verifies (user's choice) | All of them in every verify | `files_command` and this run's files already exist (design 0042) |
| A top-level `scoped_tests` key | `verify.scoped` | Seven readers of `verify` expect phases only; a top-level key changes none of them |
| An empty selection runs the whole `tests` command | Skip the phase | Never less checking than today |
| Off unless the manifest declares it | On by default | Every project and every existing scenario keeps its behaviour |
| The JS file's stored lines raised from 1320 to 1340 by hand | Freeing lines first | About 12 JS lines are needed; the long-line count stays at 64 |
| Version 2.26.0 | 2.25.1 | A new manifest key and a new verify mode |

Contracts designed twice:
- **Where the scope lives.** A: a module-level `scopeNext` set by `failedVerification` and consumed by `verifyTail`. B: a new parameter threaded through `fixCycle` and `runWaves`. A is chosen: it touches neither the signatures of those functions nor `runAfterPlan`, which is at its size allowance.
- **The confirmation.** A: inside `verifyTail`, run the full verify right after a green scoped one. B: at the top of the judge loop. A is chosen: `judge` and `runAfterPlan` stay unchanged, and both engines confirm at the same point.

## 11. Risks and open questions
- A scoped verify can miss a regression in a package not being fixed. The full verify that follows every scoped green catches it before the review.
- A test that the selection misses, such as a test outside the package that the failing lines do not name, waits for the full verify.
- WP-02 is blocked until the maintainer raises the JS file's stored lines from 1320 to 1340 in `.claude/quality-baseline.json` (it is at 1350 of 1350 today); until then `quality`, and so AC-004, cannot pass.
- `docs/how-to/onboarding.md` mentions `files_command` and has no owner here; `scoped_tests` is documented in `architect.md` and `how-it-works.md` only, and the onboarding guide can gain it later.
- The time saved is not measured. It depends on each project's suite; the retro's 936 s acceptance run is the case it targets.
- Rollback: remove `scoped_tests` from the manifest, or install 2.25.0.

## Annex A · Conflict scan

| Pair | Shared contract | Conflict |
|---|---|---|
| WP-01 · WP-02 | The gate command `verify --scope <ids>` and the plan's `verify_scoped` | Fixed in section 6; the test worlds supply verify's answers |
| WP-02's code · existing scenarios | `verify` sent after a fix | Unchanged without `verify_scoped`; the base plan has none |
| WP-01's code · existing tests | `verify` with no arguments, `MANIFEST_FIELDS` | Unchanged behaviour; WP-01 owns `test_definitions.py` |

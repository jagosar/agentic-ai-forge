# Architecture: an optional verify.security phase inside the gate (issue 193; agentic-flow 2.24.17)
Type: feature · Size: standard

## 1. Goal

Code merges faster than anyone reads it, so security belongs inside the objective gate. Today `verify` has the phases build, types, lint and tests. Secrets are only looked for in what each stage writes (`content_checks`).

After this change, the manifest's `verify` accepts an optional `security` phase: a static analyser, a dependency audit, or both, through a project script. The phase behaves like every other one:
- it is measured in the baseline;
- a failure that already existed is pre-existing and blocks nothing;
- a new failure is a regression, attributed to the package that owns the file it names. Security tools do not print the words `FAIL` or `error` the other phases are compared by, so for this phase a finding is a line that names a file or an advisory id (`failure_lines(lines, security=True)`), with the `:line[:col]` after a path removed so a finding that only moved is the same finding; a timestamp or a total names neither and is skipped;
- a failure that names no owned file stops the run for a person, as for any phase.

Each language's rules file names its usual tool. `/architect` proposes that tool in the interview when the project declares none. The phase stays optional.

## 2. Scope

### Included

- `core.VERIFY_PHASES` gains `security`, after `tests`; `verification.failure_lines` reads that phase's findings by file and advisory id (`SECURITY_PHASE`).
- Everything that loops over the phases inherits it: the baseline, verify, `reports`, `retry`, the brief's commands block, `sync-permissions` and validate's `verify` shape.
- The `Common commands` table of each rules file in `.claude/rules-library/` gains a `security` row (11 files).
- `architect.md`: the `verify` bullet names `security`, and the interview proposes the stack's tool.
- The workflow's phase label.
- Docs, and release 2.24.17.

### Excluded (non-goals)

- A secret scan built into the flow: `content_checks` already scans every stage's changes.
- SARIF parsing. The phase reads the exit code and the console, or a JUnit report through `reports`.
- Running the phase by default when the manifest does not declare it.

## 3. Stack

Python 3.9+ (standard library only), and the Node.js the CI uses for `test_workflow.mjs`.

## 4. Repository structure

```
.claude/bin/core.py                      WP-01  VERIFY_PHASES gains "security"
.claude/bin/verification.py              WP-01  SECURITY_PHASE, finding lines; failure_lines(lines, security) for it
.claude/bin/agentic.py                   WP-01  the verify help lines name security
.claude/bin/test_agentic.py              WP-01  test_verify_json's phase names gain "security" (line 497)
.claude/commands/architect.md            WP-01  the verify bullet; the interview proposes the security tool
.claude/rules-library/*.md (11)          WP-01  a `security` row in each Common commands table
.claude/workflows/agentic-implement.js   WP-01  the Verification phase's label
docs/how-it-works.md                     WP-02
.claude-plugin/plugin.json               WP-02  2.24.17
.claude/bin/upgrade.py                   WP-02  NOTES["2.24.17"]
.claude/flow-budget.json                 WP-02
.claude/bin/test_acceptance_v222.py      WP-02  its version pin
.claude/bin/test_cycle_p.py              AT
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| `VERIFY_PHASES` is the single list of phases | `.claude/bin/core.py:96` | Gains `"security"` at the end | read |
| `run_phases` runs the phases in that order and marks a missing one `skipped`; the baseline and `verify` use it | `.claude/bin/verification.py:380-392` | Nothing to change there | read |
| `failure_lines(lines)` keeps only lines matching `FAILURE_LINE_RE` (fail, error, ✕…); the baseline stores them, and verify compares and reports them | `.claude/bin/verification.py:335-337`, `.claude/bin/verification.py:518`, `.claude/bin/verification.py:545`, `.claude/bin/verification.py:564` | Gains `security=False`: True for the security phase at all three call sites | read |
| `brief.commands_block` gives packages every verify command but `tests` | `.claude/bin/brief.py:93-101` | `security` is included on purpose: a package can check its own files; runs are cached | read |
| Old phase lists in the help and the workflow (the Baseline label, the Verification label and a comment) | `.claude/bin/agentic.py:21-22`, `.claude/workflows/agentic-implement.js:6-9`, `.claude/workflows/agentic-implement.js:895` | Name security. `README.md:8` is a GIF's alt text and `docs/how-to/README.md` a guide: both stay as they are (design 0006 keeps alt texts true to the image) | read |
| The test fixture: `MANIFEST` and `Repo`; WP-01 owns `src/a.py`, WP-02 owns `src/b/` | `.claude/bin/test_agentic.py:34-45` | The acceptance tests use them | read |
| Validate's `verify` shape accepts only the listed phases; `reports` and `retry` use the same list | `.claude/bin/manifest_check.py:286-295`, `.claude/bin/manifest_check.py:314`, `.claude/bin/reports.py:15` | Nothing to change | read |
| A test pins the phase names of a `verify` run | `.claude/bin/test_agentic.py:492-497` | Becomes `["build", "types", "lint", "tests", "security", "acceptance"]` | read |
| A test reads the PowerShell table's rows, filtered to build, types, lint and tests | `.claude/bin/test_fix_routing.py:244-252` | Still holds with a `security` row | read |
| The rules files' `Common commands` tables; their security notes | `.claude/rules-library/python.md:36-45`, `.claude/rules-library/typescript.md:42-51` | A `security` row after `tests` | read |
| The architect's `verify` bullet | `.claude/commands/architect.md:220` | Names `security` and its proposal | read |
| The workflow's phase label | `.claude/workflows/agentic-implement.js:9` | `'build, types, lint, tests, security and green acceptance'` | read |
| The docs' baseline line | `docs/how-it-works.md:432` | Names security | read |

## 5. The security row of each rules file

| File | Row |
|---|---|
| python | `` `bandit -q -r src` `` |
| typescript | `` `npm audit --audit-level=high` `` |
| go | `` `govulncheck ./...` `` |
| rust | `` `cargo audit` `` |
| java | `` `mvn -q org.owasp:dependency-check-maven:check -DfailBuildOnCVSS=7` `` |
| kotlin | `` `./gradlew dependencyCheckAnalyze` (OWASP plugin, `failBuildOnCVSS = 7`) `` |
| csharp | `` `dotnet build -warnaserror:NU1901,NU1902,NU1903,NU1904` `` (NuGet audit) |
| ruby | `` `bundle exec bundler-audit check --update` `` |
| php | `` `composer audit` `` |
| swift | `no common tool: leave the phase out` |
| powershell | `` a runner script with `-File` that runs `Invoke-ScriptAnalyzer` with the security rules `` |

## 6. Contracts between modules

```python
# .claude/bin/core.py
VERIFY_PHASES = ("build", "types", "lint", "tests", "security")
# .claude/bin/verification.py
SECURITY_PHASE = "security"
FINDING_PATH_RE = re.compile(r"[\w.-]+(?:/[\w.-]+)*\.[A-Za-z]\w*")          # a file named in a line
POSITION_RE = re.compile(r"(\.[A-Za-z]\w*):\d+(?::\d+)?")                  # the :line[:col] after it, removed
ADVISORY_RE = re.compile(r"\b(?:CVE-\d{4}-\d+|GHSA(?:-[\w]{4}){3}|RUSTSEC-\d{4}-\d+|GO-\d{4}-\d+|PYSEC-\d{4}-\d+)\b")
def failure_lines(lines, security=False):
    """The normalised failure lines, without repeats: those matching FAILURE_LINE_RE; with `security`, the lines
    that name a file or an advisory id, with the position after a path removed, so a finding that moved is the
    same finding and a timestamp or a total is no finding."""
```

The phase statuses stay `ok`, `regression`, `fails` and `pre-existing failure`.

## 7. Conventions

Mirror each module's style. Lines are at most 120 characters. Tests are named `test_ac_00N_<behaviour>`. The design is archived by hand as `docs/architecture/0055-verify-security.md`, with its index line.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · A security phase behaves like any phase (#193)
  - Scenario: a `Repo` with `verify: {"security": "<PY> sec.py"}`, where `sec.py` prints the content of `state.txt` and exits 1 when it holds `bad`.
  - Action, three times:
    - (a) `baseline` with `state.txt` = `ok`, then `verify` with `state.txt` = `bad src/a.py`;
    - (b) `baseline` and `verify`, both with `bad src/a.py`;
    - (c) no `security` command at all.
  - Expected:
    - (a) `verify` exits 3, `security` has status `regression`, and the suspects hold `WP-01`;
    - (b) exits 0, and `security` is `pre-existing failure`;
    - (c) `security` is `skipped`, and the phase list is `build, types, lint, tests, security, acceptance`.
    - `validate` accepts `verify.security`.
  - Must not: ignore the phase, or block on a failure that already existed.
  - Check: `test_cycle_p.py`. Fails on `main`: `validate` refuses the key.
  - WP: WP-01

- AC-004 · A new finding next to a known one is a regression; a moved one is not
  - Scenario: as AC-001 (`Repo(MANIFEST)`, `.claude/bin/test_agentic.py:34-45`).
    - (a) The baseline prints `bad src/a.py:12`; verify prints `Run started: <a new time>`, `bad src/a.py:14` and `bad src/b/x.py:3` (no failure word anywhere).
    - (b) The baseline prints `bad src/a.py:12` and `GHSA-abcd-efgh-ijkl`; verify prints `Run started: <a new time>`, `bad src/a.py:14` and `GHSA-abcd-efgh-ijkl`.
  - Expected: (a) `verify` exits 3, `security` is `regression`, the suspects hold `WP-02` and not `WP-01`; (b) exits 0 and `security` is `pre-existing failure`.
  - Must not: call a new finding pre-existing because the phase already failed, or call a moved finding or a timestamp new.
  - Check: `test_cycle_p.py`.
  - WP: WP-01

- AC-002 · The rules and the architect propose the tool
  - Expected:
    - each of the 11 rules files with a `Common commands` table has one row whose first cell is `security`;
    - the architect's `verify` bullet holds `security`;
    - the architect's interview text names proposing the stack's security tool;
    - the workflow's label holds `security`.
  - Must not: change the four existing rows of the PowerShell table, or write `-Command "Invoke-` in it (`test_fix_routing.py:249`).
  - Check: `test_cycle_p.py`.
  - WP: WP-01

- AC-003 · Docs and release 2.24.17
  - Expected:
    - the plugin version is at least 2.24.17;
    - `NOTES["2.24.17"]` comes directly before `"2.24.16"` and names `193`;
    - the docs hold `security` and not `2.24.17`;
    - `test_acceptance_v222.py:229` pins `"2.24.17"` and no line beside `plugin[` holds `"2.24.16"`;
    - `quality` exits 0.
  - Must not: pin a version in the docs.
  - Check: `test_cycle_p.py`, skipped outside the flow's repo.
  - WP: WP-02

### Work packages

#### WP-01 · The phase and its guidance

- Wave: 1.
- Files: `.claude/bin/core.py`, `.claude/bin/verification.py`, `.claude/bin/agentic.py`, `.claude/bin/test_agentic.py`, `.claude/commands/architect.md`, `.claude/rules-library/` (the 11 language files), `.claude/workflows/agentic-implement.js`.
- ACs: AC-001, AC-002, AC-004.
- Patterns to mirror: `.claude/bin/verification.py:335-337`.
- Gotchas:
  - Do not touch `.claude/flow-budget.json`: WP-02 measures and raises it after WP-01, with its why (`test_lean` is red in between).
  - The rules files are installed by `rules-sync`, so keep each new row on one line.
  - The PowerShell row names a `-File` runner script, never `-Command "Invoke-` (`test_fix_routing.py:249`).
- Validation: `python3 -m unittest discover -s .claude/bin -p test_agentic.py`; `python3 -m unittest discover -s .claude/bin -p test_fix_routing.py`; `python3 -m unittest discover -s .claude/bin -p test_cycle_p.py -k ac_001 -k ac_002`.

#### WP-02 · Docs and release 2.24.17

- Wave: 2.
- Files: `docs/how-it-works.md`, `.claude-plugin/plugin.json`, `.claude/bin/upgrade.py`, `.claude/flow-budget.json`, `.claude/bin/test_acceptance_v222.py`.
- ACs: AC-003.
- Patterns to mirror: `.claude/bin/upgrade.py:156-163`.

```json wp-manifest
{
  "maintainer": true,
  "stack": ["python", "typescript"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(node .claude/bin/test_workflow.mjs)", "Bash(python3 .claude/bin/agentic.py quality)"],
  "acceptance": {"files": [".claude/bin/test_cycle_p.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_p.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": ["docs/assets/"], "codemap": null},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [], "files": [".claude/bin/core.py", ".claude/bin/verification.py", ".claude/bin/agentic.py", ".claude/bin/test_agentic.py", ".claude/commands/architect.md", ".claude/rules-library/", ".claude/workflows/agentic-implement.js"],
     "acs": ["AC-001", "AC-002", "AC-004"], "mirror": [".claude/bin/verification.py:335-337"]},
    {"id": "WP-02", "wave": 2, "depends_on": ["WP-01"], "files": ["docs/how-it-works.md", ".claude-plugin/plugin.json", ".claude/bin/upgrade.py", ".claude/flow-budget.json", ".claude/bin/test_acceptance_v222.py"],
     "acs": ["AC-003"], "mirror": [".claude/bin/upgrade.py:156-163"]}
  ]
}
```

## 9. Test strategy

`test_cycle_p.py` is written first. The pinned phase list in `test_agentic.py` is updated. The plan is executed by hand.

## 10. Decisions

| Decision | Discarded | Why |
|---|---|---|
| `security` is one more verify phase: baseline, regression, attribution by file, an unowned failure stops (user's choice) | A phase that never blocks | It stays consistent with the gate. A security regression should be fixed in the run, not merely noted |
| Each rules file proposes the tool; the architect proposes it in the interview (user's choice) | Only the field | Most projects would not know which tool to declare |
| Placed after `tests` | Before `build` | Tests matter more for the fix routing. An audit that depends on the network fails late and alone |
| No built-in secret scan | Run `SECRET_RES` over the whole diff in verify | `content_checks` already scans every stage's changes |
| Version 2.24.17 | 2.25.0 | An optional phase |

## 11. Risks and open questions

- A dependency audit depends on the network and on advisories that change over time. A new advisory between the baseline and verify shows up as a regression that names a lockfile. Nobody owns the lockfile, so the run stops for a person, which is the intended behaviour.
- The tools of section 5 come from general knowledge, not from runs in this repository. Each row says "if the project uses it" through the architect's proposal.
- The phase shares one Bash call's time with the others (design 0042); a slow network audit can push `acceptance` into a timeout, which then says which setting to raise.
- A passing run is replayed from the cache on an unchanged tree, so an advisory published after it is seen only once the code changes.
- Only the last 200 output lines are read; a very long report can hide findings at its start. A JUnit report through `reports` avoids it.
- A dependency audit that names packages without an advisory id gives no finding lines: a new one is then caught only when the phase passed at the baseline.
- Rollback: install 2.24.16.

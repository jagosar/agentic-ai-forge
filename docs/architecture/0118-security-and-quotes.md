# Architecture: a security finding nobody settles no longer costs the review and QA, a scanner that cannot see the run's code is told, and a quoted output comes from the code (issues 364 and 365; agentic-flow 2.46.4)
Type: fix · Size: standard

Executed by hand by the maintainer, tests first: each test of `.claude/bin/test_cycle_zzzb.py` that tells the new behaviour fails on main 6e4d542. Written with Opus 5.6, the model the user confirmed.

## 1. Goal
- **#365:** a false positive of `verify.security` stops the run before the review and QA, although everything else is green, and the stop does not say what was found. The run must go on and end `REVIEW`, never `OK`, with the finding pending: rule, file and line, and never the scanner's text, which may print the secret.
- **#365, the silent half:** a run's code is not committed until the person approves it. A scanner that reads git's history (`gitleaks git`) sees none of it, so the phase always passes. `validate` even quotes the CI's own command when it asks for the phase. It must say which command reads the working tree, and fails on a finding: some scanners end without an error when they find one.
- **#364:** the plan quotes what existing code prints, the quote is wrong, and the test-author copies it into the fake: every test is green against a text nobody prints. The plan must say where the text comes from, the plan-reviewer must open that line, and the test-author must take it from there.

Reproduction: on main 6e4d542, `python3 -m unittest discover -s .claude/bin -p test_cycle_zzzb.py`, before the code. `failure_lines` of a scanner's detailed output keeps `File: src/client.py` and the fingerprint; the stop's detail is `NO_OWNER` alone; `validate` accepts `"security": "gitleaks git ."` without a word.

## 2. Scope

### Included
- `verify`: what the security phase found, in its output; only the facts of its output are kept, never its text.
- Both engines: the finding as a pending item, and the run that goes on when only security is red.
- The fix prompt and the hook: a scanner is not silenced by an agent.
- `validate`: scanners that would pass whatever the run writes.
- The rules of `/architect`, the plan-reviewer and the test-author on quoted outputs.

### Excluded (non-goals)
- A list of accepted findings in the plan or in the flow: each scanner has its own, and the person's CI reads that one.
- Telling a false positive from a real finding. The run says it could not settle it; a person does.
- Going on when another phase is red too.
- Checking the quoted text without a model (discarded by the user: one more field in the plan for one known case).
- Scanners behind a project's script: their command is not visible.

## 3. Stack
Python 3.9+ standard library and `unittest`; the workflow script in JavaScript; the prompts of three agents.

## 4. Repository structure
```
.claude/bin/security_scan.py            WP-01  new: facts, the finding lines, verify's "security", validate's warning
.claude/bin/command_log.py              WP-01  _run_once reduces the security command's result before it is stored
.claude/bin/verification.py             WP-01  failure_lines, _is_new, _classify, retry_flaky and _print_verify call it; baseline marks the form
.claude/bin/lint_scan.py                WP-01  secret_warnings says when CI's command would not do
.claude/bin/agentic.py                  WP-01  validate prints the warning
.claude/bin/core.py                     WP-01  shortcut_problems asks silenced; config_refused
.claude/bin/guardrail.py, stage.py       WP-01  they ask config_refused
.claude/bin/findings.py                 WP-01  verification_evidence, by phase
.claude/bin/installer.py                WP-01  INSTALL_BIN
.claude/bin/pipeline.py                 WP-01  failed_verification, judge, pending_now, verification_defects
.claude/bin/pipeline_parts.py           WP-01  SECURITY_FIX, defect_parts
.claude/bin/pipeline_repair.py          WP-01  note_security, without_left, leave_security, cleared, note_stuck
.claude/bin/feedback.py                 WP-01  PENDING gains "security finding"
.claude/workflows/agentic-implement.js  WP-01  the same
.claude/commands/architect.md           WP-01  quoted outputs; verify.security
.claude/agents/plan-reviewer.md         WP-01  quoted outputs
.claude/agents/test-author.md           WP-01  the text of a double
.claude/commands/implement.md           WP-01  what the result shows
docs/how-it-works.md                    WP-01  the security phase
.claude/bin/upgrade_notes.py            WP-01  notes of 2.46.4
.claude-plugin/plugin.json              WP-01  2.46.4
.claude/flow-budget.json                WP-01  measured
.claude/bin/test_cycle_zzzb.py          AT
.claude/bin/conformance.json, test_pipeline.py, test_workflow.mjs   maintainer (outside the run)  scenarios and one compared key
.claude/bin/test_cycle_x.py             maintainer (outside the run)  a new scenario that opts in to the scoped verification
.claude/flow-history.json               maintainer (last commit)
docs/architecture/0118-security-and-quotes.md   maintainer (archive copy), with its row in docs/architecture/README.md
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| The lines that name a failure | `.claude/bin/verification.py:356-366` | security: a line that names a file or an advisory id, `:line[:col]` removed after an extension; a fingerprint `path:rule:12` keeps its line | read |
| A command's result is stored | `.claude/bin/command_log.py:342-369` | `tail`, `lines` and `scan` go to the cache and to whoever waits for it | read |
| Tests that pin what changes | `.claude/bin/test_cycle_zzm.py:439-448`, `.claude/bin/test_cycle_x.py:179-185`, `.claude/bin/test_cycle_p.py:76-80` | the JS writes each pending type as a literal; the scenarios that may use `--scope` are named; the security phase of design 0055 stays as it is | read |
| A phase runs, and is compared | `.claude/bin/verification.py:436-443`, `.claude/bin/verification.py:730-756` | `tail` and `_scan` are kept; `failures` of the baseline are normalised lines | read |
| What verify prints | `.claude/bin/verification.py:703-727`, `.claude/bin/verification.py:759-779` | `_scan` is kept aside in `scans` before `_suspects` takes it | read |
| Security cuts nothing | `.claude/bin/verification.py:445-465` | tests and acceptance have run when only security is red | read |
| QA's triage lets a red phase through to the review | `.claude/bin/pipeline.py:636-677`, `.claude/bin/findings.py:585-607` | `cleared`, `all_cleared`; a scoped verification is confirmed by a full one, or owed until the end | read |
| The end of a run that owes a full verification | `.claude/bin/pipeline_repair.py:410-439`, `.claude/bin/findings.py:83-87` | it is asked only for `OK` or for the docs: a pending item of the floor tier avoids both | read |
| A package that cannot fix | `.claude/bin/pipeline_repair.py:387-401`, `.claude/bin/pipeline_repair.py:377-385`, `.claude/bin/pipeline.py:190-198` | its verification items go when a verification passes, and `stuck` with them | read |
| What a package gets from a verification | `.claude/bin/pipeline.py:218-233` | one defect for each suspect | read |
| What the hook refuses as a shortcut | `.claude/bin/core.py:208-219` | counts what a change adds; code files only | read |
| The warning on CI's scanner | `.claude/bin/lint_scan.py:78-91`, `.claude/bin/test_cycle_zzi.py:213-231` | one warning, with CI's command; its test looks for parts of it, and takes `gitleaks git .` as a security phase: it goes on giving no CI warning | read |
| Who checks the plan's citations | `.claude/agents/plan-reviewer.md:28`, `.claude/agents/test-author.md:19-26` | item 10 opens 4b's references; the test-author's rule 1 is "only architecture.md", rule 8 is on doubles | read |

## 5. Data model
- verify's output gains `security` when that phase blocks and gave an answer: `{"item": <pending item>, "ids": [a digest of 8 characters of each finding line], "by": {<WP>: [the ids of the lines that name its files]}}`.
- The pending item: `{"type": "security finding", "severity": "high", "source": "verification", "problem", "findings": [at most 20 facts]}`, and `blocker` when a package said why it could not fix it. It has no tier, so it counts as floor: the run is never `OK` and the docs do not run.

## 6. Contracts between modules
```python
# .claude/bin/security_scan.py
def facts(lines):
    """The lines of a scanner's output reduced to what they name, with positions; a line that names nothing goes."""
def silenced(path, old, new):
    """What a change adds to silence a scanner; core.shortcut_problems asks it."""
def failing(lines):
    """The finding lines of the phase, normalised and sorted; a repeat is counted (`x #2`)."""
def is_new(line, new):
    """Whether a line is of one of the new findings: every repeat of it."""
def known(name, failures, counted, found):
    """A baseline's failures as they are read now. counted: it is of this version, and stays as it is; otherwise the
    security phase's are the members of `found` that name the same as one of them, whatever their digest. Another phase's never change, and None (no list was kept) stays None."""
def found(manifest, phases, scans):
    """{"security": {"item", "ids", "by"}} for verify's output; {} when the phase does not block or gave no answer."""
def blind(command):
    """(why, what to use) for a secret scanner's command that would pass whatever the run writes, or None."""
def blind_warnings(manifest):
    """One warning for each verify command that is blind."""

# .claude/bin/pipeline_repair.py, RepairMixin (JS: noteSecurity, withoutLeft, leaveSecurity, clearedVerification). `v` is the gate's
# step, whose `cmd` says whether it was scoped; the verification itself is run["verification"]
def note_security(self):              # the item goes to pending, with what each package said of its own part
def without_left(self, v):            # the verification without what the run already went on with
def leave_security(self, v, triage):  # ("post" | "again" | "end", ...) when only security is red; None otherwise
def cleared(self, v):                 # what all_cleared does today
```

**Only facts are kept.** A scanner's text may print the secret, and there is no telling every form of one. So nothing of the text is kept but what is recognised, rewritten by the flow:
- a file, with its line: one of the repository (by its path, or by its bare name), or one that the plan owns. A word that only looks like a file (`pkg/gone.py`) is kept as `file?` and a digest of 8 characters: it counts as a finding and says nothing;
- a rule, as `rule=<name>`: after a label (`RuleID`, `check_id`, `Detector Type`), in brackets (`[B105`), right after a file and its position when it has the form of a code (`B602`, `G404`, `CKV_AWS_20`), or in a line that is only the fingerprint of a known file (`path:generic-api-key:12`). A word in lower case right after a file is not kept: a token may look like that;
- an advisory id;
- `line=<n>`, of a line that holds only that;
- of a line that names a file or an advisory, a digest of 4 characters of its words (`~1a2b`), leaving out those that begin with a figure (a position, a date, a count): two findings that name the same are still two, one that moved is the same, and 4 characters are too few to confirm a guess of the secret.

A path with characters that no plain word has (`app/[slug]/my page.tsx`) is looked for first, whole.

A line that begins with `Finding:`, `Secret:`, `Match:` or `Raw result:` gives nothing. `facts` read twice gives the same. `_run_once` applies it to the security command's `lines` and `scan`, and takes `tail` from them, with the words that say that the environment failed (`EACCES`, `resource busy`: `environment`; `errno.EACCES` or a quoted one is code that the scanner shows), before the result is stored: no file of `.claude/state`, no prompt and no result has the tool's text. `retry_flaky` does it with its own `tail`.

**Finding lines.** `failing` (`failure_lines` calls it for security) gives each line that names a file or an advisory, without positions, so a finding that only moved is the same. A line that repeats is counted (`x`, `x #2`): one more of the same kind in the same file is a new finding, not the old one. `is_new` then takes every repeat, since the count does not say which one is new. `_classify` reads the baseline's `failures` of this phase through `known`. One of this version is compared as it was written. One of an earlier version kept the tool's text and no repeats: it is reduced the same way and compared without the digest, so what names the same as a known one is known. The mark is `lint_form`, which the baseline now writes for both phases.

**verify.** `found` gives nothing when the phase did not block, was cut by time or could not run (exit 124, 126, 127): those stop the run as today. `findings` has the first 20 facts, in the tool's order, and `problem` says how many are not shown. `problem` also says that nobody in the run settled it, that a person fixes it or adds it to the scanner's own ignore list, and, when nothing was recognised, that the command must be run by hand and print its details.

**The engines.** `failed_verification` calls `note_security` right after QA's triage: the item of this verification replaces the one before (none when security does not block; a verification that passes empties it), and `blocker` joins `"<WP>: <what it lacks>"` of the packages whose answer was about a finding that is still there.

`verification_defects` gives a suspect's security phase as a defect of its own (`defect_parts`), with `"fix": SECURITY_FIX`: remove the finding from its files; if it is a false positive, change nothing to silence the scanner and answer `BLOCKED`, with `missing` beginning by `security:`, then the rule, the file and the line. `note_stuck` keeps the reason with the ids of that package (`security_why`). When the package had other defects too, the answer is about the finding only if `missing` begins by `security:`, as `SECURITY_FIX` asks (`about_security`): then the package is not stuck, and the next verification says whether the rest is still open. Any other answer blocks the package as today, and says nothing of the finding.

`leave_security` applies when the blocking phases that QA's triage did not clear are `["security"]` and the output has `security`. It remembers the ids and returns `cleared(v)`: a scoped verification is confirmed by a full one or owed, as today, and otherwise the review opens. It is asked at the two ends of `failed_verification`: no defect and no repair left, and no eligible defect. So a package that owns the finding gets it first, and QA or the test-author theirs. `without_left` then takes security out of each suspect whose ids were all left behind, one package at a time, so a new finding of another one does not send it again. When every finding was left behind already and neither QA nor the test-author has a phase to repair that the triage did not clear, `leave_security` is asked before QA's and the test-author's repairs: a test QA left red on purpose is not sent to them.

A defect's evidence never mixes security with the other phases: a suspect's security lines go first and are never cut, and without lines of its own the evidence is what security prints, or what the others do.

A full verification that passes also takes what an earlier one left at the fix limit out of pending; a scoped one says nothing of it. When the test-author answers `BLOCKER` in its repair and its close was refused or gave no answer, the run stops there: it does not go on over files nobody checked.

`unrun_tests` is computed too when only security blocks: the run goes on.

**The hook.** `shortcut_problems` asks `silenced` for any file but prose (`.md`, `.rst`, `.adoc`), so the hook and the stage's close refuse the marks `gitleaks:allow`, `trufflehog:ignore`, `pragma: allowlist` or `whitelist`, `nosec`, `nosemgrep`, `nosem`, `trivy:ignore`, `tfsec:ignore`, `checkov:skip`, `nolint:gosec`, `NOSONAR` and `noqa: S...`, and any entry added to `.gitleaksignore`, `.trivyignore` (or its `.yaml`), `.semgrepignore` or `.secrets.baseline`. Only what a change adds counts, and a line of code with its mark may move (HEAD has that whole line) or be edited (the code before the mark is alike, 0.6, to that of a marked line that goes); a line that is only a comment may not, since its mark is for the next one. A bare `noqa` or `nolint`, or one with `all`, silences security too. `config_refused` asks for `config_edit` to write a scanner's configuration (`.gitleaks.toml`, `.bandit`, `sonar-project.properties`, `.tfsec/config.yml`, `trivy.yaml` at the root...), or the file that the security command names with `--config`, even when it is new.

**validate.** `blind` reads each command of `verify`, whatever options come before the subcommand:

| Scanner | Why the phase would pass | Use |
|---|---|---|
| `gitleaks git`, `detect`, `protect`, but `detect --no-git` | reads git: a run's code is not committed, nor its new files added | `gitleaks dir src -v --redact` |
| `trufflehog git`, `github`, `gitlab` | the same | `trufflehog filesystem src --fail` |
| `trufflehog filesystem` without `--fail` | ends without an error when it finds a secret | the same with `--fail` |
| either one on `.`, or `gitleaks dir` with two folders (it then reads the root), unless the configuration it reads names `.claude` or its `state`, or `--exclude-paths` is given | also reads `.claude/state`, where the flow keeps diffs with the lines that a fix removed: a secret already gone stays red | the same on the folders of the code |
| `detect-secrets scan` | the same: it writes a baseline | a script that runs `detect-secrets-hook` on the files of the working tree |

`src` stands for the folders of the code. It is a warning: a plan approved before keeps running. `secret_warnings` keeps CI's command and says when it would not do, and why.

**Quoted outputs.** The same rule in three places:
- `/architect` (section 6 of the plan's structure): a text that existing code prints (a message, a format, a value) is copied from the code, with the `file:line` that prints it beside the quote; a text that does not exist yet says "new".
- plan-reviewer: open the line of each quote; one that differs, or a quote of existing code with no line, is critical.
- test-author (rule 8): a double that stands for existing code takes its text from the line the plan names, not from the quote; when they differ, `BLOCKER` with both.

## 7. Conventions
The repository's own. Both engines give the same texts. `security_scan` imports `verification` inside functions.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-013 · A finding is named, and the secret is not kept
  - Scenario: a security command prints a detailed finding, with `Finding:` and `Secret:` lines.
  - Action: `agentic.py baseline`; `agentic.py verify`.
  - Expected: `security.item.findings` has the rule, the file and the line; the secret is in no file of `.claude/state` nor in the output, in any of the forms of section 6; a finding of the baseline that only moved is pre-existing.
  - Must not: give an item for a phase that passed, was cut by time or could not run; call a new finding pre-existing, one of the same rule in the same file included.
  - Check: `.claude/bin/test_cycle_zzzb.py`
  - WP: WP-01

- AC-014 · The run goes on when only security is red
  - Scenario: security fails, on a file nobody owns; on a package's file, which answers `BLOCKED`; naming nothing.
  - Action: a run in both engines.
  - Expected: the review and QA run; the result is `REVIEW`, with no failed stage and one `security finding`, with the package's reason in `blocker`; a later verification with the same finding launches nobody for it.
  - Must not: end `OK`; go on when another phase is red, or when security could not run or was cut by time; launch the package twice for it; keep the item when a later verification passes.
  - Check: `.claude/bin/test_cycle_zzzb.py`, and the comparison of the two engines.
  - WP: WP-01

- AC-015 · Nobody silences the scanner
  - Action: the prompt of a package's fix; a write through the hook that adds each mark.
  - Expected: the prompt has `SECURITY_FIX`; the hook refuses the write.
  - Must not: refuse a file that already had the mark.
  - Check: `.claude/bin/test_cycle_zzzb.py`
  - WP: WP-01

- AC-016 · validate knows what a scanner reads
  - Action: `validate` with each command of the table; with CI running `gitleaks git`.
  - Expected: a warning that names the command to use; "Manifest valid".
  - Must not: advise a command that ends without an error when it finds a secret; warn for the commands of the "Use" column, or for a word that only looks like one (`git` in a path).
  - Check: `.claude/bin/test_cycle_zzzb.py`
  - WP: WP-01

- AC-017 · Quoted outputs come from the code
  - Action: read the three prompts.
  - Expected: each has its part of the rule of section 6.
  - Must not: raise section 3 of `/implement` over its limit.
  - Check: `.claude/bin/test_cycle_zzzb.py`; the suite's budget test.
  - WP: WP-01

- AC-018 · Release
  - Action: read the repository's files; `agentic.py version-check`.
  - Expected: `NOTES["2.46.4"]` has a `fix:` note for `#364` and one for `#365`, and no `feat:`; `feedback.PENDING` has "security finding"; the guide and `/implement` name it.
  - Must not: leave `plugin.json` at another version.
  - Check: `.claude/bin/test_cycle_zzzb.py`, marked `FLOW_REPO_ONLY`; `version-check`.
  - WP: WP-01

### Work packages

#### WP-01 · Security findings and quoted outputs
- Wave: 1. Files: section 4. ACs: AC-013 to AC-018.
- Patterns to mirror: `.claude/bin/pipeline_repair.py:387-401`, `.claude/bin/lint_scan.py:78-91`, `.claude/bin/old_tests.py:82-89`.
- Gotchas:
  - `forget_verified` drops the package's `blocked fix` of a verification: the reason must be in the item before;
  - `verification.py` is at 800 lines and the JS at 1630: what goes in is paid for there;
  - `NO_OWNER` stays the start of the detail when the run does stop;
  - section 3 of `/implement` has 3 bytes left.
- Validation: `python3 -m unittest discover -s .claude/bin -p "test_*.py"`, `-s acceptance`, `-s qa`, `-s bench`, `-s bench/acceptance` (these two by hand and in CI), `node .claude/bin/test_workflow.mjs`, `python3 .claude/bin/agentic.py quality`, `python3 .claude/shared/shared_texts.py --check`.

```json wp-manifest
{
  "maintainer": true,
  "flow_version": "2.46.3",
  "stack": ["python", "typescript"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(node .claude/bin/test_workflow.mjs:*)"],
  "acceptance": {"files": [".claude/bin/test_cycle_zzzb.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_zzzb.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": [], "codemap": null},
  "pins": {"literals": [], "untouched": [
    {"file": "acceptance/test_docs.py", "reason": "it only checks that the README links to how-it-works.md"},
    {"file": "bench/acceptance/test_acceptance_bench.py", "reason": "it reads the version from plugin.json, whatever it is"},
    {"file": "bench/test_bench.py", "reason": "it reads the version from plugin.json, whatever it is"}]},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [],
     "files": [".claude/bin/security_scan.py", ".claude/bin/command_log.py", ".claude/bin/guardrail.py", ".claude/bin/stage.py", ".claude/bin/findings.py", ".claude/bin/verification.py", ".claude/bin/lint_scan.py", ".claude/bin/agentic.py",
               ".claude/bin/core.py", ".claude/bin/installer.py", ".claude/bin/pipeline.py", ".claude/bin/pipeline_parts.py",
               ".claude/bin/pipeline_repair.py", ".claude/bin/feedback.py", ".claude/workflows/agentic-implement.js",
               ".claude/commands/architect.md", ".claude/agents/plan-reviewer.md", ".claude/agents/test-author.md",
               ".claude/commands/implement.md", "docs/how-it-works.md", ".claude/bin/upgrade_notes.py",
               ".claude-plugin/plugin.json", ".claude/flow-budget.json"],
     "acs": ["AC-013", "AC-014", "AC-015", "AC-016", "AC-017", "AC-018"],
     "mirror": [".claude/bin/pipeline_repair.py:387-401", ".claude/bin/lint_scan.py:78-91", ".claude/bin/old_tests.py:82-89"]}
  ]
}
```

## 9. Test strategy
The acceptance file first, red. A temporary repository (`test_agentic.Repo`) whose security command prints a detailed finding; conformance scenarios for the engines. No scanner is installed here: their output and options come from their documentation. Then every suite as CI runs it.

## 10. Decisions
| Decision | Discarded | Why |
|---|---|---|
| The run goes on, and ends `REVIEW` | A stop that explains itself | The user's choice. A false positive is settled in the scanner's own list, and the review and QA are not lost. |
| The scanner's own ignore list | An accepted finding in the plan | CI reads the scanner's list: another one would let the finding stop CI. |
| A package may not add the inline mark | Letting the package decide | It is the one that wrote the line: it would be judge of its own finding. |
| Only recognised facts are kept | Masking what looks like a secret | It was built first, and three reviews found new forms that passed and paths that were lost. What is not kept cannot leak. The price: a scanner that could not run no longer says why in the record, and a person runs it by hand. |
| A warning in `validate` | An error | A plan approved before must keep running, and the scan may be meant for the history. |
| Rules for the three agents on quotes | A field of the plan that `validate` checks | The user's choice: one case is known. |
| The finding that moved is the same one | As today | A pre-existing finding that moved a line would block every run on that file. |

## 11. Risks and open questions
- A real secret now goes through the review and QA before a person sees it: it is in the working tree either way, and the item is `high`.
- A finding that the run left behind and that a later fix moves to another file is a new one: its owner gets it.
- A scanner without details names no file: the package that wrote the line is not found, and a person must run the scanner by hand.
- The options of `gitleaks`, `trufflehog` and `detect-secrets` were read in their code and guides, of today: the advice may not fit an old version. `ggshield`'s guide could not be reached, so `validate` says nothing of it.
- The record no longer has the scanner's own words: a tool's message, a package's name in an audit or an error of its configuration are not kept. The item says to run the command by hand.
- A secret that is also the name of a file of the repository, or a rule's label in the scanned code, would be kept as that.
- A scanner that could not run and ends with another code than 124, 126 or 127 (a bad configuration) reads as one that names nothing: the run goes on, and the item says to run it by hand.
- An option whose value is the name of a subcommand (`gitleaks -c git dir .`) is misread.
- With both kinds of defect, an answer about the finding that does not begin by `security:` blocks the package whole.
- Two findings on one file whose lines differ only in a word that begins with a figure, and whose rule is not recognised, read as repeats of one: they still count as two.
- `gitleaks dir` takes one folder: code in several needs the root and a `.gitleaks.toml`, which a person writes, that leaves `.claude/state` out.
- With `scoped_until_final`, a package at its fix limit stays pending though a scoped verification passed, and the full one may not run: as today.
- An approved line copied, and not moved, keeps its mark too.
- The rule on quotes depends on the agents following it.
- Rollback: revert the commit.

# Architecture: a script that PowerShell's execution policy refused counts as a command that could not be run, not as a red test (issue 336; agentic-flow 2.46.1, lot 1 of 3)
Type: fix · Size: small

Executed by hand by the maintainer, tests first: each test of `.claude/bin/test_cycle_zzv.py` that tells the new behaviour fails on main at 4c1786f. The version (2.46.1 in the notes and in `plugin.json`, with the test that pins 2.46.0) belongs to the last lot of the release, not to this one. Written with the session's model; the model gate was not asked again for this delivery.

## 1. Goal
On a Windows machine whose execution policy forbids scripts, `powershell -File tests.ps1` ends with a code other than 0 before a single test runs. The close of wave 0 reads that as "RED, as it should be before the code", so tests that never ran are taken as proved, and the same output later reads as a failure of the code. A command that the policy refused must be told as what it is: a command that could not be run, with the line that says how to allow it. The flow already has that state (exit codes 124, 126 and 127), so the refusal becomes a 126 where the result is made. One reader ignores the exit code, verify's comparison with the baseline, and it learns this case.

Reproduction: `verification.acceptance_result(manifest, "red")`, with an acceptance command that prints PowerShell's two lines (section 4b) and exits 1, run on main at 4c1786f, gives code 1, `ok` True and "RED, as it should be before the code".

## 2. Scope

### Included
- `command_log._run_once` gives code 126 and one more tail line to a result that failed, whose output carries one of PowerShell's marks of a refused script, and whose report holds no test.
- `verification._classify` gives a refused phase the status `fails`, whatever the baseline says.
- The ERROR verdict of `acceptance_result` carries that line, so `close-stage` and `agentic.py acceptance` print it.
- One paragraph in `docs/how-it-works.md`.

### Excluded (non-goals)
- `agentic.py doctor` does not read the machine's policy: the refusal is told when it happens, with the remedy.
- No new line in `.claude/rules-library/powershell.md` (the encoding of a script without a mark of its byte order): it costs every PowerShell prompt and no run has been stopped by it.
- `retry_flaky` (`verification.py:150-172`) runs its command directly and is not changed: it only runs when a report was read, so the runner was not refused.
- A phase that failed at baseline and gives 124, 126 or 127 at verify for another cause keeps today's status.
- The headline of a stop on verification does not change ("no work package owns the failure (see verification)"): it is written by both engines; the phase it points to says the cause.
- The flow never changes the policy itself.

## 3. Stack
Python 3.9+ standard library and `unittest`. Commands: `python3 -m unittest discover -s .claude/bin -p "test_*.py"`, `python3 .claude/bin/agentic.py quality`.

## 4. Repository structure
```
.claude/bin/command_log.py        WP-01  POLICY_RE, POLICY_REFUSED, policy_refused(), its use in _run_once
.claude/bin/reports.py            WP-01  has_cases
.claude/bin/unrun_scan.py         WP-01  ran_any
.claude/bin/verification.py       WP-01  the ERROR verdict of acceptance_result; _classify
docs/how-it-works.md              WP-01  one paragraph
.claude/bin/test_cycle_zzv.py     AT
docs/architecture/0112-policy-refused.md   maintainer (archive copy), with its row in docs/architecture/README.md
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| Where a command's result is made | `.claude/bin/command_log.py:288-305` | `_run_once`: runs, builds `{"code", "tail", "lines", "scan", "report", "names"}`, stores it unless the code is in `NOT_STORED`, logs the exit | read |
| The codes that say nothing of the tree | `.claude/bin/command_log.py:27` | `NOT_STORED = (124, 126, 127)`: never kept in the cache, so the command runs again once the cause is gone | read |
| A fixed tail line that readers look for | `.claude/bin/command_log.py:36-39`, `.claude/bin/verification.py:556-562` | `NO_TIME_LEFT`: a constant put in `tail`, found with `in` | read |
| The verdict of acceptance | `.claude/bin/verification.py:188-205` | 124, 126 and 127 give "ERROR: the command could not be run; that counts as neither red nor green", `ok` False | read |
| Who prints the verdict | `.claude/bin/stage.py:519-524`, `.claude/bin/verification.py:207-214` | `close-stage` prints `ACCEPTANCE (red): <verdict>` and not the tail; `acceptance_check` prints both | read |
| The stop gate | `.claude/bin/stage.py:669-671` | a result with 124, 126 or 127 denies nothing | read |
| The baseline | `.claude/bin/verification.py:656-657` | a phase with one of the three codes ends the baseline with exit 1, before the waves | read |
| What a command that cannot start gives | `.claude/bin/verification.py:84-87` | 127 "command not found", 126 "the command cannot be run" | read |
| Verify against the baseline | `.claude/bin/verification.py:715-738` | `_classify` reads `passed`, the baseline and the failing lines, never the exit: a phase that failed at baseline and has no new failing line is a "pre-existing failure", which does not block | read |
| Who is blamed | `.claude/bin/verification.py:741-761` | `_suspects` attributes the `_scan` of a blocking phase to the packages whose files it names; a command that never started has an empty one | read |
| What a stop shows of a phase | `.claude/bin/pipeline_parts.py:209-216` | new failures, else failing lines, else the tail | read |
| The names a report holds | `.claude/bin/command_log.py:297-298` | `ran_names(manifest, key)`: every test of the report, or None without one | read |

What Windows PowerShell prints when the policy refuses a script, in any language of the system (the sentence above them is translated, these two lines are not; that sentence names the help topic `about_Execution_Policies`, which is what PowerShell 7's shorter form keeps, from memory and not checked on a machine):
```
    + CategoryInfo          : SecurityError: (:) [], PSSecurityException
    + FullyQualifiedErrorId : UnauthorizedAccess
```
Must not change: a failure without those marks; a failure with them whose report holds tests (the runner ran, and a test printed the text); a pass.

## 5. Data model
No new stored data. A refused result is `{"code": 126, "tail": [*tail, POLICY_REFUSED], "scan": [], ...}` with `lines`, `report` and `names` as the command left them. The empty `scan` is what a command that never started has: the refused script's path, which the output names, must not blame the package that owns it.

## 6. Contracts between modules
```python
# .claude/bin/command_log.py
POLICY_RE = re.compile(r"\bPSSecurityException\b|\bFullyQualifiedErrorId\s*:\s*UnauthorizedAccess\b"
                       r"|\babout_Execution_Policies\b")
POLICY_REFUSED = ("PowerShell's execution policy refused a script, so the command did not complete. An agent never "
                  "changes that policy: a person allows scripts for their user (Set-ExecutionPolicy -Scope CurrentUser "
                  "RemoteSigned).")
# A runner that counted a test did run: the refused script was another one, such as the user's profile. Pester's
# "Container failed: 1" counts files, and "Passed: 0" counts nothing.
TESTS_RAN_RE = re.compile(r"(?i)\b[1-9]\d*\s+(?:tests?|specs?|passed|passing|failed|failing|failures?|errors?)\b"
                          r"|(?<!container )\b(?:tests|passed|failed|failures|errors|total)\s*:\s*[1-9]"
                          r"|^\s*--- (?:FAIL|PASS)\b")

def policy_refused(code, lines, reported):
    """True for a failed command (code not 0, and not 124, 126 or 127) whose output lines carry one of the policy's
    marks, whose report holds no test (reported) and whose output counts none (TESTS_RAN_RE)."""
# .claude/bin/reports.py: has_cases(path), whether a report holds a testcase or test-case element
# .claude/bin/unrun_scan.py: ran_any(manifest, key), has_cases of the command's report
```
- `_run_once`: right after `result` is built, when `policy_refused(code, [*lines, *tail], ran_any(manifest, key))`, `code` becomes 126 and `result` gets that code, `tail + [POLICY_REFUSED]` and an empty `scan`. The rest of the function runs as today with the new code: nothing is stored in the cache, the waiting callers' copy and the log line carry 126.
- `acceptance_result`: for 124, 126 and 127 the verdict is the sentence of today; when `command_log.POLICY_REFUSED in result["tail"]` it is that sentence, then `": "`, then `POLICY_REFUSED`.
- `_classify`: a phase that did not pass and whose `tail` holds `POLICY_REFUSED` (`ph.get("tail") or []`: the quality phase may have none) gets the status `fails`, before the comparison with the baseline. `baseline_passed` is set as today.
- `acceptance_phase`: a refused phase also carries `"tail": [POLICY_REFUSED]`, since the phase keeps no tail and a stop shows a phase's lines, not its verdict.
- The bare word `UnauthorizedAccessException` (a file a test could not open) is not a mark.

## 7. Conventions
The repository's own: lines of 120 characters, functions of 60 lines, `verification.py` under 800 lines (782 today: at most ten more). No model, no network.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-013 · A refused script is a command that could not be run
  - Scenario: a manifest whose acceptance command is a Python one-liner that prints PowerShell's two lines and exits 1; no report.
  - Action: `command_log.run_logged(manifest, "acceptance", cmd, "t")`, then `verification.acceptance_result(manifest, "red")` and `"green"`.
  - Expected: code 126; the last tail line is `POLICY_REFUSED`; `ok` False and a verdict that starts with "ERROR" and ends with `POLICY_REFUSED` for both expectations; a second call runs the command again (`cached` False), also with `replay_failure`; the log line's exit is 126. Each of the three marks alone is enough.
  - Must not: answer "RED, as it should be before the code"; keep the result in the cache.
  - Check: `.claude/bin/test_cycle_zzv.py`
  - WP: WP-01

- AC-014 · Every other failure stays as it is
  - Scenario: the same command without the marks; with only the word `UnauthorizedAccessException`; with the marks and exit 0; with the marks and a report that holds a failing test; with the marks (a refused profile) and a runner's count of tests.
  - Action: as AC-013.
  - Expected: the command's own code (1, 1, 0, 1, 1), no `POLICY_REFUSED` in the tail, the verdict "RED, as it should be before the code" for the failures under `red`.
  - Must not: turn a real red into an error.
  - Check: `.claude/bin/test_cycle_zzv.py`
  - WP: WP-01

- AC-015 · A refused phase of verify blocks and blames nobody
  - Scenario: a baseline whose `tests` phase failed with no failing line; at verify the command prints the marks and the path of a file a package owns, and exits 1. The same with a baseline that passed, and with none.
  - Action: `agentic.py verify` in a temporary repository.
  - Expected: exit 3, `blocking` holds `tests`, its status is `fails`, its exit 126, its tail ends with `POLICY_REFUSED`, `suspects` is empty.
  - And: with an acceptance command that is refused, the acceptance phase of verify is `fails`, blames nobody, and its verdict and tail end with `POLICY_REFUSED`.
  - Must not: say "pre-existing failure" with `ok` true; start a fix of a package.
  - Check: `.claude/bin/test_cycle_zzv.py`
  - WP: WP-01

- AC-016 · The guide says it
  - Action: read the guide.
  - Expected: `docs/how-it-works.md`, right after the paragraph that starts "Each verify, baseline, acceptance or suite command may take", holds one paragraph with "execution policy", "126" and `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`, and says that a policy set by the organisation (Group Policy) wins over it.
  - Must not: tell the reader to set the policy for the machine, or to `Bypass`.
  - Check: `.claude/bin/test_cycle_zzv.py`, marked `FLOW_REPO_ONLY`.
  - WP: WP-01

### Work packages

#### WP-01 · The refusal is a 126
- Wave: 1. Files: section 4. ACs: AC-013, AC-014, AC-015, AC-016.
- Patterns to mirror: `.claude/bin/command_log.py:36-39` (a fixed tail line), `.claude/bin/command_log.py:288-305`, `.claude/bin/verification.py:188-205`.
- Gotchas:
  - `lines` holds the last 200 output lines and `tail` fewer: look in both, the marks are the last thing PowerShell prints;
  - the code must change before the two `_store` calls and before `_append`, or the refusal is kept in the cache and replayed at the red close after the person has allowed scripts;
  - `names` also holds an NUnit report's suites, so it does not say that a test ran: `ran_any` does;
  - the hook path imports `command_log`: it needs `import re`, standard library, and no other new import;
  - in `_classify` the new branch comes after `passed` and before the two branches of a failed baseline.
- Validation: `python3 -m unittest discover -s .claude/bin -p "test_*.py"`, `-s acceptance`, `-s qa`, `-s bench`, `-s bench/acceptance`, `node .claude/bin/test_workflow.mjs`, `python3 .claude/bin/agentic.py quality`, `python3 .claude/shared/shared_texts.py --check`.

```json wp-manifest
{
  "maintainer": true,
  "flow_version": "2.46.0",
  "stack": ["python"],
  "allow_bash": ["Bash(python3 -m unittest:*)"],
  "acceptance": {"files": [".claude/bin/test_cycle_zzv.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_zzv.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": [], "codemap": null},
  "pins": {"literals": [], "untouched": [
    {"file": "acceptance/test_docs.py", "reason": "it only checks that the README links to how-it-works.md"}]},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [],
     "files": [".claude/bin/command_log.py", ".claude/bin/reports.py", ".claude/bin/unrun_scan.py", ".claude/bin/verification.py", "docs/how-it-works.md"],
     "acs": ["AC-013", "AC-014", "AC-015", "AC-016"],
     "mirror": [".claude/bin/command_log.py:36-39", ".claude/bin/command_log.py:288-305", ".claude/bin/verification.py:188-205"]}
  ]
}
```

## 9. Test strategy
The acceptance file first, red on main. It runs real child processes of `sys.executable` (no network), in a temporary state folder, as the tests of the command cache do. Then every suite as CI runs it, those the manifest's `verify` leaves out included.

## 10. Decisions
| Decision | Discarded | Why |
|---|---|---|
| The refusal becomes code 126 where the result is made | A new key that each reader checks | The readers that look at the exit already treat 126 as "could not be run": the verdict, the stop gate, the cache, the baseline, the documentation's check (`lint_scan.py:224`). Only `_classify` does not look, and it is changed. |
| Three marks, any one | The translated sentence; the bare exception word | The sentence changes with the system's language; `UnauthorizedAccessException` is also what a test prints when it cannot open a file. |
| A report with a test, or an output that counts one, keeps the command's own code | The marks alone | When tests ran, the runner was not refused: a test printed the text, or the user's profile was refused before it, and the red is real. Found by the code review, as was the count of NUnit's suites as tests. |
| The message speaks to a person | "Allow scripts" | Agents read it too, and one could loosen the machine's policy. |
| The remedy is the user's scope, `RemoteSigned` | `Bypass`, or the machine's scope | The least that lets local scripts run; the PowerShell rules keep `Bypass` for the CI command line. |
| `doctor` does not read the policy | A check on Windows | It would start PowerShell on every `doctor`; the refusal now says the remedy itself. |

## 11. Risks and open questions
- Added after the second code review, and not in the contracts above: a mark whose error names the user's `profile.ps1` does not count, since PowerShell goes on to run the command; `tests 3`, `fail 2` and `not ok 1` (TAP, `node --test`) count as tests that ran, but a count of errors does not (a compiler prints one), nor npm's `app@1.2.3 test`; an error of Windows PowerShell is judged whole, up to its `FullyQualifiedErrorId`, and left out when it names the profile, also as the one that loaded a refused module; in PowerShell 7, one line each, the last script named before the mark is the one refused; a bare total or a count of files counts no tests; and a report that exists and cannot be read counts as a runner that ran (`has_cases` gives None).
- Not seen on a real Windows machine: the two lines are those the field report quoted, and the tests print them from a Python child. The third mark, for PowerShell 7, is from memory.
- A policy set by the organisation wins over the user's scope: the guide says so; the message does not.
- A failure that prints a mark with no report and no count of tests gets an ERROR where a red was due, and the run stops for a person with the remedy. Rare, and it errs to the safe side.
- One refused file beside others whose tests ran keeps the command's own code.
- Rollback: revert the commit.

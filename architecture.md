# Architecture: a shell write outside an agent's zone is refused when it happens, and a misplaced QA file no longer costs the fix cycle (issue 154; agentic-flow 2.24.3)
Type: fix · Size: standard

## 1. Goal

In the xmm-test-tool run `wf_13c46d11-608` (Windows, PowerShell), QA wrote its test file outside its zone with a Bash heredoc and reported three real implementation defects of WP-01. The hook checks where the Write and Edit tools write, but not where a shell command writes (`guardrail.bash_rules` only matches forbidden patterns), so nothing refused the write; `close-stage qa` found it afterwards, and both engines stopped the run before the fix cycle, so the three legitimate defects were never fixed. After this change: (a) the hook reads the files a Bash command writes (redirections, heredocs, `tee`, `Set-Content`/`Add-Content`/`Out-File`/`New-Item`, `cp`/`mv`/`Copy-Item`/`Move-Item`, `touch`) and refuses one inside the repository that is outside the agent's zone; (b) with the user's decision, when QA's stage closes with files outside its zone and QA reported owned implementation defects, those files become a pending item for a person and the fix cycle runs anyway; (c) scratch output an agent needs (a test report such as `c11.xml`) goes to `.agentic-tmp/`, which the flow ignores.

## 2. Scope

### Included

- `.claude/bin/shell_writes.py` (new): the write targets of a Bash command.
- The hook: `bash_rules` refuses a shell write inside the repository and outside the agent's zone.
- `DEFAULT_IGNORE` gains `.agentic-tmp/`; a shell write there is allowed.
- Both engines: after QA, a close that failed only because of files outside QA's zone records them as a pending item and the fix cycle runs.
- The common rules: where scratch output goes.
- Release 2.24.3.

### Excluded (non-goals)

- The branch where QA reported no owned defects: a misplaced file still stops the run there, as today.
- Writes a program makes by itself (`pytest --junitxml=x`, `Invoke-Pester -OutputFile x`, a script that writes a file): the hook cannot see them; `close-stage` still finds them.
- Adding `.agentic-tmp/` to the project's `.gitignore`.
- Issues 165, 166, 169 (cycle B) and 150, 161's follow-up and 118 (cycle C).

## 3. Stack

Python 3.9+ (standard library only) and the Node.js the CI uses for `test_workflow.mjs`. No new dependency.

- Unit and acceptance: `python3 -m unittest discover -s .claude/bin -p "test_*.py"`
- The workflow: `node .claude/bin/test_workflow.mjs`
- Quality limits: `python3 .claude/bin/agentic.py quality`

## 4. Repository structure

```
.claude/bin/shell_writes.py              WP-01  new: write_targets(command)
.claude/bin/test_shell_writes.py         WP-01  new: unit cases (Annex A)
.claude/bin/guardrail.py                 WP-01  bash_rules(owner_id, cmd, cwd): the shell-write rule
.claude/bin/stage.py                     WP-01  DEFAULT_IGNORE gains ".agentic-tmp/"
.claude/bin/installer.py                 WP-01  INSTALL_BIN gains shell_writes
.claude/bin/pipeline_parts.py            WP-02  outside_zone_files, only_outside_zone
.claude/bin/pipeline.py                  WP-02  the QA close in the fix branch
.claude/workflows/agentic-implement.js   WP-02  the same, with mirrors
.claude/bin/conformance.json             WP-02  two scenarios (Annex B)
.claude/rules-library/common.md          WP-03  ## Commands: .agentic-tmp/
.claude/agents/qa.md                     WP-03  where QA's files go
docs/how-it-works.md                     WP-03
.claude-plugin/plugin.json               WP-03  2.24.3
.claude/bin/upgrade.py                   WP-03  NOTES["2.24.3"]
.claude/flow-budget.json                 WP-03
.claude/bin/test_acceptance_v222.py      WP-03  its version pin (line 229)
.claude/bin/test_outside_zone.py         AT     the acceptance tests of this design
.claude/quality-baseline.json            by hand: agentic-implement.js's stored lines (section 11)
.claude/flow-history.json                by hand, last commit
```

`.claude/rules/agentic/common.md` is the git-ignored copy `rules-sync` writes; run `python3 .claude/bin/agentic.py rules-sync` right after editing the library file.

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| `guard` calls `bash_rules(owner_id, command)` for a Bash call of an agent with a zone; the payload's `cwd` is in `data` | `.claude/bin/guardrail.py:428-450` | `bash_rules` gains `cwd` (`data.get("cwd")`) | read |
| `bash_rules` matches `FORBIDDEN_BASH` and runs `whole_suite_rule` | `.claude/bin/guardrail.py:393-398` | The shell-write rule runs after them | read |
| `write_rules`: resolve the path against `cwd` or `ROOT`, refuse outside the repo, refuse the plan, `.claude/`, the archive and the code map, refuse a path the owner does not own | `.claude/bin/guardrail.py:400-426` | The shell rule mirrors it, except that a target outside the repository is allowed (temporary files) | read |
| `owns(pattern, path)`, `ignored(path, patterns)`, `flow_path_refused(path)` | `.claude/bin/core.py:281-325` | Reused as they are | read |
| `DEFAULT_IGNORE` and how `check_stage` filters changed paths with it and the manifest's `ignore` | `.claude/bin/stage.py:31-32`, `.claude/bin/stage.py:161-164` | `.agentic-tmp/` added there is ignored by every stage | read |
| `INSTALL_BIN` lists every shipped module; a test requires every module of `.claude/bin` to be in it | `.claude/bin/installer.py:20-22` | Add `shell_writes` | read |
| `guardrail.py` has 732 lines (limit 800) | `.claude/bin/guardrail.py:1-732` | The parser lives in its own module | read |
| `close-stage` prints `OUTSIDE OWNERSHIP (no owner of this stage owns these files):` then one indented line per path | `.claude/bin/stage.py:181-186` | `outside_zone_files` reads those lines | read |
| Other reasons a close fails: `git state changed during the stage`, `GUARDRAIL HOOK SAW NO FLOW AGENT`, `CONTENT NOT ALLOWED` | `.claude/bin/stage.py:186-208` | With any of them the run stops as today | read |
| Python engine, QA with owned defects: `close_seq([close_qa, open-stage W])`, stop on a failed close | `.claude/bin/pipeline.py:731-735` | Changed: C3 | read |
| Native engine, the same | `.claude/workflows/agentic-implement.js:1054-1058` | Changed: C3 | read |
| `qa_pending` / `qaPending` are reset to the baseline at the start of every QA round (`.claude/bin/pipeline.py:713`, `.claude/workflows/agentic-implement.js:1040`); `pending_now` / `pendingNow` join every pending list | `.claude/bin/pipeline.py:65-76`, `.claude/bin/pipeline.py:162-164`, `.claude/workflows/agentic-implement.js:424-429` | The outside-zone item goes in a list of its own (`outside_zone_pending` / `outsideZonePending`), kept across QA rounds and joined in `pending_now` / `pendingNow` | read |
| `compat.split` replaces `\` with `/` before `shlex.split`, on Windows only | `.claude/bin/compat.py:89-93` | `write_targets` does it on every platform | read |
| `seq_retry` / `seqRetry` open a stage on its own | `.claude/bin/pipeline.py:106-118`, `.claude/workflows/agentic-implement.js:126-135` | Used to open the fix wave after the failed close | read |
| `pipeline.py` 779 lines (limit 800); `agentic-implement.js` 1064 lines against its stored 1037 + 30 | `.claude/quality-baseline.json:22-60` | Python helpers go in `pipeline_parts.py` (162 lines); the JS stored size is raised by hand | read |
| The existing scenario `QA wrote outside its zone` (QA passes, no owned defects) | `.claude/bin/conformance.json:321-327` | Unchanged: it still stops | read |
| `.claude/bin/test_agentic.py:1103` expects `close-stage qa` to exit 3 for a write outside the zone | `.claude/bin/test_agentic.py:1095-1104` | Unchanged | read |

## 5. Data model

```
pending item (new type):
{"type": "outside zone", "severity": "high", "zone": "QA", "files": ["c11.xml", "t.ps1"],
 "problem": "QA wrote files outside its zone: move or delete them, then rerun QA"}
```

`SCRATCH_DIR = ".agentic-tmp/"` (in `stage.py`, added to `DEFAULT_IGNORE`).

## 6. Contracts between modules

### C1 · `shell_writes.write_targets(command)` → list of str (WP-01)

The paths a Bash command writes, unquoted and with every `\` turned into `/`, in order, each once. Rules, applied in this order (Annex A holds the cases):

- Every `\` in the command becomes `/` first, on every platform (`shlex` in POSIX mode would drop it: `qa\t.ps1` would read `qat.ps1`).
- Heredoc bodies (from `<<WORD`, `<<-WORD`, `<<'WORD'`, `<<"WORD"` to the line that is `WORD`) are removed before anything else is read.
- The command is split into segments at `&&`, `||`, `;`, `|` and newlines outside quotes. Each segment is read on its own, in order:
  - Outside quotes, a redirection `>`, `>>`, `N>`, `N>>`, `&>` gives its target, except `&N` (`2>&1`), `/dev/null`, `$null`, `NUL`/`nul`. The redirection and its target are then removed from the segment, so the rules below never see them (`cp a b 2>/dev/null` gives `b`).
  - The rest is split into tokens with `shlex.split(..., posix=True)`; a segment that cannot be split is skipped.
  - `tee` [options]: every non-option argument.
  - `touch`: every non-option argument.
  - `cp`/`mv` [options] SRC... DEST: the last argument.
  - `Set-Content`, `Add-Content`, `Out-File`, `New-Item` (case-insensitive): the value of `-Path`, `-FilePath` or `-LiteralPath`, else the first positional argument.
  - `Copy-Item`, `Move-Item`: the value of `-Destination`, else the second positional argument.
  - `cd D`, `Set-Location D`, `pushd D` with a literal `D`: later relative targets are joined to `D` (`D/target`); successive relative `cd`s add up (`cd a && cd b` → `a/b/`), an absolute one replaces the prefix; a `cd` whose `D` holds `$`, `` ` ``, `*` or `~` ends the collection (returns what was found before it).
- `powershell`/`pwsh` with `-Command`/`-c` (case-insensitive): its argument is read again with the same rules, as a command of its own.
- A target holding `$`, `` ` ``, `*`, `~` or `%` is skipped (not resolvable).
- Never raises: on any internal error it returns what it found so far.

### C2 · The hook's shell-write rule (WP-01)

`bash_rules(owner_id, cmd, cwd)`: after today's rules, for each target of `write_targets(cmd)`:

- The path is joined with `cwd` (or `ROOT`) when relative and resolved with `Path.resolve()`, as `write_rules` does (`.claude/bin/guardrail.py:405-407`), then made relative to `ROOT`; a target written with a trailing `/` gets it back after `relative_to` (`resolve` drops it). A target outside the repository is allowed.
- Checked first, as in `write_rules`: the protected paths below are refused even when an ignore pattern would match them.
- Allowed inside the repository: a path the owner owns (`owns(f, rel)` for one of its files, a target ending in `/` matched as a directory), a path `ignored(rel, DEFAULT_IGNORE + manifest ignore)`, or a declared report path (`report_paths(manifest)`).
- Refused with `block`: `architecture.md`, `.claude/...`, the archive and the code map, with `write_rules`' message; any other path with `"{owner}: this command writes {rel}, which is outside your zone ({files}). Write inside your zone, or put a scratch file (a report, a log) under .agentic-tmp/."`
- An owner that is not in the manifest: the command goes through (the claim rules already deal with it).
- Fails open: an error reading the manifest or the targets lets the command through, with a `[agentic guard]` line on stderr; `close-stage` still checks the stage.

### C3 · The engines after QA (WP-02)

```python
# pipeline_parts.py
def outside_zone_files(output)      # -> list of str: the indented lines right after "OUTSIDE OWNERSHIP", stripped
                                    #    (\r included), stopping at the first line that is not indented
def only_outside_zone(output)       # -> bool: "OUTSIDE OWNERSHIP" present and none of the other close failures
```
JS mirrors `outsideZoneFiles`, `onlyOutsideZone`. The other failures are the strings `git state changed during the stage`, `GUARDRAIL HOOK SAW NO FLOW AGENT`, `CONTENT NOT ALLOWED`.

In the branch where QA reported owned implementation defects (`eligible` not empty): when `close-stage qa` fails and `only_outside_zone(output)` holds, the engine appends Section 5's item (with `outside_zone_files(output)`) to a new list `outside_zone_pending` / `outsideZonePending` (declared beside `qa_pending` / `qaPending`; not reset between QA rounds, since `qa_pending` is reset to the baseline at each round; an item with the same `files` is not added twice), adds that list to `pending_now` / `pendingNow` right after the QA items, refreshes `run.pending`, opens the fix wave with `seq_retry`/`seqRetry([open-stage W], "open-stage W")` (the label is the command, so `gates` and `gate_calls` agree between engines; stopping as today if it cannot be opened), and runs the fix cycle. The branch lives in its own method, `Pipeline.qa_outside_zone(fin_output, first_wave)` and the JS twin `qaOutsideZone`, called from the failed-close line. Any other close failure stops as today. The branch with no owned defects is unchanged.

## 7. Conventions

- Mirror the surrounding code: plain functions with a docstring that states the rule; JS mirrors name their Python twin in a comment.
- A guardrail that cannot decide lets the call through and says so on stderr.
- CI runs Python 3.9: no `X | None`. Functions within 60 lines, lines within 120 characters.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · The hook refuses a shell write outside the agent's zone (#154 a)
  - Scenario: a temporary repo (`test_agentic.Repo`, QA's zone `qa/`, WP-01 owns `src/a.py`); Bash calls through `agentic.py hook` with `AGENTIC_WP=QA`.
  - Action: `cat > t.ps1 <<'EOF'\nx\nEOF`; `Get-Date | Out-File -FilePath c11.xml`; `cd src && echo x > a.py`; `powershell -NoProfile -Command "Set-Content -Path 'src/a.py' -Value 1"`.
  - Expected: each exits 2 with `outside your zone` and the path (`t.ps1`, `c11.xml`, `src/a.py`, `src/a.py`).
  - Must not: refuse `cat > qa/t.ps1 <<'EOF' ...`, `pytest -q 2>&1 | tail -n 80`, `echo x > .agentic-tmp/c11.xml`, `echo x > /tmp/scratch.txt`, `echo x > $OUT`, or the same refused commands with no owner.
  - Check: `test_outside_zone.py`, `test_ac_001_*`; fails on `main`
  - WP: WP-01

- AC-002 · The write targets of a command (Annex A)
  - Scenario: the cases of Annex A.
  - Action: `shell_writes.write_targets`.
  - Expected: each case's list, exactly.
  - Must not: raise on `"`, `cat <<EOF` without its end, or an empty string.
  - Check: `test_outside_zone.py`, `test_ac_002_*`
  - WP: WP-01

- AC-003 · `.agentic-tmp/` never counts as a change
  - Scenario: a temporary repo; `open-stage qa`; one hook call is recorded for QA (`Repo.as_agent(wp="QA")`, `.claude/bin/test_agentic.py:66-68`), so the close does not report `GUARDRAIL HOOK SAW NO FLOW AGENT`; QA writes `qa/t.py` and `.agentic-tmp/c11.xml`.
  - Action: `close-stage qa QA=pass`.
  - Expected: exit 0; the output names `qa/t.py` and not `.agentic-tmp/c11.xml`.
  - Must not: hide a file outside the zone and outside `.agentic-tmp/` (a `c11.xml` at the root still gives `OUTSIDE OWNERSHIP`).
  - Check: `test_outside_zone.py`, `test_ac_003_*`
  - WP: WP-01

- AC-004 · A misplaced QA file is pending, and the fix cycle runs (#154 b)
  - Scenario: Annex B, scenario 1.
  - Action: both engines run it.
  - Expected: they agree on every compared key; `fix_cycles` is 1; `implementer:WP-02 (fix)` runs; `pending` contains `outside zone`; the result is `REVIEW`; the Python result's item lists `files` `["c11.xml"]`.
  - Must not: run the fix cycle when the close also says `git state changed during the stage` (Annex B, scenario 2, stops at `qa` with today's detail).
  - Check: `test_outside_zone.py`, `test_ac_004_*`, running the named scenario in both engines as `.claude/bin/test_acceptance_v222.py:79-102` does (skips the native engine without Node)
  - WP: WP-02

- AC-005 · Parsing the close's output
  - Scenario: outputs: `QA: 1 file(s) changed: qa/t.py\nOUTSIDE OWNERSHIP (no owner of this stage owns these files):\n  c11.xml\n  t.ps1\nRESULT: REVIEW`; the same with `git state changed during the stage: HEAD` added; `RESULT: OK`.
  - Action: `outside_zone_files`, `only_outside_zone`.
  - Expected: `["c11.xml", "t.ps1"]` and `True`; the same files and `False`; `[]` and `False`.
  - Must not: count `RESULT:` or `QA:` lines as paths.
  - Check: `test_outside_zone.py`, `test_ac_005_*`
  - WP: WP-02

- AC-006 · Agents are told where scratch output goes, and release 2.24.3
  - Scenario: the repository after the change.
  - Action: read the rule, agent and release files; run `agentic.py quality`.
  - Expected: `.claude/rules-library/common.md`'s `## Commands` has a line with `.agentic-tmp/`; `qa.md` has a line with `.agentic-tmp/`; plugin version at least 2.24.3; the key after `"2.24.3"` in `upgrade.NOTES` is `"2.24.2"` and names issue 154; `docs/how-it-works.md` names `.agentic-tmp/` and `outside zone`, and not `2.24.3`; `quality` exits 0.
  - Must not: leave `test_acceptance_v222.py`'s exact pin on the old version.
  - Check: `test_outside_zone.py`, `test_ac_006_*` (the release part in the flow's own repo only)
  - WP: WP-03

### Work packages

#### WP-01 · The shell-write rule

- Wave: 1.
- Files: `.claude/bin/shell_writes.py`, `.claude/bin/test_shell_writes.py`, `.claude/bin/guardrail.py`, `.claude/bin/stage.py`, `.claude/bin/installer.py`.
- Implements C1 and C2.
- ACs: AC-001, AC-002, AC-003.
- Patterns to mirror: `.claude/bin/guardrail.py:400-426` (`write_rules`); `.claude/bin/guardrail.py:393-398` (`bash_rules`); `.claude/bin/stage.py:31-32`.
- Gotchas: heredoc bodies hold text, not commands: strip them first; a `>` inside quotes is not a redirection; `guardrail.py` must stay under 800 lines; `shell_writes` must not import `guardrail` or `core` (it is pure text handling).
- Validation: `python3 -m unittest discover -s .claude/bin -p test_shell_writes.py`; `python3 -m unittest discover -s .claude/bin -p test_outside_zone.py -k ac_001 -k ac_002 -k ac_003`; `python3 -m unittest discover -s .claude/bin -p test_guardrail.py`.

#### WP-02 · Both engines after QA

- Wave: 1.
- Files: `.claude/bin/pipeline_parts.py`, `.claude/bin/pipeline.py`, `.claude/workflows/agentic-implement.js`, `.claude/bin/conformance.json`.
- Implements C3.
- ACs: AC-004, AC-005.
- Patterns to mirror: `.claude/bin/pipeline.py:711-740`; `.claude/workflows/agentic-implement.js:1036-1062`; `.claude/bin/pipeline_parts.py:95-100` (`gate_line`, a parser of close output).
- Gotchas: quality caps function length against `.claude/quality-baseline.json`: `Pipeline.judge` (`.claude/bin/pipeline.py:675-739`) has 65 lines against a stored 73 and `runAfterPlan` in the JS has 114 against 128, so the new branch goes in its own method; no new line over 120 characters (both files are at their stored long-line counts); run `python3 .claude/bin/agentic.py quality` before DONE; `qa_pending` is reset at the start of every QA round, so an item put there is lost after QA's re-check: use the new list; the failed close in `close_seq([close_qa, open-stage W])` means `open-stage W` did not run, so open it separately; `agentic-implement.js` has 3 lines of room under its quality allowance: the stored size is raised by hand (section 11).
- Validation: `node .claude/bin/test_workflow.mjs`; `python3 -m unittest discover -s .claude/bin -p test_pipeline.py`; `python3 -m unittest discover -s .claude/bin -p test_outside_zone.py -k ac_004 -k ac_005`.

#### WP-03 · Text, docs and release 2.24.3

- Wave: 2.
- Files: `.claude/rules-library/common.md`, `.claude/agents/qa.md`, `docs/how-it-works.md`, `.claude-plugin/plugin.json`, `.claude/bin/upgrade.py`, `.claude/flow-budget.json`, `.claude/bin/test_acceptance_v222.py`.
- ACs: AC-006.
- Patterns to mirror: `.claude/rules-library/common.md:56-60`; `.claude/bin/upgrade.py:156-163`.
- Text: the existing lines that tell agents to write a command's output to a file (`## Commands` in common.md, qa.md's step 5) name `.agentic-tmp/` as the place; in `## Commands`, a file a command writes that is not part of your work (a test report, a log) goes under `.agentic-tmp/`, which the flow ignores; a shell write outside your zone is refused. In `qa.md`'s step 7: QA's test files go in its zone; reports and logs under `.agentic-tmp/`. In `how-it-works.md`: the shell-write rule and the `outside zone` pending item.
- Gotchas: keep green `.claude/bin/test_release_claims.py:96-106` and `.claude/bin/test_short_outputs.py:226-234`, which pin lines of `## Commands` and qa.md (edit those lines, do not remove their words); acceptance files write old versions split (`"2.24." + "2"`); `NOTES["2.24.3"]` goes directly above `"2.24.2"` (`.claude/bin/upgrade.py:156`); run `agentic.py rules-sync` after editing the library; `test_acceptance_v222.py:229` becomes `"2.24.3"`; the budget is measured last; `flow-history.json` is regenerated last.
- Validation: `python3 -m unittest discover -s .claude/bin -p "test_*.py"`, all green; `python3 -m unittest discover -s acceptance`; `python3 -m unittest discover -s qa`; `node .claude/bin/test_workflow.mjs`; `python3 .claude/bin/agentic.py quality`.

```json wp-manifest
{
  "maintainer": true,
  "stack": ["python", "typescript"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(node .claude/bin/test_workflow.mjs)", "Bash(python3 .claude/bin/agentic.py quality)"],
  "acceptance": {"files": [".claude/bin/test_outside_zone.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_outside_zone.py"},
  "verify": {"build": "python3 -m unittest discover -s bench -p \"test_*.py\"", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s bench/acceptance", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": ["docs/assets/"], "codemap": null},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [], "files": [".claude/bin/shell_writes.py", ".claude/bin/test_shell_writes.py", ".claude/bin/guardrail.py", ".claude/bin/stage.py", ".claude/bin/installer.py"],
     "acs": ["AC-001", "AC-002", "AC-003"], "mirror": [".claude/bin/guardrail.py:400-426", ".claude/bin/guardrail.py:393-398", ".claude/bin/stage.py:31-32"]},
    {"id": "WP-02", "wave": 1, "depends_on": [], "files": [".claude/bin/pipeline_parts.py", ".claude/bin/pipeline.py", ".claude/workflows/agentic-implement.js", ".claude/bin/conformance.json"],
     "acs": ["AC-004", "AC-005"], "mirror": [".claude/bin/pipeline.py:711-740", ".claude/workflows/agentic-implement.js:1036-1062", ".claude/bin/pipeline_parts.py:95-100"]},
    {"id": "WP-03", "wave": 2, "depends_on": ["WP-01", "WP-02"], "files": [".claude/rules-library/common.md", ".claude/agents/qa.md", "docs/how-it-works.md", ".claude-plugin/plugin.json", ".claude/bin/upgrade.py", ".claude/flow-budget.json", ".claude/bin/test_acceptance_v222.py"],
     "acs": ["AC-006"], "mirror": [".claude/rules-library/common.md:56-60", ".claude/bin/upgrade.py:156-163"]}
  ]
}
```

## 9. Test strategy

- Unit: `test_shell_writes.py` (WP-01).
- Acceptance: `test_outside_zone.py`, written first; AC-001 fails on `main`.
- Expected red until their owners land: `test_lean`'s budget until WP-03.
- Executed by hand (`"maintainer": true`).

## 10. Decisions

| Decision | Discarded | Why |
|---|---|---|
| The misplaced file becomes a pending item and the fix cycle runs (user's choice) | Sending it back to QA; stopping as today | No legitimate defect is lost; a person moves the file |
| A shell write outside the repository is allowed | Refusing it as `write_rules` does | Temporary files under `/tmp` are what the rules ask agents to use |
| A parser of write targets in its own module, matching common forms | A full shell parser; refusing every redirection | The forms of the field case and the usual ones are covered; anything it cannot resolve is left to `close-stage` |
| `.agentic-tmp/` as the scratch folder, in `DEFAULT_IGNORE` | `.claude/state/` | Claude Code does not let the flow's agents write under `.claude/` |
| The branch without owned defects is unchanged | Converting it too | The user's decision covered the case with defects; without them the run has nothing to fix and a person decides |
| Version 2.24.3 | 2.25.0 | A fix |

## 11. Risks and open questions

- The parser covers common forms only: `bash -c "..."`, `python -c "open(...).write()"`, `xargs`, `find -exec`, `dd of=`, `sed -i`, and writes programs make by themselves are not seen; `close-stage` still catches them.
- A wrong parse could refuse a harmless command (a path the agent owns under a `cd` the parser misreads). The refusal names the path, and the agent can rewrite the command.
- `agentic-implement.js` is at 1064 lines against an allowance of 1067: the person executing the plan raises its stored `lines` in `.claude/quality-baseline.json` by the lines WP-02 adds, right after WP-02 and before WP-03 (whose validation and AC-006 run `quality`), and says so in the PR.
- `verify` does not run `acceptance/` and `qa/`; WP-03's validation runs them.
- Rollback: install 2.24.2.

## Annex A · Write targets

| Command | `write_targets` |
|---|---|
| `cat > qa/x.ps1 <<'EOF'\nline > other.txt\nEOF` | `["qa/x.ps1"]` |
| `echo hi >> notes.md` | `["notes.md"]` |
| `pytest -q 2>&1 \| tail -n 80` | `[]` |
| `cmd > /dev/null 2>&1` | `[]` |
| `Get-Date \| Out-File -FilePath c11.xml` | `["c11.xml"]` |
| `Get-Date \| Out-File -FilePath qa\c11.xml` | `["qa/c11.xml"]` |
| `cp a.txt b.txt 2>/dev/null` | `["b.txt"]` |
| `Set-Content src/a.ps1 'x'` | `["src/a.ps1"]` |
| `Add-Content -Path "qa/b.ps1" -Value x` | `["qa/b.ps1"]` |
| `New-Item -ItemType File -Path qa/c.ps1` | `["qa/c.ps1"]` |
| `echo x \| tee -a log.txt other.txt` | `["log.txt", "other.txt"]` |
| `cp src/a.py backup/a.py` | `["backup/a.py"]` |
| `mv -f a.txt b/` | `["b/"]` |
| `Copy-Item a.ps1 -Destination qa/a.ps1` | `["qa/a.ps1"]` |
| `echo x > $OUT` | `[]` |
| `cd qa && cat > t.ps1 <<EOF\nx\nEOF` | `["qa/t.ps1"]` |
| `powershell -NoProfile -Command "Set-Content -Path 'qa/d.ps1' -Value 1"` | `["qa/d.ps1"]` |
| `echo "a > b"` | `[]` |
| `Get-Process > $null` | `[]` |
| `touch qa/e.ps1 qa/f.ps1` | `["qa/e.ps1", "qa/f.ps1"]` |
| `echo x > out.txt; echo y > out.txt` | `["out.txt"]` |

## Annex B · Conformance scenarios

1. `QA wrote outside its zone with owned defects: the fix cycle runs`: QA's first report is `FAIL` with one implementation defect (`id` `D1`, `severity` `high`, `wp` `WP-02`, `kind` `implementation`); the first `close-stage qa` (with `times` 1) exits 3 with `QA: 1 file(s) changed: qa/test_d1.py\nOUTSIDE OWNERSHIP (no owner of this stage owns these files):\n  c11.xml\nRESULT: REVIEW`; QA's re-check is `PASS`.
2. `QA wrote outside its zone and moved git state: the run stops`: the same, with `git state changed during the stage: HEAD` before `RESULT: REVIEW`.

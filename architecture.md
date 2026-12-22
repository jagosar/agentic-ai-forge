# Architecture: package I of #244 and the cost of the review: a blocked part of a split finding is handed over to the package that can fix it, a stale build is rebuilt in a fix wave, and the review's groups and calls are recorded (issues 332, 333, 334; agentic-flow 2.42.0)
Type: fix · Size: standard

Executed by hand by the maintainer, tests first: each test of `test_cycle_zzk.py` fails on release/2.42 a470a4e, except those that guard what already works. It ships in the same version as design 0098, which is not released yet.

## 1. Goal
- **#332:** in a fix wave, a package answered `BLOCKED` to its part of a split finding, whose fix belonged to another package of a later wave, and the run stopped before that wave. (a) A finding whose `fix` names files is split by those, not by the files its evidence mentions. (b) A `BLOCKED` part is handed over to a sibling part's package, and the run goes on.
- **#333:** once the builder's wave is over, `agentic.py acceptance` and the stop gate rebuild a stale output instead of not running. Today every other package fixes blind.
- **#334 (the user's decision: "solo medir"):** the result and the receipt say how many groups the review had, how large, and how many agent calls it took. The thresholds do not change.

## 2. Scope

### Included
- `findings.py`, `pipeline_parts.py`, `pipeline.py`, `pipeline_repair.py` and `agentic-implement.js` (#332, #334).
- `build_output.py`, `stage.py` and `command_log.py` (#333). `receipt.py` (#334).
- Texts: `architect.md`, `implementer.md` (in a fix, `agentic.py acceptance` rebuilds: nobody types the build), `implement.md`, `how-it-works.md`; the notes of 2.42.0; the budget.

### Excluded (non-goals)
- Handing over what is not a split part: a finding given to one package stops the run when it is `BLOCKED`, as today.
- A new kind of blocker ("other package"): any `BLOCKED` of a split part counts, but `acceptance` and `flaky`, which have their own meaning.
- Building before the builder's wave is over, or with no `acceptance.build.by`.
- Changing the size or the number of the review groups (#334).

## 3. Stack
Python 3.9+ standard library and `unittest`; Node 18+.

## 4. Repository structure
```
.claude/bin/findings.py                WP-01  split_by_owner
.claude/bin/pipeline_parts.py          WP-01  handed_over, wave_states
.claude/bin/pipeline.py                WP-01  launch_wave, fix_cycle, re_review, review_stage
.claude/bin/pipeline_repair.py         WP-01  _first_reviews records the groups
.claude/workflows/agentic-implement.js WP-01  the same in JS
.claude/bin/build_output.py            WP-01  new: the build output: signature, stale_build, build_state, rebuild
.claude/bin/stage.py                   WP-01  agent_acceptance, gate_check, close_stage; re-exports stale_build
.claude/bin/installer.py               WP-01  INSTALL_BIN
.claude/bin/core.py                    WP-01  BUILD_STATE
.claude/bin/command_log.py             WP-01  run_logged: the outputs' signature with each result
.claude/bin/receipt.py                 WP-01  handed over, the review's groups and calls
.claude/commands/architect.md          WP-01  acceptance.build
.claude/agents/implementer.md          WP-01  the rebuild
.claude/commands/implement.md          WP-01  handed_over, review_cost
docs/how-it-works.md                   WP-01
.claude/bin/upgrade_notes.py           WP-01  more notes in "2.42.0"
.claude/flow-budget.json               WP-01  measured by test_lean
.claude/bin/test_cycle_zzk.py          AT
.claude/bin/conformance.json           maintainer (outside the run)  new scenarios
.claude/bin/test_pipeline.py           maintainer (outside the run)  handed_over, review_cost in the summary; a verdict per finding
.claude/bin/test_workflow.mjs          maintainer (outside the run)  the same
.claude/bin/test_owner_split.py        maintainer (outside the run)  one test pins the split by evidence beside a fix that names files
.claude/flow-history.json              maintainer (last commit)
docs/architecture/0099-package-i.md    maintainer (archive copy), with its row in docs/architecture/README.md
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| Who gets a part | `.claude/bin/findings.py:235-270` | the packages that own a path of `file`, or whose files `evidence` or `fix` name (JS 287-324) | read |
| A part | `.claude/bin/findings.py:273-287` | `split_from` holds the original's fingerprint; the original keeps its own | read |
| The states of a wave | `.claude/bin/pipeline_parts.py:168-181` | BLOCKED is `blocker` unless flaky (JS `waveStates`) | read |
| A wave's launch and close | `.claude/bin/pipeline.py:329-363` | `defects_by_wp` holds the whole cycle's defects, not only this wave's | read |
| The stop | `.claude/bin/pipeline.py:415-420` | a close that is not good ends the run (JS 811-816) | read |
| A fix cycle | `.claude/bin/pipeline.py:431-457` | | read |
| The end of a stage | `.claude/bin/stage.py:496-522` | `ok` holds the close's result | read |
| The groups | `.claude/bin/pipeline_repair.py:122-148` | `groups` of `{"wp", "path", "lines"}` | read |
| The stale build | `.claude/bin/stage.py:374-416` | `stale_build`, `build_waits`, and `agent_acceptance`, which returns 3 | read |
| The gate and the build | `.claude/bin/stage.py:650-656` | a waiting package is let through without running; another is denied | read |
| A package's own build | `.claude/bin/guardrail.py:403-405` | refused while `build_waits`; it stays so | read |
| The ledger does not answer | `.claude/bin/stage.py:500-504` | a close writes `done` before its own checks, and nothing resets it for a new plan: hence `over` | read |
| A lock with a deadline | `.claude/bin/compat.py:86-101` | `locked_within(fh, seconds)`, new in this version | read |
| The cache of commands | `.claude/bin/command_log.py:209-256` | a pass is replayed on the same tree; the build's output, which git ignores, is not part of it: a pass on an old output would be replayed by `verify` after its own build | read |

## 5. Data model
- `run.handed_over`: `[{"wp", "to": [packages], "findings": [fingerprints], "fix_cycle", "blocker"}]`, one per package and cycle; `blocker` is the report's.
- `.claude/state/build.json` (`BUILD_STATE`), unreadable: `{}`:
  - `over`: the plan's title (`pins_scan.plan_title()`), written by the good close of the wave of `acceptance.build.by`, whoever closes it; null again at the red close of a run's wave 0, but an amended one. A record of another title counts for nothing.
  - `clean`: whether the last build of `baseline` or `verify`, when no agent works, left alone every file git sees. Without it the flow never builds beside the agents.
  - `good`: `[sources, outputs]`, the signatures of the last build that passed. While both hold, the build is not stale, whatever the times.
  - `bad`: null, "running" (a rebuild is going or was killed), or the signature of the output of one that failed or whose sources changed under it. A build that passes sets it to null.
- `run.review_cost`: `{"groups": [{"wps": n, "lines": n}], "calls": n}`. `groups` is the full review's, one entry even when it is not split (`{"wps": 0, "lines": 0}` with no diffs), `[]` before any review. `calls` counts every agent call made inside `review_stage` (JS `reviewStage`): reviewers, unread diffs asked again, verifiers and re-reviews; not the test-file repair after it.
- `.claude/state/build.lock`: an empty file, locked while the flow rebuilds.

## 6. Contracts between modules

```python
# findings.py
def split_by_owner(findings, owners, root):  # same signature. The text searched for OTHER packages' files is `fix` when
#   it names a file of any package (the finding's own too), else `evidence`, as when a fix says "one named constant" and
#   only the evidence says where. A path of `file` counts as today. The original's `scope` is searched in both, as today
# pipeline_parts.py
def handed_over(by_wp, wp_ids, reports, gone):  # {wp: sorted packages} of the packages of this wave whose BLOCKED does not stop
#   the run. by_wp: the cycle's defects per package; gone: the packages of the cycle's earlier waves whose report was not DONE. A package
#   qualifies when its report is BLOCKED, its blocker's `in` is neither "acceptance" nor "flaky" (with evidence or not), and EVERY defect
#   it was given has a `split_from` and a sibling in by_wp: a defect of another package whose `split_from` or
#   `fingerprint` is that value. The sibling's package is not in `gone` and, when it is in this wave, its report is DONE
#   or DONE_WITH_CONCERNS. Each defect takes the first such package in id order
def wave_states(wp_ids, reports, fix_count=None, handed=()):  # a package in `handed` is "done"
# command_log.py
def run_logged(..., fresh=False):  # fresh: neither replays a stored result nor stores one, and takes no lock. With a valid
#   acceptance.build, every stored result (the cache entry and `.last`) gains "outputs": the signature of the build's
#   outputs when the command ended. It is replayed, or shared with a caller that waited, only when that is the signature
#   now. The cache entry is stored only when the outputs did not change under the command, or the key is "build"; `.last`
#   always, with "outputs": "changed" in that case. Without a valid acceptance.build nothing is compared: as today
# build_output.py (new: stage.py has no room for it)
def signature(entries, skip=()):  # a hash of the paths and contents of the files under `entries` (as newest_file lists
#   them), without those under `skip`; "none" with no file. It never raises, and newest_file neither: a file or
#   folder that vanishes or cannot be read is left out, which changes the signature
def outputs_signature(manifest):  # signature(build["outputs"]) with a valid acceptance.build, else None
def record_build(**fields):  # merges the fields into build.json (core.locked_json); an OSError is ignored
def build_state():  # build.json when its `over` is this plan's title, else {}
def build_over(manifest, wave), build_ahead():  # write `over`: at the good close of a wave, and at that of wave 0
def sources_signature(build):  # signature of the files git sees under the sources, without the outputs
def built_alone(manifest, passed, clean):  # after a build of baseline or verify that ran: writes clean, good and bad
def stale_build(manifest):  # as today, but: stale when build_state()'s `bad` is "running" or the outputs' signature. The
#   line then is "STALE BUILD: the last rebuild of <outputs> did not end well; `agentic.py acceptance` builds it again";
#   and not stale when `good` is the signatures there are now
def rebuild(manifest, seconds):  # None when it does not apply: no `by`, build_state() empty (the builder's wave is not
#   over), not `clean`, no output while `bad` is null, no verify.build, an output git sees (but files whose name starts
#   with a dot), or an OSError of the lock. Else takes build.lock for at most `seconds`. With it, if the build is no
#   longer stale, returns {"code": 0, "built": False}. Else, in this order: takes the sources' signature; writes `bad`:
#   "running"; runs verify.build (run_logged, key "build", by "agent", fresh, with the whole seconds left); and writes
#   good and bad. Returns the result with "built": True; when only the sources changed, with code 1 and "a source changed
#   while it was built" as its last line, in tail and in scan. Without the lock in time: {"code": 124, "tail": ["timed
#   out waiting for another package's build"], "built": False}
# receipt.py: risks["handed_over"], the list of the result; metrics review_groups, review_group_lines, review_calls (None
#   without review_cost)
```

**Hand-over, both engines.** In a fix wave, after the reports are in, `handed_over` is asked. Its packages close as `done` and are added to `run.handed_over`. The cycle's `gone` gains every package of the wave whose report is not DONE or DONE_WITH_CONCERNS (handed over or flaky), so no later part goes to it. A wave with any other blocker stops as today. The re-review does not change: the reviewer judges the part in its own files, as every scoped finding, and what it does not call ADDRESSED stays open. The next cycle gives it out again; alone, it has no sibling, and a `BLOCKED` stops the run as today.

**Rebuild.** `agent_acceptance`: with a stale build, `rebuild` with `timeout_for(0)`. None: as today (prints the line, returns 3). A build that ran is shown with `show_run`. Code 0: acceptance runs, with `timeout_for` the seconds spent. Another code: prints the stale line and returns 3. The stop gate, for a package that `build_waits`: `rebuild` with `GATE_TIMEOUT_S`; None or a code other than 0: lets it through without running, as today; code 0: goes on to acceptance with the time left. It prints nothing. For a package that does not wait (the builder and later waves), the gate keeps today's denial. The guard does not change: a package still cannot type the build.

## 7. Conventions
No type annotations; lines up to 120 characters, functions up to 60 lines, files up to 800. `agentic-implement.js` stays within 1630 lines and 64 long lines, and `runAfterPlan` within its allowance: it is at 1629, so make room first. The engines' texts are identical.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · A finding is split by the files its fix names
  - Expected: with `fix` naming only its own file and `evidence` naming one of WP-02, no part for WP-02. With `fix` naming a file of WP-03 and `evidence` one of WP-02, one part, WP-03's. With a `fix` that names no file, the parts come from the evidence, as today. A path of `file` always gives its part.
  - Must not: change a finding that is not split today.
  - Check: `test_cycle_zzk.py`; both engines through the scenarios.
  - WP: WP-01

- AC-002 · A blocked part is handed over
  - Expected, in both engines:
    - "a blocked split part is handed over to its sibling": WP-01 (wave 1) is `BLOCKED` on its part, WP-03 (wave 2) fixes the original; the run ends `OK`, with one fix cycle and `handed_over` from WP-01 to WP-03;
    - "a handed over part the reviewer keeps open stops the run": the re-review says NOT_ADDRESSED of the part and ADDRESSED of the original; the second cycle gives it to WP-01 alone, which is `BLOCKED` again: stops at fix wave 1;
    - "a blocked split part whose sibling is blocked too stops the run": stops at fix wave 2;
    - "a split part blocked by the acceptance tests stops the run": stops at fix wave 1.
  - Must not: hand over a package that also got a defect of its own; end `OK` with any part the reviewer did not call ADDRESSED.
  - Check: `test_cycle_zzk.py`, `test_pipeline.py`.
  - WP: WP-01

- AC-003 · A stale build is rebuilt once its wave is over
  - Expected: with `by` a package whose wave closed well under this plan's title, a stale output git ignores: `agentic.py acceptance` runs `verify.build`, then acceptance, and says both; the stop gate of an earlier package does the same and refuses a red one. Two callers at once build once. When the build fails, the stale line and exit 3, also for the next caller although the output is new; the gate lets the package through. A source written while the build ran makes it stale again.
    - Nothing is built before the builder's wave closed, under a plan with another title, with no output yet, with an output git sees, with a build that writes other files git sees, or with no `by`: as today.
    - A stored result, of acceptance or of the build, is replayed only over the output it was stored with: after a source written during the build, `verify` builds and runs acceptance.
    - A rebuild that was killed leaves the build stale, for this plan only. A build that empties the output and fails is tried again by the next caller. Outputs inside the sources' folder build well.
  - Must not: print the build in the gate; let `verify` replay a pass over another output.
  - Check: `test_cycle_zzk.py`.
  - WP: WP-01

- AC-004 · The review's cost is recorded
  - Expected: "a review of six packages is split in two groups" gives `groups` of 4 and 2 packages with their lines, and `calls` 4; a run whose finding is verified and re-reviewed counts those calls too. The receipt's metrics give `review_groups` (the number), `review_group_lines` (the list) and `review_calls`.
  - Must not: change a group.
  - Check: `test_cycle_zzk.py`, `test_pipeline.py`.
  - WP: WP-01

- AC-005 · Release
  - Expected: the notes of 2.42.0 name `#332`, `#333` and `#334` besides those of design 0098, each with its prefix; `version-check` passes.
  - Must not: name a version in how-it-works.
  - Check: `test_cycle_zzk.py`.
  - WP: WP-01

### Work packages

#### WP-01 · Package I
- Wave: 1. Files: section 4. ACs: AC-001 .. AC-005.
- Patterns to mirror: `.claude/bin/pipeline_parts.py:155-181`, `.claude/bin/stage.py:374-416`, `.claude/bin/findings.py:235-287`.
- Gotchas:
  - `rebuild` is `fresh`: a source git ignores does not change the tree, and a build typed at the same time by the builder must not leave its mix as a stored pass;
  - no file time decides anything new: only signatures and `bad`;
  - `build_output` is imported by `command_log` and `stage`: it imports them inside its functions;
  - `stage.py` is loaded by the hook: what it prints from the gate would break the hook's answer;
  - a package handed over keeps its `BLOCKED` report in `run.work_packages`;
  - `pipeline.py` is at 774 of 800 lines: the new logic goes in `pipeline_parts.py`;
  - `launch_wave` is called with the whole cycle's defects: only the wave's packages have reports.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_cycle_zzk.py`, `test_pipeline.py`, `node .claude/bin/test_workflow.mjs`, and the full verify.

```json wp-manifest
{
  "maintainer": true,
  "flow_version": "2.42.0",
  "stack": ["python", "typescript"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(node .claude/bin/test_workflow.mjs:*)"],
  "acceptance": {"files": [".claude/bin/test_cycle_zzk.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_zzk.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": [], "codemap": null},
  "pins": {"literals": [], "untouched": [{"file": "acceptance/test_docs.py", "reason": "it checks links, headings and lengths of the guides; how-it-works only gains text"}]},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [],
     "files": [".claude/bin/findings.py", ".claude/bin/pipeline_parts.py", ".claude/bin/pipeline.py", ".claude/bin/pipeline_repair.py", ".claude/workflows/agentic-implement.js", ".claude/bin/build_output.py", ".claude/bin/installer.py", ".claude/bin/core.py", ".claude/bin/stage.py", ".claude/bin/command_log.py", ".claude/bin/receipt.py", ".claude/commands/architect.md", ".claude/agents/implementer.md", ".claude/commands/implement.md", "docs/how-it-works.md", ".claude/bin/upgrade_notes.py", ".claude/flow-budget.json"],
     "acs": ["AC-001", "AC-002", "AC-003", "AC-004", "AC-005"], "mirror": [".claude/bin/pipeline_parts.py:155-181", ".claude/bin/stage.py:374-416", ".claude/bin/findings.py:235-287"]}
  ]
}
```

## 9. Test strategy
`test_cycle_zzk.py` and the conformance scenarios first; `test_pipeline.py` compares both engines; then every suite.

## 10. Decisions

| Decision | Discarded | Why |
|---|---|---|
| #332: the evidence counts only when the fix names no file | Never reading the evidence (the issue's proposal) | The case of #141 is a constant repeated in two files whose fix says "one named constant": only the evidence names them. Without it that finding would go to one package, and no sibling would exist to hand it over to. |
| #332: a part is handed over whatever its blocker says | A new blocker kind | The agent does not know the finding was split; the siblings are a fact the engine has. |
| #332: the reviewer alone closes a part | Closing it with its sibling | Reviewer's finding: a constant repeated in two files would end `OK` with one of them unfixed. |
| #332: `handed_over` is a record of the result, not a pending item | A pending item | Nobody has to act: if the sibling does not fix it, the finding itself ends in pending. |
| #333: the flow rebuilds, serialised by a lock | Letting each package build, or one build before the wave | Packages in parallel would race on the output, and what makes it stale is often written in that same wave. |
| #333: only a build that `baseline` or `verify` saw leave git's files alone | Undoing what a build writes, or accepting it | Beside the agents nobody can tell the build's writes from theirs, and the wave's check would stop the run. |
| #333: the output's signature goes with each stored result | Running agents' acceptance with no cache | Without the cache, the gate would run again what the agent just ran, 15 minutes in xmm-next, and nothing would be shared. |
| #333: only when git ignores the output | Always | Another package's wave check would see files it does not own and stop the run. |
| #334: measure (user's choice) | A cap of 5 groups | About 20 of the 40 calls were verifiers, which follow the findings, not the groups. |
| Same version as design 0098 (user's choice) | A patch of its own | One release a day. |

## 11. Risks and open questions
- #332: a fix that names one file by its path and another only by its name gives no part to the second one's package.
- #333: a package can run acceptance while another rebuilds the output, and read a half-written one: a false red, or in theory a false pass, in that package's run only: it is not stored, since the output changed under it. Verification builds first and judges everything again. Before, it did not run at all.
- #333: a build an agent types itself is not recorded: a source written during it is missed, as today.
- #333: a build that writes files git sees, a removed `.gitkeep` included, is never run by the flow: there, fix waves stay as they are today.
- #333: the rebuild takes its time from the same Bash call as acceptance. A project whose build and acceptance do not fit together gets a timeout.
- #333: whether xmm-next ignores its build output in git is not known; if it does not, nothing changes there.
- #333: when `agentic.py` is killed, its build can go on beside the next caller's, and the mix be taken for a good output. Verification builds and judges again.
- #333: while a build keeps failing, every caller builds again, one at a time. A gate that let a package through at once can now wait for that.
- #333: a command that writes into the declared outputs is never stored, so it runs again each time. Large outputs cost a hash per command.
- #334: `calls` counts what the engines launch; the tokens are in the usage record.
- Rollback: install 2.41.0.

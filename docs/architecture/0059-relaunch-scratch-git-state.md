# Architecture: every stop says relaunch, scratch files beside .agentic-tmp/ are ignored, and the git-state check leaves other branches alone (issues 213 and 214; agentic-flow 2.24.21)
Type: fix · Size: standard

## 1. Goal

Seen in xmm-test-tool nightly cycle 30, on 2.24.9, and still present on main.

- **#213, resume:** the ownership check of wave 0 failed. The extra file was deleted and the run resumed, but the Workflow cache replayed the stop answer, and the run had to be relaunched with `start_wave`. A resume replays every call that returned, so this holds for any stop, not only a lost answer. The relaunch text exists today only in the lost-answer detail (`pipeline_parts.py:61-64`).
- **#213, scratch file:** the test-author wrote `.agentic-tmp-at.log` at the root, beside `.agentic-tmp/`, and the ownership check failed on it.
- **#214:** `git_state` (`stage.py:109-128`) hashes the whole shared `config` and every ref. A VS Code `branch.<other>.vscode-merge-base` entry, or a commit by another session on another branch, stops a green stage with "git state changed during the stage".

After this fix:
- every stopped result carries `relaunch`, the existing relaunch text, in both engines, and /implement shows it;
- `.agentic-tmp*` joins the default ignore list, and the briefs give the exact scratch path;
- `git_state` hashes the config without other branches' keys, and the refs without other local branches and remote-tracking refs.

Reproduction (#214): in a repo whose stage snapshot is taken, `git config branch.other.vscode-merge-base main` makes `check-wave 1` exit 3 on `main`.

## 2. Scope

### Included
- `stop()` in both engines and the conformance summaries.
- `DEFAULT_IGNORE`, the brief's commands text and the test-author's zone rule.
- `git_state`.
- /implement's stop paragraph and the release, 2.24.21.

### Excluded (non-goals)
- Changing the Workflow cache. Its replay is Claude Code's behaviour and the script cannot see a resume.
- The fallback engine's `--resume`, which recomputes the start wave from the ledger and replays nothing.
- `config.worktree` and other per-worktree files, which are not hashed today.

## 3. Stack
Python 3.9+ (standard library only), and the Node.js the CI uses for `test_workflow.mjs`.

## 4. Repository structure
```
.claude/bin/stage.py                     WP-01  DEFAULT_IGNORE gains ".agentic-tmp*"; git_state filters
.claude/bin/brief.py                     WP-01  COMMANDS_TEXT names .agentic-tmp/<file>
.claude/agents/test-author.md            WP-01  rule 4 names .agentic-tmp/<file>
.claude/bin/pipeline.py                  WP-02  stop() adds relaunch
.claude/workflows/agentic-implement.js   WP-02  stop adds relaunch
.claude/bin/test_pipeline.py             WP-02  summary and compared keys gain relaunch
.claude/bin/test_workflow.mjs            WP-02  summary gains relaunch
.claude/commands/implement.md            WP-02  the stop paragraph reads relaunch
docs/how-it-works.md                     WP-03
.claude-plugin/plugin.json               WP-03  2.24.21
.claude/bin/upgrade.py                   WP-03  NOTES["2.24.21"]
.claude/flow-budget.json                 WP-03
.claude/bin/test_acceptance_v222.py      WP-03  its version pin
.claude/bin/test_cycle_t.py              AT
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| `stop()` builds every stopped result, in each engine | `.claude/bin/pipeline.py:79-81`, `.claude/workflows/agentic-implement.js:508-510` | Both add `relaunch: RELAUNCH` after `detail`, before `extra` | read |
| `RELAUNCH` is defined in both engines with the same text | `.claude/bin/pipeline_parts.py:61-62`, `.claude/workflows/agentic-implement.js:417-418` | Unchanged; `pipeline.py` adds it to its `pipeline_parts` import (`.claude/bin/pipeline.py:22-28`) | read |
| The conformance summaries and the compared keys | `.claude/bin/test_pipeline.py:158-185`, `.claude/bin/test_pipeline.py:241-244`, `.claude/bin/test_workflow.mjs:629` | Add `relaunch` (`result.get("relaunch")` / `result.relaunch \|\| null`) next to `flaky_claims` | read |
| /implement's paragraph for a lost answer | `.claude/commands/implement.md:35` | It becomes the paragraph for any stop: read `relaunch`, never resume from /workflows | read |
| `test_cycle_e` pins that paragraph: one line holding "do not resume", "/workflows", "start_wave" and "wave 0" | `.claude/bin/test_cycle_e.py:139-142` | The new paragraph stays one line holding those four phrases | read |
| `test_cycle_h` pins `.agentic-tmp/` and `go build -o` in `COMMANDS_TEXT` | `.claude/bin/test_cycle_h.py:94` | The build sentence stays; the scratch sentence goes right after it | read |
| The fallback engine prints only `result`, `failed_stage` and `detail`; the whole result goes to `runs/workflow-result.json` | `.claude/bin/launch.py:692-696` | Unchanged: its `--resume` replays nothing (section 11) | read |
| `DEFAULT_IGNORE`, shared by `check_stage` and the shell-write guard | `.claude/bin/stage.py:34-36`, `.claude/bin/guardrail.py:425-437` | `".agentic-tmp*"` after `SCRATCH_DIR`; the guard follows by itself | read |
| `ignored` matches a pattern without `/` against the path and the base name with `fnmatch` | `.claude/bin/core.py:295-303` | `.agentic-tmp*` matches `.agentic-tmp-at.log` and `.agentic-tmp-x/a.log` | read |
| `COMMANDS_TEXT` names `.agentic-tmp/` only for builds | `.claude/bin/brief.py:84-92` | One sentence: logs and reports under `.agentic-tmp/<file>`, e.g. `.agentic-tmp/at.log` | read |
| The test-author's zone rule | `.claude/agents/test-author.md:22` | The same sentence | read |
| `git_state` and the check that compares it | `.claude/bin/stage.py:109-128`, `.claude/bin/stage.py:208-215` | Only the `config` and `refs` values change; the key names stay | read |
| The tests that a commit, a `core.hooksPath` and a rewritten baseline are caught | `.claude/bin/test_agentic.py:1372-1407` | They must keep passing unchanged | read |

## 5. Data model
No new data. The stopped result gains `"relaunch": <RELAUNCH>`.

## 6. Contracts between modules

```python
# .claude/bin/stage.py
BRANCH_KEYS = ("remote", "merge", "rebase", "pushremote")  # git lowercases variable names
def config_lines(entries, branch):  # entries: list[str], each "key\nvalue" or "key" (git config --list --null)
    """The entries a stage protects: every one except those whose key is branch.<name>.<var>, unless
    <name> == branch and <var> is in BRANCH_KEYS. The key is what precedes the first newline; the subsection
    name is everything between "branch." and the key's last ".". Sorted. Pure."""
def ref_lines(text, branch):
    """The lines of `git for-each-ref --format=%(refname) %(objectname)` output that a stage protects: every line
    except refs/remotes/* and refs/heads/<name> for a name other than `branch`. Sorted. Pure."""
# git_state(): "config" = sha256 of "\n".join(config_lines(git config --file <common>/config --list, branch)),
#              None when the common dir is unknown; "refs" = sha256 of "\n".join(ref_lines(...)).
#              branch = `git symbolic-ref -q --short HEAD`, "" when HEAD is detached.
```

- `stop()`: `{**run, "result": "REVIEW", "failed_stage", "detail", "relaunch": RELAUNCH, **extra}`, and the same in the JS, on the existing `stop` lines (no new line in the JS).
- `implement.md:57` (the Status bullet) names `relaunch` next to `failed_stage` and `detail`, and `implement.md:58` says to relaunch, following `relaunch`, instead of "resume the run".
- `implement.md:35` becomes one line for any stopped run of the native workflow: read its `relaunch`, do not resume it from `/workflows`, run `agentic.py release`, then relaunch with `args` `{}` when `failed_stage` is `prepare`, `baseline` or `wave 0`, else with `start_wave`. It keeps the phrases "do not resume", "/workflows", "start_wave" and "wave 0" on that line.
- `git_state` runs `git config --file <common>/config --list --null`, splits the output on NUL (empty entries dropped) and hashes `"\0".join(config_lines(entries, branch))`. When the command fails, the list is empty and the hash is of "".
- The scratch sentence, added (not replacing) in `COMMANDS_TEXT` right after the build sentence, and at the end of `test-author.md` rule 4:

```text
Logs and reports a command writes go under `.agentic-tmp/`, by their exact path (for example `.agentic-tmp/at.log`).
```

## 7. Conventions
- Mirror each module's style.
- The same texts in both engines.
- Lines of at most 120 characters.
- Tests named `test_ac_00N_<behaviour>`.
- Archived by hand as `docs/architecture/0059-relaunch-scratch-git-state.md`.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · Other branches' config and refs do not stop a stage (#214)
  - Scenario: a temporary repo (`test_agentic.Repo`, which only runs `git init`): the test makes its first commit, reads the branch name with `git symbolic-ref --short HEAD` (never assumes `main`), and takes `snapshot 1`. A second worktree goes in its own `tempfile.mkdtemp()` folder, outside the repo, removed in cleanup.
  - Action: `check-wave 1` after each change, each on a fresh repo:
    - `git config branch.other.vscode-merge-base main`;
    - `git branch other`, then a commit on `other` made from a second worktree (`git worktree add`);
    - `git update-ref refs/remotes/origin/main HEAD`.
  - Expected: exit 0 each time.
  - Must not let through, each on a fresh repo:
    - `git tag t1`;
    - `git config branch.<current>.remote evil`;
    - `git config core.hooksPath /dev/null`.
    Each exits 3 and prints "git state changed".
  - Check: `test_cycle_t.py`. It fails on `main`, where the first change exits 3.
  - WP: WP-01

- AC-002 · Scratch files beside `.agentic-tmp/` are ignored and the briefs name the exact path (#213)
  - Expected:
    - `check-wave 1` exits 0 after writing `.agentic-tmp-at.log` at the root;
    - `stage.DEFAULT_IGNORE` holds `.agentic-tmp*`;
    - `brief.COMMANDS_TEXT` and `test-author.md` hold `.agentic-tmp/at.log`.
  - Must not: ignore `src/agentic-tmp.py` (no leading dot), so `check-wave 1` exits 3 when it is written outside every zone. Matching at any depth is intended: `src/.agentic-tmp.log` is ignored too.
  - Check: `test_cycle_t.py`.
  - WP: WP-01

- AC-003 · Every stopped run says to relaunch, in both engines (#213)
  - Scenario: the conformance scenarios.
  - Expected:
    - both engines agree on `relaunch` in every scenario (`test_pipeline.py`'s comparison);
    - every scenario whose `failed_stage` is set has `relaunch` equal to `pipeline_parts.RELAUNCH`;
    - a scenario that ends without a stop has `relaunch` null;
    - `implement.md`'s Status line (the one starting `- **Status:**`) holds `relaunch`, and no line of `implement.md` holds "resume the run".
  - Must not: change `detail`.
  - Check: `test_cycle_t.py`.
  - WP: WP-02

- AC-004 · Docs and release 2.24.21
  - Expected:
    - the version is at least 2.24.21;
    - `NOTES["2.24.21"]` sits directly before `"2.24.20"` and names `213` and `214`;
    - `docs/how-it-works.md` holds `` `relaunch` `` (in backticks), `.agentic-tmp*` and `other branches`, and does not hold `2.24.21`;
    - no `plugin[` line in `test_acceptance_v222.py` names `2.24.20`;
    - `quality` exits 0.
  - Must not: pin the version in the docs.
  - Check: `test_cycle_t.py`, skipped outside the flow's repo.
  - WP: WP-03

### Work packages

#### WP-01 · git_state, ignore list and scratch path

- Wave: 1.
- Files:
  - `.claude/bin/stage.py`;
  - `.claude/bin/brief.py`;
  - `.claude/agents/test-author.md`.
- ACs: AC-001, AC-002.
- Patterns to mirror: `.claude/bin/stage.py:109-128`, `.claude/bin/brief.py:84-92`.
- Gotchas:
  - `git config --list` lowercases section and variable names but keeps the subsection's case.
  - Branch names can hold dots and slashes (`fix/a.b`): split the key at its last `.`.
  - A snapshot taken by the old code compares against the new hash once, at the first stage after the upgrade. Section 11 covers it.
- Validation:
  - `python3 -m unittest discover -s .claude/bin -p test_agentic.py`;
  - `python3 -m unittest discover -s .claude/bin -p test_cycle_t.py -k ac_001 -k ac_002`.

#### WP-02 · relaunch on every stop

- Wave: 1.
- Files:
  - `.claude/bin/pipeline.py`;
  - `.claude/workflows/agentic-implement.js`;
  - `.claude/bin/test_pipeline.py`;
  - `.claude/bin/test_workflow.mjs`;
  - `.claude/commands/implement.md`.
- ACs: AC-003.
- Patterns to mirror: `.claude/bin/test_pipeline.py:158-185`, `.claude/workflows/agentic-implement.js:508-510`.
- Gotchas:
  - `test_workflow.mjs` and `test_pipeline.py` must summarise `relaunch` the same way: null when absent.
  - The JS file has 1284 lines against a limit of 1290, and its long lines must not grow: put `relaunch: RELAUNCH,` on line 510, before `...(extra || {})`.
- Validation:
  - `node .claude/bin/test_workflow.mjs`;
  - `python3 -m unittest discover -s .claude/bin -p test_pipeline.py`.

#### WP-03 · Docs and release 2.24.21

- Wave: 2.
- Files:
  - `docs/how-it-works.md`;
  - `.claude-plugin/plugin.json`;
  - `.claude/bin/upgrade.py`;
  - `.claude/flow-budget.json`;
  - `.claude/bin/test_acceptance_v222.py`.
- ACs: AC-004.
- Patterns to mirror: `.claude/bin/upgrade.py:156-161`.
- Precondition: PR #216 (2.24.20) is merged and main is merged into this branch. Check with `grep -c '"2.24.20"' .claude/bin/upgrade.py`, which must print 1.
- `.claude/flow-budget.json`: set `code_lines` and `prompt_bytes` to `test_lean.code_lines(ROOT)` and `test_lean.prompt_bytes(ROOT)` after WP-01 and WP-02, with a `why` naming 2.24.21 and issues 213 and 214.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_lean.py`, and `test_cycle_t.py -k ac_004`.

```json wp-manifest
{
  "maintainer": true,
  "stack": ["python", "typescript"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(node .claude/bin/test_workflow.mjs)", "Bash(python3 .claude/bin/agentic.py quality)"],
  "acceptance": {"files": [".claude/bin/test_cycle_t.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_t.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": ["docs/assets/"], "codemap": null},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [], "files": [".claude/bin/stage.py", ".claude/bin/brief.py", ".claude/agents/test-author.md"],
     "acs": ["AC-001", "AC-002"], "mirror": [".claude/bin/stage.py:109-128", ".claude/bin/brief.py:84-92"]},
    {"id": "WP-02", "wave": 1, "depends_on": [], "files": [".claude/bin/pipeline.py", ".claude/workflows/agentic-implement.js", ".claude/bin/test_pipeline.py", ".claude/bin/test_workflow.mjs", ".claude/commands/implement.md"],
     "acs": ["AC-003"], "mirror": [".claude/bin/test_pipeline.py:158-185", ".claude/workflows/agentic-implement.js:508-510"]},
    {"id": "WP-03", "wave": 2, "depends_on": ["WP-01", "WP-02"], "files": ["docs/how-it-works.md", ".claude-plugin/plugin.json", ".claude/bin/upgrade.py", ".claude/flow-budget.json", ".claude/bin/test_acceptance_v222.py"],
     "acs": ["AC-004"], "mirror": [".claude/bin/upgrade.py:156-161"]}
  ]
}
```

## 9. Test strategy
Temporary repos for `check-wave`, the conformance comparison for `relaunch`, and the release checks. `test_cycle_t.py` is written first. The plan is executed by hand.

## 10. Decisions

| Decision | Discarded | Why |
|---|---|---|
| `relaunch` on every stop (user's choice) | Only on gate failures | A resume replays any answer that returned, an agent's BLOCKER included |
| A field, `detail` untouched | A suffix to every `detail` | Details are compared and quoted; one field is read once by /implement |
| The same field in the fallback engine | Python without it | The engines stay comparable; the text is still right for the fallback, where a relaunch is the way back |
| `.agentic-tmp*` ignored, plus the exact path in the briefs (user's choice) | Only the brief | An agent that still misses the folder does not stop the wave |
| config without other branches' keys; refs without other local branches and remote refs (user's choice) | Only HEAD and the current branch | A new tag or stash is still caught |
| The current branch keeps remote, merge, rebase and pushRemote | All its keys | VS Code writes `branch.<current>.vscode-merge-base` too |
| Version 2.24.21 | 2.25.0 | A fix |

## 11. Risks and open questions
- A stage opened by 2.24.20 and closed by 2.24.21 compares an old hash against a new one and stops once with "git state changed: config, refs". Upgrading between stages avoids it, as for any `.claude/` change in mid-run.
- `remote.*` and other repo-wide keys are still protected: a session that adds a remote during a stage stops it, which is wanted.
- The fallback engine carries the same `relaunch` text, but its `--resume` recomputes the start wave and replays nothing: /implement's line speaks of the native workflow, and the fallback's printed summary is unchanged.
- Rollback: install 2.24.20.

## Annex A · Conflict scan

| Pair | Shared contract | Conflict |
|---|---|---|
| WP-01 · WP-02 | None: WP-01 changes what a stage protects, WP-02 the stopped result | None |
| WP-01's code · existing tests | `test_agentic.py:1372-1407` pins that a commit, `core.hooksPath` and the baseline are caught | Kept: HEAD, repo-wide config keys and the baseline are still hashed |

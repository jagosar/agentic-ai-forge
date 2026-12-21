# Architecture: a written SemVer criterion for the flow's releases, checked in CI (issue 322; agentic-flow 2.40.0)
Type: feature · Size: small

Executed by hand by the maintainer, tests first: each test of `test_cycle_zzh.py` fails on main 4561f29, except those that guard what already works.

## 1. Goal
Nothing says when a release is a patch, a minor or a major. This plan writes the criterion down (SemVer, measured by what happens to a repo that upgrades) and makes CI enforce it. From the version after 2.40.0, each note in `upgrade_notes.py` starts with `fix:`, `feat:` or `breaking:`, and `agentic.py version-check` fails when `plugin.json` is not exactly the next version for the strongest prefix.

## 2. Scope

### Included
- `upgrade.py`: `BUMP_SINCE`, `BUMPS`, `next_version`, `bump_problems`.
- `installer.py`: `version_check`. `agentic.py`: the `version-check` command (50 commands). `shell_writes.py`: it only reads.
- `agentic-flow-ci.yml`, job `history`: it runs `version-check`. `agentic-flow-release.yml`: the same check before publishing.
- `docs/how-to/plugin.md`, "Publish a version (maintainers)": the criterion, the prefixes, the exact next version, the release pace, and the right file name for the notes (`upgrade_notes.py`).
- `NOTES["2.40.0"]`, prefixed as the first example; `plugin.json`; the budget.
- `test_releases.py`: its order check accepts the first release of a new major, which it rejects today.
- `test_definitions.py` (50 commands, also listed in the docstring of `agentic.py`) and `test_ci.py` (both workflows run the check).

### Excluded (non-goals)
- Renumbering or prefixing the notes published before 2.40.0.
- Enforcing the release pace (at most one release a day): the issue asks to write it, not to check it.
- Release candidates and a pre-release channel.

## 3. Stack
Python 3.9+ standard library and `unittest`; GitHub Actions.

## 4. Repository structure
```
.claude/bin/upgrade.py                       WP-01  next_version, bump_problems
.claude/bin/installer.py                     WP-01  version_check
.claude/bin/agentic.py                       WP-01  version-check
.claude/bin/shell_writes.py                  WP-01  AGENTIC_READS
.claude/bin/test_definitions.py              WP-01  50 commands
.claude/bin/test_releases.py                 WP-01  X.0.0 may follow any (X-1).*.*
.claude/bin/test_ci.py                       WP-01  both workflows run it
.github/workflows/agentic-flow-ci.yml        WP-01  job history
.github/workflows/agentic-flow-release.yml   WP-01  before publishing
docs/how-to/plugin.md                        WP-01  the criterion
.claude/bin/upgrade_notes.py                 WP-01  NOTES["2.40.0"]
.claude-plugin/plugin.json                   WP-01  2.40.0
.claude/flow-budget.json                     WP-01  measured by test_lean, with a why
.claude/bin/test_cycle_zzh.py                AT
docs/architecture/0096-semver-check.md       maintainer (archive copy), with its row in docs/architecture/README.md
.claude/flow-history.json                    maintainer (last commit: agentic.py flow-history)
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| Versions as tuples | `.claude/bin/upgrade.py:62-68` | `version_key`; None for what is no version | read |
| Published versions | `.claude/bin/upgrade.py:153-157` | `release_tags(repo_root)`, oldest first; [] without git or tags | read |
| The release notes | `.claude/bin/upgrade.py:171-176` | `release_notes(version)` raises ValueError without notes | read |
| The history check | `.claude/bin/installer.py:349-360` | a summary dict with `ok`; `die` on a ValueError | read |
| The full clone rule | `.claude/bin/upgrade.py:105-110` | `require_full_history(root)` raises ValueError on a shallow clone | read |
| The commands | `.claude/bin/agentic.py:606-624` | exit 0 when ok, 3 when not, 1 for bad usage | read |
| Commands that only read | `.claude/bin/shell_writes.py:219` | `AGENTIC_READS` | read |
| The CI job with tags | `.github/workflows/agentic-flow-ci.yml:124-137` | `history` clones with `fetch-depth: 0` | read |
| The release workflow | `.github/workflows/agentic-flow-release.yml:49-65` | steps guarded by `steps.tag.outputs.exists != 'true'` | read |
| The order of the notes | `.claude/bin/test_releases.py:28-45` | `notes_out_of_order(keys)`: an `x.y.0` must sit right above an `x.(y-1).*`, so a new major is always reported | read |
| Tests of both workflows | `.claude/bin/test_ci.py:50-100` | needles and the order of the steps | read |

## 6. Contracts between modules

```python
# upgrade.py
BUMP_SINCE = "2.40.0"                 # the criterion binds the versions after this one
BUMPS = ("fix", "feat", "breaking")   # weakest first: PATCH, MINOR, MAJOR
def next_version(last, bump):         # ("2.40.3", "fix") -> "2.40.4"; "feat" -> "2.41.0"; "breaking" -> "3.0.0"
def bump_problems(version, last, notes):  # -> list of sentences, [] when the release follows the criterion.
#   Callers pass versions that version_key can parse. version <= last -> one sentence, whatever BUMP_SINCE is:
#   a release never goes backwards. Then, version <= BUMP_SINCE -> []. No notes -> one sentence. Each note that does not match ^(fix|feat|breaking): \S gives
#   one, with its first 60 characters. When every note has a prefix and version != next_version(last, the strongest)
#   -> one that names the version, the last published one, the strongest prefix and "must be <expected>". The prefix
#   sentence holds "fix:, feat: or breaking:".
# installer.py
def version_check():  # -> {"ok", "version", "last", "pending", "problems"}. last: the newest published version (tags).
#   pending False when plugin.json's version already has its tag: nothing to judge. A NOTES entry newer than
#   plugin.json is a problem in both cases, when it is after BUMP_SINCE: its version was not bumped. No tag at all,
#   or a shallow clone -> die: the check needs the published versions.
#   A plugin.json version that is no version ("dev") -> die.
# test_releases.py
def notes_out_of_order(keys):  # from ADJACENT_FROM: x.y.z sits above x.y.(z-1); x.y.0 above any x.(y-1).*;
#   x.0.0 above any (x-1).*.*
# agentic.py: version-check (no arguments): prints the summary; exit 0 / 3; 1 for bad usage
#   ("Uso: version-check"). Every die of version_check starts with "version-check:". In ROOT_FREE_COMMANDS.
```

The criterion, as the issue decides it. The guide says it in these terms:
- **MAJOR** (`breaking:`): upgrading needs a manual step. A command is removed, the format of `agentic.json` or `architecture.md` changes, or a plan that was valid now fails.
- **MINOR** (`feat:`): a new capability, command, field, warning or phase, with no manual step. A dated rule (`RULES_SINCE`) is MINOR: it binds only new plans, and older ones get a warning.
- **PATCH** (`fix:`): bug fixes only, nothing new.
- The largest change of the lot decides.
- One release per lot, at most one release a day. The exception: a fix for something that blocks a consumer repository ships as a PATCH right away.

## 7. Conventions
No type annotations, as in the existing code (an exception to the generic Python rules); standard library only; lines up to 120 characters; files up to 800 lines. A workflow keeps its hardening: no `${{ }}` in scripts.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · The bump matches the strongest prefix
  - Expected, with 2.41.0 as the last published version:
    - fail: a `feat:` note with 2.41.1; a `breaking:` note with 2.42.0; `fix:` notes only with 2.42.0; a skipped number (`feat:` with 2.43.0, `fix:` with 2.41.2); a note with no prefix, or with `Fix:` or `fix:` and no text; a version with no notes; `2.41.1-rc1`;
    - pass: `fix:` with 2.41.1; `fix:` + `feat:` with 2.42.0; any mix that holds `breaking:` with 3.0.0.
    - `notes_out_of_order` accepts 3.0.0 above 2.41.3, and still reports 4.0.0 above 2.41.0 and 2.43.0 above 2.41.0.
    - a version that is not newer than the last published one fails, also below `BUMP_SINCE`.
  - Must not: ask 2.40.0 (`BUMP_SINCE`) or any version before it for prefixes.
  - Check: `test_cycle_zzh.py`, `test_releases.py`.
  - WP: WP-01

- AC-002 · The command judges the pending release
  - Expected, in a repository with published tags:
    - a wrong bump exits 3 and prints its problems; the right one exits 0;
    - a published `plugin.json` version exits 0 with `pending` false;
    - a `NOTES` entry newer than `plugin.json` exits 3, whether that version is published or pending; one that is not after `BUMP_SINCE` is no problem;
    - with `CLAUDE_PROJECT_DIR` on another repository it still judges its own, as `flow-history` does;
    - no tags at all, or a shallow clone, exits 1 and prints no `ok`;
    - an argument exits 1 with the usage.
  - Must not: write any file.
  - Check: `test_cycle_zzh.py`.
  - WP: WP-01

- AC-003 · CI and the release run it
  - Expected: the job `history` runs `agentic.py version-check`, and the jobs `test`, `installed` and `plugin` do not; in the release workflow its step has its own `exists != 'true'` guard and comes before `release-notes`.
  - Must not: run it in a job with a shallow clone.
  - Check: `test_ci.py`.
  - WP: WP-01

- AC-004 · The criterion is documented and this release follows it
  - Expected:
    - "Publish a version (maintainers)" holds MAJOR, MINOR and PATCH with when each applies, the three prefixes, `version-check`, `RULES_SINCE` as MINOR, and one release a day with its exception;
    - `plugin.json` is 2.40.0, and every note of `NOTES["2.40.0"]` has a prefix whose strongest is `feat`, and names 322.
  - Must not: change a published note.
  - Check: `test_cycle_zzh.py`.
  - WP: WP-01

### Work packages

#### WP-01 · The version criterion, its check and its documentation
- Wave: 1. Files: section 4. ACs: AC-001 .. AC-004.
- Patterns to mirror: `.claude/bin/installer.py:349-360`, `.claude/bin/agentic.py:606-624`.
- Gotchas: `test_lean_hook.py` requires the guide to keep naming `flow-budget.json`; `NOTES["2.40.0"]` goes directly above `"2.39.0"`, not at the top of the dict (`test_releases.py` checks the order); `acceptance/test_docs.py` caps `docs/how-to/plugin.md` at 160 lines and forbids version numbers in its prose, so the guide names `BUMP_SINCE`, never its value; installed projects ship `upgrade.py` but not the tags; the installed CI job runs these tests with no `docs/`.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_cycle_zzh.py`, then `test_ci.py`, `test_releases.py` and `test_definitions.py` (AC-003 and part of AC-001 are only there), and the full verify.

```json wp-manifest
{
  "maintainer": true,
  "flow_version": "2.39.0",
  "stack": ["python"],
  "allow_bash": ["Bash(python3 -m unittest:*)"],
  "acceptance": {"files": [".claude/bin/test_cycle_zzh.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_zzh.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": [], "codemap": null},
  "pins": {"literals": ["2.39.0"], "untouched": [{"file": "acceptance/test_docs.py", "reason": "it checks the guide's headings, paths, length and that its prose holds no version: the new text keeps them"}, {"file": "bench/acceptance/test_acceptance_bench.py", "reason": "it reads the version from plugin.json, whatever it is"}, {"file": "bench/test_bench.py", "reason": "it writes its own plugin.json in a temp dir"}]},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [],
     "files": [".claude/bin/upgrade.py", ".claude/bin/installer.py", ".claude/bin/agentic.py", ".claude/bin/shell_writes.py", ".claude/bin/test_definitions.py", ".claude/bin/test_releases.py", ".claude/bin/test_ci.py", ".github/workflows/agentic-flow-ci.yml", ".github/workflows/agentic-flow-release.yml", "docs/how-to/plugin.md", ".claude/bin/upgrade_notes.py", ".claude-plugin/plugin.json", ".claude/flow-budget.json"],
     "acs": ["AC-001", "AC-002", "AC-003", "AC-004"], "mirror": [".claude/bin/installer.py:349-360", ".claude/bin/agentic.py:606-624"]}
  ]
}
```

## 9. Test strategy
`test_cycle_zzh.py` first, on the pure functions and on a copy of the flow with its own tags; `test_ci.py` for the workflows; then every suite.

## 10. Decisions

| Decision | Discarded | Why |
|---|---|---|
| The exact next version (user's choice) | Any version of the right kind | A skipped number passes unseen, and then nobody knows whether a release is missing. |
| This release is 2.40.0 | A patch | The check is a new capability, so by its own criterion it is MINOR. |
| It binds the versions after 2.40.0 (the issue's scope) | From 2.38.0 | The notes published until now have no prefix, and the issue says they stay. |
| The last version comes from the tags | From the previous `NOTES` entry | A note written for a release that never shipped would count as published. |
| A command of its own | Inside `flow-history --check` | They fail for different reasons, and the fix is different. |
| Also in the release workflow (decided without asking) | CI only | A merge that skipped CI would publish a wrong number, and a tag is hard to take back. |

## 11. Risks and open questions
- A prefix is a person's claim: the check cannot tell that a `fix:` note breaks projects. The review of the pull request does.
- A note added to an entry that is already published is not detected.
- When a release merges but its publication fails, its tag is missing and the next pull request is told to take the same number: publish the pending version first, as the guide says.
- `acceptance/test_docs.py` looks for 1.x and 2.x versions in the guides' prose: from 3.0.0 on, it would miss one. It rejects nothing.
- Two open release pull requests: after the first one ships, the second must update from `main` and take the next number. CI only sees it when the second one runs again.
- Code review (fixed): an untagged version at or below `BUMP_SINCE` passed without being compared with the last published one, so a mistyped `2.39.1` could have been released.
- `docs/architecture/0096-semver-check.md` is the maintainer's archive copy of this plan.
- Rollback: remove the step from both workflows.

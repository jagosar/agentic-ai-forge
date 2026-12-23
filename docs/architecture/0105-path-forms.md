# Architecture: a failure that names a file in another form of its path finds its owner, and the review diffs start at the commit the run began from (issues 347 and 348; agentic-flow 2.46.0, lot 1 of 7 of issue 352's delivery)
Type: fix · Size: standard

Executed by hand by the maintainer, tests first: each test of `test_cycle_zzp.py` fails on main f4a2087, except those that guard what already works. Written with Fable 5.2, the model the user chose at the gate of 2b.

## 1. Goal
- **#347:** a verification phase failed naming two files that two packages own, and `suspects` was empty, so the run stopped instead of going to a fix cycle. The type checker ran in a subfolder and printed the paths from there. Attribution looks for the whole path from the repository's root, so it found nothing. Two more forms fail in the same way: a path quoted as JSON, with doubled backslashes, and a path that starts with `./`.
- **#348:** the per-package diffs the reviewers read are taken against `HEAD`. After a relaunch on work that is already committed they are all empty, the index is `[]` and the reviewers get no package diff.

Reproduction: for #347, on main f4a2087, in `.claude/bin`:
```
python3 -c "import agentic; m={'work_packages':[{'id':'WP-06','files':['next/web/src/ui/SideNav.svelte']}]}; print(agentic.attribute(m, ['src\\\\ui\\\\SideNav.svelte:12:3 Error: Type']))"
{}
```
The same call with `'{\"file\": \"next\\\\\\\\web\\\\\\\\src\\\\\\\\ui\\\\\\\\SideNav.svelte\"}'` (doubled backslashes) and with `./next/web/src/ui/SideNav.svelte` also prints `{}`. #348 is read in the code, not run: `stage.write_review_diffs` diffs `HEAD` against the working tree and skips an empty diff.

## 2. Scope

### Included
- `path_forms.py`, new: one function that turns a tool's output into text whose paths are whole paths from the root, and the list of the repository's files it needs.
- Its use where a failure's text is matched against owned files: `verification.attribute`, `verification.zone_lines`, `stage.own_failure`, `scoping.scoped_selection`.
- `run_base.py`, new: the commit a run began from, kept when the baseline runs, and its use in `stage.write_review_diffs`.
- `upgrade_notes_old.py`, new: the notes of the versions before 2.12.0 move there, since `upgrade_notes.py` is at its limit of lines.
- The version (2.46.0), its first notes, the budget and two sentences of `docs/how-it-works.md`.

### Excluded (non-goals)
- Paths that differ in the case of a folder or a file name.
- File names with brackets or parentheses (`[id]/page.tsx`, `(group)/x.ts`) printed from a subfolder: a path in a message is often wrapped in them, and the pattern cannot tell the two apart. `+` and `@` are read.
- `lint_scan._relative` and `findings._without_root`: other readers of paths, with their own tests; they stay as they are.
- Telling the reviewers in their prompt that no diff was written: with the run's base the index is empty only when no package file differs from it.
- #349 and #350.

## 3. Stack
Python 3.9+ standard library and `unittest`; `git`. Node 18+ for `test_workflow.mjs`, which this lot does not change.

## 4. Repository structure
```
.claude/bin/path_forms.py            WP-01  new
.claude/bin/run_base.py              WP-01  new
.claude/bin/upgrade_notes_old.py     WP-01  new: OLD, the notes before 2.12.0
.claude/bin/upgrade_notes.py         WP-01  NOTES = {**OLD, ...} and the notes of 2.46.0
.claude/bin/verification.py          WP-01  attribute and zone_lines read path_forms.whole
.claude/bin/stage.py                 WP-01  own_failure reads path_forms.whole; write_review_diffs diffs from run_base.commit()
.claude/bin/scoping.py               WP-01  scoped_selection reads path_forms.whole
.claude/bin/agentic.py               WP-01  cmd_baseline records the run's base
.claude/bin/installer.py             WP-01  INSTALL_BIN gets path_forms, run_base and upgrade_notes_old
.claude-plugin/plugin.json           WP-01  version 2.46.0
.claude/flow-budget.json             WP-01  code_lines as test_lean measures it, with its why
docs/how-it-works.md                 WP-01  the glossary entries "Review diffs" and "`acs`"
.claude/bin/test_cycle_zzp.py        AT
.claude/flow-history.json            maintainer (last commit of the delivery)
docs/architecture/0105-path-forms.md maintainer (archive copy), with its row in docs/architecture/README.md
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| Attribution | `.claude/bin/verification.py:480-498` | backslashes to `/`, the root removed, then each owned path looked for whole, with a lookbehind that refuses `./` before it | read |
| The other readers of a failure's paths | `.claude/bin/verification.py:763-770`, `.claude/bin/stage.py:606-619`, `.claude/bin/scoping.py:61-64` | the same two replacements, written again in each | read |
| What a path looks like | `.claude/bin/verification.py:348` | `FINDING_PATH_RE` | read |
| Removing the root whatever the case of its letters | `.claude/bin/findings.py:174-187` | `_without_root(text, root)`: ASCII-lowercased comparison; `receipt.py` imports it too | read |
| The repository's files | `.claude/bin/core.py:386-395` | `source_files()`: git's tracked and untracked files that are not ignored, without dependency and build folders | read |
| The review diffs | `.claude/bin/stage.py:574-592` | `git diff HEAD <tree> -- <files>` per package; an empty diff is skipped | read |
| The tree of the working state | `.claude/bin/stage.py:77-93` | `git_tree()`, None without git | read |
| Where a run that starts from nothing begins | `.claude/bin/agentic.py:371-372` | `cmd_baseline`; a relaunch with a start wave does not call it | read |
| The plan's hash changes with every edit of the plan | `.claude/bin/stage.py:288-293` | so it cannot say "the same plan" after an amendment: the title line can | read |
| A test that pins the old behaviour | `.claude/bin/test_agentic.py:553-563` | `"error in lib/util.py"` gives `{}` for a package that owns `util.py`: it stays true (no file ends with `/lib/util.py`, and `util.py` at the root is another path). Its assertions stay (the file is at its allowance of lines); `test_cycle_zzp.py` adds one: `"./src/a.py:3: AssertionError"` names WP-01, which owns `src/a.py` (known through `owned`, though this repository has no such file) | read |
| The notes file is at its limit | `.claude/bin/upgrade_notes.py:1-136` | 792 lines of 800; the entries of 1.1.0 to 2.11.0 are lines 5 to 136 | read |
| A test rewrites the notes file | `.claude/bin/test_release.py:156-159` | it replaces the text `NOTES = {` once: that text stays, at the start of a line | read |
| What `install` copies | `.claude/bin/installer.py:21-25` | `INSTALL_BIN`: a module that is not there is not installed | read |
| What the hook may import | `.claude/bin/test_hook_path.py:15-30`, `.claude/bin/test_lean_hook.py:20-30` | `findings` and other heavy modules must not load on the hook's path; both tests stay as they are | read |
| The budget | `.claude/bin/test_lean.py:44-73` | `code_lines` may not pass `flow-budget.json`, and its `why` names the design | read |
| The glossary | `docs/how-it-works.md:414`, `docs/how-it-works.md:454` | one entry per term; no version numbers; the entry "Review diffs" keeps the text `runs/review/index.json`, which `.claude/bin/test_cycle_zl.py:118` asks for | read |

What must not change: a path that exists from the root is read as today; an absolute path outside the repository names nobody; `attribute`'s result keeps its shape.

## 5. Data model
`.claude/state/run-base.json` (local, never committed): `{"commit": "<40 hex>", "title": "<the first line of architecture.md>"}`. Written when the baseline runs; removed when there is no commit to record.

## 6. Contracts between modules

```python
# path_forms.py
def repo_files():  # git's tracked and untracked files that are not ignored, every folder included (core.source_files()
#   leaves out .claude, build and others, and a file left out could not be counted), without those deleted from the
#   working tree, which the index still lists; source_files() without git. Kept for the process, with an index by file name
def owned(manifest):  # every pattern somebody owns: the packages' files, the acceptance zone's and QA's
def whole(text, owned=(), files=None):  # the text with its paths in one form. owned: patterns as owned() gives them;
#   files: the list to resolve against, repo_files() by default
```
A path `P` is **known** when it is a file of the list or a pattern of `owned` owns it (`core.owns`): a file a package owns and has not written yet, or has deleted, is still its own.
`whole` does, in this order:
1. every `\` becomes `/`, and a run of two or more `/` becomes one;
2. the repository's root and the `/` after it are removed, whatever the case of the root's letters (`findings._without_root`); the root goes through step 1 too, so a network root that starts with `//` still matches;
3. each path of the text is resolved. A path here is what `(?<![\w./+@-])((?:\.\.?/)*)([\w.+@-]+(?:/[\w.+@-]+)*\.[A-Za-z]\w*)(?![\w-])` matches: an optional run of `./` and `../`, then the path `P`. Its candidates are the files of the list that end with `/P`, and `P` itself when it is known.
   - No prefix and `P` is known: the text stays as it was (a whole path is read as today, whatever else ends like it).
   - No prefix and `P` has no `/` (a bare file name): the text stays as it was.
   - Any other case (a prefix, or an unknown `P` with a `/`): exactly one candidate replaces prefix and `P`; with none, or with more than one, the text stays as it was. So `./index.ts` printed where both `index.ts` and `web/index.ts` exist names nobody, and `../api/src/x.ts` resolves to `api/src/x.ts` when that is the only candidate.

An absolute path outside the repository never matches: after step 2 it still starts with `/`, and the lookbehind refuses a path that follows one. `whole` never raises: when the list of files cannot be read it is empty, and step 3 knows only the owned patterns. The root is passed to `_without_root` as `ROOT.as_posix()`, a string.

```python
# run_base.py
BASE = STATE / "run-base.json"
def record():  # HEAD's commit and the plan's title (pins_scan.plan_title()) into BASE, creating STATE; BASE is removed
#   when there is no git, no commit or no plan. A write that fails is ignored: the diffs are then against HEAD
def commit():  # the commit to diff from, or None: BASE's commit when its title is the plan's first line now,
#   the commit still exists and is an ancestor of HEAD (`git merge-base --is-ancestor`); None in any other case, never raises
```

- `verification.attribute`, `verification.zone_lines`, `stage.own_failure` and `scoping.scoped_selection` replace their two `.replace(...)` calls with `path_forms.whole(text, path_forms.owned(manifest))`. `zone_lines` has no manifest: its signature becomes `zone_lines(found, phase, scan, zone, owned=())`, and its two callers in `verification._suspects` pass `path_forms.owned(manifest)`, computed once before the loop. `zone_lines` keeps each line as rewritten, so `pipeline_parts.side_findings`, which looks for the file's whole path in its lines, finds it (found by the code review). `zone_lines` and `scoped_selection` still take the paths out of the text with `FINDING_PATH_RE`, which reads no `+` or `@`: those characters are read by `attribute` and `own_failure`. Nothing else of the four changes.
- `agentic.cmd_baseline` calls `run_base.record()` before `baseline(...)`, which may exit.
- `stage.write_review_diffs` diffs `stage.diff_base()` (`run_base.commit() or "HEAD"`) against the tree, and its docstring says so. `open-stage review` prints it beside `diffs` as `diffs_base`, so the record says what the diffs started from. It imports `run_base` inside the function, as `stage.py:336` does with `pins_scan`: the hook loads `stage` on every tool call.
- `upgrade_notes.py`: `from upgrade_notes_old import OLD`, and `NOTES = {` is followed by `**OLD,` on its own line. `NOTES["2.46.0"]` starts with the two notes of this lot, each beginning `fix: `. `upgrade_notes_old.py` is a new file, so it has no allowance of long lines: the five lines of the moved entries that pass 120 characters are wrapped again inside their string literals, the text of each note unchanged.

## 7. Conventions
No type annotations, as in the rest of the flow's code; lines up to 120 characters, functions up to 60 lines, files up to 800. `how-it-works.md` names no version. A new module starts with a docstring that names its design (0105) and its issues.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · A path relative to the folder the tool ran in finds its owner
  - Scenario: a repository with `next/web/src/ui/SideNav.svelte` (WP-06) and `next/web/src/ui/AppMark.svelte` (WP-04), and a verify phase that fails printing `src\ui\SideNav.svelte:12:3 Error` and `imported from ./AppMark.svelte`.
  - Action: `agentic.py verify`.
  - Expected: `suspects` holds WP-06 and WP-04, each with its file, and each one's `lines` holds its own line.
  - Must not: name a package for a path that two files of the repository end with; for `./index.ts` when both `index.ts` and `web/index.ts` exist; for a bare file name with no `./` before it; for an absolute path outside the repository; name another package's file for a path that a package owns and has not written (`src/a.ts` owned and missing, `packages/x/src/a.ts` existing: the owner of `src/a.ts` is named, as today).
  - Check: `test_cycle_zzp.py`.
  - WP: WP-01

- AC-002 · The other forms: quoted, with `./`, with another case in the root
  - Scenario: the same repository.
  - Action: `path_forms.whole` and `verification.attribute` on a line with the whole path quoted as JSON (doubled backslashes), with `./` before it, and absolute with the root's letters in another case.
  - Expected: each names WP-06.
  - Must not: change a path that already is whole; raise when the list of files cannot be read.
  - Check: `test_cycle_zzp.py`.
  - WP: WP-01

- AC-003 · The stop gate, the zones and the scoped tests read the same forms
  - Scenario: an acceptance failure that names a package's file from a subfolder; a failing line that names a QA test and an acceptance test from a subfolder.
  - Action: `stage.own_failure`, `verification.zone_lines`, `scoping.scoped_selection`.
  - Expected: the package's own lines are found; the zone gets its file; the scoped selection holds the test file by its whole path.
  - Must not: keep a copy of the two replacements in any of the four functions.
  - Check: `test_cycle_zzp.py`.
  - WP: WP-01

- AC-004 · The review diffs start where the run began
  - Scenario: a repository whose baseline ran at commit X; a package's file is then changed and committed, and another one is changed and left uncommitted.
  - Action: `agentic.py open-stage review`.
  - Expected: `runs/review/index.json` lists both packages, and the first one's diff holds its committed change.
  - Must not: use the base of another plan (another title), of a commit that is no ancestor of `HEAD` or that no longer exists; in those cases, and with no `run-base.json`, the diff is against `HEAD` as today. A baseline that runs again moves the base to the `HEAD` of that moment.
  - Check: `test_cycle_zzp.py`.
  - WP: WP-01

- AC-005 · The release pieces
  - Expected: `INSTALL_BIN` holds `path_forms`, `run_base` and `upgrade_notes_old`; `NOTES` holds every version it held, in the same order of keys, and `2.46.0` with a `fix: ` note that names #347 and another that names #348 (later lots add theirs); `plugin.json` says 2.46.0; `upgrade_notes.py` has 700 lines at most; `agentic.py quality` exits 0; the two glossary entries say what changed.
  - Must not: drop or reword a note of an earlier version.
  - Check: `test_cycle_zzp.py`.
  - WP: WP-01

### Work packages

#### WP-01 · Path forms and the run's base
- Wave: 1. Files: section 4. ACs: AC-001 .. AC-005.
- Patterns to mirror: `.claude/bin/scoping.py:1-20` (a small module beside verification, with its docstring), `.claude/bin/findings.py:174-187` (the root removed without regard to case), `.claude/bin/stage.py:77-93` (git calls that never raise).
- Gotchas:
  - the hook loads `guardrail`, `stage`, `verification` and now `path_forms` on every tool call, and two tests forbid `findings` there: `path_forms` imports only `core` at its top and imports `_without_root` inside `whole()`, with a comment that says why; `run_base` is imported inside the two functions that use it (`agentic.cmd_baseline` through `sibling("run_base")`);
  - `verification.py` has 780 lines of 800 and `agentic.py` 776: each call site changes in place, with no new function there;
  - `repo_files()` is kept for the process (`functools.lru_cache`): a test that changes the repository's files calls `repo_files.cache_clear()`;
  - `own_lines` calls `attribute` once per line: the list of files must not be read again each time;
  - a diff from a commit to a tree is `git diff <commit> <tree> -- <files>`, as today with `HEAD`;
  - `record()` runs before the baseline's early exit (`sys.exit(0)` when the plan has no verify commands);
  - the title is the first line of `architecture.md`, stripped; an amended plan keeps it.
- Exact imports. `path_forms`: `from core import ROOT, at_entity, owns, qa_entity, source_files, wps` at the top; `from findings import _without_root` inside `whole()`. `run_base`: `from core import ROOT, STATE` and `from pins_scan import plan_title`.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_cycle_zzp.py`, then every suite.

```json wp-manifest
{
  "maintainer": true,
  "flow_version": "2.45.1",
  "stack": ["python"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(node .claude/bin/test_workflow.mjs:*)"],
  "acceptance": {"files": [".claude/bin/test_cycle_zzp.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_zzp.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": [], "codemap": null},
  "pins": {"literals": [], "untouched": [
    {"file": "acceptance/test_docs.py", "reason": "it checks headings, links and lengths; how-it-works changes two entries"},
    {"file": "bench/acceptance/test_acceptance_bench.py", "reason": "it reads the version from plugin.json"},
    {"file": "bench/test_bench.py", "reason": "it writes a plugin.json of its own in a temporary folder"}]},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [],
     "files": [".claude/bin/path_forms.py", ".claude/bin/run_base.py", ".claude/bin/upgrade_notes_old.py", ".claude/bin/upgrade_notes.py", ".claude/bin/verification.py", ".claude/bin/stage.py", ".claude/bin/scoping.py", ".claude/bin/agentic.py", ".claude/bin/installer.py", ".claude-plugin/plugin.json", ".claude/flow-budget.json", "docs/how-it-works.md"],
     "acs": ["AC-001", "AC-002", "AC-003", "AC-004", "AC-005"], "mirror": [".claude/bin/scoping.py:1-20", ".claude/bin/findings.py:174-187", ".claude/bin/stage.py:77-93"]}
  ]
}
```

## 9. Test strategy
`test_cycle_zzp.py` first, red; then the code; then, by hand, every suite: `python3 -m unittest discover -s .claude/bin -p "test_*.py"`, `-s acceptance`, `-s qa`, `-s bench -p "test_*.py"`, `-s bench/acceptance`, `node .claude/bin/test_workflow.mjs` and `python3 .claude/bin/agentic.py quality`. The tests build their repository in a temporary folder with `testutil`, with real `git` and no network.

## 10. Decisions
| Decision | Discarded | Why |
|---|---|---|
| Resolve a relative path against the repository's files, and only when exactly one file ends with it | Match the end of each owned path | A package may own a folder, whose files the manifest does not list; and "one file in the whole repository" refuses more than "one owner". |
| A bare file name counts only after `./` or `../` | Any bare name that is unique | A stack line of a dependency names `index.js`; the folder of dependencies is not in the list, so the only `index.js` left would be blamed. |
| One function for the four readers | Fix `attribute` alone | The stop gate and the zones failed in the same way, and the four copies had already drifted from `findings`. |
| The base is the `HEAD` of the last baseline, checked by the plan's title and by ancestry | The merge base with the default branch | The flow does not know that branch's name; a baseline is the moment a run starts from nothing. |
| Title, not hash, to say "the same plan" | `stage.plan_hash()` | An amended plan has another hash, and its relaunch is the case of #348. |
| Hypotheses of #347, each tested by the reproduction: (1) backslashes are not normalised: false, they are; (2) the path is relative to a subfolder: true, `{}`; (3) a quoted path doubles its backslashes: true, `{}`; (4) a `./` prefix: true, `{}`; (5) the root in another case: false on Linux for a folder's case (`findings` covers the letter of a drive, `attribute` does not): covered by step 2 | | |
| The old notes move to their own file | Shorten notes | The limit is of lines per file; no note is lost. |
| Fable 5.2 wrote this plan | The latest Opus, as the gate recommends | The user switched to it at the gate. |

## 11. Risks and open questions
- A file printed from a subfolder whose real target is in an ignored folder (a dependency's `src/index.ts`) and whose path ends like exactly one file of the repository would be blamed on that file's owner. The cost is one fix attempt that finds nothing to fix.
- A message that quotes an import written relative to the importing file (`Cannot find module './config.json'`) names the owner of the one file that ends with it, beside the importer. That is the form the field report of #347 expected an owner for (`./AppMark.svelte`); the cost is a package sent to a fix with a line that is not its fault. Found by the code review of the next lot; kept.
- #348 was matched by reading the code; the run's git state was not seen. The issue's run was relaunched with a start wave, which keeps the base. A relaunch from nothing runs the baseline again and moves the base to that `HEAD`: work committed before it is not in the diffs, as today; the way to keep it is to relaunch with a start wave.
- History rewritten between the baseline and a relaunch (a rebase, an amend, a squash) leaves the base outside `HEAD`'s ancestors: the diffs are then against `HEAD`, as before this design, and `diffs_base` says `HEAD`. A merge of another branch after the baseline would put that branch's changes to the packages' files in their diffs: with a merge commit after the base, the diffs are against `HEAD` too (fixed after the review of the whole branch, with its test). The rewrite of history is not handled.
- A run that started before this version has no `run-base.json`: its review diffs are against `HEAD`, as before.
- `version-check` asks for 2.45.2 while every note of 2.46.0 starts with `fix: `: it passes once a later lot of this delivery adds its `feat: ` note. It runs at the end of the delivery, with `flow-history`.
- Rollback: revert the lot's commit; `run-base.json` is ignored by older versions.

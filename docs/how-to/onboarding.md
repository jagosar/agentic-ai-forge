# Onboarding: bring a repo into the flow, or bring it up to date

> The outputs below show the shape of what the installer prints: `<old>` and `<new>` stand for flow versions, `<N>` for a count and `<repo>` for your folder. They were checked against a run of the installer on a new repo and on one with an older flow.

Two situations, one command:

| Your repo | Go to |
|---|---|
| Has never used the flow | [A. A repo without the flow](#a-a-repo-without-the-flow) |
| Has an older version of the flow (from the template or the plugin) | [B. A repo with an older flow](#b-a-repo-with-an-older-flow) |

You need `git`, `python3` 3.9+ and Claude Code. On Windows, see [README.md › Windows](README.md#windows). For GitLab repos, see [gitlab.md](gitlab.md).

## A. A repo without the flow

### 1. Start from a clean branch

```bash
cd ~/my-repo
git switch -c chore/agentic-flow
```

The installer refuses to write over uncommitted changes in the files it manages, so commit or stash first.

### 2. Install

With the plugin, in a Claude Code session inside the repo: `/agentic-flow:init`. Without it, from a clone of agentic-flow:

```bash
python3 ~/agentic-flow/.claude/bin/agentic.py install ~/my-repo --dry-run   # what it would do
python3 ~/agentic-flow/.claude/bin/agentic.py install ~/my-repo
```

What it prints:

```
agentic-flow unknown -> <new> -> <repo>
  new: <N>
    ...
  settings.json: allow Bash(python3 .claude/bin/agentic.py:*), allow Workflow(agentic-implement), deny Bash(git reset --hard:*), deny Bash(git clean:*), deny Bash(rm -rf:*), hook PreToolUse, hook PermissionRequest, hook PostToolUse, hook PostToolUseFailure, hook SubagentStop, env BASH_DEFAULT_TIMEOUT_MS, env BASH_MAX_TIMEOUT_MS, enableWorkflows
  .gitignore: .claude/state/, .agentic-result.json, .claude/settings.local.json, .agentic-tmp/
  .claude/agentic.json: created with the defaults
  rules: common, typescript
  quality baseline: created
RESULT: OK
```

- **The new files** (each is listed where the `...` is) go under `.claude/`: the agents, `/architect`, `/implement` and `/retro`, the workflow, `agentic.py` and the rules library.
- **`settings.json`** is created with the flow's permissions, its hooks and two timeouts. If you already had one, it is merged: nothing of yours is removed.
- **`.gitignore`** gets the flow's state, its scratch folder and `settings.local.json`, which holds one machine's permissions.
- **Rules:** the installer detects your languages (here from `package.json` and `tsconfig.json`) and installs their rules next to the common ones.
- **Quality baseline:** the size limits your code has today, so that new code is measured against them.

### 3. Review and commit

```bash
git status --short          #  ?? .claude/   ?? .gitignore
git add .claude .gitignore
git commit -m "Add agentic-flow"
```

Commit before running the installer again: a second run over the uncommitted `.gitignore` stops with `install: nothing was written` and exit code 3. That guard is what makes every install undoable with git.

### 4. Open a new session

Close the session and open a new one in the repo, so Claude Code loads the commands, agents, hook and workflow. Trust the folder when asked (without it, the project's permissions do not apply). On Pro, enable **Dynamic workflows** in `/config`.

### 5. Your first feature

```
/architect Add a 15-minute preset to the timer, next to 25 and 50
```

The architect explores the code first, asks what it cannot deduce, and writes `architecture.md`. For a small typed project, the manifest at the end of it looks like this example:

```json
{
  "stack": ["typescript"],
  "allow_bash": ["Bash(npm run typecheck)", "Bash(npm run lint)", "Bash(npm test)", "Bash(npx vitest run:*)"],
  "acceptance": {"files": ["tests/acceptance/"], "command": "npx vitest run tests/acceptance",
                 "files_command": "npx vitest run {files}"},
  "verify": {"types": "npm run typecheck", "lint": "npm run lint", "tests": "npm test"},
  "docs": {"files": ["README.md", "CHANGELOG.md"], "codemap": null},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [], "files": ["src/timer.ts", "tests/timer.test.ts"],
     "acs": ["AC-001"], "mirror": ["src/timer.ts:1-30", "tests/timer.test.ts:1-20"]}
  ]
}
```

Three choices worth checking in your own project:
- **Acceptance inside the test runner's reach.** If the runner's configuration only includes some folders, the acceptance zone goes under one of them. A folder outside would never run.
- **Verify only what runs on your machine.** A build or a suite that needs a service or a desktop you do not have stays in CI; the flow runs what you can run.
- **Specific commands.** `validate` rejects open rules such as `Bash(npm:*)`.

Then `/implement`, follow it with `/workflows`, and approve the commit at the end. See [terminal.md](terminal.md) for the run itself.

## B. A repo with an older flow

The repo may have an install record or not (one created from the template in an early version has none), may still carry the flow's own tests, and may have commands or agents of its own, a live `architecture.md` and archived designs. None of that is lost.

### 1. Clean branch, then preview

```bash
cd ~/my-repo
git switch -c chore/update-agentic-flow
python3 ~/agentic-flow/.claude/bin/agentic.py install . --dry-run
```

### 2. Upgrade

```bash
python3 ~/agentic-flow/.claude/bin/agentic.py install .
```

Or update the plugin (`claude plugin update agentic-flow@agentic-flow`), restart the session and run `/agentic-flow:init`. What it prints:

```
agentic-flow <old> -> <new> -> <repo>
  new: <N>
    ...
  updated: <N>
    ...
  unchanged: <N>
  settings.json: unchanged
  rules: common, typescript
  quality baseline: kept
upgrade notes:
  - validate warns about a package validation command over the whole module, …
  - feat: the flow's versions follow a written SemVer criterion, …
RESULT: OK
```

What happens:
- **The first line** shows the jump. `unknown ->` means there was no install record: the installer still recognises every flow file that matches a version the flow once published, and updates it without `--force`.
- **New files:** the pieces added since your version.
- **Untouched:** your own commands and agents, a `settings.json` that already has everything, `architecture.md` and `docs/architecture/`.
- **`validate: OK`** is printed too when the repo has a plan: it still validates with the new flow.
- **`fixed for you:`** lists, when there is any, the known problems this upgrade fixes among the stops this repo had.

If you had edited a flow file, it would be listed under `modified by you (left alone)`, with the new version in `.claude/state/upgrade/`. Compare them with `diff -ru .claude/state/upgrade/.claude .claude` and merge by hand.

### 3. Read the notes, run the tests, commit

- **Notes.** The upgrade notes are what may affect you: a removed command that a script of yours calls, a prompt you customised. Older plans keep working.
- **Tests.** If the repo carries the flow's own suite, `python3 -m unittest discover -s .claude/bin -p "test_*.py"` runs it.
- **Commit:** `git add -A && git commit -m "Update agentic-flow"`, then open a pull request.

## When something goes wrong

| Symptom | Fix |
|---|---|
| `install: nothing was written` (exit 3) | A flow file has uncommitted changes, or a run is in progress. Commit or stash (or `--allow-dirty`), or `python3 .claude/bin/agentic.py stop` |
| `not a git repository` | The flow needs git: `git init` and commit first |
| Files under `modified by you` that you never touched | A formatter changed them (line endings do not count in a current flow). Compare with `.claude/state/upgrade/` and use `--force` if nothing is yours |
| `validate: FAILED: …` after upgrading | The current plan predates a rule of the new version. Ask `/architect` to revise it |
| The flow's tests fail on your own commands or agents | An old flow: update it, and the flow's tests accept a project's extra commands and agents |

More on updates: [plugin.md › Update](plugin.md#update).

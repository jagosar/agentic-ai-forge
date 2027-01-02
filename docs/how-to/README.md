# Guides: building with agentic-flow

> Reviewed on 2026-10-19 with Claude Code 2.1.302 and the official documentation at [code.claude.com/docs](https://code.claude.com/docs/en/overview).
> Read this page first: it covers what every environment shares, then follow the guide for yours.
> For what each piece does and why, see [What's inside](../../README.md#whats-inside) in the README. For the diagrams (sequence, lifecycle, the hook's decision, permissions), see [How it works](../how-it-works.md).

## Pick your environment

| Environment | Guide | Best for | Status |
|---|---|---|---|
| Terminal (CLI) | [terminal.md](terminal.md) | Full control, scripting, SSH | **Tested**: complete `/implement` with the native workflow, including a real fix cycle and living docs; the fallback mode end to end |
| Claude Code Desktop | [desktop.md](desktop.md) | Everyday work with a graphical interface | **Partly tested**: scripts and agents run from the app; the `/architect` interview in the UI, not yet |
| VS Code / Cursor | [vscode.md](vscode.md) | Reviewing diffs in the editor | Not tested |
| JetBrains | [jetbrains.md](jetbrains.md) | IntelliJ, PyCharm, WebStorm… | Not tested |
| Web and iOS (cloud) | [web-ios.md](web-ios.md) | Starting or following work away from your machine | Not tested |
| GitHub Actions | [ci-github-actions.md](ci-github-actions.md) | Automatic QA on every pull request | Not tested |
| Onboarding | [onboarding.md](onboarding.md) | Bringing a repo into the flow, or an older flow up to date | **Tested** on a new repo and on one with an older flow |
| GitLab | [gitlab.md](gitlab.md) | The same, for repos hosted on GitLab, and the flow's tests in GitLab CI | Install and upgrade as in onboarding; the GitLab CI job and merge requests, not yet |
| Plugin | [plugin.md](plugin.md) | Installing or updating the flow in an existing repo | **Tested** in a real session with `--plugin-dir`; from the marketplace, not yet |
| Measurement bench | [Measurement bench](bench.md) | Comparing flow versions with real runs | **Tested** with a real `claude` on five fixtures, three sessions each; the results are in `bench/RESULTS.md` |

## Requirements

1. **A plan:** Pro, Max, Team or Enterprise (or a Console account). The free plan does not include Claude Code.
2. **The Claude Code CLI.** The fallback mode needs it; with the native workflow it is recommended but optional. The desktop app and the VS Code extension ship their own Claude Code, but that does not put `claude` on your `PATH` (`AGENTIC_CLAUDE` can point at another CLI). On Windows with Git installed outside Program Files, run `agentic.py doctor --fix`: it writes `CLAUDE_CODE_GIT_BASH_PATH` so Claude Code runs the hooks in Git Bash. The recommended installer updates itself:

   ```bash
   curl -fsSL https://claude.ai/install.sh | bash
   ```

3. **`git` and `python3` 3.9 or later.**
4. **macOS, Linux, WSL 2 or Windows with Git for Windows.** On Windows, see [below](#windows). On the others, an optional [sandbox](sandbox.md) keeps the agents' commands out of the flow's files.

Check your setup:

```bash
git --version && python3 --version && claude --version && claude doctor && claude auth status
```

You should see a Claude Code version, `claude doctor` without errors, `"authMethod": "claude.ai"` with your `subscriptionType`, and Python 3.9 or later.

### Windows

Native Windows runs the flow's own code, and its test suite runs on Windows and Linux in CI. Full runs on Windows are reported too: [this field report](../roadmap/field-report-2026-11-powershell.md) lists what they found.

1. **Git for Windows.** Claude Code runs hooks and its Bash tool in Git Bash when Git for Windows is installed. Without it, the flow's guardrail hook never runs, so do not use the flow there.
2. **A `python3` command.** The hook and the agents still call `python3`. The python.org installer only creates `python` and `py`; the Microsoft Store Python creates `python3`. Check it in Git Bash: `python3 --version` must print 3.9 or later. If it prints `Python was not found` instead, that is Windows' Store shortcut: install Python from the Store, or turn the shortcut off in **Settings → Apps → Advanced app settings → App execution aliases** and use WSL.
3. **Or WSL 2.** Inside WSL everything works as on Linux.

Line endings are not a problem: an upgrade recognises a flow file checked out with CRLF (`core.autocrlf=true`) as intact.

## Install the flow in a project

**A new project**, from the template:

```bash
gh repo create my-project --template jagosar/agentic-ai-forge --private --clone
```

**An existing project, with the plugin (recommended).** In a Claude Code session inside the repo, run `/plugin install agentic-flow --marketplace jagosar/agentic-ai-forge`, then `/agentic-flow:init`. [plugin.md](plugin.md) covers updates and what happens to your own changes.

**An existing project, by hand:**

```bash
git clone --depth 1 https://github.com/jagosar/agentic-ai-forge /tmp/agentic-flow
```

```bash
python3 /tmp/agentic-flow/.claude/bin/agentic.py install .
```

It is the same installer the plugin uses. It copies the flow, adds what it needs to your `.claude/settings.json` without removing anything of yours, and detects your languages. Running it again is safe:

<p align="center"><img src="../assets/screens/install.png" width="760" alt="Real output of agentic.py install in a TypeScript repo: 23 new files, the settings.json additions, the .gitignore lines, the default config and the common and TypeScript rules. A second run reports everything unchanged."></p>

Commit it, so your team, CI and cloud sessions get the flow too:

```bash
git add .claude .gitignore && git commit -m "Add agentic flow"
```

Then open `claude` once in the folder and **accept the trust prompt**. Without it, Claude Code ignores the project's `permissions.allow`; hooks and `deny` rules apply anyway, except in a cloud session with several repositories or a thread inside a Claude project, where no project hook runs: `hooks-check` tells you.

Check it:

```bash
python3 .claude/bin/agentic.py validate
```

In a project without a design yet, the expected answer is `.../architecture.md does not exist. Run /architect first.` Any message about `model:` means a definition has been modified.

## The working cycle

1. **Design:** `/architect <request>`. Include the goal, the scope and any constraint you already know; the interview refines the rest. Before writing `architecture.md`, it names the model it is running on and waits for your go-ahead, so you can switch to Opus first.
2. **Read the plan:** especially section 6 (contracts) and section 8 (work packages and waves). If every wave has a single package, ask for "contracts first" to get parallelism.
3. **Commit the design:**

   ```bash
   git add architecture.md && git commit -m "Architecture: <topic>"
   ```

4. **Build:** `/implement`. It records the baseline, then runs wave 0 (acceptance tests), the waves, the phased verification (which separates regressions from pre-existing failures), review, QA, fixes and the documentation.
5. **Read the report.** `/implement` presents, in this order: the status, the test audit, each package with its status and checks, the verification, the review (confirmed and refuted findings), QA, the fixes, the documentation and what is pending.
   - Implementation defects are fixed automatically, at most twice per package. Design defects come back to you, to take to `/architect`.
   - Each package ends in `DONE`, `DONE_WITH_CONCERNS` (it works, with doubts the reviewer already weighed), `NEEDS_CONTEXT` or `BLOCKED`. The last two stop that package until you settle the cause.
   - *Needs validation* items are facts the code cannot settle, with how to check them. They never block.
   - Each agent's `not_checked` list says what it skipped or could not verify.
   - `gate_denials` counts, per package, how many times the stop gate refused a report because its acceptance tests failed. Denials followed by a green report are a good sign; two denials deserve a look at that package's tests.
6. **Commit and push.** Do it yourself or ask the main session. The flow's agents cannot: the hook blocks them.

If a stage stops (a package that ends `BLOCKED`, or `NEEDS_CONTEXT` a second time; a broken acceptance test), fix the cause (usually a gap in `architecture.md`, revisited with `/architect`) and resume from that wave with `/implement <wave>`, for example `/implement 2`.

### Two ways to run

- **Native workflow (default).** `/implement` launches the `agentic-implement` workflow (`.claude/workflows/`), a Claude Code script that runs the whole pipeline deterministically in the background: agents in parallel, schema-validated reports and adversarial review. Follow it with `/workflows`. On Pro, enable **Dynamic workflows** in `/config`; the template already sets `"enableWorkflows": true`.
- **Fallback mode.** Without workflows, `/implement` runs `agentic.py run-pipeline`: the same pipeline, with the same schemas, prompts and limits, starting one `claude -p` process per agent. It needs the `claude` CLI on the `PATH`, or `AGENTIC_CLAUDE`, and checks its login once before the first agent. It is also the engine for CI.

`/implement` picks automatically. To force the fallback: `/implement fallback`. Both are diagrammed in [How it works § 6](../how-it-works.md#6-native-workflow-and-fallback-mode).

## Good practice

- **A `CLAUDE.md` at the root** with the repo's conventions (style, test commands, prohibitions). Every agent reads it.
- **In existing code, demand references.** Every package should list its "patterns to mirror" with `file:lines`. A plan that says "follow the project's style" without pointing at it is incomplete.
- **Exact contracts.** Parallelism depends on section 6. A vague contract does not fail in the wave; it fails at integration.
- **One feature per session**, each on its own branch or worktree, with its own `architecture.md`.
- **Don't edit a package's files by hand while its wave runs:** the ownership check would flag it.
- **Commit after each wave** on long jobs, to have a point to return to.
- **Declare the `stack`.** With `"stack": ["python"]` in the manifest, agents get that language's rules even in an empty repo.
- **Turn on living documentation** with a `docs` section in the manifest. If a package must write real documentation (an API manual, say), keep it out of the `docs` zone: a file cannot have two owners.
- **On Pro, keep an eye on `/usage`.** Several agents in parallel spend the plan's limits quickly.

## Language rules

`.claude/rules-library/` holds the common rules (`common.md`) and rules for eleven languages: Python, TypeScript/JavaScript, Go, Rust, Java, Kotlin, C#, Ruby, PHP and Swift, adapted from ECC, and PowerShell, written for the flow (Pester 3.4 traps, and how to write a report the flow reads). Each has the same sections: style, errors, tests, security and the usual commands for `verify`.

- **Installed by** `rules-sync`, when `/architect` finishes and when `/implement` starts. It copies to `.claude/rules/agentic/` the common rules, the rules of the manifest's `stack` and those of the languages it detects.
- **Delivered to the agents twice:** Claude Code loads `.claude/rules/` by itself (language rules only around files of that language, thanks to `paths:`), and the flow hands them to its agents: at the end of the brief of those that write, in the prompt of those that judge.
- **When they disagree:** `architecture.md` wins, then the existing code, then your own rules, then these.
- **To adapt them:** put your rules in `.claude/rules/`, outside `agentic/` (which `rules-sync` rewrites). If you edit a library file, plugin updates leave it alone.
- **A language without rules:** remove it from `stack` and write its conventions in section 7.

## Follow and stop the work

- **The session stays free.** Waves and QA run in the background; keep talking to the session while they work.
- **"How is it going?"** The launcher answers from the **ledger**, `.claude/state/ledger.md`, written by `agentic.py` rather than the model, so it survives context compaction:

  <p align="center"><img src="../assets/screens/ledger.png" width="760" alt="The ledger after a real run: every stage OK and six agents done or passed."></p>

- **"Is it stuck?"** When an agent of the run is waiting for your permission or an answer, `agentic.py status` lists it first, under **Waiting for you**: which package it is, what it asks for and since when. Approve or answer the prompt in Claude Code and the line goes away. Under **Quiet agents** it lists the agents with no tool call for 15 minutes: a long test, or a hung agent. A computer that sleeps stops the agents, so keep it awake for a long run: `caffeinate -i` on macOS, `systemd-inhibit` on Linux, `powercfg /change standby-timeout-ac 0` on Windows.
- **"Stop."** With the native workflow, from `/workflows`: select the run and press `x`; `p` pauses and resumes, and a stopped run can be relaunched, reusing what already finished (after a lost gatekeeper answer, relaunch it instead, with `start_wave` past wave 0, as the stop's detail says). In the fallback mode, `agentic.py stop` ends the agents, lets the command of the flow that is running finish and starts nothing more: the run ends as `stopped`.

## Configuration

`.claude/agentic.json`:

```json
{
  "timeout_s": 1800,
  "auth": "subscription",
  "max_fix_cycles": 2
}
```

- **`timeout_s`:** the longest a stage may run; agents still alive are ended and marked `TIMEOUT`. For a one-off change: `AGENTIC_TIMEOUT_S`. The stop gate runs the acceptance suite inside the implementer's time (up to 14 minutes per check): with a slow suite, raise `timeout_s` or expect a `TIMEOUT`.
- **`auth: "subscription"`:** agents run on your subscription. In `-p` mode Claude Code uses `ANTHROPIC_API_KEY` whenever it exists, so the launcher removes `ANTHROPIC_API_KEY` and `ANTHROPIC_AUTH_TOKEN` from the agents' environment. Use `"inherit"` only to bill the API.
- **`max_fix_cycles`:** fix cycles allowed per package before it escalates to a person.
- **`escalation`, `max_agent_calls`, `verifier_escalation`:** the last fix attempt of a package runs on Opus (false turns it off); `verifier_escalation: true` runs the verifier, which tries to refute each finding that blocks, on Opus too (off by default; the result and the receipt record `verifier_model`); a budget in agent calls that reserves review and QA before a fix cycle (null: none). Models are otherwise set by alias.

## Script reference

```bash
python3 .claude/bin/agentic.py validate                # manifest and models are consistent; warns about oversized packages or a chain of waves
python3 .claude/bin/agentic.py sync-permissions        # agents' permissions in settings.local.json
python3 .claude/bin/agentic.py pipeline-plan           # the plan the workflow follows (JSON)
python3 .claude/bin/agentic.py baseline                # the suite before any change
python3 .claude/bin/agentic.py verify                  # phases against the baseline + acceptance (JSON); quality --init starts the clean-code ratchet
python3 .claude/bin/agentic.py stack                   # detected languages against the manifest's stack
python3 .claude/bin/agentic.py rules-sync              # installs the stack's rules in .claude/rules/agentic/
python3 .claude/bin/agentic.py codemap                 # deterministic code map in docs/CODEMAP.md
python3 .claude/bin/agentic.py callers                 # who calls the symbols a change touched (what the reviewer reads)
python3 .claude/bin/agentic.py hooks-check             # whether the guardrail hook runs here (exit 3 if not); sessions-check: another session in this folder
python3 .claude/bin/agentic.py doctor [--fix]          # what the flow left stale in this project; --fix repairs the safe ones
python3 .claude/bin/agentic.py plan-picture            # the manifest as a picture in .claude/state/plan.html
python3 .claude/bin/agentic.py docs-check              # links, anchors and paths in the documentation
python3 .claude/bin/agentic.py install ../other-repo   # installs or updates the flow in another repo (`update`: and checks it)
python3 .claude/bin/agentic.py briefs                  # writes each agent's slice of architecture.md in .claude/state/briefs/
python3 .claude/bin/agentic.py status                  # the ledger: every agent and stage, with tokens and cost; `stats`: the run history
python3 .claude/bin/agentic.py stop [WP-02]            # stops every running agent, or only the one named; `release [QA]` frees its claim
python3 .claude/bin/agentic.py mark WP-02 blocker note # annotates by hand
python3 .claude/bin/agentic.py run-pipeline            # fallback mode, the whole pipeline (--start-wave N, or --resume)
python3 .claude/bin/agentic.py run-acceptance          # or stage by stage; wave 0: the test-author writes the acceptance tests
python3 .claude/bin/agentic.py acceptance --expect red|green  # red before the code, green after it; alone, this run's tests; `suite`, all
python3 .claude/bin/agentic.py run-wave 1 [WP-02]      # wave 1 in parallel, or a single package
python3 .claude/bin/agentic.py run-wave 1 WP-02 --fix  # fix its defects from the newest review or QA (--all: medium and low too)
python3 .claude/bin/agentic.py run-review              # code reviewer (read-only)
python3 .claude/bin/agentic.py run-qa                  # QA agent
python3 .claude/bin/agentic.py run-docs                # doc-updater, after codemap
python3 .claude/bin/agentic.py check-wave 1            # ownership check
python3 bench/bench.py ab --a <ref> --b <ref>          # compares two versions of the flow (see the bench guide)
```

- **Exit codes:** `0` all good, `1` usage error or invalid manifest, `3` needs review, `4` the fix-cycle limit was reached.
- **Each agent's report** (fallback mode): `.claude/state/runs/<ID>.json` (field `structured_output`) and `<ID>.log`. `run-pipeline` saves the run's result in `.claude/state/runs/workflow-result.json`.
- **What a fix attempt changed:** `.claude/state/runs/<ID>.fix-N.diff`, which the next attempt reads (N is the attempt in this run).

## Troubleshooting

| Message or symptom | Cause | Fix |
|---|---|---|
| `does not support this model; version X or newer is required` | An old CLI for a new model | `claude update`. With npm: `npm install -g @anthropic-ai/claude-code@latest` (with nvm, use nvm's npm) |
| `Ignoring 1 permissions.allow entry ... not been trusted` | The folder is not trusted | Open `claude` in it once and accept the prompt |
| `hooks-check` exits 3, or `GUARDRAIL HOOK SAW NO FLOW AGENT` | Claude Code does not run the project's hook here: a cloud session with several repositories, a thread inside a Claude project, `disableAllHooks`, Windows without Git Bash found (`CLAUDE_CODE_GIT_BASH_PATH`), `python3` missing for hooks, or a git worktree | Read the hints `hooks-check` prints (its JSON's `diagnosis`); on Windows run `agentic.py doctor --fix` and restart; or use `/implement fallback`, or open a session with this repository alone |
| `Invalid manifest: ... model: sonnet` or `opus` | Someone pinned another model in an agent or command | Restore `model: sonnet` (working agents and `/implement`), `model: haiku` (only the `gatekeeper`) or `model: opus` (`/architect`, `plan-reviewer`) |
| `File with two owners` | Two zones overlap in the manifest | Fix the manifest with `/architect`; see the example below |
| `RESULT: REVIEW` with `NO REPORT` | The child process failed (usage limit, network, auth) | Read `.claude/state/runs/<ID>.log` |
| `TIMEOUT` | The stage exceeded `timeout_s` | Raise `timeout_s` or split the package |
| `OUTSIDE OWNERSHIP` | An agent wrote outside its zone, or a build artefact is not ignored | Check `git diff`. For an artefact (`dist/`…), add it to `ignore` in the manifest |
| `[agentic guard] ... does not own ...` | The hook did its job | If the file should belong to that package, fix the manifest with `/architect` |
| `ALREADY PASS WITHOUT CODE` in wave 0 | The acceptance tests prove nothing | Revisit the criteria with `/architect`: they lack a concrete observable result |
| `has used up its 2 --fix cycles` | The defect won't yield to repetition | Decide yourself, or change the contract or the criterion with `/architect` |
| `mirror points to a file that does not exist` / `out of range` | The plan cites code that is not there | Ask `/architect` to correct the "patterns to mirror" |
| Verification reports a `pre-existing failure` | That phase failed before the run | It neither blocks nor is blamed on a package. Fix it separately, or request it as a `fix`. Declare `reports` in the manifest so failures are compared by test name |
| `... is existing quality configuration, or a security scanner's` | An agent tried to relax a linter, a formatter or a test runner, or to write a security scanner's configuration, even a new one | As intended. If the design really requires it, add `"config_edit": true` to that package with `/architect` |
| `tests are not disabled to turn them green` | An agent tried to add `skip`, `xfail` or `only` | Fix the test or report it blocked (`BLOCKED` for an implementer, `BLOCKER` for the others). Conditional skips (`skipIf`) are allowed |
| `the report says DONE but the acceptance tests of your package fail` | The stop gate refused an implementer's report; it keeps working with the failing lines | Nothing, unless it reaches `denial 2 of 2`: then the report goes through and the fix cycle or you take over |
| `... looks like an AWS access key` (or another credential) | An agent was about to write something shaped like a credential | Use environment variables or synthetic values |
| `bypassing git hooks ... is not allowed` | `--no-verify`, `commit -n` or `core.hooksPath` | Fix what makes the git hook fail |
| A package returns `BLOCKED` about its acceptance tests | A test is wrong and the package cannot touch it | Check the diagnosis, fix the test, and resume with `/implement <wave>` |
| A package returns `NEEDS_CONTEXT` twice | The brief and then the whole `architecture.md` did not settle a decision it needs | Add the decision to the plan with `/architect`, then resume |
| Every wave has a single package | The architect chose real layers | Ask for "contracts first" |
| `python3: command not found` or `Python was not found` (Windows) | There is no `python3` command, or it is the Store shortcut | See [Windows](#windows), or work inside WSL |
| `No module named 'fcntl'` (Windows) | A flow from before Windows support | Upgrade the flow (`/agentic-flow:init` or `agentic.py install`) |
| `/implement` uses the fallback mode on Pro | Workflows are not enabled | Enable them in `/config` (Dynamic workflows) or with `"enableWorkflows": true` |
| The workflow stops to ask permission for a command | Rules missing in `settings.local.json` | Run `agentic.py sync-permissions`, or choose "always allow" the first time |

`validate` explains what is wrong and how to fix it:
<p align="center"><img src="../assets/screens/validate.png" width="760" alt="Real output of agentic.py validate: two packages owning the same file, and a stack with no rules, listing the languages available."></p>

## Testing the flow itself

```bash
python3 -m unittest discover -s .claude/bin -p "test_*.py"
node .claude/bin/test_workflow.mjs
python3 -m unittest discover -s bench -p "test_*.py"
python3 -m unittest discover -s bench/acceptance
```

The suites cover the guardrails and the commands, and the definitions themselves: each agent's model and tools; required sections (injection defence, `claim`, report format); that the workflow only uses agents and commands that exist; that the documentation cites no missing command and has no broken link; no personal paths in the repo; SHA-pinned actions and npm without install scripts in CI; one rule file per detectable language, with the same skeleton; and a plugin that exposes no agents or hooks of its own. CI runs them on Linux and Windows. Change a prompt and break one of those rules, and a test fails. To compare two versions of the flow on the same fixtures, use the [A/B comparison](bench.md#compare-two-versions-ab).
The animation and the screenshots are generated from the repo: `python3 docs/assets/make_flow_gif.py` and `python3 docs/assets/make_screens.py` (Pillow and the IBM Plex fonts).

## Official references

- [Setup and updates](https://code.claude.com/docs/en/setup)
- [Authentication and credential precedence](https://code.claude.com/docs/en/authentication)
- [Subagents](https://code.claude.com/docs/en/sub-agents)
- [Commands and skills](https://code.claude.com/docs/en/slash-commands)
- [Hooks](https://code.claude.com/docs/en/hooks)
- [Workflows](https://code.claude.com/docs/en/workflows)
- [Plugins](https://code.claude.com/docs/en/plugins-reference)
- [Claude Code best practices](https://code.claude.com/docs/en/best-practices)

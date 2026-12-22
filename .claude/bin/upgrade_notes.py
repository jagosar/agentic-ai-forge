"""The release notes `install` prints when it upgrades a repo, by the version that introduced them (design 0080: moved out of upgrade.py,
which every release made longer). upgrade re-exports NOTES."""

NOTES = {
    "1.1.0": [
        "Agents answer with the launcher's JSON schema; the text STATUS: format is gone. Agent files you customised "
        "still work: compare them with the new versions.",
        "The commands wave-plan, open-wave and close-wave were removed: update scripts or CI that call them.",
        "Plans need '#### WP-NN' and '- AC-NNN ·' headings to give each agent only its slice (briefs); older plans "
        "still work with the whole document.",
        "install now updates the flow's own tests and CI copied from the template when they are intact, and keeps "
        "edited files with the new version in .claude/state/upgrade/.",
    ],
    "1.1.4": [
        "settings.json gets env.BASH_DEFAULT_TIMEOUT_MS and BASH_MAX_TIMEOUT_MS (30 minutes) where the project has not set "
        "them, so the agents' long test runs stay in the foreground instead of being moved to the background.",
        "A confirmed review finding or a blocking QA defect now goes through a fix cycle; before, the run stopped as if "
        "the reviewer or QA had written outside its zone.",
        "validate is stricter: ownership paths written with ./, // or backslashes, and acceptance or verify commands "
        "that would allow anything (python3 or bash alone), are errors. If validate fails, fix the plan with /architect.",
        "Closing a stage also fails on a commit, a change to git's config or hooks, or a secret, skipped test or relaxed "
        "quality configuration added through Bash. Agents never commit during a run; the commit gate is at the end.",
        "verify compares an already failing phase failure by failure: a new failure in it now blocks. A baseline saved "
        "by an earlier version keeps the old comparison until the next baseline.",
        "settings.json gets hooks on PermissionRequest, PostToolUse, PostToolUseFailure and SubagentStop: agentic.py "
        "status shows which agent of a run is waiting for your permission or answer.",
        "The gatekeeper no longer guesses an exit code that Bash did not show: a step that exited 0 (for example a "
        "baseline with failing tests in a package that does not exist yet) no longer stops the run.",
        "run-pipeline also reads an agent's report written as a ```json block after its prose, as the claude CLI "
        "sometimes returns it, instead of stopping with NO REPORT.",
        "The agents run-pipeline starts list StructuredOutput in their tools: without it, claude -p --agent returns "
        "no structured report and every fallback run stopped at wave 0 with NO REPORT.",
    ],
    "2.3.0": [
        "run-wave --fix reads the newest review and QA wherever they were saved: the run record "
        "(.claude/state/runs/workflow-result.json, which the native workflow and run-pipeline both write), "
        "run-pipeline's REVIEW-<n>.json / QA-<n>.json, or the one-off REVIEW.json / QA.json; it never reads a "
        "finding the verifier refuted. --fix --all adds medium and low implementation defects; the fix-cycle cap "
        "is the same.",
        "The run result gains verification_failures: every failed verification (its blocking phases, suspects and "
        "failing lines), so a fix cycle that verification triggered keeps its reason. /implement presents them.",
    ],
    "2.4.0": [
        "The guardrail hook now leaves a heartbeat (.claude/state/hook-seen.json), and hooks-check says whether it runs "
        "in this session. /implement runs it first, and both engines run it before any agent: a session where Claude "
        "Code does not load the repository's hooks (a cloud session with several repositories, a thread inside a "
        "Claude project, disableAllHooks) stops instead of running without guardrails. Use /implement fallback there.",
        "close-stage refuses a stage whose files changed with no hook call from an agent of the flow "
        "(GUARDRAIL HOOK SAW NO FLOW AGENT): the hook did not guard those writes. If it repeats in every stage of the "
        "native workflow, use /implement fallback and report the agent_type recorded in hook-seen.json.",
    ],
    "2.4.1": [
        "The fix-cycle prompt and implementer.md say that a caller outside every package that a change breaks is "
        "kept working from the changed package's files (a default for a new parameter, a wrapper), and that BLOCKED "
        "is only for when no compatible change exists or section 6 explicitly forbids it. A customised "
        "implementer.md keeps the old wording: merge the two sentences.",
    ],
    "2.5.0": [
        "The PreToolUse hook now runs through a small launcher, .claude/bin/hook.py, instead of agentic.py directly: "
        "install rewrites the old command in .claude/settings.json (keeping your matcher and timeout) and ships "
        "hook.py. A settings.json you maintain by hand needs the new command: "
        "python3 \"$CLAUDE_PROJECT_DIR/.claude/bin/hook.py\".",
        "Maintainer mode, for the agentic-flow repository only: a plan with \"maintainer\": true may give work "
        "packages files under .claude/ (never settings.json, settings.local.json, .claude/state/, hook.py or "
        "waiting.py). The run is judged by a frozen copy of the guard, and the gatekeeper accepts its command. "
        "Projects are not affected: the flag is refused anywhere else.",
    ],
    "2.6.0": [
        "A skill for the main session: /red-green-proof (.claude/skills/red-green-proof/SKILL.md, by RooAGI, MIT). "
        "For a bug: verify the cause, write a test that fails on the current code, fix it, then revert the fix and "
        "watch the test fail again before restoring it. Nothing in the flow's stages changes.",
    ],
    "2.6.1": [
        "test_definitions.py no longer fails in a project: its check that every skill is listed and credited in the "
        "README ran against the project's README and the project's own skills; it now runs only in the flow's repo.",
    ],
    "2.7.0": [
        "A clean-code ratchet: install creates .claude/quality-baseline.json from your code as it is (commit it), and "
        "verify gains a quality phase that fails when a function gets longer or deeper, a file grows, or long lines "
        "are added, against that baseline (limits: 60-line functions, 100 in tests, nesting 4, 800-line files, "
        "120 characters). A package that makes the code worse is sent back. Lower the baseline with "
        "`agentic.py quality --update`; to accept something worse on purpose, edit the JSON by hand. "
        "Agents cannot write it.",
        "The hook no longer blocks commands that only mention a path such as .claude/bin next to a -p flag "
        "(unittest's). Maintainer mode (2.5.0) works for runs by hand only: Claude Code protects .claude/ from agents "
        "started with claude -p, and allow rules do not lift it.",
    ],
    "2.7.1": [
        "The shipped tests no longer fail in a project: test_agentic.py's check that the flow measures its own "
        "scripts, and test_definitions.py's check of the shipped skills, hold only in the flow's repo and now run "
        "only there (the latter also broke the import of its whole file in a project with no README).",
        "The shipped CI workflow (.github/workflows/agentic-flow-ci.yml, refreshed where yours is intact) drops macOS "
        "from its matrix and gains a job that installs the flow into an empty project and runs the shipped tests "
        "there; that job runs only in the agentic-flow repository.",
    ],
    "2.8.0": [
        "agentic.py is split into modules by domain, installed beside it: core.py, manifest_check.py, repo_scan.py, "
        "verification.py, stage.py, installer.py, launch.py and guardrail.py. Every command, argument, message and "
        "exit code is the same; agentic.py keeps the command table and the names tests read. If install kept an "
        "edited agentic.py of yours, it is the old self-contained file and keeps working alone; the new modules sit "
        "beside it unused until you take the new agentic.py from .claude/state/upgrade/.",
    ],
    "2.8.1": [
        "A command run from inside one repository while CLAUDE_PROJECT_DIR still names another (a cloud session's "
        "variable follows its working directory, which moves between tool calls) is refused, with both paths in the "
        "message, instead of validating, measuring or rewriting the other repository. install and flow-history, which "
        "act on their target and the source, are exempt.",
    ],
    "2.9.0": [
        "Maintainers: `agentic.py flow-history --check` says whether .claude/flow-history.json recognises every "
        "published version and, while plugin.json carries an untagged version, the current content (exit 3 if not), "
        "and `agentic.py release-notes [VERSION]` prints a version's upgrade notes. Projects see no change in "
        "behaviour.",
        "The shipped CI workflow gains a `history` job that only runs in the agentic-flow repository; install "
        "refreshes the file where yours is intact.",
    ],
    "2.10.0": [
        "Maintainer mode is retired: the frozen guard, `pipeline-plan --keep-guard` and `guard-release` are gone, and "
        "the hook always runs the live agentic.py. A plan with \"maintainer\": true is now only a plan for the "
        "agentic-flow repository itself, executed by hand: every command that starts agents refuses it. An edited "
        "agentic-implement.js that still calls guard-release must be merged with the new one (.claude/state/upgrade/).",
        "install removes the permission for the frozen guard's command from settings.json; a leftover "
        ".claude/state/guard/ folder can be deleted.",
        "The per-release acceptance test files in .claude/bin are retired; their remaining checks live in the unit "
        "suites (new: test_install, test_guardrail, test_launcher, test_ci, test_manifest_check, test_repo_scan, "
        "test_layout). install removes intact copies from projects and keeps edited ones.",
    ],
    "2.11.0": [
        "Agent shortcuts are blocked: the hook refuses, and close-stage fails on, an exception swallowed with pass, an "
        "empty catch block, an always-true assertion, a [DEBUG- log or a Python test without an assertion added to "
        "code. Only what a change adds counts; what was already there is never blamed.",
        "validate prints complexity warnings, never errors: a package with more than 15 files or 8 criteria, a wave "
        "with more than 8 packages, a plan that is a chain of one-package waves. The thresholds are not measured.",
        "A workflow-subagent (the type the Workflow tool's subagents may carry; not verified) cannot write files "
        "before it claims its zone. Bash stays open, so a gatekeeper with that type keeps working.",
    ],
    "2.45.1": [
        "fix: a package that finds a wrong acceptance test while it fixes a defect no longer stops the run: after the "
        "fixes of that cycle the test-author repairs the test, once, and the verification decides. After the "
        "review, it is also left for you to check (#338).",
        "fix: the receipt counts the verifications that ran; it added one to the failed ones (#339).",
    ],
    "2.45.0": [
        "feat: after a run that stopped, and once the person allowed it, /implement shows a rounded feedback report "
        "and a link to a public issue already filled in. The person submits it, or not: the flow sends nothing (#245).",
        "feat: turn the offers off with AGENTIC_FEEDBACK=off, DO_NOT_TRACK=1 or \"feedback\": false in agentic.json.",
    ],
    "2.44.0": [
        "feat: every saved run, green, stopped or failed, leaves a feedback report in .claude/state/feedback, written "
        "by a script: version, system, result, a fixed code for the stop, what each mechanism did, times and tokens. "
        "Nothing of the project gets in, and nothing is sent. `agentic.py feedback` shows the last one (#245).",
        "feat: each report says how the run before ended and whether the plan changed since, a run that died without "
        "saving its result included (#245).",
        "fix: three stops that had no class have one or a code: the briefs that fail, the lint repair whose close is "
        "refused and the run stopped with `agentic.py stop`.",
    ],
    "2.43.0": [
        "feat: the common rules gain two lessons for the agents that write: a read or a check that failed is never "
        "shown as an empty result, and a reported problem names the file that must change. Both reviewers' fix names "
        "each file by its whole path, which is what splits a finding between packages.",
        "fix: the test-author sent to repair old acceptance tests is asked for BLOCKER, the status its schema admits; "
        "it was asked for BLOCKED, which the schema refuses.",
        "fix: the agents, the common rules and /implement carry no name of a project, a tool or an internal design, "
        "and each description says what the agent does and what it cannot. Eight texts that contradicted the code "
        "agree with it.",
    ],
    "2.42.0": [
        "fix: a test that already failed is no longer taken for a regression when its message holds an id or a date"
        " that changes: only a later line that names a test stands for the first one. A baseline from 2.41.0 is "
        "compared phase by phase until it is measured again (#324).",
        "fix: a finding that touches files of several packages is split by the files its fix names, and a package "
        "that cannot fix its part no longer stops the run when another package has a sibling part (#332).",
        "feat: the result and the receipt say how many groups the review had, how large, and how many agent calls "
        "it took (#334).",
        "fix: the run receipt lists every file each close of a stage saw changed, not only those of each package's "
        "last report, and says which files the record cannot list (#329).",
        "fix: validate no longer tells a plan to renumber its criteria because its own run's acceptance tests carry"
        " them; once committed, they count again (#330).",
        "feat: validate warns when agents and the stop gate spent ten minutes or more of the last run on the whole "
        "acceptance command and the manifest has no acceptance.files_command (#328).",
        "feat: an agent that asks for a command already running on the same tree waits for that run and takes its "
        "result; a verification and the stop gate never wait (#328).",
        "feat: timings.passed_before counts the verify and baseline commands an earlier run had already passed on "
        "the same tree, and whether they passed again. Nothing is reused across runs (#250).",
    ],
    "2.41.0": [
        "feat: opt-in `scoped_until_final` (needs scoped_tests): each fix is verified in scope only, QA leaves the "
        "whole suite alone and one full verification runs over the final tree before the run can end OK. Set "
        "acceptance.files_command too, or each fix still runs the whole acceptance command (#326).",
        "fix: a run that stops says in docs.skipped why the docs did not run (#325).",
        "feat: new test files that no report of verify.tests or of the acceptance command mentions become a pending"
        " item that does not block; it needs both reports, with one case per test (#312).",
        "feat: validate warns when CI runs a secret scanner and verify has no security phase (#314), and when a "
        "criterion names a selector rendered by a file that no package owns in time (#305).",
        "feat: `agentic.py update` marks each failing line as already there or new with this version (#300).",
        "fix: a failure of several lines shows the first one with a failure marker, not just the first; a baseline "
        "from an earlier version is compared phase by phase until it is measured again (#324).",
    ],
    "2.40.0": [
        "feat: the flow's versions follow a written SemVer criterion, measured by what upgrading asks of a project, "
        "and each release note starts with fix:, feat: or breaking: (#322).",
        "feat: maintainers: `agentic.py version-check`, run by CI, fails when the version is not exactly the next one "
        "for its notes' strongest prefix. Projects see no change (#322).",
    ],
    "2.39.0": [
        "Lint and security findings in the acceptance files and in QA's tests are repaired beside a package's fix cycle, "
        "not only when no package is a suspect (#315).",
        "A review of more than 4 packages or 1500 diff lines is split into groups of packages on both axes; "
        "max_agent_calls counts the extra calls, so a tight budget on a large plan may need raising (#317).",
        "docs.skipped says why the docs stage did not run (#316).",
        "The Spec reviewer records a verdict per external read in review.failure_paths; none on a diff that adds such "
        "reads is a non-blocking pending item (#318).",
    ],
    "2.38.0": [
        "A failing test in a runner report that no package owns is attributed by the paths named anywhere in its "
        "failure text, not only its message's first line (#310).",
        "Each implementer concern needs a verdict from the Spec reviewer: confirmed, or dismissed with evidence "
        "(concern_verdicts); a concern left unsettled becomes a needs-validation item for a person (#311).",
        "/implement presents review.diffs_read per axis and the review unread item (#307).",
    ],
    "2.37.0": [
        "The Spec reviewer checks the failure paths of external reads: a failed, timed-out or silent read must not "
        "look like a real empty result (#302).",
        "A lint finding in an acceptance file goes back to the test-author at verification, and a failing lint or "
        "security phase no longer skips the tests and acceptance phases (#277).",
        "The test-auditor flags a test stronger than its criterion; the stop gate tells implementers to report it as "
        "an acceptance-test defect, never to bend the code (#304).",
        "docs-check reruns the acceptance tests that name a changed docs file, and the doc-updater fixes their "
        "failures once (#303).",
        "The common rules: a test double replaces every dependency that reaches the network or runs a process (#301).",
        "A gatekeeper that refuses its command (exit 2, no JSON) is asked once more, and gatekeeper.md explains the "
        "user's request the harness relays (#306).",
    ],
    "2.36.0": [
        "The run history keeps each stop's detail, and each run's whole result is kept under "
        ".claude/state/runs/results/ (#296).",
        "validate warns about a package validation command over the whole module, such as go vet ./... (#292).",
        "/architect runs `agentic.py plan-round` before each plan review: from round 2 the reviewer checks the last "
        "round's edits first (#293).",
        "sessions-check counts only sessions that write in the folder: a read-only session no longer blocks (#294).",
    ],
    "2.35.0": [
        "The test-auditor checks that each branch of a test double is exercised with the real call's shape (arity "
        "and argument order of the production call site or the contract) (#289).",
        "After a design amendment, relaunch with start_wave and amended_acs (run-pipeline --amended AC-NNN): wave 0 "
        "rewrites only those criteria's acceptance tests, red and audited, before the waves resume (#291).",
    ],
    "2.34.0": [
        "A review axis that leaves a package diff unread reads it once more; still unread, it is a high pending item, "
        "so the run never ends OK with an unread diff. A reviewer's git diff/show output is never cut (#249).",
        "With verify.lint, the wave-0 close lints the acceptance files and sends their findings to the test-author's "
        "revision (`agentic.py at-lint`) (#277).",
        "After the docs stage, docs-check runs lint and quality on the doc-updater's files; the doc-updater fixes "
        "them once, else they are a high pending item (#290).",
    ],
    "2.33.0": [
        "validate warns when a test runs an untracked repo toolchain (such as tools/go/bin/go) by its fixed path, "
        "and the test-author and the common rules resolve tools from PATH or an environment variable (#278).",
    ],
    "2.32.1": [
        "/architect applies only the non-critical improvements the plan reviewer recommends and that are quick to "
        "apply; the rest go to section 11 (the old wording, \"the clear, cheap ones\", read as the cheapest option).",
    ],
    "2.32.0": [
        "An auditor finding still open after the test-author's revision goes to pending as needs validation and the "
        "run goes on, instead of stopping at wave 0 (#283).",
        "New `agentic.py update [DIR]`: install, then `validate --finished` and `quality`, no commit; use it instead "
        "of a private update script (#285).",
        "validate: a package citing a missing `### 6.N` section is an error for plans from 2.32.0 (#280); wave-reach "
        "findings print the reach line to paste (#281); a criterion naming a file no zone owns warns (#284).",
        "The hook refuses verify.build to the peers of acceptance.build.by and to earlier waves (#207), and a write "
        "into a sibling worktree says to start the session there (#202).",
    ],
    "2.31.0": [
        "Lint and security findings go by file path only: one in an acceptance file no longer blames the package whose "
        "criterion number the file's name carries (#277).",
        "`validate --finished` checks a plan whose cycle already ran: its references to the tree only warn. The "
        "installer uses it; an update script that validates the plan it leaves should pass it too (#276).",
    ],
    "2.30.0": [
        "validate warns when the repo configures a linter and verify has no lint phase, quoting the CI's command "
        "(#264), and when a package owning one new test file mirrors a file over the line limit (#266).",
        "Workflow runs' per-agent usage goes to usage.jsonl (save-result --run, or `agentic.py usage --run` for a "
        "stopped run) and stats sums it per run (#268). QA's gaps carry evidence; the rest show as unverified (#269).",
    ],
    "2.29.2": [
        "save-result --from <task output> finds the run's result in the Workflow task's output file and reads it as "
        "UTF-8, so the launcher never prints the raw output, which broke a Windows console (#267).",
    ],
    "2.29.1": [
        "A relaunch's open-stage --only no longer narrows the next run: pipeline-plan plans every package of every "
        "wave and clears the marker, and a wave's close fails when a package of the open stage has no state (#272).",
    ],
    "2.29.0": [
        "verify's acceptance phase runs in a gatekeeper call of its own (`verify --no-acceptance`, then "
        "`verify --acceptance-only`), so it gets the whole Bash budget; validate warns when the other phases crowd one "
        "call, and a phase cut by the shared budget says so (#261).",
        "The pins scan skips tests that are not in HEAD, such as a relaunched cycle's own acceptance tests (#263).",
        "The acceptance repair runs once per wave, not once per run, on the tests the blockers name (#262).",
        "validate refuses a criterion that reads a later wave's file unless the manifest's reach declares how its test "
        "tolerates it; a plan written before 2.29.0 keeps the warning (#265).",
    ],
    "2.28.1": [
        "A plan records the flow_version /architect wrote it with (`agentic.py stack` prints it); a validate rule "
        "newer than the plan only warns, so a plan approved before 2.28.0 is not refused by pins (#259).",
    ],
    "2.28.0": [
        "Reliability release (lot #257): run history and `agentic.py stats` (#255, #256); the pins scan with "
        "pins.literals and pins.untouched (#242); acceptance.build.by (#252); shared compilation unit warnings (#240); "
        "retry without pattern (#241); only_wps (#239); per-package review diffs (#249); gate_guard follows any cd.",
    ],
    "2.27.5": [
        "A type error inside a failing test names its package (#246, design 0070): when a phase reads a report, each "
        "failing test is followed by the file positions in its whole failure text (path:line:col, path(line,col)), "
        "and the console's, so attribution finds the owner. validate warns when packages own .ts, .tsx or .svelte "
        "files and verify has no types phase.",
    ],
    "2.27.4": [
        "A garbled gatekeeper reply is recovered (#247, design 0069): each multi-command seq carries --tag N and saves "
        "its answer with the run id; when the copy has no readable JSON, the workflow reads it back with seq-result "
        "--tag N, and a stop names the cause. The hook refuses an agent's second identical state-changing command.",
        "Every gate runs from the project root (#184): /implement passes root in the workflow's args and the gate "
        "sends cd \"<root>\" && python3 .claude/bin/agentic.py; the hook refuses a relative agentic.py from elsewhere.",
        "No failure is replayed from the cache (#248), except to the --expect red close of an acceptance stage.",
    ],
    "2.27.3": [
        "The stop gate stops rerunning the whole suite (#237, design 0068): the run's acceptance files are kept with a "
        "run id that pipeline-plan writes, so a plan revised during the run keeps them, and a package that changed no "
        "file since its stage opened is let through without a run; the next verification runs the suite.",
        "A toolchain the repository carries is named in section 3 by its path, and verify and allow_bash call it by "
        "that path (#118): /architect says so, since every brief carries section 3.",
    ],
    "2.27.2": [
        "The flow's own suite checks the release generics once (#224, design 0067): test_releases.py checks the "
        "notes' order, that the docs pin no version and that no test pins a stale one; the per-release tests keep "
        "only their own checks, and only test_definitions runs quality on the repository.",
    ],
    "2.27.1": [
        "Agents are told where to claim from (#231, design 0066): the claim is read from an absolute path to "
        "agentic.py, a Windows one included, and an agent whose shell is outside the repository is told its directory "
        "and the root to cd to. The hook refuses an agentic.py command a subagent runs with run_in_background, "
        "since no subagent can stop a background task.",
        "validate warns before a run when the last run's log shows a command that took 80 % or more of the limit it "
        "was cut at, command_timeout_s or the Bash budget, or the gate's 840 s (#228).",
    ],
    "2.27.0": [
        "Acceptance refuses a stale build output (#230, design 0065). A manifest may add `acceptance.build`, "
        "`{\"outputs\": [...], \"sources\": [...]}`: when the newest source is newer than the newest output, or "
        "there is no output, `agentic.py acceptance` prints `STALE BUILD` and does not run, and the stop gate refuses "
        "the report with that line and a text that says to run the build. The flow never builds.",
        "A stopped agent's claim (#229): the claim refusal names both ways to free it, reopening the stage "
        "(`open-stage`) or `release` from the main thread, and /implement says a repair launched by hand opens the "
        "stage first.",
    ],
    "2.26.1": [
        "An old acceptance test no package owns goes to the test-author (#226, design 0064). When verification fails "
        "on acceptance tests no package of the run owns (`at_suspects`), both engines send the test-author one repair "
        "per run: it changes a test only where the plan changed the behaviour it reads, naming the section, or answers "
        "BLOCKED and the run stops as before. Each repair is recorded in `at_test_repairs`.",
        "The close of the test-file repair (`close-stage acceptance --expect green --fix`) runs only this run's "
        "acceptance files when the manifest has `files_command`, not the whole suite (#227).",
    ],
    "2.26.0": [
        "Fix cycles verify only what they touched (#167, design 0063). With the manifest's `scoped_tests` (the tests "
        "command with {files}), the verify after a fix cycle that follows a failed verification runs `agentic.py "
        "verify --scope` on the fixed packages' tests, the tests the failures name and this run's acceptance files; "
        "when it passes, a full verify runs before the review. Without `scoped_tests` nothing changes.",
    ],
    "2.25.0": [
        "Verification costs less and stops less (design 0062). `verify` stops after the first phase that blocks: the "
        "rest are skipped with `cut_after` (#167); a pre-existing failure does not cut, `quality` always runs and the "
        "baseline is never cut. A failing test of QA's zone goes back to QA once per run instead of stopping with "
        "'no work package owns the failure' (#220). Pending reflex findings on a quality limit are re-checked with "
        "`agentic.py mechanical` before the result and closed when they hold (#221). Usage records and the receipt "
        "count `cache_write` apart (#155).",
    ],
    "2.24.23": [
        "The verifier can run on another model (issue 192): `verifier_escalation: true` in .claude/agentic.json "
        "runs it on the escalation model (Opus), off by default and independent of `escalation`. The run's result "
        "and the receipt record `verifier_model`, so runs with and without it can be compared.",
    ],
    "2.24.22": [
        "`validate` warns when a criterion names a file of a package in a later wave than every package that "
        "answers for it (issue 204). The doc-updater also runs when the only blocking items left are reflex "
        "findings, such as width, with no QA BLOCKER; the run stays REVIEW (issue 206).",
    ],
    "2.24.21": [
        "Every stopped run carries `relaunch` (issue 213): a Workflow resume replays the answer that stopped it, "
        "whatever the cause, so the run is relaunched, never resumed. A scratch file beside .agentic-tmp/ "
        "(`.agentic-tmp*`) is ignored and the briefs name `.agentic-tmp/<file>`. The git state a stage protects "
        "leaves other branches' config keys, other local branches and remote refs out (issue 214).",
    ],
    "2.24.20": [
        "A green verify is no longer lost to the gatekeeper's output limit (issue 212): `callers` prints at most "
        "6000 characters and writes its whole list to .claude/state/runs/callers.json, which the reviewer is told "
        "to read when the list is cut; every `seq` call writes .claude/state/runs/seq.json and prints at most 24000 "
        "characters, keeping each step's last JSON line whole.",
    ],
    "2.24.19": [
        "QA follows the project's verification guides (issue 190): the manifest's `qa.guides` lists Markdown files "
        "with numbered manual checks, `validate` checks they exist, QA's full pass is told to follow them and "
        "reports each step in `guide_steps`; a step not run, without evidence or failed without a defect becomes "
        "a `needs validation` item for a person, never blocking.",
    ],
    "2.24.18": [
        "A long verify answer no longer stops the run (issue 203): `verify` and `baseline` write their whole JSON "
        "under .claude/state/runs/ and print one that fits 12000 characters, marked `trimmed` when it was cut, "
        "without shortening the failing lines QA's triage reads. `save-result` accepts an absolute path to "
        ".agentic-result.json and saves the run's result out of the Workflow tool's wrapper (issue 205).",
    ],
    "2.24.17": [
        "An optional `verify.security` phase (issue 193): a static analyser or dependency audit inside the gate, "
        "with a baseline, regressions routed to the package that owns the file a finding names, and findings read "
        "as lines naming a file (position ignored) or an advisory id. Each rules file names its tool, and "
        "/architect proposes it.",
    ],
    "2.24.16": [
        "Shortcut markers and a debt ledger (issue 67): a shortcut taken on purpose is marked in a comment as "
        "`shortcut: <limit>, <when to upgrade>`; `agentic.py debt` lists them and exits 3 for a malformed one, the "
        "close of a stage refuses a new malformed marker, and the implementer is told to mark its known limits.",
    ],
    "2.24.15": [
        "The architect reproduces first, scans for conflicts and designs contested contracts twice (issues 62, 61 "
        "and 63): a fix plan carries a `Reproduction:` line and 3-5 falsifiable hypotheses; packages sharing a wave "
        "come with a `Conflict scan` annex; a large plan says which contract was designed twice. `validate` warns "
        "when one is missing.",
    ],
    "2.24.14": [
        "A run receipt and a retro command (issues 187 and 65): `agentic.py receipt` summarises a finished run from "
        "its record alone, with no model (goal, result, changed, verified, not verified, risks, approval needed and "
        "metrics such as tokens per accepted package), and `/implement` shows it first. `/retro` gives the receipt "
        "to four analysts and writes a report under docs/retro/ whose findings cite path:line and propose "
        "deterministic checks for mechanical mistakes.",
    ],
    "2.24.13": [
        "Flaky browser tests (issue 168): an optional manifest `retry` (`pattern` over failing test names, "
        "`command` with `{tests}`) reruns a failed verify phase's tests once when its report was read and every "
        "name matches; a pass marks the phase `flaky` in the verify result instead of failing the run. `validate` "
        "checks the field, and the test-author rehearses browser tests against the code in wave 0.",
    ],
    "2.24.12": [
        "A run never ends `OK` while QA leaves a test red (issue 163): each test in QA's `red_tests` becomes a "
        "blocking `red test` pending item with its defect, package and severity, so the run ends `REVIEW`. A "
        "`finish` defect still starts no fix cycle: the person fixes it or decides to keep the test red.",
    ],
    "2.24.11": [
        "A package in a fix cycle can report a flaky test (issue 185): BLOCKED with `blocker.in: \"flaky\"`, the "
        "tests in `missing` and the evidence in `options` (the test passes alone at least 3 times). The fix stage "
        "closes as done, the run records `flaky_claims` and a blocking `flaky test` pending item for a person, and "
        "the package gets no further fix attempt. Without evidence, or outside a fix, it stays a blocker.",
    ],
    "2.24.10": [
        "Untracked build outputs no longer stop a wave (issue 183): native binaries and libraries (`*.exe`, `*.dll`, "
        "`*.so`, `*.dylib`, `*.o`, `*.obj`, `*.a`, `*.lib`) and an executable binary with no extension are not "
        "changes; the brief says to build into `.agentic-tmp/` and the architect names build outputs in `ignore`. "
        "`/implement` moves to the project root first, and a gatekeeper that cannot find agentic.py stops prepare "
        "with that cause instead of a lost answer (issue 184). `validate` turns a mirror or section 4b range that no "
        "longer fits a file with uncommitted changes, a relaunched run's own edits, into a warning (issue 166).",
    ],
    "2.24.9": [
        "The hook refuses, to every agent with a zone, a Bash command that runs code written inline (`python -c`, a "
        "program or a shell read from stdin, `node -e`, `deno eval`, `ruby -e`, `perl -e`, `php -r`, "
        "`pwsh -Command`, also inside `bash -c`) or edits a file in place (`sed -i`, `perl -i`), and points it to "
        "Write or Edit (issue 180). A line that is exactly one of the manifest's commands still runs. `words` and "
        "`runs_code` moved from manifest_check into the new inline_code.py, so the hook keeps its import budget.",
    ],
    "2.24.8": [
        "The test-author fixes the confirmed review findings on its own acceptance files (issue 176): once per run, "
        "right after the review, the acceptance stage reopens, the suite must close green, a clean-context re-review "
        "checks each finding against the test-author's diff, and QA's stage reopens. A finding not addressed stays a "
        "`no WP` pending item. The result records `test_file_repairs`. The acceptance repair moved, unchanged, into "
        "pipeline_repair.py.",
    ],
    "2.24.7": [
        "A baseline phase that fails for the environment (exit 124, EBUSY, EACCES, EPERM, a file in use) runs once "
        "more and, failing that way again, stops the run before the waves instead of hiding regressions as a "
        "pre-existing failure (issue 177). Every scanner skips `.agentic-tmp/`, and install adds it to .gitignore "
        "(issue 178). A stop on a lost or timed-out gatekeeper answer says to relaunch the run rather than resume it, "
        "since the workflow cache would replay the answer (issue 179). The result's timings list gaps of 30 minutes "
        "or more between flow steps, with their times (issue 150).",
    ],
    "2.24.6": [
        "Verification never replays a failure (issue 174): `verify` and `baseline` run again a command whose cached "
        "result is not 0, while the wave-0 red check, the stop gate and the agents' runs keep reusing results. "
        "Packages no longer run the whole suite during their wave (issue 175): the hook refuses a package's or the "
        "test-author's whole `verify.tests` command, and the brief's Commands you may run block lists the allow "
        "rules, the build, type and lint commands and `agentic.py acceptance`, not the test suite.",
    ],
    "2.24.5": [
        "A gatekeeper Bash call that timed out (exit 124) is no longer retried, since the command may have run: the "
        "run records it in `gate_timeouts` and its stop says where (issue 150). `agentic.py status` lists under Quiet "
        "agents the agents of a run with no tool call for 15 minutes, with their last command, and the guide says how "
        "to keep the computer awake. A resumed run frees the stopped agents' claims: /implement runs `agentic.py "
        "release` after the person confirms no run is live, and `run-pipeline --resume` does it by itself (issue 161). "
        "Each package's brief ends with the commands it may run, so an implementer in auto mode does not invent a form "
        "the classifier refuses (issue 118).",
    ],
    "2.24.4": [
        "A slow suite times out by name (issue 165): `command_timeout_s` in .claude/agentic.json (900 s by default) "
        "limits each verify, baseline, acceptance and suite command, verify and baseline share one Bash call's time "
        "(BASH_MAX_TIMEOUT_MS minus 60 s), the gatekeeper is told that limit, and a phase cut by time stops the run "
        "with `verification timed out` and the setting to raise. Mirror ranges and section 4b's read rows are checked "
        "only by validate, so a cycle that edits a mirrored file no longer breaks its stages (issue 166). validate "
        "warns when a criterion number of the plan already appears in the tests, and names the first free one (issue "
        "169).",
    ],
    "2.24.3": [
        "A shell write outside an agent's zone is refused when it happens (issue 154): the hook reads where a Bash "
        "command writes (redirections, heredocs, tee, cp/mv, touch, Set-Content, Out-File, New-Item and the like) and "
        "refuses a file inside the repository outside the zone. Scratch output (a test report, a log) goes under "
        "`.agentic-tmp/`, which every stage ignores. When QA reports owned defects and also left files outside its "
        "zone, they become an `outside zone` pending item and the fix cycle runs anyway.",
    ],
    "2.24.2": [
        "A resumed run's agent can claim again (issue 161): `python3 .claude/bin/agentic.py release [ID]`, run by a "
        "person from the main thread or a terminal, frees the claim of an agent that was stopped (every claim "
        "without an id); the claim refusal names it and the hook refuses it from any agent. The common test rules, "
        "QA and the test-author now say a process a test starts is stopped in its cleanup, and a command that may "
        "leave one is not piped without a timeout (issue 162).",
    ],
    "2.24.1": [
        "Fixes from the xmm-test-tool nightly. A verification failure gives each suspect package only its own "
        "failing lines (`suspects[wp].lines`), with a note naming the others, so a fix no longer edits another "
        "package's file (issue 157); the stop gate also refuses a finished package whose files are over the quality "
        "limits. Advisory, refuted and waived review findings carry the `wp` that owns their file, or null (issue "
        "159). The doc-updater's claimed paths are compared after normalising Windows paths (issue 158).",
    ],
    "2.24.0": [
        "Long command outputs stay out of the agents' context. A new PostToolUse hook (`outputs.py`, matcher Bash, "
        "added to .claude/settings.json by install) cuts a flow agent's Bash output over 80 lines or 8000 "
        "characters to its failing lines and its end, and saves the whole of it under `.claude/state/outputs/`. "
        "A long failure is only counted. The run's `timings.outputs` gives the cuts per agent; the common rules ask "
        "for quiet flags.",
    ],
    "2.23.0": [
        "A run stops repeating the whole suite. A manifest may add `acceptance.files_command`, the acceptance command "
        "with `{files}` as an argument of its own: the close of wave 0, the stop gate and `agentic.py acceptance` then "
        "run only the acceptance files the run wrote, and verification still runs the whole command. Without the "
        "field nothing is scoped. A manifest command is not run twice on unchanged code within a run "
        "(`AGENTIC_NO_CACHE=1` turns that off).",
        "Agents run `agentic.py acceptance` (implementers, the test-author) and `agentic.py suite` (QA); the hook "
        "refuses the whole acceptance command typed by hand and names the one to use. The run's result gains "
        "`timings`: seconds per step and command, reused runs and `repeats`.",
        "A verify or acceptance command that ends while a process it started keeps its output open returns its own "
        "exit code after five seconds instead of the timeout.",
    ],
    "2.22.4": [
        "A QA test left red on purpose no longer stops the run after a fix (issue 148). QA names those tests in its "
        "report's `red_tests`; when every blocking phase of a later verification fails only on them, the run goes "
        "on and records them in `qa_known_failures`. A failing line that names an open QA defect goes to its "
        "package; anything else stops, naming QA's open defects. `agentic.py pinned` also reads QA's zone, and each "
        "pin says its `zone`.",
    ],
    "2.22.3": [
        "A finding goes to the package that owns its file (issue 149). The reviewer's `file` is read path by path, "
        "split on commas and semicolons; a finding whose `wp` owns none of those paths moves to the owner of the "
        "first one, keeping its line and the reviewer's choice in `wp_from`, so a pinned line now marks the right "
        "package; every other owner of a path gets a part, and `scope` is always a list of single paths.",
    ],
    "2.22.2": [
        "Native /implement works in a git worktree. Claude Code keeps CLAUDE_PROJECT_DIR at the checkout the session "
        "started in, so the hook ran that checkout's guard, wrote its heartbeat there and refused every write in a "
        "worktree under .claude/worktrees/. hook.py now follows the session's main thread into a linked worktree of "
        "the same repository (from the hook's cwd), judges it with that worktree's guard, and pins the session's "
        "agents to it; agentic.py takes its own worktree as the root. Update the flow in the checkout you start "
        "sessions from: its hook.py is the one that runs.",
    ],
    "2.22.1": [
        "A Standards finding that an acceptance test pins no longer burns the fix cycles (issue 145). After each "
        "review, `agentic.py pinned` checks every confirmed reflex finding that has a line: when an acceptance test "
        "that reads the finding's file as text holds a literal found on that line, the finding leaves the fix queue "
        "and becomes a pending item of type `acceptance conflict`, which names the test and ends the run in REVIEW. "
        "The step fails open: if it cannot answer, nothing is pinned.",
        "The test-author is told not to assert on source text the behaviour can show, and never to pin a form "
        "section 7 forbids; the test-auditor reports such a test as high.",
    ],
    "2.22.0": [
        "The implementer and the test-author read the language rules and the quality limits, whole, at the end of "
        "their brief: `agentic.py briefs` writes them from disk. In the workflow their prompts no longer carry the "
        "rules, which reached them only as paths whenever the gatekeeper's copy of the plan was not exact.",
        "An implementer whose package is done but whose acceptance tests themselves fail reports BLOCKED with "
        "`blocker.in: \"acceptance\"`. The flow then has the test-author repair the tests and relaunches only the "
        "blocked packages, once per run and within the budget; the result records it in `acceptance_repairs`.",
    ],
    "2.21.2": [
        "A fix's diff is named by the attempt number in the run: the engines close a fix wave with `ID=state@N`, "
        "so an agent never reads a diff an earlier run left, and an attempt whose diff cannot be computed leaves a "
        "placeholder (issue 140).",
        "A confirmed finding whose evidence names files of other packages is split into one finding per owning "
        "package, each with its `scope`, so each part goes to the package that can fix it (issue 141).",
        "A QA `BLOCKER` with `blocker_kind: environment` becomes pending items of kind `qa not run`, one per command "
        "in `not_run`, with the run's `detail` saying so; the next QA pass is a full one, never kept (issue 142).",
        "`validate` rejects a PowerShell prefix rule that runs inline code; `sync-permissions` allows a `-Command` "
        "verify command only exactly and removes its old prefix rule. Use a runner script with `-File` (issue 118).",
    ],
    "2.21.1": [
        "Without a test report, a Pester `Describing` or `Context` header is read only when a failing test follows it "
        "in its block (a summary line keeps none): a header of passing tests no longer sends its criterion's package "
        "to a fix cycle or makes the stop gate refuse it.",
        "`verify` lists `failing_lines` on every phase that blocks, the acceptance phase included, and a fix receives "
        "a regression's new failures, else those lines, else the end of the output, as its evidence (both engines).",
        "`close-stage` reports the zone stop gate's denials (`GATE: AT=1`) and the run's `gate_denials` keeps them "
        "beside the packages', so a saved result shows whether the test-author or QA was held to the limits.",
    ],
    "2.21.0": [
        "The stop gate also holds the test-author and QA to the quality limits: when either submits a finished "
        "report while a file of its own zone is over a limit (line length, file or function size), the hook refuses "
        "the report with the lines at fault and the agent fixes them in the same call. At most two denials, as for "
        "a package; after them the report goes through and verification names the zone, as before.",
    ],
    "2.20.2": [
        "`agentic.py status` no longer leaves an empty .claude/state/ledger.json behind, and install no longer "
        "refuses a project that has one (\"the run state cannot be read\"): an empty ledger means nothing has run.",
    ],
    "2.20.1": [
        "The agents that write code are told the quality limits the verification enforces (line length, file and "
        "function size, from .claude/quality-baseline.json): one sentence at the end of the rules in the prompts of "
        "the implementer, the test-author, the standards reviewer and QA. Before, the test-author could not know them.",
        "A quality failure is attributed by the file it names: a criterion's number in the name of an acceptance test "
        "no longer sends an implementation package to fix a file it cannot edit. verify lists violations in the "
        "acceptance tests or in QA's tests in zone_suspects, and /implement says whose files they are.",
    ],
    "2.20.0": [
        "The native workflow records its token usage: /implement runs `save-result --run <runId>`, which reads "
        "Claude Code's own record of the run and its agents' transcripts and adds tokens, turns and model per agent "
        "to the saved result (usage.by_agent; no dollars). If those files are not there, the result is saved without "
        "it and the command says why.",
        "Inside a Claude Code session the plan no longer prints the common rules: Claude Code already gives "
        ".claude/rules/agentic/common.md to every agent as project instructions, and the prompt names it in one "
        "line. The language rules are still printed, and the fallback mode prints them all.",
    ],
    "2.19.0": [
        "After a fix cycle QA no longer repeats its whole pass: it re-checks the packages fixed, against their diffs "
        "and the defects of its last report (in the fallback engine it continues its session). When the fix only "
        "closed findings of the standards reviewer, QA is not launched again and its report stands. The result's "
        "qa_passes says how each pass ran: full, scoped or kept.",
        "The printed rules reach only the agents that use them: the test-auditor, the doc-updater and the Spec "
        "reviewer no longer receive them. The doc-updater leaves the link check to docs-check.",
    ],
    "2.18.1": [
        "The hook's git rules: a backslash line continuation no longer hides --no-verify or commit -n, "
        "--config-env=core.hooksPath is refused, `git log --grep commit -n 5` and `git commit -uno` are no longer "
        "mistaken for a hook bypass, and a long command is judged in one pass instead of seconds.",
        "The fallback engine's cost report no longer counts a fix attempt twice: a resumed session reported its "
        "whole cost again. run-pipeline without --resume forgets the waves of the run before, so a later --resume "
        "cannot skip one.",
        "No more tracebacks: validate on a manifest field of the wrong type, verify on a command that cannot "
        "start, docs-check on a linked file that is not UTF-8, save-result on a result that is not an object (its "
        "file is kept). A verify command that ignores the timeout's request to end is killed.",
        "On Windows, AGENTIC_CLAUDE and the manifest's commands keep their backslashes (C:\\Tools\\claude.exe, "
        ".\\gradlew.bat).",
    ],
    "2.18.0": [
        "The guardrail hook loads only the guard: it no longer imports the launcher, the installer or the network "
        "modules on every tool call (100 to 58 ms per call where it was measured), and a test pins that import "
        "budget.",
        "The flow's own tests keep it lean: the standard library only, no debt marker without an issue, and "
        ".claude/flow-budget.json, a budget of code lines and prompt bytes in the flow's repository that a release "
        "must raise, with a why, to grow, or lower when it shrinks. Projects are not affected.",
    ],
    "2.17.0": [
        "Briefs keep annexes: any `## ` heading without a number (## Annex A, ## Anexo) is an annex that reaches "
        "every agent's brief; before, an annex after section 8, 10 or 11 never reached an agent.",
        "validate accepts section 4b references to dotfiles (.gitignore:1-8) and to existing files without an "
        "extension (Makefile:1), and an escaped \\| no longer splits a table cell.",
        "install deletes the kept copy in .claude/state/upgrade/ of any file it no longer keeps; doctor reports old "
        "obsolete copies as upgrade-stale, which doctor --fix deletes, and upgrade-pending counts only live ones.",
        "The fallback checks it can reach the API before the first agent when auth status reports the first-party "
        "API: a DNS, connect or timeout failure, or a proxy asking for credentials, stops with the proxy variable "
        "names that are set (never their values).",
        "/implement runs agentic.py sessions-check: when another Claude Code session used the folder in the last 10 "
        "minutes it stops, asks whether that session is closed, and goes on with --ignore or recommends a git "
        "worktree. The hook now records main-thread session ids in its heartbeat.",
    ],
    "2.16.1": [
        "install adds .claude/settings.local.json to .gitignore: it holds one machine's permissions and, after "
        "doctor --fix, its Git Bash path, so it is never committed by accident.",
        "In a project installed from a clone (no .claude-plugin/plugin.json), the flow reads its version from the "
        "install record: doctor no longer reports \"the installed flow is dev\".",
    ],
    "2.16.0": [
        "When hooks-check fails inside a session, its JSON carries a diagnosis and it prints one hint per line: on "
        "Windows whether Claude Code can find Git Bash, the settings files that declare the hook (and any "
        "disableAllHooks), the hook command, the roots, the heartbeat under the main checkout of a git worktree, and "
        "what python3 resolves to. A passing or static check is unchanged.",
        "On Windows with Git installed outside Program Files, Claude Code may not find Git Bash and runs hooks in "
        "PowerShell, where the hook command breaks. agentic.py doctor reports it, and doctor --fix writes "
        "CLAUDE_CODE_GIT_BASH_PATH to .claude/settings.local.json (per machine, never committed); restart Claude Code.",
        "The fallback runs `<cli> auth status --json` once, before any agent or state: a CLI that is missing or "
        "reports no login stops with exit 1, listing the inherited CLAUDE_*/ANTHROPIC_* names (no values); an "
        "unreadable status warns and goes on. The agents' environment drops CLAUDE_CODE_SIMPLE, which stops the "
        "saved login from being read; nothing else is removed. AGENTIC_CLAUDE names the CLI to use.",
    ],
    "2.15.0": [
        "reports in the manifest (optional) names the JUnit or NUnit 2/3 XML report a verify phase or the "
        "acceptance command writes, e.g. {\"tests\": \"test-results.xml\"}. Verification, the baseline and the "
        "stop gate then read the failing tests by name: a failure is blamed only on the package that owns it. The "
        "flow deletes a declared report before its command runs, and close-stage never counts it as a change.",
        "Without a report, attribution and the gate skip the console lines of passing tests (PASSED, [+], "
        "\u2713, --- PASS). A runner's summary counts no longer read as new failures; Pester's [-] marks a failure.",
        "Prepare and a lone open-stage are retried once when the reply is lost or the interpreter crashed before "
        "agentic.py answered (an exit other than 0, 1 and 3, with no JSON); the run lists them in "
        "environment_retries. Nothing else is retried. A lost or empty pipeline-plan reply no longer reads as an "
        "invalid manifest.",
        "A check the implementer could not run (passed false, detail \"not run: ...\") becomes a needs-validation "
        "pending item of kind \"tests not run\", never a blocker.",
        "PowerShell: a rules pack (.claude/rules-library/powershell.md, Pester 3.4 traps) and stack detection for "
        ".ps1, .psm1 and .psd1. The test-author tests its helpers and doubles, the test-auditor flags one no test "
        "runs, the plan-reviewer and /architect look for tests that pin what a plan changes. /implement warns that "
        "nobody may commit in the folder while the workflow runs.",
    ],
    "2.14.0": [
        "The last allowed fix attempt of a package (attempt 2 or later) runs on Opus, the spec's escalation_model, "
        "in both engines; escalation: false in .claude/agentic.json turns it off. The prompt does not change.",
        "The fallback engine's other fix attempts continue the implementer's own session (claude -p --resume); a "
        "resumed call that gives no report is retried once, fresh. The native workflow cannot resume and starts fresh.",
        "Every finding gets a fingerprint, stable across reviews. After a fix, each axis runs a re-review of its open "
        "findings only, against the fix's diffs: ADDRESSED or NOT_ADDRESSED per fingerprint (a missing verdict is "
        "NOT_ADDRESSED), no verifier. Anything new goes to pending as a new finding and never starts a fix cycle.",
        "max_agent_calls in .claude/agentic.json (default none) caps the model agent calls of a run: it is checked "
        "before the run and before each fix cycle, with the review and QA after it reserved; the run records "
        "agent_calls. The reviewers and the implementer gain a few lines (re-review, resumed attempts).",
    ],
    "2.13.0": [
        "The review has two axes, in parallel and never reranked: reviewer.md is now the Spec axis (contracts, "
        "correctness, security, callers) and a new standards-reviewer.md the Standards axis (section 7 and the rules). "
        "install adds the new agent; if you edited reviewer.md, merge the new one from .claude/state/upgrade/.",
        "Every judge's finding carries a tier: floor never ships, reflex (a broken written rule) blocks unless the "
        "plan's waivers cover it, finish never blocks. A finding without a tier keeps the meaning its severity had.",
        "waivers in the manifest accept a reflex finding: {rule, scope, reason}, with the narrowest scope inside one "
        "package's files and a reason naming who decided. validate checks them.",
        "Section 4b of a plan gains a Source column: read rows cite file:line and validate and pipeline-plan check "
        "them; inferred rows are challenged first by the plan-reviewer. A plan without the column gets a warning.",
        "The rules are printed into the agents' prompts instead of their paths; if the text arrives damaged the run "
        "falls back to the paths and says so (rules: pointed). The implementer keeps its standards in this version.",
    ],
    "2.12.0": [
        "agentic.py doctor [--fix] lists what the flow left stale in a project, each finding with a severity: auto "
        "(--fix repairs it: a leftover .claude/state/guard/ folder, a retired permission), route (names the command "
        "that repairs it) or mention. It reads only, unless --fix.",
        "agentic.py plan-picture writes .claude/state/plan.html, the manifest's packages by wave with their "
        "dependencies, files and criteria; /architect shows it at the approval gate (architect.md changes).",
        "The test-auditor also flags expected values that contradict the plan, as critical or high "
        "(test-auditor.md changes: merge it if you edited yours).",
        "Fix: 2.11.0 blocked every file write of the Workflow tool's subagents until they claimed a zone, also in "
        "workflows that have nothing to do with the flow. They write freely again; a flow agent that skips its "
        "claim is still caught when its stage closes.",
    ],
    "2.2.0": [
        "The reviewer reads beyond the diff: a deterministic `callers` step lists, for every public symbol defined "
        "in a changed file (the code map's regexes, ten languages), the lines of tracked code outside the diff that "
        "use it as a whole word, tests included, at most 10 per symbol and 80 in total. The list travels in the "
        "reviewer's prompt, and a caller the change breaks is a finding on the package that owns the change.",
        "reviewer.md changes (the callers in its process and in its false-positive rule); install refreshes it "
        "unless the project edited it, in which case merge the two sentences. Nothing else changes for projects: "
        "the step joins the gatekeeper call that already runs verify and open-stage review.",
    ],
    "2.1.0": [
        "A stop gate: when an implementer submits a report that says DONE (or DONE_WITH_CONCERNS), the hook runs the "
        "manifest's acceptance command and refuses the report, with the failing lines, if a failure is the package's "
        "own (its files, or a criterion only it owns). Twice at most per package and stage; then the report goes "
        "through. It fails open on its own errors. The result's gate_denials counts the refusals per package.",
        "Four implementer statuses: DONE, DONE_WITH_CONCERNS (done; each concern goes to pending without severity "
        "and to the reviewer, who may confirm it as a finding), NEEDS_CONTEXT (one more call with the whole "
        "architecture.md instead of the brief, then a blocker) and BLOCKED (the old BLOCKER). The report schema gains "
        "concerns and missing_context. A customised implementer.md from 2.0 must be merged: BLOCKER is no longer in "
        "the schema, and a prompt that still says it will be forced into one of the four values.",
        "settings.json: the flow's PreToolUse hook now matches StructuredOutput too and has a 900 s timeout, so the "
        "gate can run the acceptance suite. install appends StructuredOutput to the existing matcher and sets the "
        "timeout; a project that hand-edited that entry should check it. The fallback engine's per-agent timeout_s "
        "(agentic.json) must leave room for the suite: with a slow suite, raise it or expect a TIMEOUT status.",
        "/implement presents the concern items and gate_denials; workflow-result.json carries both.",
    ],
    "2.0.0": [
        "Review findings and QA defects have four parts: the problem, the concrete case (evidence or repro), the "
        "smallest fix and what happens if skipped. Both judges share severity anchors. No concrete case, no finding.",
        "The reviewer and QA report needs_validation: a claim the code alone cannot settle (a deployment or provider "
        "setting, code outside the diff). It has no severity, goes to the result's pending list and never blocks: "
        "the person checks the fact.",
        "Every report carries not_checked (what the agent did not check, skipped, or sees as a risk); the result "
        "lists them per agent call and /implement presents them.",
        "The common rules gain a reuse ladder (does it need to exist, is it in the repo, the standard library, an "
        "installed dependency, one line, then the minimum) and the rule to grep every caller before editing shared "
        "code. rules-sync refreshes .claude/rules/agentic/ on the next /implement.",
        "The test-auditor rejects tautological tests (an expected value recomputed the way the code computes it).",
        "The doc-updater and /architect invent no figures: counts, costs, timings and claims come from the code, the "
        "plan or a measurement, or are written as unverified or not measured. /architect sequences wide refactors as "
        "expand-contract.",
        "Agent files you customised keep the 1.x report shape: the launchers now require the new fields, so compare "
        "them with the new versions (.claude/state/upgrade/) and merge.",
    ],
}

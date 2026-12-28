# How agentic-flow works

The technical reference: which pieces exist, in what order they act, who may write what, and where you come in. To set it up in your environment, see the [guides](how-to/README.md).

1. [Overview](#1-overview)
2. [One run, step by step](#2-one-run-step-by-step)
3. [Lifecycle of a work package](#3-lifecycle-of-a-work-package)
4. [Guardrails: the hook's decision](#4-guardrails-the-hooks-decision)
5. [Permission matrix](#5-permission-matrix)
6. [Native workflow and fallback mode](#6-native-workflow-and-fallback-mode)
7. [Files and state](#7-files-and-state)
8. [Glossary](#8-glossary)


## 1. Overview

Four phases and two human gates. Each box is an agent or a deterministic step of `agentic.py`.

```mermaid
flowchart TD
    U(["You: a request"]) --> C

    subgraph A["Architecture (latest Opus)"]
        C["Classify type and size"] -->|trivial| X(["Outside the flow: just ask for it"])
        C --> R["Research and reuse<br/>read earlier decisions"]
        R --> I["Interview"]
        I --> MG{"You confirm the model"}
        MG -->|switch first| I
        MG -->|go ahead| D["architecture.md<br/>contracts + AC-NNN + manifest"]
        D --> V{"validate"}
        V -->|errors| D
        V -->|ok| PR["plan-reviewer<br/>clean context"]
        PR -->|critical issues| D
    end

    PR -->|ready| G1{{"Gate 1: you approve the design"}}
    G1 --> ARC[("docs/architecture")]

    subgraph B["Build (latest Sonnet)"]
        BL["Baseline<br/>state of the suite before any change"] --> AT
        AT["Wave 0: test-author<br/>writes the acceptance tests"] --> RED{"acceptance<br/>--expect red"}
        RED -->|already pass| STOP1(["Stop: the tests prove nothing"])
        RED -->|red| AUD["test-auditor<br/>would an empty stub pass?"]
        AUD -->|"weak: one revision"| AT
        AUD -->|solid| W1["Wave 1: implementers in parallel"]
        W1 --> CW1{"ownership check"}
        CW1 --> W2["Wave N: implementers"]
        W2 --> CWN{"ownership check"}
    end

    G1 --> RS["rules-sync<br/>common and stack rules"] --> BL

    subgraph C2["Verification (latest Sonnet)"]
        VF["Phases: build · types · lint · tests<br/>regressions against the baseline"] --> GREEN{"acceptance<br/>--expect green"}
        GREEN --> RV["reviewer + verifier<br/>adversarial refutation"]
        RV --> QA["qa<br/>exploratory"]
    end

    CWN --> VF
    VF -->|"a phase fails: the WP that owns it"| FIX
    VF -->|"fails, nobody owns it"| H
    GREEN -->|"fails: the WP of that AC"| FIX
    RV -->|critical or high| FIX
    QA -->|implementation defect| FIX["fix cycle for that WP"]
    FIX -->|"at most 2 attempts per WP"| VF
    FIX -->|limit reached| H(["You or /architect decide"])
    QA -->|design defect| H
    RV & QA -.->|"needs validation: a fact to check, never a block"| G2
    QA -->|PASS| DOCQ{"docs section?"}

    subgraph D2["Living documentation (latest Sonnet)"]
        CM["codemap<br/>deterministic, no model"] --> DU["doc-updater<br/>README · CHANGELOG · guides"]
        DU --> DC{"docs-check<br/>links, anchors, paths"}
    end

    DOCQ -->|yes| CM
    DOCQ -->|no| G2{{"Gate 2: you approve the commit"}}
    DC -->|"broken: pending item, not a block"| G2
    DC -->|ok| G2
```

## 2. One run, step by step

`/implement` validates and launches the native workflow `agentic-implement`, which runs in the background. The script decides what comes next; the deterministic steps are run by the `gatekeeper` agent through `agentic.py`, several at a time (`agentic.py seq a + b + c` stops at the first that fails), so a run with two waves and no docs section needs 11 gatekeeper calls. `baseline` and `verify` run the whole suite, so each goes in a call of its own: bundled with other commands, a long suite could exceed one Bash timeout. The flow's `settings.json` raises Bash's limit to 30 minutes (`env.BASH_DEFAULT_TIMEOUT_MS` and `BASH_MAX_TIMEOUT_MS`), so long test runs stay in the foreground instead of being moved to the background, for the gatekeeper and for every other agent. Dashed arrows are replies, each one validated against a JSON Schema.

```mermaid
sequenceDiagram
    autonumber
    actor U as You
    participant AR as /architect (Opus)
    participant PR as plan-reviewer (Opus)
    participant O as /implement (Sonnet)
    participant W as workflow agentic-implement
    participant G as gatekeeper (Haiku)
    participant AG as agents (Sonnet)

    U->>AR: request
    AR->>U: questions, in rounds
    U-->>AR: answers
    AR->>U: write it with this model?
    U-->>AR: go ahead (or switch to Opus and continue)
    AR->>PR: Review architecture.md
    PR-->>AR: READY or FIX
    AR-->>U: summary and request for approval
    U->>AR: approved
    AR->>AR: archive, sync-permissions, rules-sync

    U->>O: /implement
    O->>O: validate, sync-permissions, rules-sync
    O->>W: launch agentic-implement (background)
    O-->>U: started, follow it in /workflows
    W->>G: hooks-check + pipeline-plan + briefs
    W->>G: baseline (the suite before any change, alone)
    W->>G: open-stage acceptance
    W->>AG: test-author
    AG-->>W: coverage of each criterion
    W->>G: close-stage acceptance --expect red
    W->>AG: test-auditor (read-only)
    AG-->>W: weak tests? one revision, red again
    W->>G: open-stage 1
    loop each wave
        par one implementer per WP
            W->>AG: Implement WP-NN
        end
        AG-->>W: reports (status, files, checks)
        W->>G: close-stage N + open-stage N+1 (ownership + ledger)
    end
    W->>G: verify (the phases against the baseline, alone)
    W->>G: acceptance (the whole command, alone)
    W->>G: open-stage review + callers (the callers of the changed symbols)
    W->>AG: reviewer (Spec, with the callers outside the diff) and standards-reviewer (Standards), in parallel
    AG-->>W: findings
    par one verifier per finding that blocks
        W->>AG: try to refute it
    end
    W->>G: close-stage review + open-stage qa
    W->>AG: qa
    AG-->>W: defects (implementation or design)
    opt a defect, or a failed verification that a WP owns (at most 2 attempts per WP)
        W->>G: close-stage qa + open-stage N
        W->>AG: Fix WP-NN, with its defects (and the first attempt's diff from the second one on; the last attempt on Opus)
        W->>G: close-stage N --fix
        W->>G: verify + open-stage review
        Note over W,AG: then a re-review of the open findings (by fingerprint, against the fix's diffs) and a QA re-check
    end
    opt docs section and accepted code
        W->>G: close-stage qa + codemap + open-stage docs
        W->>AG: doc-updater
        AG-->>W: files, changes, unverified claims
        W->>G: close-stage docs + docs-check
    end
    W-->>O: JSON result
    O-->>U: report and proposed commits
    U->>O: approve the commit
```

When a judge finds a real defect, the workflow sends it back to the package that owns it, with the evidence. After the fix nobody starts again: each reviewer re-reviews its open findings, and QA re-checks only the packages fixed, against their diffs and the defects of its last report. If the fix only closed findings of the Standards reviewer, QA is not launched again and its report stands. The last attempt a package is allowed (the second, by default) runs on Opus instead of Sonnet, with the same prompt (`escalation: false` in `.claude/agentic.json` turns it off; `verifier_escalation: true` runs the verifier on that escalation model (Opus) too, so the judge does not share the builder's model, and the result and the receipt record `verifier_model`); in the fallback engine the earlier attempts continue the implementer's own session (`claude -p --resume`), and a resumed call that answers nothing is retried once, fresh. After the fix the reviewers do not review everything again: each finding carries a fingerprint (`findings.py`: the axis, tier, rule, file and the start of the problem), and each axis with open findings on the fixed packages runs a re-review of those only, against the fix's diffs (`runs/<WP>.fix-N.diff`, N being the attempt in this run, which the engine passes to `close-stage` as `ID=state@N`), answering ADDRESSED or NOT_ADDRESSED per fingerprint. A confirmed finding whose evidence or fix names files of other packages is split, after verification, into one finding per owning package: each part carries `scope`, the files it is judged in, and the re-review judges it only there. The finding's own `file` is read path by path (a reviewer may join several with commas): a finding whose `wp` owns none of its paths goes to the owner of the first one, with its line, and keeps the reviewer's choice in `wp_from`; every other owner of a path gets a part. A missing verdict is NOT_ADDRESSED, no verifier runs, and anything new goes to `pending` as a `new finding` that never starts another cycle. With `max_agent_calls` set, the run checks before it starts and before each fix cycle that the calls left pay for that cycle and for the review and QA after it; if not, it stops as REVIEW with the gap and the cycle's defects as `over budget`.

A failing verification names each suspect package with `lines`, the failing lines that name its own files or criteria; the package's fix gets only those as evidence, with a note naming the other suspect packages whose files it must leave alone, so a package does not fix another's file. When the stop gate lets a finished package's report through on its acceptance tests, it also measures the package's own files against the quality limits and refuses the report, within the same two denials, when they are over. Every finding the review records, advisory, refuted and waived ones included, carries the `wp` of the package that owns its file (`wp_from` keeps the reviewer's when it differs, and `wp` is null when no package owns it). The paths the doc-updater claims are compared with what `close-stage` saw after the flow's path normalisation (the root removed, backslashes read as slashes, letter case ignored).

An agent whose shell is outside the repository is told, when it writes without a claim, which directory it is in and which root to `cd` to; the claim is also read from an absolute path to `agentic.py`, a Windows one included. The hook refuses any `agentic.py` command a subagent runs with `run_in_background`: a subagent cannot stop a background task, so the flow's commands run in the foreground. A claim lasts until the next stage opens. When a run is stopped while an agent holds its claim and is then resumed, the call that opens the stage may come from the workflow's cache, so the claim is still there and the new agent's `claim` is refused. The flow cannot tell a stopped agent from one in a long test, so it frees claims only when a run is resumed: `/implement` asks the person to confirm in `/workflows` that no run is still live and runs `python3 .claude/bin/agentic.py release` (every claim) before relaunching, and `run-pipeline --resume` or `--start-wave` does the same by itself. Otherwise a person frees one from the main thread or a terminal with `agentic.py release <ID>`. The hook refuses `agentic.py release` from any agent.

A gatekeeper Bash call that timed out (exit 124) is never retried, because the command may have run: an `open-stage` or `close-stage` changes the stage record. The run records the call's label in `gate_timeouts` and every later stop's detail says where the gatekeeper timed out. A host that suspends during a run leaves its agents hung: `agentic.py status` lists under **Quiet agents** every agent that holds a claim (or a running fallback agent) and has made no tool call for 15 minutes, with how long and its last command (`.claude/bin/idle.py`, from the hook's per-agent heartbeat in `hook-seen.json`). The agent's own `[running]` line says it too (`quiet for 16 min, last: ...`); one that already gave its report is not listed. A long test is quiet too, so the line names both causes; nothing restarts an agent by itself.

Such a stop, and any stop on a lost gatekeeper answer, is relaunched rather than resumed: Claude Code's workflow cache replays every call that returned, the lost answer included, so the detail says to relaunch with no `start_wave` when the run stopped at prepare, baseline or wave 0 (a `start_wave` skips both), and otherwise with `start_wave` set to the wave after the last one that closed; `/implement` frees the claims first. When only some packages of that wave were blocked, `only_wps` (the fallback's `run-pipeline --start-wave N --only WP-06,WP-07`) reruns just those in that first wave: the engines open it with `open-stage N --only …`, which refuses unless every other package of the wave is `done` in the ledger. After a design amendment, `amended_acs` (with `start_wave`; the fallback's `--amended AC-012,AC-014`) runs wave 0 again for those criteria only: the acceptance stage reopens, the test-author rewrites only their tests, which must end red, and the test-auditor checks them, before the waves resume. The audit and its revision are told that only those criteria are in scope; the close (`close-stage acceptance ... --amended`) then drops the run's recorded acceptance files, so the stop gate of the relaunched waves runs the whole acceptance command; and a stop in that wave 0 says to relaunch with the same `start_wave` and `amended_acs`. That opening is recorded for that stage only: the next run's `pipeline-plan` plans every package of every wave and clears it. A wave's close needs a state for every package of the open stage (all of them, or the `--only` ones), so a package nobody launched fails the close. The same holds for every stop, a failed gate or an agent's blocker included, since a resume replays the answer that stopped the run: every stopped result carries `relaunch`, the same instructions. A baseline phase that fails with an environment sign (exit 124, `EBUSY`, `EACCES`, `EPERM`, a file in use by another process, a busy resource) runs once more; if it fails that way again, the baseline lists it in `environment_failures` and exits 1, so the run stops before the waves instead of treating the phase as a pre-existing failure that would hide regressions. Every line of the command log carries its clock time, and the result's `timings.gaps` lists the gaps of 30 minutes or more between flow steps, with their times: a long agent turn and a computer that slept both leave one. The scratch folder `.agentic-tmp/` is skipped by every scanner (quality, the code map, stack detection), and `install` adds it to `.gitignore`. Untracked build outputs do not count as changes when a stage closes: native binaries and libraries (`*.exe`, `*.dll`, `*.so`, `*.dylib`, `*.o`, `*.obj`, `*.a`, `*.lib`) and an executable binary with no extension (`is_build_output`, the one a compiler leaves when it is given no output name); a tracked one, or an executable text script, still does. Each package's brief says to build into `.agentic-tmp/`, and the architect names other build outputs in `ignore`. A scratch file written beside that folder (`.agentic-tmp*`, such as `.agentic-tmp-at.log`) is ignored too, and the briefs give the exact path (`.agentic-tmp/at.log`). The git state a stage protects leaves other branches out: their `branch.<name>.*` config keys (which VS Code writes), other local branches and `refs/remotes/*` may change while a stage runs; HEAD, the current branch, tags, stashes, hooks and the repository-wide config keys may not. `/implement` first moves to the folder that holds `.claude/bin/agentic.py`, since the gatekeeper runs in the session's directory; a gatekeeper that still cannot find the script stops prepare saying so, instead of reporting a lost answer.

In **auto mode**, Claude Code resolves a command that matches an allow rule before its classifier (except writes to protected paths and critical removals) and drops broad rules such as `Bash(python*)` when the mode starts, while narrow ones stay. `sync-permissions` writes narrow rules: each verify and acceptance command exactly and as a `:*` prefix, and inline PowerShell code (`-Command`) only as the exact command. A command an agent invents in another form is judged by the classifier and can be refused, so each package's brief ends with **Commands you may run**: the `allow_bash` rules and the build, type and lint commands of `verify`, beside `agentic.py acceptance`; the test suite is left out, since it runs at verification.

A Standards finding is not always fixable: an acceptance test can pin the very line it points at (a test that reads the source and looks for a call with a literal number, against a rule that asks for a named constant). Fixing it would turn acceptance red, and not fixing it keeps the finding, so the fix cycles would be spent for nothing. After each review the engine therefore runs `agentic.py pinned` on the confirmed reflex findings that have a line. The command looks in the acceptance zone for a test file that reads some file as text and names the finding's file; if a string literal of that test (eight characters or more, with one of `()[]{}=;`, regular-expression wildcards read as plain text) occurs on the finding's line or the one before or after it, the finding is pinned. A pinned finding leaves the fix queue, is recorded in `review.standards.pinned`, and becomes a pending item of type `acceptance conflict` with the test, its line and the text: the person changes the test to check behaviour, or waives the rule for that file in the plan. The step never stops a run: when it fails or answers no JSON, nothing is pinned and the finding is fixed as before. It does not see regular-expression literals of other languages, concatenated strings or patterns held in variables. To keep such tests from being written, the test-author is told not to assert on source text that the behaviour can show, and the test-auditor reports a test that pins a form section 7 or the rules forbid. Before the result is written, a pending reflex finding on a quality limit (line width, function or file length, named by its rule) is checked against the file as it is now with `agentic.py mechanical`, with no model; one that holds is moved from `pending` to `mechanical_closed`.

QA leaves the tests of its medium and low defects red on purpose, and names them in its report's `red_tests`, each with the defect it reproduces. Those tests did not exist when the baseline was taken, so after a fix cycle the verification sees them as new failures. Both engines then read QA's last report: a failed phase whose failing lines are all tests QA declared (and fewer than the ten verification keeps) no longer blocks, the lines go to `qa_known_failures`, and the run goes on to the review. A failing line that names an open QA defect by its id (`test_d1_...`) goes to that defect's package as a fix; anything else stops as before, and the stop's detail names QA's open defects. `agentic.py pinned` reads QA's zone as well as the acceptance zone, so a QA test that reads a line of the source also pins it, and the conflict's `pinned_by` names the `zone`. When a failing verification names a test of QA's zone and no package owns the failure, both engines send QA a repair limited to those tests (`qa_suspects` in the verification, the prompt `qa_repair`), once per run, then verify again; each repair is recorded in `qa_test_repairs`. A failing test of the acceptance zone that no package owns (`at_suspects`) goes the same way to the test-author, once per run: it may change a test only where the plan changed the behaviour that test reads, naming the section, and otherwise answers `BLOCKER` and the run stops as before; each repair is recorded in `at_test_repairs`. When the acceptance failure names no file and nobody is suspected, as an older test that checks a rule over every test file, `at_suspects` carries the acceptance files this run wrote and says so: the test-author looks for the one that breaks the rule. Verification itself stops after the first phase that blocks: the phases after it are skipped with `cut_after` and run at the next verification; a pre-existing failure does not cut, the `quality` phase always runs, and the baseline is never cut.

This is the prompt WP-02 received in a real run, after the reviewer and QA found the same defect independently:

<p align="center"><img src="assets/screens/fix.png" width="760" alt="The fix prompt sent to WP-02: the reviewer's high-severity finding (stats swallows storage errors and exits 0, contradicting contract 6.2) and QA's defect D1 with its reproduction and test."></p>

And this is how the launcher reports the end of that run, before you approve anything:

<p align="center"><img src="assets/screens/report.png" width="760" alt="The /implement report: result OK, both work packages DONE, verification green, QA PASS, one fix cycle on WP-02, README and CHANGELOG updated, docs-check OK, and the proposed commits waiting for approval."></p>

A run does not repeat the whole suite. With `acceptance.files_command` in the manifest (the acceptance command with `{files}` as an argument of its own), the close of wave 0, the stop gate and `agentic.py acceptance`, which the test-author and the implementers run, execute only the acceptance files this run created or changed (`.claude/state/acceptance-files.json`, kept for the same plan: an amended plan with the same title keeps them in a relaunch, one with another title starts clean); the green close of the test-author's repairs (`--fix`) does the same; verification still runs the whole command, once per cycle, unless an earlier phase blocked or the manifest declares `scoped_tests`. With `scoped_tests` (the tests command with `{files}`), the verify after a fix cycle that follows a failed verification is scoped: `agentic.py verify --scope WP-01 ...` runs only the test files of the packages being fixed and those the failures name, and this run's acceptance files; when it passes, the full verify runs at once, so the review always starts from a full green. A manifest command is also never run twice on the same tree within a run: `agentic.py` keeps each result under the content of the repository's files (`.claude/state/cache/`, emptied when a run starts; `AGENTIC_NO_CACHE=1` turns every reuse off) and replays it, so the close of wave 0 reuses what the test-author just ran, the gate what the implementer just ran, and QA starts from the verification's result through `agentic.py suite` (the tests phase and the whole acceptance command). When only test files changed since a whole green of the run, `suite` runs only the changed test files, one by one, each through `scoped_tests` (QA's) or `acceptance.files_command` (the test-author's), and takes the rest from that green. It runs both whole commands when anything else changed (a fixture, a helper, a data file, code), when another file names the changed one, when its language shares names between files (Go, Java, Kotlin, C#, Ruby, PHP), when one of those tests fails or the runner takes none, or when the manifest lacks the command it needs. A whole green also stands, for `suite`, the verifications and the stop gate, while all that changed since is what its command does not read (`kept_green.py`). For the acceptance command that is QA's zone, when the command is told to run paths of its own zone and nothing that holds QA's (`python3 -m pytest acceptance` or `go test ./acceptance/...`, not `npm run acceptance`, `pytest -m acceptance` nor `go test ./...`), no other file has the name of QA's folder as a word (documentation, CI workflows and ignore files apart) and the new file's path does not hold the command's. `suite` prints why when it repeats the acceptance for files of QA's zone alone. For the tests and the acceptance it is what the plan declares in `documents` (`files`, and `read_by`, the tests that read them), once each test of `read_by` passes by itself; a code or test file that names the document and is not listed there voids it. A document that a command reads by itself, as a doctest of `README.md`, must not be declared. Lint and the other phases run as always. The hook refuses the whole acceptance command and the whole `verify.tests` command typed by a writer (a package or the test-author), and the whole acceptance or tests command typed by QA, naming the command to use; a subset, and the build, type and lint commands, are always allowed. The cache never replays a failure: `verify`, `baseline`, the stop gate and the agents' own runs run again a command whose stored result is not 0, because a failure may come from load, the environment or a change the key misses; only the close of an acceptance stage with `--expect red` replays a stored failure, since red is what it expects, so wave 0 reuses the test-author's run. An agent that asks for a command while it is already running on the same tree waits for that run and takes its result, red or green: it is not a replay, since that run ended after the agent asked. A verification and the stop gate never wait, so they keep their whole time. A success is still replayed to everyone. Of an earlier run, only a baseline takes something: a green that a verification or a baseline left on the same files (the plan and its archive apart) in the last 24 hours (`.claude/state/passed/`). No verification takes one, nor a partial `suite` for the tests: when QA ends on one, its last close (`close-stage qa ... --end`) says so and the flow verifies the whole project before the run can end, as `scoped_until_final` does. So a run never ends `OK` on tests that only another run passed. Every step and command is logged with its seconds (`.claude/state/commands.jsonl`), and the run's result carries `timings`: seconds per step and per command, how many runs were reused, and `repeats`, the times a command ran again on unchanged code; `callers` says how many of a command's runs each caller started (`agent`, `gate:WP-01`, `verify`). `shared` counts the runs taken from another caller, `partial` the whole commands that changed test files stood for, `earlier` those a baseline took from another run, `kept` those whose green stood over files they do not read, with the seconds spared, and `passed_before` the verify and baseline commands that an earlier run had already passed on the same tree (`.claude/state/passed-before.json`): they run again, and the count says what reusing them would have saved and whether any failed this time. `validate` warns when agents and the stop gate spent ten minutes or more of the last run on the whole acceptance command and the manifest has no `acceptance.files_command`. A command that ends while a process it started keeps its output open returns its own exit code after five seconds instead of waiting for the timeout; outside Windows the leftover process is ended.

Each verify, baseline, acceptance or suite command may take `command_timeout_s` seconds (`.claude/agentic.json`, 900 by default). The engines run the verify phases other than acceptance in one gatekeeper Bash call (`verify --no-acceptance`) and, when they pass, acceptance in a call of its own (`verify --acceptance-only`, with the review's opening), so acceptance gets the whole budget (design 0080); the baseline runs in one call. Phases that share a call share its time: `BASH_MAX_TIMEOUT_MS` (the environment, else the `env` of `.claude/settings.local.json` or `.claude/settings.json`) minus 60 s, and the gatekeeper is told the same limit through the plan (`bash_timeout_ms`). A phase cut by time is marked `timed_out` with its `timeout_s`, verify lists it under `timed_out`, and a run that stops on it says `verification timed out (tests after 900 s)` and which setting to raise, instead of reporting a failure nobody owns. `validate` warns when `command_timeout_s` does not fit in one Bash call, and, from the last run's command log (`.claude/state/commands.jsonl`), for each command that took 80 % or more of the limit it was cut at (`command_timeout_s` or the Bash call's budget, whichever is lower, or the gate's 840 s), so a suite that is getting too slow is seen before a run is cut. It also warns when the last run's verify phases other than acceptance add up to 80 % or more of one call, and a phase cut short because earlier phases spent the call's budget says `Bash budget shared` in the stop.

On Windows, PowerShell's execution policy may refuse to run a script. Such a command failed before it tested anything, so the flow records it as exit 126, a command that could not be run: neither red nor green, never replayed, blocking in verify whatever the baseline said, and blamed on no package. The result says how a person allows scripts for their user, which no agent does for them: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`. A policy the organisation sets through Group Policy wins over that one, and only whoever manages it can change it. A command whose report holds a test, or whose output counts one, keeps its own result, since the runner did run.

Long command outputs stay out of the agents' context too: every line an agent's Bash call prints is read again on each of its later turns. A PostToolUse hook (`.claude/bin/outputs.py`, matcher Bash) looks at each Bash call of an agent that claimed a zone (or a fallback agent): when the output, stdout then stderr, is over 80 lines or 8000 characters, the agent receives instead a header naming a file, up to 40 failing lines and the last 20 lines, and the whole text is saved under `.claude/state/outputs/` for the agent to read or grep. The main thread, the gatekeeper and `agentic.py` commands are never touched. A long failure (a PostToolUseFailure) is only counted, because Claude Code does not document replacing it. The run's `timings.outputs` gives per agent the outputs cut, the long failures not cut and `chars_saved`, the characters kept out of the agent's context if Claude Code honoured the cut; the saved outputs are emptied when the next run starts. The common rules also ask every agent for quiet flags and filtered output.

## 3. Lifecycle of a work package

States as they appear in the ledger (`agentic.py status`).

```mermaid
stateDiagram-v2
    [*] --> pending: approved in architecture.md
    pending --> running: open-stage N and claim, or run-wave N (fallback)
    running --> running: report DONE with red acceptance tests (stop gate, twice at most)
    running --> done: report DONE or DONE_WITH_CONCERNS, ownership check OK
    running --> running: report NEEDS_CONTEXT (once, with the whole document)
    running --> blocker: report BLOCKED, or NEEDS_CONTEXT again
    running --> error: foreign write, process failure
    running --> timeout: exceeds timeout_s
    running --> stopped: agentic.py stop
    done --> running: fix, cycle 1 or 2
    done --> escalated: fix with the limit reached
    blocker --> [*]: resolved by you or /architect
    escalated --> [*]: resolved by you or /architect
    done --> [*]: acceptance green, no defects from review or QA
```

An implementer ends in one of four statuses. `DONE_WITH_CONCERNS` is done, and each concern goes to the result's `pending` list (type `concern`, no severity) and to the reviewer, who may confirm it as a finding. `NEEDS_CONTEXT` (the brief was not enough) buys one more call with the whole `architecture.md`; a second one is a blocker, and in a fix cycle it is a blocker at once. `BLOCKED` is a blocker. Before a `DONE` is accepted, the **stop gate** runs the acceptance command: if a failure is the package's own (its files, or a criterion only it owns), the hook refuses the report with the failing lines and the agent keeps working in the same context, twice at most per package and stage; `close-stage` reports the denials and the result keeps them in `gate_denials`.

The ledger is written by `agentic.py`, not by the model, so it survives context compaction and answers "how is it going?". This one is from the run above; `DONE (fix)` marks the package that went through a fix cycle:

<p align="center"><img src="assets/screens/ledger.png" width="760" alt="The ledger after a real run: every stage OK from baseline to docs-check, and six agents done or passed, WP-02 marked DONE (fix)."></p>

## 4. Guardrails: the hook's decision

The `PreToolUse` hook (`hook.py`, a launcher that runs `agentic.py hook`) runs before every Write, Edit, MultiEdit, NotebookEdit and Bash call, and before the `StructuredOutput` call that delivers an agent's report. It **fails closed**: inside an agent of the flow, any error blocks. The one exception is the stop gate, which fails open: a gate that could not run its check lets the report through and says so on stderr, so a broken manifest never stalls a run with no cap.

The hook only guards a session where Claude Code loads it, and it cannot report its own absence. So it leaves a **heartbeat** on every call (`.claude/state/hook-seen.json`, with the last call from an agent of the flow apart). `hooks-check` reads it: run by `/implement` first and by both engines before any agent, it stops a session where the hook does not fire (a cloud session with several repositories, a thread inside a Claude project, `disableAllHooks`). The fallback engine checks the settings instead, because its agents are `claude -p` processes, which load the repository's hooks. Then `close-stage` ends in REVIEW any stage whose files changed while the hook saw no call from an agent of the flow: the case where the hook runs for the main session but not for the subagents.

In a git worktree, Claude Code keeps `CLAUDE_PROJECT_DIR` at the checkout the session started in, so the hook command always runs that checkout's `hook.py`; the JSON it receives gives the worktree as `cwd`. The launcher follows the `cwd` of the session's main thread into any linked worktree of the same repository that has the flow installed (it reads the `.git` files, no git process), runs that worktree's own guard with the worktree as its root, and records the choice for the session in the starting checkout's `.claude/state/worktree-roots.json`. Every agent of the session is then judged in that worktree, whatever its own `cwd`, so an agent that changes directory cannot change guard; a fallback agent keeps the root its launcher set. `agentic.py` itself takes its worktree as the root even when `CLAUDE_PROJECT_DIR` names the starting checkout. The checkout the session starts in must therefore carry a `hook.py` with this rule: an older one still judges the worktree as part of the main checkout, and `hooks-check` says so. Driving the flow in a sibling worktree from a session started elsewhere is not supported, by design: the guard protects the checkout the session started in (or the worktree it followed), and a write into another worktree is refused with a hint that names that worktree and says to start the session there.

```mermaid
flowchart TD
    E["A tool is about to run"] --> NV{"Bash with --no-verify,<br/>commit -n or core.hooksPath?"}
    NV -->|yes| BLK[["Block · exit 2"]]
    NV -->|no| ID{"Who is it?"}
    ID -->|main session| OK[["Allow"]]
    ID -->|"claim (workflow) or AGENTIC_WP (fallback)"| T{"Tool type"}
    T -->|"StructuredOutput<br/>(the report)"| RP{"A WP that says DONE<br/>or DONE_WITH_CONCERNS?"}
    RP -->|no| OK
    RP -->|yes| GT{"Acceptance command red<br/>on this package's own tests,<br/>under 2 denials?"}
    GT -->|yes| BLK
    GT -->|no| OK
    T -->|Bash| GB{"git write, install<br/>dependencies or claude -p?"}
    GB -->|yes| BLK
    GB -->|no| OK
    T -->|write| PROT{"architecture.md, .claude/,<br/>docs/architecture/ or codemap?"}
    PROT -->|yes| BLK
    PROT -->|no| OWN{"Is the file in its zone,<br/>according to the manifest?"}
    OWN -->|no| BLK
    OWN -->|yes| SEC{"Does it contain a secret?"}
    SEC -->|yes| BLK
    SEC -->|no| CFG{"Does it modify existing quality config,<br/>or a scanner's, without config_edit?"}
    CFG -->|yes| BLK
    CFG -->|no| SKIP{"Does it add skip, xfail or only<br/>to a test file?"}
    SKIP -->|yes| BLK
    SKIP -->|no| OK
```

An agent of the flow must claim its zone before it can write anything; that includes custom agents a package declares in its `agent` field. The messages say what was blocked and what to do instead:

<p align="center"><img src="assets/screens/hook.png" width="760" alt="Three real hook messages: an implementer that has not claimed its package, WP-02 trying to write a file owned by WP-01, and WP-02 trying to commit."></p>

The hook also reads where a Bash command writes (redirections, heredocs, `tee`, `touch`, `cp`/`mv`, `Set-Content`, `Add-Content`, `Out-File`, `New-Item`, `Copy-Item`/`Move-Item`, a leading `cd` and a `powershell -Command` string) and refuses a file inside the repository that is outside the agent's zone; a path outside the repository, an ignored path, a declared report and `.agentic-tmp/`, the scratch folder every stage ignores, are allowed. It also refuses a command that runs code written inline (`python -c`, a program or a shell read from stdin, `node -e`, `deno eval`, `ruby -e`, `perl -e`, `php -r`, `pwsh -Command`, also inside `bash -c`) or edits a file in place (`sed -i`, `perl -i`), and points the agent to Write or Edit; a line that is exactly one of the manifest's commands still runs. It refuses too a command that would wait for input nobody gives (`cat`, `tee`, `sort`... with no file, pipe or redirection, such as a filler `cat > file` after a heredoc), which would block the agent until the Bash time limit (`.claude/bin/open_stdin.py`); from a loop, an `if` or a function on, nothing is judged. The hook's Bash rules are regular expressions: they stop mistakes, not a determined agent. The second line of defence does not depend on how a change was made. Closing each stage compares every file before and after, and leaves the stage in `REVIEW` on:

- a change outside the stage's zones, or to `architecture.md`, `.claude/`, the decision archive or the code map even inside a zone that covers them by prefix;
- a commit or ref change, or a change to git's own `config`, hooks or excludes, or to the baseline;
- a secret, an unconditional test skip, a relaxed quality configuration or an agent shortcut in code (an exception swallowed with `pass`, an empty `catch`, an always-true assertion, a debug log tagged `[DEBUG-`, a Python test without an assertion) added during the stage (compared with each file's content when the stage opened, so a fixture that was already there is not blamed).

**Changing the flow itself.** The agentic-flow repository is changed by hand: Claude Code does not let the agents the flow starts write under `.claude/`, where the flow lives. A plan for it carries `"maintainer": true`, which lets its packages own `.claude/` files except the never-owned ones (the settings, `.claude/state/`, `hook.py`, `waiting.py` and the quality baseline). `validate` accepts the flag only in the agentic-flow repository, and `pipeline-plan`, `run-pipeline` and every `run-*` command refuse such a plan before writing anything, so no agent is started for work it cannot do.

**Is the guard running.** `/implement` starts with `hooks-check`: inside a session, the hook must have left a fresh heartbeat in `.claude/state/hook-seen.json`. When it has not, the check's JSON carries a `diagnosis`, and it prints one hint per line:
- on Windows, whether Claude Code can find Git Bash (`git_bash`): without it hooks run in PowerShell and the hook command breaks, and `agentic.py doctor --fix` writes `CLAUDE_CODE_GIT_BASH_PATH` to `.claude/settings.local.json`;
- the settings files that declare the hook, and any `disableAllHooks`;
- the hook command;
- the working directory, `CLAUDE_PROJECT_DIR` and the root;
- a heartbeat left under the main checkout of a git worktree;
- what `python3` resolves to: missing, or the Microsoft Store stub.

**Is another session here.** Then `/implement` runs `sessions-check`. The hook records the `session_id` of every main-thread call that writes in the folder in the heartbeat (not the agents'), keeping the last 10 minutes: a file tool on a path there, a Bash command that writes there, or any Bash command that is not on the list of commands that only read (`ls`, `cat`, `grep`, `git status`/`diff`/`log`/`show`, `git branch -a`, `agentic.py status`...); a session that only reads is never counted, and an unknown command counts as a write. When another session called it in this folder within that window, the check exits 3: a second session that commits, switches branches or edits files stops a run, so `/implement` asks whether that session is closed (a restart or `/clear` leaves the old id behind) and goes on with `sessions-check --ignore <id>`, or recommends a git worktree. A session in another worktree has another root and is not counted.

The fallback engine first runs `<cli> auth status` once, with the agents' environment, which drops only `CLAUDE_CODE_SIMPLE`. A CLI that is missing or reports no login stops the run before any state, and the message lists the inherited `CLAUDE_*` and `ANTHROPIC_*` names (never their values). When the status reports the first-party API, a network check follows: one request to the API host through the agents' proxy variables. If it cannot reach the API (a name that does not resolve, a refused connection, a timeout, a proxy asking for credentials) the run stops before any agent, naming the proxy variables that are set; any answer, or a certificate the proxy re-signs, counts as reachable.

**Who failed.** When a phase or the acceptance run fails, `verify` names the packages that own what the failure mentions: their files, or their `AC-NNN` in a failing test's name. It reads only failing tests. With `reports` in the manifest (the JUnit or NUnit 2/3 XML a command writes, such as pytest's `--junitxml` or Pester's `-OutputFormat NUnitXml`), the failing tests come from the report, by name, and the baseline compares them by name too. Without it, the console is read without the lines of passing tests (`PASSED`, `[+]`, `✓`, `--- PASS`), and a runner's summary counts read as `N`. The stop gate reads the same way. A declared report is deleted before its command runs, so a stale one is never read, and close-stage never counts it as a change. With a report, each failing test is also followed by the file positions in its whole failure text (`at <path>:<line>`, from `path:line:col` or `path(line,col)`, as svelte-check and tsc print them), after the console's own positions: a type error inside a test still names the package that owns the file. Those position lines hold no failure word, so the baseline comparison never reads them, and a phase that already failed at baseline keeps only the positions of its new failures. `validate` warns when packages own `.ts`, `.tsx` or `.svelte` files and `verify` has no `types` phase. A `lint` or `security` finding goes by its file paths only, as `quality` does: one in `acceptance/vehicle_ac003_test.go` is the acceptance zone's, not the package that answers for AC-003. Test, build and type failures still go by criterion too.

**The clean-code ratchet.** With `.claude/quality-baseline.json` in the repo (install creates it from the code as it is), `baseline` and `verify` add a `quality` phase: function length and nesting (Python through `ast`, JavaScript/TypeScript through a heuristic scanner), file size and long lines may not get worse than the baseline, and new code must respect the limits. A failure names the file, so the package that owns it goes to a fix cycle. Only a person writes the baseline: `quality --update` lowers it, and agents can run neither `--init` nor `--update`.

**The flow's own diet.** The flow's repository holds itself to three more checks, in `test_lean.py` and `test_hook_path.py`: its code imports only the standard library (and Node built-ins in the workflow); a debt marker in its code names an issue on the same line; and `.claude/flow-budget.json` records its code lines and prompt bytes, so a release that grows past the budget, or shrinks more than 5 % below it, fails until the budget is changed with a `why`. The PreToolUse hook, which runs on every tool call, loads only the guard: a test fails if it loads the launcher, the installer or the network modules again.

Tracked files are always compared, even in a folder named like an artefact (`coverage/`, `build/`). Each agent may claim only its own kind of ID: an implementer its packages, QA `QA`, the test-author `AT`, the doc-updater `DOCS`, the read-only judges `REVIEW`.

## 5. Permission matrix

| Agent | Model | Writes to | Runs | May not |
|---|---|---|---|---|
| Architect (`/architect`) | latest Opus | `architecture.md`, `docs/architecture/` | `agentic.py validate`, `stack`, `codemap`, `sync-permissions`, `rules-sync` | write code or tests |
| plan-reviewer | latest Opus | nothing | nothing | write |
| Launcher (`/implement`) | latest Sonnet | nothing (the ledger, through the script) | `agentic.py`, the Workflow tool | write code or tests, commit without your approval |
| Workflow `agentic-implement` | n/a (script) | nothing: it has no shell or disk | agents only | skip the script's order or limits |
| gatekeeper | latest Haiku | nothing directly (`agentic.py` writes state) | only `python3 .claude/bin/agentic.py …` | run any other command |
| verifier | latest Sonnet | nothing | nothing (reads only) | write |
| test-auditor | latest Sonnet | nothing | nothing (reads only) | write |
| test-author (`AT`) | latest Sonnet | `acceptance.files` (default `acceptance/`) | `allow_bash` + the acceptance command | write production code |
| implementer (`WP-NN`) | latest Sonnet | its package's `files` | `allow_bash` + the acceptance command | touch other files, `acceptance/`, git, dependencies; report `DONE` with its acceptance tests red (the stop gate refuses it, twice at most) |
| reviewer (`REVIEW`) | latest Sonnet | nothing | `git diff/status/log` + `allow_bash`; reads the callers its prompt lists | write |
| standards-reviewer (`REVIEW`) | latest Sonnet | nothing | `git diff/status/log` + `allow_bash` | write |
| qa (`QA`) | latest Sonnet | `qa.files` (default `qa/`) | `allow_bash` | write production code |
| doc-updater (`DOCS`) | latest Sonnet | `docs.files` (default `README.md`, `CHANGELOG.md`, `docs/`) | `git diff/status/log` | write code, tests, the codemap, `docs/architecture/` |

The gatekeeper is the only agent that may use Haiku (`validate` rejects it anywhere else): it relays a command and its output, and never reads or writes code. The workflow does not trust what it relays blindly: a reply that is not the expected JSON stops the run, and the state-changing steps are never retried. Only prepare and a lone `open-stage`, which can be repeated safely, get one more try when the reply is lost or the interpreter crashed before `agentic.py` answered; the run lists them in `environment_retries`.

For every agent of the flow: no secrets, no `--no-verify`, no relaxing existing configuration, no disabling tests. Nobody may own `architecture.md`, `.claude/` or `docs/architecture/`, and the hook blocks writes to them (and to the codemap) even when a zone includes them by prefix, such as `docs/`.

## 6. Native workflow and fallback mode

```mermaid
flowchart LR
    O["/implement"] --> Q{"Workflow tool<br/>available?"}
    Q -->|yes| W["agentic-implement workflow"]
    Q -->|no| C{"claude CLI<br/>on the PATH?"}
    C -->|yes| A["Fallback mode"]
    C -->|no| X(["Enable Dynamic workflows<br/>or install the CLI"])
    W --> W1["deterministic script, in the background<br/>agents via parallel() and JSON Schema<br/>identity: claim + agent_id<br/>stopped from /workflows"]
    A --> A1["agentic.py run-pipeline in the background<br/>one claude -p process per agent<br/>identity: AGENTIC_WP<br/>stop kills the process and its children"]
    W1 --> L[("ledger.md")]
    A1 --> L
```

| | Native workflow (default) | Fallback mode (`fallback`) |
|---|---|---|
| Requirement | Dynamic workflows enabled (on Pro, in `/config`, or `"enableWorkflows": true`) | The `claude` CLI on the `PATH` |
| Where it works | CLI, Desktop, IDEs, `claude -p` and the cloud | Wherever the CLI is: terminal, Desktop, IDEs |
| Orchestration | The script, deterministically | `pipeline.py`, deterministically: the same stages, limits and prompts |
| Reports | JSON validated against a schema | JSON validated against the same schema (`--json-schema`) |
| Test audit, review | Test-auditor; adversarial verification of every finding that blocks | The same |
| Usage limit on Pro | The run pauses and resumes by itself (interactive sessions) | Running agents fail; `run-pipeline --resume` continues after the last finished wave |
| Following it | `/workflows` and the ledger | The progress it prints and the ledger |

The two engines are kept identical on purpose. The schemas, prompts and limits live in `.claude/workflows/pipeline-spec.json`; the workflow script cannot read the disk, so it carries copies, and the tests fail if they differ. The scenarios in `.claude/bin/conformance.json` run through both engines (the script with simulated agents, `pipeline.py` with a simulated world) and must produce the same gate commands, the same agent calls with the same prompts, and the same result. If Dynamic workflows disappear or change, the fallback engine, which is also what CI uses, is not affected.

## 7. Files and state

```
.claude/
├── commands/
│   ├── architect.md        /architect   (latest Opus)
│   ├── implement.md        /implement   (latest Sonnet)
│   └── retro.md            /retro       what a finished run teaches
├── agents/
│   ├── plan-reviewer.md  gatekeeper.md  verifier.md  test-author.md
│   ├── test-auditor.md  implementer.md  reviewer.md  standards-reviewer.md
│   ├── qa.md  doc-updater.md
│   └── what each one does: README › What's inside
├── skills/
│   └── red-green-proof/    proves a suspected bug with a test that fails first
├── workflows/
│   ├── agentic-implement.js   the whole pipeline as a native workflow
│   └── pipeline-spec.json     schemas, prompts and limits shared with the fallback engine
├── shared/                 the sections the judges' prompts share, and the script that writes them (not installed)
├── rules-library/          common rules and 11 languages (source)
├── rules/agentic/          installed by rules-sync; Claude Code loads .claude/rules/
├── bin/
│   ├── agentic.py          the entry point: the command table (validate, pipeline-plan, open/close-stage, seq, verify,
│   │                       install, run-pipeline, run-*, status, hook…) and the names tests read; the code is below
│   ├── core.py             paths, constants, manifest access, the ledger, locked state files, the flow-repo tests
│   ├── manifest_check.py   validate and its families of checks, require_valid
│   ├── repo_scan.py        stack detection, rules-sync, the code map, callers, docs-check
│   ├── verification.py     commands without a shell, acceptance, baseline/verify with attribution, the ratchet
│   ├── stage.py            snapshots, stage checks, open/close-stage, fix diffs, the stop gate
│   ├── installer.py        install with its intact-file rule, settings, sync-permissions, flow-history and its check
│   ├── launch.py           the claude -p launchers, run-*, seq, run-pipeline and pipeline-plan
│   ├── guardrail.py        the PreToolUse hook: guard, claims, content checks, the heartbeat, hooks-check
│   ├── gate_guard.py       the hook's checks on agentic.py: no state-changing command twice per agent, never from outside the root
│   ├── brief.py            slices architecture.md into the briefs the agents read
│   ├── findings.py         tiers, waivers, what blocks and fingerprints
│   ├── reports.py          the failing tests of a JUnit or NUnit report
│   ├── workflow_usage.py   the token usage of a workflow run, read from Claude Code's own files
│   ├── doctor.py           what the flow left stale in a project, and --fix
│   ├── plan_picture.py     the HTML+SVG picture of the manifest
│   ├── waiting.py          hook: records which agent is waiting for your permission or answer
│   ├── idle.py             status: the agents of a run with no tool call for 15 minutes
│   ├── pipeline.py         the pipeline as a Python engine: fallback mode and CI
│   ├── quality.py          the clean-code ratchet: function length, nesting, file size and long lines
│   ├── (the other modules  one check or helper each: the first line of the file says which)
│   ├── conformance.json    scenarios that both engines must resolve identically
│   ├── test_agentic.py     tests of agentic.py, the hook and the installer
│   ├── test_definitions.py tests of the definitions: agents, rules, plugin, CI and documentation
│   ├── test_pipeline.py    tests of the Python engine and of its parity with the workflow
│   ├── test_releases.py    the checks every release shares, once: the notes' order, no version in the docs or a stale pin
│   └── test_workflow.mjs   tests of the workflow logic with simulated agents
├── settings.json           hooks (guardrails, waiting notice) + permissions
├── agentic.json            timeout_s · command_timeout_s · auth · max_fix_cycles
├── agentic-install.json    version and file fingerprints, when installed by the plugin
└── state/                  (ignored by git)
    ├── ledger.md           readable state, with each agent's tokens and cost
    ├── waiting.json        agents waiting for your permission or answer (shown first by status)
    ├── briefs/<ID>.md      the slice of architecture.md each WP and the test-author read
    ├── usage.jsonl         tokens (input, cache_read, cache_write) and cost of every agent (fallback mode)
    │                       (the workflow's usage goes into runs/workflow-result.json: save-result --run)
    ├── runs/<ID>.json      each agent's report
    ├── runs/<ID>.fix-N.diff  what a package changed in its fix attempt N, for the next one
    ├── pipeline.json       waves finished by run-pipeline, for --resume
    ├── snapshot-*.json     fingerprints for the ownership check
    └── tree-*.txt          git tree before each stage, to diff a fix attempt
architecture.md             the current contract
docs/architecture/          approved designs + decision index
docs/CODEMAP.md             code map, generated (with a docs section)
acceptance/  qa/            acceptance and QA tests
.claude-plugin/  plugin/    template only: the plugin that installs everything above
```

## 8. Glossary

- **Work package (WP):** a unit of work with its own files, assigned to one implementer.
- **Wave:** a group of packages that run in parallel. A wave depends only on earlier waves.
- **AC-NNN:** an observable acceptance criterion, with its "must not" and its automatic check.
- **Wave 0:** the test-author turns the criteria into tests before any code exists.
- **`acs`:** the criteria a work package answers for, in the manifest. With them (and with the file paths a failure mentions, also when the tool printed one relative to the folder the tool ran in, quoted or with `./` before it, and exactly one file of the repository ends with it), `verify` names the packages behind a failure (`suspects`), which go to a fix cycle instead of stopping the run.
- **Acceptance lint:** when the plan has `verify.lint`, `agentic.py at-lint` runs it at the wave-0 close and its lines that name an acceptance file this run wrote join the auditor's findings (missing-symbol errors such as `undefined` or `typecheck` are left out: at wave 0 the code does not exist yet), so the test-author's revision fixes them before any package starts. At verification, a lint line that names an acceptance file goes to the test-author's repair of old tests (`at_suspects`), and a failing lint or security phase no longer skips the phases after it. When a package is a suspect in the same verification, the lint and security findings in acceptance files go to the test-author, and those in QA's files to QA, before the package's fix cycle, once per run each and only while the budget still pays for the cycle. A missing symbol is left to the package, and a test that fails waits for the verification after the fix.
- **Test audit:** after wave 0, the test-auditor looks for tests that would pass against an empty or trivial implementation. A critical or high finding sends the test-author back once; a finding still open after that revision goes to `pending` as `needs validation` (kind `weak test`, with the auditor's evidence and how to check it) and the run goes on, since the auditor can be wrong too. A test double with branches must have each branch exercised with the real call's shape (the arity and argument order of the production call site or section 6): a branch only a shape no caller sends reaches is a high finding.
- **The gatekeeper's answers:** `/implement` passes the project root in the workflow's args, and every gate runs `cd "<root>" && python3 .claude/bin/agentic.py …`, so a `cd` elsewhere never breaks a run. Each `seq` of several commands, and each of `verify`, `baseline`, `after-wave` and `at-lint` alone, carries `--tag N` and saves its answer with the run id in `runs/seq.json`. `seq` ends with 0 once it answered, and its JSON says how each step ended: Claude Code cuts the middle of what a failed command prints beyond about 10000 characters, so a long red answer used to be lost. When the gatekeeper's copy has no readable JSON, the workflow asks for the saved one, shorter (`agentic.py seq-result --tag N`), and then with only what decides and a few failing lines (`agentic.py seq-result --tag N --brief`). If neither can be read, or it is not this call's, the stop says so (exit code, reply size, where the whole answer is). The hook (`gate_guard.py`) refuses an agent's second identical `seq`, `open-stage`, `close-stage`, `verify` or `baseline`, and a relative `agentic.py` run from a directory that does not hold it.
- **Callers:** before the review, `agentic.py callers` lists, for every public symbol defined in a changed file (the code map's regexes), the lines of tracked code outside the diff that use it as a whole word, tests included (at most 10 per symbol, 80 in total, with a `truncated` flag). The list travels in the reviewer's prompt: a caller the change breaks is a finding on the package that owns the change, even though the caller's file was not touched. The step rides the `verify + open-stage review` gatekeeper call and never fails. Its printed answer fits 6000 characters: the whole list goes to `.claude/state/runs/callers.json`, and a cut list tells the reviewer to read it there. Every `seq` call writes its whole answer to `.claude/state/runs/seq.json` and prints at most 24000 characters, keeping each step's last JSON line whole, so a verdict never gets lost to the tool's output limit.
- **Finding:** what the reviewer and QA report, in four parts: the problem, the concrete case (`evidence` or `repro`), the smallest `fix` and what happens `if_skipped`. Both judges share severity anchors; no concrete case, no finding.
- **Scoped tests (`scoped_tests`):** an optional manifest command with `{files}`; the fix cycles that follow a failed verification verify only what they touched (`verify --scope`), and a full verify confirms every green.
- **Scoped until final (`scoped_until_final`):** an optional manifest switch for projects whose full verify is slow. After any fix, a scoped verify of the fixed packages and of those that depend on them is enough to go on; QA leaves the whole suite alone; and one full verify runs over the final tree before the run can end `OK`. If it fails, its defects go to a fix cycle like any other. A run that ends `REVIEW` with work left does not run it and says so in `detail`. `verifications` in the result counts both kinds.
- **Verification guides:** the manifest's `qa.guides`, Markdown files with numbered manual checks. QA's full pass is told to follow them and reports each step in `guide_steps`, with its evidence; a step not run, without evidence, or failed without a defect becomes a `needs validation` item.
- **Needs validation:** a claim the code alone cannot settle, from the reviewer or QA: a deployment or provider setting the repo does not contain (`external`), or code the diff does not touch (`unchanged_code`). It names the missing fact and how to check it, carries no severity, goes to the result's `pending` list and never blocks: you check the fact.
- **`not_checked`:** what each agent did not check, skipped, or sees as a risk, in its report; the result lists them per agent call and `/implement` shows them.
- **Stop gate:** before an implementer's `DONE` or `DONE_WITH_CONCERNS` report is accepted, the hook runs the acceptance tests of this run (the manifest's `acceptance.files_command` over the acceptance files wave 0 wrote; the whole `command` when the manifest has no such field). If a failure is the package's own (its files mentioned, or a criterion only it owns), the report is refused with the failing lines and the agent keeps working in the same context: twice at most per package and stage (`.claude/state/gate.json`, reset when the stage opens). It cannot run a `Stop` or `SubagentStop` hook: a structured answer is already delivered when those fire. It fails open on its own errors. A package that changed no file of its own since its stage opened is let through without running anything (a fix attempt with nothing new to judge); the next verification runs the suite. The acceptance files this run wrote are kept with the run id `pipeline-plan` writes at the start of each run, so a plan revised during the run keeps them, and so does a relaunch under a plan with the same title: the gate stays scoped. With `acceptance.build` in the manifest (`outputs` and `sources`), a build output older than its newest source, or missing, is refused before any test runs: `agentic.py acceptance` prints `STALE BUILD: ...` and does not run, and the gate refuses the report with that line and a text that says to run the build, counted as a denial. When `acceptance.build.by` names the package that builds the output, the hook refuses `verify.build` to the builder's peers and to earlier waves (later waves may rebuild a stale output, until the flow does it itself), and the line names the builder and its wave, and a package of an earlier wave, or another package of the builder's wave, is let through without running acceptance: it cannot read the output yet. That changes once the builder's wave has closed, as in a fix wave: when git ignores the output, `agentic.py acceptance` runs `verify.build` itself on a stale output and then the tests, one package's build at a time (`.claude/state/build.lock`), and the hook refuses the build typed by a package. What the build writes in the builder's own files, such as generated sources, is recorded with its hash, and the close of the stage takes such a file for the build's while it holds just that, and lists it; anything else written there is outside ownership, as before. A build that fails or is cut leaves the output stale (`.claude/state/build.json`), a red read while another package built is run again once, the gate does not judge one, and a stored result is reused only over the output it was read with. `close-stage` prints `GATE: WP-01=1 WP-02=0` (and `GATE: AT=1` or `QA=2` for a zone refused at least once) and the result keeps `gate_denials`, zones included. The same gate holds the test-author and QA to the quality limits of the files of their own zone: a finished report is refused, with the lines over a limit, while one of those files is over it (the same two denials at most).
- **Implementer statuses:** `DONE`; `DONE_WITH_CONCERNS` (done; each concern is a `pending` item of type `concern`, with no severity, and goes to the reviewer, who may confirm it as a finding); `NEEDS_CONTEXT` (the brief lacked a decision: one more call with the whole `architecture.md`, then a blocker; in a fix cycle, a blocker at once); `BLOCKED` (what `BLOCKER` was: the document contradicts itself, a contract does not match, a guardrail stops the work). The test-author and the doc-updater keep `DONE`/`BLOCKER`. The Spec reviewer returns a verdict for each concern, by its id, in `concern_verdicts`: `confirmed` (also a finding) or `dismissed` with evidence (a `file:line` or a command and its output); a concern without one becomes a `needs validation` item of kind `concern` for a person.
- **Acceptance repair (`acceptance_repairs`):** an implementer whose package is done but whose acceptance tests themselves fail (an error inside a test or its doubles) reports `BLOCKED` with `blocker.in: "acceptance"`. When an implement wave fails to close because of such reports, the flow reopens the acceptance stage, runs the test-author with the blockers, closes it, and relaunches only the blocked packages. Once per wave, the test-author fixing only the tests the blockers name, never after writes outside ownership, and only when the budget pays for it and the rest of the run. With another package of the wave not done for another reason, the repair and those relaunches still run, and the wave then stops naming the packages still open; with a missing report nothing is repaired. In a fix cycle the blocked packages close as done and wait: after the cycle's last wave the test-author repairs their tests, once, and no package is relaunched, since the verification that follows every fix, and the re-review, say what is left. `acceptance_repairs` records it, with its `fix_cycle` when it was one.
- **Test-file repair (`test_file_repairs`):** a confirmed review finding (Standards or Spec) on a file of the acceptance zone that no package owns no longer ends the run as a `no WP` item. Right after the review, once per run and only when the budget pays for it, the flow reopens the acceptance stage and the test-author fixes those findings; the stage closes only with the whole acceptance suite green (its diff is written to `runs/AT.fix-1.diff`), a clean-context re-review checks each finding against that diff, and QA's stage is reopened so QA judges the repaired tests. A finding the re-review does not mark `ADDRESSED`, or one the test-author could not fix, stays a `no WP` pending item; a fix that does not pass the close stops the run. Without an acceptance command there is no acceptance zone and nothing changes.
- **Bounded verify answers:** `verify` and `baseline` write their whole JSON to `.claude/state/runs/verify.json` and `runs/baseline-full.json`, and print a version that fits `PRINT_MAX_CHARS` (12000), because the workflow only receives the gatekeeper's Bash answer, which Claude Code cuts beyond its limit. They trim phase tails, then suspects' lines, then long strings, and mark the answer `trimmed` with the `full` path; the failing lines QA's triage reads are never shortened. `save-result` accepts any path that resolves to `.agentic-result.json`, and saves the `result` of the Workflow tool's wrapper, with its `summary` and `agentCount` under `workflow`.
- **Tests of an earlier cycle:** a `tests` or `acceptance` phase that fails naming a test that was in `HEAD`, of no package and of no zone of this plan, gets one repair per run: `verify` lists it in `at_suspects.old`, `agentic.py open-stage acceptance --old` opens only those files to the test-author, and the stage's close shuts them. It may change such a test only where the plan changed what it reads; otherwise it answers `BLOCKER` and the stop names the file. Each one it changed is a pending `changed test`, for a person to look at. More than five at once are taken as a broken change and get no repair.
- **Check between waves (`after-wave N`):** the close of a wave judges ownership and states, and compiles nothing. So before each wave but the first, also in a relaunch, the flow runs `build`, `types` and `lint` of `verify` and, with `scoped_tests`, the tests of the packages of the waves already closed, against the baseline. Lines that name only the acceptance tests, QA's or a later wave's files do not count: that code may not be written yet. When a finding is in a file of a closed wave's package, its owners get it in a fix cycle, with the same limit of attempts as after a verification, and the next wave opens when the check passes; when nobody can fix it, the run stops at that wave. A red phase with no such finding, or with a form the flow does not know, does not stop the run: the final verification judges it. `wave_checks` in the result has each answer (`blocking`; `noted`, what failed and names nobody; `unchecked`, what was cut by time or could not run). A plan with one wave, or with none of those commands, has no check. Notes, warnings and, in `lint`, code that nobody uses yet do not count either.
- **What a stopped verification left out:** `verify` stops at the first red phase of build, types and tests, which is cheaper when a fix follows. When the run is going to end there instead, `agentic.py verify --rest` runs the later phases once, and the result lists them in `verification_rest` and in its `detail`, so the next run does not find them one by one. Nothing runs after a failed build or a phase cut by time.
- **Security phase (`verify.security`):** an optional static analyser or dependency audit, measured at the baseline and compared like any phase: a finding that already existed is pre-existing, a new one is a regression for the package that owns the file it names. When security is the only red phase and nobody settles it (no owner, or a package that answers `BLOCKED`), the run goes on to the review and QA and ends `REVIEW`, never `OK`, with a pending `security finding`: the rule, the file and the line, and the package's reason. A false positive goes to the scanner's own ignore list, by a person: the hook refuses the marks that silence a scanner (`gitleaks:allow`, `nosec`...) and entries in its ignore list; code that moves keeps its mark. Only the facts of the scanner's output are kept (files, lines, rules, advisories), never its text, which may print the secret: run the command by hand to read it whole. Its findings are the lines that name a file (the `:line:col` after it ignored, so a finding that moved is the same) or an advisory id (`CVE-`, `GHSA-`, `RUSTSEC-`, `GO-`, `PYSEC-`); timestamps and totals are not findings, and one more of the same kind in the same file is a new one. A run's code is not committed, so a scanner that reads git (`gitleaks git`) passes without seeing it, and some end without an error when they find a secret (`trufflehog` without `--fail`, `detect-secrets scan`); one on the root also reads `.claude/state`, whose diffs keep the lines that a fix removed (with code in several folders, leave `.claude` out in `.gitleaks.toml`). `validate` warns of all three and names a command to use. Each language's rules file names its usual tool, and `/architect` proposes it.
- **Shortcut markers and the debt ledger:** a shortcut taken on purpose is marked in a comment as `shortcut: <limit>, <when to upgrade>`; `agentic.py debt` lists the markers in the code as a ledger and exits 3 when one lacks either part, and the close of a stage refuses a new marker without both parts.
- **Plan shape (`validate` warnings):** a fix plan starts from a `Reproduction:` line (the command that shows the symptom, already run, with its output) and lists 3-5 falsifiable hypotheses; packages that share a wave come with a `Conflict scan` annex (one row per pair sharing a contract, one per package's tests against its code, each with its ruling); a large plan designs each contested contract twice and says which won. `validate` warns when one is missing, never blocks.
- **The pins scan:** when it checks references (the architect's and the plan reviewer's runs), `validate` reads every test of the repository (`TEST_PATH_RE`, or the acceptance and QA zones) for each non-code file a package changes, by its path or, when the name is unique outside `.claude/`, by its name, and for each old value in `pins.literals`. A hit in a test no package owns is an error unless `pins.untouched` declares it with a reason: an old test that pins what the cycle changes stops a run otherwise. Code files are left out: a test that runs or imports a module is not a pin. So are tests that are not in `HEAD`, such as the acceptance tests a relaunched cycle's wave 0 wrote: a test this cycle created pins no old value.
- **Run history and `stats`:** every saved result (`save-result`, and the fallback's) carries `flow_version`, `run_id` (the Workflow tool's `wf_…`, else the flow's own run id) and `stop_class`: `flow`, `environment`, `project` or `unknown`, from a fixed table of the engines' stop texts (a `REVIEW` with no `failed_stage` is `project`; anything the table does not know stays `unknown`). Each run appends one line to `.claude/state/runs/history.jsonl`, and `agentic.py stats` prints the runs. Each line also keeps the stop's `detail` (cut to 500 characters), and the run's whole result is kept as `.claude/state/runs/results/<run_id>.json` (the newest 30), so an earlier run's stop can be read after later runs; the plans (a cycle is its `architecture.md`), `first_run_ok_rate` and the stops by class and by version.
- **Feedback report:** every saved run, green, stopped or failed, leaves `.claude/state/feedback/<run id>.json` (the newest 30): the flow's version, the system, the plan's languages, how the run ended, a fixed code for its stop (`stop_code`) and its `kind` (stage, code and failing phases), what each mechanism of the flow did, `why` it was blocked (what each package said and about whose file, what the last close of a stage refused, how a gatekeeper's answer was lost), and the time and tokens by step, by kind of command and by agent. Only numbers and words of a closed list get in: no name, path, command, test, message, date or id of the project, and a report that holds anything else is not written. `previous` says how the run before ended, `unfinished` when it saved nothing, and whether the plan changed since. `agentic.py feedback [--json]` shows the last one. It stays on the machine, in a folder git ignores: nothing is sent by the flow. After a stop, and once the person allowed it, `/implement` shows a rounded version and a link to a public issue already filled in, which the person submits or not (`feedback --offer`); a workflow with no AI checks what arrives. See [Report a run that stopped](how-to/feedback.md). Every release also carries its known problems (`.claude/workflows/known-problems.json`: kind of stop, issue, status, fixed version), which `feedback`, the offer, `feedback --check` and an upgrade compare with a report to say that a cause of a stop is known or fixed.
- **Usage in workflow mode:** `save-result --run wf_…` also appends each agent's usage (agent, label, model, tokens, turns) to `.claude/state/usage.jsonl` with the run id, once per run; for a run stopped without a result, `agentic.py usage --run wf_…` does the same from Claude Code's files. `stats` sums the tokens per run (`usage_by_run`). QA's `gaps` carry the evidence QA checked (a `file:line` or a command); the receipt lists the gaps without it under `qa_gaps_unverified`, as claims a person checks before trusting.
- **Run receipt and `/retro`:** `agentic.py receipt` prints a short summary of a finished run from `workflow-result.json` alone, with no model: goal, result, changed files (those every close of a stage saw, with a line for what the record cannot list), what was verified and what was not, risks, the items that need approval, and metrics (agent calls, fix cycles, verifications, accepted packages and tokens per accepted package). `/implement` shows it first. `/retro` hands the receipt to four analysts (cost and time, repeated work, stumbles, plan adherence), writes `docs/retro/<date>-<slug>.md` with findings that cite `path:line`, and proposes five changes at most: each needs a cost the run recorded and a cause that is still there (something rare and severe needs no cost figure), and takes the first remedy that works of remove, check, link and instruct. What is left out is listed with its reason. To run that evaluation every night on its own, see [the nightly routine](how-to/nightly-routine.md).
- **Flaky browser tests (`retry`):** with the manifest's optional `retry` (`pattern` over a failing test's name, `command` with `{tests}`), a verify phase that fails, whose report was read and whose failing tests all match the pattern, is rerun once with only those tests. A pass marks the phase `flaky` in the verify result and the run goes on; a failed retry is recorded and the phase stays failed. Without `pattern`, a failure no package owns (by name, file, message or position) is rerun the same way, the acceptance phase too when `reports.acceptance` is declared: a test that passes when rerun alone is `flaky`, and both engines list it for a person as a `flaky test` pending item that does not turn the result to `REVIEW`. The test-author rehearses browser tests against the code in wave 0, to catch selectors and races early.
- **Red tests:** an implementation defect with a test QA left red goes to its package for a fix even when it is minor, once per run, when the budget pays for it and the tests have a report (`reports.tests`); one of kind `design` is for a person. Each test QA leaves red on purpose (`red_tests`) becomes a blocking `red test` pending item with its defect, package and severity, so the run ends `REVIEW`, never `OK`, while a test it created stays red; the person fixes the defect or decides to keep the test. When nothing else keeps the run from `OK`, the full verification it still owes runs all the same; if it fails only on those tests, `verify --rest` runs what they cut and the detail says what it gave.
- **Flaky claims (`flaky_claims`):** a package in a fix cycle whose failing test is not its code (the test passes when run alone at least 3 times and fails only under load or with the whole suite) returns `BLOCKED` with `blocker.in: "flaky"`, the tests in `missing` and the commands it ran in `options`. The fix stage closes as done, the run records the claim and a blocking `flaky test` pending item for a person, and the package gets no further fix attempt in this run. A claim without evidence, or outside a fix, stays a blocker.
- **Tests never run:** after a full verify that passes, the new test files whose tests no report of `verify.tests` or of the acceptance command names become a pending item that does not block. It needs a readable report for each command, with one case per test.
- **Failed verifications (`verification_failures`):** every verification that failed during a run, with its blocking phases, the packages it suspects and the failing lines (a quality failure in the acceptance tests or in QA's tests belongs to no package: `verify` lists those files in `zone_suspects`), kept in the result even when a later verification passes or the run stops. Every phase that blocks lists its `failing_lines` (at most 10), and a fix receives a regression's `new_failures`, else those lines, else the end of the output, as its evidence. Without a test report, a Pester `Describing` or `Context` header counts only when a failing test follows it in its block. A fix cycle that verification triggered keeps its reason; the bench counts them per session. It also records, from the result's `review` block (the last review of the run), how many callers the reviewer received (`review_callers`, empty for results without a `callers` key) and how many findings it confirmed and refuted (`review_confirmed`, `review_refuted`); `bench.py ab` compares the first two.
- **Fix attempt:** at most 2 per work package. From the second one on, the agent receives the defects the first attempt was given and the diff of what it changed (`runs/<ID>.fix-N.diff`, where N is the attempt number in this run, whatever earlier runs left in the ledger), so it does not repeat the same fix.
- **Outside zone (`outside zone`):** QA reported owned implementation defects but its stage also changed files outside its zone. The files become a pending item of type `outside zone` with their paths, for a person to move or delete, and the fix cycle runs anyway; any other close failure (git state moved, no hook call, content not allowed) still stops the run, and so does a misplaced file when QA reported nothing to fix.
- **QA blocked by the environment:** a QA `BLOCKER` with `blocker_kind: environment` (a command refused, a tool missing) is no verdict on the code. Each command in its `not_run` becomes a `needs validation` pending item of kind `qa not run`, the run's `detail` says QA did not run, the result stays `REVIEW`, and the next QA pass after a fix is a full one, never `kept`.
- **PowerShell rules:** `validate` rejects a `powershell`/`pwsh` prefix rule that runs inline code (`-Command`, `-EncodedCommand`, no `-File` first) and a shell named alone; a verify command with `-Command` is allowed only exactly. Use a runner script with `-File` (`.claude/rules-library/powershell.md`).
- **`seq`:** `agentic.py seq a + b + c`, several of the workflow's commands in one gatekeeper call, stopping at the first that fails.
- **Manifest:** the `json wp-manifest` block in `architecture.md`, read by every guardrail.
- **Brief:** the slice of `architecture.md` one agent needs, cut by headings with no model (`agentic.py briefs`, `.claude/state/briefs/<ID>.md`). An implementer gets the shared sections, its own criteria and its own package; the test-author gets the criteria and contracts. The judges (reviewer, QA, verifier) read the whole document. A plan without the `#### WP-NN` and `- AC-NNN` headings falls back to the whole document.
- **Ledger:** `.claude/state/ledger.md`, the state of agents and stages, written by the script, not by the model. It is the plan's: under a plan with another title `agentic.py status` starts empty, usage included, and a plan amended under the same title keeps it, so a relaunch still knows which packages are done. The entries of the plan before are set aside, and come back with its title. An agent of an earlier plan that still runs is shown only under "Quiet agents", when it is quiet, but `agentic.py stop` ends it and an install waits for it.
- **Ownership check (`check-wave`):** a comparison of file fingerprints before and after a stage, to catch writes outside a zone.
- **Baseline:** build, types, lint, tests and security before any change (`.claude/state/baseline.json`). When verifying, a phase that passed and now fails is a **regression** (blocks). A phase that already failed is compared failure by failure: the lines that name a failure (`FAIL`, `FAILED`, `error`, `✕`…), without durations or memory addresses. A line that was not there at baseline is a **regression**, blamed only on what it mentions; the same failures are a **pre-existing failure** (reported, never blamed on a package). A baseline saved before 1.1.4 has no failure lines and is compared phase by phase.
- **Wave reach:** `validate` refuses a criterion that names, in backticks, a file of a package in a later wave than every package that answers for it, since its owner cannot pass it before that wave, unless the manifest's `reach` declares it with how its test tolerates the missing file. A plan whose `flow_version` predates this rule, or that has none, only gets a warning.
- **Review diffs:** when the review stage opens, `open-stage review` writes each package's diff against the commit the run began from (kept when the baseline runs, so a relaunch with a start wave on committed work still shows that work; `HEAD` when it is not known; new files included) to `.claude/state/runs/review/<WP>.diff` and lists them with their line counts in `.claude/state/runs/review/index.json`. Both reviewers read those files in parts with the Read tool instead of `git diff`, whose long output is cut, and report the files they read whole in `diffs_read`; the result keeps them under `review.diffs_read`, and the receipt lists, per axis, the package diffs that went unread (`review_unread`). `open-stage review` also returns that list as `diffs`. An axis that left one of them out of `diffs_read` (a path listed absolute or as `./` counts) is sent once more, with its first prompt, to read just those diffs, and its findings are merged before the verifiers run; a diff still unread after that is a high pending item (`review unread`), so the run never ends `OK` with an unread diff. The output cut never applies to a reviewer's `git diff`, `git show` or `cat` of a `.diff` file.
- **A change in another package (`in: "package"`):** in an implementation wave, a package that cannot finish without a change in a file of a package that already finished (of an earlier wave, or a sibling that is done) answers `BLOCKED` with `in: "package"`, the file and the change. Once per wave, and when that is all that blocks it, the owners make the change in a fix cycle, the check between waves judges it when the plan has one, and only the packages that asked run again. The result records it in `handed_over`, with its `wave`. A blocker without that mark, on a file of nobody or of a package that has not finished, an owner that does not make the change or is at its fix limit, and a package blocked again stop the run, and the detail says what was asked and of whom.
- **Handed over (`handed_over`):** a confirmed finding that touches files of several packages is split by the files its `fix` names (those of its evidence when the fix names none). In a fix wave, a package that answers `BLOCKED` to such a part, when a sibling part is with another package, does not stop the run: the reviewer decides later whether the part is settled. A part left open and alone goes back to its package, and becomes a `blocked fix` when it is blocked again.
- **Blocked fix (`blocked fix`):** a finding a package could not fix from its own files, in a fix wave: it answered `BLOCKED` and said what it needs (a file no package owns, or files of several owners). The run goes on without launching that package again while the finding is open; the finding is pending with the package's reason (`blocker`) unless the re-review calls it addressed, and a person decides who changes what. A blocker with no reason, a missing report, `NEEDS_CONTEXT` and a write outside ownership still stop the fix wave. A confirmed finding on a file no package owns, whose fix and evidence name no package's file either, is a `no WP` item from the start (unless the list of callers was cut, since the file may be one of them), and one whose fix names a package's file goes to that package.
- **Split review:** when the package diffs pass 4 packages or 1500 lines, each axis runs one call per group of packages, in parallel. Each group gets only its diffs and its packages' concerns, reads again what it left unread, and the reports merge as one per axis. The first group also reviews the changed files no package owns. `max_agent_calls` counts these calls by packages; when long diffs would split a review past the budget, groups are joined.
- **Failure-path trace:** `open-stage review` counts, per package diff, the added lines that call out of the process (`reads`). The Spec reviewer returns a verdict per external read in `failure_paths`, kept in `review.failure_paths`. When there are such lines and no verdict, a `failure paths not recorded` item goes to `pending`; it never blocks.
- **Unowned failure paths:** when a runner report's failing test belongs to no package (no package's file or criterion in its name), the relative paths named anywhere in its failure text, not only in the message's first line, join its scan as `at <path>` lines, so the package that owns them is the suspect.
- **Shared judge texts:** four sections are the same in two agents: the severity anchors and "needs validation" in the reviewer and QA, the re-review and the review split by package in the two reviewers. They are written once, in `.claude/shared/judges.md`, with what differs between the agents; `python3 .claude/shared/shared_texts.py` writes them into the agents, and a test runs its `--check`, which fails when an agent differs from the source. A project gets the agents already written, not the source.
- **Shared compilation units:** `validate` warns when two packages of one wave own files of the same compilation unit (a Go package's folder, the nearest `tsconfig.json`, `Cargo.toml` or `.csproj`): a compile error in one blocks the other's checks. An implementer that meets a sibling's compile error in such a unit lists it in `not_checked` instead of blocking.
- **Lint phase and ports:** `validate` warns when the repository configures a linter (`.golangci.yml`, an ESLint, Ruff, Flake8, RuboCop, SwiftLint, Clippy, detekt, PHP_CodeSniffer or PSScriptAnalyzer config) and `verify.lint` is empty, quoting the linter's command from a CI file (`.gitlab-ci.yml`, `.github/workflows/`, …) when one runs it, so the flow's verdict can match the pipeline's. It also warns when a package that owns one new test file and nothing else mirrors a file over the line limit: when the package ports that file whole, it cannot split it under the limit.
- **Secret scanner:** `validate` warns when CI runs a secret scanner (gitleaks, trufflehog, ggshield, detect-secrets) and nothing in `verify` does: a secret would reach CI after a green run.
- **Unowned selectors:** `validate` warns when a criterion names, in backticks, a `data-*` attribute or an `#id` that at most three template files render and no package owns in time.
- **Toolchain in tests:** `validate` warns when a test file runs a toolchain the repository carries (a repo-relative program the manifest's `verify`, `acceptance` or `allow_bash` commands call, named by its path, that exists here and git does not track) by its fixed path, whole or as its parts quoted in a row: that binary exists on the system that ran the cycle and may not on CI's. The toolchain may be named in the package, acceptance or QA `allow_bash`. The test-author's rules and the common rules every agent gets say to resolve tools as the production code does, from `PATH` or an environment variable.
- **Patterns to mirror (`mirror`):** `file:lines` references to existing code that each package must imitate. `validate` checks that they exist, as it checks the `file:lines` of section 4b's `read` rows; a run's stage commands and `pipeline-plan` check only their form, since the cycle edits those files. When `validate` runs again on a run that already edited them (`/implement` relaunched), a range that no longer fits a file with uncommitted changes is a warning, not an error; a missing file, or a wrong range on a clean file, still fails.
- **Validation scope:** when the plan has packages in more than one wave, `validate` warns about a package whose validation command (in backticks on its `Validation:` line) covers the whole module or project (`go vet ./...`, a bare `golangci-lint run`, `tsc`, `eslint .`, `cargo check` without `-p`): it cannot pass while another wave's files are missing or do not compile.
- **Plan review rounds:** before each plan review, `/architect` runs `agentic.py plan-round`; from round 2 it writes the diff of `architecture.md` since the last round (`.claude/state/plan-review/round-N.diff`) and the plan-reviewer checks those edited sentences first.
- **Docs checks:** after the docs stage, `docs-check` also runs `verify.lint` and the quality check when files of the docs zone changed, and keeps their lines that name those files (`checks`; the generated code map is left out). The doc-updater gets them once to fix; lines still failing after that are a high pending item, so documentation the project's checks reject never ends a run `OK`. It also runs the acceptance tests that name a changed docs file (by its path or its file name), through `files_command` when the manifest has one, and adds their failing lines as `acceptance: <line>`; the doc-updater fixes them once, like the other checks. When the docs stage does not run at the end of a run, `docs.skipped` says why, for example `blocking pending: review unread`.
- **Gatekeeper refusal:** a gatekeeper reply with exit 2 and no JSON line, not a missing script, means the command did not run. The workflow asks once more, saying that the command is a step of the user's relayed request; a second refusal stops as a lost call. The retry is in `environment_retries`.
- **Finished plans:** `validate --finished` checks a plan whose cycle already ran, such as the one left in a repo after an update. Its shape still fails the check; what points at the tree the cycle changed (mirrors, section 4b's ranges, pins, reach) only warns, prefixed `finished plan:`. The installer's check after an install or update uses it and counts those warnings on its `validate: OK` line, naming the first. `agentic.py update [DIR]`, run from a clone of the flow at the version wanted, installs and then runs `validate --finished` and `quality` in DIR with the installed flow; it commits nothing and exits 1 when a check fails.
- **Plan prose:** `validate` refuses a package that cites a section (`implements 6.7`, `section 6.7`, `§6.7`) with no `### 6.7` heading (a warning for a plan written before the rule), refuses a package that validates with a command the hook refuses in a wave (the whole `verify.tests` or acceptance command, or a build it must wait for) and says what to write, a warning outside its `Validation:` line and for a plan written before the rule, prints the ready-to-paste `reach` line for the wave-reach cases it finds (each with a `<write how ...>` placeholder reason it refuses until written), and warns when a criterion names an existing file that no zone owns.
- **Reused criterion numbers:** `validate` warns when a criterion number of the plan (`AC-NNN`) already appears in the repository's tests outside the plan's own files, since a failing old test with that number would be attributed to this plan's package, and names the first free number.
- **Human gates:** approving the design and approving the commit. Nothing crosses a gate without you.
- **Native workflow:** a Claude Code script (`.claude/workflows/`) that orchestrates subagents deterministically, in the background. Here, `agentic-implement`.
- **gatekeeper:** the agent that runs `agentic.py`'s deterministic steps for the workflow, which has no shell.
- **Stack and rules:** the manifest's `stack` lists the project's languages. `rules-sync` installs the common rules and those languages' rules in `.claude/rules/agentic/`, The agents that write code (the implementer and the test-author) read them, whole, at the end of their brief, with the quality limits: `agentic.py briefs` writes them from disk, so no agent relays them. The judges (the Standards reviewer and QA) get them in their prompt: in the workflow, Claude Code already gives the common rules to every agent as project instructions, so only the language rules are printed, and their paths when the printed text does not arrive whole; the fallback mode prints them all. Precedence: `architecture.md`, the existing code, the project's own rules, then these.
- **Living documentation:** the last stage, only with accepted behaviour: an `OK` run, or a `REVIEW` run whose only blocking items left are reflex findings (style, such as width), where the doc-updater runs and the run stays `REVIEW`. The **codemap** (files and public symbols) is generated by `agentic.py` with no model and no date, so it only changes when the code does. The doc-updater updates what users read, and `docs-check` validates links, anchors and paths.
- **Plugin:** `agentic-flow`, with a single command, `/agentic-flow:init`, that installs or updates the flow in a repo without overwriting your changes.

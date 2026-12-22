# Architecture: the flow's own descriptions: eight contradictions, texts free of any project's or tool's name, two rules the fixes taught, and the tests that keep them so (agentic-flow 2.43.0)
Type: change · Size: standard

Executed by hand by the maintainer, tests first: each test of `test_cycle_zzl.py` fails on release/2.42 c8fd203, except those that guard what already works.

## 1. Goal
The texts that describe the agents, the flow and the tool keep what the fixes taught and lose what belongs to the project that taught it. "Agnostic" means of project and of programming language, not of model or of Claude Code (the user's decision). It comes from the research report "Descripciones agnósticas del flow" and from the code review of 2.42.0. Two facts drive it: the engine asks the test-author for a status its schema refuses, and since 2.42.0 a finding is split by the files its `fix` names, which no judge is told.

## 2. Scope

### Included
- Eight texts that contradict the code or each other (AC-001), and a test that compares the statuses each text names with the agent's schema (AC-002).
- The names of tools, languages and incidents in the agents and the common rules (AC-003), with a test that finds new ones.
- The descriptions of the tool, the two commands, the workflow and the ten agents (AC-004).
- Two rules in the common rules; the judges' `fix` names files (AC-005).
- Where a lesson goes: a short table for maintainers in `docs/how-to/plugin.md` (AC-006).

### Excluded (non-goals)
- The local feedback report (2.44.0) and sending it with permission (later).
- Functional severity anchors: they change what blocks, and false alarms must be measured first.
- The generic examples of `/architect` (its manifest, pytest, Pester): several tests need those words on one line. The guides, `onboarding.md` and the anecdotes of `how-it-works.md`.
- Sharing text between judges: tests require each copy today.
- The report's ninth contradiction ("five fixtures"): it is not one. Five of the six fixtures have results in `bench/RESULTS.md`.

## 3. Stack
Python 3.9+ standard library and `unittest`; Node 18+; Markdown.

## 4. Repository structure
```
.claude/agents/*.md                    WP-01  descriptions, neutral examples, statuses, fix
.claude/commands/architect.md          WP-01  description
.claude/commands/implement.md          WP-01  description, two internal references, at_test_repairs
.claude/rules-library/common.md        WP-01  one neutral example, two rules
.claude/workflows/pipeline-spec.json   WP-01  at_repair says BLOCKER
.claude/workflows/agentic-implement.js WP-01  the same; meta's description and the Review phase
.claude-plugin/plugin.json             WP-01  description, version 2.43.0
.claude-plugin/marketplace.json        WP-01  description
README.md                              WP-01  the opening; "each finding that blocks"
docs/how-it-works.md                   WP-01  the stale facts of section 6; the file tree
docs/how-to/README.md                  WP-01  Windows, rules delivery, REVIEW
docs/how-to/plugin.md                  WP-01  skills are copied; where a lesson goes
.claude/bin/upgrade_notes.py           WP-01  the notes of 2.43.0
.claude/flow-budget.json               WP-01  measured by test_lean
.claude/bin/test_cycle_zzl.py          AT
.claude/bin/test_cycle_y.py            maintainer (outside the run)  BLOCKER in the repair of old tests
.claude/bin/conformance.json           maintainer (outside the run)  the same in its scenario
.claude/flow-history.json              maintainer (last commit)
docs/architecture/0100-agnostic-texts.md   maintainer (archive copy), with its row in docs/architecture/README.md
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| The test-author's schema admits DONE and BLOCKER only | `.claude/workflows/agentic-implement.js:48-52` | the spec's `schemas.test-author` is the same | read |
| The repair prompt asks for BLOCKED | `.claude/workflows/agentic-implement.js:1353-1360` | the spec's `prompts.at_repair` is the same text; test_pipeline compares the prompts | read |
| The engine treats any status but DONE as blocked there | `.claude/workflows/agentic-implement.js:1368-1374` | no code changes | read |
| Both agents that write get the rules in their brief, the judges in their prompt | `docs/how-it-works.md:468` | the guide says "every agent's prompt" | read |
| The gatekeeper calls of a run with two waves are 11 | `.claude/bin/test_workflow.mjs:376-379` | the document says 10 | read |
| What the tests pin in the agents | `.claude/bin/test_definitions.py:86-255` | descriptions only have to be non-empty | read |
| Test-author rules 9 and 10 repeat the common rules | `.claude/agents/test-author.md:27-28` | rule numbers and "never by a fixed repo-relative path" are pinned (`test_cycle_zza.py`), and a line with "background" and "stop" (`.claude/bin/test_release_claims.py:103-105`) | read |
| A test expects the repair of old tests to answer BLOCKED | `.claude/bin/test_cycle_y.py:97-103` | it and its scenario in `conformance.json` say BLOCKER from now on: the engines do not look at the word, but the schema refuses the old one | read |
| The budget | `.claude/bin/test_lean.py:44-72` | 15361 lines and 136519 bytes, both used up; agents, commands and rules count as bytes | read |
| Windows runs that did happen | `docs/roadmap/field-report-2026-11-powershell.md:1-3` | two cycles on a Windows repo | read |

## 5. Data model
None.

## 6. Contracts between modules

**Contradictions (AC-001).**

| # | Text | After |
|---|---|---|
| 1 | `test-author.md:37`, `at_repair` in both engines, `how-it-works.md:169`, `implement.md:86`: `BLOCKED` for a repair of old tests | `BLOCKER` |
| 2 | `verifier.md:17`: a "critical or high finding from the reviewer"; `README.md:17`, `how-it-works.md:131`, `:324`, `:340`, `docs/how-to/README.md:167` and the Review phase of `agentic-implement.js:10`: "serious"; the `verifier` prompt of both engines: "from the reviewer" | a finding that blocks, from either reviewer; the prompt says "this finding" |
| 3 | `how-it-works.md:84`: 10 calls instead of 13 (11 instead of 17); `:128`: verify and acceptance in one step | "needs 11 gatekeeper calls" (both comparisons and the figure with docs go: no test asserts them); verify, acceptance, and the rest as three calls |
| 4 | `docs/how-to/README.md:137`: the rules go in every agent's prompt | at the end of the brief of those that write, in the prompt of those that judge |
| 5 | `docs/how-to/README.md:150`: `REVISAR` | `REVIEW` |
| 6 | `plan-reviewer.md:31`: run `agentic.py stack`, with no Bash | compare with the repository's source files |
| 7 | `docs/how-to/README.md:44`: nobody has run `/implement` on Windows | Full runs on Windows are reported too: this field report (a link to `docs/roadmap/field-report-2026-11-powershell.md`) lists what they found. (instead of the second sentence, on the same line) |
| 8 | `how-it-works.md:332-399`: no `retro.md`, no skills, 21 modules missing; `docs/how-to/plugin.md:49`: no skills | added; one line of the tree says that the modules not listed describe themselves in their first line |

And the order of precedence: `implementer.md:24` and `standards-reviewer.md:20` name the project's own rules between the existing code and the generic rules, as `common.md:7-12`.

**The status check (AC-002).** `test_cycle_zzl.py` reads `pipeline-spec.json`. `STATUSES` is the union of every schema's `status` values. For each agent with a status, and for each prompt, the words of `STATUSES` in the text are within its schema's values, but for `ELSEWHERE = {("qa", "DONE")}` (it names the packages' state). `PROMPT_SCHEMA` maps each prompt key to its schema's name (`re_review` to `re-review`, the verifier's to none), and a prompt with no entry fails the test.

**The name check (AC-003).** `NAMES` is a list of regular expressions, one per name, this closed list: pytest, unittest, jest, vitest, mocha, Pester, PowerShell, Playwright, Selenium, JUnit, NUnit, ruff, mypy, eslint, tsc, golangci, cargo, gradle, maven, npm, pip, Django, adb, ssh, WinForms, ImportError, xfail, `except:`, `tempfile`, `__init__`, `.toBe(`, `assert True`, a None between backticks, `--vm`, get-state, `tools/go`, c11.xml and "not in roster"; searched in `.claude/agents/*.md` and `.claude/rules-library/common.md`. `ALLOWED` maps `(file, name)` to its reason, and is empty at the start. The debugging leftovers of `common.md` (`print`, `console.log`, `dbg!`) stay: three languages side by side are the general rule. `design 00NN` is searched in the commands too. A test checks that the search finds a name planted in a text.

**Neutral examples (AC-003):**

| Text | After |
|---|---|
| `reviewer.md:60` | (an empty handler, a fallback that hides the failure) |
| `reviewer.md:62`, `:101` | "another process, a device, the network, a file"; "not in roster" goes |
| `test-auditor.md:14` | a test that fails because the code is missing can still be worthless once it exists, for example one that only asserts that there is a result |
| `test-auditor.md:19` | nothing, an empty value, a constant |
| `test-auditor.md:24` | no assertion, one that is always true, a skipped or expected-to-fail test |
| `test-auditor.md:25` | (the test adds the two inputs itself, a constant compared with itself) |
| `test-auditor.md:28` | (it forbids an option the plan uses in some steps, or demands exactly one record where the criterion says one active record) |
| `test-auditor.md:31` | (it answers a call with four arguments when the client sends three) |
| `test-author.md:27` | 9. **Stop what a test starts.** Every background process a test starts is stopped in that test or its cleanup block, as the common rules say: left alive, it can stop the run. |
| `test-author.md:28` | 10. **Tools as production code finds them,** from `PATH` or an environment variable, never by a fixed repo-relative path (common rules, Tests). `validate` warns about such a test. |
| `common.md:48` | a toolchain the repository carries |
| `plan-reviewer.md:22`, `qa.md:39` | an entry point; (a test report, a log), temporary files that delete themselves |
| `implement.md:17`, `:31` | without "(design 00NN)" |

**Descriptions (AC-004).** Shape: what it does and on what; what it cannot do. None holds a colon and a space, which an unquoted YAML value cannot: a strict parser would drop the model and the tools too.

| Where | Text |
|---|---|
| `plugin.json` | Adds to your repo a Claude Code flow that takes an idea to verified code: Opus plans, a separate agent writes the acceptance tests first, Sonnet builds in parallel with each package limited to its own files, and the result is checked against a baseline, reviewed, tested and documented. It runs your project's own build and test commands. You approve the plan and the commit. |
| `marketplace.json` (top) | From an idea to verified code in Claude Code, with a plan you approve and tests the implementers cannot edit. |
| `README.md:4` | A Claude Code flow that turns an idea into verified code, judged by tests that the agents who write the code cannot edit. (and, after its second line: It costs more than asking directly: use it when a mistake costs more than the run. For a one-file change, just ask.) |
| `implement.md` | Takes an approved architecture.md to verified code with the native agentic-implement workflow (baseline, acceptance tests by an agent that does not implement, parallel packages that write only their own files, verification, review on two axes, QA, capped fixes and documentation). You approve the commit. If workflows are unavailable, uses the fallback mode. |
| `agentic-implement.js` meta | the same up to "documentation)." |
| `architect.md` | Turns a request into architecture.md, the only contract the other agents use. Classifies it, interviews you, confirms the model and writes the plan. An independent agent reviews it before you approve it. |
| `plan-reviewer` | Reviews architecture.md before the user approves it, seeing only the document and the repo. Looks for what would make an implementer fail or guess. Read-only. |
| `test-author` | Writes the acceptance tests from the plan's criteria and contracts, before any code exists. Implements nothing, and no implementer may edit its tests. |
| `test-auditor` | Audits the acceptance tests before any code exists, for those that a wrong or empty implementation would pass and those that a correct one would fail. Read-only. |
| `implementer` | Implements one work package of architecture.md against its contracts. Writes only that package's files and cannot change the acceptance tests. |
| `reviewer` | Reviews the integrated code on the Spec axis (contracts, criteria, correctness, security and the callers a change breaks). Read-only. The written rules belong to standards-reviewer. |
| `standards-reviewer` | Reviews the integrated code on the Standards axis (section 7 of the plan and the rules in its prompt). Each finding names the rule it breaks. Read-only. Correctness and security belong to reviewer. |
| `verifier` | Tries to refute one finding that would block the run, by reading the code. Without evidence against it, the finding stands. Read-only. |
| `qa` | Tests the integrated system beyond the acceptance criteria, in order of risk. Reports each defect with a concrete case. Writes only in its own test zone and never fixes production code. |
| `doc-updater` | Updates the project's documentation to match the code just accepted, at the end of /implement. Writes only in the plan's docs zone, and only what it can check in the code or the plan. |
| `gatekeeper` | Runs the agentic.py command the workflow asks for and returns its output and exit code unchanged. Decides and edits nothing. |

**Rules (AC-005).** In `common.md`, under "Errors and inputs" and "Before saying DONE":
> - **No answer is not an empty answer.** A read, a command or a check that failed, timed out or lacks the output it owes is returned and shown as that, never as "none found" or a pass. A quiet tool that exits 0 passed.
> - A problem you report (a concern, a blocker) names the file that must change, apart from those that only show it.

In `reviewer.md:32` and `standards-reviewer.md:33`, `fix` is "the smallest change that …, naming by its whole path each file it changes".

**Where a lesson goes (AC-006).** In `docs/how-to/plugin.md`, under "Publish a version", a `### Where a lesson goes` of at most 8 lines, its heading and blank lines included (the file has 152 of 160): put "the tool" in place of the name; if the sentence still helps, it is general and goes without the name to the common rules or the agent; if not, it goes to its language's rules, to the code or `doctor` when it is a runner's or a system's, or to the project's plan.

## 7. Conventions
Lines up to 120 characters in code; the engines' texts are identical. `how-it-works.md` names no version. `docs/how-to/README.md` stays at 260 lines, `plugin.md` within 160, `README.md` within 150. Prompt bytes do not rise; the code lines rise by the release notes only, with their why.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · The texts agree with the code
  - Expected: the eight texts and the precedence of section 6. The number of gatekeeper calls in how-it-works is the one test_workflow.mjs asserts. No agent without Bash is told to run `python3 .claude/bin/agentic.py` (naming a command is not asking for it). The tree of how-it-works names every command, agent and skill. `REVISAR` is in no agent, command, guide or README.
  - Must not: change what the engines do; name a flow version in how-it-works.
  - Check: `test_cycle_zzl.py`, `test_pipeline.py`, `test_workflow.mjs`.
  - WP: WP-01

- AC-002 · No text asks for a status the schema refuses
  - Expected: the status check passes, and it fails for a test-author text that asks for `BLOCKED`.
  - Must not: skip a prompt because nobody mapped it.
  - Check: `test_cycle_zzl.py`.
  - WP: WP-01

- AC-003 · General texts carry no project's or tool's name
  - Expected: the name check finds nothing in the agents and the common rules, and finds a planted one.
  - Must not: lose a general rule that stands beside an example; read the language packs, which are specific on purpose.
  - Check: `test_cycle_zzl.py`; the pins of `test_definitions.py`, `test_runner_reports.py`, `test_release_claims.py`, `test_cycle_zza.py`, `test_cycle_zzc.py` and `test_cycle_zze.py` stay green.
  - WP: WP-01

- AC-004 · Each description says what it does and what it cannot
  - Expected: the descriptions of section 6, word for word. The workflow's is the command's without its last two sentences.
  - Must not: hold a colon and a space in a frontmatter description; claim that the flow was tested in any language: every fixture and scenario of the bench is Python.
  - Check: `test_cycle_zzl.py`; `claude plugin validate --strict .` in CI.
  - WP: WP-01

- AC-005 · Two lessons reach the agents that write
  - Expected: both rules in `common.md`; `fix` names files by whole path in both reviewers.
  - Must not: raise the prompt bytes.
  - Check: `test_cycle_zzl.py`, `test_lean.py`.
  - WP: WP-01

- AC-006 · Where a lesson goes, and the release
  - Expected: the section in `plugin.md`; notes of 2.43.0 with their prefixes, the strongest `feat:`; `version-check` passes.
  - Must not: need a manual step in a repo that upgrades.
  - Check: `test_cycle_zzl.py`.
  - WP: WP-01

### Work packages

#### WP-01 · The descriptions
- Wave: 1. Files: section 4. ACs: AC-001 .. AC-006.
- Patterns to mirror: `.claude/bin/test_definitions.py:86-125` (frontmatter and pins), `.claude/bin/test_cycle_zzk.py:1-25` (header and FLOW_REPO_ONLY).
- Gotchas:
  - a test that reads the docs, the README or the plugin files needs `@FLOW_REPO_ONLY`;
  - `at_repair` changes in the spec and in the JS engine together, letter for letter;
  - some pins need several words on one line: keep each rule on its line;
  - `implementer.md` must not contain `BLOCKER`.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_cycle_zzl.py`, then the full verify.

```json wp-manifest
{
  "maintainer": true,
  "flow_version": "2.42.0",
  "stack": ["python", "typescript"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(node .claude/bin/test_workflow.mjs:*)"],
  "acceptance": {"files": [".claude/bin/test_cycle_zzl.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_zzl.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": [], "codemap": null},
  "pins": {"literals": ["REVISAR", "10 gatekeeper calls"], "untouched": [{"file": "acceptance/test_docs.py", "reason": "it checks headings, links and lengths, which stay; no old text is asserted"}, {"file": "qa/test_qa_docs.py", "reason": "it checks rows, links and status words, which stay"}, {"file": "bench/acceptance/test_acceptance_bench.py", "reason": "it reads the version from plugin.json"}, {"file": "bench/test_bench.py", "reason": "it writes a plugin.json of its own in a temporary folder"}, {"file": "bench/acceptance/test_acceptance_pricing.py", "reason": "it names the README of a fixture"}, {"file": "bench/acceptance/test_acceptance_quality.py", "reason": "it names the README of a fixture"}]},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [],
     "files": [".claude/agents/", ".claude/commands/architect.md", ".claude/commands/implement.md", ".claude/rules-library/common.md", ".claude/workflows/pipeline-spec.json", ".claude/workflows/agentic-implement.js", ".claude-plugin/plugin.json", ".claude-plugin/marketplace.json", "README.md", "docs/how-it-works.md", "docs/how-to/README.md", "docs/how-to/plugin.md", ".claude/bin/upgrade_notes.py", ".claude/flow-budget.json"],
     "acs": ["AC-001", "AC-002", "AC-003", "AC-004", "AC-005", "AC-006"], "mirror": [".claude/bin/test_definitions.py:86-125", ".claude/bin/test_cycle_zzk.py:1-25"]}
  ]
}
```

## 9. Test strategy
`test_cycle_zzl.py` first, then every suite, those of `bench` and `bench/acceptance` too, by hand. The judges' texts change, so the saved scenarios of `bench/scenarios` for the test-auditor, the plan-reviewer, both reviewers and the verifier run with the new definitions, three times each, when a real `claude` answers here. Three runs only catch a large break. If they cannot run, the report says so.

## 10. Decisions
| Decision | Discarded | Why |
|---|---|---|
| Texts and two rules now; the local report in 2.44.0 (user's choice) | One larger cycle | The report adds code and raises the budget of code lines. |
| Two of the report's four rules | The four | New prompt lines met 5 of 5 before and after in our own scenarios. These two close a real gap: the reviewer already blocks on the first, and the split already reads the files of the second. |
| Tests that compare a text with its source | Only correcting the texts | The fault of #324 and `BLOCKED`/`BLOCKER` are the same: one fact written twice. |
| The name check reads the agents and the common rules only | The commands and guides too | `/architect` teaches a manifest with a Python example, and tests need its words on one line. |
| 2.43.0 | 3.0.0 | MAJOR is a manual step for who upgrades (`docs/how-to/plugin.md:108-114`). There is none. |
| #245 is replaced: a local report now, sending with permission later (user's choice) | Local document only | Decided by the user on 2026-12-22; it binds the next cycles, not this one. |

## 11. Risks and open questions
- A list of names only finds the names it lists; the reviewer of a change still applies the table of AC-006.
- Neutral examples may be less vivid than the real ones: the scenarios of section 9 are the only measure, and they are small and in Python.
- 2.42.0 is not merged: this branch starts from it and is updated from `main` after the merge.
- Rollback: install 2.42.0.

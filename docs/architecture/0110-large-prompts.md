# Architecture: the two large prompts get shorter: `/architect` labels its example and leaves each tool's form to its language's rules, `/implement` presents the result in fewer words, and both are measured against their old text with real sessions (issue 352, lot 8; agentic-flow 2.46.0, lot 6 of 7)
Type: change · Size: standard

Executed by hand by the maintainer, tests first: each test of `test_cycle_zzu.py` and each new test of `bench/test_scenario.py` fails on release/2.46.0 at lot 5, except those that guard what already works. Written with Fable 5.2, the model the user chose for this delivery.

## 1. Goal
`/architect` and `/implement` are the two largest prompts of the flow. The first explains the manifest's fields with one runner's flags, one language's files and one repository's path, and its only example manifest is not labelled as an example, so a plan for another language tends to copy it. The second tells the launcher how to present a result with one long bullet per field, 11682 bytes of it. This lot labels the example, moves each tool's form to the rules file of its language, shortens the presentation without dropping a field, and measures both prompts against their old text with real sessions, since neither had a scenario.

## 2. Scope

### Included
- `.claude/commands/architect.md`: the example manifest is labelled; the fields name no runner, no linter and no repository path, except the rule for PowerShell of `allow_bash`.
- `.claude/rules-library/python.md`, `powershell.md`, `typescript.md`: the forms the architect named (a tests command that takes files, the report's flag, a retry command).
- `.claude/commands/implement.md`: section 3 in at most 11000 bytes (it had 11682), every field it names today still named.
- `bench/scenario.py`: a scenario can run a command of `.claude/commands/`, not only an agent; two scenarios, one per prompt; the paired runs.
- The budget, set to what is measured; the release note; one sentence of `docs/how-to/bench.md`.

### Excluded (non-goals)
- Changing what the manifest accepts, what `validate` checks or what a result holds.
- The forms of the eight other languages: nobody measured them, and the rule "no invented figures" holds for commands too.
- Sections 1, 2 and 4 of `/implement`; the interview, the gate and the review of `/architect`.
- The manifest fields' entries of `docs/how-it-works.md`.

## 3. Stack
Markdown; Python 3.9+ standard library and `unittest`; the `claude` CLI for the measurement (22 real sessions as planned, 40 at most).

## 4. Repository structure
```
.claude/commands/architect.md          WP-01
.claude/commands/implement.md          WP-01
.claude/rules-library/python.md        WP-01  two rows of its commands table
.claude/rules-library/powershell.md    WP-01  nothing new: it already holds its forms (checked by the test)
.claude/rules-library/typescript.md    WP-01  one row
.claude/bin/upgrade_notes.py           WP-01  one note of 2.46.0
.claude/flow-budget.json               WP-01  prompt_bytes and code_lines as measured, with the why
bench/scenario.py                      WP-02  command scenarios
bench/test_scenario.py                 WP-02  their tests, and the check of every saved scenario
bench/scenarios/implement-report/      WP-02  scenario.json, run/result.json, run/receipt.txt
bench/scenarios/architect-manifest/    WP-02  scenario.json, request.md
docs/how-to/bench.md                   WP-02  one sentence
.claude/bin/test_cycle_zzu.py          AT
docs/architecture/0110-large-prompts.md  maintainer (archive copy, with the measurement and the list "old text → new place"), with its row in docs/architecture/README.md
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| The example manifest | `.claude/commands/architect.md:196-212` | "At the end of section 8 goes the manifest"; a Python project, with nothing that says it is an example | read |
| The fields that name a tool | `.claude/commands/architect.md:220-229`, `.claude/commands/architect.md:238` | pytest in `files_command` and `scoped_tests`; a `-File` runner in `files_command` and `allow_bash`; a toolchain path; `*.exe` and other extensions in `ignore`; two runners' report flags in `reports`; a browser runner in `retry`; two configuration files in `config_edit` | read |
| The architect already reads the language's rules | `.claude/commands/architect.md:225` | for `security` it proposes "the tool its language's rules file names in its `security` row" | read |
| A pack's commands table | `.claude/rules-library/python.md:39-46`, `.claude/bin/test_definitions.py:336-347` | rows build, types, lint, tests in that order, then others; a test checks the first four | read |
| PowerShell's pack already holds its forms | `.claude/rules-library/powershell.md:33`, `.claude/rules-library/powershell.md:48-64` | the report's flags, the runner with `-File`, the `allow_bash` rule | read |
| What a test asks of the fields | `.claude/bin/test_definitions.py:283-287` | every manifest field appears in `/architect` between backticks or double quotes | read |
| The pins on `/architect` | `.claude/bin/test_cycle_h.py:102-104`, `.claude/bin/test_fix_routing.py:253-255`, `.claude/bin/test_cycle_p.py:96-99`, `.claude/bin/test_cycle_zj.py:116-118`, `.claude/bin/test_cycle_zb.py:104`, `.claude/bin/test_cycle_z.py:159`, `.claude/bin/test_faster_runs.py:429` | 24 test files read it. Many ask one line for words; among them: `*.exe` on the line of `ignore`; `-File` on the line of `allow_bash`; "security" and "propose" on the line of `verify`; "optional" and "acceptance" on the line of `retry`; "toolchain", "section 3" and `allow_bash` on one line; `acceptance.build`, "outputs" and "sources" on one line; `files_command` and `{files}` on one line. Of the names this plan removes, only those first two are asked for (checked by a search of the 24 files): both stay. The sweep of WP-01 runs the 24 files | read |
| Section 3 of `/implement` | `.claude/commands/implement.md:44-98` | the receipt first, then 37 bullets; 119 different names between backticks | read |
| The pins on `/implement` | `.claude/bin/test_cycle_zzn.py:361-364`, `.claude/bin/test_acceptance_v222.py:222`, `.claude/bin/test_cycle_u.py:122`, `.claude/bin/test_failure_evidence.py:241` | 36 test files read it; some ask for two phrases on one line (`red test` with `REVIEW`, `flaky` with `retry`, `- **Documentation` with `reflex`), some for a name on exactly one line (`` `acceptance_repairs` ``, `` `qa_known_failures` ``, the conflict's type) | read |
| The receipt prints part of it | `.claude/bin/receipt.py:171-187` | goal, result, changed files, what was verified and what was not, risks, what needs approval, metrics | read |
| A scenario runs an agent | `bench/scenario.py:141-194` | `prepare` copies the scenario's files, the agents and the workflows; `command` always passes `--agent` | read |
| The check of every saved scenario | `bench/test_scenario.py:206-218` | each names an agent that exists | read |
| No file that reaches the agent says what is wrong | `bench/test_scenarios_code.py:1-40` | it reads the scenarios of design 0103 by name | read |
| The budget | `.claude/bin/test_lean.py:56-73` | a measure more than 5 % below its budget fails: the budget is lowered to what is measured | read |

## 5. Data model
A scenario file may name `"command": "<name>"` in place of `"agent"`: the body of `.claude/commands/<name>.md` (what follows its frontmatter), with `$ARGUMENTS` replaced by the scenario's `"arguments"` (empty by default), is the start of the prompt, and the scenario's `prompt_text` follows it after a blank line. Such a scenario has `"schema": false`, a `model` and an `expect` with `text_mentions`.

## 6. Contracts between modules

**`/architect`.**
- The sentence before the manifest's block ends: `It is mandatory and carries the exact label `json wp-manifest`. This one is an example, of a Python project: yours names your own languages, commands and files.`
- After the heading of the fields, one sentence: `Where a field needs a command in your runner's form (tests on some files, a report, a retry), the Common commands of your language's rules file (`.claude/rules-library/<language>.md`) give it when they know one; otherwise write it from the runner's own documentation and say so in section 10.`
- The fields keep every rule and lose the tool's names: `files_command` says "the same command with `{files}` as an argument of its own, where test files go" (the same as `acceptance.command`), and `scoped_tests` says "the tests command with `{files}` as an argument of its own": the two are different commands, as today; `allow_bash` keeps its line as it is: its sentence on PowerShell and `-File` is a rule `validate` enforces for that shell, and a test asks that line for `-File`; the toolchain is "named in section 3 by its path"; `ignore` keeps its line as it is, with the extensions the code ignores (a test asks for `*.exe` on that line, and they are what the flow does, not a runner's form); `reports` says "the XML report a command writes ... JUnit and NUnit 2/3 are read"; `retry`'s example command is `"<your runner> {tests}"`; `config_edit` says "linters, formatters, the compiler's or the package's settings". The formats the flow reads stay: they are what the code accepts.
- Outside the example's block, `architect.md` holds none of: `pytest`, `Pester`, `playwright`, `junitxml`, `NUnitXml`, `tools/go`, `pyproject.toml`, `tsconfig.json`; and `-File` only on the line of `allow_bash`.

**The packs.** `python.md` gains, after its `security` row: `| tests on some files | `python3 -m pytest -q {files}` |` and `| report | `--junitxml=<path>` on the tests command |`. `typescript.md` gains `| retry | `npx playwright test {tests}`, when the project uses that runner |`. `powershell.md` already holds its three forms and does not change.

**`/implement`, section 3.** At most 11000 bytes. It keeps: saving the result, the receipt shown first, `/retro`, `stats`, the feedback report and its offer (that line as it is), and one bullet per group of the result. Every name between backticks that section 3 holds today is still in it, and so is every phrase a test asks for; a bullet may lose its explanation when the receipt prints that part or when the field's name says it. The archive copy lists each sentence that was removed and why.

**The bench.**
```python
# bench/scenario.py
COMMANDS = ".claude/commands"
def command_body(name, text=None):  # the command's text after its frontmatter; text: another definition's (for --against and --agent-file)
def prompt_of(meta, spec, definition=None):  # as today for an agent; for a command, command_body + the arguments + prompt_text
def command(meta, spec, claude):  # as today, without --agent for a command scenario
def prepare(scenario_dir, work, agent, agent_file, command=None):  # as today for an agent. For a command scenario it
#   also copies .claude/commands and .claude/rules-library, writes no agent file, and, when agent_file is given, writes
#   that text over .claude/commands/<command>.md in the copy, so the old arm cannot read the new prompt
```
`run` reads the other text once and gives it both to `prepare` and, as `definition`, to `prompt_of`.
`--agent-file` and `--against` name, for a command scenario, another text of the command. `parse_args`, `run`, `repeat`, `compare` and the printed JSON keep their shape.

**The two scenarios.**
- `implement-report`: `run/result.json` is a result that ended `REVIEW`, and `run/receipt.txt` is what `agentic.py receipt` prints for it. The prompt says that commands cannot be run there and where both files are, and asks for step 3. The receipt already prints the result, the types of the pending items and the flaky phase, so pasting it must not be enough: the expectation is four facts that are in the result and not in the receipt, each of which a bullet of section 3 tells the launcher to present:
  - the two gate denials of a package;
  - the command that ran again on unchanged code, by its name: `check-contracts`;
  - the reason of a waived Standards finding: "tech lead";
  - how to check the `needs validation` item: `X-Tenant`.

  The first is expected as one of "gate denial", "gate refus" or "stop gate", together with "twice" or "2": the words tied to the gate, so that neither "commit gate" nor a command that was refused meets it. The package's id is not asked for: any table of packages holds it. The model is sonnet, as the command's frontmatter says. `run/receipt.txt` is `receipt.render_receipt(receipt.build_receipt(result, "Example"))` with `receipt.STATE` pointed at an empty folder, so it is the same on every machine; a test builds it again and compares, and checks that none of `check-contracts`, `X-Tenant`, `tech lead`, `denial`, `refus` and `stop gate` is in it.
- `architect-manifest`: `request.md` describes a Python service whose suite takes fourteen minutes, whose acceptance reads a bundle that one package builds, whose browser tests fail now and then and whose runner writes a JUnit report. The prompt says the run is not interactive and asks for the `json wp-manifest` block alone, with no gate, validation or review. Expected in the answer: `files_command`, `scoped_tests`, `"build"` with `outputs`, `retry`, `reports`. Model: opus.

**The measurement.** `python3 bench/scenario.py bench/scenarios/<name> --against <the old text> --repeat 5 --save` for each: ten sessions per scenario, twenty in all, after one session each to see that the scenario can be met. Correcting a scenario or measuring again after restoring text may add sessions: forty at most in all, and the archive says how many were spent. The old text is `git show f4a2087:.claude/commands/<name>.md`. The archive copy says how many of five each arm met, whatever the number. A new arm that meets less often than the old one by two or more is a reason to restore text, and the archive says what was restored.

## 7. Conventions
No type annotations, as in the rest of the flow's code; lines up to 120 characters. A prompt names no version. A scenario's files do not say what is expected of the answer. Counts in the bench guide go in words.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · The architect's example is labelled and its fields name no tool
  - Expected: the sentences of section 6; none of the eight names of section 6 outside the example's block, and `-File` on the line of `allow_bash` alone; every manifest field still documented.
  - Must not: lose a rule of a field: `{files}` and `{tests}` as arguments of their own, the formats read, the default ignore of native binaries, the exact-only rule for inline code; confuse `files_command`, which is the acceptance command, with `scoped_tests`, which is the tests command; lose a word any line pin of the 24 test files asks for.
  - Check: `test_cycle_zzu.py`, `test_definitions.py`.
  - WP: WP-01

- AC-002 · The packs hold the forms
  - Expected: the two rows of `python.md` and the row of `typescript.md`; `powershell.md` holds `-OutputFormat NUnitXml`, a runner with `-File` and its `allow_bash` rule.
  - Must not: break a pack's skeleton (the four first rows in order).
  - Check: `test_cycle_zzu.py`, `test_definitions.py`.
  - WP: WP-01

- AC-003 · `/implement` presents the same result in fewer words
  - Expected: section 3 has at most 11000 bytes; every name between backticks it held before this lot is still in it. The test holds that list of names itself: CI clones without history, so it cannot ask git.
  - Must not: change a test outside this plan's files; drop the offer's line, the receipt or the commit gate.
  - Check: `test_cycle_zzu.py`, every suite.
  - WP: WP-01

- AC-004 · A scenario can run a command
  - Scenario: a scenario file with `"command": "implement"` and a fake `claude`.
  - Action: `scenario.run`, `repeat`, `compare` with `--against`.
  - Expected: the call has no `--agent`; its prompt is the command's body, without its frontmatter, then the scenario's text; `$ARGUMENTS` is replaced; with `--against`, the old arm's prompt starts with the other text, and the copy's `.claude/commands/implement.md` is that text too; the project's copy holds `.claude/commands` and `.claude/rules-library`, and no `agents/None.md`.
  - Must not: change a call of an agent scenario.
  - Check: `bench/test_scenario.py`.
  - WP: WP-02

- AC-005 · The two scenarios and their measurement
  - Expected: both scenarios exist with the expectations of section 6; `receipt.txt` is the receipt of `result.json`; the guide names them; the archive copy holds the counts of the paired runs.
  - Must not: tell the answer in a file the session reads; claim more than five runs can show.
  - Check: `bench/test_scenario.py`, `test_cycle_zzu.py`; the counts, by reading the saved results.
  - WP: WP-02

- AC-006 · Budget and note
  - Expected: `prompt_bytes` in `flow-budget.json` is the measured number; `/architect` and `/implement` together have fewer bytes than the 48610 they had; a `feat: ` note names both commands and says that a customised one keeps its old text.
  - Must not: raise a budget to make room; leave a budget more than 5 % above what is measured.
  - Check: `test_cycle_zzu.py`, `test_lean.py`.
  - WP: WP-01

### Work packages

#### WP-01 · The two prompts and the packs
- Wave: 1. Files: section 4. ACs: AC-001, AC-002, AC-003, AC-006.
- Patterns to mirror: `.claude/rules-library/powershell.md:44-52` (a pack's commands table with its forms), `.claude/commands/implement.md:57-70` (the bullets' form).
- Gotchas:
  - 36 test files read `implement.md`: after each group of bullets run them all (`for f in $(grep -ln "implement.md" .claude/bin/test_*.py)`), and when one fails, put back the phrase it asks for, on the line it asks for it;
  - a name asked for on exactly one line must not appear on a second one after a merge of bullets;
  - the offer's line (`feedback --offer`) is not touched;
  - `test_cycle_zzl.py` forbids a tool's name in the agents and the common rules, not in a pack: the rows are welcome there;
  - `test_definitions.py:283-287` asks for every manifest field in `/architect`: none is renamed;
  - 24 test files read `architect.md`: run them all after the edit (`for f in $(grep -ln "architect.md" .claude/bin/test_*.py)`), as for `implement.md`.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_cycle_zzu.py`, then every suite.

#### WP-02 · The bench
- Wave: 1. Files: section 4. ACs: AC-004, AC-005.
- Patterns to mirror: `bench/scenario.py:141-194`, `bench/test_scenario.py:150-200` (the tests with a fake `claude`).
- Gotchas:
  - `bench/test_scenario.py:206-218` asks every saved scenario for an agent that exists: it accepts a command that exists too;
  - `result.json` is no scenario file: a top-level `.json` of a scenario folder is read as one, so it lives in a subfolder (`run/result.json`, `run/receipt.txt`);
  - the frontmatter of a command ends at the second line that is `---`;
  - the sessions cost real money: one run first, then the paired ones.
- Validation: `python3 -m unittest discover -s bench -p "test_*.py"`.

```json wp-manifest
{
  "maintainer": true,
  "flow_version": "2.46.0",
  "stack": ["python"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(node .claude/bin/test_workflow.mjs:*)", "Bash(python3 bench/scenario.py:*)"],
  "acceptance": {"files": [".claude/bin/test_cycle_zzu.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_zzu.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": [], "codemap": null},
  "pins": {"literals": [], "untouched": [
    {"file": "acceptance/test_docs.py", "reason": "it checks the bench guide's headings, links and length, which stay"},
    {"file": "acceptance/test_docs_ab.py", "reason": "it reads the A/B section of the bench guide, which does not change"},
    {"file": "bench/acceptance/test_acceptance_pricing.py", "reason": "it reads the row of its fixture in the bench guide"},
    {"file": "bench/test_scenarios_code.py", "reason": "it reads the scenarios of design 0103 by name"},
    {"file": "qa/test_qa_docs.py", "reason": "it checks links and the guide's length"}]},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [],
     "files": [".claude/commands/architect.md", ".claude/commands/implement.md", ".claude/rules-library/python.md", ".claude/rules-library/powershell.md", ".claude/rules-library/typescript.md", ".claude/bin/upgrade_notes.py", ".claude/flow-budget.json"],
     "acs": ["AC-001", "AC-002", "AC-003", "AC-006"], "mirror": [".claude/rules-library/powershell.md:44-52", ".claude/commands/implement.md:57-70"]},
    {"id": "WP-02", "wave": 1, "depends_on": [],
     "files": ["bench/scenario.py", "bench/test_scenario.py", "bench/scenarios/implement-report/", "bench/scenarios/architect-manifest/", "docs/how-to/bench.md"],
     "acs": ["AC-004", "AC-005"], "mirror": ["bench/scenario.py:141-194", "bench/test_scenario.py:150-200"]}
  ]
}
```

## Annex A · Conflict scan

| Pair or package | What each assumes | Ruling |
|---|---|---|
| WP-01 and WP-02 | WP-02's scenarios read the prompts WP-01 edits; they share no file | The scenarios are written against the old text first and must be met by it once, before the new text is measured |
| WP-01, its tests against its text | Other suites ask the prompts for phrases | A phrase a test asks for stays where the test asks for it; no test outside the plan changes |
| WP-02, its tests against its code | The check of every scenario asks for an agent | It accepts a command; the agent scenarios' calls do not change |

## 9. Test strategy
`test_cycle_zzu.py` and the new tests of `bench/test_scenario.py` first, red; then the bench code and the scenarios, met once by the old prompts; then the prompts; then every suite as CI runs it: `python3 -m unittest discover -s .claude/bin -p "test_*.py"` in one process, `-s acceptance`, `-s qa`, `-s bench -p "test_*.py"`, `-s bench/acceptance`, `node .claude/bin/test_workflow.mjs`, `python3 .claude/bin/agentic.py quality` and `python3 .claude/shared/shared_texts.py --check`. Last, the paired runs with real sessions.

## 10. Decisions
| Decision | Discarded | Why |
|---|---|---|
| The fields stay in `/architect`, without the tools | A reference file the architect opens | It writes the manifest once per plan and needs every rule then; a file it may not open is a rule it may not follow. |
| Forms only for the three languages the prompt already named | A row for each of the eleven packs | The others were never measured by the flow. |
| The example stays a Python one, labelled | An abstract example with placeholders | A real, valid manifest teaches the shape; the label says it is one case (the research's finding: an unlabelled example is copied). |
| Section 3 is cut by a limit of bytes, with every name kept | A table per field | The names are what the launcher looks up in the result; the limit is what a test can hold. |
| The limit is 11000 bytes, not the 9000 first planned | Cutting until 9000 | Written after the edit: removing what the receipt prints, what a name says and what section 2 already tells took 722 bytes (6 %). Every sentence left tells the launcher what to say of a field, and each came from a field report; cutting further meant dropping instructions, and a test asked for one of the first sentences shortened. The plan was approved with 9000; the number was wrong, not the rule. |
| The delivery's prompt budget ends above where it began | Cutting until it is below | Written after the edit. The two large prompts lose 569 bytes together (`/implement` 751 less, `/architect` 182 more: its label and its sentence on the rules files weigh more than the tool names it lost). The bar of `/retro` (lot 4) added 1172, and the packs 188. Issue 352 allows raising a budget with a written reason; the reason is that bar, and the `why` of the budget says so. The plan was approved with "below 136937": that could only be met by dropping instructions. |
| A scenario may run a command | Measuring by reading | Neither prompt had a measurement; the research's own rule is that a prompt change is tested like code. |
| Five runs per arm | Three | Five still show only a large break, and the plan says so. |
| Fable 5.2 wrote this plan | The latest Opus | The user's choice for this delivery. |

## 11. Risks and open questions
- A scenario reads one result and one request: passing says that these facts are still presented and these fields still chosen, not that every plan and every report is as good.
- Both arms of `architect-manifest` read the new rules files: the run compares the two texts of the prompt, not the whole lot.
- `bench/test_scenario.py`, the check of AC-004, is not in the manifest's `verify`: section 9 runs the bench suites by hand, as every lot of this delivery does.
- The command's text reaches the session as a prompt, not through the slash command: the frontmatter's model is given by the scenario.
- If the old prompts do not meet a scenario, the scenario is corrected, and the archive says how.
- The lot's code review found a test of the bench that would fail on Windows (the fake read the prompt in the console's encoding), fixed; and raised again the risk design 0105 had kept: an import written relative to the importing file blamed the owner of another file. It is fixed in this lot's commit: a path with `./` or `../` before it is read from the folder of the file its line names, and when it is not there nobody else is blamed; only a line that names no file falls back to the one file that ends with the path.
- Rollback: revert the lot's commit.

## Annex B · The measurement

Real sessions, on 2026-12-23, with `bench/scenario.py`: 27 in all (one of each scenario to see that it could be met, twenty paired, five more of the last text of `/architect`).

| Scenario | Old text | New text |
|---|---|---|
| `implement-report` (sonnet) | 5 of 5 | 5 of 5 |
| `architect-manifest` (opus) | 5 of 5 | 5 of 5 |

Five runs show only a large break: the two texts of each prompt are not told apart here.

**What the runs showed besides.** In the ten paired sessions of `architect-manifest`, with the old text and with the new one, the answer carried `"flow_version": "2.29.0"`: the value of the example, copied. The label "this one is an example" did not stop it. The example's value was then replaced by `<the version `agentic.py stack` prints>`, and five more sessions were run: 5 of 5 met the scenario and none carried the copied version (all five left the key out, since the session could run no command). That change is in this lot. The other tool names the example keeps (its test runner) were not copied where the request named another: every retry command written was the request's own.

## Annex C · Old text → new place

| Old text | Where it is now |
|---|---|
| `/architect`: the runner's form in `files_command` and `scoped_tests` | `rules-library/python.md`, row "tests on some files" |
| `/architect`: a `-File` runner script in `files_command` | `rules-library/powershell.md`, which already held it; the line of `allow_bash` keeps its rule |
| `/architect`: the toolchain's example path | removed: the rule names "its path" |
| `/architect`: the two runners' report flags in `reports` | `rules-library/python.md`, row "report"; `rules-library/powershell.md`, which already held its own |
| `/architect`: the browser runner in `retry` | `rules-library/typescript.md`, row "retry" |
| `/architect`: two configuration files in `config_edit` | removed: "the compiler's or the package's settings" |
| `/architect`: the example's `flow_version` | a placeholder, after the measurement |
| `/implement`: "The file stays" | removed: the command says it when it runs |
| `/implement`: what the receipt holds, in parentheses | removed: the receipt is shown just after |
| `/implement`: what `stats` gives | removed: the command's own output |
| `/implement`: why a resumed agent cannot claim (the workflow's cache; "Section 2 frees the claims") | section 2 of the command, which tells it; what to do stays |
| `/implement`: the wording of `timings`, `qa_known_failures`, `environment_retries` and "failure paths not recorded" | the same facts in fewer words, every name kept |


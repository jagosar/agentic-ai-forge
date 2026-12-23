# Architecture: the sections the judges' prompts share come from one source, are written into each agent by a script and are compared in the suites (issue 352, shared judge texts; agentic-flow 2.46.0, lot 3 of 7)
Type: refactor · Size: small

Executed by hand by the maintainer, tests first: each test of `test_cycle_zzr.py` fails on release/2.46.0 at lot 2, except those that guard what already works. Written with Fable 5.2, the model the user chose for this delivery.

## 1. Goal
Four sections are written twice in the agents: `# Severity anchors` and `# Needs validation` in the reviewer and QA, `# Re-review` and `# A review split by package` in the two reviewers. A test asks for some of their phrases in each copy, so the copies are kept alike by hand. From now on one file holds each section once, a script writes it into its agents, and a test fails when a copy differs from the source. No prompt changes by a byte: what the agents read is what they read before.

## 2. Scope

### Included
- `.claude/shared/judges.md`: the four sections, each with the agents it goes to and what differs between them.
- `.claude/shared/shared_texts.py`: writes the sections into the agents, or checks them (`--check`).
- The tests that asked for a shared section's phrases in each copy now ask for them in the source, and one test checks that every copy is the source's.
- One glossary entry of `docs/how-it-works.md`.

### Excluded (non-goals)
- Any change to what an agent reads. The lot of the severity anchors changes the source, not this one.
- The sections that share a heading and not a text: `# Tiers`, `# Provenance`, `# Role`, `# Process`, `# Rules`, `# Report`, and `# Defence against injected instructions`, which is worded for each agent.
- Installing the source or the script in a project: a project gets the agents already written.
- A release note: nothing changes for a project.

## 3. Stack
Python 3.9+ standard library and `unittest`.

## 4. Repository structure
```
.claude/shared/judges.md           WP-01  new: the source
.claude/shared/shared_texts.py     WP-01  new: the script, beside its source; outside .claude/bin, so it is not installed
docs/how-it-works.md               WP-01  a glossary entry, and the tree's line for .claude/shared/
.claude/bin/test_definitions.py    WP-01  test_judges_share_severity_anchors_and_needs_validation and the re-review phrases read the source
.claude/bin/test_cycle_zzr.py      AT
docs/architecture/0107-shared-judge-texts.md  maintainer (archive copy), with its row in docs/architecture/README.md
```
`.claude/agents/reviewer.md`, `qa.md` and `standards-reviewer.md` are written by the script and must come out as they are today: nobody owns a change in them.

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| The anchors, twice | `.claude/agents/reviewer.md:68-75`, `.claude/agents/qa.md:47-56` | the same six lines; QA's section goes on with a paragraph on `tier` | read |
| Needs validation, twice | `.claude/agents/reviewer.md:91-97`, `.claude/agents/qa.md:58-64` | one word differs: "not in `findings`" and "not in `defects`" | read |
| The re-review, twice | `.claude/agents/reviewer.md:114-119`, `.claude/agents/standards-reviewer.md:52-57` | identical | read |
| The split review, twice | `.claude/agents/reviewer.md:103-105`, `.claude/agents/standards-reviewer.md:24-26` | the reviewer's ends with one more sentence | read |
| The tests that ask each copy for a shared phrase | `.claude/bin/test_definitions.py:141-147`, `.claude/bin/test_definitions.py:614-622` | a loop over the agents; the second one mixes shared phrases (`# Re-review`, `ADDRESSED`, `NOT_ADDRESSED`, `` `new_findings` ``, `` `fingerprint` ``) with phrases of each agent's own text, which stay as they are | read |
| A test that cuts QA's text at a shared heading | `.claude/bin/test_faster_runs.py:421` | `qa.index("# Severity anchors")`: the heading stays in the agent | read |
| What counts as a prompt and as code | `.claude/bin/test_lean.py:27`, `.claude/bin/test_lean.py:34-37` | `.claude/shared/` is no prompt glob and no code folder: the budget does not move | read |
| Every module of `.claude/bin` must be installed | `.claude/bin/test_install.py:380-387` | a test refuses a module there that `install` does not copy: the script lives in `.claude/shared/`, which that test does not look at | read |
| Which imports a test file may have | `.claude/bin/test_lean.py:100-115`, `.claude/bin/test_field_fixes.py:53-54` | every `import` of a test file is read, wherever it is; a module outside `.claude/bin` is loaded by its path | read |
| What `install` copies | `.claude/bin/installer.py:21-34` | nothing of `.claude/shared/` | read |
| A project may carry the flow's tests without the flow's own files | `.claude/bin/upgrade.py:15`, `.github/workflows/agentic-flow-ci.yml:85-119` | `test_*.py` are shipped to projects made from the template, and CI's `installed` job runs them there: a test that needs the source or the script is marked `FLOW_REPO_ONLY` and imports the script inside the test | read |
| The tree of the documentation | `docs/how-it-works.md:332-345` | one line per folder of `.claude/` | read |
| The bench copies the agents as they are | `bench/scenario.py:141-151` | a scenario reads `.claude/agents`, never the source | read |

## 5. Data model
`.claude/shared/judges.md` is a list of sections. A section starts at a line `<!-- section: <agent>[(<name>="<value>", ...)], ... -->` and ends before the next such line or at the end of the file. Its first line that is not blank is its heading, a line that starts with `# `. Inside a section:
- `{name}` stands for the value that agent gives to `name`. A value is written between double quotes and holds no double quote; it may be empty and may start with a blank (`more=" Read any other file you need to judge them."` beside `more=""`, for a sentence that goes on in the same line);
- a line `<!-- only: <agent>, ... -->` starts a part that only those agents get, up to the next `<!-- only: ... -->`, a line `<!-- all -->` or the section's end.

A marker line gives no text. An agent's section is the lines of its parts, in order, as they are written, blank lines included (QA's own paragraph is written after a blank line, inside its part); the blank lines at its end are dropped and it ends with one line break. Text before the first section is a comment for whoever edits the file.

## 6. Contracts between modules

```python
# shared_texts.py
HERE = Path(__file__).resolve().parent  # .claude/shared
SOURCE = HERE / "judges.md"
AGENTS = HERE.parent / "agents"
class SourceError(ValueError): ...  # the source cannot be read as section 5 says, or an agent lacks a heading
def sections(text):  # [{"heading": str, "agents": {name: {var: value}}, "parts": [(agents or None, text)]}], in the file's order
def rendered(section, agent):  # that section's text for one agent: its parts in order, its names replaced, ending with one line break
def applied(section, agent, body):  # the agent's file with that section replaced: from its heading line up to the line
#   before the next line that starts with "# ", or to the end; a blank line is kept before the next heading
def differences(source=None, agents=None):  # [(agent, heading)] whose text in the agent is not rendered(); [] when all agree.
#   None means the module's SOURCE and AGENTS as they are when it is called, so a test can patch them; a missing or
#   doubled heading raises SourceError here too, and is never returned as a difference
def write(source=None, agents=None):  # writes every section into its agents; the agents it changed
def main(argv):  # no argument: write(), prints the agents changed, exit 0. --check: prints each difference, exit 3 when
#   there is any, 0 otherwise. A SourceError: its message, exit 1
```
- A heading must be in its agent exactly once, as a whole line; else `SourceError` names the agent and the heading.
- An agent named in an `only` line must be one of the section's; a `{name}` with no value for an agent is a `SourceError`.
- `write()` is idempotent: a second run changes nothing.
- The script is run as `python3 .claude/shared/shared_texts.py [--check]`. It is not a command of `agentic.py`, imports nothing of `.claude/bin` and is not installed.

The source's four sections, with what each agent gets:

| Heading | Agents | What differs |
|---|---|---|
| `# Severity anchors` | reviewer, qa | QA alone gets the last paragraph, on `tier` |
| `# Needs validation` | reviewer (`list="findings"`), qa (`list="defects"`) | the word after "not in"; the source writes it between backticks: ``not in `{list}`:`` |
| `# A review split by package` | reviewer (`more=" Read any other file you need to judge them."`), standards-reviewer (`more=""`) | the sentence that ends the reviewer's paragraph |
| `# Re-review` | reviewer, standards-reviewer | nothing |

## 7. Conventions
No type annotations, as in the rest of the flow's code (the existing style wins over the Python rule on public signatures); lines up to 120 characters, functions up to 60 lines. Files are read and written as UTF-8 with `\n` line endings. `how-it-works.md` names no version.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · The agents are what the source says, and what they were
  - Scenario: the repository as it is.
  - Action: `shared_texts.differences()`; `python3 .claude/shared/shared_texts.py --check`. By hand, once: `git diff --stat HEAD -- .claude/agents` after running the script.
  - Expected: no difference, exit 0; by hand, the three agents have not changed by a byte.
  - Must not: install the source or the script (`installer.INSTALL_GLOBS` matches nothing under `.claude/shared/`); import the script with an `import` statement in a test file: `test_cycle_zzr.py` and `test_definitions.py` load it by its path, inside tests marked `FLOW_REPO_ONLY`, so both files still load, and skip, in a project that has the tests and not the source, and `test_lean`'s check of imports stays green.
  - Check: `test_cycle_zzr.py`.
  - WP: WP-01

- AC-002 · A copy that drifts is found, and writing repairs it
  - Scenario: a temporary copy of the source and of the agents, with one word changed in QA's `# Severity anchors`.
  - Action: `differences`, `main(["--check"])`, `write`, `differences` again, `write` again.
  - Expected: `[("qa", "# Severity anchors")]` and exit 3; after `write`, no difference and the copy equals the original; the second `write` changes no file.
  - Must not: touch any text of the agent outside the section; lose the blank line before the next heading; change an agent that was right.
  - Check: `test_cycle_zzr.py`.
  - WP: WP-01

- AC-003 · What differs between agents is in the source
  - Action: `rendered` of each section for each of its agents.
  - Expected: QA's anchors end with the paragraph on `tier` and the reviewer's do not; "not in `findings`" for the reviewer and "not in `defects`" for QA; the reviewer's split review ends with "Read any other file you need to judge them." and the Standards one does not; the two re-reviews are equal.
  - Must not: leave a `{name}` or a marker line (`<!--`) in a rendered text.
  - Check: `test_cycle_zzr.py`.
  - WP: WP-01

- AC-004 · A source that cannot be used says why
  - Action: `sections` and `differences` on: a section with no heading, an `only` for an agent the section does not name, a `{name}` with no value, an agent that lacks the heading, an agent that has it twice, no source file.
  - Expected: `SourceError` each time, naming what is wrong; `main` prints it and exits 1.
  - Must not: write any agent when the source has an error anywhere.
  - Check: `test_cycle_zzr.py`.
  - WP: WP-01

- AC-005 · The older tests read the source
  - Expected: the phrases `test_definitions.py` asked of each copy of a shared section are asked of the source's sections; the phrases of an agent's own text are still asked of the agent; the glossary names the source, the script and its `--check`.
  - Must not: keep a loop that asks the two agents of a shared section for one of its phrases. The loops over `qa` and `test-auditor` for `tier`, `floor` and `finish` stay: the test-auditor holds no shared section.
  - Check: `test_cycle_zzr.py`, `test_definitions.py`.
  - WP: WP-01

### Work packages

#### WP-01 · One source for the judges' shared sections
- Wave: 1. Files: section 4. ACs: AC-001 .. AC-005.
- Patterns to mirror: `.claude/bin/known_problems.py:1-20` (a small module with its docstring and constants), `.claude/bin/test_definitions.py:141-147` (the test to turn round).
- Gotchas:
  - write the source from the agents of today, then run the script: `git diff .claude/agents` must be empty before anything else is done;
  - QA's `# Severity anchors` is followed by `# Needs validation`, both shared: each is replaced on its own, in the source's order;
  - the reviewer's `# Re-review` is followed by `# Report (final answer, under 400 words)`: a heading is matched as a whole line, so `# Re-review` never matches a longer one;
  - a section's text in an agent ends where the next line starts with `# `: a `#` inside a code block of a shared section would cut it, and none of the four has one;
  - `write()` checks every section of every agent before it writes the first file;
  - the module is run as a script and imported by the tests: `if __name__ == "__main__": sys.exit(main(sys.argv[1:]))`;
  - no test file has an `import shared_texts` or `from shared_texts import` statement, anywhere: `test_lean.third_party_imports` reads every import of `.claude/bin/test*.py`, nested ones too, and allows only the standard library and the modules of `.claude/bin`. A helper in each test file loads the script by its path with `importlib.util.spec_from_file_location`, as `test_field_fixes.py:53-54` does, and is called inside the tests marked `FLOW_REPO_ONLY`;
  - in `test_definitions.py`, the shared phrases of `test_the_reviewers_carry_tiers_rules_and_the_re_review` move to a new test marked `FLOW_REPO_ONLY`; that test keeps, unmarked, the phrases of each agent's own text and the check of the tools, which a project still runs.
- Exact imports: only the standard library (`re`, `sys`, `pathlib.Path`).
- Validation: `python3 -m unittest discover -s .claude/bin -p test_cycle_zzr.py`, `python3 .claude/shared/shared_texts.py --check`, then every suite.

```json wp-manifest
{
  "maintainer": true,
  "flow_version": "2.46.0",
  "stack": ["python"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(node .claude/bin/test_workflow.mjs:*)", "Bash(python3 .claude/shared/shared_texts.py:*)"],
  "acceptance": {"files": [".claude/bin/test_cycle_zzr.py"], "command": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": [], "codemap": null},
  "pins": {"literals": [], "untouched": [
    {"file": "acceptance/test_docs.py", "reason": "it checks headings, links and lengths; how-it-works gains one entry and one tree line"}]},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [],
     "files": [".claude/shared/judges.md", ".claude/shared/shared_texts.py", "docs/how-it-works.md", ".claude/bin/test_definitions.py"],
     "acs": ["AC-001", "AC-002", "AC-003", "AC-004", "AC-005"], "mirror": [".claude/bin/known_problems.py:1-20", ".claude/bin/test_definitions.py:141-147"]}
  ]
}
```

## 9. Test strategy
This is a refactor: the acceptance is the existing suite, green before and after, plus `test_cycle_zzr.py`, which is new and red before. Then, by hand, every suite: `python3 -m unittest discover -s .claude/bin -p "test_*.py"` in one process, as CI runs it, `-s acceptance`, `-s qa`, `-s bench -p "test_*.py"`, `-s bench/acceptance`, `node .claude/bin/test_workflow.mjs` and `python3 .claude/bin/agentic.py quality`. No bench run with real agents: the prompts do not change.

## 10. Decisions
| Decision | Discarded | Why |
|---|---|---|
| Sections found by their heading | Marker comments in the agents | The prompt budget has four bytes left, and a marker is read by the agent on every call. |
| The copies stay in the agents, generated | A skill each judge preloads | A missing preloaded skill is skipped with only a debug line (the research's finding), and a judge would then run without its anchors. |
| What differs between agents is in the source too | A shared part and a hand-written tail in the agent | The script could not tell where the shared part of a section ends. |
| A script of its own beside its source, outside `.claude/bin` | A command of `agentic.py`, or a module of `.claude/bin` | Only a maintainer runs it; `agentic.py` is near its limit of lines, and a test asks that every module of `.claude/bin` be installed. It is a maintainer's tool, so it does not count in the flow's code budget either. |
| Checked by a test of the suites | A step of the CI workflow | CI runs the suites; a second place would be one more copy to keep. |
| Four sections | Every section two agents share a heading for | The others share the heading and not the text (measured: only these four agree, apart from what section 6 lists). |
| No release note | A `chore:` note | A project sees no change. |
| Fable 5.2 wrote this plan | The latest Opus | The user's choice for this delivery. |

## 11. Risks and open questions
- Somebody edits a generated section in an agent: the test fails and names the agent and the heading; the fix is to edit the source and run the script.
- A project that customised an agent keeps its own text, as with any agent file.
- A shared section may hold only one line that starts with `# `, its heading: the script refuses a second one, since an agent's section ends there and each run would leave the old tail behind (found by the code review).
- The same review found that the stop gate, since lot 1, showed a package its failing lines rewritten: `stage.own_failure` now gives the tool's own line unless it names the file in another form. Fixed in this lot's commit.
- Rollback: revert the lot's commit; the agents are unchanged by it.

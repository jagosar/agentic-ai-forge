# Architecture: the documents say each thing once: the environment guides point to the hub for the report and the resume, onboarding names no repository, the agents' roles are told in one table, and section 2 of how-it-works keeps the story while its glossary keeps the detail (issue 352, lot 7; agentic-flow 2.46.0, lot 5 of 7)

> **Reversed in part before the release (user's decision, 2026-12-23).** The move of section 2's detail to the glossary is undone: it left the file longer (13178 words became 13762) with five pairs of overlapping entries, so it did not say each thing once. `docs/how-it-works.md` keeps from this design only the tree without roles and the three sentences without their proper names; section 2 and the glossary are as they were. AC-005 and Annex B describe what was tried, not what is in the repository. The guides' part (AC-001, AC-002) stands.
Type: refactor · Size: standard

Executed by hand by the maintainer, tests first: each test of `test_cycle_zzt.py` fails on release/2.46.0 at lot 4, except those that guard what already works. Written with Fable 5.2, the model the user chose for this delivery.

## 1. Goal
The guides and `docs/how-it-works.md` tell the same things in several places, and some carry the name of a project or a tool that taught a lesson. Five environment guides repeat the same report and resume bullets; `onboarding.md` is built on two named repositories and on outputs of an old version; each agent's role is told again in the file tree; and section 2 of `how-it-works.md` holds 3216 words of reference detail after its diagram, much of it told again in the glossary. This lot leaves one place for each: no behaviour of the flow changes, and no prompt.

## 2. Scope

### Included
- **Environment guides** (`terminal`, `desktop`, `vscode`, `jetbrains`, `web-ios`): the two bullets on what the report lists and the bullet on a stopped stage become one line each that links to the hub's working cycle, which already tells both. The tests that asked each guide for those words ask the hub.
- **`onboarding.md`**: two situations with no named repository: a repo without the flow, a repo with an older flow. Its outputs show the shape of what the installer prints, with placeholders for versions and counts. `gitlab.md` and the hub's row follow its new anchors and words.
- **Roles**: the file tree of `how-it-works.md` lists the agents' files without retelling what each does; the README's table "What's inside" is the place for that.
- **Anecdotes** of `how-it-works.md`: the three sentences that explain a rule with one project's API call, one language's build command and one repository's toolchain path say the rule without them.
- **Section 2 of `how-it-works.md` against its glossary**: after the second diagram, section 2 keeps a short story of a run; each detail it loses is in the glossary, in the entry it belongs to, once.

### Excluded (non-goals)
- One table that generates the README, the matrix and the tree: issue 352 leaves it for later.
- The permission matrix and the diagrams: other views of the agents, not copies of their roles.
- The lists of tools the code can read (report formats, linter configurations): compatibility, not anecdote.
- The install commands of `README.md`, the hub, `plugin.md` and `gitlab.md`: each is a step of a sequence a person follows there.
- `plugin/commands/init.md`, a prompt; any agent, command or rule.
- A release note: nothing changes for a project that upgrades.

## 3. Stack
Markdown; Python 3.9+ `unittest` for the tests.

## 4. Repository structure
```
docs/how-to/terminal.md, desktop.md, vscode.md, jetbrains.md, web-ios.md   WP-01  sections 3 and 4
docs/how-to/onboarding.md        WP-01  rewritten
docs/how-to/gitlab.md            WP-01  its three references to onboarding
docs/how-to/README.md            WP-01  the row of onboarding; the sentence on a stopped stage
docs/how-it-works.md             WP-02  the tree's agents, the three anecdotes, section 2 and the glossary
qa/test_qa_docs.py               WP-01  the two tests that ask each guide for the report's and the resume's words
acceptance/test_docs.py          WP-01  one assertion of test_ac_003_same_skeleton
.claude/bin/test_cycle_zzt.py    AT
docs/architecture/0109-documents-once.md  maintainer (archive copy, with the annex "Where each paragraph went"), with its row in docs/architecture/README.md
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| The report bullets, five times | `docs/how-to/terminal.md:67-69`, `docs/how-to/vscode.md:44-46` | two bullets on statuses and on what the report lists, then "Nothing is committed until you approve"; the same in `desktop`, `jetbrains` and `web-ios` | read |
| The resume bullet, five times | `docs/how-to/terminal.md:85`, `docs/how-to/vscode.md:52` | "If a package ends `BLOCKED`, or `NEEDS_CONTEXT` a second time, the stage stops. Fix the cause ... `/implement <wave>`" | read |
| The hub already tells both | `docs/how-to/README.md:92-110` | step 5 lists the statuses, `not_checked` and `gate_denials`; the line after step 6 tells how to resume, without the two statuses | read |
| The hub is at its cap of lines | `qa/test_qa_docs.py:56-62` | 260 lines of 260; a guide may have 160: the hub's sentence is rewritten in place | read |
| The tests that ask each guide for those words | `qa/test_qa_docs.py:135-147`, `acceptance/test_docs.py:190` | `BLOCKED`, `NEEDS_CONTEXT` and `/implement` in section 4; `DONE_WITH_CONCERNS` and `not_checked` in section 3; `DONE_WITH_CONCERNS` or "gate" in section 3 | read |
| What stays asked of each guide | `acceptance/test_docs.py:173-201`, `qa/test_qa_docs.py:119-133` | the headings, `/implement` in section 3, `/implement <wave>` in section 4, the links to the hub | read |
| Onboarding's pins | `acceptance/test_docs.py:243-246`, `qa/test_qa_docs.py:162-173`, `acceptance/test_docs.py:210-217` | an H2 that starts with `A.`, one with `B.`, and "When something goes wrong"; 160 lines at most; no version in its prose (code blocks are not read) | read |
| Who links to onboarding | `docs/how-to/gitlab.md:3`, `docs/how-to/gitlab.md:22`, `docs/how-to/gitlab.md:48`, `docs/how-to/README.md:17` | two anchors with the repositories' names in them; "whose outputs are real"; "with two real examples" | read |
| The tree's agents | `docs/how-it-works.md:340-350` | ten lines, each with a role; a test asks only that each file's name be in the tree (`.claude/bin/test_cycle_zzl.py:199-203`) | read |
| The three anecdotes | `docs/how-it-works.md:165`, `docs/how-it-works.md:169`, `docs/how-it-works.md:465` | "the binary `go build` leaves without `-o`"; "looks for `ShowBalloonTip(10000`"; "`tools/go/bin/go`" | read |
| Section 2's prose | `docs/how-it-works.md:157-185` | fifteen paragraphs, 3216 words, after the second diagram | read |
| The glossary | `docs/how-it-works.md:409-479` | 69 entries, each one line that starts `- **<Term>:**`; many tests take an entry by that start | read |
| The pins on how-it-works | `.claude/bin/test_cycle_zzn.py:369`, `.claude/bin/test_cycle_zzm.py:470-473`, `.claude/bin/test_cycle_zl.py:118` | mostly a phrase asked of the whole file, by tens of test files: a phrase stays word for word wherever it goes | read |
| Two pins on one line, in the prose that moves | `.claude/bin/test_cycle_zc.py:159`, `.claude/bin/test_fix_cycle4.py:206` | `--expect red` and "replay" on one line; `` `lines` `` and "suspect" on one line. Any line will do, so each pair moves together | read |
| Three pins on one line, in the glossary | `.claude/bin/test_cycle_u.py:117`, `.claude/bin/test_cycle_zd.py:136`, `.claude/bin/test_cycle_zzm.py:472` | "reflex" with "doc-updater"; "reports" with "position"; "nothing is sent" on the first line that holds `agentic.py feedback`: those entries stay whole | read |
| No version, no count before "tests" | `acceptance/test_docs.py:24-25` | the rules for every guide's prose | read |

## 5. Data model
None.

## 6. Contracts between modules

**The environment guides.** In "3. Build", the two bullets that start "The report lists each package" and "It also lists the stop gate denials" are removed, and the bullet that follows becomes: `- Nothing is committed until you approve the proposed commits. What the report lists, and what each status means, is in the working cycle (those words linked to `README.md#the-working-cycle`).` In "4. Review and deliver", the bullet that starts "If a package ends `BLOCKED`" becomes: `- If a stage stops, fix the cause and resume from that wave with `/implement <wave>`: see the working cycle (those words linked to `README.md#the-working-cycle`).`

**The hub.** The line after step 6 becomes: `If a stage stops (a package that ends `BLOCKED`, or `NEEDS_CONTEXT` a second time; a broken acceptance test), fix the cause (usually a gap in `architecture.md`, revisited with `/architect`) and resume from that wave with `/implement <wave>`, for example `/implement 2`.` The row of onboarding says "Bringing a repo into the flow, or an older flow up to date" and its status "**Tested** on a new repo and on one with an older flow".

**Onboarding.** Headings: `## A. A repo without the flow`, `## B. A repo with an older flow`, `## When something goes wrong`; their anchors are `#a-a-repo-without-the-flow` and `#b-a-repo-with-an-older-flow`. It keeps its steps, its commands and its table of symptoms. Where it showed one project's output it shows the shape, in a code block, with `<old>`, `<new>` and `<N>` for what varies, and one sentence saying so. Before it is written, the installer of this version is run on two throwaway repositories (an empty one with a manifest of a typed language, and one installed from an earlier tag of the flow), and every line the guide shows is a line of those outputs once the versions, the counts and the target's path are replaced by the placeholders (`<old>`, `<new>`, `<N>`, `<repo>`). A long upgrade note is cut with `…`, as the guide does today. The installer also lists each new or updated file by name: the guide leaves those lines out and marks the place with a line `    ...`. Its example plan is of an invented timer, in the language of the first throwaway repository, and names no real project's file.

**`gitlab.md`.** Line 3 says "which shows what to expect"; lines 22 and 48 use the new anchors and say "the same as in".

**The tree.** The ten agent lines become the files' names with no role, in at most three lines, and one line: `what each one does: README › What's inside`. Every agent's file name stays in the tree.

**The anecdotes.** Each of the three sentences keeps its rule and loses its proper name: an executable with no extension that a compiler leaves; a test that reads the source and looks for a literal the rule forbids; a toolchain the repository carries, named by its path.

**Section 2 and the glossary.** After the second diagram, section 2 has at most 900 words, the two screenshots and their captions included. Each paragraph that stays tells what happens in a run and ends by naming the glossary entries that hold the detail, in italics: `*Glossary: Fix attempt, Fingerprint.*` Every name written so is the term of an entry. A fact that leaves section 2:
- stays in the glossary entry that already tells it, when one does;
- is added to the entry it belongs to, when that entry lacks it;
- becomes a new entry, when no entry is about it.

Nothing is dropped, and no test outside this plan's files is edited. Two tests ask for two phrases on one line, and both pairs are in the prose that moves: `--expect red` with "replay", and `` `lines` `` with "suspect". Each pair moves together, to one line. Of the fifteen blocks after the second diagram, eleven are prose and four are the two screenshots with the sentence that introduces each. The archive copy of this plan holds an annex, "Where each paragraph went", with the eleven prose paragraphs in order and, for each, the entries that now hold its facts; the four screenshot blocks are listed there as "stays in section 2". The maintainer writes the annex with the archive copy, and the lot's code review reads it against the diff: no test reads it.

Three more tests ask for two phrases on one line, and the glossary already meets them: "reflex" with "doc-updater" (the entry "Living documentation"), "reports" with "position" (the entry "Flaky browser tests"), and "nothing is sent" on the first line of the file that holds `agentic.py feedback` (the entry "Feedback report"). Those three entries are not split, and no line above the entry "Feedback report" names `agentic.py feedback`. An entry keeps its first words up to the colon.

How things are counted and matched:
- the 900 words are what `str.split()` gives for the text from the first paragraph after the second diagram to the line before `## 3.`, HTML tags and `alt` texts included;
- a name after `*Glossary:` matches an entry when it equals the entry's term with its backticks and anything in parentheses removed (``Flaky claims (`flaky_claims`)`` is named `Flaky claims`), without case;
- the two sentences that introduce the screenshots need no glossary line.

## 7. Conventions
A guide's prose names no version and puts no digit before "tests" or "scenarios". Glossary entries are one line each. The glossary is not alphabetical: a new entry goes next to the entry it is related to. No marketing adjectives; no mermaid in a guide.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · The environment guides say it once
  - Expected: no environment guide holds "The report lists each package" or "If a package ends"; each links the working cycle from sections 3 and 4 and keeps `/implement <wave>`; the hub's cycle holds the four statuses, `not_checked`, `gate_denials`, and the sentence on a stopped stage with `BLOCKED`, `NEEDS_CONTEXT` and `/implement <wave>`.
  - Must not: pass the hub's 260 lines; lose a heading of a guide.
  - Check: `test_cycle_zzt.py`, `qa/test_qa_docs.py`, `acceptance/test_docs.py`.
  - WP: WP-01

- AC-002 · Onboarding names no repository
  - Expected: the three headings of section 6; no "islet", "finanzas", "jagosar/" or date in the guide; `<old>`, `<new>` in its outputs; `gitlab.md` links the two new anchors and nothing links an old one; the hub's row has the new words.
  - Must not: show a line of output the installer does not print; pass 160 lines.
  - Check: `test_cycle_zzt.py`, `acceptance/test_docs.py`.
  - WP: WP-01

- AC-003 · Roles, once
  - Expected: the tree names every agent's file and points to the README's table; no agent line of the tree tells a role ("read-only", "wave 0", "exploratory").
  - Must not: lose an agent, a command or a skill from the tree.
  - Check: `test_cycle_zzt.py`, `test_cycle_zzl.py`.
  - WP: WP-02

- AC-004 · No anecdote
  - Expected: `how-it-works.md` holds no `ShowBalloonTip`, no `go build` and no `tools/go/bin/go`; the three rules are still told.
  - Must not: remove a tool's name from a list of what the code can read.
  - Check: `test_cycle_zzt.py`.
  - WP: WP-02

- AC-005 · Section 2 tells the story, the glossary keeps the detail
  - Expected: from the paragraph after the second diagram to the heading of section 3, at most 900 words; every `*Glossary: ...*` name is an entry's term; every entry is one line starting `- **`; the glossary has at least its 69 entries, each with the first words it had.
  - Must not: lose a fact; edit any test outside this plan's files: every other test that reads `how-it-works.md` stays green as it is.
  - Check: `test_cycle_zzt.py`, every suite; for "no fact lost", the annex "Where each paragraph went" of the archive copy, read against the diff in the lot's code review.
  - WP: WP-02

### Work packages

#### WP-01 · Guides
- Wave: 1. Files: the guides, the hub, `qa/test_qa_docs.py`, `acceptance/test_docs.py`. ACs: AC-001, AC-002.
- Patterns to mirror: `docs/how-to/README.md:92-110` (the cycle), `docs/how-to/onboarding.md:1-40` (the guide's own steps).
- Gotchas:
  - change the two tests of `qa/test_qa_docs.py` and the assertion of `acceptance/test_docs.py` first, so that they ask the hub, and see them fail on a guide that still has the bullets only after the edit is undone: a pin on each copy would bring the copy back;
  - `acceptance/test_docs.py:191` asks each guide's section 4 for `/implement <wave>`: the new bullet keeps it;
  - the hub's line is rewritten, not added: it is at its cap;
  - the throwaway repositories live under the scratch folder, never in the repository; the older flow comes from `git archive` of an earlier tag into a temporary folder.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_cycle_zzt.py -k GuideTests`, `-s acceptance`, `-s qa`. The tests of the guides are the class `GuideTests`, those of `how-it-works.md` the class `HowItWorksTests`.

#### WP-02 · how-it-works
- Wave: 1. Files: `docs/how-it-works.md`. ACs: AC-003, AC-004, AC-005.
- Patterns to mirror: `docs/how-it-works.md:409-420` (an entry's form).
- Gotchas:
  - tens of test files ask this file for phrases: run the whole unit suite, in one process, after every few paragraphs;
  - a phrase a test asks for must stay word for word, wherever it goes;
  - keep the two screenshots and the sentence before each;
  - `acceptance/test_docs.py` checks the file's links and anchors: an entry's term is plain text, not a link.
- Validation: `python3 -m unittest discover -s .claude/bin -p "test_*.py"`, `-s acceptance`, `-s qa`.

```json wp-manifest
{
  "maintainer": true,
  "flow_version": "2.46.0",
  "stack": ["python"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(node .claude/bin/test_workflow.mjs:*)"],
  "acceptance": {"files": [".claude/bin/test_cycle_zzt.py"], "command": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": [], "codemap": null},
  "qa": {"files": ["qa/lot5/"]},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [],
     "files": ["docs/how-to/terminal.md", "docs/how-to/desktop.md", "docs/how-to/vscode.md", "docs/how-to/jetbrains.md", "docs/how-to/web-ios.md", "docs/how-to/onboarding.md", "docs/how-to/gitlab.md", "docs/how-to/README.md", "qa/test_qa_docs.py", "acceptance/test_docs.py"],
     "acs": ["AC-001", "AC-002"], "mirror": ["docs/how-to/README.md:92-110", "docs/how-to/onboarding.md:1-40"]},
    {"id": "WP-02", "wave": 1, "depends_on": [],
     "files": ["docs/how-it-works.md"],
     "acs": ["AC-003", "AC-004", "AC-005"], "mirror": ["docs/how-it-works.md:409-420"]}
  ]
}
```

## Annex A · Conflict scan

| Pair or package | What each assumes | Ruling |
|---|---|---|
| WP-01 and WP-02 | They share no file and no contract; `test_cycle_zzt.py` reads the files of both | Each package's criteria are tested in their own test class |
| WP-01, its tests against its text | The older tests ask each guide for words this plan removes | The tests change first, to ask the hub (section 6) |
| WP-02, its tests against its text | Other suites ask the file for phrases; two ask for a pair on one line | A phrase is kept word for word, and each pair moves together; no other test is edited |

## 9. Test strategy
A refactor of documents: the acceptance is the existing suites, green before and after, plus `test_cycle_zzt.py`, red before. Every suite as CI runs it: `python3 -m unittest discover -s .claude/bin -p "test_*.py"` in one process, `-s acceptance`, `-s qa`, `-s bench -p "test_*.py"`, `-s bench/acceptance`, `node .claude/bin/test_workflow.mjs`, `python3 .claude/bin/agentic.py quality` and `python3 .claude/shared/shared_texts.py --check`.

## 10. Decisions
| Decision | Discarded | Why |
|---|---|---|
| The hub's cycle is the one place for the report and the resume | A new shared file | The hub already tells both, and every guide already links it. |
| Onboarding shows the shape of the output, with placeholders | New real outputs with their version | A guide's prose may name no version, and a quoted output goes stale at the next release; the shape is checked against a run of today. |
| The tree loses the roles, not the names | A generated table | The generator is out of this delivery; the names are what a tree is for. |
| Section 2 keeps a story of 900 words at most | Deleting only word-for-word repeats | The repeats are of facts, not of sentences; a limit of words is what a test can hold. |
| Facts move to the glossary; none is dropped | Trimming what looks minor | Each sentence there answers a field report; the list in the archive says where each went. |
| No test outside the plan's files changes | Changing a test that pins a phrase's place | Only two tests ask for a pair of phrases on one line, and any line will do: moving each pair together keeps them as they are. |
| The annex is written by the maintainer and read in the code review | A test that reads the archive copy | The archive is outside both packages' files, and whether a fact is "in" an entry is a reading, not a pattern. |
| Two packages in one wave | One package | The guides and how-it-works share nothing. |
| No release note | A `docs:` note | A project that upgrades gets no file of these. |
| Fable 5.2 wrote this plan | The latest Opus | The user's choice for this delivery. |

## 11. Risks and open questions
- A reader used to finding a detail in section 2 now finds it in the glossary: each paragraph names the entries.
- The 900 words are a choice, not a measurement of what reads best.
- **Not done: the glossary's own overlaps.** The prose was moved to the glossary sentence by sentence, word for word, since tens of tests ask for its phrases. Section 2 no longer repeats the glossary (3216 words became 720), but five pairs of entries now tell part of the same thing: "Handed over" and "Fix attempt" (the split of a finding), "Stop gate" and "Scoped acceptance" (`files_command`), "Scoped tests" and "Scoped acceptance" (`verify --scope`), "Fix attempt" and "Fingerprint" (the fix's diff), "Red tests" and "Pinned finding" (QA's zone). The file is longer than before (13178 words became 13762): the lot removed the copy between section 2 and the glossary, not the words. Merging those entries is left for another change.
- Several new entries start with the moved sentence, not with a definition.
- The lot's code review found nothing in the documents and three more faults in lot 1's `path_forms`, fixed in this lot's commit: another file of the same name at the root, or an owned folder named earlier in the line, stopped a relative path from being resolved; and every `//` of a rewritten line became `/`, which changed a message's meaning. Only runs of backslashes are joined now.
- Rollback: revert the lot's commit.

## Annex B · Where each paragraph went

The eleven prose paragraphs of section 2 after its second diagram, in their order, by their first words, and the glossary entries that hold their facts now (new entries are marked).

| Paragraph | Entries |
|---|---|
| When a judge finds a | Fix attempt; Fingerprint (new); Handed over; Call budget (new). Its first three sentences stay in section 2 |
| A failing verification names each | `acs` (it holds `` `lines` `` with "suspect"); Stop gate; Finding; Docs checks |
| An agent whose shell is | Claim (new) |
| A gatekeeper Bash call that | Gatekeeper timeout (new); Quiet agents (new) |
| Such a stop, and any | Relaunch (new); Baseline; Timings (new); Scratch folder and build outputs (new); Protected git state (new); The gatekeeper's answers |
| In **auto mode**, Claude Code | Auto mode (new) |
| A Standards finding is not | Pinned finding (new); Mechanical close (new) |
| QA leaves the tests of | Red tests; Pinned finding (new); Unowned test failures (new); Verification cut (new) |
| This is the prompt WP-02; its screenshot; And this is how the; its screenshot | stays in section 2 |
| A run does not repeat | Scoped acceptance (new); Scoped tests; Command cache (new; it holds `--expect red` with "replay"); Timings (new); Command timeout (new) |
| Each verify, baseline, acceptance or | Command timeout (new) |
| Long command outputs stay out | Long outputs (new) |

Three sentences were reworded: "Such a stop, and any stop" became "A stop on a gatekeeper timeout, and any stop", since its entry no longer follows the sentence on the timeout; and the two anecdotes lost their proper names. Every other sentence is in the file word for word (checked by a script that looked for each original sentence).

# Architecture: a command that waits for input nobody gives is refused before it costs the whole Bash timeout, and status marks the agent that is stuck (issue 367; agentic-flow 2.46.5)
Type: fix · Size: small

Executed by hand by the maintainer, tests first: each test of `.claude/bin/test_cycle_zzzc.py` that tells the new behaviour fails on the code of 2.46.4. Written with Opus 5.6, the model the user confirmed.

## 1. Goal
An implementer sometimes ends a heredoc command with a filler: `cat > src/a.py 2>/dev/null; true`. That `cat` has no input, reads the open stdin of the Bash tool and comes back only at the command's time limit. A project measured three cases, of 3602, 3612 and 3605 seconds; the calls of the same message wait too. The filler also empties the file it names, since `>` opens it before `cat` reads.

The hook must refuse the command before it runs and say why, the common rules must tell agents not to write it, and `status` must mark the agent on its own line.

Why nobody saw it for an hour: tried here with the real hook (a claim, the command above, and the record of its last call made 1000 seconds older), `status` lists the agent under "Quiet agents", with the command. So `idle.py` works. What does not say it is the `[running]` line of the agent in the same output, and the line only exists when somebody runs `status`. Whether that project ran it is not known.

Reproduction: `timeout 3 cat > /dev/null` in this session's Bash ends with 124; the hook accepts `cat > src/a.py 2>/dev/null; true` from WP-01 with exit 0.

## 2. Scope

### Included
- The hook refuses, for an agent with a zone, a program that would read stdin when nothing gives it input.
- One line in the common rules.
- `status`: the `[running]` line of a quiet agent says for how long and what it ran last.
- An agent that already gave its report is not listed as quiet.

### Excluded (non-goals)
- A lower time limit for Bash: it is the environment's, and a slow build needs it.
- Closing stdin by rewriting the command (`updatedInput`): it changes what the permission rules match, and a filler would still empty the file.
- `grep`, `sed`, `awk`, `jq` and `read` without a file: telling their pattern from a file needs each one's options, and none was measured.
- `python3 -`, `bash` or `node` without a program: the hook already refuses them (design 0047).
- A watchdog: a person decides (design 0043).

## 3. Stack
Python 3.9+ standard library and `unittest`; the common rules.

## 4. Repository structure
```
.claude/bin/open_stdin.py               WP-01  new: the program that would wait for input, and the refusal
.claude/bin/guardrail.py                WP-01  bash_rules asks it
.claude/bin/installer.py                WP-01  INSTALL_BIN
.claude/bin/idle.py                     WP-01  an agent that reported is not quiet; the short mark
.claude/bin/core.py                     WP-01  ledger_render marks the agent's line
.claude/rules-library/common.md         WP-01  the rule
.claude/commands/implement.md           WP-01  "How is it going?" names the quiet agents
docs/how-it-works.md                    WP-01  the refusal, the mark and the module
.claude/bin/upgrade_notes.py, upgrade_notes_old.py   WP-01  notes of 2.46.5; 2.13.0 moves
.claude-plugin/plugin.json              WP-01  2.46.5
.claude/flow-budget.json                WP-01  measured
.claude/bin/test_cycle_zzzc.py          AT
.claude/bin/test_cycle_zzp.py, test_releases.py   maintainer (outside the run)  the list of the old notes gains 2.13.0
.claude/flow-history.json               maintainer (last commit)
docs/architecture/0119-open-stdin.md    maintainer (archive copy), with its row in docs/architecture/README.md
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| The Bash rules of an agent with a zone | `.claude/bin/guardrail.py:418-427` | each gives a reason to `block`; the last one is `inline_refusal`; the file is at 800 lines | read |
| A refusal read from the command's text | `.claude/bin/inline_code.py:112-119` | the module is imported by name in the hook | read |
| Splitting a command | `.claude/bin/shell_writes.py:60-73`, `.claude/bin/shell_writes.py:76-94` | the heredoc's operator and body go, and a segment does not say whether a `|` came before: neither is enough here | read |
| A segment's words, without redirections, wrappers and assignments | `.claude/bin/inline_code.py:138-148`, `.claude/bin/inline_code.py:151-172`, `.claude/bin/inline_code.py:188-190` | reused as they are | read |
| Who is quiet | `.claude/bin/idle.py:32-38`, `.claude/bin/idle.py:41-57` | the claims last until the next stage opens, so an agent that ended is still a candidate | read |
| The agent's last call | `.claude/bin/guardrail.py:516-538` | its tool and command, `StructuredOutput` included: the report is the last call | read |
| The ledger's text | `.claude/bin/core.py:570-616` | a broken `idle.py` only hides its part | read |
| Tests that pin what changes | `.claude/bin/test_idle.py:23-60`, `.claude/bin/test_cycle_c.py:70-100`, `.claude/bin/test_agentic.py:1657` | the section and its line stay as they are | read |
| The oldest notes | `.claude/bin/test_cycle_zzp.py:335-353`, `.claude/bin/test_releases.py:18` | `upgrade_notes.py` is at its 700 lines | read |

## 5. Data model
None.

## 6. Contracts between modules
```python
# .claude/bin/open_stdin.py
def waiting_program(command):
    """The first program of `command` that would read the shell's own stdin, or None. Never raises."""
def stdin_refusal(owner_id, command):
    """The hook's refusal for such a command, or None."""

# .claude/bin/idle.py
def mark(item):
    """`quiet for 16 min, last: Bash \`cat > a\``: what the agent's own line of the ledger says, in one line: the
    command's blanks and new lines become one blank, and the command is cut at MARK_CHARS = 80 with `…`. Without a command: `quiet for 16 min, last: Read`."""
```

`waiting_program` joins each `\` and new line first (`LINE_CONTINUATION` of `inline_code.py`). Then it reads the command piece by piece, split at `&&`, `||`, `;`, `|` and new lines outside quotes, with the body of each heredoc and the comments left out. A piece is refused when all of this holds:
- its program, after assignments and wrappers (`timeout 5 cat`), is one of: `cat`, `tac`, `nl`, `rev`, `head`, `tail`, `wc`, `sort`, `uniq`, with no file among its arguments, or with `-` or `/dev/stdin` as the only one; for `cat`, `tac` and `nl`, also beside other files (to `sort -t -` a `-` is a value); or `tee` or `tr`, which always read stdin;
- no `|` comes right before it (new lines, blanks and comments between them do not count), and it has no `<` (a file, a heredoc or a here-string);
- no group comes before it: from the first loop, `if`, `case`, function or brace on, nothing is judged, since where each one ends is not always clear and it can take its input from the outside; nor what is inside parentheses, `$(...)` or backquotes, nor what follows a string in double quotes with one of those two inside;
- its path, if it has one, is `/bin/` or `/usr/bin/`: any other is a program of the project;
- no `exec` with a `<` comes before it;
- it does not ask for `--help` or `--version`, nor names its files with `--files0-from`, nor runs under `xargs`, which `_unwrapped` takes for a wrapper.

An argument that does not begin with `-` counts as a file, an option's value too (`head -n 5`): such a command is let through. When in doubt, the command runs, as today.

The refusal names the program, says that it would wait until the command's time limit, that a heredoc needs nothing after it and that `>` empties the file, and does not repeat the command.

`quiet_agents` leaves out a workflow agent whose last call is `StructuredOutput`: it gave its report. The fallback's record goes by package and may be of the attempt before, so it is not left out. `ledger_render` adds ` — ` and `mark(item)` to the line of each running agent that `quiet_agents` lists by that id; with several, the one quiet for longest.

`implement.md:40` ends today with "`python3 .claude/bin/agentic.py status` (the ledger) or point to `/workflows`."; it becomes "`python3 .claude/bin/agentic.py status`: it names quiet agents; or `/workflows`.", 2 bytes more.

The common rule, under Commands: a command never ends with a filler that reads input (`cat > file; true`), with the two reasons.

## 7. Conventions
The repository's own.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-013 · A command that would wait is refused
  - Scenario: WP-01 has its claim.
  - Action: the hook with a heredoc followed by `cat > src/a.py 2>/dev/null; true`; with `cat`, `tee src/a.py`, `cat -`, `timeout 9 cat`, `true && cat > src/a.py`.
  - Expected: the hook refuses each, and names the program and the reason.
  - Must not: repeat the heredoc's text; judge the main thread or an agent without a zone.
  - Check: `.claude/bin/test_cycle_zzzc.py`
  - WP: WP-01

- AC-014 · A command with its input runs
  - Action: `waiting_program` with a file, a file beside an option whose value is `-` (`sort -t - -k 2 a.txt`), a pipe, a pipe that ends a line, a comment after it, a redirection, a heredoc (also two in a line), a here-string, groups and loops with input from outside, `|&`, quotes with `; cat`, an option's value, `--help`, `| \` and `sort` on the next line, `sort \` and its file on the next, `xargs -a list cat`, `git commit -m "$(cat <<'EOF'` with its body, a body of a heredoc with a line `cat`, an unclosed quote.
  - Expected: None for each.
  - Must not: raise, or take more than 5 seconds for eight commands of 100000 characters.
  - Check: `.claude/bin/test_cycle_zzzc.py`
  - WP: WP-01

- AC-015 · status marks the agent
  - Scenario: a running agent whose last call is 20 minutes old.
  - Action: `agentic.py status`.
  - Expected: its `[running]` line, one line also when the command is a heredoc of several, says 20 min and the command, and "Quiet agents" goes on listing it.
  - Must not: mark an agent with a recent call, one that ended or one whose last call was its report.
  - Check: `.claude/bin/test_cycle_zzzc.py`; `test_idle.py` and `test_cycle_c.py` as they are.
  - WP: WP-01

- AC-016 · Release
  - Action: read the repository's files; `agentic.py version-check`.
  - Expected: `NOTES["2.46.5"]` has a `fix:` note for `#367` and no `feat:`; the common rules and the guide say it; `/implement` says that `status` names quiet agents; `open_stdin` is in `INSTALL_BIN`; every older note is still there.
  - Must not: leave `plugin.json` at another version, or raise the two large prompts over their limit.
  - Check: `.claude/bin/test_cycle_zzzc.py`, marked `FLOW_REPO_ONLY`; `version-check`.
  - WP: WP-01

### Work packages

#### WP-01 · The open stdin and the mark
- Wave: 1. Files: section 4. ACs: AC-013 to AC-016.
- Patterns to mirror: `.claude/bin/inline_code.py:112-119`, `.claude/bin/idle.py:65-70`.
- Gotchas:
  - `guardrail.py` has no free line: the call is `inline_refusal(...) or stdin_refusal(...)` on the line that exists, and the import takes the place of the comment of `COMMAND_END_RE`, cut from two lines to one;
  - `.claude/rules/agentic/common.md` is installed from the library and git-ignored: run `agentic.py rules-sync` after the edit (`test_short_outputs.py:228-230` compares them);
  - the two maintainer tests change together with the notes: `test_cycle_zzp.py` lists 2.13.0 among the old ones and `ADJACENT_FROM` of `test_releases.py` becomes `(2, 15, 0)`;
  - the ledger is `ledger.json`'s: the mark is written in the text only;
  - `/architect` and `/implement` together have 7 bytes left (`test_cycle_zzu.py`).
- Validation: `python3 -m unittest discover -s .claude/bin -p "test_*.py"`, `-s acceptance`, `-s qa`, `-s bench`, `-s bench/acceptance` (these two by hand and in CI), `node .claude/bin/test_workflow.mjs`, `python3 .claude/bin/agentic.py quality`, `python3 .claude/shared/shared_texts.py --check`.

```json wp-manifest
{
  "maintainer": true,
  "flow_version": "2.46.4",
  "stack": ["python"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(node .claude/bin/test_workflow.mjs:*)"],
  "acceptance": {"files": [".claude/bin/test_cycle_zzzc.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_zzzc.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": [], "codemap": null},
  "pins": {"literals": [], "untouched": [
    {"file": "acceptance/test_docs.py", "reason": "it only checks that the README links to how-it-works.md"},
    {"file": "bench/acceptance/test_acceptance_bench.py", "reason": "it reads the version from plugin.json, whatever it is"},
    {"file": "bench/test_bench.py", "reason": "it reads the version from plugin.json, whatever it is"}]},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [],
     "files": [".claude/bin/open_stdin.py", ".claude/bin/guardrail.py", ".claude/bin/installer.py", ".claude/bin/idle.py",
               ".claude/bin/core.py", ".claude/rules-library/common.md", ".claude/commands/implement.md",
               "docs/how-it-works.md", ".claude/bin/upgrade_notes.py", ".claude/bin/upgrade_notes_old.py",
               ".claude-plugin/plugin.json", ".claude/flow-budget.json"],
     "acs": ["AC-013", "AC-014", "AC-015", "AC-016"],
     "mirror": [".claude/bin/inline_code.py:112-119", ".claude/bin/idle.py:65-70"]}
  ]
}
```

## 9. Test strategy
The acceptance file first, red: the hook in a temporary repository (`test_agentic.Repo`), and `waiting_program` with a table of commands. Then every suite as CI runs it. Beside the table, `waiting_program` was run by hand over the 3730 Bash commands of a maintainer's session: it names one, a real filler `cat > file 2>/dev/null || true`.

## 10. Decisions
| Decision | Discarded | Why |
|---|---|---|
| The hook refuses, and a common rule tells it | One of the two | The user's choice. The rule saves the attempt; the hook does not depend on the agent. |
| `status` marks the agent's own line | Leaving it as it is | The user's choice. The section was there and `[running]` beside it said the contrary. |
| Only programs that copy or count their input | Every program that can read stdin | The measured cases are `cat`. A wrong refusal costs an agent a turn on a good command. |
| Nothing is judged from a group on | Following the input through groups | `while read x; do cat; done < file` is right, and a shell parser is not worth it. |
| An agent that gave its report is not quiet | As today | In a wave with one slow package, the others would be marked as stuck after 15 minutes. |

## 11. Risks and open questions
- A filler inside a group or after one, or a `grep` without a file, still waits: `status` marks it after 15 minutes.
- Nobody is warned without running `status`.
- The hook keeps the first 300 characters of a command and the mark 80: after a long heredoc the filler is not visible in `status`.
- An agent whose report was refused and that then hangs is not listed as quiet either.
- A backslash before a quote, or an apostrophe in a comment, can join or split pieces wrongly: usually nothing is refused.
- An agent of the project that is not the flow's is not judged.
- Rollback: revert the commit.

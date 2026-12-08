# Architecture: callers prints a bounded list and seq bounds its whole line, so a green verify is never lost (issue 212; agentic-flow 2.24.20)
Type: fix · Size: standard

## 1. Goal

The workflow runs `agentic.py seq verify + open-stage review + callers` through the gatekeeper. In xmm-test-tool nightly cycle 30 (runs `wf_f4301d12-9a8` and `wf_b7be83ea-9e9`), verify passed. Even so, the run stopped with "the gatekeeper returned no usable result".

The line `seq` prints was about 30 KB, mostly from `callers`. Claude Code saved the output to a file and showed the gatekeeper only a 2 KB preview, so the JSON was lost.

Two outputs have no bound today:
- `callers` prints up to 80 entries of up to 160 characters of text each (`repo_scan.py:178-182`);
- `seq` keeps each step's last JSON line whole (`launch.py:466-475`).

After this fix:
- `callers` writes its whole JSON to `.claude/state/runs/callers.json` and prints a list that fits 6000 characters, and the reviewer is told where the whole list is;
- `seq` writes its whole JSON to `.claude/state/runs/seq.json` and prints a line of at most 24000 characters whenever its steps' JSON lines fit.

Reproduction: on `main`, the `callers` JSON of 80 callers with 160-character lines prints more than 6000 characters (AC-002). On `main`, `seq`'s printed line for a verify JSON of 11900 characters, a callers JSON of 5900 characters and 8000 characters of text before them is longer than 24000 characters (AC-001).

## 2. Scope

### Included
- `launch.bounded_seq` and `seq` writing `runs/seq.json`.
- `repo_scan.bounded_callers` and `callers` writing `runs/callers.json`.
- The reviewer prompt's truncated sentence, in both engines, with a conformance scenario.
- Release 2.24.20.

### Excluded (non-goals)
- `pipeline-plan`'s line, whose `rules_text` can be long (not measured). Its JSON is kept whole as today.
- The fallback engine's gate (`launch.py:641-642`), which calls `run_steps` in process. No tool limit applies there, and it does not print.
- The gatekeeper agent's own handling of a saved output.

## 3. Stack
Python 3.9+ (standard library only), and the Node.js the CI uses for `test_workflow.mjs`.

## 4. Repository structure
```
.claude/bin/launch.py                    WP-01  SEQ_PRINT_MAX, bounded_seq, seq writes runs/seq.json
.claude/bin/repo_scan.py                 WP-01  CALLERS_PRINT_MAX, bounded_callers, callers writes runs/callers.json
.claude/bin/test_agentic.py              WP-01  the 80-callers test reads the whole list from runs/callers.json
.claude/bin/pipeline_parts.py            WP-02  CALLERS_TRUNCATED names the whole list's path
.claude/workflows/agentic-implement.js   WP-02  the same sentence
.claude/bin/conformance.json             WP-02  scenario "truncated callers name the whole list"
docs/how-it-works.md                     WP-03
.claude-plugin/plugin.json               WP-03  2.24.20
.claude/bin/upgrade.py                   WP-03  NOTES["2.24.20"]
.claude/flow-budget.json                 WP-03
.claude/bin/test_acceptance_v222.py      WP-03  its version pin
.claude/bin/test_cycle_s.py              AT
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| `cap_output` cuts a step's output to `SEQ_OUTPUT_CAP` (12000), but keeps a JSON last line whole | `.claude/bin/launch.py:466-475` | Unchanged; `bounded_seq` works on the result | read |
| `seq` builds `{"ok", "steps"}` and prints it in one line; its exit code is the first failing step's | `.claude/bin/launch.py:494-511` | It prints `bounded_seq(...)` and writes the whole payload first; exit code unchanged | read |
| `bounded` / `print_bounded` trim a JSON step by step, mark `trimmed` and `full`, and write the whole JSON under `runs/` | `.claude/bin/verification.py:553-573` | The pattern to mirror | read |
| `callers` prints `{changed, symbols, callers, truncated}` and always exits 0; on an error it prints `EMPTY_CALLERS` plus `error` | `.claude/bin/repo_scan.py:287-298`, `.claude/bin/repo_scan.py:186` | The success path writes the whole JSON, then prints `bounded_callers`; the error path is unchanged | read |
| `find_callers` caps at 10 callers per symbol and 80 in total, and sets `truncated` | `.claude/bin/repo_scan.py:242-285` | Unchanged | read |
| The engines read a step's last line that starts with `{` | `.claude/workflows/agentic-implement.js:111-114`, `.claude/bin/pipeline_parts.py:10-16` | A `"[trimmed]\n"` prefix before the JSON line keeps it parseable | read |
| The reviewer's callers sentence and its truncated suffix | `.claude/bin/pipeline_parts.py:64-68`, `.claude/workflows/agentic-implement.js:929-933`, `.claude/bin/pipeline.py:488-490` | The suffix changes in both, word for word. `pipeline.py` only refers to `CALLERS_TRUNCATED` and is not changed | read |
| The scenario "callers reach the reviewer" sets the `callers` answer through `gate_fail` | `.claude/bin/conformance.json:979-1006` | The new scenario mirrors it with `"truncated": true` | read |
| `test_caps_per_symbol_and_in_total_set_truncated` expects 80 printed callers | `.claude/bin/test_agentic.py:948-957` | It must read the 80 from `runs/callers.json`; the printed list is shorter | read |
| `STATE` is `.claude/state` under `ROOT`; `launch.py` imports it from `core`, and `repo_scan.py` does not yet | `.claude/bin/core.py:42`, `.claude/bin/launch.py:21-22`, `.claude/bin/repo_scan.py:13-16` | `repo_scan.py` adds `STATE` to its `core` import | read |

## 5. Data model

```python
# callers, printed when its JSON is longer than CALLERS_PRINT_MAX:
{"changed": [...], "symbols": {...}, "callers": [<the first entries that fit>], "truncated": True,
 "trimmed": True, "full": ".claude/state/runs/callers.json"}
# seq, printed when its line is longer than SEQ_PRINT_MAX:
{"ok": ..., "steps": [{"cmd", "exit_code", "output": "[trimmed]\n<the output's last JSON line>"}],
 "trimmed": True, "full": ".claude/state/runs/seq.json"}
```

## 6. Contracts between modules

```python
# .claude/bin/repo_scan.py
CALLERS_PRINT_MAX = 6000
def bounded_callers(data, full_path):  # full_path: str | None
    """The JSON text of a callers answer within CALLERS_PRINT_MAX, returned unchanged when it fits. When longer:
    1. trimmed=True is added, and full=full_path unless full_path is None;
    2. `changed` becomes [] and `symbols` {} (neither engine reads them; the whole answer is on disk);
    3. if still longer, callers are dropped from the end, keeping at least one, until it fits, and truncated=True.
       The kept ones stay a prefix of the whole list, in order, and their text is never edited.
    One caller is at most CALLER_TEXT_MAX characters of text, so a non-empty list never empties. Pure."""
# .claude/bin/launch.py
SEQ_PRINT_MAX = 24000
def bounded_seq(payload, full_path):  # full_path: str | None
    """The JSON line of {"ok", "steps"} within SEQ_PRINT_MAX, returned unchanged when it fits. When it does not fit:
    1. each step's output becomes "[trimmed]\n" plus its last line whose strip() starts with "{" (the engines'
       own test, agentic-implement.js:112), or its last 500 characters when it has none;
    2. trimmed=True is added, and full=full_path unless full_path is None;
    3. the line is returned even if still longer: a JSON line is never cut.
    `ok`, `cmd` and `exit_code` never change. Pure."""
```

- `callers()` writes `json.dumps(data, ensure_ascii=False, indent=2)` to `STATE / "runs" / "callers.json"` (creating the folder) before it prints `bounded_callers(data, ".claude/state/runs/callers.json")`.
- `seq()` writes its whole payload, with every step's output as `cap_output` left it, to `STATE / "runs" / "seq.json"` before it prints `bounded_seq(...)`.
- Each write has its own `try/except OSError`, outside `callers()`'s broad `except Exception`. When the write fails, the bounded line is still printed with `full_path=None` (no `full` key), and the command never stops.
- Truncated callers sentence, the same text in both engines:

```text
" The list is truncated; the whole list is in .claude/state/runs/callers.json."
```

## 7. Conventions
- Mirror `verification.bounded` / `print_bounded`.
- The same texts in both engines.
- Lines of at most 120 characters.
- Tests named `test_ac_00N_<behaviour>`.
- Archived by hand as `docs/architecture/0058-bounded-callers-and-seq.md`.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · seq never loses a step's verdict to an oversize line (#212)
  - Scenario: a payload of three steps:
    - `verify`: 8000 characters of text, then the JSON line of `{"ok": true, "pad": "x" * N}` with N chosen so the
      line is 11900 characters;
    - `open-stage review`: a short text;
    - `callers`: the JSON line of `{"callers": [], "pad": "y" * M}`, 5900 characters.
  - Action: `launch.bounded_seq(payload, ".claude/state/runs/seq.json")`.
  - Expected:
    - the line is at most 24000 characters, and it parses;
    - the last `{` line of each step's output is the original step's JSON;
    - `trimmed` is true and `full` is the path;
    - a payload under 24000 characters comes back unchanged, with no `trimmed`;
    - with `full_path=None`, the trimmed line has no `full` key;
    - `agentic.py seq callers + callers` in a temporary repo writes `.claude/state/runs/seq.json`, holding both steps.
  - Must not:
    - change `ok`, `cmd` or `exit_code`;
    - cut a JSON line.
  - Check: `test_cycle_s.py`. It fails on `main`, where `bounded_seq` does not exist.
  - WP: WP-01

- AC-002 · callers prints a bounded list and keeps the whole one on disk (#212)
  - Scenario:
    - a temporary repo (`test_agentic.Repo`) has 9 symbols, each called 11 times;
    - each calling line is about 150 characters long.
  - Action: `agentic.py callers`.
  - Expected:
    - the printed line is at most 6000 characters;
    - its `callers` are a prefix of the 80 in `.claude/state/runs/callers.json`;
    - `truncated` and `trimmed` are true, and `full` is `.claude/state/runs/callers.json`;
    - `changed` is `[]` and `symbols` is `{}` in the printed line; the file keeps them;
    - `bounded_callers` returns a short answer unchanged, and with `full_path=None` a trimmed one has no `full`.
  - Must not:
    - exit with anything but 0;
    - print an empty `callers` list when the whole list has entries.
  - Check: `test_cycle_s.py`. It fails on `main`, where the printed line is longer.
  - WP: WP-01

- AC-003 · The reviewer is told where the whole list is, the same in both engines
  - Scenario: the conformance scenario `truncated callers name the whole list`, which is "callers reach the reviewer" with `"truncated": true`.
  - Expected:
    - both engines agree on `prompts`, `result` and `pending`;
    - the reviewer's prompt holds `.claude/state/runs/callers.json`.
  - Must not: name the path when `truncated` is false.
  - Check: `test_cycle_s.py`, running `test_pipeline.run_scenario` and `node test_workflow.mjs --dump` and comparing
    the two, as `.claude/bin/test_cycle_j.py:29-43` does.
  - WP: WP-02

- AC-004 · Docs and release 2.24.20
  - Expected:
    - the version is at least 2.24.20;
    - `NOTES["2.24.20"]` sits directly before `"2.24.19"` and names `212`;
    - `docs/how-it-works.md` holds `callers.json` and does not hold `2.24.20`;
    - no `plugin[` line in `test_acceptance_v222.py` names `2.24.19`;
    - `quality` exits 0.
  - Must not: pin the version in the docs.
  - Check: `test_cycle_s.py`, skipped outside the flow's repo.
  - WP: WP-03

### Work packages

#### WP-01 · callers and seq bounded

- Wave: 1.
- Files:
  - `.claude/bin/launch.py`;
  - `.claude/bin/repo_scan.py`;
  - `.claude/bin/test_agentic.py`.
- ACs: AC-001, AC-002.
- Patterns to mirror: `.claude/bin/verification.py:553-573`, `.claude/bin/launch.py:494-511`.
- Gotchas:
  - `bounded_callers` only drops entries; it never edits their text.
  - `json.dumps` of the step outputs inside `seq` escapes quotes: measure the printed line, not the parts.
- Validation:
  - `python3 -m unittest discover -s .claude/bin -p test_agentic.py`;
  - `python3 -m unittest discover -s .claude/bin -p test_cycle_s.py -k ac_001 -k ac_002`.

#### WP-02 · The reviewer's truncated sentence

- Wave: 1.
- Files:
  - `.claude/bin/pipeline_parts.py`;
  - `.claude/workflows/agentic-implement.js`;
  - `.claude/bin/conformance.json`.
- ACs: AC-003.
- Patterns to mirror: `.claude/bin/conformance.json:979-1006`.
- Gotchas:
  - The conformance comparison checks the prompts word for word.
  - `quality.py` lets the JS file (over 800 lines) grow by at most 30 lines over its stored size: WP-02 changes one string, so it adds none.
- Validation:
  - `node .claude/bin/test_workflow.mjs`;
  - `python3 -m unittest discover -s .claude/bin -p test_pipeline.py`.

#### WP-03 · Docs and release 2.24.20

- Wave: 2.
- Files:
  - `docs/how-it-works.md`;
  - `.claude-plugin/plugin.json`;
  - `.claude/bin/upgrade.py`;
  - `.claude/flow-budget.json`;
  - `.claude/bin/test_acceptance_v222.py`.
- ACs: AC-004.
- Patterns to mirror: `.claude/bin/upgrade.py:156-161`.
- Precondition: PR #211 (2.24.19) is merged and main is merged into this branch.
- `.claude/flow-budget.json`: set `code_lines` and `prompt_bytes` to `test_lean.code_lines(ROOT)` and
  `test_lean.prompt_bytes(ROOT)` after WP-01 and WP-02, with a `why` naming 2.24.20 and issue 212
  (`.claude/bin/test_lean.py:56-73` checks it).
- Validation: `python3 -m unittest discover -s .claude/bin -p test_lean.py`, and `test_cycle_s.py -k ac_004`.

```json wp-manifest
{
  "maintainer": true,
  "stack": ["python", "typescript"],
  "allow_bash": ["Bash(python3 -m unittest:*)", "Bash(node .claude/bin/test_workflow.mjs)", "Bash(python3 .claude/bin/agentic.py quality)"],
  "acceptance": {"files": [".claude/bin/test_cycle_s.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_s.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": ["docs/assets/"], "codemap": null},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [], "files": [".claude/bin/launch.py", ".claude/bin/repo_scan.py", ".claude/bin/test_agentic.py"],
     "acs": ["AC-001", "AC-002"], "mirror": [".claude/bin/verification.py:553-573", ".claude/bin/launch.py:494-511"]},
    {"id": "WP-02", "wave": 1, "depends_on": [], "files": [".claude/bin/pipeline_parts.py", ".claude/workflows/agentic-implement.js", ".claude/bin/conformance.json"],
     "acs": ["AC-003"], "mirror": [".claude/bin/conformance.json:979-1006"]},
    {"id": "WP-03", "wave": 2, "depends_on": ["WP-01", "WP-02"], "files": ["docs/how-it-works.md", ".claude-plugin/plugin.json", ".claude/bin/upgrade.py", ".claude/flow-budget.json", ".claude/bin/test_acceptance_v222.py"],
     "acs": ["AC-004"], "mirror": [".claude/bin/upgrade.py:156-161"]}
  ]
}
```

## 9. Test strategy
The pure functions and a temporary repo for `callers`, the conformance scenario, and the release checks. `test_cycle_s.py` is written first. The plan is executed by hand.

## 10. Decisions

| Decision | Discarded | Why |
|---|---|---|
| Bound `callers` itself and the total `seq` line (the user's choice) | Only a total `seq` bound | Without the first, `seq` would have to cut callers without telling the reviewer |
| `CALLERS_PRINT_MAX` 6000, `SEQ_PRINT_MAX` 24000 | 25 KB total, as the report suggests | Verify is at most 12000 and escaping grows it. 12000 + 6000, both escaped, plus short steps stays under 24000, below the report's 25 KB |
| Keep each step's last JSON line whole | Cut JSON | A cut JSON is the lost verdict this fixes |
| The reviewer reads the whole list from `runs/callers.json` | Only "the list is truncated" | Read-only agents can read `.claude/state/` |
| Always write `runs/seq.json` and `runs/callers.json` | Write only when over the bound | Simpler, and the last answer is always on disk |
| Version 2.24.20 | 2.25.0 | A fix |

## 11. Risks and open questions
- `pipeline-plan`'s line in the prepare `seq` can still be long (not measured). If a project's rules push it past the tool's limit, the same loss can happen at start. That stays a follow-up if it shows up.
- WP-03 is blocked until PR #211 (2.24.19) is merged and main is merged into this branch. Check before WP-03:
  `grep -c '"2.24.19"' .claude/bin/upgrade.py` prints 1.
- Rollback: install 2.24.19.

## Annex A · Conflict scan

| Pair | Shared contract | Conflict |
|---|---|---|
| WP-01 · WP-02 | The `callers` JSON's `truncated` key: WP-01 sets it, and WP-02's sentence reads it | None: the key and its meaning are unchanged; WP-01 only adds `trimmed` and `full`, which the engines ignore |
| WP-01's tests · its code | `test_agentic.py:948-957` pins the printed count of 80 | WP-01 owns both and moves the count to `runs/callers.json` |

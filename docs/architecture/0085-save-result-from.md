# Architecture: save-result reads the Workflow task's output file itself, as UTF-8 (issue 267; lot 270; agentic-flow 2.29.2)
Type: fix · Size: small

Executed by hand by the maintainer, tests first: `test_cycle_zs.py` failed on main 20e3fdb and passes with the fix.

## 1. Goal

On Windows, the launcher extracted the run's result from the Workflow task's output file (which also holds other lines, with characters such as `│` and `✓` outside cp1252) and printed or piped it, and the console raised `UnicodeEncodeError` (xmm-next cycle 40, 2.28.1). After this change `save-result --from <task output> [--run RUN_ID]` reads that file itself as UTF-8 (errors replaced), takes the whole text when it is the JSON, else the last JSON object starting a line that holds `result`, unwraps it as today, saves it, and leaves the file in place. `/implement` uses it whenever the completion names the output file; writing `.agentic-result.json` stays the fallback.

Hypotheses:
1. The error is in the launcher's printing, not in `save-result`: `agentic.py` already sets UTF-8 stdio (`compat.utf8_stdio`, called first in `main`) and reads files as UTF-8.
2. Nothing lets `save-result` read the task's file: confirmed, it reads only `.agentic-result.json` or stdin (`agentic.py:355-368`).

Reproduction: a task output with a banner line, the wrapped result JSON and a closing line, all with `│` and `✓`; `save-result --from <it>` under `PYTHONIOENCODING=cp1252` is a usage error today.

## 2. Scope

### Included
- `agentic.py`: `--from` in `_save_result_args`, `_result_in(text)`, the read in `cmd_save_result`; the usage text.
- `implement.md` section 3, a note, 2.29.2, the budget.

### Excluded (non-goals)
- Deleting the task's file (it is Claude Code's).
- The fallback engine, which saves its result itself.

## 4. Repository structure
```
.claude/bin/agentic.py              WP-01  save-result --from; _result_in
.claude/commands/implement.md       WP-01  section 3 uses --from
.claude/bin/upgrade_notes.py        WP-01  NOTES["2.29.2"]
.claude-plugin/plugin.json          WP-01  2.29.2
.claude/flow-budget.json            WP-01  measured; 0085 in the why
.claude/bin/test_native_usage.py   WP-01  pins the usage text: updated
.claude/bin/test_cycle_zs.py        AT
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| save-result | `.claude/bin/agentic.py:313-395` | `_save_result_args`, `_unwrapped`, `cmd_save_result` | read |
| UTF-8 stdio | `.claude/bin/compat.py:104-109` | Called first in `main` | read |
| The existing tests | `.claude/bin/test_cycle_q.py:66-90` | Only `.agentic-result.json` at the root is read and deleted | read |

## 6. Contracts between modules

```python
# .claude/bin/agentic.py
def _save_result_args(args):  # -> (FILE or None, RUN_ID or None, TASK_OUTPUT or None); FILE and --from exclude
def _result_in(text):  # -> dict or None: the whole text as JSON, else the last JSON object starting a line with "result"
# save-result --from PATH: no result → exit 1, "save-result: no run result (a JSON object with "result") in PATH."
```

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · The result is found and saved from the task's file
  - Expected: a file with other lines around the wrapped result, or the bare JSON, under `PYTHONIOENCODING=cp1252`: exit 0, `runs/workflow-result.json` holds `result: OK` and the `│ ✓` detail, and the file still exists.
  - Must not: print the raw output; delete the task's file.
  - Check: `test_cycle_zs.py`. Fails before the change.
  - WP: WP-01

- AC-002 · Errors
  - Expected: a file with no JSON object holding `result` exits 1 with `no run result` and saves nothing; a FILE with `--from` is a usage error.
  - Check: `test_cycle_zs.py`.
  - WP: WP-01

- AC-003 · The launcher and the note
  - Expected: implement.md says `save-result --from`; `NOTES["2.29.2"]` names 267.
  - Check: `test_cycle_zs.py`.
  - WP: WP-01

### Work packages

#### WP-01 · save-result --from
- Wave: 1. Files: section 4. ACs: AC-001 .. AC-003.
- Patterns to mirror: `.claude/bin/agentic.py:313-395`.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_cycle_zs.py`; `python3 -m unittest discover -s .claude/bin -p test_cycle_q.py`.

```json wp-manifest
{
  "maintainer": true,
  "flow_version": "2.29.2",
  "stack": ["python"],
  "allow_bash": ["Bash(python3 -m unittest:*)"],
  "acceptance": {"files": [".claude/bin/test_cycle_zs.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_zs.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": ["docs/assets/"], "codemap": null},
  "pins": {"literals": ["Uso: save-result [FILE] [--run RUN_ID]"], "untouched": [{"file": "bench/acceptance/test_acceptance_bench.py", "reason": "it reads the version from plugin.json, whatever it is"}, {"file": "bench/test_bench.py", "reason": "it writes its own plugin.json in a temp dir"}]},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [],
     "files": [".claude/bin/agentic.py", ".claude/bin/test_native_usage.py", ".claude/commands/implement.md", ".claude/bin/upgrade_notes.py", ".claude-plugin/plugin.json", ".claude/flow-budget.json"],
     "acs": ["AC-001", "AC-002", "AC-003"], "mirror": [".claude/bin/agentic.py:313-395"]}
  ]
}
```

## 10. Decisions

| Decision | Discarded | Why |
|---|---|---|
| `--from` reads the task's file | Tell the launcher to set PYTHONIOENCODING | The launcher's own printing is the problem; this removes the step |
| The last JSON object starting a line that holds `result` | A stricter parser of the task's format | The format is Claude Code's and may change; this needs only the JSON to start a line |

## 11. Risks and open questions
- A log line starting with `{` and holding `result` is not taken over the Workflow wrapper (`summary`, `agentCount`, `logs`), which wins when present; the test covers a stray line after it.
- Rollback: install 2.29.1.

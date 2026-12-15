# Architecture: the pins scan skips tests that are not in HEAD (issue 263; lot 270; agentic-flow 2.29.0)
Type: fix · Size: small

## 1. Goal

On a relaunch, `validate`'s pins scan (#242) counted the acceptance files the cycle's own wave 0 had just written as tests that pin old values; five had to be declared in `pins.untouched` by hand (xmm-next cycle 40, 2.28.1). After this change the scan reads only tests that exist in `HEAD`: a test that is not there was created by this cycle and pins no old value.

Hypotheses:
1. The scan reads every test file, new or old: confirmed, `pin_hits` lists `test_files(manifest, source_files())` (`pins_scan.py:68-82`).
2. The run's own files are not owned by a package: confirmed, they are the acceptance zone's.

Reproduction: a committed repo, a package owning `docs/guide.md`, a new uncommitted `acceptance/test_ac_001.py` that reads it: `validate` exits 1 with a `pins:` error.

## 2. Scope

### Included
- `pins_scan.in_head()` and its use in `pin_hits`; a note; the docs.

### Excluded (non-goals)
- The run's file list (`stage.run_files`), which the issue proposed: it depends on the run id, which a fresh `/implement` has not reset when `validate` runs, so the previous run's files would be skipped. `HEAD` covers every new test, QA's included.

## 3. Stack
Python 3.9+, standard library.

## 4. Repository structure
```
.claude/bin/pins_scan.py          WP-01  in_head; pin_hits reads only tests in HEAD (no git or no commit: all)
docs/how-it-works.md              WP-01  the pins scan bullet
.claude/bin/upgrade_notes.py      WP-01  a line in NOTES["2.29.0"]
.claude/flow-budget.json          WP-01  code_lines as test_lean.py measures; 0081 in the why
.claude/bin/test_cycle_zo.py      AT
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| The scan | `.claude/bin/pins_scan.py:60-85` | `texts` built from `test_files(manifest, files)` when not given | read |
| Tests that write tests without committing | `.claude/bin/test_cycle_zf.py:93-125` | A `Repo` has no commit: `in_head()` is None and nothing is skipped | read |

## 6. Contracts between modules

```python
# .claude/bin/pins_scan.py
def in_head():  # -> set of str or None: `git ls-tree -r --name-only -z HEAD`; None without git or a first commit
# pin_hits(manifest, texts=None, files=None): when texts is None, only the tests in in_head() (all when it is None)
```

## 7. Conventions
- Mirror the module; lines ≤120. Archived as `docs/architecture/0081-pins-new-tests.md`.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · A test new in this cycle is not a pin; a test in HEAD still is
  - Expected: the reproduction exits 0 with no `pins:` line; with `tests/test_docs.py` committed, exit 1 with its `pins:` error.
  - Must not: skip tests in a repo without a commit (the tests of design 0072 stay green).
  - Check: `test_cycle_zo.py`. Fails before the change.
  - WP: WP-01

- AC-002 · The note
  - Expected: `NOTES["2.29.0"]` names 263.
  - Must not: drop the #261 line.
  - Check: `test_cycle_zo.py`.
  - WP: WP-01

### Work packages

#### WP-01 · New tests are not pins
- Wave: 1. Files: as section 4. ACs: AC-001, AC-002.
- Patterns to mirror: `.claude/bin/pins_scan.py:60-85`.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_cycle_zo.py`; `python3 -m unittest discover -s .claude/bin -p test_cycle_zf.py`.

```json wp-manifest
{
  "maintainer": true,
  "flow_version": "2.29.0",
  "stack": ["python"],
  "allow_bash": ["Bash(python3 -m unittest:*)"],
  "acceptance": {"files": [".claude/bin/test_cycle_zo.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_zo.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": ["docs/assets/"], "codemap": null},
  "pins": {"untouched": [{"file": "acceptance/test_docs.py", "reason": "it checks only that README links docs/how-it-works.md, which stays"}]},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [],
     "files": [".claude/bin/pins_scan.py", "docs/how-it-works.md", ".claude/bin/upgrade_notes.py", ".claude/flow-budget.json"],
     "acs": ["AC-001", "AC-002"], "mirror": [".claude/bin/pins_scan.py:60-85"]}
  ]
}
```

## 10. Decisions

| Decision | Discarded | Why |
|---|---|---|
| Skip tests not in HEAD | The run's file list (the issue's proposal) | No dependence on the run id; QA's new tests are covered too |

## 11. Risks and open questions
- A test committed during the cycle by hand counts as old again; the flow's agents never commit. A staged but uncommitted test is also not in HEAD, so it is skipped; the agents never stage either.
- Rollback: install 2.28.1.

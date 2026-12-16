# Architecture: validate warns when a test runs the repository's toolchain by its fixed path (issue 278; agentic-flow 2.33.0)
Type: change · Size: small

Executed by hand by the maintainer, tests first: `test_cycle_zza.py` failed on main 8053a3a and passes with the change.

## 1. Goal

In cycles 41 and 42 of xmm-next, every verify phase was green on Windows, but the MR pipeline on Linux failed with `fork/exec .../tools/go/bin/go: no such file or directory`. The failing test ran the repository's own toolchain by its repo-relative path, and that binary exists only on the developer's system.

After this change:
- `validate` warns when a test file names a repo-relative program that the manifest's commands run (`verify`, `acceptance.command`, and the `allow_bash` of the packages, the acceptance tests and QA) and that exists here as a file git does not track (a committed script reaches CI with the checkout; a downloaded toolchain does not). A name counts either whole, or as its parts quoted in a row (`filepath.Join(root, "tools", "go", "bin", "go")`).
- The test-author's rule 10 says to resolve tools the way the production code does: from `PATH` or an environment variable.

Reproduction: on 8053a3a, a repo whose `verify.tests` is `tools/go/bin/go test ./...`, with `svc/gen_test.go` holding `exec.Command("tools/go/bin/go", "run", ".")`, makes `validate` exit 0 with no warning about it.

## 2. Scope

### Included
- `lint_scan.py`: `toolchain_warnings(manifest, files=None)`, `_toolchains` and `_names`.
- `agentic.py`: the warning in `cmd_validate`.
- `test-author.md`: rule 10, and the same line in the common rules (`.claude/rules-library/common.md`, which rules-sync installs), so implementers and QA get it too.
- How-it-works, `NOTES["2.33.0"]`, `plugin.json` and the budget.

### Excluded (non-goals)
- Failing `validate` or the quality phase on such a test: a checked-in script can be portable.
- Programs on `PATH` (such as `go`), and toolchains that are not files in the repository.

## 3. Stack
Python 3.9+ standard library, `unittest`. See section 7.

## 4. Repository structure
```
.claude/bin/lint_scan.py          WP-01  toolchain_warnings
.claude/bin/agentic.py            WP-01  the warning in validate
.claude/agents/test-author.md     WP-01  rule 10
.claude/rules-library/common.md   WP-01  the same rule for every agent
docs/how-it-works.md              WP-01
.claude/bin/upgrade_notes.py      WP-01  NOTES["2.33.0"]
.claude-plugin/plugin.json        WP-01  2.33.0
.claude/flow-budget.json          WP-01  code_lines and prompt_bytes from test_lean
.claude/bin/test_cycle_zza.py     AT
```

## 4b. Existing code context

| What an implementer needs to know | Where it is (`file:lines`) | Pattern or rule | Source |
|---|---|---|---|
| The lint warning, same family | `.claude/bin/lint_scan.py:53-67` | A list of warning strings, `source_files()` | read |
| Test paths | `.claude/bin/core.py:135-136` | `TEST_PATH_RE` | read |
| validate's warnings | `.claude/bin/agentic.py:282-289` | Concatenated lists printed as `warning:` | read |
| Splitting a command | `.claude/bin/compat.py:89-93` | `compat.split` turns Windows backslashes into forward slashes | read |
| The test fixture | `.claude/bin/test_agentic.py:34-75` | `Repo(manifest)`, `repo.write`, `repo.run("validate")`, `MANIFEST` | read |

## 6. Contracts between modules

```python
# .claude/bin/lint_scan.py
def toolchain_warnings(manifest, files=None):  # -> ["<test files> run the repository's toolchain <path> by its path: ..."]
#   one per toolchain; at most 3 test files named; [] when the manifest runs no repo-relative program that exists
```

## 7. Conventions
The flow's own style wins over `.claude/rules/agentic/python.md`:
- no type annotations in `lint_scan.py` and `agentic.py`, as the rest of them;
- standard library only;
- lines up to 120 characters, functions up to 60 lines, files up to 800 lines.

## 8. Work packages and acceptance criteria

### Acceptance criteria

- AC-001 · A test that runs the repo toolchain by its path warns
  - Scenario: `verify.tests` is `tools/go/bin/go test ./...` and the file `tools/go/bin/go` exists.
  - Action: `agentic.py validate`, with `svc/gen_test.go` naming `"tools/go/bin/go"`, or with `svc/join_test.go` joining `"tools", "go", "bin", "go"`.
  - Expected: exit 0, and exactly one warning that names the test file and says `run the repository's toolchain tools/go/bin/go by its path`. The same holds when only `tools/go/bin/go.exe`, `.cmd` or `.bat` exists (Windows adds the extension), and the warning keeps the manifest's spelling.
  - Must not: warn when the manifest runs `go` from `PATH`, when only a code file names the path, when no such file exists with or without those extensions, or when git tracks it.
  - Check: `test_cycle_zza.py`.
  - WP: WP-01

- AC-002 · The test-author resolves tools as the production code does
  - Expected: `test-author.md` says `never by a fixed repo-relative path`.
  - Must not: drop rules 1 to 9 (the test checks that each `N. **` line is still there).
  - Check: `test_cycle_zza.py`.
  - WP: WP-01

### Work packages

#### WP-01 · Toolchain in tests
- Wave: 1. Files: section 4. ACs: AC-001, AC-002.
- Patterns to mirror: `.claude/bin/lint_scan.py:53-67`.
- Validation: `python3 -m unittest discover -s .claude/bin -p test_cycle_zza.py`, and the full verify.

```json wp-manifest
{
  "maintainer": true,
  "flow_version": "2.33.0",
  "stack": ["python"],
  "allow_bash": ["Bash(python3 -m unittest:*)"],
  "acceptance": {"files": [".claude/bin/test_cycle_zza.py"], "command": "python3 -m unittest discover -s .claude/bin -p test_cycle_zza.py"},
  "verify": {"build": "python3 -m unittest discover -s acceptance", "lint": "node .claude/bin/test_workflow.mjs", "types": "python3 -m unittest discover -s qa", "tests": "python3 -m unittest discover -s .claude/bin -p \"test_*.py\""},
  "docs": {"files": [], "codemap": null},
  "pins": {"literals": [], "untouched": [{"file": "acceptance/test_docs.py", "reason": "it checks only that README links docs/how-it-works.md, which stays"}, {"file": "bench/acceptance/test_acceptance_bench.py", "reason": "it reads the version from plugin.json, whatever it is"}, {"file": "bench/test_bench.py", "reason": "it writes its own plugin.json in a temp dir"}]},
  "work_packages": [
    {"id": "WP-01", "wave": 1, "depends_on": [],
     "files": [".claude/bin/lint_scan.py", ".claude/bin/agentic.py", ".claude/agents/test-author.md", ".claude/rules-library/common.md", "docs/how-it-works.md", ".claude/bin/upgrade_notes.py", ".claude-plugin/plugin.json", ".claude/flow-budget.json"],
     "acs": ["AC-001", "AC-002"], "mirror": [".claude/bin/lint_scan.py:53-67"]}
  ]
}
```

## 10. Decisions

| Decision | Discarded | Why |
|---|---|---|
| A warning in `validate` (decided without asking: the issue proposes it) | An error, or a quality failure | A checked-in script can be portable. Only CI knows. |
| Toolchains are taken from the manifest's commands | A fixed list of names (`tools/*/bin/*`) | Architect.md already says a repo toolchain is named in section 3 and called by its path in `verify` and `allow_bash`. |
| The name counts whole, or as its parts quoted in a row | Only the whole path | The field failure is the shape `filepath.Join`/`os.path.join` produces. |

## 11. Risks and open questions
- A test that builds the path another way (a variable per part, string formatting) is not caught. The test-author rule covers that case.
- `validate` runs before wave 0, so it warns about tests from earlier cycles. The cycle where this happened twice in a row is exactly that case.
- Only the first word of a command is read: `FOO=1 tools/go/bin/go test`, `cd svc && ../tools/go/bin/go` and `sh -c "..."` are not detected.
- Any mention of the path in a test file counts, not only a call: a test that reads an untracked toolchain's text would warn too (rare; it is a warning).
- Rollback: install 2.32.1.

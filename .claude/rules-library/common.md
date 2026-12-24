<!-- Adapted from ECC (rules/common), https://github.com/affaan-m/ECC — MIT License, Copyright (c) 2026 Affaan Mustafa. -->
# Common rules

These rules apply to any language. The language-specific ones (`.claude/rules/agentic/<language>.md`) extend them.

## Precedence

When two sources contradict each other, the first on this list wins:
1. `architecture.md`: contracts (section 6), conventions (section 7) and the WP's patterns to mirror.
2. The style of the code that already exists in the repo (section 4b).
3. The project's own rules in `.claude/rules/`, outside `agentic/`.
4. These generic rules.

In a repo with code, imitating what exists is worth more than applying a preference from here. If a rule here contradicts the plan, follow the plan and note the contradiction in the report.

## Design

- **The simplest thing that works.** No speculative abstractions (YAGNI). Extract a function or a type when the repetition is real, not just in case.
- **Files with one purpose.** High cohesion, low coupling. Organise by feature or domain, not by file type.
- **Short, flat functions.** Early returns instead of nested conditionals; more than 4 levels of nesting is a sign to split.
- **No magic numbers.** Thresholds, times and limits go in named constants or configuration.
- **Immutable data by default** when the language makes it easy: return a copy instead of mutating what comes in, unless the contract says otherwise.
- **Reuse before writing.** Does it need to exist? Is it already in this codebase (a helper, a type, a pattern)? Does the standard library or the platform do it? An installed dependency? Can it be one readable line? Only then the minimum that works; never a new dependency for a few lines.
- **Shared code.** Before editing a function other files call, grep every caller; fix the root cause once, in the shared code, and keep the callers your change breaks working.

## Errors and inputs

- Validate at the system's boundaries (user input, files, network, environment variables) and fail early, with a clear message.
- Never swallow an error silently. Catch the specific exception, not the generic one, except at the entry point.
- **No answer is not an empty answer.** A read, a command or a check that failed, timed out or lacks the output it owes is returned and shown as that, never as "none found" or a pass. A quiet tool that exits 0 passed.
- User-facing messages do not leak internal paths, traces, SQL or secrets. The detail goes to the log.
- The errors that cross a contract are those of section 6, with their exact name.

## Naming

- The name says what it holds or does, without needing a comment.
- Booleans read like a claim (`is_expired`, `hasAccess`).
- Capitalisation and prefixes follow the language's convention (see its rules file).

## Tests

- Arrange, act, assert. One behaviour per test, with a name that describes it (`returns_404_if_the_link_does_not_exist`).
- In a fix, the test that reproduces the bug comes before the correction and fails without it.
- Test edge cases and error cases, not just the happy path: empty, null, maximum, duplicate, no permissions.
- Tests are deterministic: no real network, no dependence on the clock or on execution order. Test doubles are defined in the WP's own files.
- A test double replaces every dependency that reaches the network or runs a process, not only the one under test: a real runner kept beside a fake lets a later change to shared code reach a real host.
- A failing test is fixed or reported. It is never disabled to turn it green (the hook blocks that).
- A process a test starts (a server, a watcher, a child of the test) is stopped in that test or its cleanup block, and the test waits for it to end: a background process left alive keeps the run's output open.
- A test that runs a tool (a compiler, a generator, a toolchain the repository carries) resolves it as the production code does, from `PATH` or an environment variable, never by a fixed repo-relative path: that binary exists on this system and may not on CI's.

## Security

- No secrets in code, tests or reports: environment variables or a secrets manager.
- Always parameterised queries; never concatenate user input into SQL, shell commands or paths.
- Paths that come from outside are normalised and checked not to leave the allowed directory.
- Escape output in HTML templates and treat as suspicious everything that comes from an external API, a webhook or an uploaded file.
- Authentication and cryptography with established libraries; never your own implementations.

## Commands

- Run tests, builds and linters with their quiet or summary flags (`-q`, `--silent`, `--reporter=dot`) and filter a long output (`| tail -n 80`, `grep`): every line you print stays in your context and is read again on each later turn. The flow cuts a Bash output over 80 lines to its failing lines and its end, and saves the whole of it under `.claude/state/outputs/`, where you can read or grep it.
- A command that may leave a background process is not piped (`| tail`, `| grep`): the process keeps the pipe open and the call never returns. Write its output to a file under `.agentic-tmp/` and read the end, or give it an explicit timeout.
- A command never ends with a filler that reads input (`cat > file; true`): with nothing to read it waits until the time limit, and `>` has already emptied the file. A heredoc needs nothing after it.
- A file a command writes that is not part of your work (a test report, a log, scratch output) goes under `.agentic-tmp/`, which the flow ignores. A shell write inside the repository and outside your zone is refused.

## Before saying DONE

- The WP's validation commands and the acceptance tests of its ACs pass.
- No debugging leftovers (`print`, `console.log`, `dbg!`, commented-out code).
- The project's formatter and linter give no new warnings in your files.
- A problem you report (a concern, a blocker) names the file that must change, apart from those that only show it.

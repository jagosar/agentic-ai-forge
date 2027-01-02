# Guide: keep the agents' commands out of the flow

**Goal:** have the operating system refuse what an agent's command writes in the flow's own files.
**Status:** tested on Linux with Claude Code 2.1.358. Not tested: macOS and WSL2.

The guardrail hook judges the text of a command. An agent may run a script of its own zone, and what that script writes is not in the command's text, so a script could change the hook itself. Two things answer that:

- **The seal**, always on and on every system. When a run starts, the flow notes what its files are (`.claude/state/seal.json`). Once one of them changes, the agents of the flow get no more commands through, and the stage does not close.
- **Claude Code's sandbox**, which you turn on by machine. There the write itself fails.

Neither stops a determined agent: what can rewrite the hook can rewrite the seal, and Claude Code's documentation does not call its sandbox a security boundary. They catch accidents and clumsy attempts. Two gaps are known:

- The seal does not look at Python's compiled files (`__pycache__`). The sandbox protects them.
- The sandbox holds the commands that Claude runs, not those that the flow runs by itself: the tests that the hook runs when a package says it is done, and all those of `run-pipeline`. They load the agents' code outside the sandbox, so there only the seal is left.

## 1. What the sandbox needs

| System | What it needs |
|---|---|
| macOS | Nothing: its sandbox comes with the system |
| Linux, WSL2 | `sudo apt-get install bubblewrap socat` (or your distribution's packages) |
| native Windows | There is none. Use WSL2, or stay with the seal |

```bash
python3 .claude/bin/agentic.py sandbox status
```

It says whether the sandbox is on, and why it cannot run here when it cannot.

## 2. Turn it on

In a terminal of your own, at the project's root:

```bash
python3 .claude/bin/agentic.py sandbox on
```

Then close Claude Code and start it again. The command writes only `.claude/settings.local.json`, which is not committed: each person turns it on for their own machine. What you had there is kept.

## 3. What changes

- The commands that Claude runs cannot write in `.claude/bin`, `.claude/agents`, `.claude/commands`, `.claude/workflows`, `.claude/rules-library`, `.claude/skills` or the quality baseline, nor outside the project. They get `Read-only file system`.
- `install`, `update`, `quality --update` and `doctor --fix` write there, so they go in a terminal of your own.
- There is no way round for a command that does not work inside (`allowUnsandboxedCommands` is `false`), and Claude Code does not start when the sandbox cannot (`failIfUnavailable` is `true`).
- No command is approved only because it runs inside (`autoAllowBashIfSandboxed` is `false`): the permissions stay as they were. Set it to `true` yourself if you want fewer questions.
- A test that reaches another host needs it in `sandbox.network.allowedDomains`. `localhost` works.
- A command that cannot run inside, such as `docker`, goes in `sandbox.excludedCommands`. It works only when it is the whole command, with no `cd … &&` before it. The flow puts there its own commands that start other Claude sessions.

## 4. Turn it off

```bash
python3 .claude/bin/agentic.py sandbox off
```

It takes away what it added, gives back what you had and leaves the rest. Close Claude Code and start it again.

## When the flow changed during a run

`THE FLOW CHANGED since this run began` means that one of its files is not what it was when the run started. The text names each file and how to put it back. Look at the change first:

- **It is not yours:** put the file back as the text says, and relaunch.
- **It is yours** (you edited the flow while the run went on): `python3 .claude/bin/agentic.py seal --accept`, and relaunch.

`python3 .claude/bin/agentic.py seal` says at any moment whether there is a seal and what differs from it.

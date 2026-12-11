"""Two checks of the guardrail hook on the flow's own commands (design 0069).

An agent may not run the same state-changing agentic.py command twice in one call (issue 247: a gatekeeper reran
close-stage and verify), and agentic.py is never run by its relative path from a directory where that path does not
exist (issue 184: a cd in the orchestrator). It imports only core and the standard library: it is on the hook's path.
"""
import re
from pathlib import Path

from core import ROOT, STATE, locked_json

AGENT_COMMANDS = STATE / "agent-commands.json"
MAX_AGENTS = 50  # agents whose commands are kept; the oldest go first
STATE_COMMANDS = ("seq", "open-stage", "close-stage", "verify", "baseline")
RELATIVE_RE = re.compile(r"(?:^|\n|;|&&|\|\|?)[ \t]*(python3?[ \t]+\.claude/bin/agentic\.py\b)")
SUBCOMMAND_RE = re.compile(r"agentic\.py[\"']?\s+([\w-]+)")
QUOTED_RE = re.compile(r""""(?:\\.|[^"\\])*"|'[^']*'""")
HEREDOC_RE = re.compile(r"""<<-?[ \t]*(["']?)(\w+)\1[^\n]*\n(.*?)(?:^[ \t]*\2[ \t]*$|\Z)""", re.S | re.M)
CD_RE = re.compile(r"""(?:^|\n|;|&&|\|\|)[ \t]*cd(?:[ \t]+(?:"([^"]*)"|'([^']*)'|([^\s;&|]+)))?(?![^\s;&|])""")
UNKNOWN_TARGET_RE = re.compile(r"""[$`"'()]|^[-~]""")  # ~ expands only first: RUNNER~1 is a Windows short name
SUBSHELL_RE = re.compile(r"[()]")
REPEATED = ("this exact command already ran in this call: return its first result; close-stage, open-stage and verify "
            "change state and are never run twice.")


def refusal(command, cwd, agent_id):
    """The text the hook blocks with, or None: a misplaced relative agentic.py first, then a repeat by the agent."""
    return misplaced_flow_command(command, cwd) or (repeated_state_command(agent_id, command) if agent_id else None)


def masked(command):
    """The command with each heredoc body, then the inside of each quoted string, replaced by x, position by
    position: a cd or an agentic.py there is text, not a command (design 0073)."""
    def blank(m, group):
        a, b = m.span(group)
        return m.group(0)[:a - m.start()] + "x" * (b - a) + m.group(0)[b - m.start():]
    text = HEREDOC_RE.sub(lambda m: blank(m, 3), command)
    return QUOTED_RE.sub(lambda m: m.group(0)[0] + "x" * (len(m.group(0)) - 2) + m.group(0)[-1], text)


def effective_directory(command, cwd, position):
    """The resolved directory the command is in at `position`: its cd commands before it, applied from cwd. None when
    it cannot be known: a cd without a target or with one the shell expands, a subshell, or no cwd to start from."""
    text = masked(command)
    cds = [m for m in CD_RE.finditer(text) if m.end() <= position]
    if cds and SUBSHELL_RE.search(text[:position]):
        return None
    where = Path(cwd) if cwd else None
    for m in cds:
        group = next((i for i in (1, 2, 3) if m.group(i) is not None), None)
        target = command[m.start(group):m.end(group)] if group else None
        if not target or UNKNOWN_TARGET_RE.search(target) or (where is None and not Path(target).is_absolute()):
            return None
        where = Path(target) if where is None else where / target
    if where is None:
        return None
    try:
        return str(where.resolve())
    except (OSError, RuntimeError, ValueError):
        return None


def misplaced_flow_command(command, cwd):
    """None, or the refusal for the first relative .claude/bin/agentic.py run whose directory (its cd commands before
    it, from cwd) is known and has no such file."""
    for m in RELATIVE_RE.finditer(masked(command)):
        where = effective_directory(command, cwd, m.start(1))
        if where is None:
            continue
        try:
            root = ROOT.resolve()
            if Path(where) == root or (Path(where) / ".claude/bin/agentic.py").is_file():
                continue
        except (OSError, RuntimeError, ValueError):
            continue
        suggestion = command[m.start(1):].strip()
        return f'Your shell is in {where}, not the repository root: run it as `cd "{root}" && {suggestion}`.'
    return None


def repeated_state_command(agent_id, command):
    """None, or the refusal when this agent already ran the same state-changing agentic.py command; records it
    otherwise. Fails open: a record that cannot be read or written never blocks."""
    m = SUBCOMMAND_RE.search(command)
    if not m or m.group(1) not in STATE_COMMANDS:
        return None
    key = command.strip()
    seen = {}

    def record(data):
        seen["ran"] = key in (data.get(agent_id) or [])
        if seen["ran"]:
            return None
        kept = dict(data, **{agent_id: list(data.get(agent_id) or []) + [key]})
        return dict(list(kept.items())[-MAX_AGENTS:])
    try:
        locked_json(AGENT_COMMANDS, record)
    except (OSError, ValueError):
        return None
    return REPEATED if seen.get("ran") else None

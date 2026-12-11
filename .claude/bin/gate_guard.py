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
RELATIVE_RE = re.compile(r"(?:^|;|&&|\|\|?)\s*python3?\s+\.claude/bin/agentic\.py\b")
SUBCOMMAND_RE = re.compile(r"agentic\.py[\"']?\s+([\w-]+)")
CD_PREFIX_RE = re.compile(r"""^\s*cd\s+(?:"([^"]+)"|'([^']+)'|(\S+))\s*&&""")
REPEATED = ("this exact command already ran in this call: return its first result; close-stage, open-stage and verify "
            "change state and are never run twice.")


def refusal(command, cwd, agent_id):
    """The text the hook blocks with, or None: a misplaced relative agentic.py first, then a repeat by the agent."""
    return misplaced_flow_command(command, cwd) or (repeated_state_command(agent_id, command) if agent_id else None)


def misplaced_flow_command(command, cwd):
    """None, or the refusal when the command runs .claude/bin/agentic.py by its relative path and the directory it
    runs in (a leading `cd <dir> &&`, else cwd) has no such file."""
    if not RELATIVE_RE.search(command):
        return None
    m = CD_PREFIX_RE.match(command)
    where = next((g for g in m.groups() if g), None) if m else cwd
    if not where:
        return None
    try:
        root = ROOT.resolve()
        if Path(where).resolve() == root or (Path(where) / ".claude/bin/agentic.py").is_file():
            return None
    except (OSError, RuntimeError, ValueError):
        return None
    bare = command[m.end():].strip() if m else command.strip()
    return f'Your shell is in {where}, not the repository root: run it as `cd "{root}" && {bare}`.'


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

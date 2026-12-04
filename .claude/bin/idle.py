"""The agents of a run that have made no tool call for a while: a long command, or a hung agent (design 0043).

The hook records each flow agent's last tool call in hook-seen.json (`agents`). `status` shows the agents that hold a
claim, or a running ledger entry, and have been quiet for IDLE_AFTER_S. It only reads: missing or malformed files show
nothing. It loads the standard library and compat, like waiting.py. There is no watchdog: a person decides.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import compat  # noqa: E402  - the operating-system layer, next to this file

IDLE_AFTER_S = 900
SECONDS_PER_HOUR = 3600


def _read(path):
    """A JSON object from path, read under the lock; {} if missing or corrupt."""
    if not path.is_file():
        return {}
    try:
        with open(path, encoding="utf-8") as fh, compat.locked(fh):
            data = json.loads(fh.read() or "{}")
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _candidates(state_dir):
    """{key: zone}: the claims ({agent_id: zone}) and the running ledger entries (key = zone, the fallback's)."""
    found = {a: z for a, z in _read(state_dir / "claims.json").items() if isinstance(z, str)}
    for key, entry in _read(state_dir / "ledger.json").items():
        if not key.startswith("_") and isinstance(entry, dict) and entry.get("state") == "running":
            found.setdefault(key, key)
    return found


def quiet_agents(state_dir, now):
    """The candidates whose last recorded tool call is IDLE_AFTER_S old or more, oldest first."""
    agents = _read(state_dir / "hook-seen.json").get("agents")
    if not isinstance(agents, dict):
        return []
    items = []
    for key, zone in _candidates(state_dir).items():
        last = agents.get(key)
        ts = last.get("ts") if isinstance(last, dict) else None
        if not isinstance(ts, (int, float)) or now - ts < IDLE_AFTER_S:
            continue
        items.append({"id": zone, "agent": key, "idle_s": int(now - ts), "tool": str(last.get("tool") or ""),
                      "command": str(last.get("command") or "")})
    return sorted(items, key=lambda i: -i["idle_s"])


def _duration(seconds):
    hours, minutes = seconds // SECONDS_PER_HOUR, (seconds % SECONDS_PER_HOUR) // 60
    return f"{hours} h {minutes:02d} min" if hours else f"{minutes} min"


def describe(item):
    """One readable line: who, for how long, and what it did last."""
    who = item["id"] if item["agent"] == item["id"] else f"{item['id']} (agent {item['agent']})"
    last = f"{item['tool']} `{item['command']}`" if item["command"] else (item["tool"] or "?")
    return (f"{who}: no tool call for {_duration(item['idle_s'])}; last: {last}; a long command, or a hung agent "
            "(a suspended computer stops agents)")

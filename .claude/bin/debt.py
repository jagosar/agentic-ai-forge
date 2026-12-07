"""The debt ledger: the `shortcut: <limit>, <when to upgrade>` markers in the code (design 0054, issue 67).

A shortcut taken on purpose is marked where it lives, in a comment; `agentic.py debt` lists them, and a marker
without both parts is reported (the stage close refuses a new one: core.SHORTCUT_RES).
"""
import re

from core import CODE_SUFFIXES, ROOT, source_files

MARKER_RE = re.compile(r"(?:#|//|/\*|--)[ \t]*shortcut:[ \t]*(?P<body>.*?)[ \t]*(?:\*/)?$")


def parse(body):
    """(limit, when) of a marker's body, or None when it lacks either part."""
    limit, sep, when = body.partition(",")
    return (limit.strip(), when.strip()) if sep and limit.strip() and when.strip() else None


def markers(root=None):
    """[{"path", "line", "limit", "when"}] and the malformed ones as [{"path", "line", "text"}], over the code files."""
    root = root or ROOT
    found, malformed = [], []
    for rel in source_files(root):
        if not rel.endswith(CODE_SUFFIXES):
            continue
        try:
            lines = (root / rel).read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        for n, line in enumerate(lines, 1):
            m = MARKER_RE.search(line)
            if not m:
                continue
            parts = parse(m.group("body"))
            if parts:
                found.append({"path": rel, "line": n, "limit": parts[0], "when": parts[1]})
            else:
                malformed.append({"path": rel, "line": n, "text": line.strip()})
    return found, malformed


def render(found, malformed):
    """The ledger as Markdown."""
    out = ["# Debt ledger", "", f"{len(found)} shortcut(s) marked in the code.", ""]
    if found:
        out += ["| Where | Limit | Upgrade when |", "|---|---|---|"]
        out += [f"| `{m['path']}:{m['line']}` | {m['limit']} | {m['when']} |" for m in found]
    if malformed:
        out += ["", "Markers without their limit and when to upgrade:", ""]
        out += [f"- `{m['path']}:{m['line']}`: {m['text']}" for m in malformed]
    return "\n".join(out) + "\n"

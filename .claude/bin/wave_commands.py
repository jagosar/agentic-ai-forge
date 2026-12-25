"""The manifest's whole commands that the hook refuses a package in a wave (designs 0037, 0044 and 0088), and the plan
that asks for one (design 0122, issue 375). The hook and validate ask the same function, so what one refuses the other
tells before the run. The hook loads this module: what only validate needs is imported inside.
"""
import re

import compat
from core import MANIFEST_RE, at_entity

AGENT_ACCEPTANCE = "python3 .claude/bin/agentic.py acceptance"  # the run's acceptance tests, for the writers
HEAD_RE = re.compile(r"\s*(?:\d?[<>]|[|;&])")  # where a command line stops being one command
INSTEAD = {
    "tests": "name its own tests (a file or a selection); the whole suite runs at verification",
    "acceptance": f"name `{AGENT_ACCEPTANCE}`, which runs the acceptance tests of this run",
    "build": "leave it out: {builder} builds the output, and the flow after it",
}


def head(command):
    """The words of a command up to its first shell operator. ValueError when it cannot be split."""
    return compat.split(HEAD_RE.split(command, 1)[0])


def is_whole(command, words):
    """Whether those words are a command of the manifest, whole."""
    try:
        return isinstance(command, str) and bool(command.strip()) and compat.split(command) == words
    except ValueError:
        return False


def _verify(manifest):
    verify = manifest.get("verify", {})
    return verify if isinstance(verify, dict) else {}


def refused(manifest, words):
    """"tests" or "acceptance" when a package may not run those words in a wave, else None."""
    if is_whole(_verify(manifest).get("tests"), words):
        return "tests"
    if is_whole(at_entity(manifest)["command"], words) or words == compat.split(AGENT_ACCEPTANCE) + ["--all"]:
        return "acceptance"
    return None


def _refused_to(manifest, wid, command):
    """What the hook refuses that package in a command of the plan: a key of INSTEAD, or None."""
    from stage import build_waits
    try:
        words = head(command)
    except ValueError:
        return None
    if is_whole(_verify(manifest).get("build"), words) and build_waits(manifest, wid):
        return "build"
    return refused(manifest, words)


def _commands(block):
    """(commands of the block's Validation lines and of what is under them, the block's other commands). Under one is
    what is indented further, and a fence that is or that comes right after it: each of its lines is a command. Any
    other fence is left out."""
    from plan_text import CODE_RE, VALIDATION_LINE_RE
    asked, named, depth, fence, after = [], [], None, None, False  # depth: the indent of the Validation line
    for line in block.splitlines():
        words, indent = line.strip(), len(line) - len(line.lstrip())
        if fence is not None:
            if words.startswith(fence):
                fence = None
            elif words and depth is not None:
                asked.append(words)
            continue
        if words.startswith(("```", "~~~")):
            fence, depth = words[:3], depth if after or depth is not None and indent > depth else None
            continue
        if VALIDATION_LINE_RE.match(line):
            depth, after = indent, True
        elif words:
            after = False
            depth = depth if depth is not None and indent > depth else None
        (named if depth is None else asked).extend(CODE_RE.findall(line))
    return list(dict.fromkeys(asked)), [c for c in dict.fromkeys(named) if c not in asked]


def plan_findings(manifest, text):
    """(errors, warnings) of a plan: each package's commands in backticks that the hook would refuse it, on its
    Validation lines and anywhere else in its block. A maintainer's plan runs by hand, with no hook: it has none."""
    from brief import WP_RE, blocks, split, subsections
    errors, warnings = [], []
    if not text or manifest.get("maintainer") is True:
        return errors, warnings
    builder = (at_entity(manifest).get("build") or {}).get("by")
    parts = split(MANIFEST_RE.sub("", text))
    body = next((lines for kind, key, lines in parts if kind == "section" and key == "8"), [])
    for chunk in subsections(body):
        for wid, lines in blocks(chunk, WP_RE)[1].items():
            asked, named = _commands("".join(lines))
            for command, found, opening, link in (
                    *((c, errors, f"{wid}'s validation asks for", ":") for c in asked),
                    *((c, warnings, f"{wid} names", ": if it is a step of the package,") for c in named)):
                why = _refused_to(manifest, wid, command)
                if why:
                    found.append(f"{opening} `{command}`, which the hook refuses in a wave{link} "
                                 f"{INSTEAD[why].format(builder=builder)}")
    return errors, warnings

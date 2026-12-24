"""`after-wave N` (design 0120, issue 370): before the wave after N opens, the project's cheap phases say whether the
waves closed so far broke something, and which of their packages own it. The engines send it to them.
"""
import re
import sys
import time

import path_forms
from core import VERIFY_PHASES, at_entity, owns, qa_entity, wps

CHEAP = ("build", "types", "lint")
BY = "after-wave"
NO_ANSWER = (124, 126, 127)  # cut by time, or the command could not run
RED = ("regression", "fails")
MAX_NOTED = 10
BARE_FILE_RE = re.compile(r"(?<![\w./\\@+-])[\w@+-][\w.@+-]*\.[A-Za-z]\w*(?![\w/\\-])")
WARNING_RE = re.compile(r"\bwarn(?:ing)?\b", re.I)
ERROR_RE = re.compile(r"\berror\b", re.I)


def applies(manifest):
    """Whether the engines ask for the check: more than one wave, and something to run."""
    commands = manifest.get("verify") if isinstance(manifest.get("verify"), dict) else {}
    several = len({wp.get("wave") for wp in wps(manifest).values()}) > 1
    return several and (any(name in commands for name in CHEAP) or bool(manifest.get("scoped_tests")))


def _commands(manifest, closed):
    """(phase, command) of what runs: the cheap phases, then the closed packages' tests with scoped_tests."""
    import scoping
    commands = manifest.get("verify") or {}
    found = [(name, commands[name]) for name in VERIFY_PHASES if name in CHEAP and name in commands]
    tests = scoping.scoped_selection(manifest, closed, previous={})[0] if manifest.get("scoped_tests") else []
    return found + ([("tests", scoping.scope_argv(manifest["scoped_tests"], tests))] if tests else [])


def _run(manifest, closed):
    """The phases with their status. The tests say nothing without a build."""
    import verification
    started = time.monotonic()
    classify, phases = verification.classifier(manifest, started), []
    for name, command in _commands(manifest, closed):
        if name == "tests" and any(p["name"] == "build" and p["status"] in RED for p in phases):
            break
        phases.append(classify(verification.run_phase(manifest, name, command, BY, started))[0])
    return phases


def _whole(line, owned):
    """The line with its paths whole, a bare file name too when one file of the repository has it."""
    index = path_forms._repo_index()

    def resolve(match):
        named = index.get(match.group(0), ())
        return named[0] if len(named) == 1 else match.group(0)
    return BARE_FILE_RE.sub(resolve, path_forms.whole(line, owned))


def _judged(manifest, closed, lines):
    """The lines that may blame a closed package: none that names a file of a test zone or of a later wave, whose code
    may not be written yet, nor a warning."""
    from verification import FINDING_PATH_RE
    later = [f for wid, wp in wps(manifest).items() if wid not in closed for f in wp.get("files", [])]
    waiting = [*later, *at_entity(manifest)["files"], *qa_entity(manifest)["files"]]
    owned = path_forms.owned(manifest)

    def may(line):
        named = [m.group(0) for m in FINDING_PATH_RE.finditer(line)]
        warns = WARNING_RE.search(line) and not ERROR_RE.search(line)
        return not warns and not any(owns(w, f) for w in waiting for f in named)
    return [x for x in (_whole(line, owned) for line in lines) if may(x)]


def _suspects(manifest, closed, phases):
    """({package: what it broke}, the blocking phases, the lines of red phases that name no closed package)."""
    from verification import attribute, own_lines
    suspects, blocking, noted = {}, [], []
    for phase in (p for p in phases if p["status"] in RED and p.get("exit") not in NO_ANSWER):
        lines = _judged(manifest, closed, phase["_scan"])
        found = {wid: info for wid, info in attribute(manifest, lines, by_criteria=False).items() if wid in closed}
        for wid, info in found.items():
            entry = suspects.setdefault(wid, {"phases": [], "files": [], "acs": []})
            entry["phases"].append(phase["name"])
            entry["files"] = sorted({*entry["files"], *info["files"]})
        own_lines(manifest, suspects, phase["name"], lines, False)
        if found:
            blocking.append(phase["name"])
        else:
            noted += [f"{phase['name']}: {x}" for x in phase["_scan"] if x.strip()]
    return suspects, blocking, noted[:MAX_NOTED]


def check(manifest, wave):
    """Runs the check after `wave`, prints it and exits: 0, or 3 when a closed package broke something."""
    from verification import MAX_FAILING_LINES, failure_lines, print_bounded
    closed = {wid for wid, wp in wps(manifest).items() if wp["wave"] <= wave}
    phases = _run(manifest, closed)
    suspects, blocking, noted = _suspects(manifest, closed, phases)
    shown = [{"name": p["name"], "status": p["status"], "timed_out": bool(p.get("timed_out")),
              "failing_lines": failure_lines(p["_scan"], p["name"])[:MAX_FAILING_LINES] if p["status"] in RED else []}
             for p in phases]
    print_bounded({"ok": not blocking, "wave": wave, "blocking": blocking, "suspects": suspects, "phases": shown,
                   "noted": noted, "unchecked": [p["name"] for p in phases if p.get("exit") in NO_ANSWER]},
                  "after-wave.json")
    sys.exit(3 if blocking else 0)

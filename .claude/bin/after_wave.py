"""`after-wave N` (design 0120, issue 370): before the wave after N opens, the project's cheap phases say whether the
waves closed so far broke something, and which of their packages own it. The engines send it to them.
"""
import itertools
import json
import re
import sys
import time
from pathlib import Path

import path_forms
from core import STATE, VERIFY_PHASES, at_entity, owns, qa_entity, wps

CHEAP = ("build", "types", "lint")
BY = "after-wave"
LAST = "after-wave.json"
NO_ANSWER = (124, 126, 127)  # cut by time, or the command could not run
RED = ("regression", "fails")
MAX_NOTED = 10
MAX_LINES = 10  # of a package, for each phase
# The forms of a finding. Only these blame a package: whatever else a red phase prints is noted.
PATH = r"(?:file://)?((?:[A-Za-z]:)?[^\s:\"'<>|]*?\.[A-Za-z]\w*)(?!\.?[\w/-])"
POSITION = r"(?:(?::\d+){1,4}|\(\d+(?:,\d+)*\)|:\[\d+,\d+\])"
PLACED_RE = re.compile(rf"(\s*)(?:> |vet: |at |e: |\[?ERROR\]?:?\s+)?\[?{PATH}{POSITION}\]?(.*)")  # src/a.go:3:2: text
POINTED_RE = re.compile(rf"\s*--> {PATH}{POSITION}")  # rustc, ruff: the finding is the line before
ROW_RE = re.compile(r"\s+\d+:\d+\s+error\b(.*)")  # eslint: the file on a line, its findings under it
ALONE_RE = re.compile(rf"(?:at )?{PATH}:?")  # and a report's file without a position
LABEL = r"(?:\|[^|]*\|\s+|[\w-]+\s+)?"  # vitest's and jest's project, webpack's "in", pytest's "collecting"
NAMED_RE = re.compile(rf"\W*(?:FAILED|FAIL|ERROR|Error compiling|Would reformat:)\s+{LABEL}['\"]?{PATH}")
REPORTED_RE = re.compile(rf"FAILED .*?\s\[{PATH}\]")  # reports.failure_text
FRAME_RE = re.compile(rf"\s+File \"{PATH}\", line \d+")  # a Python traceback: its first file of the repository
CYCLE_RE = re.compile(rf"\s+imports \S+ from {PATH}")  # go: a line for each step of an import cycle
MILD_RE = re.compile(r"[\s:-]*\[?(?:\w*warn(?:ing)?|note|info|hint|help)(?:\s*[:\[\]]|\s+[A-Z]{1,4}\d|\s{2,})", re.I)
MILD_HEAD_RE = re.compile(r"\W*(?:warn(?:ing)?|note|info|hint|help)\b", re.I)
ERROR_HEAD_RE = re.compile(r"\W*\[ERROR\]")  # esbuild: the place comes under it
SEVERE_RE = re.compile(r"[\s:-]*(?:fatal )?error\b", re.I)
UNUSED_RE = re.compile(r"\bnever (?:used|read|called|constructed)\b|\bis unused\b|\bimported but unused\b|"
                       r"\bnot accessed\b|\bunused (?:function|method|class|import|variable|attribute|property|"
                       r"const\w*|struct|enum|type|field)\b", re.I)
PRE_EXISTING = "it failed before the run too, and no failure of it is recognised as new"
SILENT = "it failed and printed nothing"


def applies(manifest):
    """Whether the engines ask for the check: more than one wave, and something to run."""
    commands = manifest.get("verify") if isinstance(manifest.get("verify"), dict) else {}
    several = len({wp.get("wave") for wp in wps(manifest).values()}) > 1
    return several and (any(name in commands for name in CHEAP) or bool(manifest.get("scoped_tests")))


def is_fixing(wave):
    """Whether the opening of that wave is for a fix that a check of this run asked for: the check was after it."""
    import command_log
    try:
        last = json.loads((STATE / "runs" / LAST).read_text(encoding="utf-8"))["wave"]
    except (OSError, ValueError, KeyError, TypeError):
        return False
    return wave <= last and any(line.get("by") == BY for line in command_log._lines())


def _commands(manifest, closed):
    """(phase, command) of what runs: the cheap phases, then the closed packages' tests with scoped_tests."""
    import scoping
    commands = manifest.get("verify") or {}
    found = [(name, commands[name]) for name in VERIFY_PHASES if name in CHEAP and name in commands]
    tests = scoping.scoped_selection(manifest, closed, previous={})[0] if manifest.get("scoped_tests") else []
    return found + ([("tests", scoping.scope_argv(manifest["scoped_tests"], tests))] if tests else [])


def _run(manifest, closed):
    """(the phases with their status, the names of those that were not run): the tests say nothing without a build."""
    import verification
    started = time.monotonic()
    classify, phases = verification.classifier(manifest, started), []
    for name, command in _commands(manifest, closed):
        if name == "tests" and any(p["name"] == "build" and p["status"] in RED for p in phases):
            return phases, [name]
        phases.append(classify(verification.run_phase(manifest, name, command, BY, started))[0])
    return phases, []


def _whole(path):
    """The path without ./ before it, and a bare file name whole when one file of the repository has it."""
    path = path[2:] if path.startswith("./") else path
    named = path_forms._repo_index().get(path, ()) if "/" not in path else ()
    return named[0] if len(named) == 1 else path


def _finding(phase, lines, n, head):
    """[(the file at fault, the finding's text)] of the line `n`, whose last line at the margin before it is `head`."""
    line, before = lines[n], lines[n - 1] if n else ""
    if (m := POINTED_RE.match(line)):
        return [] if MILD_HEAD_RE.match(before) else [(m.group(1), f"{before.strip()} {line.strip()}")]
    if (m := PLACED_RE.match(line)):  # one further in may only be related
        sure = SEVERE_RE.match(m.group(3)) or phase == "tests" or not m.group(1) or ERROR_HEAD_RE.match(head)
        return [(m.group(2), line.strip())] if sure and not MILD_RE.match(m.group(3)) else []
    if (m := ALONE_RE.fullmatch(line)):
        under = list(itertools.takewhile(lambda x: x[:1].isspace() and x.strip(), lines[n + 1:]))
        rows = [x for x in under if ROW_RE.match(x)]
        return [(m.group(1), f"{line.strip()} {x.strip()}") for x in rows] if under else [(m.group(1), line)]
    m = NAMED_RE.match(line) or REPORTED_RE.match(line)
    return [(m.group(1), line.strip())] if m else []


def _findings(phase, whole=str):
    """The findings of a red phase in groups, one for each finding, but for the steps of an import cycle, which are one.
    `whole` writes each line's paths from the repository's root."""
    lines, groups, chain, head, traced = [whole(x) for x in phase["_scan"]], [], [], "", True
    for n, line in enumerate(lines):
        if (m := CYCLE_RE.match(line)):
            chain.append((m.group(1), line.strip()))
            continue
        groups, chain = [*groups, *([chain] if chain else [])], []
        head = line if line.strip() and not line[:1].isspace() else head
        if line.strip().startswith("Traceback (most recent call last)"):
            traced = False
        elif not traced and (m := FRAME_RE.match(line)) and not Path(m.group(1)).is_absolute():
            groups, traced = [*groups, [(m.group(1), line.strip())]], True
        else:
            groups += [[found] for found in _finding(phase["name"], lines, n, head)]
    return groups + ([chain] if chain else [])


def _blamed(manifest, closed, phase):
    """{package: [(file, text)]} of the closed packages at fault. Lint's findings on code that nobody uses blame nobody:
    a later wave may use it."""
    from verification import FINDING_PATH_RE
    table, owned, found = wps(manifest), path_forms.owned(manifest), {}
    waiting = [f for wid, wp in table.items() if wid not in closed for f in wp.get("files", [])]
    waiting += [*at_entity(manifest)["files"], *qa_entity(manifest)["files"]]
    for group in _findings(phase, lambda line: path_forms.whole(line, owned)):
        group = [(_whole(path), text) for path, text in group]
        named = {f for path, text in group for f in (path, *(m.group(0) for m in FINDING_PATH_RE.finditer(text)))}
        if any(owns(w, f) for w in waiting for f in named) or \
                phase["name"] == "lint" and any(UNUSED_RE.search(text) for _, text in group):
            continue
        for path, text in group:
            for wid in (w for w in sorted(closed) if any(owns(f, path) for f in table[w].get("files", []))):
                found.setdefault(wid, []).append((path, text))
    return found


def _suspects(manifest, closed, phases):
    """({package: what it broke}, the blocking phases, the lines of red phases that blame no closed package)."""
    suspects, blocking = {}, []
    noted = [f"{p['name']}: {PRE_EXISTING}" for p in phases if p["status"] == "pre-existing failure"]
    for phase in (p for p in phases if p["status"] in RED and p.get("exit") not in NO_ANSWER):
        name, blamed = phase["name"], _blamed(manifest, closed, phase)
        for wid, its in blamed.items():
            entry = suspects.setdefault(wid, {"phases": [], "files": [], "acs": [], "lines": []})
            entry["phases"].append(name)
            entry["files"] = sorted({*entry["files"], *(path for path, _ in its)})
            entry["lines"] += [f"{name}: {text}" for text in dict.fromkeys(text for _, text in its)][:MAX_LINES]
        if blamed:
            blocking.append(name)
        else:
            noted += [f"{name}: {x}" for x in phase["_scan"] if x.strip()] or [f"{name}: {SILENT}"]
    return suspects, blocking, noted[:MAX_NOTED]


def check(manifest, wave):
    """Runs the check after `wave`, prints it and exits: 0, or 3 when a closed package broke something."""
    from verification import MAX_FAILING_LINES, failure_lines, print_bounded
    closed = {wid for wid, wp in wps(manifest).items() if wp["wave"] <= wave}
    phases, left = _run(manifest, closed)
    suspects, blocking, noted = _suspects(manifest, closed, phases)
    shown = [{"name": p["name"], "status": p["status"], "timed_out": bool(p.get("timed_out")),
              "failing_lines": failure_lines(p["_scan"], p["name"])[:MAX_FAILING_LINES] if p["status"] in RED else []}
             for p in phases]
    print_bounded({"ok": not blocking, "wave": wave, "blocking": blocking, "suspects": suspects, "phases": shown,
                   "noted": noted, "unchecked": [p["name"] for p in phases if p.get("exit") in NO_ANSWER] + left},
                  LAST)
    sys.exit(3 if blocking else 0)

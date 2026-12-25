"""The shorter forms of a saved `seq` answer (design 0121, issue 373): what the workflow asks for when the gatekeeper's
copy could not be read. What decides never changes: ok, cmd, exit_code, what blocks and whose it is. Pure.
"""
import copy
import json
from collections import Counter

SHORT, BRIEF = 9000, 2500  # characters each long JSON aims at; what decides stays, though it is longer
EVERY = 1000
WIDTH = 300  # a failing line's own limit (verification.MAX_TAIL_LINE): the triage looks for a test's name in it
# What each one tries in turn: the failing lines of a phase, the lines of a package for each phase, their characters.
CUTS = {SHORT: ((EVERY, 5, WIDTH), (EVERY, 2, WIDTH)), BRIEF: ((5, 3, 200), (3, 1, 200), (1, 1, 120))}
TAIL = 3  # lines of a red phase that names no failure
MIN_ROWS = 3  # of the callers, or of the lint findings of the acceptance files
RED = ("regression", "fails")
# Of a phase that is not red.
KEPT = ("name", "status", "report", "passed", "skipped", "cut_after", "scoped", "timed_out", "timeout_s",
        "budget_shared")
ZONES = ("qa_suspects", "at_suspects")
RUNS = ".claude/state/runs/"
WHOLE = {"baseline": "baseline-full.json", "after-wave": "after-wave.json", "verify --rest": "verify-rest.json"}


def _full(cmd):
    """The file that has the command's whole JSON."""
    return RUNS + next((name for start, name in WHOLE.items() if cmd.startswith(start)), "verify.json")


def _short(line, width):
    return line[:width] if isinstance(line, str) else line


def _first(lines, keep, width, full):
    """The first `keep` lines. A last one says that some are missing: it is no known failure, so nobody takes the list
    for the whole of it."""
    more = [f"... and {len(lines) - keep} more: see {full}"] if len(lines) > keep else []
    return [_short(x, width) for x in lines[:keep]] + more


def _phase(phase, keep, width, full):
    """A phase that is not red keeps its state; a red one its failures, the new ones when it knows them (the engines
    read no others then), or its end when it names none."""
    if not isinstance(phase, dict):
        return phase
    if phase["status"] not in RED if phase.get("status") else phase.get("passed") is not False:  # none in a baseline
        return {k: phase[k] for k in KEPT if k in phase}
    out = {k: v for k, v in phase.items() if k not in ("tail", "failing_lines", "new_failures", "command")}
    if isinstance(out.get("retry"), dict):
        out["retry"] = {k: v for k, v in out["retry"].items() if k != "tail"}
    key = next((k for k in ("new_failures", "failing_lines") if phase.get(k)), None)
    if key:
        return {**out, key: _first(phase[key], keep, width, full)}
    return {**out, "tail": [_short(x, width) for x in (phase.get("tail") or [])[-TAIL:]]}


def _owner(entry, keep, width, full):
    """A suspect, or a test zone, with some of its lines: the first ones of each phase and, of each phase, one for each
    file, apart for a missing symbol. The engines choose by phase and by file, and leave those of a symbol out."""
    from lint_scan import MISSING_SYMBOL_RE
    if not isinstance(entry, dict) or not isinstance(entry.get("lines"), list):
        return entry
    kept, count, seen, left = [], Counter(), set(), Counter()
    for line in map(str, entry["lines"]):
        phase = line.split(": ", 1)[0]
        plain, missing = line.replace("\\", "/"), bool(MISSING_SYMBOL_RE.search(line))
        news = {(phase, f, missing) for f in entry.get("files") or [] if f in plain} - seen
        if count[phase] < keep or news:
            kept.append(_short(line, max(width, line.find(": ") + 2, *(plain.find(f) + len(f) for _, f, _ in news), 0)))
            count[phase] += 1
            seen |= news
        else:
            left[phase] += 1
    return dict(entry, lines=kept + [f"{phase}: ... and {n} more: see {full}" for phase, n in left.items()])


def _phases(data, limit, full):
    """The JSON of a verification or a wave's check, cut a little more each time until it fits. The first cut is always
    made: it was asked for because the whole one was lost."""
    for failures, lines, width in CUTS[limit]:
        out = dict(data, phases=[_phase(p, failures, width, full) for p in data["phases"]], trimmed=True, full=full)
        if isinstance(data.get("suspects"), dict):
            out["suspects"] = {wp: _owner(e, lines, width, full) for wp, e in data["suspects"].items()}
        out.update({k: _owner(data[k], lines, width, full) for k in ZONES if k in data})
        item = (data.get("security") or {}).get("item")
        if isinstance(item, dict) and isinstance(item.get("findings"), list):
            shown = _first(item["findings"], failures, width, full)
            out["security"] = {**data["security"], "item": {**item, "findings": shown}}
        if isinstance(data.get("noted"), list):
            out["noted"] = _first(data["noted"], failures, width, full)
        text = json.dumps(out, ensure_ascii=False)
        if len(text) <= limit:
            break
    return text


def _rows(data, key, limit):
    """The JSON of the callers, or of the acceptance files' lint findings, with the first rows that fit. The engines are
    told by `truncated` of the callers, and by one more finding of the others."""
    out = copy.deepcopy(data)
    if len(json.dumps(out, ensure_ascii=False)) > limit:
        out.update({k: type(out[k])() for k in ("changed", "symbols") if k in out})  # the engines read only the rows
    while len(out[key]) > MIN_ROWS and len(json.dumps(out, ensure_ascii=False)) > limit:
        out[key].pop()
        out["truncated"] = True
    left = len(data[key]) - len(out[key])
    if left and key == "findings":
        out[key].append(dict(data[key][-1], file="", problem=f"{left} more lint findings of the acceptance files are "
                                                             "not shown here: run the project's linter on them"))
    return json.dumps(out, ensure_ascii=False)


def _step(step, limit):
    lines = [x.strip() for x in str(step.get("output") or "").strip().split("\n") if x.strip().startswith("{")]
    try:
        data = json.loads(lines[-1]) if lines else None
    except ValueError:
        data = None
    if isinstance(data, dict) and isinstance(data.get("phases"), list):
        return dict(step, output=_phases(data, limit, _full(str(step.get("cmd")))))
    key = next((k for k in ("callers", "findings") if isinstance(data, dict) and isinstance(data.get(k), list)), None)
    return dict(step, output=_rows(data, key, limit)) if key else step


def shorter(payload, limit):
    """A copy of seq's {"ok", "steps"} whose long answers aim at `limit`."""
    return dict(payload, steps=[_step(s, limit) for s in payload["steps"]])

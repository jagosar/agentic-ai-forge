"""The shorter forms of a saved `seq` answer (design 0121, issue 373): what the workflow asks for when the gatekeeper's
copy could not be read. What decides never changes: ok, cmd, exit_code, what blocks and whose it is. Pure.
"""
import copy
import json
import re

SHORT, BRIEF = 6000, 2500  # characters each long JSON aims at; what decides stays, though it is longer
CUTS = ((5, 200), (3, 200), (1, 120))  # the entries a list keeps, and the characters of each
MIN_ROWS = 3  # of the callers, or of the lint findings of the acceptance files
LISTS = ("failing_lines", "new_failures", "lines", "findings")
RED = ("regression", "fails")
KEPT = ("name", "status", "skipped", "cut_after", "scoped", "timed_out")  # of a phase that is not red
RUNS = ".claude/state/runs/"
WHOLE = {"baseline": "baseline-full.json", "after-wave": "after-wave.json", "verify --rest": "verify-rest.json"}


def _full(cmd):
    """The file that has the command's whole JSON."""
    return RUNS + next((name for start, name in WHOLE.items() if cmd.startswith(start)), "verify.json")


def _cut_list(lines, keep, width, full):
    """The first `keep` lines. A last one says that some are missing: it is no known failure, so nobody takes the list
    for the whole of it. It keeps the phase that the lines of a package begin by."""
    if len(lines) <= keep:
        return [x[:width] if isinstance(x, str) else x for x in lines]
    phase = re.match(r"\w+: ", str(lines[0]))
    return [x[:width] if isinstance(x, str) else x for x in lines[:keep]] + [
        f"{phase.group(0) if phase else ''}... and {len(lines) - keep} more: see {full}"]


def _cut(value, keep, width, full):
    """The value with each list of LISTS cut, and without the phases' tails."""
    if isinstance(value, list):
        return [_cut(v, keep, width, full) for v in value]
    if not isinstance(value, dict):
        return value
    return {k: _cut_list(v, keep, width, full) if k in LISTS and isinstance(v, list) else _cut(v, keep, width, full)
            for k, v in value.items() if k != "tail"}


def _phases(data, limit, full):
    """The JSON of a verification or a wave's check: what is not red loses its details first, then the lists."""
    text = json.dumps(data, ensure_ascii=False)
    for keep, width in CUTS:
        if len(text) <= limit:
            break
        out = _cut(data, keep, width, full)
        out["phases"] = [p if not isinstance(p, dict) or p.get("status") in RED or p.get("passed") is False
                         else {k: p[k] for k in KEPT if k in p} for p in out["phases"]]
        text = json.dumps({**out, "trimmed": True, "full": full}, ensure_ascii=False)
    return text


def _rows(data, key, limit):
    """The JSON of the callers, or of the acceptance files' lint findings, with the first rows that fit."""
    out = copy.deepcopy(data)
    if len(json.dumps(out, ensure_ascii=False)) > limit:
        out.update({k: type(out[k])() for k in ("changed", "symbols") if k in out})  # the engines read only the rows
    while len(out[key]) > MIN_ROWS and len(json.dumps(out, ensure_ascii=False)) > limit:
        out[key].pop()
        out["truncated"] = True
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

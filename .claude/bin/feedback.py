"""The local feedback report (design 0101, issue 245): after every saved run, what happened, in facts that name nothing
of the project: only numbers and the flow's own words get in. It stays in .claude/state/feedback; nothing is sent.
"""
import json
import math
import platform
import re
import sys

import command_log
import run_history
import stop_reasons
from core import STATE, VERIFY_PHASES, ManifestError, load_manifest
from launch import SEQ_COMMANDS
from repo_scan import STACK_SIGNALS

FEEDBACK = STATE / "feedback"
LAST_RUN = STATE / "last-run.json"  # local: how the last run ended, for the next one's `previous`
KEPT = 30
SCHEMA = 1
NO_ID = "no-id"
FILE_RE = re.compile(r"^\w[\w.-]*$")
VERSION_RE = re.compile(r"^\d+\.\d+(\.\d+)?$")
PREPARATION = ("hooks-check", "pipeline-plan", "briefs")  # the steps of a run that has done nothing yet

SYSTEMS = {"Linux": "linux", "Darwin": "macos", "Windows": "windows"}
ENGINES = ("native", "fallback")
RESULTS = ("OK", "REVIEW")
STAGES = ("prepare", "baseline", "budget", "wave 0", "wave", "fix wave", "review", "verification", "qa", "stopped")
CODES = tuple(sorted({code for _, _, code in run_history.STOP_TABLE} | {"open-items", "unknown"}))
STATUSES = ("DONE", "DONE_WITH_CONCERNS", "NEEDS_CONTEXT", "BLOCKED")
QA_STATUSES = ("PASS", "FAIL", "BLOCKER")
PHASES = (*VERIFY_PHASES, "acceptance", "quality")
KNOWN_FAILURE = "pre-existing failure"
PHASE_STATUSES = ("ok", "fails", "regression", KNOWN_FAILURE)
MODES = ("full", "scoped-until-final")
AXES = ("spec", "standards")
VERDICTS = ("confirmed", "refuted", "advisory")
STEPS = tuple(sorted(SEQ_COMMANDS | {"suite"}))
ROLES = (*VERIFY_PHASES, "acceptance", "shared")  # shared: one command declared for two of them
AGENTS = ("test-author", "test-auditor", "implementer", "reviewer", "standards-reviewer", "verifier", "qa",
          "doc-updater", "gatekeeper", "plan-reviewer")
PENDING = ("needs validation", "new finding", "flaky test", "tests never run", "review unread", "red test",
           "over budget", "outside zone", "no WP", "fix limit reached", "blocked fix", "failure paths not recorded",
           "documentation", "design", "concern", "acceptance conflict", "changed test",
           "security finding", "layout")
ACTED = ("acceptance_repairs", "test_file_repairs", "qa_test_repairs", "at_test_repairs", "flaky_claims",
         "handed_over", "environment_retries", "gate_timeouts", "mechanical_closed", "qa_known_failures", "layout_sent")
RUNS = ("runs", "cached", "repeats", "seconds")
TOKENS = ("input", "output", "cache_read", "cache_write")
KEYS = ("schema", "flow_version", "engine", "os", "python", "stack", "other_languages", "result", "stage",
        "stop_class", "stop_code", "kind", "previous", "same_plan", "plan", "packages", "waves", "criteria",
        "statuses", "fix_cycles", "agent_calls", "verifications", "mode", "full", "scoped", "phases", "review",
        "groups", "calls", "qa", "status", "defects", "acted", "gate_denials", "pending", "seconds", "total",
        "steps", "commands", "tokens", "why", "blocked", "close", "lost")
WORDS = frozenset((*KEYS, *SYSTEMS.values(), *ENGINES, *RESULTS, "unfinished", *STAGES, *run_history.STOP_CLASSES,
                   *CODES, *STATUSES, *QA_STATUSES, *PHASES, *PHASE_STATUSES, *MODES, *AXES, *VERDICTS, *STEPS, *AGENTS,
                   *PENDING, *ACTED, *RUNS, *TOKENS, *STACK_SIGNALS, "shared", "dev", "other",
                   *stop_reasons.SAID, *stop_reasons.ABOUT, *stop_reasons.CLOSE, *stop_reasons.LOST))


def _dict(value):
    return value if isinstance(value, dict) else {}


def _rows(value):
    return [x for x in value if isinstance(x, dict)] if isinstance(value, list) else []


def _word(value, allowed):
    """The value when it is a word of the list, None when there is none, else "other"."""
    if value is None:
        return None
    return value if isinstance(value, str) and value in allowed else "other"


def _number(value):
    """A finite number that is no boolean, else None."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        return value if math.isfinite(value) else None
    except OverflowError:  # an integer beyond any float
        return None


def _count(value):
    return len(value) if isinstance(value, list) else None


def _sums(rows, key, allowed, names, calls=None):
    """{word: {name: sum}} of the rows grouped by row[key]; `calls` names a count of the rows."""
    out, columns = {}, ((calls,) if calls else ()) + names
    for row in rows:
        total = out.setdefault(_word(row.get(key), allowed) or "other", {n: 0 for n in columns})
        if calls:
            total[calls] += 1
        for name in names:
            total[name] = round(total[name] + (_number(row.get(name)) or 0), 2)
    return out


def _tally(words):
    return {w: words.count(w) for w in sorted(set(words))}


def _version(value):
    return value if isinstance(value, str) and (VERSION_RE.match(value) or value == "dev") else "other"


def _stage(result):
    """The stage without its number, but wave 0's; None when the run did not stop at one."""
    stage = result.get("failed_stage")
    if not stage:
        return None
    return _word(stage if stage == "wave 0" else re.sub(r" \d+$", "", str(stage)), STAGES)


def _phases(result):
    phases = _dict(result.get("verification")).get("phases")
    return _rows(phases) if isinstance(phases, list) else None


def _kind(result, stage, code):
    """Stage, code and failing phases: the same words for the same kind of stop in every version and project."""
    if code is None:
        return None
    failing = {_word(p.get("name"), PHASES) or "other" for p in _phases(result) or []
               if p.get("passed") is False and p.get("status") != KNOWN_FAILURE}
    parts = [stage, code, "+".join(sorted(failing)) if stage == "verification" else None]
    return "/".join(p for p in parts if p)


def _environment(result, engine, manifest):
    stack = manifest.get("stack") if manifest else None
    stack = [s for s in stack if isinstance(s, str)] if isinstance(stack, list) else None
    known = sorted({s for s in stack or [] if s in STACK_SIGNALS})
    return {"flow_version": _version(result.get("flow_version")), "engine": _word(engine, ENGINES),
            "os": SYSTEMS.get(platform.system(), "other"), "python": f"{sys.version_info[0]}.{sys.version_info[1]}",
            "stack": None if stack is None else known,
            "other_languages": None if stack is None else len(set(stack) - set(known))}


def _plan(manifest):
    packages = _rows(manifest.get("work_packages")) if manifest else None
    if packages is None:
        return {"packages": None, "waves": None, "criteria": None}
    criteria = {str(ac) for wp in packages for ac in (wp.get("acs") if isinstance(wp.get("acs"), list) else [])}
    waves = {str(wp.get("wave")) for wp in packages}
    return {"packages": len(packages), "waves": len(waves), "criteria": len(criteria)}


def _review(result):
    review, cost = _dict(result.get("review")), _dict(result.get("review_cost"))
    if not review and not cost:
        return None
    first = {} if review.get("scoped") else review  # a re-review keeps what is open, not what the review found
    axes = {axis: {v: _count(_dict(first.get(axis)).get(v)) for v in VERDICTS} for axis in AXES}
    return {**axes, "groups": _count(cost.get("groups")), "calls": _number(cost.get("calls"))}


def _acted(result):
    denials = result.get("gate_denials")
    total = sum(_number(n) or 0 for n in denials.values()) if isinstance(denials, dict) else None
    return {**{name: _count(result.get(name)) for name in ACTED}, "gate_denials": total}


def _commands(timings, manifest):
    """The runs of the manifest's commands by their role: a command's text never leaves this function."""
    if not isinstance(timings.get("commands"), list):
        return None
    entries = {**_dict(_dict(manifest).get("verify")),
               "acceptance": _dict(_dict(manifest).get("acceptance")).get("command")}
    roles = {}
    for role, text in entries.items():
        argv = command_log._argv(text) if isinstance(text, str) else None
        if argv:
            logged = command_log.display(argv)
            roles[logged] = "shared" if logged in roles else role
    rows = [dict(row, role=roles.get(str(row.get("command")), "other")) for row in _rows(timings["commands"])]
    return _sums(rows, "role", ROLES, RUNS)


def _seconds(timings):
    if not timings:
        return None
    steps = _sums(_rows(timings.get("steps")), "step", STEPS, ("seconds",))
    return {"total": _number(timings.get("seconds")), "steps": {step: row["seconds"] for step, row in steps.items()}}


def _previous(previous):
    if not isinstance(previous, dict):
        return None
    same = previous.get("same_plan")
    return {"result": _word(previous.get("result"), (*RESULTS, "unfinished")),
            "stop_code": _word(previous.get("stop_code"), CODES), "same_plan": same if isinstance(same, bool) else None}


def _manifest():
    try:
        return load_manifest()
    except (ManifestError, OSError, ValueError):
        return None


def build_report(result, engine, previous):
    """The report of a run's result: closed words and numbers. A value nobody recorded is None, never 0. Never raises on
    a missing or ill-typed key."""
    result, manifest = _dict(result), _manifest()
    stage, code = _stage(result), run_history.stop_code(result)
    checks, qa, timings = _dict(result.get("verifications")), _dict(result.get("qa")), _dict(result.get("timings"))
    packages, phases, pending = result.get("work_packages"), _phases(result), result.get("pending")
    agents = _dict(result.get("usage")).get("by_agent")
    return {
        "schema": SCHEMA, **_environment(result, engine, manifest),
        "result": _word(result.get("result"), RESULTS), "stage": stage,
        "stop_class": _word(run_history.stop_class(result), run_history.STOP_CLASSES), "stop_code": code,
        "kind": _kind(result, stage, code), "why": stop_reasons.why(result, manifest),
        "previous": _previous(previous), "plan": _plan(manifest),
        "statuses": _tally([_word(_dict(r).get("status"), STATUSES) or "other" for r in packages.values()])
        if isinstance(packages, dict) else None,
        "fix_cycles": _number(result.get("fix_cycles")), "agent_calls": _number(result.get("agent_calls")),
        "verifications": {"mode": _word(checks.get("mode"), MODES), "full": _number(checks.get("full")),
                          "scoped": _number(checks.get("scoped"))} if checks else None,
        "phases": None if phases is None else {_word(p.get("name"), PHASES) or "other":
                                               _word(p.get("status"), PHASE_STATUSES) for p in phases},
        "review": _review(result),
        "qa": {"status": _word(qa.get("status"), QA_STATUSES), "defects": _count(qa.get("defects"))} if qa else None,
        "acted": _acted(result),
        "pending": _tally([_word(p.get("type"), PENDING) or "other" for p in _rows(pending)])
        if isinstance(pending, list) else None,
        "seconds": _seconds(timings), "commands": _commands(timings, manifest),
        "tokens": _sums(_rows(agents), "agent", AGENTS, TOKENS, "calls") if isinstance(agents, list) else None,
    }


def _allowed(value, key):
    if value is None or isinstance(value, bool) or _number(value) is not None:
        return True
    if not isinstance(value, str):
        return False
    if key in ("flow_version", "python") and VERSION_RE.match(value):
        return True
    return all(part in WORDS for part in (re.split(r"[/+]", value) if key == "kind" else [value]))


def problems(report, where="report", key=None):
    """The places that hold something other than a number, a boolean, null, a version or a word of WORDS, as a value or
    as a key. A problem names its place, never what it holds."""
    if isinstance(report, dict):
        found = [f"{where}: a key that is no known word" for k in report if k not in WORDS]
        return found + [p for k, v in report.items() if k in WORDS for p in problems(v, f"{where}.{k}", k)]
    if isinstance(report, list):
        return [p for i, v in enumerate(report) for p in problems(v, f"{where}[{i}]", key)]
    return [] if _allowed(report, key) else [f"{where}: a value that is no number and no known word"]


def _read(path):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def _idle():
    """True when the log holds nothing but a run's preparation."""
    return not any(line.get("command") or line.get("step") not in (None, *PREPARATION) for line in command_log._lines())


def _begun(last):
    """LAST_RUN for a run that begins now: its `before` is the run that ended, or the one that died, before it."""
    import stage
    before = None
    if last and last.get("result"):
        before = {k: last.get(k) for k in ("plan", "result", "stop_code")}
    elif last and not _idle():
        before = {"plan": last.get("plan"), "result": "unfinished", "stop_code": None}
    elif last:  # the preparation repeated, or the plan asked for by hand
        before = last.get("before")
    return {"plan": stage.plan_hash(), "result": None, "stage": None, "stop_code": None, "file": None,
            "started": True, "before": before if isinstance(before, dict) else None}


def start():
    """A run begins: called before its log is emptied. An OSError costs nothing but the next report's `previous`."""
    try:
        _write(LAST_RUN, _begun(_read(LAST_RUN)))
    except OSError:
        pass


def _is_of_last(last, stop_stage, code):
    """Whether a result is the last started run's. Only one that stops at `prepare` can be of a run that never reached
    pipeline-plan: the hook check failed, or its answer was lost."""
    import stage
    if stop_stage != "prepare":
        return True
    if not last or last.get("plan") != stage.plan_hash():
        return False
    if last.get("result"):
        return (last.get("stage"), last.get("stop_code")) == ("prepare", code)
    return _idle()


def _file_name(result, last, own, code):
    if own and isinstance(last.get("file"), str) and FILE_RE.match(last["file"]):
        return last["file"]
    run = str(result.get("run_id") or "")
    run = run if run_history.RUN_ID_RE.match(run) and FILE_RE.match(run) else NO_ID
    return run if own else f"{run}-unstarted-{code}"


def record(result, engine):
    """Writes the report of a saved result and notes how the run ended; the report's path, or None when none was
    written. An OSError never costs the result."""
    result, last = _dict(result), _read(LAST_RUN)
    stop_stage, code = _stage(result), run_history.stop_code(result)
    own = _is_of_last(last, stop_stage, code)
    if not own or last is None:
        last = _begun(last)
    started, before = own and last.get("started") is not False, _dict(last.get("before"))
    previous = dict(before, same_plan=before.get("plan") == last.get("plan")) if before else None
    name = _file_name(result, last, own, code)
    timings = result.get("timings") if started else None  # else the log is still that of the run before
    report, path = build_report(dict(result, timings=timings), engine, previous), FEEDBACK / f"{name}.json"
    try:
        ended = {"result": str(result.get("result")), "stage": stop_stage, "stop_code": code, "file": name,
                 "started": started}
        _write(LAST_RUN, {**last, **ended})
    except OSError:
        pass
    if problems(report):
        return None
    try:
        _write(path, report)
        run_history.keep_newest(FEEDBACK, KEPT)
    except OSError:
        return None
    return path


def last_report():
    """The newest report, or None."""
    found = sorted(FEEDBACK.glob("*.json"), key=lambda p: (p.stat().st_mtime_ns, p.name))
    return _read(found[-1]) if found else None


def render(report):
    """The report as Markdown, a line per key; what is empty is left out."""
    lines = [f"- {k}: {v if isinstance(v, (str, int, float)) else json.dumps(v, ensure_ascii=False)}"
             for k, v in report.items() if v not in (None, [], {})]
    return "\n".join(["# Feedback report", "", *lines])

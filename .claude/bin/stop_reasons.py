"""Why a run was blocked, for the feedback report (design 0122, issue 376): in words of the closed lists below. What an
agent wrote is read here and dropped: no path, id or word of it leaves this module.
"""
import re

import run_history
from core import ROOT, at_entity, docs_entity, owns, qa_entity

DONE = ("DONE", "DONE_WITH_CONCERNS")
WHERE = ("acceptance", "design", "flaky", "package")  # a blocker's `in`, as both engines' schemas have it
SAID = (*WHERE, "unsaid", "missing context", "no report")
ABOUT = ("refused command", "another package", "test zone", "nobody", "own files", "no file", "other")
CITED = ("architecture.md", ".claude/bin/agentic.py")  # a blocker cites them: they are not what is in the way
HOOK_REFUSED_RE = re.compile(  # the hook's refusals of a command (guardrail, gate_guard, inline_code, open_stdin)
    r"command blocked,|blocked for safety|gatekeeper: only an agentic\.py command|"
    r"this command writes .+?, (?:which is outside your zone|is not written by any agent)|"
    r"characters cannot be checked: split it|bypassing git hooks \(|freeing a claim is for the main thread|"
    r"agentic\.py \S+(?: --fix)? is for the main thread|the flow changed since this run began|"
    r"run the flow's commands \(agentic\.py\) in the foreground|this exact command already ran in this call|"
    r"Your shell is in .+?, not the repository root")
ENDED_BY_TIMEOUT = ("prepare", "after-wave")  # the calls whose timeout ends the run, by how their label begins
CLOSE_MARKS = (  # what stage.py prints at a close
    ("OUTSIDE OWNERSHIP", "outside zone"), ("git state changed during the stage", "git changed"),
    ("GUARDRAIL HOOK SAW NO FLOW AGENT", "hook silent"), ("CONTENT NOT ALLOWED", "content not allowed"),
    ("no state given", "no state"), ("THE FLOW CHANGED", "flow changed"))
CLOSE = (*(word for _, word in CLOSE_MARKS), "no answer")
NOT_DONE_RE = re.compile(r"^NOT DONE: (.*)$", re.M)  # what close-stage prints of not_done()
ENDED = "RESULT:"  # the last line of every close
LOST_CAUSES = (  # what the workflow's lost() adds to the stop
    ("the gatekeeper refused the command twice", "refused"), ("the saved result was not this call's", "not saved"),
    ("the saved one could not be read either", "unreadable"))
LOST = (*(word for _, word in LOST_CAUSES), "timed out", "no reply")


def not_done(marks):
    """The line of close-stage with what was not done, from its [(id, state)]: "WP-01=blocker"."""
    return " ".join(f"{jid}={state}" for jid, state in marks if state not in ("done", "pass"))


def _dict(value):
    return value if isinstance(value, dict) else {}


def _files(entity):
    files = _dict(entity).get("files")
    return [f for f in files if isinstance(f, str)] if isinstance(files, list) else []


def _zones(manifest):
    """({package: its files}, the acceptance and QA zones, the documentation's) of a plan."""
    packages = manifest.get("work_packages")
    zones = {str(wp.get("id")): _files(wp) for wp in packages if isinstance(wp, dict)} \
        if isinstance(packages, list) else {}
    tests = [f for key, entity in (("acceptance", at_entity), ("qa", qa_entity))
             if isinstance(manifest.get(key, {}), dict) for f in _files(entity(manifest))]
    return zones, tests, _files(docs_entity(manifest))


def _names(text, pattern):
    """Whether a text names a file or a folder ("/" at its end) of the plan, whole."""
    end = "" if pattern.endswith("/") else r"(?![\w/-]|\.\w)"
    return re.search(rf"(?<![\w./@+-]){re.escape(pattern)}{end}", text) is not None


def _missing(text, files):
    """The files a text names that do not exist, in a folder at the root of the repository that does."""
    from verification import FINDING_PATH_RE
    roots = {path.split("/", 1)[0] for path in files if "/" in path}

    def exists(path):
        try:
            return (ROOT / path).exists()
        except (OSError, ValueError):  # a token too long for a name
            return True
    return [path for path in FINDING_PATH_RE.findall(text)
            if "/" in path and path.split("/", 1)[0] in roots and _names(text, path) and not exists(path)]


def _unowned(text, owned):
    """Whether a text names a file of the repository, or one missing from it, that no zone owns. What git ignores, such
    as an installed dependency in a trace, is no file of the repository."""
    from path_forms import repo_files
    # A bare word such as `build` may be a file at the root, and is more often the word.
    files = repo_files()
    known = [path for path in files if path in text and re.search(r"[/.A-Z]", path) and _names(text, path)]
    return any(path not in CITED and not any(owns(zone, path) for zone in owned)
               for path in known + _missing(text, files))


def _about(wid, text, manifest):
    """The first word of ABOUT that the text of a blocker gives."""
    if HOOK_REFUSED_RE.search(text):
        return "refused command"
    if not manifest:
        return "other"
    from path_forms import whole
    packages, tests, docs = _zones(manifest)
    own = packages.pop(wid, [])
    others = [f for files in packages.values() for f in files]
    owned = [*own, *others, *tests, *docs]
    text = whole(text, owned)

    def some(zone):
        return any(_names(text, pattern) for pattern in zone)

    found = (("another package", some(others)), ("test zone", some(tests)), ("nobody", _unowned(text, owned)),
             ("own files", some(own)), ("other", some(docs)))
    return next((word for word, named in found if named), "no file")


def _rows(value):
    return [row for row in value if isinstance(row, dict)] if isinstance(value, list) else []


def _last_close(result):
    """(whether it is red, its output) of the last close of a stage. The baseline is no close."""
    stages = result.get("stages")
    last = _dict(stages[-1]) if isinstance(stages, list) and stages else {}
    text = last.get("check")
    return last.get("ok") is False and last.get("stage") != "baseline", text if isinstance(text, str) else ""


def _stopping(result):
    """The ids of the packages that caused the stop, as the engines and close-stage left it said. The last report of a
    package stays in the result when the run went on without it, so a report alone is no reason."""
    stop, repairs = run_history.stop_code(result), _rows(result.get("acceptance_repairs"))
    if stop == "acceptance-not-repaired":
        wps = repairs[-1].get("wps") if repairs else None
        return wps if isinstance(wps, list) else []
    if stop not in ("wave-blocked", "fix-blocked"):
        return []
    red, text = _last_close(result)
    if red:
        line = NOT_DONE_RE.search(text)
        return [item.partition("=")[0] for item in line.group(1).split()] if line else []
    # A green close: the budget cannot pay the repair of the tests that block these packages.
    waiting = [wid for wid, report in _dict(result.get("work_packages")).items()
               if _dict(_dict(report).get("blocker")).get("in") == "acceptance"]
    repaired = [wid for row in repairs if isinstance(row.get("wps"), list) for wid in row["wps"]]
    return [wid for wid in waiting if wid not in repaired] or waiting


def _open(result):
    """The packages that are a reason: those that caused the stop, and those with a `blocked fix` left to a person."""
    ids = _stopping(result) + [r.get("wp") for r in _rows(result.get("pending")) if r.get("type") == "blocked fix"]
    return {wid: report for wid, report in _dict(result.get("work_packages")).items()
            if wid in ids and _dict(report).get("status") not in DONE}


def _text(blocker, missing):
    options = blocker.get("options")
    parts = [blocker.get("missing"), *(options if isinstance(options, list) else [options]), missing.get("what")]
    return "\n".join(part for part in parts if isinstance(part, str))


def _blocked(result, manifest):
    """{said: {about: count}} of the packages that are a reason, or None when there is none."""
    found = {}
    for wid, report in _open(result).items():
        blocker, missing = _dict(_dict(report).get("blocker")), _dict(_dict(report).get("missing_context"))
        where = blocker.get("in")
        said = "no report" if not isinstance(report, dict) else "missing context" \
            if report.get("status") == "NEEDS_CONTEXT" else where if isinstance(where, str) and where in WHERE \
            else "unsaid"
        about = _about(wid, _text(blocker, missing), manifest)
        row = found.setdefault(said, {})
        row[about] = row.get(about, 0) + 1
    return found or None


def _close(result):
    """What the last close of a stage refused, or None when it was green: a red one that a repair fixed is followed by a
    green one."""
    red, text = _last_close(result)
    if not red:
        return None
    return sorted(w for mark, w in CLOSE_MARKS if mark in text) or (None if ENDED in text else ["no answer"])


def _lost(result):
    if run_history.stop_code(result) != "gatekeeper-lost":
        return None
    cause = next((word for text, word in LOST_CAUSES if text in result["detail"]), None)
    labels = result.get("gate_timeouts")
    last = labels[-1] if isinstance(labels, list) and labels else None
    return cause or ("timed out" if isinstance(last, str) and last.startswith(ENDED_BY_TIMEOUT) else "no reply")


def why(result, manifest):
    """{"blocked", "close", "lost"} of a result, each None when it is no reason, or None for a run that ended OK. The
    manifest may be None. Never raises on an ill-typed value."""
    result = _dict(result)
    if result.get("result") == "OK":
        return None
    return {"blocked": _blocked(result, _dict(manifest)), "close": _close(result),
            "lost": _lost(result)}

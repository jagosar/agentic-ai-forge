"""The known problems a release carries (design 0106, issue 352): each with the kind of stop it shows as, its issue,
its status and the version that fixed it. The flow compares the file with a feedback report to say that a cause of a
stop is known or fixed. Two causes can show as one kind, so every sentence says "a cause of". No network, no model;
nothing here raises to its caller.
"""
import json
import re
from pathlib import Path

from core import ROOT

FILE = ".claude/workflows/known-problems.json"
SCHEMA = 1
STATUSES = ("open", "fixed")
KEYS = {"open": {"fingerprint", "issue", "status"}, "fixed": {"fingerprint", "issue", "status", "fixed_in"}}
FIXED_IN_RE = re.compile(r"\d{1,4}(\.\d{1,4}){1,2}")
NO_VERSION = "this copy of the flow"
SENTENCES = {
    "upgrade": "A cause of this kind of stop was fixed in {fixed_in} (issue #{issue}); this report comes from "
               "{flow_version}, before that fix.",
    "again": "A cause of this kind of stop was fixed in {fixed_in} (issue #{issue}), and it stopped again on "
             "{flow_version}: another cause, or a fix that did not hold.",
    "open": "This kind of stop is known (issue #{issue}, not fixed yet).",
}
UPGRADE_LINE = ("this upgrade fixes a cause of a stop this repository had on {flow_version} (issue #{issue}, fixed in "
                "{fixed_in})")


def _version(value):
    from upgrade import version_key  # here: upgrade is not needed to load this module
    return version_key(value) if isinstance(value, str) else None


def _entry_problem(entry):
    """What is wrong with one entry, or None."""
    from feedback_issue import NONE, _is_kind
    if not isinstance(entry, dict) or entry.get("status") not in STATUSES:
        return "an entry is no object with a status of " + " or ".join(STATUSES)
    if set(entry) != KEYS[entry["status"]]:
        return "an entry has other keys than its status asks for (fixed_in with fixed, and only then)"
    mark, issue = entry["fingerprint"], entry["issue"]
    if not isinstance(mark, str) or mark == NONE or not _is_kind(mark):
        return "a fingerprint is no kind of stop"
    if isinstance(issue, bool) or not isinstance(issue, int) or issue < 1:
        return "an issue is no whole number above 0"
    fixed = entry.get("fixed_in")
    if entry["status"] == "fixed" and not (isinstance(fixed, str) and FIXED_IN_RE.fullmatch(fixed)):
        return "fixed_in is no version"
    return None


def file_problems(data):
    """What is wrong with the file's content; [] when it is good."""
    if not isinstance(data, dict) or data.get("schema") != SCHEMA or not isinstance(data.get("problems"), list):
        return [f"the file is no object with schema {SCHEMA} and a list of problems"]
    found = [p for p in map(_entry_problem, data["problems"]) if p]
    seen = [json.dumps(e, sort_keys=True) for e in data["problems"] if isinstance(e, dict)]
    return found + (["the same entry twice"] if len(seen) != len(set(seen)) else [])


def load(root=None):
    """The entries of the file under root; [] when it is missing, unreadable or not good."""
    try:
        data = json.loads((Path(root or ROOT) / FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [] if file_problems(data) else data["problems"]


def _matches(kind, entry):
    return isinstance(kind, str) and (kind == entry["fingerprint"] or kind.startswith(entry["fingerprint"] + "/"))


def _advice(entry, flow_version):
    if entry["status"] == "open":
        return "open"
    version = _version(flow_version)
    return "upgrade" if version is not None and _version(entry["fixed_in"]) > version else "again"


def known(kind, flow_version, entries):
    """[{"issue", "status", "fixed_in", "advice"}] for the entries the kind matches, in the file's order."""
    return [{"issue": e["issue"], "status": e["status"], "fixed_in": e.get("fixed_in"),
             "advice": _advice(e, flow_version)} for e in entries if _matches(kind, e)]


def lines(kind, flow_version, entries):
    """A sentence per known entry, for a person."""
    shown = flow_version if _version(flow_version) is not None else NO_VERSION
    return [SENTENCES[k["advice"]].format(flow_version=shown, **k) for k in known(kind, flow_version, entries)]


def text(report):
    """"" or two line breaks and the sentences of a report: what the plain `feedback` adds to it."""
    report = report if isinstance(report, dict) else {}
    found = lines(report.get("kind"), report.get("flow_version"), load())
    return "\n\n" + "\n".join(found) if found else ""


def fixed_by_upgrade(reports, old, new, entries):
    """A line per fixed entry that an upgrade from `old` to `new` brings to a repository whose kept reports show its
    kind: fixed after the report's version and after `old` (when it is a version), and not after `new`."""
    low, high, found = _version(old), _version(new), []
    for entry in entries if high is not None else []:
        fixed = _version(entry.get("fixed_in"))
        if fixed is None or fixed > high or (low is not None and fixed <= low):
            continue
        versions = [r["flow_version"] for r in reports
                    if isinstance(r, dict) and _matches(r.get("kind"), entry) and _version(r.get("flow_version"))]
        versions = [v for v in versions if _version(v) < fixed]
        if versions:
            found.append(UPGRADE_LINE.format(flow_version=max(versions, key=_version), **entry))
    return found

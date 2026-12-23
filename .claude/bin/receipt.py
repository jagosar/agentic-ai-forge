"""The run receipt: a short summary of a finished run, built only from what the harness recorded (design 0052,
issues 187 and 65). No model is involved: every line comes from the run's record, never from an agent's claim.
"""
import json
import re
from collections import Counter

from core import ROOT, STATE
from findings import _without_root
from pipeline_parts import outside_zone_files

BLOCKING_SEVERITIES = ("critical", "high")
DONE_STATUSES = ("DONE", "DONE_WITH_CONCERNS")
CHANGED_RE = re.compile(r"^(WP-\d+|AT|QA|DOCS): \d+ file\(s\) changed(?:: (.+))?$", re.M)
OUTSIDE = "outside any zone"
CUT_MARKS = ("[truncated]", "[trimmed]")  # launch.py cut the start of a long output, where the files are
NO_WRITING_STAGES = ("prepare", "baseline", "budget", "stopped")
SEE = "; until the commit, `git status` shows them"
SECTIONS = ("Goal", "Result", "Changed", "Verified", "Not verified", "Risks", "Approval needed", "Metrics")


def _unverified_gaps(result):
    """Design 0086 (issue 269): QA's gaps with no evidence (a plain string, as before, has none): a person checks them
    before trusting them."""
    gaps = _list(_dict(result.get("qa")).get("gaps"))
    return [g if isinstance(g, str) else str(g.get("gap")) for g in gaps
            if isinstance(g, str) or (isinstance(g, dict) and not (isinstance(g.get("evidence"), str)
                                                                   and g["evidence"].strip()))]


def _review_unread(result):
    """Design 0078 (issue 249): per review axis, the package diffs of runs/review/index.json it did not report as
    read; only the axes with some, {} without an index or a review record."""
    read = _dict(_dict(result.get("review")).get("diffs_read"))
    try:
        index = json.loads((STATE / "runs" / "review" / "index.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    paths = [e.get("path") for e in _list(index) if isinstance(e, dict)]
    if not read or not paths:
        return {}
    unread = {axis: [p for p in paths if p not in _list(read.get(axis))] for axis in ("spec", "standards")}
    return {axis: items for axis, items in unread.items() if items}


def _list(value):
    return value if isinstance(value, list) else []


def _dict(value):
    return value if isinstance(value, dict) else {}


def _checks(result):
    return [s["check"] for s in _list(result.get("stages")) if isinstance(s, dict) and isinstance(s.get("check"), str)]


def _relative(path):
    return _without_root(path, str(ROOT)).removeprefix("./")


def _changed(result):
    """{id: files} (design 0098, issue 329): what every close of a stage saw changed, not the last report's claim, which
    a fix replaces; a package no close names gives its report's files."""
    found = {}
    for check in _checks(result):
        for ident, files in CHANGED_RE.findall(check):
            found.setdefault(ident, set()).update(f for f in files.strip().split(", ") if f)
        found.setdefault(OUTSIDE, set()).update(outside_zone_files(check))
    for wp, rep in _dict(result.get("work_packages")).items():
        if wp not in found:
            found[wp] = {f for f in _list(_dict(rep).get("files")) if isinstance(f, str)}
    return {ident: sorted(map(_relative, files)) for ident, files in sorted(found.items()) if files}


def _unlisted(result):
    """The sentences that say which files `_changed` cannot know."""
    stage = result.get("failed_stage")
    known = ((result.get("qa") or result.get("qa_test_repairs"), "QA: its files are not in the record"),
             (result.get("at_test_repairs"), "AT: its repair of old tests is not in the record"),
             (any(c.startswith(CUT_MARKS) for c in _checks(result)),
              "the output of a stage was cut: files may be missing"),
             (stage and stage not in NO_WRITING_STAGES,
              f"the run stopped at {stage}: files of that stage may be missing"))
    return [text + SEE for applies, text in known if applies]


def _phases(result):
    return [p for p in _list(_dict(result.get("verification")).get("phases")) if isinstance(p, dict)]


def _not_verified(result):
    out = [p.get("name") for p in _phases(result) if p.get("skipped") or p.get("timed_out")]
    for entry in _list(result.get("not_checked")):
        if isinstance(entry, dict):
            out += [f"{entry.get('agent')}:{entry.get('label')}: {item}" for item in _list(entry.get("items"))]
    return out


def _needs_approval(item):
    return item.get("tier") == "floor" or item.get("severity") in BLOCKING_SEVERITIES


def _approval(pending):
    return [{"type": p.get("type"), "what": p.get("problem") or p.get("test")} for p in pending if _needs_approval(p)]


def _verifications(result):
    """How many verifications answered, as the engines count them (issue 339); a record with no count gives its failed
    ones plus the one that passed after them."""
    counts = [n for n in (_dict(result.get("verifications")).get(kind) for kind in ("full", "scoped"))
              if isinstance(n, int)]
    return sum(counts) if counts else len(_list(result.get("verification_failures"))) + 1


def _metrics(result):
    reports = _dict(result.get("work_packages")).values()
    accepted = sum(1 for r in reports if isinstance(r, dict) and r.get("status") in DONE_STATUSES)
    total = _dict(_dict(result.get("usage")).get("total"))
    cost, tokens = _dict(result.get("review_cost")), None
    groups = _list(cost.get("groups"))
    if isinstance(total.get("input"), int) and isinstance(total.get("output"), int):
        tokens = total["input"] + total["output"]
    return {"agent_calls": result.get("agent_calls"), "fix_cycles": result.get("fix_cycles"),
            "verifier_model": result.get("verifier_model"),
            "cache_read": total.get("cache_read"), "cache_write": total.get("cache_write"),
            "verifications": _verifications(result), "accepted_packages": accepted,
            "verification_mode": result.get("verifications"),
            "review_groups": len(groups) if cost else None,
            "review_group_lines": [g.get("lines") for g in groups if isinstance(g, dict)] if cost else None,
            "review_calls": cost.get("calls"),
            "tokens": tokens, "tokens_per_accepted_package": tokens // accepted if tokens is not None and accepted
            else None}


def build_receipt(result, plan_title=None):
    """The receipt of a run's record: never raises on a missing or ill-typed key."""
    result = _dict(result)
    pending = [p for p in _list(result.get("pending")) if isinstance(p, dict)]
    return {
        "goal": plan_title, "result": result.get("result"), "failed_stage": result.get("failed_stage"),
        "detail": result.get("detail"), "flow_version": result.get("flow_version"),
        "stop_class": result.get("stop_class"), "changed": _changed(result), "unlisted": _unlisted(result),
        "verified": [p.get("name") for p in _phases(result) if p.get("status") == "ok"],
        "flaky": _list(_dict(result.get("verification")).get("flaky")),
        "not_verified": _not_verified(result),
        "risks": {"pending": dict(Counter(str(p.get("type")) for p in pending)),
                  "flaky_claims": _list(result.get("flaky_claims")),
                  "repairs": _list(result.get("acceptance_repairs")) + _list(result.get("test_file_repairs")),
                  "gate_timeouts": _list(result.get("gate_timeouts")),
                  "environment_retries": _list(result.get("environment_retries")),
                  "gaps": _list(_dict(result.get("timings")).get("gaps")),
                  "review_unread": _review_unread(result), "handed_over": _list(result.get("handed_over")),
                  "qa_gaps_unverified": _unverified_gaps(result)},
        "approval_needed": _approval(pending),
        "metrics": _metrics(result),
    }


def _lines(value):
    """Markdown bullet lines for a section's value; ["none"] when it is empty."""
    if isinstance(value, dict):
        items = [f"- {k}: {v}" for k, v in value.items() if v not in (None, [], {}, "")]
    elif isinstance(value, list):
        items = [f"- {v}" for v in value]
    else:
        items = [] if value in (None, "") else [str(value)]
    return items or ["none"]


def render_receipt(receipt):
    """The receipt as Markdown, its sections in the order of SECTIONS."""
    result = {"result": receipt.get("result"), "failed_stage": receipt.get("failed_stage"),
              "detail": receipt.get("detail"), "flow_version": receipt.get("flow_version"),
              "stop_class": receipt.get("stop_class")}
    verified = list(receipt.get("verified") or []) + [f"{f.get('phase')}: flaky {f.get('tests')}"
                                                      for f in receipt.get("flaky") or [] if isinstance(f, dict)]
    bodies = (receipt.get("goal"), result, receipt.get("changed"), verified, receipt.get("not_verified"),
              receipt.get("risks"), receipt.get("approval_needed"), receipt.get("metrics"))
    out = ["# Run receipt", ""]
    unlisted = [f"- {text}" for text in receipt.get("unlisted") or []]
    for title, body in zip(SECTIONS, bodies):
        lines = _lines(body)
        if title == "Changed" and unlisted:
            lines = (lines if body else []) + unlisted
        out += [f"## {title}", ""] + lines + [""]
    return "\n".join(out)

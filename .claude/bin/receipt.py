"""The run receipt: a short summary of a finished run, built only from what the harness recorded (design 0052,
issues 187 and 65). No model is involved: every line comes from the run's record, never from an agent's claim.
"""
import json
from collections import Counter

from core import STATE

BLOCKING_SEVERITIES = ("critical", "high")
DONE_STATUSES = ("DONE", "DONE_WITH_CONCERNS")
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


def _changed(result):
    reports = _dict(result.get("work_packages"))
    return {wp: [f for f in _list(rep.get("files")) if isinstance(f, str)]
            for wp, rep in sorted(reports.items()) if isinstance(rep, dict) and _list(rep.get("files"))}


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


def _metrics(result):
    reports = _dict(result.get("work_packages")).values()
    accepted = sum(1 for r in reports if isinstance(r, dict) and r.get("status") in DONE_STATUSES)
    total = _dict(_dict(result.get("usage")).get("total"))
    tokens = None
    if isinstance(total.get("input"), int) and isinstance(total.get("output"), int):
        tokens = total["input"] + total["output"]
    return {"agent_calls": result.get("agent_calls"), "fix_cycles": result.get("fix_cycles"),
            "verifier_model": result.get("verifier_model"),
            "cache_read": total.get("cache_read"), "cache_write": total.get("cache_write"),
            "verifications": len(_list(result.get("verification_failures"))) + 1, "accepted_packages": accepted,
            "verification_mode": result.get("verifications"),
            "tokens": tokens, "tokens_per_accepted_package": tokens // accepted if tokens is not None and accepted
            else None}


def build_receipt(result, plan_title=None):
    """The receipt of a run's record: never raises on a missing or ill-typed key."""
    result = _dict(result)
    pending = [p for p in _list(result.get("pending")) if isinstance(p, dict)]
    return {
        "goal": plan_title, "result": result.get("result"), "failed_stage": result.get("failed_stage"),
        "detail": result.get("detail"), "flow_version": result.get("flow_version"),
        "stop_class": result.get("stop_class"), "changed": _changed(result),
        "verified": [p.get("name") for p in _phases(result) if p.get("status") == "ok"],
        "flaky": _list(_dict(result.get("verification")).get("flaky")),
        "not_verified": _not_verified(result),
        "risks": {"pending": dict(Counter(str(p.get("type")) for p in pending)),
                  "flaky_claims": _list(result.get("flaky_claims")),
                  "repairs": _list(result.get("acceptance_repairs")) + _list(result.get("test_file_repairs")),
                  "gate_timeouts": _list(result.get("gate_timeouts")),
                  "environment_retries": _list(result.get("environment_retries")),
                  "gaps": _list(_dict(result.get("timings")).get("gaps")),
                  "review_unread": _review_unread(result),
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
    for title, body in zip(SECTIONS, bodies):
        out += [f"## {title}", ""] + _lines(body) + [""]
    return "\n".join(out)

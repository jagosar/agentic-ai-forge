"""The run history (design 0071, issues 255 and 256): each saved result carries its flow version, its run id and the
class of its stop, and appends one line to .claude/state/runs/history.jsonl; `agentic.py stats` reads it back as the
first-run OK rate per plan and the stops by class and by version. Deterministic; no model.
"""
import json
import re
import time

import command_log
from core import STATE

HISTORY = STATE / "runs" / "history.jsonl"
RESULTS = STATE / "runs" / "results"  # design 0092 (issue 296): each run's full result, by run id
DETAIL_MAX = 500  # a history line's detail, cut: the full one is in RESULTS
RESULTS_KEPT = 30  # the newest full results kept
RUN_ID_RE = re.compile(r"^[\w.-]{1,80}$")
STOP_CLASSES = ("flow", "environment", "project", "unknown")
# (opening words of a stop's detail, its class), checked in order. The texts are both engines' (test_cycle_ze checks).
STOP_TABLE = (
    ("the gatekeeper returned no usable result", "environment"),
    ("the gatekeeper could not find .claude/bin/agentic.py", "environment"),
    ("the guardrail hook is not running", "environment"),
    ("the baseline could not be measured", "environment"),
    ("the budget of", "environment"),
    ("QA did not run: the environment refused", "environment"),
    ("verification timed out", "environment"),
    ("the stage could not be opened", "environment"),
    ("the acceptance stage could not be", "environment"),
    ("the review stage could not be opened", "environment"),
    ("the QA stage could not be opened", "environment"),
    ("a verification phase fails and no work package owns the failure", "project"),
    ("the wave ended with blockers", "project"),
    ("the test-author could not repair the acceptance tests", "project"),
    ("the test-author's fix did not pass", "project"),
    ("the test-author's repair of old tests did not pass", "project"),
    ("the existing suite is not green before the refactor", "project"),
    ("pipeline-plan failed: the manifest is not valid", "project"),
    ("the fix ended with blockers", "project"),
    ("the test-author cannot test some criterion", "project"),
    ("acceptance did not end up red", "project"),
    ("files changed during", "flow"),
    ("the reviewer returned no", "flow"),
    ("the standards reviewer returned no", "flow"),
    ("pipeline-plan produced no readable output", "flow"),
    ("the test-author returned no usable report", "flow"),
    ("the test-auditor returned no report", "flow"),
    ("QA returned no report", "flow"),
)


def stop_class(result):
    """None for an OK result; the table's class when the detail starts with a row's words (checked first: QA's
    environment stop has no failed_stage); "project" for any other REVIEW with no failed_stage; else "unknown"."""
    if not isinstance(result, dict):
        return "unknown"
    if result.get("result") == "OK":
        return None
    detail = result.get("detail") if isinstance(result.get("detail"), str) else ""
    for words, cls in STOP_TABLE:
        if detail.startswith(words):
            return cls
    return "project" if not result.get("failed_stage") else "unknown"


def stamp(result, run=None):
    """A copy of the result with flow_version, run_id (run, else the flow's run id) and stop_class."""
    import installer
    return dict(result, flow_version=installer.flow_version(), run_id=run or command_log.run_id(),
                stop_class=stop_class(result))


def record(result):
    """Appends the result's history line to HISTORY, creating its folder; an OSError is ignored."""
    import stage
    timings = result.get("timings") if isinstance(result.get("timings"), dict) else {}
    seconds = timings.get("seconds")
    line = {"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "flow_version": result.get("flow_version"),
            "run_id": result.get("run_id"), "plan": stage.plan_hash(), "result": result.get("result"),
            "failed_stage": result.get("failed_stage"), "stop_class": result.get("stop_class"),
            "detail": str(result.get("detail"))[:DETAIL_MAX] if result.get("detail") else None,
            "fix_cycles": result.get("fix_cycles"), "verification_mode": result.get("verifications"),
            "step_seconds": seconds if isinstance(seconds, (int, float)) and not isinstance(seconds, bool) else None}
    try:
        HISTORY.parent.mkdir(parents=True, exist_ok=True)
        with open(HISTORY, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(line, ensure_ascii=False) + "\n")
        keep_result(result)
    except OSError:
        pass


def keep_result(result):
    """Design 0092 (issue 296): the run's whole result as RESULTS/<run id>.json, the newest RESULTS_KEPT kept. A run id
    that is not a plain name (no separators) is not used as a file name."""
    run = str(result.get("run_id") or "")
    if not RUN_ID_RE.match(run) or run.startswith("."):
        return
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / f"{run}.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    kept = sorted(RESULTS.glob("*.json"), key=lambda p: (p.stat().st_mtime_ns, p.name))
    for old in kept[:-RESULTS_KEPT]:
        old.unlink(missing_ok=True)


def _parsed(lines):
    kept = []
    for i, text in enumerate(lines):
        try:
            line = json.loads(text)
        except (TypeError, ValueError):
            continue
        if isinstance(line, dict) and line.get("plan"):
            kept.append((str(line.get("at") or ""), i, line))
    return [line for _, _, line in sorted(kept, key=lambda x: (x[0], x[1]))]


def stats(lines=None):
    """The runs, the first-run OK rate over the plans, and the stops by class and by version (see design 0071)."""
    if lines is None:
        try:
            lines = HISTORY.read_text(encoding="utf-8").splitlines()
        except OSError:
            lines = []
    runs = _parsed(lines)
    firsts, stops, by_version = {}, {}, {}
    for line in runs:
        firsts.setdefault(line["plan"], line)
        version = by_version.setdefault(str(line.get("flow_version")), {"runs": 0, "ok": 0, "stops": {}})
        version["runs"] += 1
        if line.get("result") == "OK":
            version["ok"] += 1
            continue
        cls = line.get("stop_class") if line.get("stop_class") in STOP_CLASSES else "unknown"
        stops[cls] = stops.get(cls, 0) + 1
        version["stops"][cls] = version["stops"].get(cls, 0) + 1
    ok = sum(1 for line in firsts.values() if line.get("result") == "OK")
    return {"runs": len(runs), "plans": len(firsts), "first_run_ok": ok,
            "first_run_ok_rate": round(ok / len(firsts), 2) if firsts else None, "stops": stops,
            "by_version": by_version}

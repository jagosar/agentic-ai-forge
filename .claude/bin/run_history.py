"""The run history (design 0071, issues 255 and 256): each saved result carries its flow version, its run id and the
class of its stop, and appends one line to .claude/state/runs/history.jsonl; `agentic.py stats` reads it back as the
first-run OK rate per plan and the stops by class and by version. Deterministic; no model.
"""
import json
import re
import sys
import time

import command_log
from core import OPEN_STAGE, STATE, UNCHECKED_STAGES, die, ledger_read

HISTORY = STATE / "runs" / "history.jsonl"
RESULTS = STATE / "runs" / "results"  # design 0092 (issue 296): each run's full result, by run id
DETAIL_MAX = 500  # a history line's detail, cut: the full one is in RESULTS
RESULTS_KEPT = 30  # the newest full results kept
RUN_ID_RE = re.compile(r"^[\w.-]{1,80}$")
STOP_CLASSES = ("flow", "environment", "project", "unknown")
# (opening words of a stop's detail, its class, its code), checked in order. The texts are both engines' (test_cycle_ze
# checks). A code is the same in every version: the feedback report groups by it (design 0101).
STOP_TABLE = (
    ("the gatekeeper returned no usable result", "environment", "gatekeeper-lost"),
    ("the gatekeeper could not find .claude/bin/agentic.py", "environment", "not-at-root"),
    ("the guardrail hook is not running", "environment", "hook-not-running"),
    ("the baseline could not be measured", "environment", "baseline-not-measured"),
    ("the budget of", "environment", "budget"),
    ("QA did not run: the environment refused", "environment", "qa-refused-by-environment"),
    ("verification timed out", "environment", "verification-timeout"),
    ("the stage could not be opened", "environment", "stage-not-opened"),
    ("the acceptance stage could not be", "environment", "stage-not-opened"),
    ("the review stage could not be opened", "environment", "stage-not-opened"),
    ("the QA stage could not be opened", "environment", "stage-not-opened"),
    ("a verification phase fails and no work package owns the failure", "project", "no-owner"),
    ("the wave was not opened: after wave", "project", "wave-broke-another"),
    ("the wave ended with blockers", "project", "wave-blocked"),
    ("the test-author could not repair the acceptance tests", "project", "acceptance-not-repaired"),
    ("the test-author's fix did not pass", "project", "fix-not-accepted"),
    ("the test-author's repair of old tests did not pass", "project", "fix-not-accepted"),
    ("the existing suite is not green before the refactor", "project", "suite-not-green"),
    ("pipeline-plan failed: the manifest is not valid", "project", "manifest-invalid"),
    ("the fix ended with blockers", "project", "fix-blocked"),
    ("the test-author cannot test some criterion", "project", "criterion-untestable"),
    ("acceptance did not end up red", "project", "acceptance-not-red"),
    ("files changed during", "flow", "wrote-outside"),
    ("the reviewer returned no", "flow", "no-report"),
    ("the standards reviewer returned no", "flow", "no-report"),
    ("pipeline-plan produced no readable output", "flow", "plan-unreadable"),
    ("the test-author returned no usable report", "flow", "no-report"),
    ("the test-auditor returned no report", "flow", "no-report"),
    ("QA returned no report", "flow", "no-report"),
    ("briefs failed", "flow", "briefs-failed"),
    ("the close of the stage refused what the repair of its lint findings changed", "project", "fix-not-accepted"),
    ("the run was stopped with `agentic.py stop`", "unknown", "stopped-by-hand"),
)


def _stop(result, column, unstaged):
    """The table's value in `column` for a result that is not OK: the row its detail starts with (checked first: QA's
    environment stop has no failed_stage), else `unstaged` with no failed_stage, else "unknown"; None when it is OK."""
    if not isinstance(result, dict):
        return "unknown"
    if result.get("result") == "OK":
        return None
    detail = result.get("detail") if isinstance(result.get("detail"), str) else ""
    row = next((row for row in STOP_TABLE if detail.startswith(row[0])), None)
    if row:
        return row[column]
    return unstaged if not result.get("failed_stage") else "unknown"


def stop_class(result):
    """None for an OK result, the table's class, "project" for any other REVIEW with no failed_stage, else "unknown"."""
    return _stop(result, 1, "project")


def stop_code(result):
    """None for an OK result, the table's code, "open-items" for another REVIEW with no failed_stage, else "unknown"."""
    return _stop(result, 2, "open-items")


def stamp(result, run=None):
    """A copy of the result with flow_version, run_id (run, else the flow's run id) and stop_class."""
    import installer
    return dict(result, flow_version=installer.flow_version(), run_id=run or command_log.run_id(),
                stop_class=stop_class(result))


def record(result, engine=None):
    """Appends the result's history line to HISTORY, creating its folder; an OSError is ignored. Then writes the
    feedback report (design 0101), and returns its path or None. The fallback's record then offers it at a terminal."""
    import feedback
    import seal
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
    # Design 0129: the run ended; a change that nobody had found is found here.
    changed = seal.lift(engine == "fallback" or _run_ended(result))
    if changed:  # the engines' stops do not carry it: this is where the person reads it
        print("\n".join(seal.told(changed)), file=sys.stderr)
    if (STATE / UNCHECKED_STAGES).exists():  # a close says it in its text, which nobody reads in a good run
        stages = sorted(set((STATE / UNCHECKED_STAGES).read_text(encoding="utf-8").split()))
        print(f"{stage.NOT_CHECKED}: stage {', '.join(stages)} was not searched for secrets, disabled tests or changed "
              "quality configuration. Look at its diff before you commit.", file=sys.stderr)
    path = feedback.record(result, engine or "native")
    if engine == "fallback" and path:  # design 0106: a person at the terminal gets the offer /implement makes
        import feedback_issue
        feedback_issue.terminal_offer()
    return path


SAVE_RESULT_USAGE = "Uso: save-result [FILE | --from TASK_OUTPUT] [--run RUN_ID]"


def save_result_args(args):
    """(FILE or None, RUN_ID or None, TASK_OUTPUT or None) of save-result's command line: at most one of each, in any
    order, and never both FILE and --from."""
    rest, found = list(args), {}
    for flag in ("--run", "--from"):
        if flag in rest:
            i = rest.index(flag)
            if i + 1 >= len(rest) or rest[i + 1].startswith("--"):
                die(SAVE_RESULT_USAGE)
            found[flag] = rest[i + 1]
            del rest[i:i + 2]
    if len(rest) > 1 or any(a.startswith("--") for a in rest) or (rest and "--from" in found):
        die(SAVE_RESULT_USAGE)
    return (rest[0] if rest else None), found.get("--run"), found.get("--from")


def _run_ended(result):
    """Whether the run that pipeline-plan started last is the one of this result: it closed some stage, and has none
    open but the one where the result says it stopped. The result of an earlier run may be saved while another goes on,
    and that one keeps its seal (design 0129)."""
    if not command_log.ran_step("close-stage"):
        return False
    stages = ledger_read().get("_stages") or {}
    stopped = re.sub(r"^(?:fix )?wave ", "", str(result.get("failed_stage") or ""))
    still_open = {label for label, v in stages.items() if OPEN_STAGE in str(v)}
    return still_open <= {"acceptance" if stopped == "0" else stopped}


def keep_result(result):
    """Design 0092 (issue 296): the run's whole result as RESULTS/<run id>.json, the newest RESULTS_KEPT kept. A run id
    that is not a plain name (no separators) is not used as a file name."""
    run = str(result.get("run_id") or "")
    if not RUN_ID_RE.match(run) or run.startswith("."):
        return
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / f"{run}.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    keep_newest(RESULTS, RESULTS_KEPT)


def keep_newest(folder, kept):
    """Deletes a folder's *.json files but the `kept` newest."""
    found = sorted(folder.glob("*.json"), key=lambda p: (p.stat().st_mtime_ns, p.name))
    for old in found[:-kept]:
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

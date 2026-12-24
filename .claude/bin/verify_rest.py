"""`verify --rest` (design 0117, issue 362): when a failed verification is about to end the run, the phases it left out
run once, so the result says everything that fails. They name no package: nobody is going to fix them in this run.
"""
import json
import sys
import time

from core import STATE, VERIFY_PHASES, at_entity

LAST = STATE / "runs" / "verify.json"
NEEDED = "build"  # nothing after it means anything without it
LINES = 10
KEPT = ("name", "status", "failing_lines", "timed_out")


def _left_out():
    """(the phase that cut the last verify, the names it left out, whether time cut it)."""
    try:
        phases = json.loads(LAST.read_text(encoding="utf-8"))["phases"]
        cut = next((p["cut_after"] for p in phases if p.get("cut_after")), None)
        timed = any(p.get("name") == cut and p.get("timed_out") for p in phases)
        return cut, [p["name"] for p in phases if p.get("cut_after")], timed
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None, [], False


def _run(manifest, names):
    import verification
    started = time.monotonic()
    classify = verification.classifier(manifest, started)
    commands, out = manifest.get("verify", {}), []
    for name in (n for n in VERIFY_PHASES if n in names and n in commands):
        out.append(classify(verification.run_phase(manifest, name, commands[name], verification.REST, started))[0])
    if "acceptance" in names and at_entity(manifest)["command"]:
        phase = verification.acceptance_phase(manifest, started, by=verification.REST)
        out.append(verification.retry_flaky(manifest, phase, started))
    return out


def _note(cut, phases, red):
    """What ran after the cut; "" when nothing did, so a phase nobody configured is no pass."""
    if not red:
        old = [p["name"] for p in phases if p.get("status") == "pre-existing failure"]
        but = f" but for what failed before the run ({', '.join(old)})" if old else ""
        return f"; the phases after {cut} pass{but}" if phases else ""
    names = [p["name"] + (" (cut by time)" if p.get("timed_out") else "") for p in red]
    return f"; also failing after {cut}: {', '.join(names)}"


def rest(manifest):
    """Runs what the last verify left out, none cutting the next, and prints {"ok", "phases", "note"}. Exit 0, or 3 when
    one of them blocks."""
    from verification import failure_lines, print_bounded
    cut, names, timed = _left_out()
    if not names or timed or cut == NEEDED:
        note = f"; the phases after {cut} were not run: they need it" if cut == NEEDED and not timed else ""
        print(json.dumps({"ok": True, "phases": [], "note": note}))
        sys.exit(0)
    phases = _run(manifest, names)
    red = [p for p in phases if p.get("status") in ("regression", "fails")]
    for p in red:
        p["failing_lines"] = failure_lines(p.get("_scan") or [], p["name"])[:LINES] or (p.get("tail") or [])[-LINES:]
    kept = [{k: p[k] for k in KEPT if k in p} for p in phases]
    print_bounded({"ok": not red, "phases": kept, "note": _note(cut, phases, red)}, "verify-rest.json")
    sys.exit(3 if red else 0)

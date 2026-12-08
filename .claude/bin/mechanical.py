"""Mechanical findings re-checked without a model (design 0062, issue 221).

A pending reflex finding on one of the quality limits (line width, function length, file length) is checked against
the file as it is now, with the same measures and allowances `agentic.py quality` uses. The engines close the ones
that hold through the `mechanical` gate command, before they write the run's result.
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from core import ROOT  # noqa: E402

KINDS = ("width", "function", "file")
ITEM_RE = re.compile(r"^(?P<path>[^:]+):(?P<line>\d+):(?P<kind>[a-z]+)$")


def _violations(rel, root):
    """quality.check's violations for one file, against the stored baseline; None when the file cannot be read."""
    import quality
    from verification import quality_state
    baseline = quality_state() or {}
    limits = quality.limits_of(baseline)
    if not (Path(root) / rel).is_file():
        return None, limits
    current = quality.measure(root, [rel], limits)
    if rel not in current["files"]:
        return None, limits
    return quality.check(baseline, current)["violations"], limits


def _holds(rel, line, kind, root):
    """True when the finding no longer holds: its file now meets the limit of its kind."""
    violations, limits = _violations(rel, root)
    if violations is None:
        return False
    if kind == "function":
        return not any(v.startswith(f"FAIL function {rel}::") for v in violations)
    if kind == "file":
        return f"FAIL file {rel} exceeds its lines allowance" not in violations
    if f"FAIL file {rel} exceeds its long_lines allowance" in violations:
        return False
    if not line:
        return True
    rows = (Path(root) / rel).read_text(encoding="utf-8", errors="replace").splitlines()
    return line > len(rows) or len(rows[line - 1]) <= limits["line_chars"]


def check(items, root=ROOT):
    """{"closed": [...], "kept": [...]}: each "<path>:<line>:<kind>" item once, in order. A missing file, a bad item
    or an unknown kind is kept. Never raises."""
    closed, kept, seen = [], [], set()
    for item in items:
        if item in seen:
            continue
        seen.add(item)
        m = ITEM_RE.match(item) if isinstance(item, str) else None
        try:
            done = bool(m) and m["kind"] in KINDS and _holds(m["path"], int(m["line"]), m["kind"], root)
        except (OSError, ValueError, KeyError) as e:
            print(f"[agentic] mechanical: {item}: {type(e).__name__}: {e}", file=sys.stderr)
            done = False
        (closed if done else kept).append(item)
    return {"closed": closed, "kept": kept}

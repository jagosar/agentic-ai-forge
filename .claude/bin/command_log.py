"""The commands of a run: a manifest command is not run twice on the same tree (its result is replayed), and every
run, replay and step is logged with its seconds, so the result can say where the time went (design 0037).
"""
import hashlib
import json
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import compat  # noqa: E402
from core import STATE  # noqa: E402
from reports import clear_report  # noqa: E402

COMMAND_LOG = STATE / "commands.jsonl"
CACHE_DIR = STATE / "cache"
CACHE_MAX_ENTRIES = 40  # results kept; a run's commands times its trees rarely pass it, and the oldest go first
NOT_STORED = (124, 126, 127)  # a timeout or a command that could not start says nothing about the tree
STORED_KEYS = ("code", "tail", "lines", "scan", "report")


def tree_key():
    """The identity of the repository's content: the files a stage snapshot hashes (no state folder, no declared
    report). None when they cannot be listed (not a git repo): then nothing is cached."""
    import stage  # here, not above: stage imports verification, which imports this module
    try:
        files = stage.digest()
    except (subprocess.CalledProcessError, OSError):
        return None
    sha = hashlib.sha256()
    for path in sorted(files):
        sha.update(f"{path}\0{files[path]}\n".encode("utf-8"))
    return sha.hexdigest()


def display(argv):
    """The command as logged and shown."""
    return shlex.join(argv)


def _argv(cmd):
    if isinstance(cmd, (list, tuple)):
        return list(cmd)
    try:
        return compat.split(cmd)
    except ValueError:  # quotes that do not close: run_command answers 126
        return None


def _entry(key, argv, tree):
    name = hashlib.sha256(json.dumps([key, argv, tree]).encode("utf-8")).hexdigest()
    return CACHE_DIR / f"{name}.json"


def _stored(entry):
    try:
        data = json.loads(entry.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) and all(k in data for k in STORED_KEYS) else None


def _store(entry, result):
    try:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        entry.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
        kept = sorted(CACHE_DIR.glob("*.json"), key=lambda p: p.stat().st_mtime)
        for old in kept[:-CACHE_MAX_ENTRIES]:
            old.unlink(missing_ok=True)
    except OSError:
        pass  # a cache that cannot be written costs a rerun, never the command's result


def _append(line):
    try:
        STATE.mkdir(parents=True, exist_ok=True)
        with open(COMMAND_LOG, "a", encoding="utf-8") as fh, compat.locked(fh):
            fh.write(json.dumps(line, ensure_ascii=False) + "\n")
    except OSError:
        pass


def run_logged(manifest, key, cmd, by, timeout=900):
    """Runs a manifest command, or replays its result when it already ran on this tree. `key` is its report key.
    Returns {"code", "tail", "lines", "scan", "report", "seconds", "cached"}."""
    import verification
    argv = _argv(cmd)
    shown = display(argv) if argv is not None else str(cmd)
    tree = tree_key()
    cached = argv is not None and tree is not None and os.environ.get("AGENTIC_NO_CACHE") != "1"
    entry = _entry(key, argv, tree) if cached else None
    hit = _stored(entry) if entry else None
    if hit is not None:
        _append({"command": shown, "tree": tree, "seconds": 0.0, "exit": hit["code"], "cached": True, "by": by})
        return dict(hit, seconds=0.0, cached=True)
    clear_report(manifest, key)
    lines = []
    code, tail = verification.run_command(cmd, timeout=timeout, scan=lines)
    seconds = round(verification.last_seconds, 2)
    scan, report = verification.scan_lines(manifest, key, lines)
    result = {"code": code, "tail": tail, "lines": lines, "scan": scan, "report": report}
    if entry and code not in NOT_STORED and tree_key() == tree:  # the tree it ran on is the tree it started on
        _store(entry, result)
    _append({"command": shown, "tree": tree, "seconds": seconds, "exit": code, "cached": False, "by": by})
    return dict(result, seconds=seconds, cached=False)


def log_raw(argv, owner):
    """A manifest command an agent ran by itself: counted, with the tree it ran on, but not timed."""
    _append({"command": display(argv), "tree": tree_key(), "seconds": None, "exit": None, "cached": False,
             "by": f"raw:{owner}"})


def log_step(step, seconds):
    _append({"step": step, "seconds": round(seconds, 2)})


def reset():
    """A run starts with no log and no cache: a result never outlives the run that produced it."""
    try:
        COMMAND_LOG.unlink(missing_ok=True)
    except OSError:
        pass
    shutil.rmtree(CACHE_DIR, ignore_errors=True)
    from outputs import OUTPUTS_DIR
    shutil.rmtree(STATE.parent.parent / OUTPUTS_DIR, ignore_errors=True)  # the outputs a run's agents saw cut


def log_output(state_dir, owner, event, lines, chars, kept_chars, cut):
    """One Bash output of an agent the outputs hook cut (or, a failure, only counted), in that root's log."""
    line = {"output": owner, "event": event, "lines": lines, "chars": chars, "kept_chars": kept_chars, "cut": cut}
    try:
        Path(state_dir).mkdir(parents=True, exist_ok=True)
        with open(Path(state_dir) / COMMAND_LOG.name, "a", encoding="utf-8") as fh, compat.locked(fh):
            fh.write(json.dumps(line, ensure_ascii=False) + "\n")
    except OSError:
        pass


def _lines():
    try:
        raw = COMMAND_LOG.read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    found = []
    for text in raw:
        try:
            line = json.loads(text)
        except ValueError:
            continue
        if isinstance(line, dict):
            found.append(line)
    return found


def _by_seconds(rows):
    return sorted(rows, key=lambda r: -r["seconds"])


def timings():
    """The run result's "timings": seconds per step and per command, replays, and `repeats`, the executions beyond
    the first that a command had on one tree."""
    steps, commands, trees = {}, {}, {}
    lines = _lines()
    for line in lines:
        seconds = line.get("seconds") if isinstance(line.get("seconds"), (int, float)) else 0.0
        if isinstance(line.get("step"), str):
            row = steps.setdefault(line["step"], {"step": line["step"], "runs": 0, "seconds": 0.0})
            row["runs"] += 1
        elif isinstance(line.get("command"), str):
            row = commands.setdefault(line["command"], {"command": line["command"], "runs": 0, "cached": 0,
                                                         "seconds": 0.0, "repeats": 0})
            row["cached" if line.get("cached") else "runs"] += 1
            if not line.get("cached") and line.get("tree"):
                seen = trees.setdefault((line["command"], line["tree"]), 0)
                row["repeats"] += 1 if seen else 0
                trees[(line["command"], line["tree"])] = seen + 1
        else:
            continue
        row["seconds"] = round(row["seconds"] + seconds, 2)
    total = round(float(sum(s["seconds"] for s in steps.values())), 2)
    result = {"seconds": total, "steps": _by_seconds(steps.values()), "commands": _by_seconds(commands.values())}
    cuts = _outputs(lines)
    return dict(result, outputs=cuts) if cuts else result


def _outputs(lines):
    """Per agent, the Bash outputs the outputs hook cut, the long failures it only counted, and the characters the
    cuts kept out of the agent's context (if Claude Code honoured the replacement)."""
    rows = {}
    for line in lines:
        owner = line.get("output")
        if not isinstance(owner, str):
            continue
        row = rows.setdefault(owner, {"owner": owner, "cut": 0, "not_cut": 0, "chars_saved": 0})
        if line.get("cut"):
            row["cut"] += 1
            row["chars_saved"] += max(int(line.get("chars") or 0) - int(line.get("kept_chars") or 0), 0)
        else:
            row["not_cut"] += 1
    return sorted(rows.values(), key=lambda r: -r["chars_saved"])

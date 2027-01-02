"""Long command outputs stay out of the agents' context (design 0038).

Claude Code runs this hook after every Bash call (PostToolUse and PostToolUseFailure). For an agent of the flow (one
that claimed a zone, or a fallback agent's AGENTIC_WP) an output over OUTPUT_MAX_LINES lines or OUTPUT_MAX_CHARS
characters is replaced by its failing lines and its end, and the whole text is saved under OUTPUTS_DIR, where the agent
can read it. A long failure is only counted: Claude Code does not document replacing it. Every cut is logged for the
run's `timings.outputs`. Like waiting.py it only loads the standard library, compat and hook.py, the heavier modules
only for a long output, and it always exits 0.
"""
import sys

if __name__ == "__main__" and not (sys.flags.isolated or getattr(sys.flags, "safe_path", False)):
    del sys.path[0]  # a json.py planted beside this file would run here, out of the agent's sandbox (design 0129)

import json  # noqa: E402
import os  # noqa: E402
import re  # noqa: E402
import contextlib, errno, hashlib, shutil, subprocess, time  # noqa: E401, E402, F401  - compat's, before its folder
from pathlib import Path  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import compat  # noqa: E402  - the operating-system layer, next to this file

OUTPUT_MAX_LINES = 80  # a longer output is cut: every line an agent sees is read again on each of its later turns
OUTPUT_MAX_CHARS = 8000  # and so is one huge line
FAILING_SHOWN = 40  # the failing lines kept, as agentic.py acceptance shows them
TAIL_SHOWN = 20  # the end, where a runner prints its summary
OUTPUTS_MAX_FILES = 50  # saved outputs kept, all owners together; a run's are emptied when the next run starts
OUTPUTS_DIR = ".claude/state/outputs"
OWNER_RE = re.compile(r"^[A-Za-z0-9_-]+$")  # an owner goes into a file name
STDERR_MARK = "--- stderr ---"
CUT_EVENT, FAILURE_EVENT = "PostToolUse", "PostToolUseFailure"
# Design 0090 (issue 249): the review's inputs are never cut. A reviewer's diff read stays whole.
REVIEW_OWNER = "REVIEW"
REVIEW_DIFF_RE = re.compile(r"^\s*(?:git\s+(?:--no-pager\s+|-C\s+\S+\s+)*(?:diff|show)\b|cat\s+\S+\.diff\s*$)")
SHELL_JOIN_RE = re.compile(r"[;&|`<>\n\r]|\$\(")  # a compound or redirected command is cut: only the read stays whole


def _claims(state_dir):
    path = Path(state_dir) / "claims.json"
    if not path.is_file():
        return {}
    try:
        with open(path, encoding="utf-8") as fh, compat.locked(fh):
            data = json.loads(fh.read() or "{}")
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def owner_of(payload, env, root):
    """The zone the call belongs to: AGENTIC_WP, else the agent's claim; None for anyone else."""
    owner = env.get("AGENTIC_WP") or _claims(Path(root) / ".claude" / "state").get(payload.get("agent_id"))
    return owner if isinstance(owner, str) and OWNER_RE.fullmatch(owner) else None


def text_of(stdout, stderr):
    """stdout, then the stderr after a mark when there is any: a runner such as unittest prints on stderr."""
    text = stdout.rstrip("\n")
    if isinstance(stderr, str) and stderr.strip():
        text += f"\n{STDERR_MARK}\n" + stderr.rstrip("\n")
    return text


def is_long(text):
    return len(text.splitlines()) > OUTPUT_MAX_LINES or len(text) > OUTPUT_MAX_CHARS


def shown_lines(lines):
    """The first failing lines and the last ones, in their order, each line position once, each line shortened."""
    from verification import FAILURE_LINE_RE, MAX_TAIL_LINE
    failing = [i for i, line in enumerate(lines) if FAILURE_LINE_RE.search(line)][:FAILING_SHOWN]
    kept = sorted(set(failing) | set(range(max(len(lines) - TAIL_SHOWN, 0), len(lines))))
    return [lines[i][:MAX_TAIL_LINE] for i in kept]


def _index(name, owner):
    stem = name[len(owner) + 1:-4]
    return int(stem) if name.startswith(owner + "-") and name.endswith(".txt") and stem.isdigit() else 0


def save(root, owner, text):
    """The whole text in the owner's next file, created exclusively (reviewers share one owner), and the oldest files
    beyond OUTPUTS_MAX_FILES removed. Returns the repo-relative path."""
    folder = Path(root) / OUTPUTS_DIR
    folder.mkdir(parents=True, exist_ok=True)
    n = max([_index(p.name, owner) for p in folder.iterdir()] + [0]) + 1
    while True:
        path = folder / f"{owner}-{n}.txt"
        try:
            with open(path, "x", encoding="utf-8", newline="") as fh:
                fh.write(text)
            break
        except FileExistsError:
            n += 1
    files = sorted(folder.glob("*.txt"), key=lambda p: (p.stat().st_mtime, _index(p.name, owner)))
    for old in files[:-OUTPUTS_MAX_FILES]:
        if old != path:
            old.unlink(missing_ok=True)
    return f"{OUTPUTS_DIR}/{path.name}"


def _log(root, owner, event, text, kept_chars, cut):
    import command_log
    command_log.log_output(Path(root) / ".claude" / "state", owner, event, len(text.splitlines()), len(text),
                           kept_chars, cut)


def _failure_text(payload):
    for key in ("error", "tool_response"):
        if isinstance(payload.get(key), str):
            return payload[key]
    return None


def _cut(payload, root, owner, response):
    text = text_of(response["stdout"], response.get("stderr"))
    if not is_long(text):
        return None
    lines = text.splitlines()
    path = save(root, owner, text)
    header = (f"[agentic] output cut: {len(lines)} lines, {len(text)} characters. The whole output is in {path}; "
              "read or grep it if you need more.")
    shown = "\n".join([header] + shown_lines(lines))
    _log(root, owner, CUT_EVENT, text, len(shown), True)
    return {"hookSpecificOutput": {"hookEventName": CUT_EVENT, "updatedToolOutput": {
        "stdout": shown, "stderr": "", "interrupted": bool(response.get("interrupted", False)),
        "isImage": bool(response.get("isImage", False))}}}


def trim(payload, env, root):
    """The hook's answer for one call: the replaced output, or None (nothing printed)."""
    if not isinstance(payload, dict) or payload.get("tool_name") != "Bash":
        return None
    tool_input = payload.get("tool_input")
    command = tool_input.get("command", "") if isinstance(tool_input, dict) else ""
    if "agentic.py" in str(command):
        return None
    owner = owner_of(payload, env, root)
    whole_diff = REVIEW_DIFF_RE.search(str(command)) and not SHELL_JOIN_RE.search(str(command))
    if not owner or (owner == REVIEW_OWNER and whole_diff):
        return None
    event = payload.get("hook_event_name")
    if event == FAILURE_EVENT:
        text = _failure_text(payload)
        if text is not None and is_long(text):
            _log(root, owner, FAILURE_EVENT, text, len(text), False)
        return None
    response = payload.get("tool_response")
    if event != CUT_EVENT or not isinstance(response, dict) or not isinstance(response.get("stdout"), str):
        return None
    return _cut(payload, root, owner, response)


def main():
    try:
        raw = sys.stdin.buffer.read()
        project = Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path(__file__).resolve().parents[2])
        from hook import choose_root
        root = choose_root(raw, project, os.environ)
        answer = trim(json.loads(raw.decode("utf-8")), os.environ, root)
        if answer is not None:
            print(json.dumps(answer, ensure_ascii=False))
    except Exception as e:  # noqa: BLE001 - an observer never stops a tool: report and let the output through
        print(f"[agentic outputs] {type(e).__name__}: {e}", file=sys.stderr)
    sys.exit(0)


if __name__ == "__main__":
    main()

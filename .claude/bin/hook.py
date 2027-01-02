"""The flow's PreToolUse hook launcher: runs `agentic.py hook` from the repository's .claude/bin.

settings.json names this file, so it stays where projects expect it. It is never owned by a work package: an agent that
could edit it could replace the guard that judges it. Standard library only, no type annotations (Python 3.9), and
it never imports agentic.py at module level, so a broken agentic.py cannot break the launcher itself.

In a git worktree Claude Code keeps CLAUDE_PROJECT_DIR at the checkout the session started in, while the hook's JSON
gives the worktree as "cwd" (design 0034). The session's main thread is then judged by the worktree's own guard, and
the root it chose is remembered per session, so the session's agents are judged there too, whatever their own cwd.

Before the guard runs for an agent of the flow, it looks whether the flow is still what the run sealed (design 0129):
a script of an agent's own zone can rewrite the guard, and a rewritten guard must not judge.
"""
import sys

# Python puts the folder of a script first: a json.py planted beside this file would run before any check.
if __name__ == "__main__" and not (sys.flags.isolated or getattr(sys.flags, "safe_path", False)):
    del sys.path[0]

import hashlib  # noqa: E402
import io  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
import runpy  # noqa: E402
import time  # noqa: E402
from pathlib import Path  # noqa: E402

GITDIR_PREFIX = "gitdir:"  # the first line of a linked worktree's .git file
WORKTREES_DIR = "worktrees"  # a linked worktree's git dir is <common>/worktrees/<name>
FLOW_ENTRY = Path(".claude") / "bin" / "agentic.py"
SESSION_ROOTS = Path(".claude") / "state" / "worktree-roots.json"  # under the project (CLAUDE_PROJECT_DIR)
BLOCK = 2  # the exit code that refuses a call
SESSION_ROOTS_MAX = 20  # sessions remembered; the oldest are dropped
SEAL = Path(".claude") / "state" / "seal.json"  # what the flow was when the run began
SEAL_ITSELF = "seal.json"  # the name given when the seal says nothing
SETTINGS = "settings"  # what of the settings is sealed, as one name
SETTINGS_FILES = ("settings.json", "settings.local.json")
SEALED_SETTINGS = ("hooks", "disableAllHooks")  # no others: Claude Code writes permissions there while a run goes on
IMPORTABLE = (".py", ".pyc", ".so", ".pyd")
SEALED_TEXTS = (("agents", ".md"), ("commands", ".md"), ("workflows", ".js"), ("workflows", ".json"))
UNREADABLE = "unreadable"
GATEKEEPER = "gatekeeper"
REPORT = "StructuredOutput"  # an agent's report is a tool call too
NAMES_SHOWN = 5


def _gitdir_of(git_file):
    """The git dir a .git file points to, or None when it is not a "gitdir:" file."""
    first = git_file.read_text(encoding="utf-8", errors="replace").splitlines()[:1]
    if not first or not first[0].startswith(GITDIR_PREFIX):
        return None
    target = Path(first[0][len(GITDIR_PREFIX):].strip())
    return (target if target.is_absolute() else git_file.parent / target).resolve()


def _common_dir(checkout):
    """The repository's common git dir for a checkout (its .git folder, or what its .git file points to), or None."""
    git = Path(checkout) / ".git"
    if git.is_dir():
        return git.resolve()
    gitdir = _gitdir_of(git) if git.is_file() else None
    return gitdir.parent.parent if gitdir is not None and gitdir.parent.name == WORKTREES_DIR else None


def linked_worktree(start, project):
    """The root of the linked worktree holding `start`, when it belongs to the same repository as `project` and has
    the flow installed; None otherwise. Reads .git files only (no git process) and never raises."""
    try:
        here = Path(start).resolve()
        for d in [here, *here.parents]:
            git = d / ".git"
            if git.is_dir():
                return None
            if not git.is_file():
                continue
            gitdir = _gitdir_of(git)
            if gitdir is None or gitdir.parent.name != WORKTREES_DIR:
                return None
            common = _common_dir(project)
            same = common is not None and gitdir.parent.parent == common
            return d if same and (d / FLOW_ENTRY).is_file() else None
        return None
    except (OSError, ValueError):
        return None


def _text(payload, key):
    value = payload.get(key)
    return value if isinstance(value, str) and value else None


def remembered(project, session_id):
    """The root the session's main thread chose, or None."""
    try:
        data = json.loads((Path(project) / SESSION_ROOTS).read_text(encoding="utf-8"))
        entry = data.get(session_id) if isinstance(data, dict) else None
        root = entry.get("root") if isinstance(entry, dict) else None
        return Path(root) if isinstance(root, str) and root else None
    except (OSError, ValueError):
        return None


def remember(project, session_id, root):
    """Records (or, with root None, forgets) the session's root; written only when it changes. Errors are ignored:
    the session's agents then fall back to the project, today's behaviour."""
    path = Path(project) / SESSION_ROOTS
    try:
        data = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
        data = data if isinstance(data, dict) else {}
        old = data.get(session_id)
        if root is None and old is None:
            return
        if root is not None and isinstance(old, dict) and old.get("root") == str(root):
            return
        if root is None:
            data.pop(session_id, None)
        else:
            data[session_id] = {"root": str(root), "ts": time.time()}
        newest = sorted(data.items(), key=lambda kv: kv[1].get("ts", 0) if isinstance(kv[1], dict) else 0)
        data = dict(newest[-SESSION_ROOTS_MAX:])
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
        tmp.write_text(json.dumps(data), encoding="utf-8")
        os.replace(str(tmp), str(path))
    except (OSError, ValueError):
        return


def choose_root(raw, project, env):
    """The root whose guard judges this call. A fallback agent (AGENTIC_WP) keeps the root its launcher set; an
    agent of the session is judged where the session's main thread chose; the main thread follows its cwd into a
    linked worktree of the same repository, and the choice is remembered for its session."""
    project = Path(project)
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return project
    if not isinstance(payload, dict) or env.get("AGENTIC_WP"):
        return project
    session, cwd = _text(payload, "session_id"), _text(payload, "cwd")
    if _text(payload, "agent_id"):
        root = remembered(project, session) if session else None
        return root if root is not None and linked_worktree(root, project) == root.resolve() else project
    root = linked_worktree(cwd, project) if cwd else None
    if session:
        remember(project, session, root)
    return root if root is not None else project


def restricted(raw, env):
    """Whether the call is an agent's: AGENTIC_WP is set, or the payload is JSON with an agent_id."""
    if env.get("AGENTIC_WP"):
        return True
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return False
    return isinstance(payload, dict) and bool(payload.get("agent_id"))


# ---------- the seal (design 0129) ----------

def text_hash(data):
    """The sha256 of those bytes, whatever their line endings: git may write a file back with others."""
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()


def _hash(path):
    try:
        return text_hash(path.read_bytes())
    except OSError:
        return UNREADABLE


def _entries(folder):
    try:
        return sorted(folder.iterdir())
    except OSError:
        return []


def _settings_hash(root):
    """What the two settings files say of hooks; the bytes of one that is not a JSON object."""
    said = []
    for name in SETTINGS_FILES:
        path = root / ".claude" / name
        try:
            data = json.loads(path.read_bytes()) if path.is_file() else {}  # or a device of the sandbox
            said.append({key: data[key] for key in SEALED_SETTINGS if data.get(key)})
        except (OSError, ValueError, AttributeError):
            said.append(_hash(path))
    return hashlib.sha256(json.dumps(said, sort_keys=True).encode("utf-8")).hexdigest()


def flow_files(root):
    """{name: sha256} of what the flow is made of in `root`: each entry of .claude/bin that Python can import, but the
    flow's tests, the texts of SEALED_TEXTS, and what the settings say of hooks. A folder, which would hide the module
    of its name, has an empty value. Never raises: a file that cannot be read is UNREADABLE."""
    base, files = Path(root) / ".claude", {SETTINGS: _settings_hash(Path(root))}
    for path in _entries(base / "bin"):
        name = f".claude/bin/{path.name}"
        if path.is_dir():
            if path.name.isidentifier() and path.name != "__pycache__":  # the cache of a tool is no module
                files[f"{name}/"] = ""
        elif path.suffix in IMPORTABLE and not (path.suffix == ".py" and path.name.startswith(("test_", "testutil."))):
            files[name] = _hash(path)
    for folder, suffix in SEALED_TEXTS:
        files.update({f".claude/{folder}/{p.name}": _hash(p) for p in _entries(base / folder) if p.suffix == suffix})
    return files


def read_seal(root):
    """The seal of `root`: None without one, and {} when it cannot be read or is no seal."""
    try:
        seal = json.loads((Path(root) / SEAL).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError):
        return {}
    return seal if isinstance(seal, dict) else {}


def flow_changes(root):
    """The names that the seal of `root` holds and are no longer so, sorted: changed, gone or new. [] without a seal;
    [SEAL_ITSELF] when it cannot be read or its `files` is null."""
    seal = read_seal(root)
    if seal is None:
        return []
    was = seal.get("files")
    if not isinstance(was, dict):
        return [SEAL_ITSELF]
    now = flow_files(root)
    return sorted(name for name in was.keys() | now.keys() if was.get(name) != now.get(name))


def sealed_agents(root):
    """The agent types that a change stops: those of the seal; when it does not say, those of .claude/agents/."""
    agents = (read_seal(root) or {}).get("agents")
    if isinstance(agents, list):
        return agents
    return sorted({p.stem for p in _entries(Path(root) / ".claude" / "agents") if p.suffix == ".md"} - {GATEKEEPER})


def write_seal(root, seal):
    """Writes the seal in one replacement of the file: the hook of another agent may be reading it."""
    path = Path(root) / SEAL
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(seal), encoding="utf-8")
    os.replace(str(tmp), str(path))


def note_broken(root, names):
    """Adds to the seal's `broken` the names that still differ: a person may have accepted them, or the run ended, since
    they were found. A seal that cannot be read is written again with those names, `files` null and the agents of the
    folder, so that it stays broken. Never raises."""
    try:
        seal, names = read_seal(root), sorted(set(names) & set(flow_changes(root)))
        if seal is None or not names:
            return
        was = seal.get("broken") if isinstance(seal.get("broken"), list) else []
        broken = sorted({*map(str, was), *names})
        if seal and broken == was:
            return
        files = seal.get("files") if isinstance(seal.get("files"), dict) else None
        write_seal(root, {"files": files, "agents": sealed_agents(root), "broken": broken})
    except OSError:
        return


def shown(names):
    """The first names, and how many more there are."""
    more = len(names) - NAMES_SHOWN
    return ", ".join(names[:NAMES_SHOWN]) + (f" and {more} more" if more > 0 else "")


def stop_if_changed(raw, root, env):
    """Ends the call of an agent of the flow when the flow is no longer what the run sealed: 2, or 0 for its report,
    which the close of its stage refuses; an agent that could not report would try again and again."""
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        payload = None
    payload = payload if isinstance(payload, dict) else {}
    if read_seal(root) is None or not (env.get("AGENTIC_WP") or payload.get("agent_type") in sealed_agents(root)):
        return
    names = flow_changes(root)
    if not names:
        return
    note_broken(root, names)
    if payload.get("tool_name") == REPORT:
        sys.exit(0)
    print("[agentic hook.py] the flow changed since this run began, so its guard cannot be trusted: "
          f"{shown(names)}. Do nothing more: answer with the blocked status your schema allows.", file=sys.stderr)
    sys.exit(BLOCK)


def run_guard(script):
    """Runs the guard for an agent's call, which only an answer of the guard lets through: an error, an exit it does
    not have or no exit at all blocks (design 0127)."""
    code = None
    try:
        runpy.run_path(str(script), run_name="__main__")
        ended = "without a decision"
    except SystemExit as e:
        code = 0 if e.code is None else e.code
        ended = f"with {code}"
    except BaseException as e:  # noqa: BLE001 - whatever stopped the guard, it did not decide
        print(f"[agentic hook.py] the guard could not run, blocked for safety: {type(e).__name__}: {e}",
              file=sys.stderr)
        sys.exit(BLOCK)
    if code not in (0, BLOCK):
        print(f"[agentic hook.py] the guard ended {ended}, blocked for safety", file=sys.stderr)
        code = BLOCK
    sys.exit(code)


def main():
    try:
        raw = sys.stdin.buffer.read()
        project = Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path(__file__).resolve().parents[2])
        root = choose_root(raw, project, os.environ)
        script = root / FLOW_ENTRY
    except Exception as e:  # noqa: BLE001 - no guard can be chosen: fail closed
        print(f"[agentic hook.py] cannot choose the guard, blocked for safety: {type(e).__name__}: {e}", file=sys.stderr)
        sys.exit(2)
    if root != project:
        os.environ["CLAUDE_PROJECT_DIR"] = str(root)
    sys.stdin = io.TextIOWrapper(io.BytesIO(raw), encoding="utf-8")
    sys.argv = [str(script), "hook"]
    if restricted(raw, os.environ):
        try:
            stop_if_changed(raw, root, os.environ)
        except Exception as e:  # noqa: BLE001 - what the flow is cannot be told: fail closed
            print(f"[agentic hook.py] cannot tell whether the flow changed, blocked for safety: "
                  f"{type(e).__name__}: {e}", file=sys.stderr)
            sys.exit(BLOCK)
        run_guard(script)
    runpy.run_path(str(script), run_name="__main__")


if __name__ == "__main__":
    main()

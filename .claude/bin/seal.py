"""The seal of the flow (design 0129): what the flow is when a run starts, so that a change made while it goes on is
seen at once. The launcher hook.py holds the reading, since it checks before any module of the flow is loaded; here it
is taken, lifted and accepted. It finds accidents and clumsy attempts: who rewrites the guard can rewrite the seal.
"""
import json
import subprocess
import sys

from core import READ_ONLY_AGENTS, ROOT, die
try:  # an older hook.py may be beside a newer flow: then there is no seal
    from hook import SEAL, SEAL_ITSELF, SETTINGS, flow_changes, flow_files, note_broken, read_seal, shown
except ImportError:
    flow_changes = None

TITLE = "THE FLOW CHANGED since this run began"
OLD_LAUNCHER = "there is no seal: .claude/bin/hook.py is older than the rest of the flow, install it again"
ACCEPT = "if the change is yours: python3 .claude/bin/agentic.py seal --accept"
USAGE = "Usage: seal [--accept]"
REFUSED = 3


def take():
    """Seals the flow as it is, for the run that starts. Ends with 3 when an earlier seal was found broken and still is,
    or cannot be read: a relaunch does not seal what an agent left."""
    if flow_changes is None:
        return
    names = flow_changes(ROOT)
    if names and (names == [SEAL_ITSELF] or read_seal(ROOT).get("broken")):
        note_broken(ROOT, names)
        print("\n".join(told(names)), file=sys.stderr)
        sys.exit(REFUSED)
    _write()


def _write():
    from guardrail import claim_required_types  # here, not above: guardrail loads stage, which asks this module
    seal = {"files": flow_files(ROOT), "agents": sorted(claim_required_types() | READ_ONLY_AGENTS), "broken": []}
    try:
        (ROOT / SEAL).parent.mkdir(parents=True, exist_ok=True)
        (ROOT / SEAL).write_text(json.dumps(seal), encoding="utf-8")
    except OSError as e:
        die(f"the seal of the flow cannot be written: {e}")


def changes():
    """flow_changes(ROOT), noted in the seal as `broken`."""
    names = flow_changes(ROOT) if flow_changes else []
    if names:
        note_broken(ROOT, names)
    return names


def lift(root=ROOT, checked=True):
    """The run ended: the seal goes, unless changes() finds something or it was broken already. `checked` False, for
    install, which has just written the flow of `root`: it goes whatever it says. Never raises."""
    if flow_changes is None or checked and (changes() or (read_seal(root) or {}).get("broken")):
        return
    try:
        (root / SEAL).unlink(missing_ok=True)
    except OSError:
        pass


def told(names):
    """The title, one name on each line, and how to go on."""
    return [f"{TITLE}:", *(f"  {name}" for name in names), *(f"  {line}" for line in how_to_go_on(names))]


def how_to_go_on(names):
    """One line for each kind of name there is, and last how a person accepts the change."""
    held = (read_seal(ROOT) or {}).get("files") or {}
    files = [n for n in names if n not in (SEAL_ITSELF, SETTINGS)]
    tracked = [n for n in files if _tracked(n)]
    planted = [n for n in files if n not in tracked and n not in held]
    others = [n for n in files if n not in tracked and n in held]
    lines = []
    if tracked:
        paths = " ".join(tracked)
        lines.append(f"to see the change: git diff -- {paths}; to put it back: git checkout -- {paths}")
    if planted:
        lines.append(f"delete it: {' '.join(planted)}")
    if SEAL_ITSELF in names:
        lines.append("the seal cannot be read, so nothing says what changed: look at git status")
    if SETTINGS in names:
        lines.append("look at hooks and disableAllHooks in .claude/settings.json and .claude/settings.local.json")
    if others:
        lines.append(f"install the flow again: git does not track {shown(others)}")
    return [*lines, ACCEPT]


def _tracked(name):
    r = subprocess.run(["git", "--literal-pathspecs", "ls-files", "-z", "--", name], cwd=ROOT, capture_output=True)
    return bool(r.stdout)


def cmd_seal(args):
    """seal: whether there is one and what differs now. seal --accept: the change is the person's, and it is sealed."""
    if args not in ([], ["--accept"]):
        die(USAGE)
    if flow_changes is None:
        die(OLD_LAUNCHER)
    seal = read_seal(ROOT)
    if seal is None:
        print("There is no seal: no run is going on, or it ended well.")
        return 1 if args else 0
    if args:
        _write()
        print("The flow is sealed as it is now.")
        return 0
    names = changes()
    if names:
        print("\n".join(told(names)))
        return REFUSED
    broken = seal.get("broken") or []
    print("The flow is what it was when the run began."
          + (f" it was changed and is whole again: {shown(broken)}" if broken else ""))
    return 0

"""The seal of the flow (design 0129): what the flow is when a run starts, so that a change made while it goes on is
seen at once. The launcher hook.py holds the reading, since it checks before any module of the flow is loaded; here it
is taken, lifted and accepted. It finds accidents and clumsy attempts: who rewrites the guard can rewrite the seal.
"""
import subprocess
import sys

from core import LEDGER_JSON, OPEN_STAGE, READ_ONLY_AGENTS, ROOT, STATE, UNCHECKED_STAGES, die, locked_json
try:  # an older hook.py may be beside a newer flow: then there is no seal
    from hook import (
        SEAL, SEAL_ITSELF, SETTINGS, flow_changes, flow_files, note_broken, read_seal, shown, text_hash, write_seal
    )
except ImportError:
    flow_changes = None

TITLE = "THE FLOW CHANGED since this run began"
OLD_LAUNCHER = "there is no seal: .claude/bin/hook.py is older than the rest of the flow, install it again"
ACCEPT = "if the change is yours: python3 .claude/bin/agentic.py seal --accept"
USAGE = "Usage: seal [--accept]"
REFUSED = 3


def take():
    """Seals the flow as it is, for the run that starts. Ends with 3 when it is not what an earlier seal says, found
    before or not: a run that was stopped leaves its seal, and a relaunch does not seal what an agent left."""
    _forget_the_run_before()
    if flow_changes is None:
        print(OLD_LAUNCHER, file=sys.stderr)
        return
    names = changes()
    if names:
        print("\n".join(told(names)), file=sys.stderr)
        sys.exit(REFUSED)
    _write()


def _forget_the_run_before():
    """The stages an earlier run left unchecked or open, of this plan or of one set aside in the ledger, are not this
    run's: its end would tell the first, and wait for the others."""
    def closed(ledger):
        if ledger.get("_previous"):
            ledger = {**ledger, "_previous": closed(ledger["_previous"])}
        stages = ledger.get("_stages") or {}
        left = {k: "stopped" for k, v in stages.items() if OPEN_STAGE in str(v)}
        return dict(ledger, _stages={**stages, **left})
    (STATE / UNCHECKED_STAGES).unlink(missing_ok=True)
    if LEDGER_JSON.exists():
        locked_json(LEDGER_JSON, closed)


def _write():
    from guardrail import claim_required_types  # here, not above: guardrail loads stage, which asks this module
    seal = {"files": flow_files(ROOT), "agents": sorted(claim_required_types() | READ_ONLY_AGENTS), "broken": []}
    try:
        (ROOT / SEAL).parent.mkdir(parents=True, exist_ok=True)
        write_seal(ROOT, seal)
    except OSError as e:
        die(f"the seal of the flow cannot be written: {e}")


def changes():
    """flow_changes(ROOT), noted in the seal as `broken`."""
    names = flow_changes(ROOT) if flow_changes else []
    if names:
        note_broken(ROOT, names)
    return names


def found():
    """The names that changed since the run began, those put back included: what ran meanwhile ran with them."""
    now = changes()
    return now or ((read_seal(ROOT) or {}).get("broken") or [] if flow_changes else [])


def lift(ended=True):
    """The names that changed, and the seal goes when there are none and the run it is of has `ended`."""
    names = found()
    if ended and not names:
        _remove(ROOT)
    return names


def _remove(root):
    if flow_changes is not None:
        try:
            (root / SEAL).unlink(missing_ok=True)
        except OSError:
            pass


def cover():
    """Seals the flow for a command that runs one stage by hand, when no run has: whether it did."""
    if flow_changes is None or read_seal(ROOT) is not None:
        return False
    _write()
    return True


def differing(root):
    """What is not as the seal of `root` says, noted nowhere."""
    return flow_changes(root) if flow_changes else []


def installed(root, left):
    """install has written the flow of `root`: its seal goes, unless one of the names in `left`, which had changed and
    install did not replace, still differs. Without this, the advice to install again would bury the change."""
    left = sorted(set(left) & set(differing(root)))
    if not left:
        return _remove(root)
    seal, now = read_seal(root), flow_files(root)
    if isinstance(seal.get("files"), dict):  # what install has written is the flow now; only what is left differs
        was = {name: seal["files"][name] for name in left if name in seal["files"]}
        try:
            files = {**{name: h for name, h in now.items() if name not in left}, **was}
            write_seal(root, {**seal, "files": files, "broken": left})
        except OSError:
            pass  # the earlier one stays, which says more
    print(f"{TITLE}, and install did not replace: {shown(left)}. Look at them; install --force replaces a file of the "
          "flow, and one that is not of the flow is deleted by hand. Then, in that project: agentic.py seal --accept")


def told(names):
    """The title, one name on each line, and how to go on."""
    return [f"{TITLE}:", *(f"  {name}" for name in names), *(f"  {line}" for line in how_to_go_on(names))]


def how_to_go_on(names):
    """One line for each kind of name there is, and last how a person accepts the change."""
    if not flow_changes(ROOT):
        return ["it is whole again, but what ran meanwhile cannot be trusted: relaunch the run", ACCEPT]
    held = (read_seal(ROOT) or {}).get("files") or {}
    files = [n for n in names if n not in (SEAL_ITSELF, SETTINGS)]
    index, now = {n: _in_index(n) for n in files}, flow_files(ROOT)
    planted = [n for n in files if n not in held]
    tracked = [n for n in files if n in held and index[n] == held[n]]
    kept = [n for n in files if n in held and index[n] not in (None, held[n]) and index[n] == now.get(n)]
    edited = [n for n in files if n in held and index[n] not in (None, held[n]) and n not in kept]
    others = [n for n in files if n in held and index[n] is None]
    lines = []
    if tracked:
        paths = " ".join(tracked)
        lines.append(f"to see the change: git diff -- {paths}; to put it back: git checkout -- {paths}")
    if kept:  # git diff alone would show nothing
        lines.append("it is staged or committed since the run began: see git diff HEAD -- {0} and git log -p -3 -- {0}"
                     .format(" ".join(kept)))
    if edited:  # a checkout would lose the person's own edit, and would not match the seal
        lines.append("it had changes of yours that are not committed when the run began, so undo by hand only what is "
                     f"not yours: git diff -- {' '.join(edited)}")
    if planted:
        lines.append(f"delete it, unless it is yours: {' '.join(planted)}")
    if SEAL_ITSELF in names:
        lines.append("the seal cannot be read, so nothing says what changed: look at git status")
    if SETTINGS in names:
        lines.append("look at hooks and disableAllHooks in .claude/settings.json and .claude/settings.local.json")
    if others:
        lines.append(f"install the flow again, with --force: git does not track {shown(others)}")
    return [*lines, ACCEPT]


def _in_index(name):
    """The sha256 of what git's index has for that file, or None when it has none."""
    r = subprocess.run(["git", "cat-file", "blob", f":./{name}"], cwd=ROOT, capture_output=True)
    return text_hash(r.stdout) if r.returncode == 0 else None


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

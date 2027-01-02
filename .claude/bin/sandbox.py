"""Claude Code's sandbox, turned on and off on this machine (design 0129): inside it the system refuses what an agent's
command writes in the flow. Everything goes to .claude/settings.local.json, which is the machine's; what was there
before is kept in the state, to put it back.
"""
import json
import os
import shutil
import subprocess
import sys

from core import ROOT, STATE, die

USAGE = "Usage: sandbox on|off|status"
LOCAL = ".claude/settings.local.json"
NOT_WRITTEN = f"{LOCAL} cannot be written: run it in a terminal"
# No way round: a command that the sandbox stops would else be tried again outside it. And no command is approved for
# being in the sandbox, as Claude Code does by default: the permissions of the agents stay what they are.
VALUES = {"enabled": True, "failIfUnavailable": True, "allowUnsandboxedCommands": False,
          "autoAllowBashIfSandboxed": False}
ENTRY = "python3 .claude/bin/agentic.py"
# They start `claude -p`, and one sandbox cannot be made inside another; `stop` looks for those processes by their pid.
OUTSIDE = ("run-pipeline", "run-wave", "run-review", "run-qa", "run-acceptance", "run-docs", "stop")
# sync-permissions writes the settings, which the sandbox always protects.
EXCLUDED = [*(f"{ENTRY} {c}{rest}" for c in OUTSIDE for rest in ("", " *")), f"{ENTRY} sync-permissions"]
PROTECTED = (".claude/bin", ".claude/agents", ".claude/commands", ".claude/workflows", ".claude/rules-library",
             ".claude/skills", ".claude/quality-baseline.json")
PACKAGES = "sudo apt-get install bubblewrap socat"
TRIAL = ("bwrap", "--unshare-net", "--unshare-pid", "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc", "true")
TRIAL_TIMEOUT_S = 20
TURNED_ON = """sandbox: on, in .claude/settings.local.json. Close and start Claude Code again for it to work.
What changes:
  - the commands that Claude runs cannot write in the flow's folders, nor outside the project
  - install, update and quality --update go in a terminal of your own
  - tests that reach another host need it in sandbox.network.allowedDomains; docker needs sandbox.excludedCommands
The tests that the flow runs by itself are outside it: the hook's at the end of a package, and all of run-pipeline's.
To undo it: python3 .claude/bin/agentic.py sandbox off"""


def missing():
    """Why the sandbox cannot run here, or None."""
    if sys.platform == "darwin":
        return None  # its sandbox comes with the system
    if sys.platform == "win32":
        return "Claude Code has no sandbox on native Windows: use WSL2"
    lacking = [name for name in ("bwrap", "socat") if not shutil.which(name)]
    if lacking:
        return f"{' and '.join(lacking)} not found: {PACKAGES}"
    try:
        r = subprocess.run(TRIAL, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=TRIAL_TIMEOUT_S)
    except (OSError, subprocess.SubprocessError) as e:
        return f"bwrap does not run: {e}"
    return None if r.returncode == 0 else f"bwrap ended with {r.returncode}: {r.stderr.strip()[:200]} ({PACKAGES})"


def cmd_sandbox(args):
    """sandbox on|off|status."""
    command = {"on": _on, "off": _off, "status": _status}.get(args[0]) if len(args) == 1 else None
    if command is None:
        die(USAGE)
    return command()


def _on():
    _require_writable()
    reason = missing()
    if reason:
        die(f"sandbox: {reason}. Nothing was written.")
    data = _settings()
    box = data.setdefault("sandbox", {})
    record = _record() or _earlier_on(box)
    kept = record or {"before": {}, "added": {}}
    ours = {k for k, v in VALUES.items() if record and box.get(k) is v}  # set by an earlier `on`
    before = {k: kept["before"][k] for k in ours if k in kept["before"]}
    before.update({k: box[k] for k in VALUES if k in box and k not in ours})
    added = {}
    for name, entries, wanted in _lists(box):
        new = [e for e in wanted if e not in entries]
        entries.extend(new)
        added[name] = [*kept["added"].get(name, []), *(e for e in new if e not in kept["added"].get(name, []))]
    box.update(VALUES)
    _write(data, {"before": before, "added": added})
    print(TURNED_ON)
    return 0


def _earlier_on(box):
    """The record of an `on` whose file was lost, as far as it can be told: what the flow writes is the flow's."""
    if EXCLUDED[-1] not in box.get("excludedCommands", []) or any(box.get(k) is not v for k, v in VALUES.items()):
        return None
    return {"before": {}, "added": {name: [e for e in wanted if e in entries] for name, entries, wanted in _lists(box)}}


def _off():
    _require_writable()
    data, record = _settings(), _record()
    box = data.get("sandbox")
    if box is None:
        print(f"There is no sandbox in {LOCAL}: nothing to take away.")
        _forget()
        return 0
    before = record["before"] if record else {}
    for key in [k for k, v in VALUES.items() if box.get(k) is v]:  # one that the person changed since is theirs
        if key in before:
            box[key] = before[key]
        else:
            del box[key]
    for name, entries, wanted in _lists(box):
        gone = record["added"].get(name, []) if record else wanted
        entries[:] = [e for e in entries if e not in gone]
    _drop_empty(data)
    _write(data, None)
    print("sandbox: off. Close and start Claude Code again.")
    if not record:
        print("Without .claude/state/sandbox.json it could not know which values were yours: look at them.")
    return 0


def _status():
    on = (_settings().get("sandbox") or {}).get("enabled") is True
    print(f"sandbox: {'on' if on else 'off'}")
    reason = missing() if _writable() or not on else None  # inside the sandbox another one cannot be tried
    if reason:
        print(f"it cannot run here: {reason}")
    return 0


# ---------- the files ----------

def _writable():
    local = ROOT / LOCAL
    if local.exists() and not local.is_file():  # inside the sandbox a missing one is a device
        return False
    return os.access(local if local.exists() else local.parent, os.W_OK)


def _require_writable():
    if not _writable():
        die(NOT_WRITTEN)


def _settings():
    """The machine's settings; one that is not what Claude Code reads is left as it is."""
    local = ROOT / LOCAL
    try:
        data = json.loads(local.read_text(encoding="utf-8")) if local.is_file() else {}
        box = data.get("sandbox", {})
        well_made = isinstance(box.get("excludedCommands", []), list) and \
            isinstance(box.get("filesystem", {}).get("denyWrite", []), list)
    except (OSError, ValueError, AttributeError):
        well_made = False
    if not well_made:
        die(f"{LOCAL} is not the JSON that Claude Code reads: it was left as it is. Look at its `sandbox`.")
    return data


def _lists(box):
    """(name, the list in the settings, what the flow wants there) of the two lists; those that are missing are made."""
    here = [path for path in PROTECTED if (ROOT / path).exists()]
    return [("excludedCommands", box.setdefault("excludedCommands", []), EXCLUDED),
            ("denyWrite", box.setdefault("filesystem", {}).setdefault("denyWrite", []), here)]


def _drop_empty(data):
    box = data["sandbox"]
    if not box["filesystem"]["denyWrite"]:
        del box["filesystem"]["denyWrite"]
    for key in ("filesystem", "excludedCommands"):
        if not box[key]:
            del box[key]
    if not box:
        del data["sandbox"]


def _record():
    """What an earlier `on` changed: {"before", "added"}, or None."""
    try:
        record = json.loads((STATE / "sandbox.json").read_text(encoding="utf-8"))
        return record if all(isinstance(record[k], dict) for k in ("before", "added")) else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _forget():
    (STATE / "sandbox.json").unlink(missing_ok=True)


def _write(data, record):
    """Writes the settings, and the record before them, so that none of the person's values is lost; when the settings
    cannot be written the record is what it was."""
    path, local = STATE / "sandbox.json", (ROOT / LOCAL).resolve()
    tmp = STATE / f"{local.name}.tmp"  # whole or not at all, and where git ignores it: git does not keep this file
    was = path.read_bytes() if path.exists() else None
    try:
        STATE.mkdir(parents=True, exist_ok=True)
        if record:
            path.write_text(json.dumps(record, indent=2), encoding="utf-8")
        tmp.touch(mode=0o600)  # it may hold a token
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        if local.exists():
            shutil.copymode(local, tmp)
        os.replace(str(tmp), str(local))
    except OSError:
        tmp.unlink(missing_ok=True)
        if was is None:
            _forget()
        else:
            path.write_bytes(was)
        die(NOT_WRITTEN)
    if not record:
        _forget()

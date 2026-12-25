"""The build of the output acceptance reads (design 0114, issue 333). Once the wave of the package that builds it has
closed, `agentic.py acceptance` builds a stale output itself, one package at a time. What the build writes in its
builder's files is recorded, and the close of a stage takes it for the build's while nobody changed it. Imported inside
functions: the hook loads stage and command_log.
"""
import contextlib
import hashlib
import time

import compat
from core import ROOT, STATE, at_entity, locked_json, owns, qa_entity, wps
from path_forms import files_under

RECORD = STATE / "build.json"
LOCK = STATE / "build.lock"
PLACEHOLDERS = (".gitkeep", ".keep", ".gitignore")  # they keep a folder in git: no output
PROBE_S = 0.5  # two callers that only look whether a build runs hold the lock for an instant each
NO_OUTPUT = "the build passed and left no output in"


def _declared(manifest):
    """acceptance.build when its outputs and sources are lists, else None."""
    build = at_entity(manifest).get("build")
    good = isinstance(build, dict) and all(isinstance(build.get(k), list) for k in ("outputs", "sources"))
    return build if good else None


def _builder(manifest):
    by = (_declared(manifest) or {}).get("by")
    return wps(manifest).get(by) if isinstance(by, str) else None


def _files(entries):
    """The files under those entries (a folder ends in /), without .git's."""
    return [f for entry in entries for f in files_under(entry)]


def _built(outputs):
    """The files of the outputs that a build left."""
    return [f for f in _files(outputs) if f.name not in PLACEHOLDERS]


def signature(manifest):
    """A hash of the paths and contents of acceptance's build output, "none" with no file; None when none is declared.
    A file that vanishes meanwhile is left out."""
    build = _declared(manifest)
    if not build:
        return None
    sha, seen = hashlib.sha256(), False
    for path in sorted(set(_files(build["outputs"]))):
        with contextlib.suppress(OSError):
            content = hashlib.sha256(path.read_bytes()).hexdigest()
            sha.update(f"{path.relative_to(ROOT).as_posix()}\0{content}\n".encode("utf-8"))
            seen = True
    return sha.hexdigest() if seen else "none"


# ---------- the record ----------

def _record():
    """The record, read under its lock: a write empties the file first."""
    try:
        data = locked_json(RECORD, lambda d: None) if RECORD.exists() else {}
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _write(**fields):
    """Merges the fields into the record. One that cannot be written is deleted: an old one would
    tell of another stage, and with none the flow does not build."""
    try:
        locked_json(RECORD, lambda d: {**(d if isinstance(d, dict) else {}), **fields})
    except OSError:
        RECORD.unlink(missing_ok=True)


def stage_opened(manifest, label):
    """What earlier builds wrote is part of the new stage's start. The first wave a run opens says where the run
    starts: at the builder's wave or before it, a relaunch of the same plan too, the output waits for the builder
    again. Not a fix wave: a verification of this run came before it, and it is the first wave of a relaunch from the
    verification; nor the fix of a check between waves, which says nothing of where the run starts (design 0120)."""
    import after_wave
    import command_log
    fields, run = {"written": {}}, command_log.run_id()
    if label.isdigit() and _record().get("run", "") != run and not after_wave.is_fixing(int(label)):
        first = int(label) <= ((_builder(manifest) or {}).get("wave") or 0) and not command_log.verified()
        fields.update(run=run, **({"over": None} if first else {}))
    _write(**fields)


def wave_closed(manifest, label):
    """After the good close of a wave: when it is the builder's and the builder is done, its output may be built from
    now on. A sibling's fix closes that wave too while the builder still waits for it (design 0124)."""
    from core import ledger_read
    from pins_scan import plan_title
    builder = _builder(manifest) or {}
    waits = (ledger_read().get(builder.get("id")) or {}).get("state", "done") != "done"
    if str(builder.get("wave")) == label and not waits:
        _write(over=plan_title())


def run_started():
    """At the red close of a run's wave 0: the builder's wave is still to come."""
    if RECORD.exists():
        _write(over=None)


def _over(data):
    from pins_scan import plan_title
    return bool(data.get("over")) and data["over"] == plan_title()


def _last(data):
    """The last build of the flow, {"ok", "started", "ended"}, or None."""
    last = data.get("last")
    return last if isinstance(last, dict) and isinstance(last.get("started"), (int, float)) else None


def building():
    """Whether a build of the flow is running, or ended while this looked: it had not ended and somebody holds the turn.
    A killed one holds nothing."""
    last = _last(_record())
    if last is None or last.get("ended") is not None:
        return False
    with turn(PROBE_S) as mine:
        return mine is False or (bool(mine) and (_last(_record()) or last).get("ended") is not None)


def ran_since(start):
    """Whether a build of the flow ran at some moment since `start`."""
    last = _last(_record())
    return last is not None and (building() if last.get("ended") is None else last["ended"] > start)


# ---------- whether to build ----------

def _seen_by_git():
    import stage
    return stage.tracked_files()


def may_build(manifest):
    """Whether the flow may build the output: the plan says what, how and who, that package's wave has closed under this
    plan, there is an output or a build of the flow already, and git sees none of it but a file such as .gitkeep."""
    build, data = _declared(manifest), _record()
    if not build or not _builder(manifest) or not (manifest.get("verify") or {}).get("build"):
        return False
    if not _over(data) or not (_last(data) or _built(build["outputs"])):
        return False
    return not [f for f in _seen_by_git() if f.rsplit("/", 1)[-1] not in PLACEHOLDERS
                and any(owns(o, f) for o in build["outputs"])]


def _sources(build):
    """The source files that are not outputs, by their path from the root."""
    found = {path.relative_to(ROOT).as_posix(): path for path in _files(build["sources"])}
    return {rel: path for rel, path in found.items() if not any(owns(o, rel) for o in build["outputs"])}


def _others_sources(manifest):
    """{path: hash} of the sources of another package or of the tests' zones. One that differs after a build was edited
    while it ran; the builder's and nobody's may be the build's own work."""
    builder = _builder(manifest)
    zones = [z for e in (at_entity(manifest), qa_entity(manifest), *wps(manifest).values()) if e and e is not builder
             for z in e["files"]]
    found = {}
    for rel, path in _sources(_declared(manifest)).items():
        if any(owns(z, rel) for z in zones):
            with contextlib.suppress(OSError):
                found[rel] = hashlib.sha256(path.read_bytes()).hexdigest()
    return found


def verdict(manifest):
    """What the last build of the flow says of the output: None (nothing: there was none under this plan, there is no
    output, or somebody built it later), "failed", "old" (a source changed since) or "current"."""
    build, data = _declared(manifest), _record()
    last = _last(data)
    if not build or not last or not _over(data):
        return None
    times = []
    for path in _built(build["outputs"]):
        with contextlib.suppress(OSError):
            times.append(path.stat().st_mtime)
    if last.get("ended") is not None and times and max(times) > last["ended"]:
        return None
    if not last.get("ok"):
        return "failed"
    if not times:
        return None
    for path in _sources(build).values():
        with contextlib.suppress(OSError):
            if path.stat().st_mtime > last["ended"]:
                return "old"
    return "old" if last.get("late") else "current"


# ---------- the build ----------

@contextlib.contextmanager
def turn(seconds):
    """The lock of the builds for the block, waiting at most `seconds`: yields whether it was taken, None when there
    are no locks here."""
    with contextlib.ExitStack() as held:
        try:
            STATE.mkdir(parents=True, exist_ok=True)
            fh = held.enter_context(open(LOCK, "a+", encoding="utf-8"))
            mine = held.enter_context(compat.locked_within(fh, max(seconds, 0)))
        except OSError:
            mine = None
        yield mine


def _builders_files(manifest):
    """{path: hash}, as the stages' check hashes them, of the files git sees that the builder owns."""
    import stage
    builder = _builder(manifest)
    return {rel: sha for rel, sha in stage.digest().items() if any(owns(f, rel) for f in builder["files"])}


def written():
    """{path: hash, None for a deleted one} of what the flow's builds changed in the builder's files since the last
    stage opened: the close of a stage takes such a file for the build's while it holds just that."""
    found = _record().get("written")
    return found if isinstance(found, dict) else {}


def build(manifest, seconds):
    """Runs verify.build for real, inside the caller's `turn`, and records what it changed in the builder's files, also
    when it fails. Returns run_logged's result; code 1 when it leaves no output."""
    import command_log
    before, sources = _builders_files(manifest), _others_sources(manifest)
    started = time.time()
    _write(last={"ok": False, "started": started, "ended": None})
    result = command_log.run_fresh(manifest, "build", manifest["verify"]["build"], "agent", seconds)
    ended = time.time()
    outputs = _declared(manifest)["outputs"]
    if result["code"] == 0 and not _built(outputs):
        result = dict(result, code=1, tail=[*result["tail"], f"{NO_OUTPUT} {', '.join(outputs)}"], scan=[])
    after = _builders_files(manifest)
    changed = {rel: after.get(rel) for rel in before.keys() | after.keys() if before.get(rel) != after.get(rel)}
    _write(written={**written(), **changed}, last={"ok": result["code"] == 0, "started": started, "ended": ended,
                                                   "late": _others_sources(manifest) != sources})
    return result


def _left(start):
    """The seconds a command may take now in the Bash call that began at `start`."""
    import command_log
    return command_log.timeout_for(time.monotonic() - start)


def _build_if_stale(manifest, start):
    """Inside the turn: builds the output if nobody did while this waited. The build's exit code; 0 with none."""
    import stage
    if not stage.stale_build(manifest):
        return 0
    result = build(manifest, _left(start))
    stage.show_run(manifest["verify"]["build"], result)
    return result["code"]


def refresh(manifest, start):
    """Builds a stale output, one package at a time. 0 when it is built, 3 when the build failed, 124 when another
    package's took all the time of the Bash call that began at `start`."""
    with turn(_left(start)) as mine:
        if not mine or _left(start) <= 0:
            return 124
        return 3 if _build_if_stale(manifest, start) else 0


def judged_again(manifest, cmd, start):
    """The acceptance run once more after a red that a build ran under, now with no build beside it; None when there is
    no turn or no time for it, or the output cannot be built."""
    import command_log
    with turn(_left(start)) as mine:
        if not mine or _build_if_stale(manifest, start) or _left(start) <= 0:
            return None
        result = command_log.run_logged(manifest, "acceptance", cmd, "agent", _left(start))
        if result.get("rebuilt"):  # another caller's run, which had begun before the build ended
            result = command_log.run_fresh(manifest, "acceptance", cmd, "agent", _left(start))
        return None if result["code"] == 124 else result

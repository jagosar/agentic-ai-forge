"""The build output acceptance reads (designs 0065, 0074 and 0099): whether it is older than its sources, whether it
is a good one, and, once the wave of the package that builds it is over, building it again for
whoever needs it (issue 333).

Git ignores that output, so the tree never says it changed: `signature` does, and command_log keeps it with each result.
"""
import hashlib
import subprocess
import time

import compat
from core import BUILD_STATE, GATE_MAX_LINES, ROOT, STATE, at_entity, locked_json, owns, wps


def files_under(entries):
    """The files under those entries (a folder ends in /), without .git; what vanishes meanwhile is left out."""
    found = []
    for entry in (e for e in entries if isinstance(e, str)):
        path = ROOT / entry
        try:
            listed = [f for f in path.rglob("*") if ".git" not in f.relative_to(path).parts] if entry.endswith("/") \
                else [path]
            found += [f for f in listed if f.is_file()]
        except OSError:
            continue
    return found


def newest_file(entries):
    """(mtime, relative path) of the newest file under those entries, or None."""
    found = []
    for f in files_under(entries):
        try:
            found.append((f.stat().st_mtime, f.relative_to(ROOT).as_posix()))
        except OSError:
            continue
    return max(found) if found else None


def signature(entries, skip=()):
    """Design 0099 (issue 333): what the files under those entries hold, paths included; "none" with no file. A file
    that vanishes or cannot be read is left out, which changes it."""
    sha, seen = hashlib.sha256(), False
    for f in sorted(files_under(entries)):
        rel = f.relative_to(ROOT).as_posix()
        if any(owns(s, rel) for s in skip):
            continue
        try:
            sha.update(f"{rel}\0{hashlib.sha256(f.read_bytes()).hexdigest()}\n".encode("utf-8"))
            seen = True
        except OSError:
            continue
    return sha.hexdigest() if seen else "none"


def declared_build(manifest):
    """acceptance.build when it is well formed, else None."""
    build = at_entity(manifest).get("build")
    good = isinstance(build, dict) and all(isinstance(build.get(k), list) for k in ("outputs", "sources"))
    return build if good else None


def outputs_signature(manifest):
    """What acceptance's build output holds now; None when the manifest declares none."""
    build = declared_build(manifest)
    return signature(build["outputs"]) if build else None


def record_build(**fields):
    try:
        locked_json(BUILD_STATE, lambda d: {**d, **fields})
    except (OSError, ValueError):
        pass  # it costs a rebuild, or none: never the stage


def build_state():
    """The record of acceptance's build for this plan; {} until its builder's wave has closed (design 0099)."""
    from pins_scan import plan_title  # here, not above: the hook loads this module, not that one
    try:
        found = locked_json(BUILD_STATE, lambda d: None) if BUILD_STATE.exists() else {}
    except (OSError, ValueError):
        return {}
    return found if found.get("over") == plan_title() else {}


def build_over(manifest, wave):
    """After the good close of a wave: when it is the one of the package that builds acceptance's output, that wave is
    over for this plan, whoever closed it (a relaunch closes only some of its packages)."""
    from pins_scan import plan_title
    builder = wps(manifest).get((declared_build(manifest) or {}).get("by")) or {}
    if str(builder.get("wave")) == wave and not build_state():
        record_build(over=plan_title(), bad=None)


def build_ahead():
    """At the close of a run's wave 0: the builder's wave is still to come, also when an earlier run closed it."""
    if BUILD_STATE.exists():
        record_build(over=None, bad=None)


def sources_signature(build):
    """What the sources git sees hold, without the outputs: a build's caches among them are no change."""
    import stage  # here, not above: stage imports this module
    return signature([f for f in stage.tracked_files() if any(owns(s, f) for s in build["sources"])], build["outputs"])


def built_alone(manifest, passed, clean):
    """A build of the baseline or the verification, with no agent at work: whether its output is good, and whether it
    leaves alone every file git sees (`clean`), without which the flow never builds beside the agents."""
    build = declared_build(manifest)
    if build:
        good = [sources_signature(build), signature(build["outputs"])] if passed else None
        record_build(clean=clean, good=good, **({"bad": None} if passed else {}))


def stale_build(manifest):
    """Design 0065 (issue 230): the line saying the build output acceptance reads is older than its sources, or
    None: no acceptance.build (or not a dict of lists), no source file, or an output at least as new."""
    build = declared_build(manifest)
    if not build:
        return None
    bad = build_state().get("bad")
    if bad and bad in ("running", signature(build["outputs"])):
        return (f"STALE BUILD: the last rebuild of {', '.join(build['outputs'])} did not end well; "
                "`agentic.py acceptance` builds it again.")
    good = build_state().get("good")
    if good and good == [sources_signature(build), signature(build["outputs"])]:
        return None  # built from these sources: an unchanged output keeps its old time
    source = newest_file(build["sources"])
    if source is None:
        return None
    output = newest_file(build["outputs"])
    command = (manifest.get("verify") or {}).get("build") or "the project's build"
    builder = wps(manifest).get(build.get("by")) if isinstance(build.get("by"), str) else None
    how = f"run the build ({command}) before acceptance." if not builder else (
        f"{builder['id']} builds it in wave {builder.get('wave')}: packages before that wave need not run acceptance; "
        f"after it, run the build ({command}) before acceptance.")
    if output is None:
        return f"STALE BUILD: no build output in {', '.join(build['outputs'])}; {how}"
    if source[0] > output[0]:
        return f"STALE BUILD: {source[1]} is newer than the newest build output ({output[1]}); {how}"
    return None


def _hidden(build):
    """Whether git sees none of the outputs but files such as a .gitkeep: a rebuild would write files the package that
    asked for it does not own."""
    import stage  # here, not above: stage imports this module
    return all(f.rsplit("/", 1)[-1].startswith(".") for f in stage.tracked_files()
               if any(owns(o, f) for o in build["outputs"]))


def rebuild(manifest, seconds):
    """Design 0099 (issue 333): once the builder's wave is over, the flow builds a stale output itself, one caller at a
    time. None when that does not apply; else run_logged's result plus "built", code 0 when the output is a good one."""
    build, cmd, state = declared_build(manifest), (manifest.get("verify") or {}).get("build"), build_state()
    if not build or not build.get("by") or not state or not cmd or not state.get("clean"):
        return None
    if not state.get("bad") and newest_file(build["outputs"]) is None:
        return None
    start = time.monotonic()
    try:
        if not _hidden(build):
            return None
        with open(STATE / "build.lock", "a+", encoding="utf-8") as fh, compat.locked_within(fh, seconds) as mine:
            left = int(seconds - (time.monotonic() - start))
            if mine and stale_build(manifest) is None:
                return {"code": 0, "built": False}
            if not mine or left < 1:
                return {"code": 124, "tail": ["timed out waiting for another package's build"], "built": False}
            return dict(_build(manifest, build, cmd, left), built=True)
    except (OSError, subprocess.CalledProcessError):
        return None


def _build(manifest, build, cmd, seconds):
    """One build, and the record of whether its output is good: it passed, and no source changed under it."""
    import command_log  # here, not above: command_log imports this module
    before = sources_signature(build)
    record_build(bad="running")
    result = command_log.run_logged(manifest, "build", cmd, "agent", seconds, fresh=True)
    if result["code"] == 0 and sources_signature(build) != before:
        why = ["a source changed while it was built"]
        result = dict(result, code=1, tail=result["tail"] + why, scan=result["scan"][-GATE_MAX_LINES + 1:] + why)
    output = signature(build["outputs"])
    record_build(**({"bad": None, "good": [before, output]} if result["code"] == 0 else {"bad": output, "good": None}))
    return result

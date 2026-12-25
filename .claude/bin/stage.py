"""Stages: the snapshot taken when one opens, the check of what changed when it closes (ownership, git state, the
content guardrails), open-stage/close-stage, the fix diffs, and the stop gate that refuses a report whose acceptance
tests fail.
"""
import contextlib
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from core import (  # noqa: E402
    ARCHIVE_DIR, BASELINE, CLAIMS, GATE, GATE_MAX_DENIALS, GATE_MAX_LINES, GATE_STATUSES, GATE_TIMEOUT_S, ARCH,
    HOOK_SEEN, LEDGER_STATES, ManifestError, OWN_TESTS, ROOT, config_refused, RUN_FILES, SECRET_RES,
    SKIP_MARKER_RE, STATE, TEST_PATH_RE, WP_ID_RE, ZONE_GATE_STATUSES, at_entity, at_opened, codemap_path, die,
    docs_entity, entities, flow_path_refused, ignored, ledger_read, ledger_stage, ledger_update, load_manifest,
    locked_json, owns, qa_entity, review_entity, shortcut_problems, sibling, stage_of, wps
)
import command_log  # noqa: E402
import path_forms  # noqa: E402
from reports import report_paths  # noqa: E402
from verification import (  # noqa: E402
    acceptance_argv, acceptance_result, attribute, normal_failure, zone_quality_lines
)

# Where agents put scratch output (a test report, a log): ignored by every stage (design 0041).
SCRATCH_DIR = ".agentic-tmp/"
# Caches and artefacts that test and build tools generate: they do not count as changes. Native binaries and
# libraries a build leaves are artefacts too, unless git tracks them (design 0048, issue 183).
DEFAULT_IGNORE = ["__pycache__/", "*.pyc", ".pytest_cache/", ".mypy_cache/", ".ruff_cache/",
                  "node_modules/", ".coverage", "coverage/", ".nyc_output/", ".DS_Store", ".tsbuildinfo", SCRATCH_DIR,
                  ".agentic-tmp*",  # a scratch file written beside the folder (design 0059)
                  "*.exe", "*.dll", "*.so", "*.dylib", "*.o", "*.obj", "*.a", "*.lib"]
# The magic numbers of native executables: ELF, PE (MZ) and Mach-O (both byte orders, 32/64 bits, universal).
EXECUTABLE_MAGICS = (b"\x7fELF", b"MZ", b"\xfe\xed\xfa\xce", b"\xfe\xed\xfa\xcf", b"\xce\xfa\xed\xfe",
                     b"\xcf\xfa\xed\xfe", b"\xca\xfe\xba\xbe")

STAGE_LABELS = {"qa": qa_entity, "acceptance": at_opened, "review": review_entity, "docs": docs_entity}

MAX_DIFF_BYTES = 200_000


# ---------- snapshots and stage checks ----------

def tracked_files():
    out = subprocess.run(["git", "ls-files", "-co", "--exclude-standard", "-z"],
                         cwd=ROOT, capture_output=True, check=True).stdout
    reports = set(declared_reports())  # the flow's artefacts: a run that writes one changes nobody's files
    return [p for p in out.decode().split("\0") if p and not p.startswith(".claude/state/") and p not in reports]

def declared_reports():
    """The manifest's report paths, matched exactly; [] when the manifest cannot be loaded."""
    try:
        return report_paths(load_manifest())
    except ManifestError:
        return []

def digest():
    result = {}
    for rel in tracked_files():
        p = ROOT / rel
        if p.is_file():
            result[rel] = hashlib.sha1(p.read_bytes()).hexdigest()
    return result

def stage_owners(manifest, label):
    if label in STAGE_LABELS:
        return [e for e in [STAGE_LABELS[label](manifest)] if e]
    only = STATE / f"only-{label}.json"  # design 0077: a relaunch opened only these packages of the wave
    kept = json.loads(only.read_text(encoding="utf-8")) if only.is_file() else None
    return [wp for wp in wps(manifest).values() if wp["wave"] == int(label) and (kept is None or wp["id"] in kept)]

def git_tree():
    """Hash of a tree holding the whole working state (tracked, modified and new files), built in a temporary index so
    that the real one is left alone. None if this is not a git repo."""
    try:
        git_index = subprocess.run(["git", "rev-parse", "--git-path", "index"], cwd=ROOT, capture_output=True,
                                   text=True, encoding="utf-8", errors="replace", check=True).stdout.strip()
        tmp = STATE / "tree.idx"
        tmp.unlink(missing_ok=True)
        if (ROOT / git_index).exists():
            shutil.copyfile(ROOT / git_index, tmp)
        env = dict(os.environ, GIT_INDEX_FILE=str(tmp))
        subprocess.run(["git", "add", "-A"], cwd=ROOT, env=env, capture_output=True, check=True)
        tree = subprocess.run(["git", "write-tree"], cwd=ROOT, env=env, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", check=True).stdout.strip()
        tmp.unlink(missing_ok=True)
        return tree
    except (subprocess.CalledProcessError, FileNotFoundError, OSError):
        return None

def note_opening(label):
    """Tells the builds of the flow that a stage opens (design 0114): `run-wave` opens one too."""
    try:
        manifest = load_manifest()
    except ManifestError:
        return
    if (manifest.get("acceptance") or {}).get("build"):
        import build_output  # here, not above: the hook loads this module
        build_output.stage_opened(manifest, label)

def snapshot(label):
    STATE.mkdir(parents=True, exist_ok=True)
    note_opening(label)
    (STATE / f"snapshot-{label}.json").write_text(json.dumps(digest()), encoding="utf-8")
    tree = git_tree()
    if tree:  # what a fix attempt changed is later diffed against this
        (STATE / f"tree-{label}.txt").write_text(tree, encoding="utf-8")
    (STATE / f"gitstate-{label}.json").write_text(json.dumps(git_state()), encoding="utf-8")
    locked_json(CLAIMS, lambda c: {})  # every stage starts with no claims (emptied: Windows cannot delete an open file)
    locked_json(HOOK_SEEN, lambda s: dict(s, guarded_ts=None))  # and with no agent of the flow seen by the hook
    try:  # nor waits: an agent of an earlier stage that was stopped never sent the event that ends its wait
        sibling("waiting").clear(STATE)
    except Exception:  # noqa: BLE001 - a missing or broken waiting.py must not stop a stage from opening
        pass
    ledger_stage(label, "in progress")
    print(f"Snapshot of stage {label} saved.")

# The current branch's own keys a stage protects: VS Code and other sessions write the rest (design 0059, issue 214).
BRANCH_KEYS = ("remote", "merge", "rebase", "pushremote")


def config_lines(entries, branch):
    """The `git config --list --null` entries ("key\nvalue" or "key") a stage protects: all but other branches'
    keys and the current branch's keys outside BRANCH_KEYS. Sorted. Pure."""
    kept = []
    for entry in entries:
        key = entry.split("\n", 1)[0]
        if key.startswith("branch."):
            name, _, var = key[len("branch."):].rpartition(".")
            if name != branch or var not in BRANCH_KEYS:
                continue
        kept.append(entry)
    return sorted(kept)


def ref_lines(text, branch):
    """The `git for-each-ref` lines a stage protects: all but remote-tracking refs and other local branches. Pure."""
    own = f"refs/heads/{branch}"
    return sorted(line for line in text.splitlines() if line
                  and not line.startswith("refs/remotes/")
                  and not (line.startswith("refs/heads/") and line.split(" ", 1)[0] != own))


def git_state():
    """What no agent may change during a stage, whatever tool it uses: the commit and the refs, git's own configuration,
    hooks and excludes, and the baseline that verification compares against."""
    def git(*args):
        r = subprocess.run(["git", *args], cwd=ROOT, capture_output=True)
        return r.stdout if r.returncode == 0 else b""

    def file_hash(path):
        return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None

    common = git("rev-parse", "--git-common-dir").decode().strip()
    git_dir = (ROOT / common) if common else None
    hooks = (sorted(p for p in (git_dir / "hooks").glob("*") if p.is_file())
             if git_dir and (git_dir / "hooks").is_dir() else [])
    branch = git("symbolic-ref", "-q", "--short", "HEAD").decode().strip()
    refs = ref_lines(git("for-each-ref", "--format=%(refname) %(objectname)").decode(errors="replace"), branch)
    config = None
    if git_dir:
        listed = git("config", "--file", str(git_dir / "config"), "--list", "--null").decode(errors="replace")
        config = hashlib.sha256("\0".join(config_lines([e for e in listed.split("\0") if e], branch))
                                .encode()).hexdigest()
    return {"HEAD": git("rev-parse", "-q", "--verify", "HEAD").decode().strip() or None,
            "refs": hashlib.sha256("\n".join(refs).encode()).hexdigest(),
            "config": config,
            "hooks": hashlib.sha256(b"".join(p.name.encode() + p.read_bytes() for p in hooks)).hexdigest(),
            "info/exclude": file_hash(git_dir / "info" / "exclude") if git_dir else None,
            "baseline": file_hash(BASELINE)}

def index_files():
    """The paths git tracks (the index): never treated as artefacts, whatever folder they are in."""
    r = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True)
    return set(r.stdout.decode().split("\0")) - {""} if r.returncode == 0 else set()

def content_problems(manifest, label, changes):
    """Secrets, unconditional test skips and relaxed quality configuration in what a stage changed, compared with the
    content each file had when the stage opened. It catches what the hook cannot see (a write through Bash).
    changes: [(path, owner entity)]."""
    tree_file = STATE / f"tree-{label}.txt"
    if not tree_file.exists():
        return []
    tree = tree_file.read_text(encoding="utf-8").strip()
    problems = []
    for path, ent in changes:
        r = subprocess.run(["git", "cat-file", "-p", f"{tree}:{path}"], cwd=ROOT, capture_output=True)
        existed = r.returncode == 0
        old = r.stdout.decode("utf-8", "replace") if existed else ""
        try:
            new = (ROOT / path).read_text(encoding="utf-8", errors="replace") if (ROOT / path).is_file() else ""
        except OSError:
            new = ""
        for rx, what in SECRET_RES:
            if len(rx.findall(new)) > len(rx.findall(old)):
                problems.append(f"{path}: looks like {what}")
        if TEST_PATH_RE.search(path) and len(SKIP_MARKER_RE.findall(new)) > len(SKIP_MARKER_RE.findall(old)):
            problems.append(f"{path}: a test was disabled (skip, xfail, only…)")
        if config_refused(path, existed) and not ent.get("config_edit"):
            problems.append(f"{path}: existing quality configuration changed without config_edit")
        problems += [f"{path}: {what}" for what in shortcut_problems(path, old, new)]
    return problems

def is_build_output(rel):
    """A native executable a build left (go build without -o): no suffix, not a symlink, the executable bit and the
    magic number of an ELF, PE or Mach-O file. A script, a data file or a link is not output (design 0048); on
    Windows, where every file passes X_OK, the magic number alone decides."""
    path = ROOT / rel
    try:
        if path.suffix or path.is_symlink() or not path.is_file() or not os.access(path, os.X_OK):
            return False
        with path.open("rb") as f:
            return f.read(4).startswith(EXECUTABLE_MAGICS)
    except OSError:
        return False

def without_built(changed, after, owners):
    """`changed` without what a build of the flow left in the files of the package that owns the build, which it lists
    (design 0114). A file of the stage's own owners stays: it is theirs, whoever wrote it."""
    if not (STATE / "build.json").exists():
        return changed
    import build_output
    left = build_output.written()
    built = [p for p in changed if p in left and left[p] == after.get(p)
             and not any(owns(f, p) for o in owners for f in o["files"])]
    if built:
        print(f"Written by the build that acceptance ran: {', '.join(built)}")
    return [p for p in changed if p not in built]

def check_stage(manifest, label):
    snap_file = STATE / f"snapshot-{label}.json"
    if not snap_file.exists():
        die(f"There is no snapshot of stage {label}. Run `snapshot {label}` before launching it.")
    before = json.loads(snap_file.read_text(encoding="utf-8"))
    after = digest()
    patterns = DEFAULT_IGNORE + manifest.get("ignore", [])
    tracked = index_files()
    changed = sorted(p for p in before.keys() | after.keys()
                     if before.get(p) != after.get(p)
                     and (p in tracked or not (ignored(p, patterns) or is_build_output(p))))
    owners = stage_owners(manifest, label)
    changed = without_built(changed, after, owners)
    report = {o["id"]: [] for o in owners}
    violations, owned = [], []
    nobodys = ("architecture.md", codemap_path(manifest))
    for path in changed:
        owner = next((o for o in owners if any(owns(f, path) for f in o["files"])), None)
        # Nobody writes the plan, the flow, the decision archive or the code map, even inside a zone that covers them.
        if owner and (path in nobodys or path.startswith(ARCHIVE_DIR) or flow_path_refused(path)):
            owner = None
        if owner:
            report[owner["id"]].append(path)
            owned.append((path, owner))
        else:
            violations.append(path)
    remember_tests([path for path, _ in owned])
    for oid, files in report.items():
        print(f"{oid}: {len(files)} file(s) changed" + (": " + ", ".join(files) if files else ""))
    ok = True
    if violations:
        print("OUTSIDE OWNERSHIP (no owner of this stage owns these files):")
        for v in violations:
            print(f"  {v}")
        ok = False
    git_file = STATE / f"gitstate-{label}.json"
    if git_file.exists():
        was, now = json.loads(git_file.read_text(encoding="utf-8")), git_state()
        moved = [k for k in was if was[k] != now.get(k)]
        if moved:
            print(f"git state changed during the stage: {', '.join(moved)} "
                  "(no agent commits or touches .git or the baseline)")
            ok = False
    if changed and not stage_guarded(label):
        print(f"GUARDRAIL HOOK SAW NO FLOW AGENT: {len(changed)} file(s) changed in stage {label} "
              "and no hook call came "
              "from an agent of the flow (agent_type or AGENTIC_WP). The ownership check above is the only guard that "
              "applied; if this repeats in every stage, run /implement fallback and report the agent_type the hook "
              f"recorded in {HOOK_SEEN.relative_to(ROOT).as_posix()}.")
        ok = False
    problems = content_problems(manifest, label, owned)
    if problems:
        print("CONTENT NOT ALLOWED:")
        for problem in problems:
            print(f"  {problem}")
        ok = False
    if ok:
        print(f"Stage {label}: all changes are within their owners.")
    return ok

def stage_guarded(label):
    """True if an agent of the flow went through the hook since the stage opened."""
    seen = locked_json(HOOK_SEEN, lambda s: None)
    guarded, opened = seen.get("guarded_ts"), STATE / f"gitstate-{label}.json"
    if guarded is None:
        return False
    return not opened.exists() or guarded >= opened.stat().st_mtime


# ---------- open and close ----------

def stage_label(arg):
    if not (arg.isdigit() or arg in STAGE_LABELS):
        die(f"Unknown stage: {arg}. Use a wave number or {', '.join(STAGE_LABELS)}.")
    return arg

# ---------- the acceptance files of this run ----------

def plan_hash():
    """The plan the run's files belong to: another architecture.md is another run."""
    try:
        return hashlib.sha256(ARCH.read_bytes()).hexdigest()
    except OSError:
        return None

def run_record():
    """(files, carried) recorded for this run, or None: nothing recorded, unreadable, or another plan's. Kept with the
    same run id (design 0068), the same hash of the plan, or the same title: a relaunch after an amendment has a new id
    and a new hash (design 0113, issue 349). `carried`: those an earlier run wrote and this one has not touched."""
    try:
        data = json.loads(RUN_FILES.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or not isinstance(data.get("files"), list):
        return None
    files, carried = ([f for f in data.get(key) or [] if isinstance(f, str)] for key in ("files", "carried"))
    current = command_log.run_id()
    same_run = current is not None and data.get("run") == current
    if not same_run and data.get("plan") != plan_hash():
        from pins_scan import plan_title  # here, not above: the hook loads this module, not that one
        if not data.get("title") or data["title"] != plan_title():
            return None
        return files, files
    return files, carried

def stored_run_files():
    """The files of run_record, or None."""
    record = run_record()
    return record and record[0]

def live_run_files(manifest):
    """The files of the acceptance zone that differ from the snapshot its stage opened with."""
    zone = at_entity(manifest)["files"]
    try:
        before = json.loads((STATE / "snapshot-acceptance.json").read_text(encoding="utf-8"))
        after = digest()
    except (OSError, ValueError, subprocess.CalledProcessError):
        return []
    return [p for p in after if before.get(p) != after[p] and any(owns(f, p) for f in zone)]

def run_files(manifest, stored=None):
    """The acceptance files this run created or changed that still exist: the recorded ones and those written since
    the acceptance stage opened, inside the zone the plan has now. [] for another plan, so its caller runs the whole
    command."""
    stored = stored_run_files() if stored is None else stored
    if stored is None:
        return []
    zone = at_entity(manifest)["files"]
    kept = {p for p in stored if any(owns(f, p) for f in zone)}
    return sorted(p for p in kept | set(live_run_files(manifest)) if (ROOT / p).is_file())

def write_run_files(files, carried=()):
    from pins_scan import plan_title
    STATE.mkdir(parents=True, exist_ok=True)
    RUN_FILES.write_text(json.dumps({"plan": plan_hash(), "title": plan_title(), "run": command_log.run_id(),
                                     "files": files, "carried": sorted(carried)}), encoding="utf-8")
    remember_tests(files)

def remember_tests(files):
    """Design 0098 (issue 330): adds to the plan's own tests the ones its run wrote, for validate."""
    from pins_scan import own_tests, plan_title  # here, not above: the hook loads this module, not that one
    kept = sorted(f for f in own_tests() | set(files) if (ROOT / f).is_file())
    try:
        OWN_TESTS.write_text(json.dumps({"plan": plan_title(), "files": kept}), encoding="utf-8")
    except OSError:
        pass  # it costs a warning of validate, never the stage

def record_run_files(manifest):
    """At the close of the acceptance stage (a repair's close too): the run's files, kept for the gate."""
    stored, carried = run_record() or ([], [])
    files = run_files(manifest, stored)
    write_run_files(files, set(carried) & set(files) - set(live_run_files(manifest)))
    return files

def show_run(shown, result):
    """What an agent sees of a command: how it ended, whether it was reused, and its failing lines."""
    how = "(reused)" if result["cached"] else f"({result['seconds']} s)"
    if "waited" in result:
        how = f"(shared with a run already going, waited {result['waited']} s)"
    print(f"$ {shown}  ->  exit {result['code']} {how}")
    failing = result["scan"][:GATE_MAX_LINES] if result["code"] != 0 else []
    for line in failing or result["tail"]:
        print("  " + line)

FLOW_BUILDS = "`agentic.py acceptance` builds it"  # design 0114: the end of a stale line, when it does

def newest_file(entries):
    """(mtime, relative path) of the newest file under those entries (a folder ends in /), or None."""
    found = []
    for f in (f for entry in entries for f in path_forms.files_under(entry)):
        try:
            if f.is_file():
                found.append((f.stat().st_mtime, f.relative_to(ROOT).as_posix()))
        except OSError:
            continue
    return max(found) if found else None

def last_build(manifest):
    """(what the flow's last build says of the output, whether the flow may build it): (None, False) with no record
    (design 0114, issue 333)."""
    if not (STATE / "build.json").exists():
        return None, False
    import build_output  # here, not above: the hook loads this module
    return build_output.verdict(manifest), build_output.may_build(manifest)

def being_built():
    """Whether another package's `acceptance` is building the output now (design 0114)."""
    if not (STATE / "build.json").exists():
        return False
    import build_output
    return build_output.building()

def stale_build(manifest):
    """Design 0065 (issue 230): the line saying the build output acceptance reads is older than its sources, or
    None: no acceptance.build (or not a dict of lists), no source file, or an output at least as new. A build of the
    flow counts before the files' times (design 0114)."""
    build = at_entity(manifest).get("build")
    if not isinstance(build, dict) or not all(isinstance(build.get(k), list) for k in ("outputs", "sources")):
        return None
    source = newest_file(build["sources"])
    if source is None:
        return None
    output = newest_file(build["outputs"])
    command = (manifest.get("verify") or {}).get("build") or "the project's build"
    builder = wps(manifest).get(build.get("by")) if isinstance(build.get("by"), str) else None
    how = f"run the build ({command}) before acceptance." if not builder else (
        f"{builder['id']} builds it in wave {builder.get('wave')}: packages before that wave need not run acceptance; "
        f"after it, run the build ({command}) before acceptance.")
    said, mine = last_build(manifest)
    how = f"{FLOW_BUILDS} and runs." if mine else how
    if said in ("failed", "old"):
        why = "the last build of {} by the flow did not end well" if said == "failed" else \
            "a source changed after the last build of {}"
        return f"STALE BUILD: {why.format(', '.join(build['outputs']))}; {how}"
    if said == "current":
        return None
    if output is None:
        return f"STALE BUILD: no build output in {', '.join(build['outputs'])}; {how}"
    if source[0] > output[0]:
        return f"STALE BUILD: {source[1]} is newer than the newest build output ({output[1]}); {how}"
    return None

def build_waits(manifest, owner_id):
    """Design 0074 (issue 252): True when acceptance.build.by names another package whose wave is not before the
    owner's: the owner cannot read the output yet, so a stale build does not hold it."""
    build, table = at_entity(manifest).get("build"), wps(manifest)
    builder = table.get(build.get("by")) if isinstance(build, dict) and isinstance(build.get("by"), str) else None
    owner = table.get(owner_id) if isinstance(owner_id, str) else None
    if not builder or not owner or owner is builder:
        return False
    waves = [w.get("wave") for w in (owner, builder)]
    return all(isinstance(w, int) and not isinstance(w, bool) for w in waves) and waves[0] <= waves[1]

def build_refused(manifest, owner_id):
    """Whether the hook refuses a package or the test-author the build it types: it waits for the builder, or the flow
    builds the output now and two builds would mix (design 0114)."""
    writer = owner_id == "AT" or owner_id in wps(manifest)
    return build_waits(manifest, owner_id) or (writer and last_build(manifest)[1])

def agent_acceptance(manifest, whole=False):
    """`acceptance` without --expect: the run's acceptance tests (the whole command with --all, or when the manifest
    cannot scope it), reused on an unchanged tree. Returns the command's exit code; no ledger line."""
    cmd = at_entity(manifest)["command"]
    if not cmd:
        die("The manifest has no 'acceptance' section.")
    start = time.monotonic()
    stale = stale_build(manifest)
    if stale and last_build(manifest)[1]:
        import build_output
        code = build_output.refresh(manifest, start)
        if code == 124:
            print("BUILD: timed out waiting for another package's build; run it again")
            return code
        stale = code and (stale_build(manifest) or stale)
    if stale:
        print(stale)
        return 3
    files = [] if whole else run_files(manifest)
    argv = acceptance_argv(manifest, files)
    result = command_log.run_logged(manifest, "acceptance", argv or cmd, "agent",
                                    command_log.timeout_for(time.monotonic() - start))
    if result["code"] and result.get("rebuilt"):
        import build_output
        result = build_output.judged_again(manifest, argv or cmd, start) or result
    show_run(command_log.display(argv) if argv else cmd, result)
    if argv:
        print(f"Scope: {len(files)} acceptance file(s) of this run; the whole suite runs at verification.")
    return result["code"]

def only_refusal(manifest, label, only):
    """Design 0077 (issue 239): why `open-stage N --only` cannot open, or None: an id outside wave N, or another
    package of wave N that the ledger does not show as done."""
    wave = sorted(wp["id"] for wp in wps(manifest).values() if wp.get("wave") == int(label))
    ledger = ledger_read()
    for jid in only:
        if jid not in wave:
            return f"open-stage: --only: {jid} is not a package of wave {label}"
    for jid in (j for j in wave if j not in only):
        state = (ledger.get(jid) or {}).get("state") or "not run"
        if state != "done":
            return f"open-stage: --only: {jid} of wave {label} is {state}, not done: relaunch it too"
    return None

def open_stage(manifest, label, only=None, old=False):
    refused = sibling("old_tests").refusal(old) or (only_refusal(manifest, label, only) if only else None)
    if refused:
        print(refused)
        sys.exit(3)
    marker = STATE / f"only-{label}.json"
    if only:
        STATE.mkdir(parents=True, exist_ok=True)
        marker.write_text(json.dumps(sorted(only)), encoding="utf-8")
    elif label not in STAGE_LABELS:
        marker.unlink(missing_ok=True)
    owners = sorted(o["id"] for o in stage_owners(manifest, label))
    if owners:
        gate_reset(owners)
        if label == "acceptance":
            write_run_files(*(run_record() or ([], [])))
        # the snapshot must not pollute the JSON output
        with open(os.devnull, "w", encoding="utf-8") as quiet, contextlib.redirect_stdout(quiet):
            snapshot(label)
            diffs = write_review_diffs(manifest) if label == "review" else None
    said = {"diffs": diffs, "diffs_base": diff_base()} if owners and diffs else {}  # 0090; 0105: from which commit
    print(json.dumps({"stage": label, "owners": owners, **said}))
    sys.exit(0 if owners else 3)

def judged_files(files):
    """Those of a red close: an earlier run's file that still fails would hide a new test that already passes."""
    carried = (run_record() or ([], []))[1]
    return [f for f in files if f not in carried]

def note_build(manifest, label, ok, new_run):
    """Design 0114: at the good close of the builder's wave the flow may build its output; at a new run's, not yet."""
    if not (manifest.get("acceptance") or {}).get("build"):
        return
    import build_output
    if ok and label.isdigit():
        build_output.wave_closed(manifest, label)
    elif new_run:
        build_output.run_started()

def close_stage(manifest, label, items):
    """close-stage L ID=state[@N]... [--expect red|green] [--fix] [--amended] [--end]: ownership, states, acceptance and
    fix cycles. --amended (design 0091): wave 0 of a relaunch for amended criteria; the run keeps no acceptance files.
    --end (0123): QA's last close, which ends with 3 too when a partial suite still owes a whole one."""
    expect = None
    if "--expect" in items:
        i = items.index("--expect")
        expect = items[i + 1] if i + 1 < len(items) else None
        if expect not in ("red", "green"):
            die("close-stage: --expect necesita red o green")
        items = items[:i] + items[i + 2:]
    fix, amended, end = (flag in items for flag in ("--fix", "--amended", "--end"))
    items = [x for x in items if x not in ("--fix", "--amended", "--end")]
    known, marks, numbers = entities(manifest), [], {}
    for item in items:
        jid, _, state = item.partition("=")
        state, at, n = state.partition("@")
        number_ok = not at or (fix and n.isascii() and n.isdigit() and int(n) >= 1)
        if jid not in known or state not in LEDGER_STATES or not number_ok:
            die(f"close-stage: invalid entry '{item}' (a manifest ID and a state in {', '.join(LEDGER_STATES)},"
                " and @N with --fix only)")
        marks.append((jid, state))
        numbers.update({jid: int(n)} if at else {})
    ledger = ledger_read()
    # The engine's attempt number (@N) names the diff it will read; without it, the ledger counts as before.
    attempts = [(jid, numbers.get(jid) or ledger.get(jid, {}).get("fix_count", 0) + 1) for jid, _ in marks]
    for (jid, state), (_, n) in zip(marks, attempts):
        extra = {"fix_count": n} if fix else {}
        ledger_update(jid, state=state, stage=stage_of(jid), pid=None,
                      note=state.upper() + (" (fix)" if fix else ""), **extra)
    if fix:
        write_fix_diffs(manifest, label, attempts)
    # In the judge stages a fail or a blocker is a verdict, already in the ledger: only a write outside the zone stops.
    judged = label in ("review", "qa", "docs")
    ok = check_stage(manifest, label) and (judged or all(state in ("done", "pass") for _, state in marks))
    unmarked = [] if fix or not label.isdigit() else \
        sorted({o["id"] for o in stage_owners(manifest, label)} - {jid for jid, _ in marks})
    for jid in unmarked:  # design 0084 (issue 272): every package of the open wave is closed with a state
        print(f"{jid}: no state given: close-stage {label} needs one for every package of the stage")
    ok = ok and not unmarked
    files = record_run_files(manifest) if label == "acceptance" else []
    if expect:
        # wave 0 and the test-file repair (--fix, design 0064) run only this run's files; a plain green close, all
        files = judged_files(files) if expect == "red" else files
        argv = acceptance_argv(manifest, files) if expect == "red" or fix else None
        result = acceptance_result(manifest, expect, argv)
        scope = f" ({len(files)} acceptance file(s) of this run)" if argv else ""
        print(f"ACCEPTANCE ({expect}): {result['verdict']}{scope}")
        ok = ok and result["ok"]
    note_build(manifest, label, ok, new_run=expect == "red" and not amended)
    if amended:  # design 0091: the rewritten files were judged; the gate goes back to the whole acceptance command
        RUN_FILES.unlink(missing_ok=True)
    sibling("old_tests").forget()
    for name, line in (("GATE", gate_line(marks)), ("NOT DONE", sibling("stop_reasons").not_done(marks))):
        if line:  # the stop gate's denials, for the engines' run record; what was not done, for the report (0122)
            print(f"{name}: {line}")
    ledger_stage(label, "OK" if ok and not (fix and still_waits(manifest, label)) else "REVIEW")
    owed = ok and end and sibling("reuse").whole_owed(manifest)
    print("RESULT:", "OK" if ok else "REVIEW")
    sys.exit(0 if ok and not owed else 3)

def still_waits(manifest, label):
    """Whether a package of that wave did not finish: the fix of a sibling (design 0124) does not close it for them,
    and a relaunch starts where the ledger says."""
    ledger = ledger_read()
    return any((ledger.get(wid) or {}).get("state") in ("blocker", "error", "timeout", "stopped")
               for wid, wp in wps(manifest).items() if str(wp.get("wave")) == label)

def gate_line(marks):
    """The stop gate's denials of the closed stage: every package marked (0 included), then each zone ("AT", "QA")
    refused at least once. Empty when there is nothing to say."""
    denials = gate_denials(lambda d: None)
    count = {jid: denials.get(jid, {}).get("denials", 0) for jid, _ in marks}
    wp_ids = [jid for jid, _ in marks if WP_ID_RE.fullmatch(jid)]
    zones = [jid for jid, _ in marks if jid in ("AT", "QA") and count[jid] > 0]
    return " ".join(f"{jid}={count[jid]}" for jid in wp_ids + zones)

NO_DIFF = "(the diff of this attempt could not be recorded)\n"

def write_fix_diffs(manifest, label, attempts):
    """What each package changed in this fix attempt, as `runs/<ID>.fix-<N>.diff`: the next attempt reads it to avoid
    repeating a fix that did not work. attempts: [(ID, N)]."""
    tree_file = STATE / f"tree-{label}.txt"
    after = git_tree()
    before = tree_file.read_text(encoding="utf-8").strip() if tree_file.exists() and after else None
    table = entities(manifest)  # the test-author's (AT) diff too (design 0046)
    runs = STATE / "runs"
    runs.mkdir(parents=True, exist_ok=True)
    for jid, n in attempts:
        files = table.get(jid, {}).get("files", [])
        if not files:
            continue
        if before is None:  # a placeholder, so no file of an earlier run survives under this number
            (runs / f"{jid}.fix-{n}.diff").write_text(NO_DIFF, encoding="utf-8")
            continue
        r = subprocess.run(["git", "diff", "--no-color", "--no-ext-diff", before, after, "--", *files], cwd=ROOT,
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        text = r.stdout
        if len(text) > MAX_DIFF_BYTES:
            text = text[:MAX_DIFF_BYTES] + "\n[diff truncated]\n"
        (runs / f"{jid}.fix-{n}.diff").write_text(text or "(this attempt changed no file)\n", encoding="utf-8")

REVIEW_DIFFS = STATE / "runs" / "review"
# Design 0095 (issue 318): an added line that calls out of the process, whose failure the Spec review must weigh.
READ_CALL_RE = re.compile(
    r"^\+(?!\+\+ ).*(?:\bsubprocess\.\w|\bPopen\(|\bexec\.Command(?:Context)?\(|\bexecFile(?:Sync)?\(|\bexecSync\(|"
    r"\bspawn(?:Sync)?\(|[\"'](?:ssh|adb)[\"']|\brequests\.(?:get|post|put|delete|request)\(|\burlopen\(|"
    r"\bhttp\.(?:Get|Post|NewRequest)\w*\(|\bfetch\(|\baxios\b[.(]|\bInvoke-(?:WebRequest|RestMethod)\b|"
    r"\bStart-Process\b|\bnet\.Dial\w*\()", re.M)

def diff_base():
    """What the review diffs start from: the commit the run began from, or "HEAD" when it is not known (design 0105)."""
    import run_base  # here, not at the top: the hook loads this module on every tool call
    return run_base.commit() or "HEAD"


def write_review_diffs(manifest):
    """Design 0078 (issue 249): each package's diff against the commit the run began from (design 0105; HEAD when it
    is not known), new files included, as runs/review/<WP>.diff, and
    runs/review/index.json listing them with their line counts: the reviewers read them in parts, since a long
    `git diff` output is cut. Returns the index; without git, an empty one."""
    shutil.rmtree(REVIEW_DIFFS, ignore_errors=True)
    REVIEW_DIFFS.mkdir(parents=True, exist_ok=True)
    tree, index, base = git_tree(), [], diff_base()
    for jid, wp in sorted(wps(manifest).items()) if tree else []:
        files = [f for f in wp.get("files", []) if isinstance(f, str)]
        r = subprocess.run(["git", "diff", "--no-color", "--no-ext-diff", base, tree, "--", *files], cwd=ROOT,
                           capture_output=True, text=True, encoding="utf-8", errors="replace") if files else None
        if not r or r.returncode != 0 or not r.stdout:
            continue
        path = REVIEW_DIFFS / f"{jid}.diff"
        path.write_text(r.stdout, encoding="utf-8")
        index.append({"wp": jid, "path": path.relative_to(ROOT).as_posix(), "lines": len(r.stdout.splitlines()),
                      "reads": len(READ_CALL_RE.findall(r.stdout))})
    (REVIEW_DIFFS / "index.json").write_text(json.dumps(index, indent=2), encoding="utf-8")
    return index


# ---------- the stop gate ----------

def gate_denials(fn):
    return locked_json(GATE, fn)

def gate_reset(owners):
    """Drops the gate counters of those packages: a stage that opens gets its own denials."""
    def drop(data):
        return {k: v for k, v in data.items() if k not in owners}
    gate_denials(drop)

def own_failure(manifest, owner_id, lines):
    """The lines of a failing acceptance run that are the package's own: its files mentioned, or a criterion only it
    owns. A criterion shared with another package, or another package's failure, is nobody's reason to stop."""
    found = attribute(manifest, lines).get(owner_id)
    if not found:
        return []
    others = {a for wid, wp in wps(manifest).items() if wid != owner_id for a in wp.get("acs", [])}
    alone = [a for a in found["acs"] if a not in others]
    if not found["files"] and not alone:
        return []
    markers, owned = found["files"] + alone, path_forms.owned(manifest)
    pairs = [(raw, path_forms.whole(raw, owned)) for raw in "\n".join(lines).splitlines()]
    # The tool's own line, unless it names the file in another form: then the line with its whole path (design 0105).
    own = [raw if any(m in raw.replace("\\", "/") for m in markers) else plain
           for raw, plain in pairs if any(m in plain for m in markers)]
    return own or lines[-3:]

def unchanged_since_stage(manifest, owner_id):
    """Design 0068 (issue 237): True when the package's files are as its stage's snapshot left them (added and removed
    paths included, ignored paths and build outputs left out as check_stage does); False when unknown."""
    try:
        before = json.loads((STATE / f"snapshot-{stage_of(owner_id)}.json").read_text(encoding="utf-8"))
        after = digest()
        tracked = index_files()
    except (OSError, ValueError, subprocess.CalledProcessError):
        return False
    mine = wps(manifest).get(owner_id, {}).get("files", [])
    patterns = DEFAULT_IGNORE + manifest.get("ignore", [])
    changed = [p for p in before.keys() | after.keys() if before.get(p) != after.get(p)
               and (p in tracked or not (ignored(p, patterns) or is_build_output(p)))]
    return not [p for p in changed if any(owns(f, p) for f in mine)]

def gate_check(owner_id, status):
    """The stop gate. None lets the report through; a list of lines refuses it (the agent reads them and goes on).
    Lets through when the report is not finished, there is no acceptance command, the package used up its denials,
    the command cannot run or times out, it passes, or the failure is not the package's own. Fails open on its own
    errors: a gate that refused every report would stall a run with no cap."""
    if not isinstance(status, str) or status not in GATE_STATUSES:
        return None
    try:
        manifest = load_manifest()
        cmd = at_entity(manifest)["command"]
        if not cmd or gate_denials(lambda d: None).get(owner_id, {}).get("denials", 0) >= GATE_MAX_DENIALS:
            return None
        if unchanged_since_stage(manifest, owner_id):  # design 0068: nothing of the package changed since its stage
            return None
        stale = stale_build(manifest)
        if stale and (build_waits(manifest, owner_id) or being_built()):  # 0074: not the builder's turn yet; 0114
            return None
        if stale and stale_build(manifest):  # 0065: the tests would read an old output; twice: a build ended just now
            gate_denials(lambda d: {**d, owner_id: {"denials": d.get(owner_id, {}).get("denials", 0) + 1,
                                                    "last": [stale]}})
            return [stale]
        argv = acceptance_argv(manifest, run_files(manifest))  # the run's tests; the whole suite is verify's
        result = command_log.run_logged(manifest, "acceptance", argv or cmd, f"gate:{owner_id}", GATE_TIMEOUT_S)
        if result["code"] == 0 or result["code"] in (124, 126, 127) or result.get("rebuilt"):
            return None  # rebuilt: the flow built the output under it (design 0114)
        own = own_failure(manifest, owner_id, result["scan"])
        if not own:
            return None
        shown = [normal_failure(line) for line in own][:GATE_MAX_LINES]
        gate_denials(lambda d: {**d, owner_id: {"denials": d.get(owner_id, {}).get("denials", 0) + 1, "last": shown}})
        return shown
    except (ManifestError, OSError, ValueError) as e:
        print(f"[agentic guard] gate skipped: {type(e).__name__}: {e}", file=sys.stderr)
        return None

def zone_gate_check(owner_id, status):
    """The stop gate for the owner of a zone, the test-author ("AT") or QA: None lets the report through; a list of
    lines refuses it, because files of its zone are over the quality limits (design 0029). Lets through when the
    report is not a finished one, the owner used up its denials or the zone is within the limits. It runs the
    quality code over a baseline a person may have edited, and the hook turns an uncaught error of a zoned agent
    into a refusal with no count: so it fails open on any error at all."""
    statuses = GATE_STATUSES if isinstance(owner_id, str) and WP_ID_RE.fullmatch(owner_id) else \
        ZONE_GATE_STATUSES.get(owner_id, ())  # a package's own files too (design 0039)
    if not isinstance(status, str) or status not in statuses:
        return None
    try:
        if gate_denials(lambda d: None).get(owner_id, {}).get("denials", 0) >= GATE_MAX_DENIALS:
            return None
        shown = zone_quality_lines(load_manifest(), owner_id)[:GATE_MAX_LINES]
        if not shown:
            return None
        gate_denials(lambda d: {**d, owner_id: {"denials": d.get(owner_id, {}).get("denials", 0) + 1, "last": shown}})
        return shown
    except Exception as e:  # noqa: BLE001
        print(f"[agentic guard] gate skipped: {type(e).__name__}: {e}", file=sys.stderr)
        return None

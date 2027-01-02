"""The commands of a run: a manifest command is not run twice on the same tree (its result is replayed), and every
run, replay and step is logged with its seconds, so the result can say where the time went (design 0037).
"""
import contextlib
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import compat  # noqa: E402
from core import GATE_TIMEOUT_S, ROOT, RUN_ID, STATE, at_entity, die, load_config  # noqa: E402
from reports import clear_report  # noqa: E402
from unrun_scan import ran_any, ran_names  # noqa: E402

COMMAND_LOG = STATE / "commands.jsonl"
CACHE_DIR = STATE / "cache"
PASSED_BEFORE = STATE / "passed-before.json"  # what earlier runs verified and passed (design 0098, issue 250)
PASSED_KEPT = 300
CACHE_MAX_ENTRIES = 40  # results kept; a run's commands times its trees rarely pass it, and the oldest go first
NOT_STORED = (124, 126, 127)  # a timeout or a command that could not start says nothing about the tree
STORED_KEYS = ("code", "tail", "lines", "scan", "report")
GAP_REPORT_S = 1800  # a gap this long between flow steps is listed in timings (design 0045)
MAX_GAPS = 5
GAP_LABEL_CHARS = 60
DEFAULT_COMMAND_TIMEOUT_S = 900
DEFAULT_BASH_LIMIT_MS = 600000  # Claude Code's documented default for BASH_MAX_TIMEOUT_MS (not measured here)
BASH_MARGIN_S = 60  # what one Bash call keeps for the steps after verify (quality, open-stage review, callers)
SETTINGS_FILES = (".claude/settings.local.json", ".claude/settings.json")
NO_TIME_LEFT = "timed out after 0 s: no time left in this Bash call"
SHARED_BY = "agent"  # who waits for a run already going (design 0098): a stop gate must keep its whole time
VERIFIED_BY = ("verify", "baseline")
WAITED_OUT = "timed out waiting for the same command, already running on this tree"
# What PowerShell prints when the execution policy refuses a script; its sentence is translated, these are not (0112).
POLICY_RE = re.compile(r"\bPSSecurityException\b|\bFullyQualifiedErrorId\s*:\s*UnauthorizedAccess\b"
                       r"|\babout_Execution_Policies\b")
POLICY_REFUSED = ("PowerShell's execution policy refused a script, so the command did not complete. An agent never "
                  "changes that policy: a person allows scripts for their user (Set-ExecutionPolicy -Scope CurrentUser "
                  "RemoteSigned).")
# The user's profile is refused at every start of PowerShell, and the command runs all the same.
SCRIPT_RE = re.compile(r"[^\\/\"':]+\.ps[md]?1")
PROFILE_RE = re.compile(r"(?:microsoft\.\w+_)?profile\.ps1")
COLOUR_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
POLICY_BLOCK_LINES = 12  # what one error takes, its wrapped lines included
# A runner that counted a test did run: the text came from a test. Pester's "Container failed: 1" counts files, "Passed:
# 0" counts nothing, and a count of errors, files or a bare total may be any tool's.
TESTS_RAN_RE = re.compile(r"(?i)(?<![\w.@-])[1-9]\d*\s+(?:passed|passing|failed|failing|failures?)\b"
                          r"|\bran\s+[1-9]\d*\s+tests?\b"
                          r"|(?<!container )\b(?:tests|tests run|passed|failed|failures)\s*:\s*[1-9]"
                          r"|^\W*(?:tests|pass|fail)\s+[1-9]|^\s*(?:not )?ok\s+\d|^\s*--- (?:FAIL|PASS)\b")
RERUN_COST_S = 600  # the seconds of whole acceptance runs, by agents and gates, that validate warns at; not measured
NEAR_TIMEOUT_SHARE = 0.8  # the share of its limit a command may take before validate warns; not measured


def command_timeout_s():
    """The seconds one verify, baseline, acceptance or suite command may take: `command_timeout_s` in
    .claude/agentic.json, 900 by default. Dies on a value that is not a whole number above 0 (design 0042)."""
    value = load_config().get("command_timeout_s", DEFAULT_COMMAND_TIMEOUT_S)
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        die("command_timeout_s in .claude/agentic.json must be a whole number of seconds above 0")
    return value


def _positive_ms(value):
    """An int, or a string of digits, above 0; None for anything else."""
    if isinstance(value, bool):
        return None
    if isinstance(value, str) and value.strip().isdigit():
        value = int(value.strip())
    return value if isinstance(value, int) and value > 0 else None


def bash_limit_ms():
    """BASH_MAX_TIMEOUT_MS: the environment, else the settings files' "env" (local first), else Claude Code's
    default. A value that is not a whole number above 0 is skipped."""
    found = _positive_ms(os.environ.get("BASH_MAX_TIMEOUT_MS"))
    for rel in SETTINGS_FILES:
        if found is not None:
            break
        try:
            env = json.loads((ROOT / rel).read_text(encoding="utf-8")).get("env") or {}
        except (OSError, ValueError, AttributeError):
            continue
        found = _positive_ms(env.get("BASH_MAX_TIMEOUT_MS")) if isinstance(env, dict) else None
    return found if found is not None else DEFAULT_BASH_LIMIT_MS


def budget_s():
    """The seconds the flow's commands may spend in one Bash call, at least 1."""
    return max(bash_limit_ms() // 1000 - BASH_MARGIN_S, 1)


def timeout_for(spent_s):
    """The timeout of the next command after `spent_s` seconds of this Bash call; 0 or less: no time left."""
    return min(command_timeout_s(), budget_s() - int(spent_s))


def timeout_warnings():
    """One warning when command_timeout_s does not fit in one Bash call, else []."""
    limit, budget = command_timeout_s(), budget_s()
    if limit <= budget:
        return []
    return [f"command_timeout_s is {limit} s but one Bash call of the flow has {budget} s (BASH_MAX_TIMEOUT_MS "
            f"{bash_limit_ms()} ms minus {BASH_MARGIN_S} s): commands are cut at {budget} s; raise "
            "BASH_MAX_TIMEOUT_MS in .claude/settings.json"]


def suite_time_warnings():
    """Design 0066 (issue 228): one warning per (command, limit) of the last run's log whose longest timed run took at
    least NEAR_TIMEOUT_SHARE of the limit it was cut at (the gate's for a gate's run), before the next run starts."""
    normal = min(command_timeout_s(), budget_s())
    longest = {}
    for line in _lines():
        seconds, command = line.get("seconds"), line.get("command")
        if not isinstance(command, str) or isinstance(seconds, bool) or not isinstance(seconds, (int, float)):
            continue
        by = line.get("by") if isinstance(line.get("by"), str) else ""
        key = (command, GATE_TIMEOUT_S if by.startswith("gate:") else normal)
        if key not in longest or seconds > longest[key][0]:
            longest[key] = (seconds, by)
    return [f"{command} took {round(seconds)} s in the last run ({by}), {round(100 * seconds / limit)} % of its "
            f"{limit} s limit: raise command_timeout_s in .claude/agentic.json, or scope the suite "
            "(acceptance.files_command, scoped_tests)"
            for (command, limit), (seconds, by) in longest.items() if seconds >= NEAR_TIMEOUT_SHARE * limit]


def rerun_warnings(manifest):
    """Design 0098 (issue 328): one warning when agents and the stop gate ran the whole acceptance command, twice or
    more and for RERUN_COST_S or more, in the last run, and the manifest does not scope it."""
    acceptance = at_entity(manifest)
    argv = _argv(acceptance["command"]) if acceptance["command"] and not acceptance.get("files_command") else None
    if not argv:
        return []
    runs = [x["seconds"] for x in _lines() if x.get("command") == display(argv) and not x.get("cached")
            and isinstance(x.get("seconds"), (int, float)) and not isinstance(x["seconds"], bool)
            and str(x.get("by")).startswith((SHARED_BY, "gate:"))]
    if len(runs) < 2 or sum(runs) < RERUN_COST_S:
        return []
    return [f"agents and the stop gate ran the whole acceptance command {len(runs)} times in the last run, "
            f"{round(sum(runs))} s in all (parallel runs overlap): declare acceptance.files_command, so each runs only "
            "this run's acceptance files"]


def tree_key():
    """The identity of the repository's content: the files a stage snapshot hashes (no state folder, no declared
    report). None when they cannot be listed (not a git repo): then nothing is cached."""
    import stage  # here, not above: stage imports verification, which imports this module
    try:
        files = stage.digest()
    except (subprocess.CalledProcessError, OSError):
        return None
    return key_of(files)


def key_of(files):
    """tree_key's hash, of a {path: sha1}."""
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


def cache_off():
    return os.environ.get("AGENTIC_NO_CACHE") == "1"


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
        kept = sorted(CACHE_DIR.glob(f"*{entry.suffix}"), key=lambda p: p.stat().st_mtime)
        for old in kept[:-CACHE_MAX_ENTRIES]:
            old.unlink(missing_ok=True)
    except OSError:
        pass  # a cache that cannot be written costs a rerun, never the command's result


def _append(line):
    try:
        STATE.mkdir(parents=True, exist_ok=True)
        with open(COMMAND_LOG, "a", encoding="utf-8") as fh, compat.locked(fh):
            fh.write(json.dumps(dict({"at": time.time()}, **line), ensure_ascii=False) + "\n")  # 0045: its time
    except OSError:
        pass


def _outputs_now(manifest):
    """The signature of acceptance's build output, which git ignores and the tree's key misses; None with none declared
    (design 0114)."""
    if not (manifest.get("acceptance") or {}).get("build"):
        return None
    import build_output
    return build_output.signature(manifest)


def _replayable(entry, replay_failure, outputs):
    """The stored result this caller may be given, or None. A failure may come from load, the environment or a change
    the key misses: it is run again, unless the caller asks for it (design 0069). Only over the build output it left."""
    hit = _stored(entry)
    return hit if hit is not None and (hit["code"] == 0 or replay_failure) and hit.get("outputs") == outputs else None


@contextlib.contextmanager
def _turn(entry, seconds):
    """The lock of the runs of `entry` for the block: True with it, False when another run kept it for `seconds`, None
    when there are no locks here. An error while releasing it costs nothing: closing the file releases it too."""
    fh = lock = taken = None
    try:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        fh = open(entry.with_suffix(".lock"), "a+", encoding="utf-8")
        waiting = compat.locked_within(fh, seconds)
        taken = waiting.__enter__()
        lock = waiting
    except OSError:
        pass  # no locks here: the caller runs by itself
    try:
        yield taken
    finally:
        with contextlib.suppress(OSError):
            if lock:
                lock.__exit__(None, None, None)
        if fh:
            fh.close()


def run_logged(manifest, key, cmd, by, timeout=None, replay_failure=False):
    """Runs a manifest command, or replays its result when it already ran on this tree. `key` is its report key.
    A stored failure is replayed only with replay_failure (design 0069: the red close of an acceptance stage).
    An agent that asks while the same command is already running on this tree waits for that run and takes its result
    (design 0098). timeout None: timeout_for(0); 0 or less: 124 without running. Returns {"code", "tail", "lines",
    "scan", "report", "names", "seconds", "cached"}, and "waited" when it was shared; names: every test its report holds
    (design 0097), or None."""
    timeout = timeout_for(0) if timeout is None else timeout
    if timeout <= 0:
        return _cut(NO_TIME_LEFT)
    argv = _argv(cmd)
    tree = tree_key()
    cached = argv is not None and tree is not None and not cache_off()
    entry = _entry(key, argv, tree) if cached else None
    line = {"command": display(argv) if argv is not None else str(cmd), "tree": tree, "by": by}
    hit = _replayable(entry, replay_failure, _outputs_now(manifest)) if entry else None
    if hit is not None:
        _append({**line, "seconds": 0.0, "exit": hit["code"], "cached": True})
        return dict(hit, seconds=0.0, cached=True)
    if by == "baseline" and entry and _stored(entry) is None:  # design 0123: only a baseline takes an earlier run's
        import reuse
        found = reuse.earlier_pass(manifest, key, argv)
        if found:
            _append({**line, "seconds": 0.0, "exit": 0, "cached": True, "earlier": found["earlier"]})
            return found
    if entry and not replay_failure:
        import kept_green
        asked = time.monotonic()
        found = kept_green.held(manifest, key, argv, by, timeout)
        if found:
            _append({**line, "seconds": 0.0, "exit": 0, "cached": True, "kept": found["kept"]})
            return found
        timeout = round(timeout - (time.monotonic() - asked))  # the tests that read a document may have run
        if timeout < 1:
            return _cut(NO_TIME_LEFT)

    def run(seconds, last=None):
        return _run_once(manifest, key, cmd, seconds, entry, last, line)

    if entry is None:
        return run(timeout)
    asked, start = time.time(), time.monotonic()
    with _turn(entry, 0) as mine:
        if mine or mine is None or by != SHARED_BY:
            return run(timeout, entry.with_suffix(".last") if mine else None)
    with _turn(entry, _patience(line["command"], timeout)) as mine:
        waited = time.monotonic() - start
        shared = _shared(manifest, entry, asked, replay_failure) if mine else None
        left = round(timeout - waited)
        if shared is None and left >= 1:
            return run(left, entry.with_suffix(".last") if mine else None)
        shared = dict(shared or _cut(WAITED_OUT), seconds=0.0, cached=True, waited=round(waited, 1))
        _append({**line, "seconds": 0.0, "exit": shared["code"], "cached": True, "shared": True,
                 "waited": shared["waited"]})
        return shared


def _patience(command, timeout):
    """How long an agent waits for a run already going. When the command's longest run in this log fits twice in the
    timeout, it keeps that time, so its own run still fits if the other one hangs; else it waits the whole timeout."""
    took = [x["seconds"] for x in _lines() if x.get("command") == command and not x.get("cached")
            and x.get("exit") not in NOT_STORED and isinstance(x.get("seconds"), (int, float))]
    return timeout - max(took) if took and 2 * max(took) <= timeout else timeout


def _cut(why):
    """The result of a command that did not run for lack of time."""
    return {"code": 124, "tail": [why], "lines": [], "scan": [], "report": None, "names": None, "seconds": 0.0,
            "cached": False}


def _shared(manifest, entry, asked, replay_failure):
    """What an agent that waited takes: the run that ended after it asked, a failure too, or a pass stored meanwhile."""
    last = _stored(entry.with_suffix(".last"))
    ended = last.pop("ended", None) if last else None
    if isinstance(ended, (int, float)) and ended >= asked:
        return last
    return _replayable(entry, replay_failure, _outputs_now(manifest))


def _refusals(lines):
    """How many of the policy's marks speak of something other than the user's profile, or what the profile loads."""
    start, found = 0, 0
    for i, line in enumerate(lines):
        if "FullyQualifiedErrorId" in line:  # Windows PowerShell's error, whole: its position names who loaded it
            block = lines[max(start, i + 1 - POLICY_BLOCK_LINES):i + 1]
            found += any(map(POLICY_RE.search, block)) and not any(map(PROFILE_RE.fullmatch, _scripts(block)))
            start = i + 1
    for i in (i for i in range(start, len(lines)) if POLICY_RE.search(lines[i])):  # PowerShell 7: one line each
        named = _scripts(lines[max(start, i + 1 - POLICY_BLOCK_LINES):i + 1])
        found += not (named and PROFILE_RE.fullmatch(named[-1]))
    return found


def _scripts(lines):
    """The scripts and modules those lines name, in order; a path may be wrapped."""
    return SCRIPT_RE.findall(re.sub(r"\s+", "", "".join(lines)).lower())


def policy_refused(code, lines, reported):
    """Design 0112 (issue 336): the command failed because PowerShell would not run a script. Not when its report holds
    a test (`reported`) or its output counts one: the runner ran."""
    lines = [COLOUR_RE.sub("", str(line)) for line in lines]
    return code not in (0, *NOT_STORED) and not reported and _refusals(lines) > 0 \
        and not any(map(TESTS_RAN_RE.search, lines))


def _run_once(manifest, key, cmd, timeout, entry, last, line):
    """Runs the command, keeps its result (in `last` for the callers that wait, whatever the tree did meanwhile; in the
    cache when the tree stood still) and logs it."""
    import reuse
    import security_scan
    import verification
    clear_report(manifest, key)
    lines, start, argv = [], time.time(), _argv(cmd)
    passed = reuse.pass_now(manifest, key)
    code, tail = verification.run_command(cmd, timeout=timeout, scan=lines)
    ended, seconds = time.time(), round(verification.last_seconds, 2)
    scan, report = verification.scan_lines(manifest, key, lines)
    result = {"code": code, "tail": tail, "lines": lines, "scan": scan, "report": report,
              "names": ran_names(manifest, key), "ran": reuse.tests_ran(manifest, key, lines)}
    if policy_refused(code, lines, ran_any(manifest, key)):  # it blames nobody, as one that never started
        code = 126
        result.update(code=code, tail=[*tail, POLICY_REFUSED], scan=[])
    if key == "security":  # its text may print the secret: only what it names is kept (design 0118)
        kept = {k: security_scan.facts(result[k]) for k in ("lines", "scan")}
        said = map(security_scan.environment, [*result["tail"], *result["scan"]])
        why = [x for x in said if x]
        result.update(kept, tail=[x for x in result["tail"] if x == POLICY_REFUSED] or [*kept["scan"][-7:], *why[:1]])
    result.update(_build_marks(manifest, key, start))
    if last and code != 124:  # cut at its own limit, which may be shorter than a waiting caller's
        _store(last, dict(result, ended=ended))
    if entry and code not in NOT_STORED and "rebuilt" not in result and tree_key() == line["tree"]:  # its own tree
        _store(entry, result)
        if code == 0:
            reuse.note_green(manifest, key, argv, line["by"], line["tree"], dict(result, seconds=seconds))
    if code:
        reuse.forget_green(manifest, key, passed)
    before = {"passed_before": True} if line["by"] in VERIFIED_BY and _passed_key(line) in _passed_before() else {}
    _append({**line, "seconds": seconds, "exit": code, "cached": False, **before})
    return dict(result, seconds=seconds, cached=False)


def _build_marks(manifest, key, start):
    """What a result says of acceptance's build output (design 0114): the one it ended with and, when the flow built it
    while the command ran, `rebuilt`: it may have read half of one. {} with none declared."""
    outputs = _outputs_now(manifest)
    if outputs is None:
        return {}
    import build_output
    return {"outputs": outputs, **({"rebuilt": True} if key != "build" and build_output.ran_since(start) else {})}


def run_fresh(manifest, key, cmd, by, timeout):
    """Runs a manifest command for real: neither replayed, nor stored, nor shared; logged as any run."""
    argv = _argv(cmd)
    line = {"command": display(argv) if argv is not None else str(cmd), "tree": tree_key(), "by": by}
    return _run_once(manifest, key, cmd, timeout, None, None, line) if timeout > 0 else _cut(NO_TIME_LEFT)


# ---------- what an earlier run had already verified (design 0098, issue 250): measured, never reused ----------

def _passed_key(line):
    return hashlib.sha256(f"{line['command']}\0{line['tree']}".encode("utf-8")).hexdigest()


def _passed_before():
    """The keys of PASSED_BEFORE, oldest first; [] when it is missing or broken."""
    try:
        found = json.loads(PASSED_BEFORE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return found if isinstance(found, list) and all(isinstance(k, str) for k in found) else []


def _keep_passed():
    """Before a run empties the log: adds the verify and baseline commands that passed in the one that ends."""
    lines = _lines()
    if not lines and not PASSED_BEFORE.exists():
        return
    passed = [_passed_key(x) for x in lines if x.get("by") in VERIFIED_BY and x.get("exit") == 0 and x.get("tree")
              and isinstance(x.get("command"), str)]
    keys = list(dict.fromkeys(reversed(_passed_before() + passed)))[:PASSED_KEPT]
    with contextlib.suppress(OSError):
        PASSED_BEFORE.write_text(json.dumps(keys[::-1]), encoding="utf-8")


def log_raw(argv, owner):
    """A manifest command an agent ran by itself: counted, with the tree it ran on, but not timed."""
    _append({"command": display(argv), "tree": tree_key(), "seconds": None, "exit": None, "cached": False,
             "by": f"raw:{owner}"})


def log_partial(argv, files):
    """A whole command that a green of this run and its changed test files stood for (design 0123)."""
    _append({"command": display(argv), "tree": tree_key(), "seconds": 0.0, "exit": 0, "cached": True, "by": SHARED_BY,
             "partial": files})


def log_step(step, seconds):
    _append({"step": step, "seconds": round(seconds, 2)})


def ran_step(step):
    """Whether this run has run that step of the flow."""
    return any(line.get("step") == step for line in _lines())


def reset():
    """A run starts with no log and no cache. Of an earlier run only its greens are left, for a baseline (reuse)."""
    _keep_passed()
    try:
        COMMAND_LOG.unlink(missing_ok=True)
    except OSError:
        pass
    shutil.rmtree(CACHE_DIR, ignore_errors=True)
    from outputs import OUTPUTS_DIR
    shutil.rmtree(STATE.parent.parent / OUTPUTS_DIR, ignore_errors=True)  # the outputs a run's agents saw cut
    try:  # design 0068: the run's acceptance files survive a plan revised during the run
        STATE.mkdir(parents=True, exist_ok=True)
        RUN_ID.write_text(uuid.uuid4().hex, encoding="utf-8")
    except OSError:
        pass


def run_id():
    """Design 0068 (issue 237): the current run's id, or None when no run wrote one or it cannot be read."""
    try:
        value = RUN_ID.read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return value or None


def log_output(state_dir, owner, event, lines, chars, kept_chars, cut):
    """One Bash output of an agent the outputs hook cut (or, a failure, only counted), in that root's log."""
    line = {"output": owner, "event": event, "lines": lines, "chars": chars, "kept_chars": kept_chars, "cut": cut}
    try:
        Path(state_dir).mkdir(parents=True, exist_ok=True)
        with open(Path(state_dir) / COMMAND_LOG.name, "a", encoding="utf-8") as fh, compat.locked(fh):
            fh.write(json.dumps(line, ensure_ascii=False) + "\n")
    except OSError:
        pass


VERIFY_HEAD_FILE = STATE / "verify-head.json"  # design 0080: the phases of `verify --no-acceptance`, for the next call


def save_verify_head(phases):
    STATE.mkdir(parents=True, exist_ok=True)
    VERIFY_HEAD_FILE.write_text(json.dumps({"tree": tree_key(), "phases": phases}), encoding="utf-8")


def verify_head():
    """The phases `verify --no-acceptance` saved, when they are of the current tree; None otherwise."""
    try:
        head = json.loads(VERIFY_HEAD_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    tree = tree_key()
    fresh = isinstance(head, dict) and tree is not None and head.get("tree") == tree
    return head["phases"] if fresh and isinstance(head.get("phases"), list) else None


def verify_share_warnings(manifest):
    """Design 0080 (issue 261): one warning when the last run's verify phases other than acceptance, each at its
    longest, took NEAR_TIMEOUT_SHARE or more of one Bash call, which they share."""
    acceptance = " ".join(str((manifest.get("acceptance") or {}).get("command") or "").split())
    longest = {}
    for line in _lines():
        seconds, command = line.get("seconds"), line.get("command")
        if line.get("by") != "verify" or not isinstance(command, str) or isinstance(seconds, bool) \
                or not isinstance(seconds, (int, float)) or " ".join(command.split()) == acceptance:
            continue
        longest[command] = max(seconds, longest.get(command, 0))
    total, budget = round(sum(longest.values())), budget_s()
    if total < NEAR_TIMEOUT_SHARE * budget:
        return []
    return [f"verify's phases other than acceptance took {total} s in the last run, {round(100 * total / budget)} % "
            f"of one Bash call ({budget} s): raise BASH_MAX_TIMEOUT_MS in .claude/settings.json, or scope the suite "
            "(scoped_tests)"]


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


def verified():
    """Whether this run has verified already: its log, which each run starts again, has a command of a verification."""
    return any(line.get("by") == "verify" for line in _lines())


def _by_seconds(rows):
    return sorted(rows, key=lambda r: -r["seconds"])


def timings():
    """The run result's "timings": seconds per step and per command, replays, `repeats`, the executions beyond
    the first that a command had on one tree, and `callers`, how many executions each caller started."""
    steps, commands, trees = {}, {}, {}
    lines = _lines()
    for line in lines:
        seconds = line.get("seconds") if isinstance(line.get("seconds"), (int, float)) else 0.0
        if isinstance(line.get("step"), str):
            row = steps.setdefault(line["step"], {"step": line["step"], "runs": 0, "seconds": 0.0})
            row["runs"] += 1
        elif isinstance(line.get("command"), str):
            row = commands.setdefault(line["command"], {"command": line["command"], "runs": 0, "cached": 0,
                                                         "seconds": 0.0, "repeats": 0, "callers": {}})
            row["cached" if line.get("cached") else "runs"] += 1
            if not line.get("cached"):
                by = str(line.get("by") or "unknown")
                row["callers"][by] = row["callers"].get(by, 0) + 1
            if not line.get("cached") and line.get("tree"):
                seen = trees.setdefault((line["command"], line["tree"]), 0)
                row["repeats"] += 1 if seen else 0
                trees[(line["command"], line["tree"])] = seen + 1
        else:
            continue
        row["seconds"] = round(row["seconds"] + seconds, 2)
    total = round(float(sum(s["seconds"] for s in steps.values())), 2)
    result = {"seconds": total, "steps": _by_seconds(steps.values()), "commands": _by_seconds(commands.values())}
    gaps = _gaps(lines)
    result = dict(result, gaps=gaps) if gaps else result
    shared = [x for x in lines if x.get("shared")]
    if shared:
        waited = round(sum(x["waited"] for x in shared if isinstance(x.get("waited"), (int, float))), 1)
        result["shared"] = {"runs": len(shared), "waited": waited}
    partial = [x["partial"] for x in lines if isinstance(x.get("partial"), int)]
    if partial:
        result["partial"] = {"runs": len(partial), "files": sum(partial)}
    earlier = [x["earlier"] for x in lines if isinstance(x.get("earlier"), (int, float))]
    if earlier:
        result["earlier"] = {"runs": len(earlier), "seconds": round(sum(earlier), 2)}
    kept = [x["kept"] for x in lines if isinstance(x.get("kept"), (int, float))]
    if kept:
        result["kept"] = {"runs": len(kept), "seconds": round(sum(kept), 2)}
    if PASSED_BEFORE.exists():
        again = [x for x in lines if x.get("passed_before")]
        result["passed_before"] = {
            "runs": len(again), "seconds": round(sum(x.get("seconds") or 0.0 for x in again), 2),
            "failed_now": sum(x.get("exit") not in (0, *NOT_STORED) for x in again)}
    cuts = _outputs(lines)
    return dict(result, outputs=cuts) if cuts else result


def _label(line):
    return line.get("step") or str(line.get("command") or "")[:GAP_LABEL_CHARS]


def _gaps(lines):
    """Design 0045: the gaps of GAP_REPORT_S or more between one logged line's end and the next one's start, largest
    first, with their clock times. A long agent turn and a sleeping computer both leave one; the result does not say
    which."""
    timed = [x for x in lines if isinstance(x.get("at"), (int, float)) and (x.get("step") or x.get("command"))]
    found = []
    for before, after in zip(timed, timed[1:]):
        seconds = after.get("seconds") if isinstance(after.get("seconds"), (int, float)) else 0.0
        gap = after["at"] - seconds - before["at"]
        if gap >= GAP_REPORT_S:
            found.append({"minutes": int(gap // 60), "from": time.strftime("%H:%M", time.localtime(before["at"])),
                          "to": time.strftime("%H:%M", time.localtime(after["at"] - seconds)),
                          "after": _label(before), "before": _label(after)})
    return sorted(found, key=lambda g: -g["minutes"])[:MAX_GAPS]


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

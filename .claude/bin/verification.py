"""Verification: manifest commands run without a shell, the acceptance check, the baseline and verify phases with their
failure attribution, and the clean-code ratchet (quality.py) as a command and as a phase.
"""
import copy
import json
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import command_log  # noqa: E402
import old_tests  # noqa: E402
import security_scan  # noqa: E402
import path_forms  # noqa: E402
import compat  # noqa: E402  - the operating-system layer, next to this file
from reports import (  # noqa: E402
    AT_ONLY_RE, MESSAGE_FORM, failed_tests, failure_positions, failure_text, known_lines, last_lines, positions_in,
    report_path
)
from scoping import run_tests_suspected, scope_argv as _scope_argv, scope_of, scoped_selection  # noqa: E402, F401
from unrun_scan import unrun_tests  # noqa: E402
from core import (  # noqa: E402
    BASELINE, ENTRY, FILES_TOKEN, QUALITY_BASELINE, ROOT, STATE, VERIFY_PHASES, at_entity, at_opened, child_env, die,
    is_flow_repo, TEST_PATH_RE, ledger_stage, load_config, owns, qa_entity, sibling, source_files, symbol_re, wps
)

# A phase that already failed at baseline is compared failure by failure: the lines that name a failure, without the
# durations that change from run to run. A line not seen at baseline is a regression.
FAILURE_LINE_RE = re.compile(r"(?i)\b(?:fail(?:ed|ure|ures|ing|s)?|errors?)\b|[✕✗×❌]|^\s*\[-\]")  # [-]: Pester

# A runner's summary counts every test: a cycle that adds passing tests changes "10 passed" or "Passed: 10" beside an
# old failure. The counts read as N, so the summary only changes when the words do; the new failure names itself.
COUNT_WORDS = r"(?:tests?|passed|passing|failed|failing|failures?|errors?|skipped|pending|todo|total|inconclusive" \
              r"|xfailed|xpassed|warnings?|deselected)"
COUNT_AFTER_RE = re.compile(r"(?i)\b\d+(?=\s+(?:tests?\s+)?" + COUNT_WORDS + r"\b)")
# "Passed: 10" only with a summary's words: "Error: 404" and "Error: 500" are two failures.
COUNT_BEFORE_RE = re.compile(r"(?i)(\b(?:tests|passed|failed|failures|errors|skipped|pending|inconclusive|notrun|total)"
                             r"\s*:\s*)\d+\b")

# A line that marks a passing test (pytest -v, Pester, jest, go). Attribution skips it: a passing test's name says
# nothing about who broke something. A line FAILURE_LINE_RE matches is kept even when this matches too.
PASS_LINE_RE = re.compile(r"\bPASSED\b|^\s*\[\+\]|[✓✔√]|^\s*--- PASS\b|^ok\s")

# Pester's block headers name a test, not a result: without a report, one is kept only when a failure follows it in
# its block. A summary ("Tests Passed: 2, Failed: 1") names no test: it keeps no header and closes every block.
HEADER_LINE_RE = re.compile(r"^\s*(?:Describing|Context)\s+\S")
PESTER_FAILED_RE = re.compile(r"^\s*\[-\]")
MAX_FAILING_LINES = 10  # as new_failures
SUSPECT_MAX_LINES = 20  # the failing lines a suspect package is shown as its own (issue 157)
MAX_POSITION_LINES = 40  # file positions added to a report's scan (design 0070)
DURATION_RE = re.compile(r"\(?\b\d+(?:\.\d+)?\s?(?:ms|s|sec|secs|seconds)\b\)?|\b0x[0-9a-fA-F]+\b")  # and addresses
MAX_TAIL_LINE = 300  # a failure line can be thousands of characters long; the JSON report keeps it short

# ---------- commands and acceptance ----------

ORPHAN_GRACE_S = 5  # how long the output may stay open after the command ended (and after each attempt to end it)
ORPHAN_NOTE = "the command ended, but a process it started kept its output open; "
last_seconds = 0.0  # how long the last run_command took

def run_command(cmd, timeout=None, scan=None):
    """Runs a manifest command (a string, or a list of arguments) without a shell. Returns (code, last lines of
    output). With a list in `scan`, `last_lines` are appended to it, to find the packages a failure mentions. One that
    ended while a process it started holds the output is not waited for: its exit code comes, and a line says so."""
    global last_seconds
    start = time.monotonic()
    try:
        return _run(cmd, command_log.timeout_for(0) if timeout is None else timeout, scan)
    finally:
        last_seconds = time.monotonic() - start

def _run(cmd, timeout, scan):
    try:
        argv = list(cmd) if isinstance(cmd, (list, tuple)) else compat.split(cmd)
        # Its own process group: on timeout the whole tree is ended (`npm test` would otherwise leave `vitest` running).
        proc = subprocess.Popen(compat.resolve(argv), cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                stdin=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace",
                                env=child_env(load_config(), CLAUDE_PROJECT_DIR=str(ROOT)), **compat.group_kwargs())
    except FileNotFoundError:
        return 127, [f"command not found: {cmd}"]
    except (OSError, ValueError) as e:  # not executable, or quotes that do not close
        return 126, [f"the command cannot be run: {cmd} ({e})"]
    out, err = [], []
    readers = [threading.Thread(target=_drain, args=pair, daemon=True)
               for pair in ((proc.stdout, out), (proc.stderr, err))]
    for reader in readers:
        reader.start()
    try:
        proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        _end_tree(proc, readers)
        return 124, [f"timed out after {timeout} s"]
    note = [] if _joined(readers) else [_end_leftovers(proc, readers)]
    seen, tail = last_lines("".join(out), "".join(err))
    if scan is not None:
        scan.extend(seen)
    return proc.returncode, [line[:MAX_TAIL_LINE] for line in tail] + note

def _drain(pipe, sink):
    """Reads a pipe line by line, so what was printed is kept even if the pipe never closes."""
    try:
        for line in pipe:
            sink.append(line)
    except (OSError, ValueError):
        pass

def _joined(readers, grace=ORPHAN_GRACE_S):
    """True when the output closed within the grace."""
    deadline = time.monotonic() + grace
    for reader in readers:
        reader.join(max(deadline - time.monotonic(), 0))
    return not any(reader.is_alive() for reader in readers)

def _kill_group(proc):
    if not compat.IS_WINDOWS:
        import signal
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except OSError:
            pass

def _end_tree(proc, readers):
    """A command over its time: the request to end, then the kill; never an unbounded wait."""
    compat.kill_tree(proc.pid)
    try:
        proc.wait(timeout=ORPHAN_GRACE_S)
    except subprocess.TimeoutExpired:
        _kill_group(proc)
    _joined(readers)

def _end_leftovers(proc, readers):
    """The command ended and something it started still holds its output. Outside Windows the process group
    outlives its leader and is ended; on Windows the leftovers cannot be reached through the ended command's PID."""
    if compat.IS_WINDOWS:
        return ORPHAN_NOTE + "it may still be running"
    compat.kill_tree(proc.pid)
    if not _joined(readers):
        _kill_group(proc)
        _joined(readers)
    return ORPHAN_NOTE + "it was ended"

TESTS_TOKEN = "{tests}"

def retry_flaky(manifest, phase, started):
    """The phase after one retry of its failing tests (design 0051, issue 168), or unchanged: only when the manifest
    declares `retry`, the phase failed, its report was read and every failing test's name matches retry["pattern"].
    A retry that exits 0 marks the phase passed and `flaky`, so the pass stays visible."""
    retry = manifest.get("retry")
    if not isinstance(retry, dict) or phase.get("passed") or phase.get("report") != "read":
        return phase
    rel = report_path(manifest, phase["name"])
    names = [t["name"] for t in (failed_tests(ROOT / rel) if rel else None) or [] if t.get("name")]
    try:
        rx = re.compile(retry["pattern"]) if "pattern" in retry else None
        template = compat.split(retry["command"])
    except (KeyError, TypeError, ValueError, re.error):
        return phase
    if not names or not (all(rx.search(n) for n in names) if rx else unowned(manifest, rel, phase)):
        return phase
    argv = []
    for token in template:
        argv += names if token == TESTS_TOKEN else [token]
    code, tail = run_command(argv, timeout=command_log.timeout_for(time.monotonic() - started))
    tail = security_scan.facts(tail) if phase["name"] == SECURITY_PHASE else tail
    phase = dict(phase, retry={"tests": names, "exit": code, "tail": tail})
    passed = dict(phase, passed=True, flaky=names, status="ok")
    return (dict(passed, verdict="GREEN") if "verdict" in phase else passed) if code == 0 else phase

def unowned(manifest, rel, phase):
    """Design 0076 (issue 241): no package owns any failing test: its name, file and message in the report, and the
    phase's failing lines with their positions."""
    tests = failed_tests(ROOT / rel) or []
    lines = [str(t.get(k) or "") for t in tests for k in ("name", "file", "message")] + list(phase.get("_scan") or [])
    return not attribute(manifest, lines)

def acceptance_argv(manifest, files):
    """The scoped acceptance command for those files, or None: no files_command in the manifest, or no files."""
    template = at_entity(manifest).get("files_command")
    return _scope_argv(template, files) if template and files else None

REST = "verify-rest"  # who runs the phases a stopped run left out (verify_rest)

def acceptance_result(manifest, expect, argv=None, by="acceptance", timeout=None):
    """Runs the acceptance command (argv: the scoped one). red: it must fail (wave 0); green: it must pass. Returns
    run_logged's result plus "ok", "verdict" and "display" (the command as run)."""
    cmd = at_entity(manifest)["command"]
    if not cmd:
        die("The manifest has no 'acceptance' section.")
    result = command_log.run_logged(manifest, "acceptance", argv or cmd, by, timeout, replay_failure=expect == "red")
    code = result["code"]
    if code in (124, 126, 127):
        ok, verdict = False, "ERROR: the command could not be run; that counts as neither red nor green"
        if command_log.POLICY_REFUSED in result["tail"]:
            verdict += ": " + command_log.POLICY_REFUSED
    elif expect == "red":
        ok = code != 0
        verdict = "RED, as it should be before the code" if ok else "ALREADY PASS WITHOUT CODE: the tests prove nothing"
    else:
        ok = code == 0
        verdict = "GREEN" if ok else "STILL FAILING"
    if by != REST:  # `verify --rest` only informs
        ledger_stage(f"acceptance ({expect})", "OK" if ok else "REVIEW")
    return dict(result, ok=ok, verdict=verdict, display=command_log.display(argv) if argv else cmd)

def acceptance_check(manifest, expect, quiet=False, scan=None):
    """The whole acceptance command against what is expected. Returns (ok, verdict)."""
    result = acceptance_result(manifest, expect)
    if scan is not None:
        scan.extend(result["lines"])
    if not quiet:
        print(f"$ {result['display']}  ->  exit {result['code']}")
        for line in result["tail"]:
            print("  " + line)
    return result["ok"], result["verdict"]

def acceptance(manifest, expect):
    ok, verdict = acceptance_check(manifest, expect)
    print(f"ACCEPTANCE: {verdict}")
    print("RESULT:", "OK" if ok else "REVIEW")
    sys.exit(0 if ok else 3)


# ---------- the clean-code ratchet (quality.py) ----------

def quality_module():
    return sibling("quality")

def quality_state():
    """The quality baseline; None when missing or foreign (copied from the template into another repo);
    {"unreadable": True} when it is not a JSON object."""
    path = ROOT / QUALITY_BASELINE
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"unreadable": True}
    if not isinstance(data, dict):
        return {"unreadable": True}
    if data.get("flow_repo") is True and not is_flow_repo(ROOT):
        return None
    return data

def quality_files(state=None):
    """The code files the ratchet measures. The flow's own scripts only count in the flow's repo: in a project they
    are installed code, not the project's to keep clean."""
    files = [f for f in source_files() if symbol_re(f) is not None and not quality_module().unseen(state, f)]
    if is_flow_repo(ROOT):
        own = [(".claude/bin", "*.py"), (".claude/workflows", "*.js")]
        files += [p.relative_to(ROOT).as_posix() for folder, pattern in own for p in (ROOT / folder).glob(pattern)]
    exclude = (state or {}).get("exclude") or []
    return sorted({f for f in files if not quality_module().excluded(f, exclude)})

def quality_measure(state=None):
    q = quality_module()
    return q.measure(ROOT, quality_files(state), q.limits_of(state))

def quality_check(state):
    """(ok, output lines, summary): each violation followed by its detail line."""
    if state.get("unreadable"):
        line = f"FAIL quality baseline unreadable: {QUALITY_BASELINE}"
        return False, [line], {"ok": False, "files": 0, "functions": 0, "violations": 1, "improvable": []}
    current = quality_measure(state)
    result = quality_module().check(state, current)
    lines = [row for pair in zip(result["violations"], result["details"]) for row in pair]
    summary = {"ok": result["ok"], "files": len(current["files"]), "functions": len(current["functions"]),
               "violations": len(result["violations"]), "improvable": result["improvable"]}
    return result["ok"], lines, summary

def quality_phase():
    """The `quality` phase of baseline and verify, run in this process; None without a baseline."""
    state = quality_state()
    if state is None:
        return None
    ok, lines, _ = quality_check(state)
    return {"name": "quality", "command": "agentic.py quality", "exit": 0 if ok else 3, "passed": ok,
            "tail": [row[:MAX_TAIL_LINE] for row in lines[-8:]], "_scan": lines[-200:]}

def write_quality_baseline(data):
    (ROOT / QUALITY_BASELINE).write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

def quality_init(state):
    if state is not None and not state.get("unreadable"):
        print(f"{QUALITY_BASELINE} already exists: lower it with --update, or edit it by hand.", file=sys.stderr)
        return 1
    data = quality_module().initial(quality_measure(), None, is_flow_repo(ROOT))
    write_quality_baseline(data)
    print(json.dumps({"ok": True, "created": QUALITY_BASELINE, "functions": len(data["functions"]),
                      "files": len(data["files"])}))
    return 0

def quality(args):
    """quality [--init | --update]: the ratchet's check (exit 0 or 3), its creation, or its lowering."""
    if args not in ([], ["--init"], ["--update"]):
        die("Uso: quality [--init | --update]")
    state = quality_state()
    if args == ["--init"]:
        return quality_init(state)
    if state is None and not args:
        print(json.dumps({"ok": True, "skipped": "no quality baseline: run agentic.py quality --init"}))
        return 0
    if args == ["--update"]:
        if state is None or state.get("unreadable"):
            print(f"{QUALITY_BASELINE} is missing or unreadable: create it with --init.", file=sys.stderr)
            return 1
        state, said = quality_module().with_versioned(state, quality_measure)
        if said:
            print(said)
        write_quality_baseline(quality_module().tighten(state, quality_measure(state)))
        state = quality_state()
    ok, lines, summary = quality_check(state)
    for row in lines:
        print(row)
    print(json.dumps(summary, ensure_ascii=False))
    return 0 if ok else 3

def install_quality_baseline(target, dry_run):
    """Creates the target's ratchet when it has none, or has the template's; keeps a project's own. Returns what
    happened, for install's report."""
    path = target / QUALITY_BASELINE
    foreign = False
    if path.is_file():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            foreign = isinstance(data, dict) and data.get("flow_repo") is True and not is_flow_repo(target)
        except (OSError, ValueError):
            pass
        if not foreign:
            return "kept"
    if dry_run:
        return "would be replaced (copied from the template)" if foreign else "would be created"
    r = subprocess.run([sys.executable, str(ENTRY), "quality", "--init"], cwd=target,
                       capture_output=True, text=True, encoding="utf-8", errors="replace",
                       env=dict(os.environ, CLAUDE_PROJECT_DIR=str(target)))
    if r.returncode != 0:
        return f"could not be created ({(r.stderr.strip().splitlines() or ['no detail'])[-1]})"
    return "replaced (copied from the template)" if foreign else "created"


# ---------- baseline and verify ----------

def normal_failure(line):
    """A failure line without durations, counts or repeated spaces: the same failure reads the same in every run."""
    counted = COUNT_BEFORE_RE.sub(r"\1N", COUNT_AFTER_RE.sub("N", DURATION_RE.sub("", line)))
    return " ".join(counted.split())[:MAX_TAIL_LINE]

SECURITY_PHASE = "security"  # design 0055: its tools print findings without failure words
PATH_ONLY_PHASES = ("quality", "lint", "security")  # design 0087: their findings name the file at fault
NO_CUT_PHASES = ("lint", SECURITY_PHASE)  # design 0093: no precondition of the phases after them
FINDING_PATH_RE = re.compile(r"[\w.-]+(?:/[\w.-]+)*\.[A-Za-z]\w*")
POSITION_RE = re.compile(r"(\.[A-Za-z]\w*):\d+(?::\d+)?")

def failure_lines(lines, phase=None):
    """The lines of an output that name a failure, normalised, without repeats. Security: the lines that name a file
    or an advisory id, position removed (a moved finding is the same one; design 0055). Lint: a file at a position,
    position removed, or a failure word: a linter's finding has no failure word (design 0093, issue 277)."""
    if phase == SECURITY_PHASE:
        return security_scan.failing(lines)
    if phase in NO_CUT_PHASES:
        return sorted({normal_failure(POSITION_RE.sub(r"\1", line)) for line in lines
                       if POSITION_RE.search(line) or FAILURE_LINE_RE.search(line)} - {""})
    words = (line for line in lines if FAILURE_LINE_RE.search(line) and not AT_ONLY_RE.match(line))  # 0094: a path
    return sorted({normal_failure(line) for line in words} - {""})

def new_failure_scan(scan, new, phase):
    """The scan lines of the new failures only, each with the "at" position lines that follow it (design 0070)."""
    kept, keeping = [], False
    for line in scan:
        if line.startswith("at ") and not FAILURE_LINE_RE.search(line):
            if keeping:
                kept.append(line)
            continue
        keeping = _is_new(line, new, phase)
        if keeping:
            kept.append(line)
    return kept

def _is_new(line, new, phase):
    """Whether an output line is one of a phase's new failures, read as failure_lines reads it."""
    if phase == SECURITY_PHASE:
        return security_scan.is_new(line, new)
    found = failure_lines([line], phase) if phase in NO_CUT_PHASES else [normal_failure(line)]
    return bool(found) and found[0] in new

def scan_lines(manifest, key, console):
    """The lines comparison and attribution read for one command, and the report's state ("read", "unread" or None):
    one line per failing test of a report read (0094: paths too where no package owns it), else the console's."""
    rel = report_path(manifest, key)
    tests = failed_tests(ROOT / rel) if rel else None
    if tests is not None:
        bare = {t["name"] for t in tests if not attribute(manifest, [t["name"]])}
        return with_positions(tests, failure_positions(ROOT / rel, bare), console), "read"
    return console_lines(console), ("unread" if rel else None)

def with_positions(tests, positions, console):
    """A report's failing tests, each followed by its file positions as "at <path>:<line>", after the console's own
    positions (design 0070, issue 246): a type-checker's paths reach attribution; they hold no failure word, so the
    comparison with the baseline never reads them. At most MAX_POSITION_LINES of them."""
    budget = [MAX_POSITION_LINES]

    def take(found):
        kept = [f"at {p}" for p in found][:budget[0]]
        budget[0] -= len(kept)
        return kept
    lines = take(positions_in("\n".join(x for x in console if not PASS_LINE_RE.search(x))))
    for test, text in zip(tests, failure_text(tests)):
        lines += [text] + take(positions.get(test["name"], []))
    return lines

def console_lines(console):
    """The console lines read when no report is: every line that is not a passing test's, except a Pester block
    header, kept only when a failing line follows it inside its block. A `Describing` opens a block and closes the one
    before; a `Context` opens one inside it. The headers enclosing a failure are kept once, right before it. A summary
    line (COUNT_BEFORE_RE, unless it is a failing test) keeps no header and closes every block."""
    kept, open_headers = [], {}  # "Describing" / "Context" -> the header not yet kept
    for line in console:
        if HEADER_LINE_RE.match(line):
            level = line.split()[0]
            if level == "Describing":
                open_headers.clear()
            open_headers[level] = line
        elif COUNT_BEFORE_RE.search(line) and not PESTER_FAILED_RE.match(line):
            open_headers.clear()
            kept.append(line)
        elif FAILURE_LINE_RE.search(line):
            kept += [h for h in open_headers.values() if h is not None]
            open_headers = dict.fromkeys(open_headers)
            kept.append(line)
        elif not PASS_LINE_RE.search(line):
            kept.append(line)
    return kept

def run_phase(manifest, name, cmd, by, started):
    """One verify phase, with the time left in the Bash call that started at `started`."""
    timeout = command_log.timeout_for(time.monotonic() - started)
    r = command_log.run_logged(manifest, name, cmd, by, timeout)
    phase = {"name": name, "command": cmd, "exit": r["code"], "passed": r["code"] == 0, "tail": r["tail"],
             "_scan": r["scan"], "_names": r.get("names"), "seconds": r["seconds"], "cached": r["cached"]}
    phase = timed(phase, r["code"], timeout)
    return dict(phase, report=r["report"]) if r["report"] else phase

def run_phases(manifest, by, started, classify=None, overrides=None):
    """The verify phases in order, sharing one Bash call's time from `started` (0042). With classify (verify only, 0062)
    a blocking phase but lint and security (0093) skips the rest with `cut_after`; quality always runs."""
    cfg = manifest.get("verify", {})
    phases, cut = [], None
    for name in VERIFY_PHASES:
        if cut:
            phases.append({"name": name, "skipped": True, "cut_after": cut})
        elif name not in cfg:
            phases.append({"name": name, "skipped": True})
        elif classify is None:
            phases.append(run_phase(manifest, name, cfg[name], by, started))
        else:
            ran = run_phase(manifest, name, (overrides or {}).get(name) or cfg[name], by, started)
            phase, blocks = classify(dict(ran, scoped=True) if name in (overrides or {}) else ran)
            phases.append(phase)
            cut = name if blocks and name not in NO_CUT_PHASES else None
    extra = quality_phase()
    if extra:
        phases.append(classify(extra)[0] if classify else extra)
    return phases

def timed(phase, code, timeout):
    """A phase cut by time says so: timed_out and the timeout it was given; budget_shared when the Bash call's
    budget, spent by the phases before it, cut it short of command_timeout_s (design 0080)."""
    if code != 124:
        return phase
    shared = {"budget_shared": True} if timeout < command_log.command_timeout_s() else {}
    return dict(phase, timed_out=True, timeout_s=max(timeout, 0), **shared)

def acceptance_phase(manifest, started, argv=None, by="verify"):
    """verify's green acceptance within the same Bash call: the whole command, or `argv` (a scoped verify's
    files_command on this run's files, design 0063)."""
    timeout = command_log.timeout_for(time.monotonic() - started)
    r = acceptance_result(manifest, "green", argv=argv, by=by, timeout=timeout)
    phase = {"name": "acceptance", "command": r["display"], "passed": r["ok"],
             "verdict": r["verdict"], "status": "ok" if r["ok"] else "fails", "_scan": r["scan"],
             "_names": r.get("names"), "seconds": r["seconds"], "cached": r["cached"]}
    phase = timed(phase, r["code"], timeout)
    if command_log.POLICY_REFUSED in r["tail"]:  # a stop shows a phase's lines, not its verdict
        phase["tail"] = [command_log.POLICY_REFUSED]
    return dict(phase, report=r["report"]) if r["report"] else phase

def attribute(manifest, lines, by_criteria=True):
    """Maps the output of a failure to the work packages that own what it mentions: a file of theirs (by path) or one
    of their criteria (AC-NNN in a test name, through the WP's "acs"). Deterministic; no model. by_criteria=False:
    only a path counts (the quality phase: a criterion's number in a test's name does not say who wrote the file)."""
    # Every path whole from the root, whatever form the tool printed it in (design 0105).
    text = path_forms.whole("\n".join(lines), path_forms.owned(manifest))
    # Whole criteria and whole paths: 0x7f91ac30 is not AC-030, src/a.pyx is not src/a.py, lib/util.py is not util.py.
    seen = {f"AC-{int(n):03d}" for n in re.findall(r"(?<![A-Za-z0-9])AC[-_ ]?(\d+)", text, re.I)}

    def mentioned(f):
        return re.search(r"(?<![\w./-])" + re.escape(f) + ("" if f.endswith("/") else r"(?![\w-])"), text)

    found = {}
    for wid, wp in sorted(wps(manifest).items()):
        files = [f for f in wp.get("files", []) if mentioned(f)]
        acs = [a for a in wp.get("acs", []) if f"AC-{int(a[3:]):03d}" in seen] if by_criteria else []
        if files or acs:
            found[wid] = {"files": files, "acs": acs}
    return found

def own_lines(manifest, suspects, phase, scan, by_criteria):
    """Each suspect package's own failing lines of this phase: those that name, alone, one of its files or criteria,
    as "<phase>: <line>", each once, at most SUSPECT_MAX_LINES (issue 157)."""
    for line in scan:
        for wid in attribute(manifest, [line], by_criteria):
            entry = suspects.get(wid)
            if entry is None:
                continue
            mine = entry.setdefault("lines", [])
            text = f"{phase}: {line}"
            if text not in mine and (phase == SECURITY_PHASE or len(mine) < SUSPECT_MAX_LINES):  # first: never cut
                mine.insert(0 if phase == SECURITY_PHASE else len(mine), text)

# A failure the environment caused, not the code (design 0045): a busy or locked file, no permission.
ENVIRONMENT_RE = re.compile(r"\b(EBUSY|EACCES|EPERM)\b|being used by another process|resource busy", re.I)
QUALITY_FAIL_RE = re.compile(r"^FAIL (?:file|function) (.+?) exceeds ")
ZONES = (("AT", at_entity), ("QA", qa_entity))  # the zones no work package may edit, and whose files quality measures

def zone_files(manifest, lines):
    """{"AT": [paths], "QA": [paths]}, without the empty ones: the files of the acceptance zone and of QA's zone that
    these lines of the quality phase name as over a limit. Sorted, each once."""
    named = {m.group(1).split("::")[0] for m in map(QUALITY_FAIL_RE.match, lines) if m}
    found = {}
    for ident, entity in ZONES:
        mine = sorted(f for f in named if any(owns(zone, f) for zone in entity(manifest)["files"]))
        if mine:
            found[ident] = mine
    return found

def zone_quality_lines(manifest, owner_id):
    """The quality violations of the files of that owner's zone ("AT" or "QA") or package (design 0039): each
    violation line followed by its detail, as quality_check prints them; [] when the zone is within the limits.
    Measures only the zone's files.
    [] without a quality baseline, with an unreadable one, or for any other owner."""
    entity, state = dict(ZONES, AT=at_opened).get(owner_id), quality_state()
    package = wps(manifest).get(owner_id) if entity is None else None
    if (entity is None and package is None) or state is None or state.get("unreadable"):
        return []
    zone, q = (entity(manifest)["files"] if entity else package.get("files", [])), quality_module()
    files = [f for f in quality_files(state) if any(owns(z, f) for z in zone)]
    result = q.check(state, q.measure(ROOT, files, q.limits_of(state)))
    return [row for pair in zip(result["violations"], result["details"]) for row in pair]

def quality_limits_text():
    """One sentence for the prompts of whoever writes code: the limits this project's quality baseline enforces
    (issue 134). "" without a baseline or with an unreadable one: then nothing checks them."""
    state = quality_state()
    if state is None or state.get("unreadable"):
        return ""
    limits = quality_module().limits_of(state)
    return ("\nQuality limits, checked on every file you write, tests included: no line over {line_chars} characters; "
            "no new file over {file_lines} lines; no new function over {function_lines} lines ({test_function_lines} "
            "in a test) or nested deeper than {nesting}. What is already over a limit has its own allowance in "
            f"{QUALITY_BASELINE}.\n").format(**limits)

def environment_failed(phase):
    """A failed phase whose output shows the environment at fault (a timeout, a busy or locked file), not the code."""
    if phase.get("passed") is not False:
        return False
    if phase.get("exit") == 124:
        return command_log.NO_TIME_LEFT not in (phase.get("tail") or [])
    return any(ENVIRONMENT_RE.search(str(line)) for line in (phase.get("tail") or []) + (phase.get("_scan") or []))

def retry_environment(manifest, phases, started):
    """Design 0045: a baseline phase that failed for the environment runs once more; still failing that way, it is
    marked `environment`, which stops the run before the waves instead of hiding regressions as pre-existing."""
    cfg = manifest.get("verify", {})
    out = []
    for phase in phases:
        name = phase.get("name")
        if name not in VERIFY_PHASES or name not in cfg or not environment_failed(phase):
            out.append(phase)
            continue
        again = dict(run_phase(manifest, name, cfg[name], "baseline", started), retried=True)
        out.append(dict(again, environment=True) if environment_failed(again) else again)
    return out

# The printed verify and baseline JSON (design 0056, issue 203): the workflow only gets the gatekeeper's Bash answer,
# which Claude Code cuts beyond its own limit (not measured); `seq` wraps this answer with others, escaped once more.
PRINT_MAX_CHARS = 12000
TRIMMED_TAIL = 3
TRIMMED_SUSPECT_LINES = 5
TRIMMED_STRING = 120

def _trim_strings(value):
    if isinstance(value, str):
        return value[:TRIMMED_STRING]
    if isinstance(value, list):
        return [_trim_strings(v) for v in value]
    if isinstance(value, dict):
        return {k: _trim_strings(v) for k, v in value.items()}
    return value

def _trim_steps(data):
    """The ways to shorten a verify or baseline JSON, mildest first. failing_lines and new_failures are never
    shortened: QA's triage clears a phase only when its list is shorter than QA_TRIAGE_MAX_LINES."""
    phases = [p for p in data.get("phases", []) if isinstance(p, dict)]
    suspects = [s for s in (data.get("suspects") or {}).values() if isinstance(s, dict)]
    yield lambda: [p.update(tail=p["tail"][-TRIMMED_TAIL:]) for p in phases if isinstance(p.get("tail"), list)]
    yield lambda: [s.update(lines=s["lines"][:TRIMMED_SUSPECT_LINES]) for s in suspects
                   if isinstance(s.get("lines"), list)]
    yield lambda: [p.pop("tail", None) for p in phases]
    yield lambda: [s.pop("lines", None) for s in suspects]


def bounded(data, full_path):
    """The JSON text of `data` within PRINT_MAX_CHARS, trimmed step by step when it is longer, marked `trimmed`
    with the `full` file's path; printed over the budget only when no step is left (design 0056)."""
    text = json.dumps(data, ensure_ascii=False)
    if len(text) <= PRINT_MAX_CHARS:
        return text
    out = dict(copy.deepcopy(data), trimmed=True, full=full_path)
    for step in _trim_steps(out):
        step()
        text = json.dumps(out, ensure_ascii=False)
        if len(text) <= PRINT_MAX_CHARS:
            return text
    return json.dumps(_trim_strings(out), ensure_ascii=False)


def print_bounded(data, name):
    """Writes the whole JSON to .claude/state/runs/<name> and prints its bounded form."""
    full = STATE / "runs" / name
    full.parent.mkdir(parents=True, exist_ok=True)
    full.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(bounded(data, full.relative_to(ROOT).as_posix()))


def baseline(manifest):
    """Baseline: the state of the verify phases BEFORE touching anything. Separates regressions from existing failures.
    Without verify commands there is nothing to measure: it does nothing (the workflow always asks for it)."""
    if not manifest.get("verify") and quality_state() is None:
        BASELINE.unlink(missing_ok=True)
        print(json.dumps({"phases": [], "preexisting_failures": [], "skipped": True}))
        sys.exit(0)
    started = time.monotonic()
    phases = retry_environment(manifest, run_phases(manifest, "baseline", started), started)
    saved = []
    for ph in phases:
        scan, _ = ph.pop("_scan", None), ph.pop("_names", None)
        failures = failure_lines(scan, ph.get("name")) if ph.get("passed") is False else None
        mark = {"scan_form": 2, **({"lint_form": 2} if ph.get("name") in NO_CUT_PHASES else {})}  # how lines read
        if failures is not None and ph.get("report") == "read":  # design 0097: every failure a case holds is known
            known = failure_lines(known_lines(ROOT / report_path(manifest, ph["name"])), ph["name"])
            failures, mark = sorted({*failures, *known}), dict(mark, message_form=MESSAGE_FORM)
        saved.append(dict(ph, failures=failures, **mark) if failures is not None else ph)
    STATE.mkdir(parents=True, exist_ok=True)
    BASELINE.write_text(json.dumps({"phases": saved}, ensure_ascii=False, indent=2), encoding="utf-8")
    failing = [p["name"] for p in phases if p.get("passed") is False]
    ledger_stage("baseline", "OK" if not failing else "with existing failures: " + ", ".join(failing))
    environment = [p["name"] for p in phases if p.get("environment")]
    print_bounded({"phases": phases, "preexisting_failures": failing, "environment_failures": environment},
                  "baseline-full.json")
    errored = [p["name"] for p in phases if p.get("exit") in (124, 126, 127)]
    sys.exit(1 if errored or environment else 0)

def classifier(manifest, started):
    """classify(phase) -> (phase, whether it blocks), against the baseline: verify's and `verify --rest`'s."""
    saved = json.loads(BASELINE.read_text(encoding="utf-8")).get("phases", []) if BASELINE.exists() else []
    base = {p["name"]: p for p in saved}

    def classify(phase):
        phase = retry_flaky(manifest, phase, started)
        _classify(phase, base)
        return phase, phase["status"] in ("regression", "fails")
    return classify

def verify(manifest, scope=None, part=None):
    """The verify phases and green acceptance. With a baseline, a phase that already failed is a 'pre-existing failure'
    (reported, does not block) and one that passed and now fails is a 'regression' (blocks). JSON output. scope: the
    packages a fix cycle touched; with the manifest's scoped_tests, a scoped verify (design 0063). part (design 0080,
    issue 261): "head" runs every phase but acceptance, "acceptance" runs acceptance after the head's phases, so
    acceptance gets a Bash call of its own."""
    started = time.monotonic()
    scoped = scope_of(manifest, scope)  # design 0097: with scoped_until_final, their dependents too
    tests, acceptance = scoped_selection(manifest, scoped) if scoped else ([], [])
    overrides = {"tests": _scope_argv(manifest["scoped_tests"], tests)} if scoped and tests else {}
    classify = classifier(manifest, started)
    phases = command_log.verify_head() if part == "acceptance" else None
    if phases is None:
        phases = run_phases(manifest, "verify", started, classify, overrides)
    cut = next((p["cut_after"] for p in phases if p.get("cut_after")), None)
    if part == "head":
        command_log.save_verify_head(phases)
        if not cut:
            _print_verify(manifest, phases, scoped, tests, acceptance, head=True)
    if at_entity(manifest)["command"]:
        start = time.monotonic() if part == "acceptance" else started  # the tail call's budget is whole
        scoped_acc = acceptance_argv(manifest, acceptance) if scoped else None
        phase = None if cut else retry_flaky(manifest, acceptance_phase(manifest, start, scoped_acc), start)
        phases.append({"name": "acceptance", "skipped": True, "cut_after": cut} if cut
                      else dict(phase, scoped=True) if scoped_acc else phase)
    _print_verify(manifest, phases, scoped, tests, acceptance)


def _print_verify(manifest, phases, scoped, tests, acceptance, head=False):
    """Prints verify's JSON and exits: 0 when nothing blocks, else 3. A head that passed leaves the ledger alone."""
    blocking = [p["name"] for p in phases if p.get("status") in ("regression", "fails")]
    scans = {p["name"]: p.get("_scan") or [] for p in phases}  # _suspects takes it from the phases
    suspects, zone_suspects, qa_suspects, at_suspects = _suspects(manifest, phases)
    named = suspects or zone_suspects or qa_suspects or scoped
    guess = lambda: {} if named else run_tests_suspected(manifest, phases)  # noqa: E731 - design 0116
    at_suspects = old_tests.added(manifest, phases, scans, at_suspects, guess)  # design 0117
    preexisting = [p["name"] for p in phases if p.get("status") == "pre-existing failure"]
    ok = not blocking
    asked = blocking in ([], [SECURITY_PHASE]) and not head and not scoped  # the run may go on (0097, 0118)
    unrun = {"unrun_tests": unrun_tests(manifest, phases)} if asked else {}
    for p in phases:
        p.pop("_names", None)
    mark = " (scoped)" if scoped else ""
    if not head:
        ledger_stage("verification", f"OK{mark}" if ok else f"REVIEW{mark}: " + ", ".join(blocking))
    print_bounded({"ok": ok, "blocking": blocking, "preexisting_failures": preexisting, "suspects": suspects,
                   "scope": {"wps": scoped, "tests": tests, "acceptance": acceptance} if scoped else None,
                   "zone_suspects": zone_suspects, "qa_suspects": qa_suspects, "at_suspects": at_suspects,
                   "timed_out": [p["name"] for p in phases if p.get("timed_out")],
                   "flaky": [{"phase": p["name"], "tests": p["flaky"]} for p in phases if p.get("flaky")],
                   "phases": phases, **({"acceptance": "next"} if head else {}), **unrun,
                   **security_scan.found(manifest, phases, scans)}, "verify.json")
    sys.exit(0 if ok else 3)


def _classify(ph, base):
    """Sets a run phase's status against the baseline: ok, pre-existing failure, regression or fails."""
    was = ph["baseline_passed"] = base.get(ph["name"], {}).get("passed")
    known = base.get(ph["name"], {}).get("failures")  # absent in a baseline from an earlier version
    if base.get(ph["name"], {}).get("report") != ph.get("report"):
        known = None  # a report read on one side only: the lines differ in form, compare the phase
    if ph["name"] == "lint" and base.get("lint", {}).get("lint_form") != 2:
        known = None  # a baseline from before design 0093 kept lint's lines in another form
    form = ("message_form", MESSAGE_FORM) if ph.get("report") == "read" else ("scan_form", 2)
    if ph["name"] != "quality" and base.get(ph["name"], {}).get(form[0]) != form[1]:
        known = None  # from before design 0097 (each case's first line) or 0128 (not the last lines of each stream)
    found = failure_lines(ph["_scan"], ph["name"])
    known = security_scan.known(ph["name"], known, base.get(ph["name"], {}).get("lint_form") == 2, found)
    new = [f for f in found if f not in set(known)] if known is not None else []
    if ph["passed"]:
        ph["status"] = "ok"
    elif command_log.POLICY_REFUSED in (ph.get("tail") or []):  # design 0112: it did not run, whatever failed before
        ph["status"] = "fails"
    elif was is False and not new:
        ph["status"] = "pre-existing failure"
    elif was is False:
        ph["status"] = "regression"
        ph["new_failures"] = new[:10]
        # only the new failures say who broke something: the old ones belong to nobody in this run
        ph["_scan"] = new_failure_scan(ph["_scan"], new, ph["name"])
    else:
        ph["status"] = "regression" if was else "fails"


def _suspects(manifest, phases):
    """(suspects, zone_suspects, qa_suspects, at_suspects) of the blocking phases; pops each phase's _scan."""
    suspects, zone_suspects, qa_suspects, at_suspects, owned = {}, {}, {}, {}, path_forms.owned(manifest)
    for ph in phases:
        scan = ph.pop("_scan", [])
        if ph.get("status") in ("regression", "fails"):
            ph["failing_lines"] = failure_lines(scan, ph["name"])[:MAX_FAILING_LINES]
            quality = ph["name"] == "quality"  # its lines name the file at fault: the owner by path, or a zone
            if quality:
                zone_suspects = {z: {"phases": ["quality"], "files": f} for z, f in zone_files(manifest, scan).items()}
            by_criteria = ph["name"] not in PATH_ONLY_PHASES
            for wid, info in attribute(manifest, scan, by_criteria=by_criteria).items():
                entry = suspects.setdefault(wid, {"phases": [], "files": [], "acs": []})
                entry["phases"].append(ph["name"])
                entry["files"] = sorted(set(entry["files"]) | set(info["files"]))
                entry["acs"] = sorted(set(entry["acs"]) | set(info["acs"]))
            own_lines(manifest, suspects, ph["name"], scan, by_criteria)
            if not quality:
                zone_lines(qa_suspects, ph["name"], scan, qa_entity(manifest)["files"], owned)
                zone_lines(at_suspects, ph["name"], scan, at_entity(manifest)["files"], owned)
    return suspects, zone_suspects, qa_suspects, at_suspects


def zone_lines(found, phase, scan, zone, owned=()):
    """Adds to `found` the failing lines of a phase that name a file of `zone`, QA's (design 0062, issue 220) or the
    acceptance tests' (design 0064, issue 226): {"phases", "files", "lines"}, each "<phase>: <line>", at most
    SUSPECT_MAX_LINES lines."""
    for line in failure_lines(scan, phase):
        text = path_forms.whole(line, owned)
        files = sorted({m.group(0) for m in FINDING_PATH_RE.finditer(text) if any(owns(z, m.group(0)) for z in zone)})
        if not files:
            continue
        found.setdefault("phases", [])
        found.setdefault("files", [])
        found.setdefault("lines", [])
        if phase not in found["phases"]:
            found["phases"].append(phase)
        found["files"] = sorted(set(found["files"]) | set(files))
        # The tool's own line, unless it lacks a file's whole path, which side_findings looks for (design 0105).
        entry = f"{phase}: {line if all(f in line.replace(chr(92), '/') for f in files) else text}"
        if entry not in found["lines"] and len(found["lines"]) < SUSPECT_MAX_LINES:
            found["lines"].append(entry)

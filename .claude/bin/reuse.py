"""What a green spares (design 0123, issues 379 and 250): `suite` runs only the test files that changed since a whole
green of this run, and a baseline takes a recent green of an earlier one. Neither is stored as a result of the whole
command, so a verification always runs it, and a run
whose last suite was partial owes a whole one. In doubt, the whole command runs. Deterministic; no model.
"""
import hashlib
import json
import platform
import re
import shutil
import subprocess
import time

import command_log
from core import ARCHIVE_DIR, ROOT, at_entity, owns, qa_entity

PLAN = "architecture.md"
PASS_MAX_AGE_S = 24 * 3600  # what git does not see, a dependency or a service, changes with time
PASSES_KEPT = 40
PARTIAL_MARK = "partial"  # in the run's cache: some suite of it was partial
SUITE_OWED = "WHOLE SUITE OWED"  # what the engines look for
MAX_PARTIAL_FILES = 10  # each one starts the runner again: with more, the whole suite may be faster (not measured)
PASS_KEYS = ("types", "lint", "tests")  # not the build, which runs for what it writes, nor the security scan
# Files that use another one only by naming it. Not those of Go, Java, Kotlin or C#, whose types are the package's, nor
# of Ruby or PHP, whose runners load every file in one process.
TEST_FILE_RE = re.compile(r"(?:^|/)(?:test_[^/]+\.py|[^/]+(?:_test\.py|\.(?:test|spec)\.[cm]?[jt]sx?|\.Tests\.ps1))$")
SHARED_NAME_RE = re.compile(r"helper|util|fixture|double|fake|mock|stub|support|common|shared|base|setup|conftest",
                            re.I)


def _commands(manifest):
    """{report key: the command} of the two commands of `suite` that the manifest has."""
    verify = manifest.get("verify")
    commands = {"tests": verify.get("tests") if isinstance(verify, dict) else None,
                "acceptance": at_entity(manifest)["command"]}
    return {key: cmd for key, cmd in commands.items() if cmd}


def _is_whole(manifest, key, argv):
    cmd = _commands(manifest).get(key)
    return cmd is not None and command_log._argv(cmd) == argv


def _path(folder, suffix, *parts):
    return folder / (hashlib.sha256(json.dumps(parts).encode("utf-8")).hexdigest() + suffix)


def _read(path):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _green(key, argv):
    return _path(command_log.CACHE_DIR, ".green", key, argv)


def _pass(key, argv, files):
    """Where a pass that outlives its run is kept. /architect writes the plan and its archive for each cycle, and they
    do not change what the project's commands do, but for a linter of documents."""
    code = {p: sha for p, sha in files.items() if key == "lint" or p != PLAN and not p.startswith(ARCHIVE_DIR)}
    where = [platform.python_version(), platform.platform(), shutil.which(argv[0]) if argv else None]
    return _path(command_log.STATE / "passed", ".json", key, argv, command_log.key_of(code), where)


def _digest():
    """{path: sha1} of the repository's files, or None when git cannot list them, or lists a folder: a submodule,
    another repository or a link, whose files no digest holds."""
    import stage  # here, not above: stage imports command_log
    try:
        if any((ROOT / path).is_dir() for path in stage.tracked_files()):
            return None
        return stage.digest()
    except (subprocess.CalledProcessError, OSError):
        return None


def changed_since(before, files):
    """The paths that are new, gone or different between two digests."""
    return {p for p in {*files, *before} if files.get(p) != before.get(p)}


def note_green(manifest, key, argv, by, tree, result):
    """Keeps a green that ran on `tree`: the whole ones of this run, and a verification's or a baseline's for the next
    runs. A file that cannot be written or a git that fails costs nothing."""
    whole, verified = _is_whole(manifest, key, argv), by in command_log.VERIFIED_BY and key in PASS_KEYS
    files = _digest() if whole or verified else None
    if files is None or command_log.key_of(files) != tree:
        return
    try:
        if whole:
            kept = {"files": files, "entry": command_log._entry(key, argv, tree).name,
                    "outputs": result.get("outputs"), "seconds": result["seconds"], "counted": bool(result.get("ran"))}
            _green(key, argv).write_text(json.dumps(kept), encoding="utf-8")
        if verified:
            path = _pass(key, argv, files)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({"at": time.time(), "seconds": result["seconds"],
                                        "outputs": result.get("outputs")}), encoding="utf-8")
            for old in sorted(path.parent.glob("*.json"), key=lambda p: p.stat().st_mtime)[:-PASSES_KEPT]:
                old.unlink(missing_ok=True)
    except OSError:
        pass


def pass_now(manifest, key):
    """Where the pass of the whole command of that key would be, or None: asked before it or a part of it runs, since a
    command may write."""
    verify = manifest.get("verify")
    argv = command_log._argv(verify[key]) if key in PASS_KEYS and isinstance(verify, dict) and verify.get(key) else None
    files = _digest() if argv and (command_log.STATE / "passed").is_dir() else None
    return _pass(key, argv, files) if files is not None else None


def forget_green(manifest, key, passed=None):
    """A command of that key did not end with 0, the whole one or a part: its tests may fail only together, so there is
    no `.green` until the whole one passes again, nor a pass for the next runs (`passed`, from pass_now)."""
    whole = _commands(manifest).get(key)
    try:
        for path in (_green(key, command_log._argv(whole)) if whole else None, passed):
            if path:
                path.unlink(missing_ok=True)
    except OSError:
        pass


def earlier_pass(manifest, key, argv):
    """run_logged's result, from a green of the last 24 hours that an earlier run left on the same files, or None. None
    too once a phase of this baseline failed: what broke it may break the others."""
    failed = any(line.get("by") == "baseline" and line.get("exit") for line in command_log._lines())
    files = _digest() if key in PASS_KEYS and not failed else None
    kept = _read(_pass(key, argv, files)) if files is not None else {}
    at, seconds = kept.get("at"), kept.get("seconds")
    if not all(isinstance(n, (int, float)) for n in (at, seconds)) or not 0 <= time.time() - at <= PASS_MAX_AGE_S \
            or kept.get("outputs") != command_log._outputs_now(manifest):
        return None
    tail = [f"reused: an earlier run passed this on the same files, {round((time.time() - at) / 3600, 1)} h ago"]
    return {"code": 0, "tail": tail, "lines": [], "scan": [], "report": None, "names": None, "seconds": 0.0,
            "cached": True, "earlier": seconds}


def _runner(manifest, path, forms):
    """The command that runs a changed test file by itself, or None."""
    for key, zone in (("acceptance", at_entity(manifest)["files"]), ("tests", qa_entity(manifest)["files"])):
        if any(owns(z, path) for z in zone):
            return key if forms.get(key) else None
    return None


def _used(changed, files):
    """Whether a file that did not change names one of the changed tests, or has its name: a runner may refuse two test
    files of one name. Texts of documentation and the flow's own files do not count."""
    def name(path):
        return path.rsplit("/", 1)[-1].lower()  # Windows, PowerShell and PHP do not tell the case

    def text(path):  # a UTF-16 file, as Windows PowerShell writes it, has a NUL beside each letter
        return (ROOT / path).read_bytes().replace(b"\0", b"").decode("utf-8", errors="replace")
    names = {name(p) for p in changed}
    rx = re.compile(rf"(?<![\w-])(?:{'|'.join(re.escape(n.rsplit('.', 1)[0]) for n in sorted(names))})(?![\w-])", re.I)
    others = [p for p in files if p not in changed and not p.startswith(".claude/") and not p.endswith(".md")]
    return len(names) < len(changed) or any(name(p) in names or rx.search(text(p)) for p in others)


def _forms(manifest):
    """{report key: the command with {files}} of the two commands."""
    return {"tests": manifest.get("scoped_tests") if "tests" in _commands(manifest) else None,
            "acceptance": at_entity(manifest).get("files_command")}


def partial_plan(manifest):
    """{key: the test files to run through that command's {files} form}, for every command of `suite`; None when the
    whole commands must run."""
    from kept_green import spared
    files, forms = _digest(), _forms(manifest)
    commands, outputs, changed = _commands(manifest), command_log._outputs_now(manifest), set()
    for key, cmd in commands.items():
        kept = _read(_green(key, command_log._argv(cmd)))
        before = kept.get("files")
        if files is None or not isinstance(before, dict) or kept.get("outputs") != outputs \
                or not kept.get("counted"):
            return None
        since = changed_since(before, files)
        changed |= since - spared(manifest, key, since, files)[0]
    plan = {key: [] for key in commands}
    for path in sorted(changed):
        runner = _runner(manifest, path, forms)
        if path not in files or runner not in plan or not TEST_FILE_RE.search(path) \
                or SHARED_NAME_RE.search(path):
            return None
        plan[runner].append(path)
    return plan if 0 < len(changed) <= MAX_PARTIAL_FILES and not _used(changed, files) else None


def tests_ran(manifest, key, lines):
    """Whether the output of a command that just ran counts a test, or its report holds one: some runners end with 0
    when they take no file."""
    from reports import has_cases, report_path
    rel = report_path(manifest, key)
    return any(command_log.TESTS_RAN_RE.search(command_log.COLOUR_RE.sub("", str(line))) for line in lines) \
        or bool(rel) and has_cases(ROOT / rel) is True


def _run_partial(manifest, plan, run):
    """Whether every changed test file passes through its command's {files} form, one by one: a runner may take the
    first file of a list and leave the others."""
    from scoping import scope_argv
    from stage import show_run
    forms = _forms(manifest)
    for key, files in plan.items():
        for path in files:
            argv = scope_argv(forms[key], [path])
            result = run(key, argv)
            show_run(command_log.display(argv), result)
            if result["code"] or not result.get("ran"):
                return False
    return True


def _took(commands):
    """The seconds the whole commands took in their last green."""
    return sum(_read(_green(key, command_log._argv(cmd))).get("seconds") or 0 for key, cmd in commands.items())


def _stands(manifest, key, cmd):
    """Whether the whole green of that command still counts for the files as they are, but for documents."""
    from kept_green import spared
    green, files = _read(_green(key, command_log._argv(cmd))), _digest()
    if files is None or not isinstance(green.get("files"), dict) \
            or green.get("outputs") != command_log._outputs_now(manifest):
        return False
    since = changed_since(green["files"], files)
    return not since - spared(manifest, key, since, files)[0]


def whole_owed(manifest):
    """Whether a partial suite of this run stands for a whole one that no command has run on these files since: the run
    may not end OK by it. Says so, for the engines."""
    if not (command_log.CACHE_DIR / PARTIAL_MARK).exists():
        return False
    if all(_stands(manifest, key, cmd) for key, cmd in _commands(manifest).items()):
        return False
    print(f"{SUITE_OWED}: QA ran only the test files that changed; the whole suite runs before the run ends")
    return True


def note_repeat(manifest, key, cmd):
    """Says why the acceptance is not spared, when only files of QA's zone changed since its green (issue 387)."""
    from kept_green import of_qa, why_repeated
    before, files = _read(_green(key, command_log._argv(cmd))).get("files"), _digest()
    since = changed_since(before, files) if key == "acceptance" and files and isinstance(before, dict) else set()
    why = why_repeated(manifest, since, files) if since and since == of_qa(manifest, since) else None
    if why and not command_log.cache_off():
        print(f"The acceptance runs again for files of QA's zone: {why}.")


def agent_suite(manifest):
    """`suite`: the tests phase and the whole acceptance command. On an unchanged tree each replays; when only test
    files changed since their whole green, only those run. 0 only if both pass."""
    from stage import die, show_run
    commands, start = _commands(manifest), time.monotonic()
    if not commands:
        die("The manifest has no 'acceptance' section.")

    def run(key, cmd):
        return command_log.run_logged(manifest, key, cmd, "agent",
                                      command_log.timeout_for(time.monotonic() - start))
    plan = None if command_log.cache_off() else partial_plan(manifest)
    due = {key: cmd for key, cmd in commands.items() if plan and not _stands(manifest, key, cmd)}
    took = _took(due)
    if plan and _run_partial(manifest, plan, run):
        (command_log.CACHE_DIR / PARTIAL_MARK).touch()
        for key, cmd in commands.items():
            command_log.log_partial(command_log._argv(cmd), len(plan[key]))
            print(f"$ {cmd}  ->  exit 0 (reused: a whole green of this run; {len(plan[key])} changed test file(s) ran)")
        return 0
    if plan and time.monotonic() - start + took > command_log.budget_s():
        for key in due:
            forget_green(manifest, key)  # the next call runs them whole
        print("The changed test files alone do not settle it, and the whole suite no longer fits in this call: run "
              "`python3 .claude/bin/agentic.py suite` again, which runs it whole.")
        return 1
    if plan:
        print("The changed test files alone do not settle it: the whole suite runs.")
    codes = []
    for key, cmd in commands.items():
        note_repeat(manifest, key, cmd)
        result = run(key, cmd) if plan else command_log.run_logged(manifest, key, cmd, "agent")
        show_run(cmd, result)
        codes.append(result["code"])
    return 0 if not any(codes) else 1

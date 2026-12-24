"""The tests of an earlier cycle that nobody owns in this plan (design 0117, issue 361): which ones a failed
verification names, and which are open for the test-author's repair. Deterministic; no model. The hook loads
it: its imports at the top are core's only.
"""
import json
import re

from core import ARCHIVE_DIR, ROOT, STATE, TEST_PATH_RE, docs_entity, flow_path_refused, load_manifest, owns

OLD_TESTS_MAX = 5  # more old tests failing at once are a broken change, not an outdated value
OPENED = STATE / "old-tests.json"
VERIFY_RESULT = STATE / "runs" / "verify.json"
PHASES = ("tests", "acceptance")
BLOCKING = ("regression", "fails")
NAME_RE = re.compile(r"(?<![\w./+@-])[\w.+@-]+\.[A-Za-z]\w*(?![\w./-])")
PLACE_RE = re.compile(r'(?<![\w./+@-])((?:[\w.+@-]+/)*[\w.+@-]+\.[A-Za-z]\w*)(?=:\d|", line \d)')  # or a Python trace
WARNING_RE = re.compile(r"(?i)warning")  # a passing test's warning gives a position too
WORD_RE = re.compile(r"[\w.+@/-]+")


def _among(manifest):
    """The old tests of the repository: in HEAD, still there, and of no package, zone or protected path."""
    import path_forms
    import pins_scan
    docs = docs_entity(manifest)
    owned = path_forms.owned(manifest) + list(docs["files"] if docs else [])
    return {f for f in pins_scan.in_head() or () if TEST_PATH_RE.search(f) and (ROOT / f).is_file()
            and not f.startswith(ARCHIVE_DIR) and not flow_path_refused(f) and not any(owns(o, f) for o in owned)}


def _by_name(name, packages):
    """The file of the repository a bare name means: the only one with it, or the only one in a folder that ends a
    package path of the failing lines; None otherwise."""
    import path_forms
    files = [f for f in path_forms.repo_files() if f.rsplit("/", 1)[-1] == name]
    if len(files) > 1:
        files = [f for f in files if "/" in f and any(p.endswith("/" + f.rsplit("/", 1)[0]) for p in packages)]
    return files[0] if len(files) == 1 else None


def _files_in(phase, scan, among, owned):
    """The old tests that a phase's failing lines name; with none there, those its other lines give a position of. The
    positions need a baseline of the tests phase: without one they may be of what failed before."""
    import path_forms
    from verification import FAILURE_LINE_RE
    whole = [path_forms.whole(str(x), owned) for x in scan]
    lines = [x for x in whole if FAILURE_LINE_RE.search(x) and not x.startswith("at ")]
    packages = {"/" + w.strip("/.") for x in lines for w in WORD_RE.findall(x) if "/" in w}

    def found(paths):
        return {f for p in paths for f in ([p] if "/" in p else [p if p in among else _by_name(p, packages)])
                if f in among}

    named = found(m.group(0) for x in lines for rx in (path_forms.PATH_RE, NAME_RE) for m in rx.finditer(x))
    if named or (phase["name"] == "tests" and phase.get("baseline_passed") is None):
        return named
    return found(m.group(1) for x in whole if not WARNING_RE.search(x) for m in PLACE_RE.finditer(x))


def named(manifest, phases, scans):
    """{"phases", "files", "lines"} of the old tests that the red tests and acceptance phases name; {} for none, or for
    more than OLD_TESTS_MAX. scans: every line read of each phase, by name: `failing_lines` keeps only the first."""
    red = [p for p in phases if p.get("name") in PHASES and p.get("status") in BLOCKING and not p.get("timed_out")]
    if not red:
        return {}
    import path_forms
    among, owned = _among(manifest), path_forms.owned(manifest)
    by_phase = {p["name"]: (_files_in(p, scans.get(p["name"]) or [], among, owned), p) for p in red}
    files = sorted({f for found, _ in by_phase.values() for f in found})
    if not files or len(files) > OLD_TESTS_MAX:
        return {}
    said = [(name, p) for name, (found, p) in by_phase.items() if found]
    return {"phases": [name for name, _ in said], "files": files,
            "lines": [f"{name}: {x}" for name, p in said for x in p.get("failing_lines") or []]}


def joined(*parts):
    """Several {"phases", "files", "lines"} in one, in order and without repeats."""
    return {k: list(dict.fromkeys(x for part in parts for x in part.get(k, []))) for k in ("phases", "files", "lines")}


def added(manifest, phases, scans, at_suspects, guess):
    """verify's at_suspects with the old tests, and their list in `old`. guess(): the files this run wrote when the
    acceptance phase fails (design 0116), asked when at_suspects names nobody: the old test may be right, and a file
    of this run break what it checks."""
    found, more = named(manifest, phases, scans), {} if at_suspects else guess()
    if not found:
        return at_suspects or more
    return dict(joined(at_suspects, found, more), old=found["files"])


def opened():
    """The old tests open for the test-author now; [] without the record or with a broken one."""
    try:
        files = json.loads(OPENED.read_text(encoding="utf-8"))["files"]
        return [f for f in files if isinstance(f, str)]
    except (OSError, ValueError, KeyError, TypeError):
        return []


def open_for_author():
    """Records the last verify's `at_suspects.old` that are still old tests, and returns them."""
    forget()
    try:
        found = json.loads(VERIFY_RESULT.read_text(encoding="utf-8"))["at_suspects"]["old"]
    except (OSError, ValueError, KeyError, TypeError):
        return []
    among = _among(load_manifest())
    files = [f for f in found if f in among]
    if files:
        OPENED.write_text(json.dumps({"files": files}), encoding="utf-8")
    return files


def refusal(old):
    """What a stage's opening does with the record: any opening closes it, and `--old` opens it again. Why `--old`
    cannot open, or None."""
    if not old:
        return forget()
    return None if open_for_author() else ("open-stage acceptance --old: the last verification names no test of an "
                                           "earlier cycle that nobody owns")


def forget():
    OPENED.unlink(missing_ok=True)

"""Runner reports: the failing tests of a JUnit or NUnit (2.x or 3.x) XML report that a test command writes.

The manifest's optional "reports" maps a verify phase or "acceptance" to the report its command writes. Verification,
the baseline and the stop gate read the failing tests from it by name; with no usable report they read the console.
A report is the flow's artefact: it is deleted before its command runs, so a stale one is never read. XML is parsed
with the standard library after a size check; it does not fetch DTDs or external entities.
"""
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from core import ROOT, VERIFY_PHASES  # noqa: E402

REPORT_KEYS = VERIFY_PHASES + ("acceptance",)
MAX_REPORT_BYTES = 10_000_000  # a larger file is not read: the console is used instead
MAX_MESSAGE = 200  # characters of a failure message kept
NAME_JOIN = " > "  # between a NUnit case's suites and its own name
NUNIT_FAILED = ("failure", "error", "failed")  # a test-case's result, lowercased
# A file position in a failure's text (design 0070): path:line[:col] (svelte-check, eslint) or path(line,col) (tsc).
POSITION_TEXT_RE = re.compile(r"([\w./\\:-]*[\w-]\.[A-Za-z]\w*)(?::(\d+)(?::\d+)?|\((\d+),\d+\))")
TEXT_CHILDREN = ("stack-trace", "system-out", "system-err", "output")  # a case's children whose text is read
AT_ONLY_RE = re.compile(r"^at \S+$")  # a position or path line the flow adds to a report's scan: never a failure
# A relative path with a directory and an extension, not part of a longer path or URL, with no position (design 0094).
BARE_PATH_RE = re.compile(r"(?<![\w.\\/:-])((?:[\w.-]+[\\/])+[\w.-]*\w\.[A-Za-z]\w*)(?!\w|\.\w|:\d|\(\d)")


def _reports(manifest):
    reports = manifest.get("reports") if isinstance(manifest, dict) else None
    return reports if isinstance(reports, dict) else {}


def report_path(manifest, key):
    """The declared report (str) of a verify phase or "acceptance", or None. Never raises on a malformed manifest."""
    path = _reports(manifest).get(key)
    return path if isinstance(path, str) and path.strip() else None


def report_paths(manifest):
    """Every declared report path, for the stage snapshot; [] when there is none or the field is malformed."""
    return [p for p in (report_path(manifest, k) for k in REPORT_KEYS) if p]


def _inside_root(rel):
    try:
        (ROOT / rel).resolve().relative_to(ROOT.resolve())
        return True
    except ValueError:
        return False


def clear_report(manifest, key):
    """Deletes the declared report before its command runs, so a stale file is never read. It never deletes a path
    that resolves outside ROOT, even in a manifest that was never validated."""
    rel = report_path(manifest, key)
    if rel and _inside_root(rel):
        try:
            (ROOT / rel).unlink(missing_ok=True)
        except (IsADirectoryError, PermissionError):  # a folder or a locked file is left alone; it is never read
            pass


# Design 0097 (issue 324): what marks the line of a message that says what failed.
MARKER_RE = re.compile(r"--- FAIL|^\s*FAIL\b|panic:|Error|error:|[Ee]xpected")
# Design 0099: only a line that names what failed (a runner inside the case) stands for the first one. One that
# describes values ("expected 7 but got a81f-17...") changes from run to run, and an old failure would look new.
NAMED_RE = re.compile(r"^\s*(?:--- FAIL|FAIL\b|FAILED \S|ERROR: \w+ \(|ERROR [\w./\\-]+\.py\b|\[-\]|[✕✗×])|panic:")
PYTEST_RE = re.compile(r"^((?:FAILED|ERROR) [^\s\[]+(?:\[.*?\](?= - |$))?) - .*$")  # its line, and the message it adds
MESSAGE_FORM = 3  # how a baseline's lines were chosen: one of another form is compared phase by phase


def _message(node):
    """The informative line of a failure: its first one, unless it says nothing and a later one names what failed."""
    lines = _message_lines(node)
    if not lines or MARKER_RE.search(lines[0]) and not NAMED_RE.search(lines[0]):
        return lines[0] if lines else ""
    return next((_named(x) for x in lines if NAMED_RE.search(x)), lines[0])


def _named(line):
    """A line that names a failure, without the message pytest adds after the test's name."""
    return PYTEST_RE.sub(r"\1", line)


def _message_lines(node):
    """The lines of the failure (or error) child's message attribute, or of its text, each cut to MAX_MESSAGE."""
    for child in node:
        if child.tag in ("failure", "error"):
            msg = child.get("message")
            if msg is None:
                sub = child.find("message")
                msg = sub.text if sub is not None else child.text
            return [x.strip()[:MAX_MESSAGE] for x in (msg or "").splitlines() if x.strip()]
    return []


def _junit(root):
    failed = []
    for case in root.iter("testcase"):
        if not any(child.tag in ("failure", "error") for child in case):
            continue
        name, cls = case.get("name") or "", case.get("classname")
        failed.append({"name": " ".join((f"{cls}::{name}" if cls else name).split()), "file": case.get("file"),
                       "message": _message(case)})
    return failed


def _nunit(node, suites, failed):
    """Walks test-suite elements depth first, keeping the suites' names, and collects the failed test-cases."""
    for child in node:
        if child.tag == "test-suite":
            _nunit(child, suites + [child.get("name") or ""], failed)
        elif child.tag == "test-case":
            if (child.get("result") or "").lower() in NUNIT_FAILED:
                name = NAME_JOIN.join([s for s in suites if s] + [child.get("name") or ""])
                failed.append({"name": " ".join(name.split()), "file": None, "message": _message(child)})
        else:
            _nunit(child, suites, failed)  # <results> and other wrappers
    return failed


def _root(path):
    """The report's root element, or None when the file is missing, larger than MAX_REPORT_BYTES, unreadable or not
    XML."""
    path = Path(path)
    try:
        if not path.is_file() or path.stat().st_size > MAX_REPORT_BYTES:
            return None
        return ET.parse(path).getroot()
    except (ET.ParseError, OSError, ValueError):
        return None


def _is_nunit(root):
    return root.tag in ("test-results", "test-run") or root.find(".//test-case") is not None


def _failing_cases(root):
    """[(the test as failed_tests gives it, its element)] of a report's failing cases."""
    if root is None:
        return []
    if root.tag in ("testsuites", "testsuite"):
        failing = [c for c in root.iter("testcase") if any(x.tag in ("failure", "error") for x in c)]
        return list(zip(_junit(root), failing))
    failing = [c for c in root.iter("test-case") if (c.get("result") or "").lower() in NUNIT_FAILED]
    return list(zip(_nunit(root, [], []), failing)) if _is_nunit(root) else []


def known_lines(path):
    """Design 0097 (issue 324): each failing case's line as failure_text writes it, once per line of its message that
    names a failure, so a baseline knows every failure a case holds and not only the one shown."""
    return [line for test, case in _failing_cases(_root(path)) for x in map(_named, _message_lines(case))
            if NAMED_RE.search(x) for line in failure_text([dict(test, message=x)])]


def all_names(path):
    """Design 0097 (issue 312): the name of every test case of a report, passed or not, after its class or suites; None
    when the report cannot be read or is of neither format."""
    root = _root(path)
    if root is None:
        return None
    if root.tag in ("testsuites", "testsuite"):
        return [f"{c.get('classname') or ''} {c.get('name') or ''}".strip() for c in root.iter("testcase")]
    if not _is_nunit(root):
        return None
    return [x.get("name") or "" for x in root.iter() if x.tag in ("test-suite", "test-case")]


def has_cases(path):
    """Whether a report holds a test case, passed or not: Pester writes one with suites only when no file loaded. None
    when there is one that cannot be read; False with no report."""
    root = _root(path)
    if root is None:
        return None if Path(path).is_file() else False
    return any(x.tag in ("testcase", "test-case") for x in root.iter())


def failed_tests(path):
    """The failing tests of a JUnit or NUnit 2/3 report: [{"name", "file", "message"}], [] when it parsed and nothing
    failed. None when the file is missing, larger than MAX_REPORT_BYTES, unreadable, not XML, or neither format."""
    root = _root(path)
    if root is None:
        return None
    if root.tag in ("testsuites", "testsuite"):
        return _junit(root)
    return _nunit(root, [], []) if _is_nunit(root) else None


def positions_in(text):
    """The file positions in a text, as "<path>:<line>" with "/" for "\\", in order, without repeats."""
    found = []
    for m in POSITION_TEXT_RE.finditer(text or ""):
        pos = f"{m.group(1).replace(chr(92), '/')}:{m.group(2) or m.group(3)}"
        if pos not in found:
            found.append(pos)
    return found


def paths_in(text):
    """Design 0094 (issue 310): the relative paths a text names without a position, "/" for "\\", in order, without
    repeats."""
    found = []
    for m in BARE_PATH_RE.finditer(text or ""):
        path = m.group(1).replace(chr(92), "/")
        if path not in found:
            found.append(path)
    return found


def _case_text(case):
    """The whole failure text of a test case: its failure or error children's message and text, and TEXT_CHILDREN."""
    parts = []
    for node in case.iter():
        if node.tag in ("failure", "error"):
            parts += [node.get("message") or "", node.text or ""]
        elif node.tag in TEXT_CHILDREN or node.tag == "message":
            parts.append(node.text or "")
    return "\n".join(parts)


def failure_positions(path, bare_for=()):
    """Design 0070 (issue 246): {test name: ["<path>:<line>", ...]} for every failing test of a report, the name as
    failed_tests writes it, the positions from the whole failure text; tests with the same name share an entry.
    A test named in bare_for also gets the paths named with no position (design 0094, issue 310). {} when the report
    is missing, too large or unreadable."""
    found = {}
    for test, case in _failing_cases(_root(path)):
        mine, text = found.setdefault(test["name"], []), _case_text(case)
        more = positions_in(text) + (paths_in(text) if test["name"] in bare_for else [])
        mine += [p for p in more if p not in mine]
    return found


def failure_text(tests):
    """One line per failing test: "FAILED <name> [<file>] <message>", without the parts that are missing."""
    lines = []
    for t in tests:
        line = f"FAILED {t['name']}" + (f" [{t['file']}]" if t.get("file") else "")
        lines.append(line + (f" {t['message']}" if t.get("message") else ""))
    return lines


# ---------- the console ----------

MAX_SCAN_LINES = 200  # of each output stream
MAX_TAIL_LINES = 8  # of both together


def last_lines(out, err):
    """(the last 200 lines of stdout and then those of stderr, the last 8 of both). Each stream has its own share: a
    long stderr once left out the lines that name the failures (design 0128). They are not mixed by time of arrival,
    which would cut lines and change from run to run."""
    streams = [text.strip().splitlines() for text in (out, err)]
    rooms = [max(MAX_TAIL_LINES // 2, MAX_TAIL_LINES - len(other)) for other in reversed(streams)]
    return ([line for lines in streams for line in lines[-MAX_SCAN_LINES:]],
            [line for lines, room in zip(streams, rooms) for line in lines[-room:]])

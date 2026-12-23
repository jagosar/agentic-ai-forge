"""The test files a run wrote that no suite runs (design 0097, issue 312).

A test nobody runs looks like coverage and proves nothing. The runner reports of verify.tests and of the acceptance
command name every test that ran: a new test file none of whose tests they name is reported to a person. When the
reports cannot tell (none, unreadable, or one case per command), nothing is said.
"""
import re
import subprocess

from core import ROOT, TEST_PATH_RE, at_entity, ignored, source_files
from reports import all_names, has_cases, report_path

EACH = r"(?:\.each\s*(?:\((?:[^()]|\([^()]*\))*\)|`[^`]*`))?"  # it.each([...])('name')
JS_RE = re.compile(r"""(?<![\w$.])(?:it|test|specify)(?:\.(?!each\b)\w+)*""" + EACH
                   + r"""\s*\(\s*(['"`])((?:\\.|(?!\1).)+)\1""")
# What may stand between a test annotation and the test's name: its arguments, more annotations, comments, modifiers.
ANNOTATED = r"(?:\([^()\n]*\))?(?:\s*(?:@[\w.]+(?:\([^()\n]*\))?|#?\[[^\]\n]*\]|//[^\n]*))*[^(){};=]*?"
JVM_RE = re.compile(r"@(?:Test|ParameterizedTest)\b" + ANNOTATED + r"(\w+|`[^`\n]+`)\s*\(")
CS_RE = re.compile(r"\[(?:Fact|Theory|Test|TestCase|TestMethod)\b[^\]\n]*\]" + ANNOTATED + r"(\w+)\s*\(")
RUST_RE = re.compile(r"#\[(?:\w+::)*test\b[^\]\n]*\]" + ANNOTATED + r"fn\s+(\w+)")
PESTER_RE = re.compile(r"""^\s*It\s+(['"])((?:\1\1|(?!\1).)+)\1""", re.M | re.I)
FILLED_RE = re.compile(r"\$[{\w(]|%[sdifjoOp#]|<\w+>")  # a name filled in at run time: the report holds another text
NAME_RES = (  # (extensions, the pattern whose last group is the test's name)
    ((".py", ".rb"), re.compile(r"^\s*(?:async\s+)?def\s+(test_\w+)", re.M)),
    ((".go",), re.compile(r"^func\s+(Test\w+)\s*\(", re.M)),
    ((".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".mts", ".cts"), JS_RE),
    ((".ps1",), PESTER_RE),
    ((".java", ".kt"), JVM_RE),
    ((".cs",), CS_RE),
    ((".rs",), RUST_RE),
    ((".php",), re.compile(r"function\s+(test\w+)\s*\(", re.I)),
    ((".swift",), re.compile(r"func\s+(test\w+)\s*\(")),
)
# Test files that name themselves otherwise than TEST_PATH_RE expects: ATest.java, UserTests.cs, a.Tests.ps1.
TEST_NAME_RE = re.compile(r"(?:Tests?|IT)\.(?:java|kt|cs|php|swift)$|\.Tests\.ps1$")


def test_names(text, path):
    """The names of the tests a file declares, in order; [] for a language with no pattern. A name filled in at run
    time is left out: no report can be searched for it."""
    rx = next((rx for exts, rx in NAME_RES if path.endswith(exts)), None)
    names = []
    for m in rx.finditer(text) if rx else ():
        name = m.group(m.lastindex).strip("`")
        if rx is JS_RE:
            name = re.sub(r"\\(.)", r"\1", name)
        elif rx is PESTER_RE:
            name = name.replace(m.group(1) * 2, m.group(1))
        names += [] if FILLED_RE.search(name) else [name]
    return names


def _is_test(path):
    return bool(TEST_PATH_RE.search(path) or TEST_NAME_RE.search(path))


def _names_in(path):
    try:
        return test_names((ROOT / path).read_text(encoding="utf-8", errors="replace"), path)
    except OSError:
        return []


def _at_head():
    """The files of the last commit, or None when git cannot say."""
    try:
        out = subprocess.run(["git", "ls-tree", "-r", "--name-only", "-z", "HEAD"], cwd=ROOT, capture_output=True,
                             check=True).stdout
    except (subprocess.CalledProcessError, FileNotFoundError):
        return None
    return {p for p in out.decode("utf-8", "replace").split("\0") if p}


def ran_names(manifest, key):
    """The names in the report a command just wrote; None with no readable report."""
    rel = report_path(manifest, key)
    return all_names(ROOT / rel) if rel else None


def ran_any(manifest, key):
    """Whether the report a command just wrote holds a test, or cannot be read: a runner wrote it, since the flow
    deletes the old one before the command."""
    rel = report_path(manifest, key)
    return bool(rel) and has_cases(ROOT / rel) is not False


def _reported(manifest, phases):
    """Every test name of verify.tests and of acceptance, one per line, as each phase's own run reported them (`_names`:
    a replayed phase keeps those of the run it replays); None when a command of the two gave none."""
    keys = [k for k, cmd in (("tests", (manifest.get("verify") or {}).get("tests")),
                             ("acceptance", at_entity(manifest)["command"])) if cmd]
    by_name = {p.get("name"): p.get("_names") for p in phases}
    if not keys or not all(by_name.get(k) for k in keys):
        return None
    return "\n".join(name for k in keys for name in by_name[k])


def unrun_tests(manifest, phases=()):
    """The run's new test files whose tests no report names, sorted; [] when the reports cannot tell. A phase that
    passed on its retry left a report with only the tests it ran again."""
    if any(p.get("flaky") for p in phases):
        return []
    ran, head = _reported(manifest, phases), _at_head()
    if ran is None or head is None:
        return []

    def runs(names):
        return any(name in ran and re.search(r"(?<!\w)" + re.escape(name) + r"(?!\w)", ran) for name in names)

    files = [f for f in source_files() if _is_test(f) and not ignored(f, manifest.get("ignore", []))]
    new = {f: names for f in files if f not in head for names in [_names_in(f)] if names}
    unrun = sorted(f for f, names in new.items() if not runs(names))
    if not unrun or not (len(unrun) < len(new) or any(runs(_names_in(f)) for f in files if f in head)):
        return []
    return unrun

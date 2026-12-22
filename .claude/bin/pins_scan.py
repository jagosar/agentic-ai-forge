"""The pins scan of validate (design 0072, issue 242): the repository's tests that name a non-code file a package
changes, or an old value the plan declares in pins.literals. A hit in a test no package owns must be declared in
pins.untouched, or the plan is refused: an old test that pins what the cycle changes stops the run otherwise.
It imports core, plan_rules (design 0079: a plan older than the rule only warns) and the standard library.
"""
import json
import re
import subprocess

from core import ARCH, OWN_TESTS, ROOT, TEST_PATH_RE, at_entity, owns, qa_entity, source_files
from plan_rules import NO_VERSION, RULES_SINCE, version_errors, written_before  # noqa: F401 - version_errors

PIN_CODE_SUFFIXES = (".py", ".pyi", ".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx", ".svelte", ".vue", ".go", ".rs",
                     ".java", ".kt", ".cs", ".rb", ".php", ".swift", ".ps1", ".psm1", ".sh", ".c", ".h", ".cpp")
MIN_LITERAL = 3
SHAPE = 'pins: must be {"literals": [...], "untouched": [...]}.'
LITERAL_SHAPE = "pins.literals[{}]: a string of at least 3 characters."
UNTOUCHED_SHAPE = 'pins.untouched[{}]: {{"file", "reason"}}, both non-empty strings.'
ENDING = "and no package owns it: assign it to the package that updates it, or list it in pins.untouched with the " \
         "reason it stays"


def _pins(manifest):
    pins = manifest.get("pins")
    return pins if isinstance(pins, dict) else {}


def _candidates(manifest):
    """[(path, WP id)]: package entries that are not folders and whose suffix is not a code file's."""
    return [(f, wp["id"]) for wp in manifest.get("work_packages", []) if isinstance(wp, dict) and "id" in wp
            for f in wp.get("files", []) if isinstance(f, str) and not f.endswith("/")
            and not f.lower().endswith(PIN_CODE_SUFFIXES)]


def _literals(manifest):
    found = _pins(manifest).get("literals")
    return [x for x in found if isinstance(x, str) and len(x) >= MIN_LITERAL] if isinstance(found, list) else []


def test_files(manifest, files):
    """The test files among `files`: matched by TEST_PATH_RE, or owned by the acceptance or QA zone; sorted."""
    zones = list(at_entity(manifest)["files"]) + list(qa_entity(manifest)["files"])
    return sorted(rel for rel in files if TEST_PATH_RE.search(rel) or any(owns(z, rel) for z in zones))


def _pattern(path, names):
    """The regex a test names a changed file with: its path, or also its bare name when that name is unique."""
    alternatives = [r"(?<![\w./-])" + re.escape(path) + r"(?![\w.-])"]
    name = path.rsplit("/", 1)[-1]
    if not path.startswith(".claude/") and names.count(name) == 1 and name != path:
        alternatives.append(r"(?<![\w.-])" + re.escape(name) + r"(?![\w.-])")
    return re.compile("|".join(alternatives))


def in_head():
    """The files of HEAD, or None without git or a first commit (design 0081, issue 263): a test that is not in HEAD
    is new in this cycle, such as the acceptance tests its wave 0 wrote, so it pins no old value."""
    try:
        r = subprocess.run(["git", "ls-tree", "-r", "--name-only", "-z", "HEAD"], cwd=ROOT, capture_output=True)
    except OSError:
        return None
    return set(r.stdout.decode("utf-8", "replace").split("\0")) - {""} if r.returncode == 0 else None


def plan_title():
    """The first line of architecture.md: an amended plan keeps it, a new plan has its own."""
    try:
        return ARCH.read_text(encoding="utf-8").split("\n", 1)[0].strip()
    except OSError:
        return None


def own_tests():
    """The files the runs of this plan wrote (design 0098, issue 330); empty for another plan's record or a broken
    one."""
    try:
        found = json.loads(OWN_TESTS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return set()
    mine = isinstance(found, dict) and found.get("plan") == plan_title() and isinstance(found.get("files"), list)
    return {f for f in found["files"] if isinstance(f, str)} if mine else set()


def before_run(rel, own):
    """The text a test file had before this cycle's run: HEAD's for a file a run wrote ("" when HEAD has none), else the
    one on disk; None when it cannot be read."""
    if rel not in own:
        return _read(rel)
    try:
        r = subprocess.run(["git", "show", f"HEAD:./{rel}"], cwd=ROOT, capture_output=True)
    except OSError:
        return ""
    return r.stdout.decode("utf-8", "replace") if r.returncode == 0 else ""


def _read(rel):
    try:
        return (ROOT / rel).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None


def pin_hits(manifest, texts=None, files=None):
    """[{"test", "names", "wp"}] of the tests that name a changed non-code file (its path in "names") or a declared
    literal (the literal, wp None); sorted. [] before listing any file when nothing qualifies (design 0072)."""
    candidates, literals = _candidates(manifest), _literals(manifest)
    if not candidates and not literals:
        return []
    files = source_files() if files is None else list(files)
    present = set(files)
    names = [rel.rsplit("/", 1)[-1] for rel in files]
    changed = [(path, wid, _pattern(path, names)) for path, wid in candidates if path in present]
    if texts is None:
        old = in_head()
        texts = {rel: _read(rel) for rel in test_files(manifest, files) if old is None or rel in old}
    hits = set()
    for test, text in texts.items():
        if text is None:
            continue
        hits |= {(test, path, wid) for path, wid, pattern in changed if test != path and pattern.search(text)}
        hits |= {(test, literal, None) for literal in literals if literal in text}
    return [{"test": t, "names": n, "wp": w} for t, n, w in sorted(hits, key=lambda h: (h[0], h[1]))]


def pins_errors(manifest):
    """One error per hit whose test no package owns and pins.untouched does not declare; none for a plan written
    before the pins rule (design 0079), whose hits plan_rules prints as warnings."""
    return [] if written_before(manifest, "pins") else pins_hit_lines(manifest)


def plan_rule_warnings(manifest):
    """Design 0079: a plan with no flow_version, once; and, for a plan written before the pins rule, its hits."""
    warnings = [] if "flow_version" in manifest else [NO_VERSION]
    if written_before(manifest, "pins"):
        warnings += [f"written before {RULES_SINCE['pins']} (a warning for this plan): {line}"
                     for line in pins_hit_lines(manifest)]
    return warnings


def pins_hit_lines(manifest):
    """The text of each hit whose test no package owns and pins.untouched does not declare."""
    owned = [f for wp in manifest.get("work_packages", []) if isinstance(wp, dict)
             for f in wp.get("files", []) if isinstance(f, str)]
    untouched = {u.get("file") for u in _pins(manifest).get("untouched") or [] if isinstance(u, dict)}
    errors = []
    for hit in pin_hits(manifest):
        if hit["test"] in untouched or any(owns(f, hit["test"]) for f in owned):
            continue
        what = (f"names {hit['names']} (changed by {hit['wp']})" if hit["wp"] else
                f"names '{hit['names']}' (a literal the plan changes)")
        errors.append(f"pins: {hit['test']} {what}, {ENDING}")
    return errors


def _declared(entry):
    """A well-formed pins.untouched entry: a file and a reason, both non-empty strings."""
    return isinstance(entry, dict) and all(isinstance(entry.get(k), str) and entry[k].strip()
                                           for k in ("file", "reason"))


def pins_shape_errors(manifest):
    """[] without pins; else one error per malformed part."""
    if "pins" not in manifest:
        return []
    pins = manifest["pins"]
    if not isinstance(pins, dict) or set(pins) - {"literals", "untouched"}:
        return [SHAPE]
    errors = []
    literals, untouched = pins.get("literals", []), pins.get("untouched", [])
    if not isinstance(literals, list) or not isinstance(untouched, list):
        return [SHAPE]
    errors += [LITERAL_SHAPE.format(i) for i, x in enumerate(literals)
               if not isinstance(x, str) or len(x) < MIN_LITERAL]
    errors += [UNTOUCHED_SHAPE.format(i) for i, u in enumerate(untouched) if not _declared(u)]
    return errors

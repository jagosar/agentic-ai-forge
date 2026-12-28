"""When a whole green of this run still stands (design 0125, issues 387 and 384): every file that changed since is one
that its command does not read. For the acceptance command, QA's own zone; for the tests and the acceptance, the
documents that the manifest declares, once the tests that read them pass. In doubt, the whole command runs.
Deterministic; no model.
"""
import re
import time

import command_log
import reuse
from core import ROOT, TEST_PATH_RE, at_entity, owns, qa_entity, symbol_re
from scoping import scope_argv

DOCUMENT_EXTS = (".md", ".markdown", ".rst", ".adoc")  # not .txt: requirements.txt and CMakeLists.txt are none
EVERYTHING = ("", ".", "..", "...", "*", "**")
SHAPE = 'documents: must be {"files": [documents, or folders ending in /], "read_by": [test files]}, and nothing else.'


def _folder(zone):
    return zone.rstrip("/")


def _inside(path, zone):
    return path == _folder(zone) or path.startswith(_folder(zone) + "/")


def _paths(manifest):
    """The words of the acceptance command after its program, each as the path it may be."""
    words = command_log._argv(at_entity(manifest)["command"] or "") or []
    paths = [w.split("=", 1)[-1].split("::")[0].replace("\\", "/") for w in words[1:]]
    return [re.sub(r"^(?:\./)+|(?:/(?:\.\.\.|\*\*?)?)+$", "", p) for p in paths]


def _own(manifest):
    """The words of the acceptance command that are of its own zone."""
    return [p for p in _paths(manifest) if any(_inside(p, z) for z in at_entity(manifest)["files"])]


def names_its_zone(manifest):
    """Whether the acceptance command names files of its own zone and nothing that holds QA's."""
    at, qa = at_entity(manifest)["files"], qa_entity(manifest)["files"]
    if any(_inside(_folder(a), b) or _inside(_folder(b), a) for a in at for b in qa):
        return False
    wide = any(p in EVERYTHING or p.startswith("../") or any(_inside(p, z) or _inside(_folder(z), p) for z in qa)
               for p in _paths(manifest))
    return bool(_own(manifest)) and not wide


def _text(path):
    """A file's text, in lower case; without the NUL that UTF-16 puts beside each letter."""
    return (ROOT / path).read_bytes().replace(b"\0", b"").decode("utf-8", errors="replace").replace("\\", "/").lower()


def _of_qa(manifest, changed, files):
    """The changed files of QA's zone, when the acceptance command does not read them; else none."""
    at, qa = at_entity(manifest)["files"], qa_entity(manifest)["files"]
    found = {p for p in changed if any(owns(z, p) for z in qa)}
    if not found or not names_its_zone(manifest) or any(word in p for word in _own(manifest) for p in found):
        return set()
    folders = "|".join(re.escape(_folder(z).lower()) for z in qa)
    named = re.compile(rf"(?<![\w-])(?:{folders})/|[\"'`](?:{folders})[\"'`]")
    return set() if any(named.search(_text(p)) for p in files if any(owns(z, p) for z in at)) else found


def _declared(manifest):
    """(files, read_by) of the manifest's documents; ([], []) with none."""
    documents = manifest.get("documents") or {}
    return documents.get("files") or [], documents.get("read_by") or []


def _is_document(manifest, path):
    return path.lower().endswith(DOCUMENT_EXTS) and any(owns(z, path) for z in _declared(manifest)[0])


def _names(manifest, documents, files):
    """The files of code or of a test zone, but those of read_by, that name one of the documents."""
    if not documents:
        return []
    names = "|".join(re.escape(p.rsplit("/", 1)[-1].lower()) for p in sorted(documents))
    rx, zones = re.compile(rf"(?<![\w-])(?:{names})(?!\w)"), at_entity(manifest)["files"] + qa_entity(manifest)["files"]
    return [p for p in files if p not in _declared(manifest)[1] and not p.startswith(".claude/")
            and not p.endswith(DOCUMENT_EXTS)
            and (symbol_re(p) or TEST_PATH_RE.search(p) or any(owns(z, p) for z in zones)) and rx.search(_text(p))]


def spared(manifest, key, changed, files):
    """(the changed files of QA's zone, the changed documents) that the command of that key does not read."""
    documents = {p for p in changed if _is_document(manifest, p)}
    documents = set() if _names(manifest, documents, files) else documents
    return _of_qa(manifest, changed, files) if key == "acceptance" else set(), documents


def _forms(manifest, key):
    """[(a file of read_by that runs under that key, the command with {files} or None)]"""
    at = at_entity(manifest)
    ours = [(p, any(owns(z, p) for z in at["files"])) for p in _declared(manifest)[1]]
    return [(p, at["files_command"] if accepted else manifest.get("scoped_tests")) for p, accepted in ours
            if accepted == (key == "acceptance")]


def _readers_pass(manifest, key, by, timeout, files):
    """Whether each test that reads the documents passes, one by one, within the time."""
    start = time.monotonic()
    for path, form in _forms(manifest, key):
        left = round(timeout - (time.monotonic() - start))
        if not form or path not in files or left < 1:
            return False
        result = command_log.run_logged(manifest, key, scope_argv(form, [path]), by, left)
        if result["code"] or not result.get("ran"):
            return False
    return True


def held(manifest, key, argv, by, timeout):
    """run_logged's result of a whole command, from its last green in this run, when it does not read what changed
    since; else None. May run the tests of `read_by`."""
    if not reuse._is_whole(manifest, key, argv):
        return None
    kept = reuse._read(reuse._green(key, argv))
    before, entry = kept.get("files"), kept.get("entry")
    files = reuse._digest() if isinstance(before, dict) and isinstance(entry, str) else None
    stored = command_log._stored(command_log.CACHE_DIR / entry) if files is not None else None
    if stored is None or kept.get("outputs") != command_log._outputs_now(manifest):
        return None
    changed = reuse.changed_since(before, files)
    qa, documents = spared(manifest, key, changed, files)
    if not changed or changed - qa - documents or documents and not _readers_pass(manifest, key, by, timeout, files):
        return None
    said = f"reused: a whole green of this run; since then only {len(changed)} file(s) that it does not read changed"
    return dict(stored, tail=[said], seconds=0.0, cached=True, kept=kept.get("seconds") or 0.0)


def _bad_path(path):
    from manifest_check import relative_path  # it imports this module
    return not relative_path(path) or "\\" in path


def documents_errors(manifest):
    """documents, when given: its shape, documents outside the test zones, and tests that can run by themselves."""
    if "documents" not in manifest:
        return []
    given = manifest["documents"]
    lists = [given.get("files"), given.get("read_by")] if isinstance(given, dict) and len(given) == 2 else [None]
    if not all(isinstance(v, list) and all(isinstance(p, str) for p in v) for v in lists) or not lists[0]:
        return [SHAPE]
    errors = [f"documents: '{p}' must be a relative path, with forward slashes and no '..'."
              for v in lists for p in v if _bad_path(p)]
    zones = at_entity(manifest)["files"] + qa_entity(manifest)["files"]
    for path in lists[0]:
        if not path.endswith("/") and not path.lower().endswith(DOCUMENT_EXTS):
            errors.append(f"documents: '{path}' is no document ({', '.join(DOCUMENT_EXTS)}) nor a folder ending in /.")
        if any(_inside(_folder(path), z) or _inside(_folder(z), path) for z in zones):
            errors.append(f"documents: '{path}' is in a test zone, whose files the tests may read.")
    for key, field in (("acceptance", "acceptance.files_command"), ("tests", "scoped_tests")):
        for path, form in _forms(manifest, key):
            if path.endswith("/"):
                errors.append(f"documents: read_by: '{path}' must be a test file, not a folder.")
            elif not form:
                errors.append(f"documents: read_by: '{path}' needs {field}, which runs it by itself.")
    return errors


def documents_warnings(manifest):
    """The files that name a declared document and are not in read_by: each change of it runs the whole suites."""
    files = reuse._digest() if manifest.get("documents") else None
    found = _names(manifest, {p for p in files if _is_document(manifest, p)}, files) if files else []
    return [f"documents: {', '.join(found[:5])} name(s) a declared document and is not in read_by, so a change of that "
            "document runs the whole suites. List the tests that read it."] if found else []

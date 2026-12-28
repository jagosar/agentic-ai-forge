"""When a whole green of this run still stands (design 0125, issues 387 and 384): every file that changed since is one
that its command does not read. For the acceptance command, QA's own zone; for the tests and the acceptance, the
documents that the manifest declares, once the tests that read them pass. In doubt, the whole command runs.
Deterministic; no model.
"""
import re
import time
from pathlib import PurePosixPath

import command_log
import reuse
from core import ROOT, TEST_PATH_RE, at_entity, owns, qa_entity
from scoping import scope_argv

DOCUMENT_EXTS = (".md", ".markdown", ".rst", ".adoc")  # not .txt: requirements.txt and CMakeLists.txt are none
CODE_EXTS = tuple(".py .pyi .js .jsx .mjs .cjs .ts .tsx .mts .cts .vue .svelte .go .rs .java .kt .kts .groovy .gradle "
                  ".cs .fs .vb .rb .php .swift .ps1 .psm1 .psd1 .sh .bash .bat .cmd .c .h .cc .cpp .hpp .m .scala "
                  ".dart .ex .exs .lua .pl .r .sql .html .feature .robot .ini .cfg "
                  ".astro .razor .cshtml .erb .hbs .mdx".split())
# Files that say nothing of what a command loads.
SILENT_RE = re.compile(r"^\.claude/|^\.git(?:hub|lab)/.*\.ya?ml$|(?:^|/)(?:\.gitlab-ci\.yml|\.(?:git|docker)\w*ignore|"
                       r"\.gitattributes|CODEOWNERS)$")
# Their hashes may hold any two letters.
LOCK_RE = re.compile(r"(?:^|/)(?:package-lock\.json|pnpm-lock\.yaml|go\.sum|[^/]+\.lock)$")
EVERYTHING = ("", ".", "..", "...", "*", "**")
# The only forms of a command whose paths are read as such: a runner, by itself, after a wrapper or after `-m`; `go
# test`; and a script given to its interpreter. Any other may be a task, whose command is elsewhere. Mocha, ava
# and playwright are left out: they add the files of their configuration to those of the command.
PATH_RUNNERS = frozenset("pytest py.test unittest jest vitest phpunit rspec".split())
WRAPPERS = (("npx",), ("uvx",), ("uv", "run"), ("poetry", "run"), ("bundle", "exec"), ("pnpm", "exec"))
INTERPRETER_RE = re.compile(r"node|ruby|php|bash|sh|pwsh|powershell|py|python[\d.]*")
SCRIPT_RE = re.compile(r"(?i)\.(?:py|[cm]?[jt]s|sh|bash|ps1|rb|php)$")
SUBCOMMANDS = {"vitest": ("run", "watch"), "unittest": ("discover",)}
# The options after which a word is still a path to run: these take no value, or take the folder.
PLAIN_OPTIONS = frozenset("-s --start-directory -q -v -vv -x -race --quiet --silent --verbose --ci --run -Path "
                          "--".split())
PATTERN_RE = re.compile(r"[*?\[{|()^$+]")  # of a shell or of a regular expression
DOCUMENT_KIND_RE = re.compile(r"\*\.(?:md|markdown|rst|adoc)\b")
SCRIPT_OPTIONS = ("-Path", "-v", "--")  # the same, for a script or `go test`
SETTINGS_EXTS = (".ini", ".cfg", ".toml")  # where a runner of doctests is told their kind
READERS_ROOM = 1.1  # of the green's seconds, what is left for the whole command when a reader fails; not measured
SHAPE = 'documents: must be {"files": [documents, or folders ending in /], "read_by": [test files]}, and nothing else.'


def _folder(zone):
    return zone.rstrip("/")


def _inside(path, zone):
    return path == _folder(zone) or path.startswith(_folder(zone) + "/")


def _path(word):
    """A word of a command as the path it may be."""
    word = word.split("=", 1)[-1].split("::")[0].replace("\\", "/")
    return re.sub(r"^(?:\./)+|(?:/(?:\.\.\.|\*\*?)?)+$", "", word)


def _program(word):
    return re.sub(r"\.(?:exe|cmd|bat|js|mjs|phar)$", "", word.replace("\\", "/").rsplit("/", 1)[-1].lower())


def _after_interpreter(words):
    """_arguments of a command that starts with an interpreter: `words` are those after it."""
    for n, word in enumerate(words):
        if word == "-m":
            return (words[n + 2:], True) if "".join(words[n + 1:n + 2]) in PATH_RUNNERS else None
        if word.lower() == "-file":
            return words[n + 2:], False
        if not word.startswith("-"):
            if _program(word) in PATH_RUNNERS:
                return words[n + 1:], True
            package = {"node_modules", "vendor"} & set(_path(word).split("/"))  # a tool that is not in the list
            return (words[n + 1:], False) if SCRIPT_RE.search(word) and not package else None
    return None


def _arguments(manifest):
    """(the words that the acceptance command gives its runner, whether a bare word is a path for it), or None when it
    is not known what it runs."""
    words = command_log._argv(at_entity(manifest)["command"] or "") or []
    programs = tuple(_program(w) for w in words)
    start = next((len(w) for w in WRAPPERS if programs[:len(w)] == w), 0)
    words, programs = words[start:], programs[start:]
    if not words:
        return None
    if INTERPRETER_RE.fullmatch(programs[0]):
        found = _after_interpreter(words[1:])
    elif programs[0] in PATH_RUNNERS:
        found = words[1:], True
    else:
        found = (words[2:], False) if programs[0] == "go" and words[1:2] == ["test"] else None
    if found and found[0]:
        runner = next((p for p in programs if p in PATH_RUNNERS), None)
        if found[0][0] in SUBCOMMANDS.get(runner, ()):
            found = found[0][1:], True
    return found


def _is_path(before, word, bare):
    """Whether a word is a path to run: not an option, nor the value of one."""
    return not word.startswith("-") and (bare or "/" in word or "\\" in word) \
        and (not before.startswith("-") or "=" in before or before in (PLAIN_OPTIONS if bare else SCRIPT_OPTIONS))


def _folder_rx(manifest):
    """QA's folder in a text: its name as a whole word, or in a path in any case."""
    names = "|".join(re.escape(_folder(z).rsplit("/", 1)[-1]) for z in qa_entity(manifest)["files"])
    return re.compile(rf"(?<![\w-])(?:(?:{names})(?![\w-])|(?i:{names})[/\\])")


def _wide(manifest, before, word):
    """Whether a word of the command, an option's value too, may take files of QA's zone."""
    path, qa = _path(word), qa_entity(manifest)["files"]
    if PATTERN_RE.search(word):  # a runner may read it as a regular expression; unittest's -p is a name in the folder
        return before not in ("-p", "--pattern")
    return path in EVERYTHING or ".." in path.split("/") or bool(_folder_rx(manifest).search(word)) \
        or any(_inside(path, z) or _inside(_folder(z), path) for z in qa)


def _leaves(word):
    """Whether a word is an absolute path, which may be the repository's or a folder that holds it."""
    return bool(re.match(r"/|[A-Za-z]:/", _path(word)))


def names_its_zone(manifest):
    """Whether the acceptance command is told to run paths of its own zone, and nothing that holds QA's."""
    at, qa = at_entity(manifest)["files"], qa_entity(manifest)["files"]
    found = _arguments(manifest)
    if found is None or any(_inside(_folder(a), b) or _inside(_folder(b), a) for a in at for b in qa):
        return False
    words, bare = found
    pairs = list(zip(["", *words], words))
    own = any(_is_path(*pair, bare) and any(_inside(_path(pair[1]), z) for z in at) for pair in pairs)
    whole = command_log._argv(at_entity(manifest)["command"])  # with the script, and what its interpreter loads
    wide = any(_wide(manifest, *pair) for pair in zip(["", *whole], whole))
    return own and not wide and not any(map(_leaves, whole[1:]))


def _finds(rx, path):
    """Whether the file's text has it. In doubt, as when the file has just gone, it does. A binary has none; UTF-16,
    which Windows PowerShell writes, starts with its mark."""
    try:
        data = (ROOT / path).read_bytes()
    except OSError:
        return True
    if b"\0" in data and not data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return False
    return bool(rx.search(data.replace(b"\0", b"").decode("utf-8", errors="replace")))


def why_repeated(manifest, changed, files):
    """Why the acceptance command may read those files of QA's zone, or None when it does not."""
    at, qa = at_entity(manifest)["files"], qa_entity(manifest)["files"]
    if not names_its_zone(manifest):
        return "its command does not name a path of its own zone, or may take QA's too"
    words = [re.escape(_path(w).lower()).replace(r"\.", ".") for w in _arguments(manifest)[0] if not w.startswith("-")]
    pattern = next((p for p in sorted(changed) for w in words if re.search(w, (ROOT / p).as_posix().lower())), None)
    if pattern:
        return f"its command may take {pattern}"
    alone = next((p for p in sorted(changed) if p in qa), None)
    if alone:
        return f"{alone} is in no folder of QA's, and a runner may load it for where it is"
    mock = next((p for p in sorted(changed) if "__mocks__" in p.split("/")), None)
    if mock:
        return f"jest may give {mock} to every test"
    used, zones = _folder_rx(manifest), "|".join(re.escape(_folder(z)) for z in qa)
    locked = re.compile(rf"(?<![\w+/=-])(?:{zones})(?![\w+=-])")
    told = {_path(w) for w in command_log._argv(at_entity(manifest)["command"])}
    user = next((p for p in sorted(files) if not any(owns(z, p) for z in qa)
                 and (p in told or any(owns(z, p) for z in at)
                      or not SILENT_RE.search(p) and not p.lower().endswith(DOCUMENT_EXTS))
                 and _finds(locked if LOCK_RE.search(p) else used, p)), None)
    return f"{user} names QA's folder" if user else None


def of_qa(manifest, changed):
    return {p for p in changed if any(owns(z, p) for z in qa_entity(manifest)["files"])}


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
    names = "|".join(re.escape(p.rsplit("/", 1)[-1]) for p in sorted(documents))
    rx = re.compile(rf"(?i)(?<![\w-])(?:{names})(?!\w)")
    zones = at_entity(manifest)["files"] + qa_entity(manifest)["files"]
    return [p for p in sorted(files) if p not in _declared(manifest)[1] and not p.startswith(".claude/")
            and not p.lower().endswith(DOCUMENT_EXTS) and (p.lower().endswith(CODE_EXTS) or TEST_PATH_RE.search(p)
                                                           or any(owns(z, p) for z in zones)) and _finds(rx, p)
            or p.lower().endswith(SETTINGS_EXTS) and _finds(DOCUMENT_KIND_RE, p)]


def _named_by_command(manifest, key, documents):
    """Whether the command itself names one of the documents, a folder that holds one, however deep, or their kind."""
    text = " ".join(command_log._argv(reuse._commands(manifest).get(key) or "") or []).replace("\\", "/").lower()
    folders = {parent.as_posix() for p in documents for parent in PurePosixPath(p.lower()).parents} - {"."}
    return any(ext in text for ext in DOCUMENT_EXTS) or any(_path(word) in EVERYTHING for word in text.split()) \
        or any(re.search(rf"(?<![\w-]){re.escape(folder)}(?![\w-])", text) for folder in folders)


def spared(manifest, key, changed, files):
    """(the changed files of QA's zone, the changed documents) that the command of that key does not read."""
    documents = {p for p in changed if _is_document(manifest, p)}
    if documents and (_named_by_command(manifest, key, documents) or _names(manifest, documents, files)):
        documents = set()
    qa = of_qa(manifest, changed) if key == "acceptance" else set()
    return set() if qa and why_repeated(manifest, qa, files) else qa, documents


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
        argv = scope_argv(form, [path]) if form else None
        if argv is None or reuse._is_whole(manifest, key, argv) or path not in files or left < 1:
            return False  # the test may be the whole command itself, which is about to run
        result = command_log.run_logged(manifest, key, argv, by, left)
        if result["code"] or not result.get("ran"):
            return False
    return True


def held(manifest, key, argv, by, timeout):
    """run_logged's result of a whole command, with the seconds `kept`, from its last green in this run, when it does
    not read what changed since; else None. May run the tests of `read_by`, in the time the whole one does not need."""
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
    if not changed or changed - qa - documents:
        return None
    took = kept.get("seconds") or 0.0
    if documents and not _readers_pass(manifest, key, by, timeout - READERS_ROOM * took, files):
        return None
    said = f"reused: a whole green of this run; since then only {len(changed)} file(s) that it does not read changed"
    return dict(stored, tail=[said], seconds=0.0, cached=True, kept=took)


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
    zones = [at_entity(manifest)["files"], qa_entity(manifest)["files"]]
    if not all(isinstance(z, list) and all(isinstance(p, str) for p in z) for z in zones):
        return errors  # said elsewhere
    zones = zones[0] + zones[1]
    for path in lists[0]:
        if not path.endswith("/") and not path.lower().endswith(DOCUMENT_EXTS):
            errors.append(f"documents: '{path}' is no document ({', '.join(DOCUMENT_EXTS)}) nor a folder ending in /.")
        if any(_inside(_folder(path), z) or _inside(_folder(z), path) for z in zones):
            errors.append(f"documents: '{path}' is in a test zone, whose files the tests may read.")
    verify = manifest.get("verify")
    tests = isinstance(verify, dict) and verify.get("tests")
    for key, field in (("acceptance", "acceptance.files_command"), ("tests", "verify.tests and scoped_tests")):
        for path, form in _forms(manifest, key):
            if path.endswith("/"):
                errors.append(f"documents: read_by: '{path}' must be a test file, not a folder.")
            elif not form or key == "tests" and not tests:
                errors.append(f"documents: read_by: '{path}' needs {field}, to run by itself.")
    return errors


def documents_warnings(manifest):
    """The files that name a declared document and are not in read_by: each change of it runs the whole suites."""
    files = reuse._digest() if manifest.get("documents") else None
    found = _names(manifest, {p for p in files if _is_document(manifest, p)}, files) if files else []
    return [f"documents: {', '.join(found[:5])} name(s) a declared document and is not in read_by, so a change of that "
            "document runs the whole suites. List the tests that read it."] if found else []

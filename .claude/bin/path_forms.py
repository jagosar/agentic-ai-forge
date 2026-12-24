"""The paths of a tool's output in one form: whole, from the repository's root (design 0105, issue 347).

A tool prints a file as it sees it: with backslashes, quoted with them doubled, absolute, with ./ before it, or relative
to the folder it ran in. The readers of a failure look for the whole path a package owns, so they read the text through
`whole` first. Deterministic; no model.
"""
import functools
import os
import re
import subprocess

from pathlib import Path

from core import ROOT, at_entity, owns, qa_entity, source_files, wps

# The path may not start with another ./ or ../: the prefix takes them all, or a long run of them is read again
# and again.
PATH_RE = re.compile(r"(?<![\w./+@-])((?:\.\.?/)*)(?!\.\.?/)([\w.+@-]+(?:/[\w.+@-]+)*\.[A-Za-z]\w*)(?![\w-])")
BACKSLASHES_RE = re.compile(r"\\+")
PATH_CHARS = re.compile(r"[\w./+@-]")


@functools.lru_cache(maxsize=1)
def repo_files():
    """git's tracked and untracked files that are not ignored, every folder included: a file left out could not be
    counted. Without those deleted from the working tree, which the index still lists: a moved file would count
    twice. core.source_files() without git. Kept for the life of the process."""
    def listed(*flags):
        out = subprocess.run(["git", "ls-files", *flags, "-z"], cwd=ROOT, capture_output=True, check=True).stdout
        return [p for p in out.decode("utf-8", errors="replace").split("\0") if p]
    try:
        gone = set(listed("--deleted"))
        # each path once: git lists an unmerged one once per stage, and a path listed twice would be two candidates
        return tuple(dict.fromkeys(p for p in listed("-co", "--exclude-standard") if p not in gone))
    except (subprocess.CalledProcessError, OSError):
        return tuple(source_files())


def _by_name(files):
    """{file name: [paths]}: a path's candidates are among the files of its own name."""
    found = {}
    for path in files:
        found.setdefault(path.rsplit("/", 1)[-1], []).append(path)
    return found


@functools.lru_cache(maxsize=1)
def _repo_index():
    return _by_name(repo_files())


def owned(manifest):
    """Every pattern somebody owns: the packages' files, the acceptance zone's and QA's."""
    zones = at_entity(manifest)["files"] + qa_entity(manifest)["files"]
    return [f for wp in wps(manifest).values() for f in wp.get("files", []) if isinstance(f, str)] + list(zones)


def _plain(text):
    """Every run of backslashes as one "/": a quoted path doubles them. A "//" the tool wrote itself stays."""
    return BACKSLASHES_RE.sub("/", text)


def _index(files):
    """The files by name: the repository's, kept for the process, or those of the list given."""
    if files is not None:
        return _by_name(files)
    try:
        return _repo_index()
    except (OSError, ValueError):
        return {}


def _is_tail(match, named, owned):
    """Whether the match is the end of a whole path already written before it: a folder with a blank or another
    character a path of PATH_RE cannot hold (`src/My Component/index.tsx`) cuts the path in two."""
    line = match.string[match.string.rfind("\n", 0, match.start()) + 1:match.end()]
    path = match.group(2)

    def starts(at):  # a whole path begins there: before the match, and after something that is no part of a path
        return 0 <= at < len(line) - len(path) and not (at and PATH_CHARS.match(line[at - 1]))

    files = [f for f in (*named, *(p for p in owned if not p.endswith("/"))) if line.endswith(f)]
    if any(starts(len(line) - len(f)) for f in files):
        return True
    begins = len(line) - len(path)  # an owned folder counts when it holds the place where the match begins
    return any(starts(m.start()) and m.end() >= begins
               for p in owned if p.endswith("/") for m in re.finditer(re.escape(p), line))


def _beside(match, index):
    """A path with ./ or ../ before it, read from the folder of the file its line names whole: that path when it is a
    file of the repository, "" when it is not (the import is broken there, and no other file is meant), None when
    the line names no file."""
    text = match.string
    start = text.rfind("\n", 0, match.start()) + 1
    end = text.find("\n", match.end())
    line = text[start:len(text) if end < 0 else end]
    for other in PATH_RE.finditer(line):
        prefix, path = other.groups()
        if prefix or start + other.start() == match.start() or path not in index.get(path.rsplit("/", 1)[-1], ()):
            continue
        parts = path.split("/")[:-1]
        for step in (match.group(1) + match.group(2)).split("/"):
            if step == "..":
                if not parts:
                    return ""
                parts.pop()
            elif step != ".":
                parts.append(step)
        found = "/".join(parts)
        return found if found in index.get(parts[-1], ()) else ""
    return None


def whole(text, owned=(), files=None):
    """The text with "\\" as "/", the root removed and each path that names one file of the repository written whole. A
    path is known when it is a file of the list or somebody owns it; a known path with nothing before it stays, a bare
    file name too, and any other is replaced when exactly one candidate ends with it. Never raises."""
    from findings import _without_root  # here, not at the top: the hook loads this module, and findings is heavy
    text = _plain(text)
    for root in dict.fromkeys((ROOT, ROOT.resolve())):  # a tool prints the real folder of a link or a short name
        text = _without_root(text, _plain(root.as_posix()))
    index = _index(files)

    def resolve(match):
        prefix, path = match.groups()
        named = index.get(path.rsplit("/", 1)[-1], ())
        is_known = path in named or any(owns(pattern, path) for pattern in owned)
        if not prefix and (is_known or "/" not in path or _is_tail(match, named, owned)):
            return match.group(0)
        if prefix:  # an import written from the file its line names is that file's, found or not
            beside = _beside(match, index)
            if beside is not None:
                return beside or match.group(0)
        end = "/" + path
        candidates = [f for f in named if f.endswith(end)] + ([path] if is_known else [])
        return candidates[0] if len(candidates) == 1 else match.group(0)

    return PATH_RE.sub(resolve, text)


def files_under(entry):
    """The files under an entry of acceptance.build (a folder ends in /), without .git's. os.walk skips a folder that
    vanishes meanwhile, as one a build empties."""
    if not isinstance(entry, str):
        return []
    path = ROOT / entry
    if not entry.endswith("/"):
        return [path] if path.is_file() else []
    found = []
    for folder, names, files in os.walk(path):
        names[:] = [n for n in names if n != ".git"]
        found += [Path(folder) / f for f in files if f != ".git"]
    return found

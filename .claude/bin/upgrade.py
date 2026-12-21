"""Upgrades of a repo that has an older flow: which files are intact, what blocks a write, what changed.

`agentic.py install` uses it. A file is intact when its content is one the flow shipped at some point, as recorded in
.claude/flow-history.json (built from the flow's git history by `agentic.py flow-history`). That is what lets a repo
created from the template, which has no install record, upgrade as safely as one installed by the plugin.
"""
import fnmatch
import hashlib
import re
import json
import subprocess
from pathlib import Path

# Files the template copies besides the flow itself: refreshed only where they already exist and are intact.
EXTRA_GLOBS = [".claude/bin/test_*.py", ".claude/bin/testutil.py", ".claude/bin/test_workflow.mjs", ".claude/bin/conformance.json",
               ".claude/bin/fixtures/*", ".claude/bin/fixtures/reports/*", ".github/workflows/agentic-flow-ci.yml",
               ".github/workflows/reset-readme.yml", "plugin/commands/*.md", ".claude-plugin/*.json"]

# The release tags: TAG_PREFIX + the version in .claude-plugin/plugin.json.
TAG_PREFIX = "agentic-flow--v"

# What a user upgrading from an older version must know, by the version that introduced it.
from upgrade_notes import NOTES  # noqa: E402,F401 - the release notes (design 0080)


def leftovers(shipped, present):
    """The template's leftovers to install: those already present, and the whole test suite of the flow (tests,
    fixtures, conformance) when any part of it is present, because a partial suite breaks the target's CI. The
    acceptance tests of each design check this repo's own docs, so they are only refreshed, never added."""
    suite = {rel for rel in shipped if rel.startswith(".claude/bin/") and "/test_acceptance" not in rel}
    return (set(present) | suite) if set(present) & suite else set(present)


def git(cwd, *args, **kw):
    opts = {"text": True} | kw
    if opts["text"]:  # only in text mode: an encoding would turn a text=False call back into text
        opts = {"encoding": "utf-8", "errors": "replace"} | opts
    try:
        return subprocess.run(["git", *args], cwd=cwd, capture_output=True, **opts)
    except FileNotFoundError:
        return subprocess.CompletedProcess(args, 127, "", "")


def load_history(source_root):
    """{path: hashes} from source_root/.claude/flow-history.json; {} if missing or unreadable."""
    try:
        data = json.loads((Path(source_root) / ".claude" / "flow-history.json").read_text(encoding="utf-8"))
        return {path: set(hashes) for path, hashes in data["files"].items()}
    except (OSError, ValueError, KeyError, AttributeError, TypeError):
        return {}


def classify(dst_hash, src_hash, known, force):
    """"new", "unchanged", "updated" or "kept" for one file; known: the hashes that count as intact for its path."""
    if dst_hash is None:
        return "new"
    if dst_hash == src_hash:
        return "unchanged"
    return "updated" if force or dst_hash in known else "kept"


def version_key(version):
    """(major, minor, patch) of '1.1', 'v1.1.0' or '1.1.4-rc1'; None for anything else ('dev')."""
    m = re.fullmatch(r"v?(\d+(?:\.\d+){0,2})(?:[-+].*)?", str(version).strip())
    if not m:
        return None
    parts = tuple(int(p) for p in m.group(1).split("."))
    return parts + (0,) * (3 - len(parts))


def notes_between(from_version, to_version):
    """The notes of every version after from_version up to to_version, oldest first. An unknown from_version gets
    them all; an unknown to_version ("dev") has no upper bound."""
    low, high = version_key(from_version), version_key(to_version)
    return [note for v in sorted(NOTES, key=version_key)
            if (low is None or version_key(v) > low) and (high is None or version_key(v) <= high) for note in NOTES[v]]


def guard_problems(target, paths):
    """Reasons not to write in target: not a git repo, uncommitted changes to tracked files among paths, a run in
    progress. Untracked files never block: an intact one can be rebuilt from the history and an edited one is kept."""
    target = Path(target)
    if git(target, "rev-parse", "--is-inside-work-tree").stdout.strip() != "true":
        return ["not a git repository"]
    status = git(target, "status", "--porcelain", "--untracked-files=no", "--", *paths).stdout if paths else ""
    problems = [f"uncommitted: {line[3:].strip()}" for line in status.splitlines() if line.strip()]
    ledger_path = target / ".claude" / "state" / "ledger.json"
    try:
        text = ledger_path.read_text(encoding="utf-8")
        ledger = json.loads(text) if text.strip() else {}  # empty: nothing has run (what core.locked_json reads too)
    except FileNotFoundError:
        ledger = {}
    except (OSError, ValueError):  # unreadable or corrupt: it cannot tell whether a run is in progress
        problems.append("the run state cannot be read: stop any run and try again "
                        "(if none is running, delete .claude/state/ledger.json)")
        ledger = {}
    running = sorted(k for k, v in ledger.items()
                     if not k.startswith("_") and isinstance(v, dict) and v.get("state") == "running")
    if running:
        problems.append(f"a run is in progress ({', '.join(running)}): finish it or run "
                        "`python3 .claude/bin/agentic.py stop`")
    return problems


def require_full_history(root):
    """Raises ValueError unless root is a git work tree with its whole history (a shallow clone cannot answer)."""
    if git(root, "rev-parse", "--is-inside-work-tree").stdout.strip() != "true":
        raise ValueError("not a git repository")
    if git(root, "rev-parse", "--is-shallow-repository").stdout.strip() == "true":
        raise ValueError("needs the full git history: run `git fetch --unshallow` (or use a full clone)")


def matching_blobs(root, ref, globs):
    """[(path, blob)] of the files of ref whose path matches a glob."""
    found = []
    for line in git(root, "ls-tree", "-r", ref).stdout.splitlines():
        meta, path = line.split("\t", 1)
        _, kind, blob = meta.split()
        if kind == "blob" and any(fnmatch.fnmatch(path, g) for g in globs):
            found.append((path, blob))
    return found


def _hashes(root, blobs):
    """{blob: sha256 of its content with CRLF read as LF}, all read in one `git cat-file --batch` call."""
    blobs = sorted(set(blobs))
    out = git(root, "cat-file", "--batch", input="".join(b + "\n" for b in blobs).encode(), text=False).stdout
    digests, pos = {}, 0
    for blob in blobs:  # each answer: "<sha> blob <size>\n<content>\n"
        end = out.index(b"\n", pos)
        size = int(out[pos:end].split()[2])
        digests[blob] = hashlib.sha256(out[end + 1:end + 1 + size].replace(b"\r\n", b"\n")).hexdigest()  # as compat.content_hash
        pos = end + 1 + size + 1
    return digests


def build_history(repo_root, globs):
    """Every content each path matching globs ever had in repo_root's history, as sha256 lists."""
    root = Path(repo_root)
    require_full_history(root)
    paths_of = {}  # blob -> the matching paths that held it
    for commit in git(root, "rev-list", "HEAD").stdout.split():
        for path, blob in matching_blobs(root, commit, globs):
            paths_of.setdefault(blob, set()).add(path)
    files = {}
    for blob, digest in _hashes(root, paths_of).items():
        for path in paths_of[blob]:
            files.setdefault(path, set()).add(digest)
    head = git(root, "rev-parse", "HEAD").stdout.strip()
    return {"generated_from": head, "files": {p: sorted(h) for p, h in sorted(files.items())}}


BUMP_SINCE = "2.40.0"  # design 0096 (issue 322): the criterion binds the versions after this one
BUMPS = ("fix", "feat", "breaking")  # a note's prefix, weakest first: PATCH, MINOR, MAJOR
PREFIX_RE = re.compile(rf"({'|'.join(BUMPS)}): \S")


def next_version(last, bump):
    """The only version that may follow `last` when `bump` is the strongest prefix of the release's notes."""
    major, minor, patch = version_key(last)
    return {"fix": f"{major}.{minor}.{patch + 1}", "feat": f"{major}.{minor + 1}.0", "breaking": f"{major + 1}.0.0"}[bump]


def bump_problems(version, last, notes):
    """Why `version` does not follow the criterion after `last`, one sentence each; [] when it does or is not bound."""
    if version_key(version) <= version_key(last):
        return [f"{version} is not newer than {last}, the last published version"]
    if version_key(version) <= version_key(BUMP_SINCE):
        return []
    if not notes:
        return [f"NOTES has no entry for {version} (.claude/bin/upgrade_notes.py)"]
    loose = [note for note in notes if not PREFIX_RE.match(note)]
    if loose:
        return [f"a note of {version} does not start with fix:, feat: or breaking: \"{note[:60]}\"" for note in loose]
    bump = max((note.split(":", 1)[0] for note in notes), key=BUMPS.index)
    expected = next_version(last, bump)
    return [] if version == expected else [f"{version} after {last}, with {bump}: as its strongest note, must be {expected}"]


def release_tags(repo_root):
    """The TAG_PREFIX tags of repo_root whose suffix is a version, oldest version first; [] without git or tags."""
    names = git(Path(repo_root), "tag", "-l", TAG_PREFIX + "*").stdout.split()
    tags = [name for name in names if version_key(name[len(TAG_PREFIX):]) is not None]
    return sorted(tags, key=lambda name: version_key(name[len(TAG_PREFIX):]))


def history_gaps(repo_root, globs, history, refs):
    """[{"ref", "path"}] for every file of each ref (in the order given, then by path) that matches a glob and whose
    content is not among history.get(path). Raises ValueError like build_history without git or the full history."""
    root = Path(repo_root)
    require_full_history(root)
    files = {ref: sorted(matching_blobs(root, ref, globs)) for ref in refs}
    digests = _hashes(root, [blob for found in files.values() for _, blob in found])
    return [{"ref": ref, "path": path} for ref in refs for path, blob in files[ref]
            if digests[blob] not in history.get(path, set())]


def release_notes(version):
    """NOTES[version] as a Markdown list, one "- note" line each. Raises ValueError when the version has none."""
    notes = NOTES.get(version)
    if not notes:
        raise ValueError(f"no upgrade notes for {version}")
    return "".join(f"- {note}\n" for note in notes)

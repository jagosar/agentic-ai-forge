"""The shared-unit warning of validate (design 0075, issue 240): two packages of one wave that own files of the same
compilation unit (a Go package, a TypeScript project, a Rust crate, a C# project) block each other's checks when one
of them leaves a compile error. Also the port warning (design 0086). It imports only core and the standard library.
"""
from pathlib import Path

import json

from core import QUALITY_BASELINE, ROOT, TEST_PATH_RE

TS_SUFFIXES = (".ts", ".tsx", ".mts", ".cts", ".svelte")
LABELS = {"go": "Go package", "ts": "TypeScript project", "rust": "Rust crate", "csharp": "C# project"}
MARKERS = {"ts": lambda d: (d / "tsconfig.json").is_file(), "rust": lambda d: (d / "Cargo.toml").is_file(),
           "csharp": lambda d: any(d.glob("*.csproj"))}


def _kind(rel):
    suffix = Path(rel).suffix
    if suffix == ".go":
        return "go"
    if suffix in TS_SUFFIXES:
        return "ts"
    return {".rs": "rust", ".cs": "csharp"}.get(suffix)


def _relative(folder, root):
    rel = folder.relative_to(root).as_posix()  # both resolved: a Windows short name (RUNNER~1) would not match
    return rel or "."


def unit_of(rel):
    """(kind, folder) of the compilation unit a relative file belongs to, or None: the parent folder for Go, the
    nearest folder holding the unit's marker for the others, searched up to the repository root."""
    kind = _kind(rel)
    if kind is None:
        return None
    root = ROOT.resolve()
    folder = (root / rel).parent
    if kind == "go":
        return kind, _relative(folder, root)
    while True:
        if folder.is_dir() and MARKERS[kind](folder):
            return kind, _relative(folder, root)
        if folder == root or root not in folder.parents:
            return None
        folder = folder.parent


def _files(entry):
    """The relative files a package entry stands for: itself, or the files under a folder on disk."""
    if not entry.endswith("/"):
        return [entry]
    folder = ROOT / entry
    try:
        return [p.relative_to(ROOT).as_posix() for p in folder.rglob("*") if p.is_file()] if folder.is_dir() else []
    except OSError:
        return []


def shared_unit_warnings(manifest):
    """One warning per wave and compilation unit that two or more packages of that wave own files of."""
    owners = {}
    for wp in manifest.get("work_packages", []):
        if not (isinstance(wp, dict) and "id" in wp and isinstance(wp.get("files"), list)):
            continue
        wave = wp.get("wave")
        if not isinstance(wave, int) or isinstance(wave, bool):
            continue
        for entry in (e for e in wp["files"] if isinstance(e, str)):
            for rel in _files(entry):
                try:
                    unit = unit_of(rel)
                except OSError:
                    continue
                if unit:
                    owners.setdefault((wave, unit[1], unit[0]), set()).add(wp["id"])
    return [f"wave {wave}: {', '.join(sorted(ids))} own files of the same {LABELS[kind]} ({folder}/): a compile "
            "error in one blocks the others' checks; merge them or put them in different waves"
            for (wave, folder, kind), ids in sorted(owners.items()) if len(ids) > 1]


DEFAULT_FILE_LINES = 800  # quality.DEFAULT_LIMITS["file_lines"]; the project's baseline may set another


def _file_lines_limit():
    try:
        limits = json.loads((ROOT / QUALITY_BASELINE).read_text(encoding="utf-8")).get("limits") or {}
    except (OSError, ValueError, AttributeError):
        limits = {}
    value = limits.get("file_lines") if isinstance(limits, dict) else None
    return value if isinstance(value, int) and not isinstance(value, bool) else DEFAULT_FILE_LINES


def _line_count(rel):
    try:
        with (ROOT / rel).open(encoding="utf-8", errors="replace") as fh:
            return sum(1 for _ in fh)
    except OSError:
        return 0


def port_warnings(manifest):
    """Design 0086 (issue 266): a package that owns one new test file and mirrors a file over the line limit, which
    it may port whole: the stop gate would refuse the long file, and the package could not split it."""
    limit, warnings = _file_lines_limit(), []
    for wp in manifest.get("work_packages", []):
        files = wp.get("files") if isinstance(wp, dict) else None
        if not (isinstance(files, list) and len(files) == 1 and isinstance(files[0], str)):
            continue
        new = files[0]
        if new.endswith("/") or not TEST_PATH_RE.search(new) or (ROOT / new).exists():
            continue
        for entry in (m for m in wp.get("mirror") or [] if isinstance(m, str)):
            path = entry.split(":", 1)[0]
            lines = _line_count(path)
            if lines > limit:
                warnings.append(f"{wp.get('id')}: owns one new test file ({new}) and mirrors {path} ({lines} lines, "
                                f"over the {limit}-line limit): if it ports that file, give the package several files "
                                "or plan the split")
    return warnings

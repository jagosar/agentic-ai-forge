"""The shared-unit warning of validate (design 0075, issue 240): two packages of one wave that own files of the same
compilation unit (a Go package, a TypeScript project, a Rust crate, a C# project) block each other's checks when one
of them leaves a compile error. It imports only core and the standard library.
"""
from pathlib import Path

from core import ROOT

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

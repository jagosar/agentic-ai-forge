"""What the flow reads from the repository without a model: the stack and its rules, the code map, the callers of the
symbols a change touched (for the reviewer) and the links and paths the documentation cites.
"""
import json
import os
import re
import subprocess
import sys
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from core import (  # noqa: E402
    ARCHIVE_DIR, DEFAULT_CODEMAP, ManifestError, ROOT, RULES_DIR, RULES_LIBRARY, SKIP_DIRS, at_entity, codemap_path,
    STATE, die, docs_entity, ledger_stage, load_manifest, owns, qa_entity, source_files, symbol_re
)

# Signals for each rules pack: project files (in any folder) and code extensions.
STACK_SIGNALS = {
    "python": (("pyproject.toml", "setup.py", "setup.cfg", "Pipfile", "requirements.txt"), (".py", ".pyi")),
    "typescript": (("package.json", "tsconfig.json", "deno.json"), (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs")),
    "go": (("go.mod",), (".go",)),
    "rust": (("Cargo.toml",), (".rs",)),
    "java": (("pom.xml", "build.gradle"), (".java",)),
    "kotlin": ((), (".kt",)),
    "csharp": ((), (".cs", ".csproj", ".sln")),
    "ruby": (("Gemfile",), (".rb", ".rake")),
    "php": (("composer.json",), (".php",)),
    "swift": (("Package.swift",), (".swift",)),
    "powershell": ((), (".ps1", ".psm1", ".psd1")),
}


# ---------- language rules ----------

def detect_stack():
    """Languages with signals in the repo: {language: {"markers": [...], "files": N}}."""
    found = {}
    for rel in source_files():
        name = rel.rsplit("/", 1)[-1]
        for pack, (markers, exts) in STACK_SIGNALS.items():
            is_marker = name in markers or (pack == "python" and name.startswith("requirements")
                                            and name.endswith(".txt"))
            if is_marker or name.endswith(exts):
                entry = found.setdefault(pack, {"markers": [], "files": 0})
                if is_marker:
                    entry["markers"].append(rel)
                else:
                    entry["files"] += 1
    return found

def declared_stack():
    try:
        stack = load_manifest().get("stack", [])
    except ManifestError:
        return []
    return [s for s in stack if isinstance(s, str)] if isinstance(stack, list) else []

def rule_files(manifest):
    """Rules the agents must follow: the common ones and those of each language of the stack (or, if none was
    declared, the detected ones), as long as they are installed."""
    packs = manifest.get("stack") or sorted(detect_stack())
    names = ["common"] + [p for p in packs if isinstance(p, str)]
    return [f".claude/rules/agentic/{n}.md" for n in names if (RULES_DIR / f"{n}.md").exists()]

def render_rules(paths, root):
    """The rules' text for a prompt: each file without its frontmatter, under a header naming it."""
    if not paths:
        return ""
    parts = ["\nRules you must follow (common and language). They are printed here, so do not read them from disk:\n"]
    for rel in paths:
        text = (Path(root) / rel).read_text(encoding="utf-8")
        if text.startswith("---"):
            end = text.find("\n---", 3)
            text = text[end + 4:] if end != -1 else text
        parts.append(f"\n--- {rel} ---\n{text.strip()}\n")
    return "".join(parts)

POINTED_COMMON = ("\nThe common rules are already in your context, as project instructions ({paths}): follow them. "
                  "Read those files only if you cannot see them there.\n")

def always_loaded(path):
    """Whether Claude Code loads this rules file for every agent: it has no frontmatter, or its frontmatter has no
    `paths:` key. False when the file cannot be read."""
    try:
        text = Path(path).read_text(encoding="utf-8")
    except (OSError, ValueError):
        return False
    end = text.find("\n---", 3) if text.startswith("---") else -1
    return end == -1 or not re.search(r"^paths\s*:", text[:end], re.M)

def injected_by_claude_code():
    """Whether this process runs inside a Claude Code session that loads project instructions: CLAUDECODE is set
    and CLAUDE_CODE_DISABLE_CLAUDE_MDS is not."""
    return bool(os.environ.get("CLAUDECODE")) and not os.environ.get("CLAUDE_CODE_DISABLE_CLAUDE_MDS")

def rules_text(manifest, native=False):
    """The rules printed in a prompt. native: the plan of a workflow inside Claude Code, whose agents already
    receive the files without a `paths` filter as project instructions (design 0027); those are named in one line
    instead of printed, and the rest is printed as usual."""
    files = rule_files(manifest)
    loaded = [f for f in files if always_loaded(ROOT / f)] if native else []
    if not loaded:
        return render_rules(files, ROOT)
    return POINTED_COMMON.format(paths=", ".join(loaded)) + render_rules([f for f in files if f not in loaded], ROOT)

def wanted_rules():
    """The rule names rules_sync installs: "common" plus each declared or detected language with a file in the
    library, sorted. It never exits: the missing-library check stays in rules_sync."""
    # Stack entries are names, never paths: "../../x" must not copy a file out of the library or write outside it.
    names = set(declared_stack()) | set(detect_stack())
    return sorted({"common"} | {p for p in names
                                if re.fullmatch(r"[a-z][a-z0-9+-]*", str(p)) and (RULES_LIBRARY / f"{p}.md").exists()})

def rules_sync():
    """Copies the library to the directory Claude Code loads: common + declared or detected languages."""
    if not (RULES_LIBRARY / "common.md").exists():
        die(f"{RULES_LIBRARY.relative_to(ROOT)}/common.md does not exist: install the full flow (plugin or template).")
    declared, detected = declared_stack(), sorted(detect_stack())
    wanted = set(wanted_rules())
    RULES_DIR.mkdir(parents=True, exist_ok=True)
    installed, removed = [], []
    for name in sorted(wanted):
        src = (RULES_LIBRARY / f"{name}.md").read_text(encoding="utf-8")
        dst = RULES_DIR / f"{name}.md"
        if not dst.exists() or dst.read_text(encoding="utf-8") != src:
            dst.write_text(src, encoding="utf-8")
            installed.append(name)
    for old in sorted(RULES_DIR.glob("*.md")):
        if old.stem not in wanted:
            old.unlink()
            removed.append(old.stem)
    print(json.dumps({"rules": sorted(wanted), "updated": installed, "removed": removed, "declared": declared,
                      "detected": detected, "missing": sorted(set(declared) - wanted)}, ensure_ascii=False))


# ---------- living documentation ----------

def codemap(manifest, target=None):
    """Deterministic code map: code files by folder, with lines and public symbols. No date, so it only changes
    when the code does."""
    rel_out = target or codemap_path(manifest) or DEFAULT_CODEMAP
    out = ROOT / rel_out
    rows, langs = {}, set()
    for rel in source_files():
        rx = symbol_re(rel)
        if rx is None or rel == rel_out:
            continue
        text = (ROOT / rel).read_text(encoding="utf-8", errors="replace")
        symbols = [m.group(1) for line in text.splitlines() if (m := rx.match(line))]
        langs |= {p for p, (_, exts) in STACK_SIGNALS.items() if rel.endswith(exts)}
        folder = rel.rsplit("/", 1)[0] if "/" in rel else "."
        rows.setdefault(folder, []).append((rel, len(text.splitlines()), symbols))
    total = sum(len(v) for v in rows.values())
    lines = ["# Code map", "",
             "> Generated by `python3 .claude/bin/agentic.py codemap`. Do not edit it by hand: the flow regenerates it "
             "when "
             "a cycle closes.", "",
             f"{total} code files in {len(rows)} folders. Languages: {', '.join(sorted(langs)) or 'none'}.", ""]
    for folder in sorted(rows):
        lines += [f"## `{folder}/`" if folder != "." else "## Root", "", "| File | Lines | Public symbols |",
                  "|---|---|---|"]
        for rel, n, symbols in rows[folder]:
            shown = ", ".join(f"`{s}`" for s in symbols[:12])
            shown += f" and {len(symbols) - 12} more" if len(symbols) > 12 else ""
            lines.append(f"| `{rel.rsplit('/', 1)[-1]}` | {n} | {shown or '—'} |")
        lines.append("")
    content = "\n".join(lines)
    changed = not out.exists() or out.read_text(encoding="utf-8") != content
    if changed:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(content, encoding="utf-8")
    print(json.dumps({"path": rel_out, "files": total, "folders": len(rows), "changed": changed}, ensure_ascii=False))


# ---------- callers: what the reviewer must read beyond the diff ----------

CALLERS_PER_SYMBOL = 10

CALLERS_MAX = 80

CALLER_TEXT_MAX = 160

CALLER_RE_TEMPLATE = r"(?<![\w$])%s(?![\w$])"  # the symbol as a whole word; $ for JS identifiers

EMPTY_CALLERS = {"changed": [], "symbols": {}, "callers": [], "truncated": False}

CALLERS_PRINT_MAX = 6000  # the printed callers line (design 0058); the whole answer goes to runs/callers.json

# ---------- pins: acceptance tests that fix the text of a line ----------

PIN_PATH = r"[A-Za-z0-9_.@-]+(?:/[A-Za-z0-9_.@-]+)*"  # the same pattern as findings.PIN_PATH (a test holds them equal)
PIN_MIN_CHARS = 8  # a shorter fragment pins nothing
PIN_CODE_CHARS = "()[]{}=;"  # a fragment must hold one: it is code text, not a word or a message
PIN_WINDOW = 1  # lines around the finding's line that are searched
PIN_MAX_BYTES = 262144  # a larger file is not read
PIN_TEXT_MAX = 160  # characters of the fragment reported
# A test file that reads a file as text: only such a file can pin the source's text (a behavioural test cannot).
PIN_READ_RE = re.compile(r"Get-Content|ReadAll(?:Text|Lines)|read_text|readFileSync|readFile|ReadFile|readString"
                         r"|readAllLines|file_get_contents|File\.read|\bopen\(")
PIN_LITERAL_RE = re.compile(r"'((?:[^'\\\n]|\\.)*)'|\"((?:[^\"\\\n]|\\.)*)\"")
PIN_WILDCARD_RE = re.compile(r"\.\*\??|\.\+\??|\\[sSdDwW][*+?]?|[*^$]")
PIN_UNESCAPE_RE = re.compile(r"\\(.)")
PIN_LINE_RE = re.compile(r"[1-9][0-9]*")
EMPTY_PINNED = {"pinned": [], "skipped": []}

def _git_paths(args):
    """The NUL-separated paths a git command prints, or None when git or the revision is not there."""
    try:
        out = subprocess.run(["git", *args, "-z"], cwd=ROOT, capture_output=True, check=True).stdout
    except (subprocess.CalledProcessError, FileNotFoundError, OSError):
        return None
    return [p for p in out.decode("utf-8", errors="replace").split("\0") if p]

def changed_code_files():
    """Code files modified since HEAD or untracked, filtered like source_files(): sorted, relative, existing."""
    modified = _git_paths(["diff", "--name-only", "--relative", "HEAD"]) or []
    untracked = _git_paths(["ls-files", "--others", "--exclude-standard"]) or []
    found = set()
    for rel in modified + untracked:
        rel = rel.replace("\\", "/")
        if set(rel.split("/")[:-1]) & SKIP_DIRS or symbol_re(rel) is None:
            continue
        if (ROOT / rel).is_file():
            found.add(rel)
    return sorted(found)

def file_symbols(rel):
    """The public symbols of one file, as the code map sees them, in order and without repeats."""
    rx = symbol_re(rel)
    if rx is None:
        return []
    try:
        text = (ROOT / rel).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    seen = []
    for line in text.split("\n"):
        m = rx.match(line.rstrip("\r"))
        if m and m.group(1) not in seen:
            seen.append(m.group(1))
    return seen

def find_callers(changed, symbols):
    """The lines of tracked code files outside `changed` that use a symbol as a whole word. symbols: {file: [name]}.
    Symbol-major (symbols in file order), then file order, then line order; capped per symbol and in total.
    Returns (callers, truncated)."""
    names = []
    defined_in = {}
    for rel in sorted(symbols):
        for name in symbols[rel]:
            if name not in defined_in:
                defined_in[name] = rel
                names.append(name)
    if not names:
        return [], False
    changed_set = set(changed)
    whole = re.compile(CALLER_RE_TEMPLATE % ("(?:" + "|".join(re.escape(n) for n in names) + ")"))
    per_name = {n: re.compile(CALLER_RE_TEMPLATE % re.escape(n)) for n in names}
    hits = {n: [] for n in names}
    for rel in source_files():
        if rel in changed_set or symbol_re(rel) is None:
            continue
        try:
            text = (ROOT / rel).read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if not any(n in text for n in names):
            continue
        for number, line in enumerate(text.split("\n"), 1):
            line = line.rstrip("\r")
            if not whole.search(line):
                continue
            for n in names:
                if per_name[n].search(line):
                    hits[n].append({"symbol": n, "defined_in": defined_in[n], "file": rel, "line": number,
                                    "text": line.strip()[:CALLER_TEXT_MAX]})
    truncated = False
    out = []
    for n in names:
        if len(hits[n]) > CALLERS_PER_SYMBOL:
            truncated = True
        out.extend(hits[n][:CALLERS_PER_SYMBOL])
    if len(out) > CALLERS_MAX:
        truncated = True
        out = out[:CALLERS_MAX]
    return out, truncated

def save_run_json(name, data):
    """Writes `data` whole to .claude/state/runs/<name>; its repo-relative path, or None when it cannot be written."""
    path = STATE / "runs" / name
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError as e:
        print(f"[agentic] {name} not saved: {e}", file=sys.stderr)
        return None
    return path.relative_to(ROOT).as_posix()

def bounded_callers(data, full_path):
    """The JSON text of a callers answer within CALLERS_PRINT_MAX (design 0058). When longer: trimmed, the `full`
    path unless None, `changed` and `symbols` emptied (no engine reads them), then callers dropped from the end,
    keeping at least one, with truncated set. The kept callers are a prefix of the list, never edited. Pure."""
    text = json.dumps(data, ensure_ascii=False)
    if len(text) <= CALLERS_PRINT_MAX:
        return text
    out = dict(data, changed=[], symbols={}, callers=list(data.get("callers") or []), trimmed=True)
    if full_path is not None:
        out["full"] = full_path
    text = json.dumps(out, ensure_ascii=False)
    while len(text) > CALLERS_PRINT_MAX and len(out["callers"]) > 1:
        out["callers"].pop()
        out["truncated"] = True
        text = json.dumps(out, ensure_ascii=False)
    return text

def callers():
    """One JSON line for the engines: the changed code files, their public symbols and the callers outside the diff,
    bounded; the whole answer goes to runs/callers.json. Exits 0 whatever happens: an instrument never stops the
    review."""
    try:
        changed = changed_code_files()
        symbols = {rel: syms for rel in changed for syms in [file_symbols(rel)] if syms}
        found, truncated = find_callers(changed, symbols)
        data = {"changed": changed, "symbols": symbols, "callers": found, "truncated": truncated}
    except Exception as e:  # noqa: BLE001 - the step must not stop the review
        print(f"[agentic] callers skipped: {type(e).__name__}: {e}", file=sys.stderr)
        print(json.dumps(dict(EMPTY_CALLERS, error=f"{type(e).__name__}: {e}"), ensure_ascii=False))
        sys.exit(0)
    print(bounded_callers(data, save_run_json("callers.json", data)))
    sys.exit(0)


def pin_fragments(line):
    """The pieces of the string literals of a line of a test that look like code text: 8 or more characters, one of
    PIN_CODE_CHARS, wildcards and escapes of a regular expression read as plain text."""
    out = []
    for m in PIN_LITERAL_RE.finditer(line):
        body = m.group(1) if m.group(1) is not None else m.group(2)
        for piece in PIN_WILDCARD_RE.split(body):
            piece = PIN_UNESCAPE_RE.sub(r"\1", piece).strip()
            if len(piece) >= PIN_MIN_CHARS and any(c in piece for c in PIN_CODE_CHARS):
                out.append(piece)
    return out


def find_pin(path, line, source, tests):
    """The first literal of `tests` ([(test_path, [lines])]) found in the lines around `line` of `source` (a list of
    lines of `path`), as {"file", "line", "test", "test_line", "text"}; None when nothing matches."""
    window = source[max(0, line - 1 - PIN_WINDOW):line + PIN_WINDOW]
    for test_path, lines in tests:
        for number, text in enumerate(lines, 1):
            for fragment in pin_fragments(text):
                if any(fragment in seen for seen in window):
                    return {"file": path, "line": line, "test": test_path, "test_line": number,
                            "text": fragment[:PIN_TEXT_MAX]}
    return None


def pin_lines(rel):
    """The lines of a file (UTF-8, \\r stripped), or None when it is missing or over PIN_MAX_BYTES."""
    try:
        path = ROOT / rel
        if path.stat().st_size > PIN_MAX_BYTES:
            return None
        return path.read_text(encoding="utf-8", errors="replace").replace("\r", "").split("\n")
    except OSError:
        return None


def pin_argument(arg):
    """(path, line) of a FILE:LINE argument that is safe and names a file, else None."""
    path, _, number = arg.rpartition(":")
    if not re.fullmatch(PIN_PATH, path) or set(path.split("/")) & {".", ".."} or not PIN_LINE_RE.fullmatch(number):
        return None
    return (path, int(number)) if (ROOT / path).is_file() else None


def pin_tests(manifest):
    """[(path, lines, zone)] of the files of the acceptance zone ("AT") and of QA's zone ("QA") that read a file as
    text, in path order; a file in both zones counts once, as AT."""
    zones = (("AT", at_entity(manifest)["files"]), ("QA", qa_entity(manifest)["files"]))
    out = []
    for rel in source_files():
        zone = next((z for z, files in zones if any(owns(f, rel) for f in files)), None)
        lines = pin_lines(rel) if zone else None
        if lines is not None and PIN_READ_RE.search("\n".join(lines)):
            out.append((rel, lines, zone))
    return out


def pins_for(args, manifest):
    """The pins of the FILE:LINE arguments, and the arguments skipped, each once and in order."""
    tests, pins, skipped, seen = pin_tests(manifest), [], [], set()
    for arg in args:
        if arg in seen:
            continue
        seen.add(arg)
        found = pin_argument(arg)
        source = pin_lines(found[0]) if found else None
        if source is None:
            skipped.append(arg)
            continue
        name = found[0].rsplit("/", 1)[-1].lower()
        mine = [(p, ls) for p, ls, _ in tests if p != found[0] and name in "\n".join(ls).lower()]
        pin = find_pin(found[0], found[1], source, mine)
        if pin:
            pins.append(dict(pin, zone=next(z for p, _, z in tests if p == pin["test"])))
    return pins, skipped


def pinned(args):
    """One JSON line for the engines: which FILE:LINE arguments hold text that an acceptance test fixes. Exits 0
    whatever happens: an instrument never stops the review."""
    try:
        pins, skipped = pins_for(args, load_manifest()) if args else ([], [])
        print(json.dumps({"pinned": pins, "skipped": skipped}, ensure_ascii=False))
    except Exception as e:  # noqa: BLE001 - the step must not stop the review
        print(f"[agentic] pinned skipped: {type(e).__name__}: {e}", file=sys.stderr)
        print(json.dumps(dict(EMPTY_PINNED, error=f"{type(e).__name__}: {e}"), ensure_ascii=False))
    sys.exit(0)


# ---------- documentation checks ----------

LINK_RE = re.compile(r"\]\(([^)\s]+)\)")

PATH_RE = re.compile(r"`([\w.-]+/[\w./-]*)`")

def heading_anchors(text):
    """The anchors GitHub gives the headings: a repeated heading gets -1, -2..."""
    anchors, seen = set(), {}
    for h in re.findall(r"^#+ (.+)$", text, re.M):
        slug = re.sub(r"[^\w\s-]", "", h.strip().lower(), flags=re.U).replace(" ", "-")
        anchors.add(f"{slug}-{seen[slug]}" if slug in seen else slug)
        seen[slug] = seen.get(slug, 0) + 1
    return anchors

def docs_files(manifest):
    docs = docs_entity(manifest) if manifest else None
    scope = docs["files"] if docs else ["README.md", "docs/"]
    return [rel for rel in source_files() if rel.endswith(".md") and any(owns(f, rel) for f in scope)
            and not rel.startswith(ARCHIVE_DIR)]

def docs_check(manifest):
    """Relative links, anchors and repo paths cited in backticks: everything must exist."""
    top_dirs = {p.name for p in ROOT.iterdir() if p.is_dir()}
    broken, files = [], docs_files(manifest)
    for rel in files:
        path = ROOT / rel
        fenced = False
        for n, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if line.lstrip().startswith("```"):
                fenced = not fenced
                continue
            if fenced:
                continue
            for link in LINK_RE.findall(line):
                if link.startswith(("http://", "https://", "mailto:")):
                    continue
                target_rel, _, frag = link.partition("#")
                target_rel = urllib.parse.unquote(target_rel)
                # a link starting with / is relative to the repo root, as GitHub renders it
                target = (ROOT / target_rel.lstrip("/") if target_rel.startswith("/") else path.parent / target_rel) \
                    if target_rel else path
                if not target.exists():
                    broken.append({"file": rel, "line": n, "target": link, "kind": "link"})
                elif (frag and target.suffix == ".md"
                      and frag not in heading_anchors(target.read_text(encoding="utf-8", errors="replace"))):
                    broken.append({"file": rel, "line": n, "target": link, "kind": "anchor"})
            for cited in PATH_RE.findall(line):
                first = cited.split("/", 1)[0]
                if first in top_dirs and first not in SKIP_DIRS and not (ROOT / cited).exists():
                    broken.append({"file": rel, "line": n, "target": cited, "kind": "path"})
    from lint_scan import doc_checks  # design 0090: the project's checks on the doc-updater's files
    checks = doc_checks(manifest) if manifest else []
    ok = not broken and not checks
    ledger_stage("docs-check", "OK" if ok else
                 f"REVIEW: {len(broken)} broken reference(s), {len(checks)} check line(s)")
    print(json.dumps({"ok": ok, "checked": len(files), "broken": broken, "checks": checks}, ensure_ascii=False))
    sys.exit(0 if ok else 3)

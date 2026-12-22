"""validate's checks of the plan's prose against itself and the tree (design 0088): the 6.N sections a package cites
must exist (issue 280), and a criterion that names an existing file no zone owns is a warning (issue 284). Standard
library and the flow's own parsing only.
"""
import difflib
import json
import re

from brief import WP_RE, blocks, split, subsections
from core import (
    ROOT, STATE, TEST_PATH_RE, at_entity, docs_entity, ignored, never_owned_problem, owns, qa_entity, source_files
)
from manifest_check import LINE_SUFFIX_RE, PATH_TOKEN_RE, _criteria_blocks

ARCH_NAME = "architecture.md"  # the plan itself, which no zone owns
# A section number is cited after "section(s)", "§" or "implements"; a list after "sections" runs on with commas/and.
CITE_RE = re.compile(r"(?:\bsections?\s+|§\s*|\bimplements?\s+)((?:\d+\.\d+(?!\d|\.\d)(?:,\s*|\s+and\s+|\s*&\s*)?)+)",
                     re.I)
NUMBER_RE = re.compile(r"\d+\.\d+")
HEADING_RE = re.compile(r"^###\s+(\d+\.\d+)\b", re.M)
EXTERNAL_RE = re.compile(r"\s*of\b", re.I)  # "section 6.1 of RFC 6749" cites another document
FENCE_RE = re.compile(r"^\s*(```|~~~).*?^\s*\1[^\n]*$", re.M | re.S)


def missing_sections(text):
    """Each '<WP> cites section N.M, ...' finding: a package's block cites a section with no '### N.M' heading. A block
    ends at the next '###' heading; fenced lines and a citation followed by "of" (another document's) do not count."""
    if not text:
        return []
    headings = set(HEADING_RE.findall(unfenced(text)))
    body = next((lines for kind, key, lines in split(text) if kind == "section" and key == "8"), [])
    findings = []
    for chunk in subsections(body):
        for wid, lines in blocks(chunk, WP_RE)[1].items():
            prose = unfenced("".join(lines))
            cited = {n for m in CITE_RE.finditer(prose) if not EXTERNAL_RE.match(prose, m.end())
                     for n in NUMBER_RE.findall(m.group(1))}
            findings += [f"{wid} cites section {n}, which architecture.md has no '### {n}' heading for"
                         for n in sorted(cited - headings, key=lambda n: tuple(map(int, n.split("."))))]
    return findings


def unfenced(text):
    return FENCE_RE.sub("", text)


def unowned_files(manifest, text):
    """'<AC> names <path>, a file no package owns' for each existing file a criterion names in backticks that no
    package, acceptance, QA or docs zone owns, and that `ignore` does not cover."""
    zones = [f for wp in manifest.get("work_packages", []) if isinstance(wp, dict) for f in wp.get("files", [])]
    zones += list(at_entity(manifest)["files"]) + list(qa_entity(manifest)["files"])
    zones += list((docs_entity(manifest) or {"files": []})["files"])
    warnings = []
    for ac, block in _criteria_blocks(text or "").items():
        for path in dict.fromkeys(LINE_SUFFIX_RE.sub("", t) for t in PATH_TOKEN_RE.findall(block)):
            skipped = path == ARCH_NAME or never_owned_problem(path) or ignored(path, manifest.get("ignore", []))
            if not skipped and (ROOT / path).is_file() and not any(owns(z, path) for z in zones):
                warnings.append(f"{ac} names {path}, a file no package owns: give it to the package that changes "
                                "it, or say in the criterion that it stays as it is")
    return warnings


# Design 0097 (issue 305): a selector a criterion names in backticks, and the files that may render it.
SELECTOR_RE = re.compile(r"(?<![\w/.-])(data-[A-Za-z][\w-]*|#[A-Za-z][\w-]*)")
TEMPLATE_EXTS = (".svelte", ".vue", ".jsx", ".tsx", ".html", ".astro", ".hbs", ".erb", ".cshtml", ".razor", ".php")
MAX_RENDERERS = 3  # a selector in more files is too common to say whose it is


def _renders(selector, text):
    if selector.startswith("#"):
        return re.search(rf"""\bid=(["']){re.escape(selector[1:])}\1""", text) is not None
    return re.search(rf"(?<![\w-]){re.escape(selector)}(?![\w-])", text) is not None


def unowned_selectors(manifest, text):
    """'<AC> names <selector>, rendered by <files>, ...' for each data-* attribute or #id a criterion names in backticks
    that a few template files render, none of them owned by a package in time for the criterion's own."""
    asked = [(ac, s) for ac, block in _criteria_blocks(text or "").items()
             for s in dict.fromkeys(s for code in CODE_RE.findall(block) for s in SELECTOR_RE.findall(code))]
    if not asked:
        return []
    ignore = manifest.get("ignore", [])
    templates = {f: (ROOT / f).read_text(encoding="utf-8", errors="replace") for f in source_files()
                 if f.endswith(TEMPLATE_EXTS) and not TEST_PATH_RE.search(f) and not ignored(f, ignore)}
    packages = [wp for wp in manifest.get("work_packages", []) if isinstance(wp, dict)]
    warnings = []
    for ac, selector in asked:
        files = [f for f, body in templates.items() if _renders(selector, body)]
        waves = [wp["wave"] for wp in packages if ac in wp.get("acs", [])]
        zones = [z for wp in packages if not waves or wp["wave"] <= max(waves) for z in wp.get("files", [])]
        if 0 < len(files) <= MAX_RENDERERS and not any(owns(z, f) for z in zones for f in files):
            warnings.append(f"{ac} names {selector}, rendered by {', '.join(files)}, which no package owns by its "
                            "wave: give the file to the package that changes it, or say in the criterion that it stays "
                            "as it is")
    return warnings


VALIDATION_LINE_RE = re.compile(r"^\s*-\s*(?:\*\*)?(?:WP )?validation(?:\*\*)?\s*:(.*)$", re.I | re.M)
CODE_RE = re.compile(r"`([^`]+)`")
# Design 0092 (issue 292): a command over the whole module or project, not over the package's own paths.
END = r"(?=\s|$|[;&|])"  # a word ends: a space, the end, or a shell operator
WHOLE_SCOPE_RES = (
    re.compile(r"(?:^|\s)\./\.\.\." + END),  # go vet ./..., golangci-lint run ./...
    # tsc over the whole project: no -p naming a folder or config other than the root's, and no source file
    re.compile(r"\btsc\b(?![^;&|]*(?:\s(?:-p|--project)\s+(?!\.?/?tsconfig\.json\b|\.(?:\s|$))\S+|\s\S+\.tsx?\b))"),
    re.compile(r"\bgolangci-lint\s+run\b(?![^;&|]*\s\.?/?[\w.-]+/)"),  # no path argument
    re.compile(r"\bcargo\s+(?:check|clippy|build)\b(?![^;&|]*\s(?:-p|--package)\b)"),
    re.compile(r"\b(?:eslint|ruff(?:\s+check)?|flake8|mypy|pylint|prettier\s+--check)\b[^;&|]*?\s\." + END))


def whole_scope_validations(manifest, text):
    """Each package's validation command (in backticks on its "Validation:" line) that runs over the whole module,
    when the plan has packages in more than one wave: a package's own check cannot pass while another wave's files
    are not written or do not compile yet."""
    waves = {wp.get("wave") for wp in manifest.get("work_packages", []) if isinstance(wp, dict)}
    if len(waves) < 2 or not text:
        return []
    body = next((lines for kind, key, lines in split(text) if kind == "section" and key == "8"), [])
    warnings = []
    for chunk in subsections(body):
        for wid, lines in blocks(chunk, WP_RE)[1].items():
            warnings += [f"{wid}'s validation command `{command}` covers the whole module, files of other waves "
                         "included: scope it to the package's own paths" for command in _validations("".join(lines))
                         if any(rx.search(command.strip()) for rx in WHOLE_SCOPE_RES)]
    return warnings


def _validations(block):
    """The commands in backticks on a package block's Validation lines."""
    return [c for m in VALIDATION_LINE_RE.finditer(unfenced(block)) for c in CODE_RE.findall(m.group(1))]


PLAN_ROUNDS = STATE / "plan-review"  # design 0092 (issue 293): the plan as each review round saw it


def plan_round(reset=False):
    """{"round", "diff", "changed_lines"}: the plan review round about to start. From round 2, `diff` is the path of the
    unified diff of architecture.md since the last round (the fixes written in between). A plan whose title changed, or
    --reset, starts again at round 1."""
    plan = (ROOT / ARCH_NAME).read_text(encoding="utf-8")
    previous, counter = PLAN_ROUNDS / "previous.md", PLAN_ROUNDS / "round.json"
    old = previous.read_text(encoding="utf-8") if previous.exists() and not reset else None
    same_plan = old is not None and old.split("\n", 1)[0] == plan.split("\n", 1)[0]
    number = _last_round(counter) + 1 if same_plan else 1
    same_plan = same_plan and number > 1  # a missing or broken counter starts again
    PLAN_ROUNDS.mkdir(parents=True, exist_ok=True)
    out = {"round": number, "diff": None, "changed_lines": 0}
    if same_plan:
        lines = list(difflib.unified_diff(old.splitlines(keepends=True), plan.splitlines(keepends=True),
                                          "architecture.md (last round)", "architecture.md"))
        diff = PLAN_ROUNDS / f"round-{number}.diff"
        diff.write_text("".join(lines), encoding="utf-8")
        out.update(diff=diff.relative_to(ROOT).as_posix(),
                   changed_lines=sum(1 for x in lines if x[:1] in "+-" and x[:3] not in ("+++", "---")))
    previous.write_text(plan, encoding="utf-8")
    counter.write_text(json.dumps({"round": number}), encoding="utf-8")
    return out


def _last_round(counter):
    """The round number the counter holds, or 0 when it is missing or broken."""
    try:
        found = json.loads(counter.read_text(encoding="utf-8")).get("round")
    except (OSError, ValueError, AttributeError):
        return 0
    return found if isinstance(found, int) and not isinstance(found, bool) and found > 0 else 0

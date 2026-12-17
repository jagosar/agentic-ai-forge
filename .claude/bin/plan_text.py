"""validate's checks of the plan's prose against itself and the tree (design 0088): the 6.N sections a package cites
must exist (issue 280), and a criterion that names an existing file no zone owns is a warning (issue 284). Standard
library and the flow's own parsing only.
"""
import re

from brief import WP_RE, blocks, split, subsections
from core import ROOT, at_entity, docs_entity, ignored, never_owned_problem, owns, qa_entity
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


VALIDATION_LINE_RE = re.compile(r"^\s*-\s*(?:\*\*)?(?:WP )?validation(?:\*\*)?\s*:(.*)$", re.I | re.M)
CODE_RE = re.compile(r"`([^`]+)`")
# Design 0092 (issue 292): a command over the whole module or project, not over the package's own paths.
WHOLE_SCOPE_RES = (re.compile(r"(?:^|\s)\./\.\.\.(?:\s|$)"), re.compile(r"\btsc\b(?!.*\.\w+\b)"),
                   re.compile(r"\bgolangci-lint\s+run\s*$"),
                   re.compile(r"\bcargo\s+(?:check|clippy|build)\b(?!.*\s-p\s)"),
                   re.compile(r"\b(?:eslint|ruff(?:\s+check)?|flake8|mypy|pylint|prettier\s+--check)\s+\.\s*$"))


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
            for m in VALIDATION_LINE_RE.finditer(unfenced("".join(lines))):
                for command in CODE_RE.findall(m.group(1)):
                    if any(rx.search(command.strip()) for rx in WHOLE_SCOPE_RES):
                        warnings.append(f"{wid}'s validation command `{command}` covers the whole module, files of "
                                        "other waves included: scope it to the package's own paths")
    return warnings

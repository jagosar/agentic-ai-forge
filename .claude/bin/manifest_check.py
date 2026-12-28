"""The manifest's validation: every family of checks `validate` runs, and `require_valid`, which dies on a bad one.

The families return lists of messages in a fixed order; the tests assert on specific messages and on the first one.
"""
import re
import shlex
import subprocess
from collections import Counter
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from core import (  # noqa: E402
    AC_MENTION_RE, ARCHIVE_DIR, FILES_TOKEN, FLOW_NAME, ManifestError, RESERVED_IDS, ROOT, RULES_DIR, RULES_LIBRARY,
    TEMPLATE_MARKER, VERIFY_PHASES,
    WORKER_MODEL, WP_ID_RE, at_entity, die, docs_entity, entities, is_flow_repo,
    load_manifest, maintainer_mode, never_owned_problem, owner_conflict, owns, qa_entity, source_files,
    TEST_PATH_RE, wps
)
from brief import AC_RE as AC_LINE_RE, blocks, split, subsections  # noqa: E402
# Moved to inline_code so the hook can read them without loading this module (design 0047).
from inline_code import CODE_SHELLS, FILE_FLAGS, is_code_flag, runs_code, words  # noqa: E402, F401
from pins_scan import before_run, own_tests, pins_errors, pins_shape_errors, version_errors  # noqa: E402
from kept_green import documents_errors  # noqa: E402
from scoping import until_final_errors  # noqa: E402

MIRROR_RE = re.compile(r"^([^:]+?)(?::(\d+)(?:-(\d+))?)?$")  # path[:start[-end]]

# The architect always uses the latest Opus (alias `opus`, in /architect's frontmatter).
# The launcher (/implement) also runs on the latest Sonnet, from its frontmatter.
ARCHITECT_MODEL = "opus"

# The only exception to the worker model: the gatekeeper just relays a command and its output, so the fastest model
# does it. Nothing that reads or writes code may use it.
AGENT_MODEL_OVERRIDES = {"gatekeeper": "haiku"}

AC_RE = re.compile(r"AC-\d+")

# First token of an allow_bash rule that would allow arbitrary execution on its own.
OPEN_ENDED = {"bash", "sh", "zsh", "fish", "dash", "python", "python3", "node", "deno", "bun", "ruby", "perl",
              "php", "env", "xargs", "sudo", "eval", "exec", "npx", "npm", "pnpm", "yarn", "uv", "poetry",
              "cargo", "go", "make", "git", "claude", "find", "awk", "sed"}

# A shell named alone (one word, no arguments) runs whatever comes after it. Kept apart from OPEN_ENDED, which
# open_ended_command also reads for verify commands.
SHELLS_ALONE = {"powershell", "pwsh", "powershell.exe", "pwsh.exe", "cmd", "cmd.exe"}

FRONTMATTER_MODEL_RE = re.compile(r"\A---\s*\n(.*?)\n---", re.S)


# ---------- the manifest's checks ----------

def open_ended_rule(rule):
    inner = rule[len("Bash("):-1].strip()
    prefix = inner[:-2] if inner.endswith(":*") else inner
    tokens = prefix.split()
    if inner in ("*", ":*", "") or not tokens or "*" in prefix or (len(tokens) == 1 and tokens[0] in OPEN_ENDED):
        return True
    if len(tokens) == 1 and tokens[0].lower() in SHELLS_ALONE:
        return True
    return inner.endswith(":*") and runs_code(words(prefix))

def code_runner_commands(manifest):
    """The acceptance and verify commands that run PowerShell code: allowed only exactly, never as a prefix."""
    acceptance, verify = manifest.get("acceptance"), manifest.get("verify")
    commands = [acceptance.get("command") if isinstance(acceptance, dict) else None]
    commands += list(verify.values()) if isinstance(verify, dict) else []
    found = []
    for cmd in commands:
        if isinstance(cmd, str) and cmd not in found and runs_code(words(cmd)):
            found.append(cmd)
    return found

def open_ended_command(cmd):
    """An acceptance or verify command that would become an open permission once synced into Bash(<cmd>:*), where
    Claude Code reads * as a wildcard: an open-ended program alone, a * in the program, or a * right after it (or
    after its -c / -e). A * in a later argument (`-p test_*.py`) keeps the program prefix fixed, so it is allowed."""
    try:
        tokens = shlex.split(cmd)
    except ValueError:
        tokens = cmd.split()
    if not tokens or "*" in tokens[0] or (len(tokens) == 1 and tokens[0] in OPEN_ENDED):
        return True
    for i, token in enumerate(tokens[1:], 1):
        if "*" in token and (tokens[i - 1] in OPEN_ENDED or (tokens[i - 1] in ("-c", "-e") and i >= 2
                                                              and tokens[i - 2] in OPEN_ENDED)):
            return True
    return False

def validate(manifest, references=True, dirty=None):
    """Every problem of the manifest, in the order the families below report them; [] when it is valid.
    references=False: mirror files and line ranges are not looked up (a run edits them; design 0042).
    dirty: the paths with uncommitted changes (dirty_files() when None and references are checked; design 0048)."""
    if references and dirty is None:
        dirty = dirty_files()
    table = wps(manifest)
    maintainer = maintainer_mode(manifest)
    errors = maintainer_errors(manifest) + package_errors(manifest, table, references, dirty or frozenset())
    errors += ownership_errors(manifest, maintainer) + until_final_errors(manifest) + documents_errors(manifest)
    errors += command_errors(manifest) + shape_errors(manifest) + report_errors(manifest) + retry_errors(manifest)
    errors += stack_errors(manifest) + docs_errors(manifest) + qa_guide_errors(manifest, references)
    errors += agent_model_errors(manifest) + waiver_errors(manifest) + scoped_tests_errors(manifest)
    errors += pins_shape_errors(manifest) + version_errors(manifest) + (pins_errors(manifest) if references else [])
    return errors

# Advice from validate, never errors (issue 60): just above the largest values of the 17 archived plans (14 files,
# 8 criteria, 7 packages in a wave). Not calibrated against bench runs.
WP_FILES_WARN = 15
WP_ACS_WARN = 8
WAVE_WPS_WARN = 8

def complexity_warnings(manifest):
    """What makes a plan hard to run in parallel or to review (oversized packages, crowded waves, a chain), and the
    commands that run PowerShell code, which can only be allowed exactly."""
    warnings, waves = [], {}
    packages = [wp for wp in manifest.get("work_packages", []) if isinstance(wp, dict) and "id" in wp]
    for wp in packages:
        files, acs = wp.get("files", []), wp.get("acs", [])
        if isinstance(files, list) and len(files) > WP_FILES_WARN:
            warnings.append(f"{wp['id']}: owns {len(files)} files (more than {WP_FILES_WARN}): consider splitting it")
        if isinstance(acs, list) and len(acs) > WP_ACS_WARN:
            warnings.append(f"{wp['id']}: answers for {len(acs)} criteria (more than {WP_ACS_WARN}): "
                            "consider splitting it")
        if isinstance(wp.get("wave"), int):
            waves.setdefault(wp["wave"], []).append(wp["id"])
    for wave in sorted(waves):
        if len(waves[wave]) > WAVE_WPS_WARN:
            warnings.append(f"wave {wave}: {len(waves[wave])} packages (more than {WAVE_WPS_WARN}): "
                            "consider another wave")
    if len(waves) >= 2 and all(len(ids) == 1 for ids in waves.values()):
        warnings.append("every wave holds one package: the plan is a chain, nothing runs in parallel")
    for cmd in code_runner_commands(manifest):
        warnings.append(f"'{cmd}' runs PowerShell code: it is allowed only as the exact command, so an agent that runs "
                        "a subset of it is asked. Use a runner script with -File (.claude/rules-library/powershell.md)")
    return warnings + type_check_warnings(manifest) + build_by_warnings(manifest)

TYPED_SUFFIXES = (".ts", ".tsx", ".svelte")

def _owns_typed(entry):
    """A file entry with a typed suffix, or a folder entry with such a file under it."""
    if not isinstance(entry, str):
        return False
    if not entry.endswith("/"):
        return entry.endswith(TYPED_SUFFIXES)
    folder = ROOT / entry
    return folder.is_dir() and any(p.suffix in TYPED_SUFFIXES for p in folder.rglob("*") if p.is_file())

def type_check_warnings(manifest):
    """Design 0070 (issue 246): one warning when packages own TypeScript or Svelte files and verify has no types
    phase, since a type error is then attributed only when the tests' output names the file. Never an error."""
    verify = manifest.get("verify")
    if isinstance(verify, dict) and verify.get("types"):
        return []
    ids = sorted(wp["id"] for wp in manifest.get("work_packages", []) if isinstance(wp, dict) and "id" in wp
                 and isinstance(wp.get("files"), list) and any(_owns_typed(f) for f in wp["files"]))
    if not ids:
        return []
    return [f"{', '.join(ids)}: own TypeScript or Svelte files and verify has no 'types' phase: a type error is then "
            "attributed only when the tests' output names the file (add verify.types, e.g. npm run check)"]

def build_by_warnings(manifest):
    """Design 0074 (issue 252): acceptance.build without "by" holds every package of every wave."""
    at = manifest.get("acceptance")
    build = at.get("build") if isinstance(at, dict) else None
    return ["acceptance.build has no 'by': name the package that builds the output, so STALE BUILD does not hold the "
            "packages of earlier waves."] if isinstance(build, dict) and "by" not in build else []

TYPE_RE = re.compile(r"^Type:\s*(\w+)", re.M)
SIZE_RE = re.compile(r"Size:\s*(\w+)")
REPRODUCTION_RE = re.compile(r"^\s*[-*]?\s*\**Reproduction\**\s*:", re.M | re.I)
CONFLICT_SCAN_RE = re.compile(r"^#+ .*conflict scan", re.M | re.I)
DESIGNED_TWICE_RE = re.compile(r"designed twice", re.I)

def plan_shape_warnings(manifest, text):
    """Advice from validate (design 0053, issues 61, 62, 63), never errors: a fix plan without its Reproduction
    line, a plan whose packages share a wave without a conflict scan, and a large plan with no contract designed
    twice."""
    if not text:
        return []
    kind = (TYPE_RE.search(text) or [None, ""])[1].casefold()
    size = (SIZE_RE.search(text) or [None, ""])[1].casefold()
    warnings = []
    if kind == "fix" and not REPRODUCTION_RE.search(text):
        warnings.append("a fix plan has no 'Reproduction:' line: the command that reproduces the symptom, already "
                        "run, with its output, before any hypothesis")
    waves = Counter(wp.get("wave") for wp in manifest.get("work_packages", []) if isinstance(wp, dict))
    if any(n > 1 for n in waves.values()) and not CONFLICT_SCAN_RE.search(text):
        warnings.append("packages share a wave and the plan has no conflict scan (an annex or section headed "
                        "'Conflict scan': one row per pair of packages sharing a contract, one per package's tests "
                        "against its code)")
    if size == "large" and not DESIGNED_TWICE_RE.search(text):
        warnings.append("a large plan names no contract 'designed twice' in section 10")
    return warnings

PATH_TOKEN_RE = re.compile(r"`([^`\s]*[/.][^`\s]*)`")
LINE_SUFFIX_RE = re.compile(r":\d+(?:-\d+)?$")

def _criteria_blocks(text):
    """{AC-NNN: its text}: each '- AC-NNN' block of section 8's acceptance criteria, outside fences."""
    body = next((lines for kind, key, lines in split(text) if kind == "section" and key == "8"), [])
    found = {}
    for chunk in subsections(body):
        if chunk and "Acceptance criteria" in chunk[0]:
            found.update({ac: "".join(lines) for ac, lines in blocks(chunk, AC_LINE_RE)[1].items()})
    return found

def wave_reach_warnings(manifest, text):
    """validate's advice (design 0060, issue 204), never errors: a criterion whose block names, in backticks, a file
    of a package in a later wave than every package that answers for it cannot pass before that wave."""
    table = wps(manifest)
    warnings = []
    for ac, block in _criteria_blocks(text or "").items():
        owners = [wp for wp in table.values() if ac in (wp.get("acs") or [])]
        if not owners:
            continue
        owner = max(owners, key=lambda wp: wp["wave"])  # the first of the latest wave, in manifest order
        seen = set()
        for token in PATH_TOKEN_RE.findall(block):
            path = LINE_SUFFIX_RE.sub("", token)
            other = next((wp for wp in table.values() if any(owns(f, path) for f in wp.get("files", []))), None)
            if path in seen or other is None or other in owners or other["wave"] <= owner["wave"]:
                continue
            seen.add(path)
            warnings.append(f"{ac} ({owner['id']}, wave {owner['wave']}) names {path}, a file of {other['id']} in "
                            f"wave {other['wave']}: its owner cannot pass it before wave {other['wave']}")
    return warnings

def scoped_tests_errors(manifest):
    """scoped_tests, when given (design 0063): the tests command with {files} once, as an argument of its own, after
    a fixed program, as acceptance.files_command."""
    if "scoped_tests" not in manifest:
        return []
    value = manifest["scoped_tests"]
    if not isinstance(value, str) or not value.strip():
        return ["scoped_tests: must be the tests command with {files} where the test files go."]
    try:
        tokens = shlex.split(value)
    except ValueError:
        tokens = value.split()
    if tokens.count(FILES_TOKEN) != 1:
        return ["scoped_tests: needs {files} exactly once, as an argument of its own."]
    if tokens[0] == FILES_TOKEN:
        return ["scoped_tests: cannot start with {files}."]
    if open_ended_command(value.replace(FILES_TOKEN, "*")):
        return ["scoped_tests: is too broad: the program and its script must be fixed before {files} "
                "(e.g. python3 -m pytest -q {files})."]
    return []

def maintainer_errors(manifest):
    """The maintainer flag (a plan for the flow itself, run by hand): a boolean, and true only in the flow's repo."""
    errors = []
    flag = manifest.get("maintainer")
    if flag is not None and not isinstance(flag, bool):
        errors.append("maintainer: must be true or false.")
    elif flag and not is_flow_repo(ROOT):
        errors.append("maintainer: a plan run by hand is only for the agentic-flow repository "
                      "(.claude-plugin/plugin.json "
                      f"named {FLOW_NAME} and {TEMPLATE_MARKER} on README.md's first line).")
    return errors

def files_command_errors(at):
    """acceptance.files_command, when given: the acceptance command with {files} once, as an argument of its own,
    after a fixed program. The first check that fails is the one reported."""
    if not isinstance(at, dict) or "files_command" not in at:
        return []
    value = at["files_command"]
    if not isinstance(value, str) or not value.strip():
        return ["acceptance: 'files_command' must be the acceptance command with {files} where the test files go."]
    try:
        tokens = shlex.split(value)
    except ValueError:
        tokens = value.split()
    if tokens.count(FILES_TOKEN) != 1:
        return ["acceptance: 'files_command' needs {files} exactly once, as an argument of its own."]
    if tokens[0] == FILES_TOKEN:
        return ["acceptance: 'files_command' cannot start with {files}."]
    if open_ended_command(value.replace(FILES_TOKEN, "*")):
        return ["acceptance: 'files_command' is too broad: the program and its script must be fixed before {files} "
                "(e.g. python3 -m pytest {files})."]
    return []

def build_errors(at, table):
    """acceptance.build, when given (design 0065): "outputs" and "sources", non-empty lists of relative paths, and
    "by", when given, a package of the manifest (design 0074)."""
    if not isinstance(at, dict) or "build" not in at:
        return []
    build = at["build"]
    lists = [build.get(k) for k in ("outputs", "sources")] if isinstance(build, dict) else [None]
    if all(isinstance(v, list) and v and all(relative_path(p) for p in v) for v in lists):
        by = build.get("by")
        return [] if "by" not in build or (isinstance(by, str) and by in table) else \
            ["acceptance: 'build.by' must name a work package of this manifest."]
    return ["acceptance: 'build' needs 'outputs' and 'sources', non-empty lists of relative paths "
            "(a folder ends in /)."]

def relative_path(value):
    """A non-empty relative path, without a ".." part."""
    if not isinstance(value, str) or not value.strip():
        return False
    parts = value.replace("\\", "/").split("/")
    return not value.startswith(("/", "\\")) and ":" not in value and ".." not in parts

def package_errors(manifest, table, references=True, dirty=frozenset()):
    """The work packages: at least one, no reserved or duplicate IDs, the acceptance command, each WP's fields,
    its mirror references and its dependencies."""
    errors = []
    if not table:
        errors.append("The manifest has no work_packages.")
    for rid in RESERVED_IDS & set(table):
        errors.append(f"'{rid}' is a reserved ID.")
    at = manifest.get("acceptance")
    if at is not None and not (isinstance(at, dict) and isinstance(at.get("command"), str) and at["command"].strip()):
        errors.append("acceptance: needs 'command', the command that runs the acceptance tests.")
    errors += files_command_errors(at) + build_errors(at, table)
    seen = set()
    for wp in manifest.get("work_packages", []):
        if not isinstance(wp, dict) or "id" not in wp:
            errors.append(f"Work package without an id: {wp}")
            continue
        if wp["id"] in seen:
            errors.append(f"{wp['id']}: duplicate ID.")
        seen.add(wp["id"])
        if not WP_ID_RE.fullmatch(wp["id"]):
            errors.append(f"{wp['id']}: the ID must look like WP-<number>.")
        for key in ("wave", "files"):
            if key not in wp:
                errors.append(f"{wp['id']}: missing field '{key}'.")
        errors += mirror_errors(wp, references, dirty)
        acs = wp.get("acs", [])
        if not isinstance(acs, list) or any(not isinstance(a, str) or not AC_RE.fullmatch(a) for a in acs):
            errors.append(f"{wp['id']}: 'acs' must be a list of criteria such as [\"AC-001\"].")
        if "config_edit" in wp and not isinstance(wp["config_edit"], bool):
            errors.append(f"{wp['id']}: 'config_edit' must be true or false.")
        if not isinstance(wp.get("wave", 0), int):
            errors.append(f"{wp['id']}: 'wave' must be an integer.")
        if not isinstance(wp.get("depends_on", []), list):
            errors.append(f"{wp['id']}: 'depends_on' must be a list of WP IDs.")
            continue
        for dep in wp.get("depends_on", []):
            if dep not in table:
                errors.append(f"{wp['id']}: depends on {dep}, which does not exist.")
            elif not isinstance(table[dep].get("wave", 0), int) or not isinstance(wp.get("wave", 0), int):
                continue  # the wave type is already reported
            elif table[dep].get("wave", 0) >= wp.get("wave", 0):
                errors.append(f"{wp['id']} (wave {wp.get('wave')}) depends on {dep} (wave {table[dep].get('wave')}): "
                              "it must be in an earlier wave.")
    return errors

def ownership_errors(manifest, maintainer):
    """Every entity's files: paths as git shows them, inside the repo, ownable, and owned by one entity."""
    errors = []
    for ent in entities(manifest).values():
        files = ent.get("files", [])
        if not isinstance(files, list) or not all(isinstance(f, str) for f in files):
            errors.append(f"{ent['id']}: 'files' must be a list of paths.")
            continue
        for f in files:
            # Paths are compared as text, so they are written as git shows them.
            if "\\" in f or "//" in f or f.startswith("./") or "/./" in f:
                errors.append(f"{ent['id']}: write the path as git shows it (no ./, // or backslashes): {f}")
                continue
            if f.startswith("/") or ".." in Path(f).parts:
                errors.append(f"{ent['id']}: path not relative to the repo: {f}")
            if f.startswith(".claude/") and maintainer:
                problem = never_owned_problem(f)
                if problem:
                    errors.append(f"{ent['id']}: cannot own '{f}': {problem}")
            elif (f == "architecture.md" or f.startswith(".claude/") or f.startswith(ARCHIVE_DIR)
                  or f in ("", "./", "/")):
                errors.append(f"{ent['id']}: cannot own '{f}'.")
    owners = [(f, e["id"]) for e in entities(manifest).values() if isinstance(e.get("files"), list)
              for f in e["files"] if isinstance(f, str)]
    for i, (fa, wa) in enumerate(owners):
        for fb, wb in owners[i + 1:]:
            if wa != wb and owner_conflict(fa, fb):
                errors.append(f"File with two owners: {fa} ({wa}) and {fb} ({wb}).")
    return errors

def command_errors(manifest):
    """allow_bash rules and the acceptance/verify commands: well formed and not open-ended."""
    errors = []
    for rule in manifest.get("allow_bash", []) + qa_entity(manifest)["allow_bash"] + at_entity(manifest)["allow_bash"]:
        if not re.fullmatch(r"Bash\(.+\)", rule):
            errors.append(f"allow_bash: malformed rule: {rule}")
        elif open_ended_rule(rule):
            errors.append(f"allow_bash: rule too broad (it would allow arbitrary execution): {rule}. "
                          "Use the specific command, e.g. Bash(npm test:*) or Bash(python3 -m pytest:*).")
    commands = [at_entity(manifest)["command"]] + list(manifest.get("verify", {}).values()
                                                       if isinstance(manifest.get("verify", {}), dict) else [])
    for cmd in commands:
        if isinstance(cmd, str) and cmd.strip() and open_ended_command(cmd):
            errors.append(f"command too broad: '{cmd}' would let the agents run anything (Bash({cmd}:*)). "
                          "Use the specific command, e.g. python3 -m pytest.")
    return errors

def shape_errors(manifest):
    """ignore and verify: the right shapes."""
    errors = []
    if not isinstance(manifest.get("ignore", []), list):
        errors.append("'ignore' must be a list of patterns.")
    verify_cfg = manifest.get("verify", {})
    if not isinstance(verify_cfg, dict) or any(k not in VERIFY_PHASES or not isinstance(v, str) or not v.strip()
                                                  for k, v in verify_cfg.items()):
        errors.append(f"'verify' must be an object with commands (text) for {', '.join(VERIFY_PHASES)}.")
    return errors

def _report_problem(path, table):
    """Why a declared report path is refused, or None."""
    if not isinstance(path, str) or not path.strip():
        return "must be a non-empty path"
    if path.startswith("/") or re.match(r"^[A-Za-z]:", path) or "\\" in path or ".." in path.split("/"):
        return f"'{path}' must be relative, with forward slashes and no '..'"
    owner = next((wid for wid, wp in table.items() if any(owns(f, path) for f in wp.get("files", []))), None)
    return f"'{path}' is a file of {owner}; a report is an artefact nobody owns" if owner else None

def report_errors(manifest):
    """reports: optional; an object mapping a verify phase or "acceptance" to the relative path of the XML report its
    command writes."""
    reports = manifest.get("reports")
    if reports is None:
        return []
    if not isinstance(reports, dict):
        return ["reports: must be an object, e.g. {\"tests\": \"test-results.xml\"}."]
    keys = VERIFY_PHASES + ("acceptance",)
    errors, table = [], wps(manifest)
    for key, path in reports.items():
        if key not in keys:
            errors.append(f"reports: unknown key '{key}' (one of {', '.join(keys)}).")
            continue
        problem = _report_problem(path, table)
        if problem:
            errors.append(f"reports: {key}: {problem}.")
    return errors

def qa_guide_errors(manifest, references=True):
    """qa.guides: optional (design 0057); relative paths with forward slashes and no '..'; with references, each an
    existing file under ROOT (a run may create one, so a run's validate does not look them up)."""
    guides = (manifest.get("qa") or {}).get("guides") if isinstance(manifest.get("qa"), dict) else None
    if guides is None:
        return []
    if not isinstance(guides, list):
        return ['qa: "guides" must be a list of paths, e.g. ["docs/verify/ui.md"].']
    errors = []
    for path in guides:
        if not isinstance(path, str) or not path.strip():
            errors.append("qa: guides: each guide must be a non-empty path.")
        elif path.startswith("/") or re.match(r"^[A-Za-z]:", path) or "\\" in path or ".." in path.split("/"):
            errors.append(f"qa: guides: '{path}' must be relative, with forward slashes and no '..'.")
        elif references and not (ROOT / path).is_file():
            errors.append(f"qa: guides: '{path}' does not exist.")
    return errors

def retry_errors(manifest):
    """retry: optional (design 0051); {"pattern": a regex, "command": a command with {tests} as a word of its own},
    and a `reports` entry for a verify phase, since the failing tests are read from it by name."""
    retry = manifest.get("retry")
    if retry is None:
        return []
    if not isinstance(retry, dict):
        return ['retry: must be an object, e.g. {"pattern": "^e2e_", "command": "npx playwright test {tests}"}.']
    errors = []
    try:
        if "pattern" in retry:
            re.compile(retry["pattern"])
    except (TypeError, re.error):
        errors.append("retry: 'pattern' must be a regular expression over a failing test's name.")
    command = retry.get("command")
    if not isinstance(command, str) or "{tests}" not in words(command):
        errors.append("retry: 'command' must hold {tests} as a word of its own, where the failing tests go.")
    reports = manifest.get("reports")
    if not isinstance(reports, dict) or not set(reports) & set(VERIFY_PHASES + ("acceptance",)):
        errors.append("retry: needs a `reports` entry for a verify phase or acceptance, to read the failing tests by "
                      "name.")
    return errors

def known_packs():
    return sorted(p.stem for p in RULES_LIBRARY.glob("*.md") if p.stem != "common")

def stack_errors(manifest):
    stack = manifest.get("stack", [])
    if not isinstance(stack, list) or not all(isinstance(s, str) for s in stack):
        return ["'stack' must be a list of languages, e.g. [\"python\"]."]
    packs = known_packs()
    if not packs:
        return []  # no rules library (an old install): nothing to validate against
    return [f"stack: no rules for '{s}'. Available: {', '.join(packs)}. If the language is not there, "
            f"remove it from 'stack' and put its conventions in section 7." for s in stack if s not in packs]

def docs_errors(manifest):
    if "docs" not in manifest:
        return []
    docs = docs_entity(manifest)
    if not docs or not isinstance(docs["files"], list) or not all(isinstance(f, str) for f in docs["files"]):
        return ["'docs' must be an object with 'files' (a list of paths) and, optionally, 'codemap'."]
    cm = docs["codemap"]
    if cm is None:
        return []
    if not isinstance(cm, str) or not cm.endswith(".md") or cm.startswith("/") or ".." in Path(cm).parts \
            or cm.startswith((".claude/", ARCHIVE_DIR)) or cm == "architecture.md":
        return [f"docs.codemap must be a .md path relative to the repo, outside .claude/ and {ARCHIVE_DIR}: {cm}"]
    owners = [e["id"] for e in entities(manifest).values()
              if e["id"] != "DOCS" and any(owns(f, cm) for f in e["files"])]
    if not owners:
        return []
    return [f"docs.codemap ({cm}) is generated by agentic.py: it cannot belong to {', '.join(owners)}."]

def frontmatter_model(path):
    fm = FRONTMATTER_MODEL_RE.match(path.read_text(encoding="utf-8"))
    if not fm:
        return None
    m = re.search(r"^model:\s*(\S+)\s*$", fm.group(1), re.M)
    return m.group(1).strip("\"'") if m else None

def agent_model_errors(manifest):
    """Orchestrated agents on the latest Sonnet and the architect on the latest Opus, declared by alias."""
    errors = []
    names = ({"implementer", "qa", "test-author", "test-auditor", "reviewer", "standards-reviewer", "gatekeeper",
              "verifier"}
             | {wp.get("agent", "implementer") for wp in wps(manifest).values()})
    if docs_entity(manifest):
        names.add("doc-updater")
    for name in sorted(names):
        f = ROOT / ".claude" / "agents" / f"{name}.md"
        if not f.exists():
            errors.append(f"Agent '{name}': {f.relative_to(ROOT)} does not exist.")
            continue
        model = frontmatter_model(f)
        expected = AGENT_MODEL_OVERRIDES.get(name, WORKER_MODEL)
        if model != expected:
            errors.append(f"Agent '{name}': its frontmatter must say 'model: {expected}' "
                          f"(the latest {expected.capitalize()}), not '{model}'.")
    plan_reviewer = ROOT / ".claude" / "agents" / "plan-reviewer.md"
    if plan_reviewer.exists() and frontmatter_model(plan_reviewer) != ARCHITECT_MODEL:
        errors.append(f"Agent 'plan-reviewer': its frontmatter must say 'model: {ARCHITECT_MODEL}' (the latest Opus), "
                      f"not '{frontmatter_model(plan_reviewer)}'.")
    for command, expected, label in (("architect", ARCHITECT_MODEL, "the latest Opus"),
                                     ("implement", WORKER_MODEL, "the latest Sonnet")):
        f = ROOT / ".claude" / "commands" / f"{command}.md"
        if f.exists() and frontmatter_model(f) != expected:
            errors.append(f"/{command}: its frontmatter must say 'model: {expected}' ({label}), "
                          f"not '{frontmatter_model(f)}'.")
    return errors

def mirror_errors(wp, references=True, dirty=frozenset()):
    """References to existing code ("mirror") must really exist: catches invented paths or lines. references=False:
    only the form and the paths that would leave the repo, no file or range (checked by validate alone). A range that
    no longer fits a file in `dirty` (the run's own edits) is no error: moved_mirror_warnings reports it."""
    errors = []
    mirror = wp.get("mirror", [])
    if not isinstance(mirror, list):
        return [f"{wp['id']}: 'mirror' must be a list of 'path[:start[-end]]'."]
    for ref in mirror:
        m = MIRROR_RE.match(str(ref))
        if not m:
            errors.append(f"{wp['id']}: malformed mirror reference: {ref}")
            continue
        rel, start, end = m.group(1), m.group(2), m.group(3)
        if not references:
            if ".." in Path(rel).parts or rel.startswith("/"):
                errors.append(f"{wp['id']}: mirror points to a file that does not exist: {rel}")
            continue
        state = range_state(rel, start, end, dirty)
        if state == "missing":
            errors.append(f"{wp['id']}: mirror points to a file that does not exist: {rel}")
        elif state == "out":
            errors.append(f"{wp['id']}: mirror {ref} out of range ({rel} has {line_count(ROOT / rel)} lines).")
    return errors

def dirty_files():
    """The paths with uncommitted changes against HEAD, relative to ROOT (staged and unstaged): a run's own edits.
    An empty set when git fails (no repo, no commit). Design 0048."""
    try:
        r = subprocess.run(["git", "diff", "--name-only", "--relative", "-z", "HEAD"], cwd=ROOT, capture_output=True)
    except (OSError, subprocess.SubprocessError):  # git is not installed
        return set()
    return set(r.stdout.decode("utf-8", "replace").split("\0")) - {""} if r.returncode == 0 else set()

def line_count(path):
    with path.open(encoding="utf-8", errors="replace") as f:
        return sum(1 for _ in f)

def range_state(rel, start, end, dirty):
    """"missing" (the path leaves the repo or is not a file), "ok", "moved" (the range is outside the file's lines and
    the file has uncommitted changes) or "out" (outside, on a clean file)."""
    f = ROOT / rel
    if ".." in Path(rel).parts or rel.startswith("/") or not f.is_file():
        return "missing"
    if not start:
        return "ok"
    a, b = int(start), int(end or start)
    if 1 <= a <= b <= line_count(f):
        return "ok"
    return "moved" if Path(rel).as_posix() in dirty else "out"

def moved_mirror_warnings(manifest, dirty=None):
    """One warning per mirror reference whose range no longer fits a file with uncommitted changes (design 0048)."""
    dirty = dirty_files() if dirty is None else dirty
    warnings = []
    for wp in manifest.get("work_packages", []):
        mirror = wp.get("mirror", []) if isinstance(wp, dict) else []
        for ref in mirror if isinstance(mirror, list) else []:
            m = MIRROR_RE.match(str(ref))
            if m and range_state(m.group(1), m.group(2), m.group(3), dirty) == "moved":
                warnings.append(f"{wp.get('id')}: mirror {ref} no longer fits {m.group(1)}, which has uncommitted "
                                "changes: not checked")
    return warnings

# ---------- waivers: reflex findings the plan accepts, with the narrowest scope and who decided ----------

WAIVER_KEYS = {"rule", "scope", "reason"}
WAIVER_REASON_RE = re.compile(r"^[^:\s][^:]*: \S.{9,}$")
WAIVER_MIN_RULE = 3
SCOPE_FORBIDDEN = set("*?[")

def installed_rules_text():
    """The text of the installed rules (the library when none are installed), casefolded; None when neither exists."""
    for folder in (RULES_DIR, RULES_LIBRARY):
        files = sorted(folder.glob("*.md")) if folder.is_dir() else []
        if files:
            return "\n".join(f.read_text(encoding="utf-8") for f in files).casefold()
    return None

def scope_shape_ok(scope):
    return (bool(scope) and scope not in (".", "./") and not scope.startswith("/")
            and ".." not in Path(scope).parts and not (SCOPE_FORBIDDEN & set(scope)))

def scope_in_a_zone(scope, table):
    return any(scope == f or (f.endswith("/") and scope.startswith(f))
               for wp in table.values() for f in wp.get("files", []) if isinstance(f, str))

def waiver_problem(waiver, table, rules, earlier):
    """The first problem of one waiver, or None."""
    shaped = isinstance(waiver, dict) and set(waiver) == WAIVER_KEYS
    if not (shaped and all(isinstance(v, str) for v in waiver.values())):
        return 'must be {"rule", "scope", "reason"}, all text'
    rule, scope = waiver["rule"].strip().casefold(), waiver["scope"]
    if rules is not None and (len(rule) < WAIVER_MIN_RULE or rule not in rules):
        return f'rule "{waiver["rule"]}" is not in the installed rules'
    if not scope_shape_ok(scope):
        return f'scope "{scope}" must be one file or one folder ending in "/"'
    if not scope_in_a_zone(scope, table):
        return f'scope "{scope}" is wider than any package\'s files'
    if not WAIVER_REASON_RE.match(waiver["reason"]):
        return 'reason must be "<who decided>: <evidence>"'
    key = (rule, scope)
    return f"repeats waivers[{earlier[key]}]" if key in earlier else None

def waiver_errors(manifest):
    """The optional "waivers" list: at most one error per waiver, the first that applies."""
    waivers = manifest.get("waivers")
    if waivers is None:
        return []
    if not isinstance(waivers, list):
        return ['waivers: must be a list of {"rule", "scope", "reason"}.']
    table, rules, earlier, errors = wps(manifest), installed_rules_text(), {}, []
    for i, waiver in enumerate(waivers):
        problem = waiver_problem(waiver, table, rules, earlier)
        if problem:
            errors.append(f"waivers[{i}]: {problem}")
        else:
            earlier[(waiver["rule"].strip().casefold(), waiver["scope"])] = i
    return errors


# ---------- section 4b: where each fact of the plan comes from ----------

REF_TOKEN_RE = re.compile(r"^[\w./-]+:\d+(-\d+)?$")  # path:start[-end]; reference_candidate tells files apart
SOURCES = ("read", "inferred")

def table_cells(line):
    """The cells of a markdown table row, split on "|" outside backticks; an escaped "\\|" stays in its cell."""
    cells, current, quoted = [], "", False
    for ch in line.strip():
        if ch == "`":
            quoted = not quoted
        if ch == "|" and not quoted and not current.endswith("\\"):
            cells.append(current)
            current = ""
        else:
            current += ch
    cells.append(current)
    return [c.strip() for c in cells[1:-1]] if line.strip().endswith("|") else [c.strip() for c in cells[1:]]

def reference_candidate(token):
    """True for path:start[-end] whose path holds "/" or "." (".gitignore", "src/a.py") or names an existing file
    under ROOT ("Makefile"); "localhost:8080" is not one."""
    if not REF_TOKEN_RE.match(token):
        return False
    path = token.rpartition(":")[0]  # the regex allows no other ":"
    if "/" in path or "." in path:
        return True
    return ".." not in Path(path).parts and (ROOT / path).is_file()

def reference_state(token, dirty=frozenset()):
    path, _, lines = token.rpartition(":")
    a, _, b = lines.partition("-")
    return range_state(path, a, b or a, dirty)

def reference_ok(token):
    return reference_state(token) == "ok"

def row_problem(n, cells, column, references=True, dirty=frozenset()):
    """(the row's error or None, its warning or None)."""
    source = cells[column].replace("`", "").strip().casefold() if column < len(cells) else ""
    if source not in SOURCES:
        return f"section 4b, row {n}: Source must be read or inferred", None
    if source == "inferred":
        return None, None
    tokens = [t for cell in cells for t in re.findall(r"`([^`]+)`", cell) if reference_candidate(t)]
    if not tokens:
        return f"section 4b, row {n}: read needs a file:line", None
    if not references:
        return None, None
    states = [(t, reference_state(t, dirty)) for t in tokens]
    bad = next((t for t, s in states if s in ("missing", "out")), None)
    if bad:
        return f"section 4b, row {n}: {bad} does not exist or is out of range", None
    moved = next((t for t, s in states if s == "moved"), None)
    if moved:
        return None, f"section 4b, row {n}: {moved} no longer fits a file with uncommitted changes: not checked"
    return None, None

def provenance_problems(text, references=True, dirty=None):
    """(errors, warnings) for section 4b of an architecture.md text: each row read (checked) or inferred.
    references=False: a read row still needs a file:line, but it is not looked up (design 0042)."""
    body = next((lines for kind, key, lines in split(text) if kind == "section" and key == "4b"), None)
    rows = [line for line in body or [] if line.lstrip().startswith("|")]
    if len(rows) < 2:
        return [], []
    header = [c.casefold() for c in table_cells(rows[0])]
    if "source" not in header:
        return [], ["section 4b has no Source column: mark each row read or inferred"]
    if references and dirty is None:
        dirty = dirty_files()
    column, errors, warnings = header.index("source"), [], []
    for n, row in enumerate(rows[2:], 1):
        problem, warning = row_problem(n, table_cells(row), column, references, dirty or frozenset())
        errors += [problem] if problem else []
        warnings += [warning] if warning else []
    return errors, warnings

def require_valid(references=False, dirty=None):
    """The valid manifest, or exit 1. Only `validate` checks references (mirror files and ranges)."""
    try:
        manifest = load_manifest()
    except ManifestError as e:
        die(str(e))
    try:
        errors = validate(manifest, references, dirty)
    except (TypeError, AttributeError) as e:  # a field of the wrong JSON type, past what the checks name
        errors = [f"a field has the wrong type ({e})"]
    if errors:
        die("Invalid manifest:\n  " + "\n  ".join(errors))
    return manifest


# ---------- criterion numbers the existing tests already carry (design 0042) ----------

REUSED_FILES_SHOWN = 3
PLAN_CRITERION_RE = re.compile(r"^- (AC-\d+) ·", re.M)


def plan_criteria(manifest, text):
    """The plan's criteria as AC-NNN: its `- AC-NNN ·` lines and every package's acs."""
    found = set(PLAN_CRITERION_RE.findall(text))
    for wp in wps(manifest).values():
        found |= {a for a in wp.get("acs", []) if isinstance(a, str) and AC_RE.fullmatch(a)}
    return {f"AC-{int(a[3:]):03d}" for a in found}


def test_numbers(manifest, text):
    """{AC-NNN: [files]} for the repository's test files, minus those the plan names (its own). An
    acceptance file a run wrote counts as it was before that run (design 0098, issue 330)."""
    zones = list(at_entity(manifest)["files"]) + list(qa_entity(manifest)["files"])
    numbers, own = {}, own_tests()
    for rel in source_files():
        if rel in text or not (TEST_PATH_RE.search(rel) or any(owns(z, rel) for z in zones)):
            continue
        for n in {int(x) for x in AC_MENTION_RE.findall(before_run(rel, own) or "")}:
            numbers.setdefault(f"AC-{n:03d}", []).append(rel)
    return numbers


def reused_criteria(manifest, text):
    """[] or one warning: the plan's criterion numbers that the existing tests already carry, and the first free one.
    A failing old test with the same number would be attributed to this plan's package."""
    if not text:
        return []
    numbers = test_numbers(manifest, text)
    reused = sorted(plan_criteria(manifest, text) & set(numbers))
    if not reused:
        return []
    files = sorted({f for a in reused for f in numbers[a]})
    shown = ", ".join(files[:REUSED_FILES_SHOWN]) + (f" and {len(files) - REUSED_FILES_SHOWN} more"
                                                      if len(files) > REUSED_FILES_SHOWN else "")
    free = max(int(a[3:]) for a in numbers) + 1
    return [f"{', '.join(reused)} already appear in the tests ({shown}): a failure there is attributed to this plan's "
            f"package with the same number; number this plan's criteria from AC-{free:03d}"]

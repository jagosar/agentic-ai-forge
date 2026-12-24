"""validate's warnings for what passes here and fails in CI. The lint phase (design 0086, issue 264): a repository that
configures a linter, with no lint phase in verify, lets lint issues reach CI after a green run; the warning names the
linter's command as the CI runs it. The toolchain (design 0089, issue 278): a test that runs the repository's own
toolchain by its fixed path passes where that binary exists and fails on CI's system. It imports only core, compat
and the standard library.
"""
import fnmatch
import re
import subprocess

import compat
from core import ROOT, TEST_PATH_RE, at_entity, docs_entity, owns, qa_entity, source_files
from security_scan import blind

# Design 0090: at wave 0 the code does not exist yet, so a linter's missing-symbol errors in the acceptance tests are
# the expected red, not something the test-author can fix.
MISSING_SYMBOL_RE = re.compile(r"\b(?:undefined|undeclared|unresolved|cannot find|could not import|not defined|"
                               r"no module named|typecheck|F821|E0401|E0602|E1101|TS2304|TS2305|TS2307)\b", re.I)
BASH_RULE_RE = re.compile(r"^Bash\((.*?)(?::\*)?\)$")
MAX_TEST_FILES = 3
WINDOWS_EXTS = ("", ".exe", ".cmd", ".bat")  # Windows runs tools/go/bin/go.exe when a command says tools/go/bin/go

# (linter, the word its command holds, the config file names that configure it)
LINTERS = (
    ("golangci-lint", "golangci-lint", (".golangci.yml", ".golangci.yaml", ".golangci.toml", ".golangci.json")),
    ("ESLint", "eslint", ("eslint.config.js", "eslint.config.mjs", "eslint.config.cjs", "eslint.config.ts", ".eslintrc",
                          ".eslintrc.json", ".eslintrc.js", ".eslintrc.cjs", ".eslintrc.yml", ".eslintrc.yaml")),
    ("Ruff", "ruff", ("ruff.toml", ".ruff.toml")),
    ("Flake8", "flake8", (".flake8",)),
    ("RuboCop", "rubocop", (".rubocop.yml",)),
    ("SwiftLint", "swiftlint", (".swiftlint.yml",)),
    ("Clippy", "clippy", ("clippy.toml", ".clippy.toml")),
    ("detekt", "detekt", ("detekt.yml",)),
    ("PHP_CodeSniffer", "phpcs", ("phpcs.xml", "phpcs.xml.dist")),
    ("PSScriptAnalyzer", "Invoke-ScriptAnalyzer", ("PSScriptAnalyzerSettings.psd1",)),
)
CI_FILES = (".gitlab-ci.yml", ".github/workflows/*.yml", ".github/workflows/*.yaml", "azure-pipelines.yml",
            "bitbucket-pipelines.yml", "Jenkinsfile")
MAX_CONFIGS = 3
SCANNERS = ("gitleaks", "trufflehog", "ggshield", "detect-secrets")


def _configs(files):
    """[(path, linter, word)] of the linter configs among the repository's files."""
    return [(rel, name, word) for rel in files for name, word, names in LINTERS if rel.rsplit("/", 1)[-1] in names]


def _ci_line(files, word):
    """(the first CI line that runs the linter, its file), or None."""
    for rel in sorted(f for f in files if any(fnmatch.fnmatch(f, p) for p in CI_FILES)):
        try:
            text = (ROOT / rel).read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for line in text.splitlines():
            if word in line and not line.strip().startswith("#"):
                return line.strip().lstrip("-").strip(), rel
    return None


def lint_warnings(manifest, files=None):
    """One warning when the repository configures a linter and verify has no lint phase; else []."""
    verify = manifest.get("verify")
    if isinstance(verify, dict) and verify.get("lint"):
        return []
    files = source_files() if files is None else list(files)
    found = _configs(files)
    if not found:
        return []
    configs = ", ".join(sorted({rel for rel, _, _ in found})[:MAX_CONFIGS])
    linters = ", ".join(sorted({name for _, name, _ in found}))
    ci = next((hit for hit in (_ci_line(files, word) for _, _, word in found) if hit), None)
    hint = f", e.g. what CI runs: `{ci[0]}` ({ci[1]})" if ci else ""
    return [f"{configs} configure {linters} but verify has no 'lint' phase: lint issues reach CI after a green run; "
            f"add verify.lint{hint}"]


def secret_warnings(manifest, files=None):
    """Design 0097 (issue 314): one warning when CI runs a secret scanner that nothing in verify runs; else []."""
    verify = manifest.get("verify") if isinstance(manifest.get("verify"), dict) else {}
    if verify.get("security"):
        return []
    files = source_files() if files is None else list(files)
    for scanner in SCANNERS:
        hit = None if any(scanner in str(cmd) for cmd in verify.values()) else _ci_line(files, scanner)
        if hit:
            said = blind(hit[0])
            advice = f", but not with that command: it {said[0]}; use one such as `{said[1]}`" if said else ""
            return [f"CI runs the secret scanner {scanner} (`{hit[0]}`, {hit[1]}) but verify has no 'security' phase: "
                    "a secret reaches CI after a green run; add verify.security" + advice]
    return []


def _toolchains(manifest):
    """The repo-relative programs the manifest's commands run (verify, acceptance, the allow_bash of the packages, the
    acceptance tests and QA, as sync_permissions reads them) that exist here as files git does not track: a committed
    script reaches CI with the checkout, a downloaded toolchain does not."""
    verify = manifest.get("verify") if isinstance(manifest.get("verify"), dict) else {}
    acceptance = manifest.get("acceptance") if isinstance(manifest.get("acceptance"), dict) else {}
    allowed = [*manifest.get("allow_bash", []), *at_entity(manifest)["allow_bash"], *qa_entity(manifest)["allow_bash"]]
    rules = [m.group(1) for r in allowed if isinstance(r, str) for m in [BASH_RULE_RE.match(r)] if m]
    found, tracked = set(), _tracked()
    for command in [*verify.values(), acceptance.get("command"), *rules]:
        try:
            program = compat.split(command)[0] if isinstance(command, str) and command.strip() else ""
        except (ValueError, IndexError):
            continue
        program = program[2:] if program.startswith("./") else program
        exists = any((ROOT / (program + ext)).is_file() and program + ext not in tracked for ext in WINDOWS_EXTS)
        if "/" in program and not program.startswith("/") and ".." not in program and exists:
            found.add(program)
    return sorted(found)


def _names(text, program):
    """The text names the program's path whole, or as its parts quoted in a row (filepath.Join(root, "tools", ...)),
    with or without a Windows extension."""
    parts = program.split("/")
    joined = r"""['"]\s*,\s*['"]""".join(map(re.escape, parts))
    whole = r"[/\\]+".join(map(re.escape, parts))
    ext = r"(?:\.(?:exe|cmd|bat))?"
    return re.search(rf"""['"]{joined}{ext}['"]|(?<![\w.-]){whole}{ext}(?![\w.-])""", text) is not None


def toolchain_warnings(manifest, files=None):
    """Design 0089 (issue 278): one warning per repo toolchain that test files run by its fixed path."""
    programs = _toolchains(manifest)
    if not programs:
        return []
    tests = [f for f in (source_files() if files is None else files) if TEST_PATH_RE.search(f)]
    warnings = []
    for program in programs:
        hits = [rel for rel in sorted(tests) if _names(_read(rel), program)]
        if hits:
            warnings.append(f"{', '.join(hits[:MAX_TEST_FILES])} run the repository's toolchain {program} by its path: "
                            "it exists on this system and may not on CI's; resolve it as the production code does "
                            "(PATH or an environment variable)")
    return warnings


def _read(rel):
    try:
        return (ROOT / rel).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _tracked():
    """The files git tracks, or an empty set when there is no git."""
    try:
        out = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True).stdout
    except (subprocess.CalledProcessError, FileNotFoundError):
        return set()
    return {p for p in out.decode("utf-8", "replace").split("\0") if p}


def at_lint_findings(manifest):
    """Design 0090 (issue 277): verify.lint's lines that name a file of the acceptance zone, as floor findings on AT
    the wave-0 revision sends back to the test-author; [] when there is no lint phase or it passes."""
    command = (manifest.get("verify") or {}).get("lint") if isinstance(manifest.get("verify"), dict) else None
    if not isinstance(command, str) or not command.strip():
        return []
    import time
    import verification  # lazy: validate and the hook never load it
    phase = verification.run_phase(manifest, "lint", command, "AT", time.monotonic())
    if phase.get("passed"):
        return []
    zone, changed = at_entity(manifest)["files"], _changed()  # this run's acceptance files, not an earlier plan's
    findings = []
    for line in dict.fromkeys(phase.get("_scan") or []):
        text = _relative(line)
        if MISSING_SYMBOL_RE.search(text):
            continue
        paths = [m.group(0) for m in verification.FINDING_PATH_RE.finditer(text)]
        files = [p for p in paths if p in changed and any(owns(z, p) for z in zone)]
        if files:
            findings.append({"tier": "floor", "severity": "high", "wp": "AT", "file": files[0],
                             "problem": f"lint: {text}",
                             "evidence": "verify.lint reports this line in your file: fix it"})
    return findings


def doc_checks(manifest):
    """Design 0090 (issue 290): the lint and quality lines on the files of the docs zone that changed against HEAD (the
    doc-updater's), as "lint: <line>" / "quality: <line>"; [] when none changed or no check names them."""
    entity = docs_entity(manifest) or {}
    docs, generated = entity.get("files") or [], entity.get("codemap")  # the code map is generated, not written
    changed = sorted(f for f in _changed() if any(owns(z, f) for z in docs) and f != generated)
    if not changed:
        return []
    import time
    import verification  # lazy: validate and the hook never load it
    command = (manifest.get("verify") or {}).get("lint") if isinstance(manifest.get("verify"), dict) else None
    started = time.monotonic()
    phases = [verification.run_phase(manifest, "lint", command, "DOCS", started)] if command else []
    phases += [p for p in [verification.quality_phase()] if p]
    found = []
    for phase in (p for p in phases if not p.get("passed")):
        for line in phase.get("_scan") or []:
            text = _relative(line)
            if any(re.search(rf"(?<![\w./-]){re.escape(f)}(?![\w-])", text) for f in changed):
                found.append(f"{phase['name']}: {text}")
    return list(dict.fromkeys(found + _doc_acceptance(manifest, changed, started)))


def _doc_acceptance(manifest, changed, started):
    """Design 0093 (issue 303): the failing lines of the acceptance tests that name a changed docs file (by its path
    or its file name), as "acceptance: <line>", run through files_command or the whole command; [] when no test names
    one or they pass. The whole command's lines count only when they name one of those tests or a changed file."""
    at = at_entity(manifest)
    if not at["command"]:
        return []
    names = {f for f in changed} | {f.rsplit("/", 1)[-1] for f in changed}
    pattern = re.compile("|".join(rf"(?<![\w.-]){re.escape(n)}(?![\w-])" for n in sorted(names)))
    zone = [f for f in sorted(_tracked() | _changed()) if any(owns(z, f) for z in at["files"])]
    tests = [f for f in zone if TEST_PATH_RE.search(f) and (ROOT / f).is_file() and pattern.search(_read(f))]
    if not tests:
        return []
    import time
    import command_log
    import verification  # lazy: validate and the hook never load it
    argv = verification.acceptance_argv(manifest, tests)
    r = command_log.run_logged(manifest, "acceptance", argv or at["command"], "DOCS",
                               command_log.timeout_for(time.monotonic() - started))
    if r["code"] == 0:
        return []
    if r["code"] in (124, 126, 127):
        return [f"acceptance: the acceptance command exited {r['code']}"]
    lines = [_relative(x) for x in verification.failure_lines(r["scan"])]
    if not argv:  # the whole suite: only the lines of the tests that read the docs, or of the docs themselves
        lines = [x for x in lines if any(t.rsplit("/", 1)[-1] in x for t in tests) or pattern.search(x)]
    return [f"acceptance: {x}" for x in lines] or ([] if not argv else [f"acceptance: exit {r['code']}"])


def _relative(line):
    """A scanned line with the repo's paths relative and forward-slashed, without a leading ./ on any path."""
    text = line.replace("\\", "/").replace(ROOT.as_posix() + "/", "")
    return re.sub(r"(?<![\w./-])\./(?=[\w.-])", "", text)


def _changed():
    """The files changed against HEAD, new ones included."""
    found = set()
    for args in (["diff", "--name-only", "--relative", "HEAD"], ["ls-files", "--others", "--exclude-standard"]):
        try:
            out = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                                 errors="replace", check=True).stdout
        except (subprocess.CalledProcessError, FileNotFoundError):
            continue
        found |= {p for p in out.splitlines() if p}
    return found

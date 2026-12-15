"""The lint-phase warning of validate (design 0086, issue 264): a repository that configures a linter, with no lint
phase in verify, lets lint issues reach CI after a green run. The warning names the linter's command as the CI runs
it, when a CI file does, so the flow's verdict can match the pipeline's. It imports only core and the standard library.
"""
import fnmatch

from core import ROOT, source_files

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

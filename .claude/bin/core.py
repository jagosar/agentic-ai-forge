"""The flow's shared core: paths, constants, manifest access, the ledger, locked state files and the flow-repo tests.

Every other module of the flow imports from here with explicit names; nothing here imports a domain module, so the
import graph has no cycles.
"""
import ast
import fnmatch
import json
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import compat  # noqa: E402  - the operating-system layer, next to this file
# The worktree rule lives in hook.py (never owned, installed with the flow). An older hook.py beside this core must not
# stop `agentic.py hook` before the guard's own try (an exit 1 lets the tool call through): then today's root applies.
try:
    from hook import linked_worktree  # noqa: E402
except ImportError:
    linked_worktree = None

HERE = Path(__file__).resolve().parent
ENTRY = HERE / "agentic.py"  # the entry script: what subprocesses and run_steps execute
# Where the flow is installed from: this repo, or the plugin.
SOURCE_ROOT = HERE.parents[1]


def project_root():
    """CLAUDE_PROJECT_DIR, else SOURCE_ROOT; but the script's own checkout when it is a linked git worktree of the
    repository CLAUDE_PROJECT_DIR names (Claude Code keeps the variable at the checkout the session started in)."""
    env = os.environ.get("CLAUDE_PROJECT_DIR")
    if env and linked_worktree is not None and linked_worktree(SOURCE_ROOT, env) == SOURCE_ROOT.resolve():
        return SOURCE_ROOT
    return Path(env or SOURCE_ROOT)


ROOT = project_root()
ARCH = ROOT / "architecture.md"
STATE = ROOT / ".claude" / "state"
USAGE = STATE / "usage.jsonl"
USAGE_KEYS = ("label", "input", "cache_read", "output")  # what the ledger prints of every record
USAGE_NUMBERS = ("input", "cache_read", "output", "cost_usd", "cache_write", "turns")
CLAIMS = STATE / "claims.json"
LEDGER_JSON = STATE / "ledger.json"
UNCHECKED_STAGES = "unchecked-stages.txt"  # in STATE: the stages of this run whose content was not looked at
OPEN_STAGE = "in progress"  # what the ledger says of a stage until it closes
LEDGER_MD = STATE / "ledger.md"
LEDGER_STATES = ("running", "done", "blocker", "pass", "fail", "timeout", "stopped", "error")
GATE = STATE / "gate.json"
HOOK_SEEN = STATE / "hook-seen.json"  # the hook's heartbeat: its last call, and the last one from an agent of the flow
HOOK_SEEN_MAX_AGE_S = 120  # a heartbeat older than this does not prove the hook runs now
HOOK_SEEN_COMMAND_CHARS = 300
SESSION_WINDOW_S = 600  # sessions-check: another session's hook call newer than this blocks /implement
SESSION_SHOWN_CHARS = 8  # how much of a session id sessions-check shows
GATE_MAX_DENIALS = 2  # per WP and stage; afterwards the report is let through
GATE_MAX_LINES = 40  # lines shown to the agent in a denial
RUN_ID = STATE / "run-id"  # the current run's id, written when pipeline-plan starts it (design 0068)
OWN_TESTS = STATE / "own-tests.json"  # the files this plan's runs wrote, for validate (design 0098)
RUN_FILES = STATE / "acceptance-files.json"  # the acceptance files this run wrote, with its plan's hash and title
FILES_TOKEN = "{files}"  # where they go in the manifest's acceptance.files_command
MARK_POLL_S = 0.1
GATE_TIMEOUT_S = 840  # below the hook's 900 s, so the gate times out before the CLI kills the hook
GATE_STATUSES = ("DONE", "DONE_WITH_CONCERNS")
ZONE_GATE_STATUSES = {"AT": ("DONE",), "QA": ("PASS", "FAIL")}  # a finished report, per zone (design 0029)
WP_ID_RE = re.compile(r"WP-\d+")
CONFIG = ROOT / ".claude" / "agentic.json"
BASE_TOOLS = ["Read", "Write", "Edit", "Glob", "Grep"]
QA_DEFAULT_FILES = ["qa/"]
AT_DEFAULT_FILES = ["acceptance/"]
DOCS_DEFAULT_FILES = ["README.md", "CHANGELOG.md", "docs/"]
DEFAULT_CODEMAP = "docs/CODEMAP.md"
RESERVED_IDS = {"QA", "AT", "REVIEW", "DOCS"}
ARCHIVE_DIR = "docs/architecture/"  # decision archive: written by /architect, never by a WP
# Never owned, not even by a plan for the flow itself: the settings that register the hooks, the flow's state, the two
# hook scripts and the quality baseline. Whoever could change them could reroute or relax the guard.
NEVER_OWNED = (".claude/settings.json", ".claude/settings.local.json", ".claude/state/", ".claude/bin/hook.py",
               ".claude/bin/waiting.py", ".claude/quality-baseline.json")
QUALITY_BASELINE = ".claude/quality-baseline.json"  # the clean-code ratchet: only a person writes it
FLOW_NAME = "agentic-flow"
TEMPLATE_MARKER = "<!-- agentic-flow-template -->"  # README.md's first line in the flow's own repo
RULES_LIBRARY = ROOT / ".claude" / "rules-library"
RULES_DIR = ROOT / ".claude" / "rules" / "agentic"  # Claude Code carga .claude/rules/; agentic/ lo gestiona rules-sync
# Repo scanning, shared by the stack detection, the code map, the callers and the ratchet.
SKIP_DIRS = {".git", ".claude", ".agentic-tmp", "node_modules", "vendor", ".venv", "venv", "env", "dist", "build",
             "target", "out",
             "__pycache__", ".tox", ".mypy_cache", ".pytest_cache", ".next", "coverage"}
VERSIONED_DIRS = {"build", "env", "out", "target"}  # of those, the ones that are read when git tracks something there
# Top-level public symbols, by extension, for the code map. One regex per line; private ones are skipped.
SYMBOL_RES = {
    (".py", ".pyi"): re.compile(r"^(?:async\s+)?(?:def|class)\s+([A-Za-z]\w*)"),
    (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs"): re.compile(
        r"^export\s+(?:default\s+)?(?:declare\s+)?(?:async\s+)?"
        r"(?:function\*?|class|const|let|interface|type|enum)\s+([A-Za-z_$][\w$]*)"),
    (".go",): re.compile(r"^(?:func|type)\s+(?:\([^)]*\)\s*)?([A-Z]\w*)"),
    (".rs",): re.compile(r"^pub\s+(?:async\s+)?(?:fn|struct|enum|trait|type|mod|const)\s+(\w+)"),
    (".java", ".kt", ".cs", ".swift", ".php"): re.compile(
        r"^(?:public\s+|internal\s+|open\s+|final\s+|abstract\s+|sealed\s+|data\s+|static\s+|partial\s+|readonly\s+)*"
        r"(?:class|interface|record|enum|object|struct|protocol|trait)\s+(\w+)"),
    (".rb",): re.compile(r"^(?:class|module)\s+([A-Z][\w:]*)"),
}
VERIFY_PHASES = ("build", "types", "lint", "tests", "security")  # security: design 0055
BASELINE = STATE / "baseline.json"
# Every orchestrated agent (implementers and QA) always uses the latest Sonnet. `sonnet` is the alias
# Claude Code resolves to the newest Sonnet it knows; it cannot be changed by config or environment.
WORKER_MODEL = "sonnet"
READ_ONLY_AGENTS = {"verifier", "test-auditor"}  # no zone of their own: they run as the read-only REVIEW entity
DEFAULT_CONFIG = {
    "timeout_s": 1800,
    # "subscription": agents use your Claude session (subscription) even if an API key is in the environment.
    # "inherit": they inherit the environment as is (useful in CI with an API key).
    "auth": "subscription",
    "max_fix_cycles": 2,  # further --fix cycles on the same WP escalate to the human or to /architect
    "feedback": True,  # false: the flow never offers to report a stopped run (design 0102); true does not turn it on
    "escalation": True,  # the last fix attempt of a package (2 or later) runs on the spec's escalation_model
    # "max_agent_calls": a whole number caps the model agent calls of a run (absent or null: no budget)
}
# Variables that would make an agent bill the API instead of the subscription.
API_AUTH_VARS = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")
CHILD_ENV_DROPPED = ("CLAUDE_CODE_SIMPLE",)  # documented to stop the saved login from being read
MANIFEST_RE = re.compile(r"```json\s+wp-manifest\s*\n(.*?)\n```", re.S)
# ---- Content guardrails (adapted from ECC: config-protection, block-no-verify, governance-capture) ----
# Shared by the hook (content_checks) and the stage check (content_problems).
# Quality config: creating it is allowed; modifying existing config is not (unless "config_edit": true on the WP).
PROTECTED_CONFIG_RE = re.compile(
    r"^(\.eslintrc(\.(js|cjs|json|ya?ml))?|eslint\.config\.[cm]?[jt]s|\.prettierrc(\.(js|cjs|json|ya?ml))?|"
    r"prettier\.config\.[cm]?js|\.?biome\.jsonc?|\.?ruff\.toml|\.flake8|\.pylintrc|pylintrc|\.?mypy\.ini|"
    r"pytest\.ini|tox\.ini|setup\.cfg|\.coveragerc|pyproject\.toml|tsconfig(\.[\w-]+)?\.json|"
    r"(jest|vitest|playwright)\.config\.[cm]?[jt]s|\.stylelintrc(\.\w+)?|\.golangci\.ya?ml|\.?rustfmt\.toml|"
    r"clippy\.toml|\.editorconfig|\.shellcheckrc|\.(eslint|prettier|stylelint)ignore)$", re.I)
# A security scanner's: creating it is not allowed either (design 0118), since a new one can leave the code out.
SCANNER_CONFIG_RE = re.compile(r"^trivy\.ya?ml$|"
                               r"(^|/)(\.gitleaks\.toml|\.bandit|\.semgrep\.ya?ml|\.checkov\.ya?ml|"
                               r"sonar-project\.properties|\.tfsec/config\.(ya?ml|json))$", re.I)
CONFIG_OPTION_RE = re.compile(r"\s(?:-c|--config(?:-file|-path)?)(?:\s+|=)[\"']?([^\s\"']+)")
# Unconditionally disabling tests to turn them green (conditional skipIf/skipUnless are allowed).
SKIP_MARKER_RE = re.compile(
    r"@unittest\.skip\b(?!If|Unless)|\bunittest\.skip\(|@skip\(|\bexpectedFailure\b|"
    r"pytest\.mark\.(skip|xfail)\b(?!if)|\bpytest\.(skip|xfail)\(|"
    r"\b(it|test|describe|context)\.(skip|only|todo)\(|\bx(it|describe|test)\(|\bf(it|describe)\(|"
    r"\bt\.Skip(Now)?\(|#\[ignore\]|"
    r"\.skipTest\(|\braise\s+(?:unittest\.)?SkipTest\b|\bskip(?:If|if)\(\s*True\b|\bskipUnless\(\s*False\b")
# A criterion number as test names and failing lines carry it ("AC-012", "test_ac_012", "ac 12"); verification and
# validate read it the same way.
AC_MENTION_RE = re.compile(r"(?<![A-Za-z0-9])AC[-_ ]?(\d+)", re.I)
TEST_PATH_RE = re.compile(r"(^|/)(tests?|spec|__tests__|acceptance|qa)/|(^|/)test_[^/]*$|"
                          r"_test\.\w+$|\.(test|spec)\.\w+$")
# Test files that name themselves otherwise than TEST_PATH_RE expects: ATest.java, UserTests.cs, a.Tests.ps1.
TEST_NAME_RE = re.compile(r"(?:Tests?|IT)\.(?:java|kt|cs|php|swift)$|\.Tests\.ps1$|_spec\.rb$|(?:^|/)conftest\.py$")
SECRET_RES = [
    (re.compile(r"AKIA[0-9A-Z]{16}"), "an AWS access key"),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{40,}"), "a GitHub token"),
    (re.compile(r"sk-ant-[A-Za-z0-9_\-]{20,}"), "an Anthropic key"),
    (re.compile(r"\bsk-(proj-)?[A-Za-z0-9]{32,}"), "an sk- style API key"),
    (re.compile(r"xox[baprs]-[A-Za-z0-9-]{10,}"), "a Slack token"),
    (re.compile(r"AIza[0-9A-Za-z_\-]{35}"), "a Google key"),
    (re.compile(r"-----BEGIN (RSA |EC |DSA |OPENSSH |PGP )?PRIVATE KEY"), "a private key"),
]
# The usual agent shortcuts (issue 57): blocked when a change adds them to code. (regex, what, tests only)
SHORTCUT_RES = [
    (re.compile(r"\bexcept(\s+(Exception|BaseException)(\s+as\s+\w+)?)?\s*:[ \t]*(#[^\n]*)?\n?[ \t]*pass\b"),
     "an exception swallowed with pass", False),
    (re.compile(r"\bcatch\s*(\([^)]*\))?\s*\{\s*\}"), "an empty catch block", False),
    (re.compile(r"\bassert\s+True\b|\bassertTrue\(\s*True\s*\)|"
                r"expect\(\s*true\s*\)\.(toBe|toEqual)\(\s*true\s*\)"), "an assertion that is always true", True),
    (re.compile(r"\[DEBUG-"), "a [DEBUG-] log left behind", False),
    # design 0054 (issue 67): a shortcut marker must say its limit and when to upgrade it
    (re.compile(r"(?:#|//|/\*|--)[ \t]*shortcut:(?![^\n,]+,[^\n]*\S)[^\n]*"),
     "a shortcut marker without its limit and when to upgrade", False),
]
# A call whose name starts with one of these counts as an assertion (self.assertIn, pytest.raises, check_total...).
ASSERT_CALL_PREFIXES = ("assert", "check", "expect", "verify", "fail", "raises")
# The shortcuts are looked for in code only: documentation that names them (a design, the guide) is not blamed.
CODE_SUFFIXES = (".py", ".pyi", ".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx", ".java", ".kt", ".go", ".rb", ".php",
                 ".cs", ".swift", ".rs")



def _asserts(fn):
    """Whether a test function asserts: an assert statement, or a call named like an assertion."""
    for node in ast.walk(fn):
        if isinstance(node, ast.Assert):
            return True
        if isinstance(node, ast.Call):
            name = getattr(node.func, "attr", None) or getattr(node.func, "id", None) or ""
            if name.startswith(ASSERT_CALL_PREFIXES):
                return True
    return False


def assertless_tests(text):
    """How many test_* functions, at module level or directly in a class, assert nothing. 0 when it does not parse."""
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return 0
    bodies = [tree.body] + [n.body for n in tree.body if isinstance(n, ast.ClassDef)]
    tests = [fn for body in bodies for fn in body
             if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)) and fn.name.startswith("test_")]
    return sum(1 for fn in tests if not _asserts(fn))


def is_test_path(path):
    """A test file by its folder or by its name, as each language names them."""
    return bool(TEST_PATH_RE.search(path) or TEST_NAME_RE.search(path))

def disabled_tests(path, text):
    """How many marks that disable a test the text holds: those of SKIP_MARKER_RE, and those of the pack of the file's
    language. A place that both find counts once."""
    count, end = 0, -1
    spans = sibling("lang_packs").skips(path, text)
    if TEST_PATH_RE.search(path) or not path.endswith("conftest.py"):  # a root one adds its marks under a condition
        spans += [m.span() for m in SKIP_MARKER_RE.finditer(text)]
    for start, stop in sorted(spans):
        count += start >= end
        end = max(end, stop)
    return count

def was_there(owner, path):
    """Whether the file was there when the stage of that agent opened, or is there now when that cannot be told: a
    file the agent has just created is its own to correct (design 0128)."""
    tree = STATE / f"tree-{stage_of(owner)}.txt"

    def git(*args):
        return subprocess.run(["git", *args, "--", path], cwd=ROOT, capture_output=True)
    if tree.exists():
        listed = git("ls-tree", "--name-only", tree.read_text(encoding="utf-8").strip())
        if listed.returncode == 0 and (listed.stdout.strip() or git("check-ignore", "-q").returncode == 1):
            return bool(listed.stdout.strip())
    return (ROOT / path).exists()  # no tree, or one that does not hold the files git ignores

def config_refused(path, existed):
    """Whether a write there needs the package's config_edit. A file the security command names is its configuration."""
    name = Path(path).name
    if SCANNER_CONFIG_RE.search(path) or existed and (PROTECTED_CONFIG_RE.match(name)
                                                      or sibling("lang_packs").is_config(name)):
        return True
    try:
        verify = load_manifest().get("verify")
    except (ManifestError, OSError):
        return False
    command = verify.get("security") if isinstance(verify, dict) else None
    return path in {x.removeprefix("./") for x in CONFIG_OPTION_RE.findall(command if isinstance(command, str) else "")}

def shortcut_problems(path, old, new):
    """What a change to a code file adds of SHORTCUT_RES, plus a Python test without an assertion; and, in any file but
    prose, what silences a security scanner (design 0118)."""
    silent = sibling("security_scan").silenced(path, old, new)
    if not path.endswith(CODE_SUFFIXES):
        return silent
    is_test = bool(TEST_PATH_RE.search(path))
    found = silent + [what for rx, what, tests_only in SHORTCUT_RES
             if (is_test or not tests_only) and len(rx.findall(new)) > len(rx.findall(old or ""))]
    if is_test and path.endswith(".py") and assertless_tests(new) > assertless_tests(old or ""):
        found.append("a test without an assertion")
    return found

def root_drift():
    """Why this call would act on the wrong repository, or None. CLAUDE_PROJECT_DIR follows a session's working
    directory, and in a cloud session that directory moves between tool calls: a command run from inside one repository
    while the variable still names another would validate, measure or rewrite the other one. The signature: the
    variable is set, this script belongs to a different repository, and the working directory is not inside the one
    the variable names. (install and flow-history act on their target and the source: agentic.py exempts them.)"""
    if not os.environ.get("CLAUDE_PROJECT_DIR") or SOURCE_ROOT.resolve() == ROOT.resolve():
        return None
    cwd, root = Path.cwd().resolve(), ROOT.resolve()
    if cwd == root or root in cwd.parents:
        return None
    return (f"CLAUDE_PROJECT_DIR names {ROOT}, but this agentic.py belongs to {SOURCE_ROOT} and the working directory "
            f"is {cwd}: the command would act on {ROOT}. Run it from inside that repository, or unset the variable.")


# ---------- errors and configuration ----------

class ManifestError(Exception):
    pass

def die(msg, code=1):
    print(msg, file=sys.stderr)
    sys.exit(code)

def load_config():
    cfg = dict(DEFAULT_CONFIG)
    if CONFIG.exists():
        cfg.update(json.loads(CONFIG.read_text(encoding="utf-8")))
    env = os.environ
    if "AGENTIC_TIMEOUT_S" in env:
        cfg["timeout_s"] = int(env["AGENTIC_TIMEOUT_S"])
    return cfg


# ---------- manifest ----------

def load_manifest():
    if not ARCH.exists():
        raise ManifestError(f"{ARCH} does not exist. Run /architect first.")
    m = MANIFEST_RE.search(ARCH.read_text(encoding="utf-8"))
    if not m:
        raise ManifestError("architecture.md has no ```json wp-manifest``` block.")
    try:
        data = json.loads(m.group(1))
    except json.JSONDecodeError as e:
        raise ManifestError(f"The manifest is not valid JSON: {e}")
    if not isinstance(data, dict):
        raise ManifestError("The manifest must be a JSON object.")
    return data

def wps(manifest):
    return {wp["id"]: wp for wp in manifest.get("work_packages", []) if isinstance(wp, dict) and "id" in wp}

def qa_entity(manifest):
    qa = manifest.get("qa", {})
    return {"id": "QA", "files": qa.get("files", QA_DEFAULT_FILES), "allow_bash": qa.get("allow_bash", [])}

FLOW_COMMAND_RE = re.compile(r"(?<![\w.-])agentic\.py(?![\w.-])")  # not .agentic-tmp/, agentic-ai-forge, agentic/
BACKGROUND_REFUSAL = ("run the flow's commands (agentic.py) in the foreground: a subagent cannot stop a background "
                      "task. Run it again without run_in_background.")


def outside_repo_hint(cwd):
    """Design 0066 (issue 231): the hint for an agent whose shell is outside the repository, or ""."""
    if not cwd:
        return ""
    try:
        root, here = ROOT.resolve(), Path(cwd).resolve()
    except (OSError, RuntimeError, ValueError):
        return ""
    if here == root or root in here.parents:
        return ""
    return f" Your shell is in {cwd}, outside the repository: run `cd \"{root}\"` first, then the claim."


def sibling_worktree_hint(path):
    """Design 0088 (issue 202): the hint for a write that lands in another linked worktree of this repository, or "".
    The guard protects the checkout the session started in, by design: the flow there needs a session started there."""
    other = linked_worktree(Path(path).parent, ROOT) if linked_worktree is not None else None
    if other is None or other == ROOT.resolve():
        return ""
    return (f" {path} is in the git worktree {other}, but this session's guard protects {ROOT}, the checkout the "
            f"session started in: to run the flow in that worktree, start the session there (`cd \"{other}\"`).")


def at_entity(manifest):
    at = manifest.get("acceptance", {})
    return {"id": "AT", "files": at.get("files", AT_DEFAULT_FILES), "allow_bash": at.get("allow_bash", []),
            "command": at.get("command"), "files_command": at.get("files_command"), "build": at.get("build")}

def at_opened(manifest):
    """The test-author with what it may write now: its zone, and the old tests open for its repair (design 0117) that
    still belong to nobody: a record a dead run left must not collide with the plan that gives the file to a package."""
    entity, docs = at_entity(manifest), docs_entity(manifest) or {}
    owners = [qa_entity(manifest), entity, docs, *wps(manifest).values()]
    owned = [f for o in owners for f in o.get("files") or [] if isinstance(f, str)]
    extra = [f for f in sibling("old_tests").opened() if not any(owns(o, f) for o in owned)]
    return dict(entity, files=[*entity["files"], *extra]) if extra else entity

def review_entity(manifest):
    return {"id": "REVIEW", "files": [], "allow_bash": []}  # read-only: the hook blocks any write

def docs_entity(manifest):
    """The doc-updater's zone. It only exists if the manifest has a "docs" section (living documentation)."""
    docs = manifest.get("docs")
    if not isinstance(docs, dict):
        return None
    return {"id": "DOCS", "files": docs.get("files", DOCS_DEFAULT_FILES), "allow_bash": [],
            "codemap": docs.get("codemap", DEFAULT_CODEMAP)}

def codemap_path(manifest):
    docs = docs_entity(manifest) if manifest else None
    return docs["codemap"] if docs else None

def entities(manifest):
    """Everything that can claim ownership of files: WPs, QA, acceptance, the reviewer and documentation."""
    table = wps(manifest)
    table["QA"] = qa_entity(manifest)
    table["AT"] = at_opened(manifest)
    table["REVIEW"] = review_entity(manifest)
    docs = docs_entity(manifest)
    if docs:
        table["DOCS"] = docs
    return table

def owns(pattern, path):
    """An exact path, or a directory prefix if the pattern ends in '/'."""
    return path.startswith(pattern) if pattern.endswith("/") else path == pattern

def owner_conflict(a, b):
    return a == b or (a.endswith("/") and b.startswith(a)) or (b.endswith("/") and a.startswith(b))

def ignored(path, patterns):
    parts = path.split("/")
    for pat in patterns:
        if pat.endswith("/"):
            if pat[:-1] in parts[:-1] or path.startswith(pat):
                return True
        elif fnmatch.fnmatch(path, pat) or fnmatch.fnmatch(parts[-1], pat):
            return True
    return False


# ---------- the flow's own repo and its by-hand plans ----------

def is_flow_repo(root):
    """The flow's own repo: its plugin manifest is named agentic-flow and README.md starts with the template marker
    (a copy made from the template loses the marker)."""
    try:
        plugin = json.loads((root / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
        first = (root / "README.md").read_text(encoding="utf-8").split("\n", 1)[0]
    except (OSError, ValueError):
        return False
    return isinstance(plugin, dict) and plugin.get("name") == FLOW_NAME and first.strip() == TEMPLATE_MARKER

def maintainer_mode(manifest):
    """A plan for the agentic-flow repository itself: the flag, in the flow's own repo. Such a plan is executed by hand;
    a stray flag in a project relaxes nothing."""
    return manifest.get("maintainer") is True and is_flow_repo(ROOT)

def never_owned_problem(path):
    """Why `path` cannot be owned even by a plan for the flow itself, or None."""
    hit = next((n for n in NEVER_OWNED if owner_conflict(path, n)), None)
    if hit is None:
        return None
    return f"{hit} is never owned, not even by a plan for the flow itself."

def flow_path_refused(path):
    """Whether path is under .claude/, which no agent of the flow writes."""
    return path.startswith(".claude/")

BY_HAND_PLAN = ("This plan is for the agentic-flow repository itself (\"maintainer\": true): it is executed by "
                "hand, because Claude Code does not let the agents the flow starts write under .claude/. "
                "No agent was started.")

def refuse_by_hand_plan(manifest):
    """Stops (exit 1) before any agent or state when the plan is for the flow itself."""
    if maintainer_mode(manifest):
        die(BY_HAND_PLAN)


# ---------- repo files, siblings and the agents' environment ----------

def child_env(cfg, **extra):
    env = dict(os.environ, **extra)
    for var in CHILD_ENV_DROPPED:
        env.pop(var, None)
    if cfg.get("auth", "subscription") == "subscription":
        for var in API_AUTH_VARS:
            env.pop(var, None)
    return env

def source_files(root=None):
    """Repo files for detecting the stack and building the code map: git's if there is a repo, without dependencies
    or builds."""
    root = root or ROOT
    try:
        out = subprocess.run(["git", "ls-files", "-cot", "--exclude-standard", "-z"], cwd=root,  # -t: ? is untracked
                             capture_output=True, check=True).stdout.decode()
        files, tracked = [p[2:] for p in out.split("\0") if p], [p[2:] for p in out.split("\0") if p[:2] != "? "]
    except (subprocess.CalledProcessError, FileNotFoundError):
        files, tracked = [p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()], None
    hidden = hidden_filter(root, tracked)
    return sorted({f for f in files if not hidden(f) and (root / f).is_file()})

def _folders(path):
    """The folders a file is in, from the outermost."""
    names = path.split("/")[:-1]
    return ["/".join(names[:i + 1]) for i in range(len(names))]

def hidden_filter(root, tracked):
    """The test that tells whether a file of `root` is in a folder the controls do not read (design 0128): one of
    SKIP_DIRS, but those of VERSIONED_DIRS where git tracks something, or a virtual environment where it tracks
    nothing. `tracked`: git's tracked paths, or None without git. The root itself is never judged."""
    versioned = {folder for path in tracked or () for folder in _folders(path)}
    known = {}

    def skipped(folder):
        if folder not in known:
            name = folder.rsplit("/", 1)[-1]
            known[folder] = name in SKIP_DIRS - VERSIONED_DIRS or folder not in versioned and (
                name in SKIP_DIRS or (root / folder / "pyvenv.cfg").is_file())
        return known[folder]
    return lambda path: any(skipped(folder) for folder in _folders(path))

def symbol_re(name):
    return next((rx for exts, rx in SYMBOL_RES.items() if name.endswith(exts)), None)

def sibling(name):
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    return __import__(name)


# ---------- locked state files ----------

def locked_json(path, fn):
    """Runs fn(data) with the JSON file locked; if it returns a dict, saves it. Returns the previous data."""
    STATE.mkdir(parents=True, exist_ok=True)
    with open(path, "a+", encoding="utf-8") as fh, compat.locked(fh):
        fh.seek(0)
        raw = fh.read()
        try:
            data = json.loads(raw) if raw.strip() else {}
        except ValueError:  # a crash mid-write: keep the broken copy for inspection and start again
            Path(f"{path}.corrupt").write_text(raw, encoding="utf-8")
            print(f"[agentic] {Path(path).name} was corrupt: set aside as {Path(path).name}.corrupt", file=sys.stderr)
            data = {}
        new = fn(data)
        if new is not None:
            fh.seek(0)
            fh.truncate()
            fh.write(json.dumps(new, indent=2))
        return data

def with_claims(fn):
    return locked_json(CLAIMS, fn)


# ---------- ledger ----------

def now_hm():
    return time.strftime("%H:%M")

def plan_title():
    """The first line of architecture.md: an amended plan keeps it, a new plan has its own."""
    try:
        return ARCH.read_text(encoding="utf-8").split("\n", 1)[0].strip()
    except OSError:
        return None

NOT_STARTED = 0  # no process has this pid

def ledger_read(any_plan=False):
    """The entries of the plan of now: none when the ledger is another plan's (design 0116); any_plan: whatever it
    holds. One with no `_plan`, an earlier version's, is taken as this plan's."""
    if not LEDGER_JSON.exists():
        return {}  # reading must not create it: an empty ledger used to stop the next install
    data = locked_json(LEDGER_JSON, lambda d: None)
    return data if any_plan else {k: v for k, v in _of_this_plan(data).items() if not _earlier(v)}

def _earlier(entry):
    return isinstance(entry, dict) and bool(entry.get("earlier"))

def _of_this_plan(data):
    """What a write starts from: the ledger, or, when it is empty or another plan's, a new one, which remembers how many
    lines of usage came before. The other plan's is set aside in `_previous`, and is taken up again when its title
    comes back; its agents that still run stay in sight, marked `earlier`, so that they can be stopped."""
    title = plan_title()
    if title and (not data or data.get("_plan", title) != title):
        running = {k: dict(v, earlier=True) for k, v in data.items()
                   if not k.startswith("_") and v.get("state") == "running"}
        aside = {k: v for k, v in data.items() if k != "_previous" and k not in running and not _earlier(v)}
        before = data.get("_previous") or {}
        mine = before if before.get("_plan") == title else {"_usage": len(usage_records())}
        data = {**mine, **running, **({"_previous": aside} if aside else {})}
    return {**data, "_plan": title} if title else data

def ledger_update(jid, **fields):
    """Writes an entry of this plan: one an earlier plan left under the same id is replaced whole."""
    _ledger_write(jid, fields, lambda entry: {} if _earlier(entry) else entry)

def ledger_running(jid, stage, pid):
    """Notes a fallback agent that has just started. The mark of its process is read aside where that is slow: the
    agent waits for its prompt. Returns the thread that reads it, or None."""
    fields = {"state": "running", "stage": stage, "mode": "fallback", "pid": pid, "started": now_hm(), "note": "",
              **({"mark": compat.process_mark(pid)} if compat.MARK_IS_QUICK else {})}
    _ledger_write(jid, fields, lambda entry: {} if _earlier(entry) else {k: v for k, v in entry.items() if k != "mark"})
    if compat.MARK_IS_QUICK:
        return None

    def ask():
        mark = compat.process_mark(pid)
        _ledger_write(jid, {"mark": mark}, lambda entry: entry if entry.get("pid") == pid else None)
    thread = threading.Thread(target=ask, daemon=True)
    thread.start()
    return thread

def ledger_note(jid, note):
    """Notes something on an entry the ledger holds, whichever plan's; with none, writes nothing."""
    _ledger_write(jid, {"note": note}, lambda entry: entry or None)

def ledger_end(jid, ended, **fields):
    """How the agent of the process `ended` did: None for a workflow's, which has none; NOT_STARTED when it could not
    start. An earlier plan's entry stays marked as its own, and one that another process holds is left alone: two plans
    use the same ids. A start that failed takes any entry but a running one of an earlier plan."""
    def base(entry):
        if ended == NOT_STARTED and _earlier(entry):
            return None if entry.get("state") == "running" else {}
        return entry if not entry or ended in (entry.get("pid"), NOT_STARTED) else None
    _ledger_write(jid, fields, base)

def ledger_stopped(jid, pid):
    """Whether `stop` ended that agent, whichever plan is in force now."""
    entry = ledger_read(any_plan=True).get(jid, {})
    return entry.get("state") == "stopped" and entry.get("pid") == pid

def _ledger_write(jid, fields, base):
    """Saves base(the entry, or {}) with those fields; base gives None to write nothing."""
    def upd(d):
        d = _of_this_plan(d)
        entry = base(d.get(jid, {}))
        return None if entry is None else dict(d, **{jid: dict(entry, **fields, updated=now_hm())})
    locked_json(LEDGER_JSON, upd)
    ledger_render()

def ledger_stage(label, result):
    def upd(d):
        d = _of_this_plan(d)
        stages = dict(d.get("_stages", {}), **{str(label): f"{result} ({now_hm()})"})
        return dict(d, _stages=stages)
    locked_json(LEDGER_JSON, upd)
    ledger_render()

def status_to_state(status):
    head = status.split()[0] if status else ""
    return {"DONE": "done", "DONE_WITH_CONCERNS": "done", "NEEDS_CONTEXT": "blocker", "BLOCKED": "blocker",
            "BLOCKER": "blocker", "PASS": "pass", "FAIL": "fail", "TIMEOUT": "timeout",
            "STOPPED": "stopped"}.get(head, "error")

def stage_of(jid):
    if jid in ("QA", "AT", "REVIEW", "STANDARDS", "DOCS"):
        return {"QA": "qa", "AT": "acceptance", "REVIEW": "review", "STANDARDS": "review", "DOCS": "docs"}[jid]
    try:
        return str(wps(load_manifest()).get(jid, {}).get("wave", "?"))
    except ManifestError:
        return "?"

def usage_lines():
    """(the records of usage.jsonl, how many damaged lines were left out). Read under the lock: on Windows a lock is
    mandatory, so reading while an agent appends would raise PermissionError."""
    if not USAGE.exists():
        return [], 0
    with open(USAGE, encoding="utf-8", errors="replace") as fh, compat.locked(fh):
        text = fh.read()
    records = [_usage_record(line) for line in text.splitlines() if line.strip()]
    good = [r for r in records if r is not None]
    return good, len(records) - len(good)

def _usage_record(line):
    """The record of a line, or None for a damaged one: no object, a key missing, or a text where a number goes."""
    try:
        record = json.loads(line)
    except ValueError:
        return None
    whole = isinstance(record, dict) and all(k in record for k in USAGE_KEYS) and all(
        isinstance(record.get(k), (int, float, type(None))) for k in USAGE_NUMBERS)
    return record if whole else None

def usage_records():
    """The records of usage.jsonl that can be read."""
    return usage_lines()[0]

def append_usage(records, unless=None):
    """Appends records under one lock, on a line of their own even after a damaged end, and returns how many. None when
    `unless`, given the file's text under that same lock, says so."""
    USAGE.parent.mkdir(parents=True, exist_ok=True)
    with open(USAGE, "a+", encoding="utf-8", errors="replace") as fh, compat.locked(fh):
        fh.seek(0)
        text = fh.read()
        if unless and unless(text):
            return 0
        fh.write("\n" * bool(text and not text.endswith("\n")) + "".join(json.dumps(r) + "\n" for r in records))
    return len(records)

def usage_summary(records):
    costs = [r["cost_usd"] for r in records if r.get("cost_usd") is not None]
    total = {k: sum(r.get(k) or 0 for r in records) for k in ("input", "cache_read", "cache_write", "output", "turns")}
    return {"total": {**total, "cost_usd": sum(costs) if costs else None}, "by_agent": records}

def usage_line(r):
    cost = "?" if r.get("cost_usd") is None else f"{r['cost_usd']:.2f}"
    write = r.get("cache_write") or 0  # absent in a record written before design 0062
    return f"in {r['input']} · cache {r['cache_read']} · write {write} · out {r['output']} · ${cost}"

def ledger_render():
    d = ledger_read()
    stages = d.get("_stages", {})
    agents = {k: v for k, v in d.items() if not k.startswith("_")}
    order = lambda kv: (kv[1].get("stage") in ("qa", "docs"), str(kv[1].get("stage")), kv[0])
    lines = ["# Flow ledger", "", f"Updated: {now_hm()}", ""]
    try:  # the agents waiting for the user's permission or answer, first: that is why a run looks stuck
        waiting = sibling("waiting")
        waits = [waiting.describe(w, time.time()) for w in waiting.current(STATE)]
    except Exception:  # noqa: BLE001 - a missing or broken waiting.py only hides this section
        waits = []
    if waits:
        lines += ["## Waiting for you", ""] + [f"- {w}" for w in waits] + [""]
    try:  # the agents that have made no tool call for a while: a long command, or a hung agent (design 0043)
        idle = sibling("idle")
        found = idle.quiet_agents(STATE, time.time())
        quiet, marks = [idle.describe(q) for q in found], {q["id"]: idle.mark(q) for q in reversed(found)}
    except Exception:  # noqa: BLE001 - a missing or broken idle.py only hides this section
        quiet, marks = [], {}
    if quiet:
        lines += ["## Quiet agents", ""] + [f"- {q}" for q in quiet] + [""]
    lines += ["## Stages", ""]
    pipeline = {"baseline": -1, "acceptance": 0, "acceptance (red)": 1, "acceptance (green)": 3, "verification": 3.5,
                "review": 4, "qa": 5, "docs": 6, "docs-check": 6.5}
    order_st = lambda k: (2, k.zfill(4)) if k.isdigit() else (pipeline.get(k, 7), k)  # pipeline order
    lines += ([f"- {'wave ' + k if k.isdigit() else k}: {stages[k]}" for k in sorted(stages, key=order_st)]
              or ["- (none)"])
    lines += ["", "## Agents", ""]
    for jid, e in sorted(agents.items(), key=order):
        parts = [f"- [{e.get('state', '?')}]".ljust(11) + f" {jid} ({WORKER_MODEL})",
                 f"stage {e.get('stage', '?')}", f"mode {e.get('mode', '?')}", f"started {e.get('started', '?')}"]
        if e.get("pid"):
            parts.append(f"pid {e['pid']}")
        if e.get("note"):
            parts.append(e["note"])
        if e.get("state") == "running" and jid in marks:
            parts.append(marks[jid])
        lines.append(" — ".join(parts))
    if not agents:
        lines.append("- (none)")
    (records, damaged), before = usage_lines(), d.get("_usage", 0)
    records = records[before if before <= len(records) else 0:]  # fewer: the file was started again
    if records or damaged:
        lines += ["", "## Usage", ""] + [f"- {r['label']}: {usage_line(r)}" for r in records]
    if records:
        lines.append("Total: " + usage_line(usage_summary(records)["total"]))
    if damaged:
        lines.append(f"{damaged} damaged line(s) of usage.jsonl left out")
    STATE.mkdir(parents=True, exist_ok=True)
    LEDGER_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")

def stop(ids):
    """Ends the agents that run. A process is killed only when it still is the one the ledger marked (design 0127), or
    when a fallback run told apart has it. With no ID, those runs end too, after the command they are on (0128)."""
    fallback = sibling("fallback_run")
    runs = {} if [i for i in ids if i != "--close"] else fallback.ask_runs()
    d = ledger_read(any_plan=True)  # an agent of an earlier plan may still run
    close, ids = "--close" in ids, [i for i in ids if i != "--close"]
    chosen = [k for k, v in d.items() if not k.startswith("_") and v.get("state") == "running"
              and (not ids or k in ids)]
    if not chosen and not runs:
        print("No agents are running" + (f" with those IDs: {', '.join(ids)}." if ids else "."))
        return
    theirs = fallback.agents_of(runs)
    unknown = [jid for jid in chosen if not stop_one(jid, d[jid], close, d[jid].get("pid") in theirs)]
    for line in fallback.end_agents(runs, {d[jid].get("pid") for jid in chosen if jid not in unknown}):
        print(line)
    if unknown:
        sys.exit(1)

def stop_one(jid, entry, close, known=False):
    """Whether the entry was closed: one that is alive and cannot be told apart is not, unless `close` says so.
    `known`: a run told apart has the process."""
    pid = entry.get("pid")
    if not pid:
        ledger_end(jid, pid, state="stopped", note="stopped on request")
        print(f"{jid}: marked as stopped. It is a workflow agent: stop it from /workflows (key x).")
        return True
    mark, now = (True, True) if known else (marked(jid, entry), compat.process_mark(pid))
    told = mark and now or not compat.alive(pid)
    if not told and not close:
        print(f"{jid}: cannot tell whether pid {pid} is still that agent, so it was not stopped. End that process if "
              f"it is, then run `agentic.py stop {jid} --close` to close its entry.")
        return False
    ledger_end(jid, pid, state="stopped", note="stopped on request")
    if told and mark and mark == now:
        compat.kill_tree(pid)
        print(f"{jid}: stopped (pid {pid}).")
    else:
        print(f"{jid}: pid {pid} is no longer that agent: not killed." if told else
              f"{jid}: entry closed. Pid {pid} could not be told: not killed.")
    return True

def marked(jid, entry):
    """The mark of the entry's process. An agent that has just started may not have it yet: it is waited for."""
    deadline = time.monotonic() + compat.MARK_TIMEOUT_S
    while "mark" not in entry and entry.get("mode") == "fallback" and time.monotonic() < deadline:
        time.sleep(MARK_POLL_S)
        entry = ledger_read(any_plan=True).get(jid, entry)
    return entry.get("mark")


# ---------- the flow's hook in a settings file ----------

def is_old_hook_command(command):
    """The hook command before 2.5.0: `agentic.py ... hook`."""
    return "agentic.py" in command and command.rstrip().endswith("hook")

def flow_hooks(pre_tool_use):
    """The flow's own entries in a PreToolUse list: (entry, hook) pairs whose command runs the launcher `hook.py`, or
    `agentic.py ... hook` as before 2.5.0."""
    return [(e, h) for e in pre_tool_use for h in e.get("hooks", [])
            if ".claude/bin/hook.py" in h.get("command", "") or is_old_hook_command(h.get("command", ""))]

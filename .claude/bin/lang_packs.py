"""What the flow knows of each language, one entry for each pack of .claude/rules-library/ (designs 0127 and 0128):
`extensions`, its code files; `dependencies`, the commands that change the project's dependencies; `skips`, what
disables a test; `configs`, the names of the files that configure its quality tools. Every pack's commands and
configurations are refused to an agent, whatever the plan's stack; its skips are looked for only in its own files, since
`skip` is a word of many languages. A pack without the four cannot be released (test_cycle_zzzl).

It imports nothing of the flow: the hook loads it.
"""
import re

START = r"(?<![\w.-])"  # the program, alone or at the end of its path
# Options, each with the word after it, which may be its value. A line of them reads one way only: with two, a long one
# would take the pattern minutes.
VERBS_THAT_RUN = "run|run-script|exec|dlx|x|test|t|start|build|bench|check|verify"
OPTIONS = rf"(?:\s+[-+]\S+(?:\s+(?!(?:{VERBS_THAT_RUN})\s)[^-+\s;&|]\S*)?)*"
# A program that installs when it is given no verb: it starts the command, or a runner does.
END = r"(?![\w-])"
FIRST = r"(?:^|[;&|\n(])\s*(?:\w+=\S*[ \t]+)*(?:(?:corepack|npx|pnpx|bunx)\s+(?:-\S+\s+)*)?(?:[\w./-]*/)?"
NOTHING_ELSE = r"(?![ \t]+(?:--version|-v|--help|-h)\b)(?:[ \t]+-\S+)*[ \t]*(?:$|[;&|\n)])"  # but options


def _verbs(programs, *verbs):
    """The pattern of a program followed by one of the verbs, its options between them allowed."""
    return rf"{START}(?:{programs}){OPTIONS}\s+(?:{'|'.join(verbs)}){END}"


JVM = (rf"{START}mvnw?(?:\.cmd)?\b[^;&|\n]*\bdependency:(?:get|resolve)\b",
       rf"{START}gradlew?(?:\.bat)?\b[^;&|\n]*\s--(?:refresh-dependencies|write-locks)\b")
# What may come before a mark inside the parentheses, the brackets or the line that hold it: a text goes whole, so that
# what it says is no mark.
TEXT, LINE_TEXT = r'"(?:[^"\\]|\\.)*"', r"""'[^'\n]*'|"[^"\n]*\""""
IN_PARENTHESES = rf'(?:[^()"]|{TEXT}|\([^()]*\))*?'
IN_BRACKETS = rf'(?:[^\[\]"]|{TEXT})*?'
JVM_SKIPS = (r"@(?:Disabled|Ignore)\b", rf"(?:@Test|[)\"]\.config)\s*\({IN_PARENTHESES}\benabled\s*=\s*false\b",
             r"\bassumeTrue\(\s*false\b")
JS_TEST = (r"(?<![\w.])(?:it|test|describe|context|suite|specify)"
           r"(?:\.(?:concurrent|sequential|serial|parallel|describe|each|extend|step))*")
# A comment or a text, which holds no code; what opens a condition, a loop; and a condition that is always true.
NO_CODE_RE = re.compile(r"""/\*.*?\*/|<\#.*?\#>|//[^\n]*|\#[^\n]*|"(?:[^"\\]|\\.)*"|'(?:[^'\\\n]|\\.)*'""", re.S)
CONDITION_RE = re.compile(r"^\s*(?:if|elseif|else|elsif|guard|unless|switch|when)\b", re.I | re.M)
LOOP_RE = re.compile(r"^\s*(?:for|foreach|while|do|try|catch|finally|using|lock|repeat)\b", re.I | re.M)
LOOK_BACK = 5000  # characters: a condition farther than that rules nothing a reader can follow
EXAMPLE_RE = re.compile(r"^\s*(?:it|specify|example|scenario|before|after|let!?|describe|context)\b")
ALWAYS_RE = re.compile(r"^\s*(?:if|elseif)\s*\(?\s*(?:\$?true|1)\s*\)?\s*$", re.I | re.M)
PACKS = {
    "typescript": {"extensions": (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".mts", ".cts"), "skips": (
        rf"{JS_TEST}\.(?:skip|only|todo|failing|fails)(?:\.each)?\s*[(`]",
        rf"{JS_TEST}\.(?:fixme|fail)\(\s*[)'\"`]",  # Playwright's take a condition too
        r"(?<![\w.])(?:xcontext|xspecify|xsuite)\s*\("), "configs": (
        r"jest\.config\.json", r"\.mocharc\.(?:[cm]?js|jsonc?|ya?ml)", r"\.nycrc(?:\.json)?", r"\.c8rc\.json",
        r"karma\.conf\.[cm]?[jt]s", r"cypress\.config\.[cm]?[jt]s", r"\.oxlintrc\.json", r"tslint\.json"),
        "dependencies": (
        _verbs("npm|pnpm|yarn|bun", "install", "i", "add", "remove", "uninstall", "rm", "ci", "update", "upgrade", "up",
               "link", "dedupe"),
        _verbs("npm", "install-(?:ci-)?test", "clean-install(?:-test)?", "it", "cit", "ic", "in", "un", "r", "unlink",
               r"audit\s+fix"),
        rf"{FIRST}yarn{NOTHING_ELSE}")},
    "python": {"extensions": (".py", ".pyi"), "skips": (r"^\s*collect_ignore(?:_glob)?\s*\+?=",),
        "configs": (r"pyrightconfig\.json",),
        "dependencies": (
        _verbs(r"pip[\d.]*|uv\s+pip", "install", "uninstall"),
        _verbs("uv", "add", "remove", "sync", "lock"),
        _verbs("poetry", "add", "install", "update", "remove", "lock"),
        _verbs("pipx|conda", "install"),
        _verbs("pdm", "add"))},
    "go": {"extensions": (".go",), "skips": (r"\b[tbf]\.Skip(?:Now|f)?\(",),
        "configs": (r"\.golangci\.(?:toml|json)", r"staticcheck\.conf", r"revive\.toml"),
        "dependencies": (
        _verbs("go", "get", "install"),
        _verbs("go", r"mod\s+(?:tidy|download|vendor|edit)"))},
    "rust": {"extensions": (".rs",), "skips": (r"#\[\s*ignore\b",),
        "configs": (r"\.clippy\.toml", r"deny\.toml", r"nextest\.toml"),
        "dependencies": (_verbs("cargo", "add", "remove", "install", "update"),)},
    "ruby": {"extensions": (".rb", ".rake"), "skips": (
        r"(?:(?<![\w.:])|(?<=\bRSpec\.))(?:x(?:it|describe|context|specify|example)|f(?:it|describe|context|specify))\b"
        r"(?=\s*[('\"]|\s+(?:do\b|[A-Z:]))",
        rf"^[ \t]*(?P<call>skip|pending)(?:[ \t]*\(?[ \t]*(?:{LINE_TEXT})[ \t]*\)?|\(\))?[ \t\r]*(?=$|do\b|[{{#;])",
        r"^[ \t]*(?:RSpec\.)?(?:it|describe|context|specify|example|feature|scenario)\b"
        rf"(?:{LINE_TEXT}|(?!\bdo\b)[^\n{{'\"])*?"
        r"(?:\b(?:skip|pending):\s*(?:true\b|['\"])|,\s*:(?:skip|pending)\b)"),
        "configs": (
        r"\.rubocop(?:_todo)?\.yml", r"\.rspec", r"\.simplecov", r"\.reek\.yml", r"\.standard\.yml"),
        "dependencies": (
        _verbs("bundle", "install", "add", "update", "remove"),
        rf"{FIRST}bundle{NOTHING_ELSE}",
        _verbs("gem", "install"))},
    "php": {"extensions": (".php",), "skips": (
        r"(?P<call>\bmarkTest(?:Skipped|Incomplete)\()", r"\}\s*\)\s*->(?:skip|todo)\(\s*[)'\"]"),
        "configs": (
        r"(?:phpunit|psalm|\.?phpcs)(?:\.dist)?\.xml(?:\.dist)?", r"phpstan(?:\.dist)?\.neon(?:\.dist)?",
        r"phpstan-baseline\.neon", r"\.php-cs-fixer(?:\.dist)?\.php", r"ecs\.php"),
        "dependencies": (_verbs(r"composer(?:\.phar)?", "require", "install", "update", "remove"),)},
    "csharp": {"extensions": (".cs",), "skips": (
        rf"\[(?:{IN_BRACKETS},)?\s*[\w.]+\s*\({IN_PARENTHESES}\bSkip\s*=(?!=)",
        rf"\[(?:{IN_BRACKETS},)?\s*(?:Ignore|Explicit)\s*[\](,]",
        r"(?P<call>\bAssert\.(?:Ignore|Inconclusive|Skip)\()"),
        "configs": (
        r"stylecop\.json", r"\.globalconfig", r"xunit\.runner\.json", r".+\.ruleset", r".+\.runsettings"),
        "dependencies": (
        _verbs("dotnet", r"(?:add|remove)(?:\s+(?!package\b)[^\s;&|]+)?\s+package", r"package\s+(?:add|remove|update)",
               "restore", r"tool\s+install"),
        _verbs("nuget", "install"))},
    "java": {"extensions": (".java",), "skips": JVM_SKIPS,
        "configs": (
        r"(?:checkstyle|pmd|spotbugs)(?:-[\w.-]+)?\.xml", r"testng\.xml", r"junit-platform\.properties"),
        "dependencies": JVM},
    "kotlin": {"extensions": (".kt",), "skips": JVM_SKIPS,
        "configs": (r"detekt(?:-[\w.-]+)?\.ya?ml", r"junit-platform\.properties"),
        "dependencies": JVM},
    "swift": {"extensions": (".swift",), "skips": (
        r"(?P<call>\bXCTSkip\()", rf"@(?:Test|Suite)\({IN_PARENTHESES}\.disabled\((?!\s*if\b)"),
        "configs": (r"\.swiftlint\.yml", r"\.swiftformat", r"\.swift-format", r".+\.xctestplan"),
        "dependencies": (
        _verbs("swift", r"package\s+(?:update|resolve|add-dependency)"),
        _verbs("pod", "install", "update"))},
    "powershell": {"extensions": (".ps1", ".psm1", ".psd1"), "skips": (
        rf"(?i:^[ \t]*(?:It|Describe|Context)\b(?:{LINE_TEXT}|@\{{[^{{}}\n]*\}}|[^\n{{'\"])*?"
        r"\s-Skip(?=\s|$|:\s*\$true\b))",
        r"(?P<call>(?i:\bSet-ItResult\b[^\n]*\s-(?:Skipped|Inconclusive|Pending)\b))"),
        "configs": (r"PSScriptAnalyzerSettings\.psd1", r"PesterConfiguration\.psd1"),
        "dependencies": (
        rf"(?i:{START}(?:Install-Module|Update-Module|Install-Package|Install-PSResource)){END}",)},
}


def dependency_pack(command):
    """The pack whose dependency command this is, or None."""
    for pack, declared in PACKS.items():
        if any(re.search(pattern, command) for pattern in declared["dependencies"]):
            return pack
    return None


def skips(path, text):
    """[(start, end)] of what disables a test in the text, as the language of the file writes it; [] for a file of no
    pack. A `call` under a condition disables nothing by itself: PHPUnit, XCTest and Pester skip on a platform so."""
    guarded = _in_ruby_condition if path.endswith((".rb", ".rake")) else _in_condition
    marks = [m for pack in PACKS.values() if path.endswith(pack["extensions"])
             for pattern in pack["skips"] for m in re.finditer(pattern, text, re.M)]
    if not any(m.groupdict().get("call") for m in marks):
        return [m.span() for m in marks]
    code = NO_CODE_RE.sub(lambda m: re.sub(r"[^\n]", " ", m[0]), text)
    return [m.span() for m in marks if not (m.groupdict().get("call") and guarded(code, m.start("call")))]


def _in_condition(code, at):
    """Whether a condition rules what is at `at`: that of its own statement, or of a block it is in, up to the
    function's."""
    closed = parentheses = 0  # the blocks and the parentheses that end before `at`, which hold nothing of it
    end, judged, block = at, True, False  # what is before `end` may rule it; `block`: because it opens one around it
    for i in range(at - 1, max(at - LOOK_BACK, -1) - 1, -1):
        ch = code[i] if i >= 0 else ";"
        if closed:
            closed += (ch == "}") - (ch == "{")
            continue
        parentheses = max(0, parentheses + (ch == ")") - (ch == "("))
        if ch not in "{};" or ch == ";" and parentheses:
            continue
        head = code[i + 1:end]
        if judged and CONDITION_RE.search(head):
            return not ALWAYS_RE.search(head)
        if judged and block and not LOOP_RE.search(head):
            return False  # the function, the test or the class
        closed, judged = int(ch == "}"), ch == "{"
        end, block = (i, True) if judged else (end, block)
    return False


def _in_ruby_condition(code, at):
    """The same by indentation, up to the line of the example."""
    lines = code[:at].split("\n")
    indent = len(lines[-1])
    for line in reversed(lines[:-1]):
        if line.strip() and len(line) - len(line.lstrip()) < indent:
            if CONDITION_RE.search(line):
                return True
            if not re.search(r"\bdo\b[^\n]*$|^\s*(?:begin|while|until|for)\b", line) or EXAMPLE_RE.search(line):
                return False
            indent = len(line) - len(line.lstrip())
    return False


def is_config(name):
    """Whether a file of that name configures a quality tool of some pack."""
    return any(re.fullmatch(pattern, name, re.I) for pack in PACKS.values() for pattern in pack["configs"])

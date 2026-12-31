"""What the flow knows of each language, one entry for each pack of .claude/rules-library/ (design 0127). For now, the
commands that change the project's dependencies: every pack's are refused to an agent, whatever the plan's stack.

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
PACKS = {
    "typescript": {"dependencies": (
        _verbs("npm|pnpm|yarn|bun", "install", "i", "add", "remove", "uninstall", "rm", "ci", "update", "upgrade", "up",
               "link", "dedupe"),
        _verbs("npm", "install-(?:ci-)?test", "clean-install(?:-test)?", "it", "cit", "ic", "in", "un", "r", "unlink",
               r"audit\s+fix"),
        rf"{FIRST}yarn{NOTHING_ELSE}")},
    "python": {"dependencies": (
        _verbs(r"pip[\d.]*|uv\s+pip", "install", "uninstall"),
        _verbs("uv", "add", "remove", "sync", "lock"),
        _verbs("poetry", "add", "install", "update", "remove", "lock"),
        _verbs("pipx|conda", "install"),
        _verbs("pdm", "add"))},
    "go": {"dependencies": (
        _verbs("go", "get", "install"),
        _verbs("go", r"mod\s+(?:tidy|download|vendor|edit)"))},
    "rust": {"dependencies": (_verbs("cargo", "add", "remove", "install", "update"),)},
    "ruby": {"dependencies": (
        _verbs("bundle", "install", "add", "update", "remove"),
        rf"{FIRST}bundle{NOTHING_ELSE}",
        _verbs("gem", "install"))},
    "php": {"dependencies": (_verbs(r"composer(?:\.phar)?", "require", "install", "update", "remove"),)},
    "csharp": {"dependencies": (
        _verbs("dotnet", r"(?:add|remove)(?:\s+(?!package\b)[^\s;&|]+)?\s+package", r"package\s+(?:add|remove|update)",
               "restore", r"tool\s+install"),
        _verbs("nuget", "install"))},
    "java": {"dependencies": JVM},
    "kotlin": {"dependencies": JVM},
    "swift": {"dependencies": (
        _verbs("swift", r"package\s+(?:update|resolve|add-dependency)"),
        _verbs("pod", "install", "update"))},
    "powershell": {"dependencies": (
        rf"(?i:{START}(?:Install-Module|Update-Module|Install-Package|Install-PSResource)){END}",)},
}


def dependency_pack(command):
    """The pack whose dependency command this is, or None."""
    for pack, declared in PACKS.items():
        if any(re.search(pattern, command) for pattern in declared["dependencies"]):
            return pack
    return None

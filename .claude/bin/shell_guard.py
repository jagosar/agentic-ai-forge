"""What the hook asks of an agent's shell command beside its zone (design 0127): that it names no path of the flow or
of git unless it only reads or runs the flow, that what it changes can be read from its text, and that a gatekeeper
runs nothing but one agentic.py command. Pure text handling, but for the links on the disk that a path goes through.
"""
import fnmatch
import os
import re

from core import ROOT
from shell_lex import HIDDEN, JOINED_LINES_RE, LITERAL, plain
from shell_writes import CHANGERS, _absolute, _plain, command_targets, parts

FLOW, GIT = ".claude", ".git"
PROTECTED = (GIT, FLOW)
PROTECTED_REFUSAL = ("command blocked, nothing but the flow touches .claude/ and .git/: read .claude/ with cat or "
                     "grep, and run agentic.py")
BLIND_REFUSAL = "command blocked, the guard cannot read what `{program}` would change ({target}): name the files"
GATE_REFUSAL = "gatekeeper: only an agentic.py command, in one call"
ITS_INPUT = "what its input says"
# They write nothing, whatever their options. `find` is judged by its actions, `git` by its subcommand.
READERS = {"cat", "head", "tail", "grep", "ls", "wc", "stat", "du", "diff", "more", "cut", "jq", "test", "[", "[[",
           "cd", "for", "done", "echo", "printf", "basename", "dirname", "realpath"}
FIND_ACTIONS = {"-delete", "-exec", "-execdir", "-ok", "-okdir", "-fprint", "-fprint0", "-fprintf", "-fls"}
GIT_READERS = {"status", "diff", "log", "show", "blame"}
TEST_PLACES = ("-s", "-t", "-p", "--start-directory", "--top-level-directory", "--pattern", "--rootdir")
TEST_MODULES = {"unittest", "pytest"}
PYTHON_RE = re.compile(r"python[\d.]*")
# A word with one of these is another one once the shell reads it.
EXPANDED = set("$`*?~[{")
VARIABLE_RE = re.compile(rf"\$\{{[^}}]*\}}|{re.escape(HIDDEN)}|\$\w+|\{{[^}}]*\}}")
IN_BRACES_RE = re.compile(r"[{,](\.(?:claude|git))(?=[/,}])", re.I)
UNREADABLE_RE = re.compile(r"(?<![\w.-])\.(?:claude|git)(?![\w-])", re.I)  # in a part whose quotes do not close
VALUE_RE = re.compile(r"[-\w.]+=(.*)", re.S)
# What a search, a linter or a copy leaves out: any option of that name after `=`, and after a space those that take it.
LEFT_OUT_RE = re.compile(r"--[\w-]*(?:exclude|ignore)[\w-]*=.*", re.I | re.S)
LEFT_OUT = {"--exclude", "--exclude-dir", "--extend-exclude", "--ignore", "--ignore-dir", "--ignore-file",
            "--ignore-glob", "--ignore-path", "--ignore-pattern", "--ignore-patterns", "--testPathIgnorePatterns",
            "--coveragePathIgnorePatterns", "--modulePathIgnorePatterns", "--watchPathIgnorePatterns"}
SEARCHERS = {"grep", "egrep", "fgrep", "rg"}
SEARCH_VALUES = {"-A", "-B", "-C", "-m", "-g", "-t", "--glob", "--type", "--include"}
PATTERN_OPTIONS = ("-e", "--regexp", "-f", "--file")
FIND_PATTERNS = ("-path", "-ipath", "-wholename", "-name", "-iname")
RG_LEFT_OUT_RE = re.compile(r"-(?:g|-i?glob=)!")
RG_GLOBS = ("-g", "--glob", "--iglob")
READ_WITHOUT_OPTIONS = {"sort", "curl", "find", "tar"}
ASSIGNED_RE = re.compile(r"(?<![\w$-])([A-Za-z_]\w*)=(\S*)")
QUOTED_RE = re.compile(r"'[^']*'|\"[^\"]*\"")
# `agentic.py release` in a command that cannot be read by its parts: a quoted script path still counts, any other
# quoted text (a grep pattern) does not.
RELEASE_RE = re.compile(r"(?:^|[\s;&|(])(?:(?:python3?|sh)\s+)?[\w./\\-]*agentic(?:\.py)?\s+release(?![\w-])")
SCRIPT_PATH_RE = re.compile(r"[\w./\\-]*agentic(?:\.py)?")
# The commands of agentic.py that decide something for a person, start agents or write the flow (designs 0040 and 0129).
PERSON_COMMANDS = {"release", "seal", "sandbox", "stop", "install", "update", "sync-permissions", "run-pipeline",
                   "run-wave", "run-review", "run-qa", "run-acceptance", "run-docs", "pipeline-plan", "save-result",
                   # what a stage is judged against
                   "snapshot", "open-stage", "close-stage", "mark", "baseline", "flow-history", "doctor --fix"}
GATEKEEPER_RUNS = {"pipeline-plan", "open-stage", "close-stage", "baseline"}  # the engines ask it for them
OTHERS_HAVE = {"install", "update", "release", "mark", "baseline", "snapshot"}  # common words of a project's scripts
FED = "$(xargs)"  # the command is what xargs gives: it cannot be read
FLOW_SCRIPT_RE = re.compile(r"(?:^|[/\\])agentic(?:\.py)?$")  # whatever its folder is: a space, a drive, a `$(...)`
RUNS_A_SCRIPT_RE = re.compile(r"python[\d.]*|py|sh|bash")
SCRATCH_RE = re.compile(r"(?:/tmp|\$TMPDIR|\$\{TMPDIR\}|(?:\./)?\.agentic-tmp)/")
CHANGES_RE = re.compile(rf">|(?<![\w-])(?:{'|'.join(map(re.escape, CHANGERS))})(?![\w-])", re.I)
# A command that the harness moved to the background leaves its output in a file, which the gatekeeper reads.
OUTPUT_READ_RE = re.compile(r"""(?:cat|tail(?: -n \d+)?) +(["']?)(?:[A-Za-z]:)?[/\\][\w./\\: @+-]*\.output\1""", re.A)
GATE_COMMAND_RE = re.compile(
    r"""(?:cd[ \t]+(?:"[^"$`\n]+"|'[^'\n]+'|[^\s;&|<>()$`"'*?]+)[ \t]*&&[ \t]*)?"""
    r"python3[ \t]+\.claude/bin/agentic\.py(?:[ \t]+[A-Za-z0-9_,\-./:=@+]+)*")


def protected_refusal(command, cwd):
    """The refusal, or None, for a command that names a path under .claude/ or .git/ and is neither a read of .claude/
    nor the flow. A backslash is read both as an escape and as a separator of Windows."""
    cwd = str(cwd or ROOT)
    for slashes in (True, False) if "\\" in command else (True,):
        loops = set()  # the variables that go over paths of the flow
        for part in parts(command, slashes):
            if _touches(part, cwd, loops):
                return PROTECTED_REFUSAL
            if part.program == "for" and any(_protected(w, part.base, cwd) for w in part.args[2:]):
                loops.add(part.args[0])
    return None


def person_command(command, agent_type):
    """The first command of agentic.py in `command`, the steps of a `seq` included, that an agent of this type may not
    run, or None. Those of GATEKEEPER_RUNS are for every type but `gatekeeper`; the rest, for all.
    Neither may one run a command whose name the shell would put there (`agentic.py $X`)."""
    refused = PERSON_COMMANDS - (GATEKEEPER_RUNS if agent_type == "gatekeeper" else set())
    for slashes in (True, False) if "\\" in command else (True,):
        for part in parts(command, slashes):
            found = next((name for name in _flow_commands(part) if name in refused or EXPANDED & set(name)), None)
            if found:
                return found
    return "release" if _runs_release(command) else None


def _flow_commands(part):
    """The commands of agentic.py that the part runs: one, or those of a `seq`."""
    words = [part.program or "", *map(plain, part.args)]
    script, runs = next((i for i, w in enumerate(words) if FLOW_SCRIPT_RE.search(w)), None), \
        RUNS_A_SCRIPT_RE.fullmatch(words[0])
    if script is None and runs:  # `python3 $F stop`: some script, which counts only with a command of the flow's own
        first = next((i for i, w in enumerate(words) if i and not w.startswith("-")), 0)
        return [name for name in words[first + 1:first + 2] if first and _may_be_the_flow(words[first])
                and name in PERSON_COMMANDS - OTHERS_HAVE]
    if script is None or script and not runs:
        return []
    said = words[script + 1:]
    if part.fed and said[:1] in ([], ["seq"]):
        return [FED]
    if said[:1] == ["doctor"] and "--fix" in said:
        return ["doctor --fix"]
    if said[:1] != ["seq"]:
        return said[:1]
    said = said[3:] if said[1:2] == ["--tag"] else said[1:]
    return said[:1] + [after for plus, after in zip(said, said[1:]) if plus == "+"]


def _may_be_the_flow(word):
    """Whether the shell may read a name like that as agentic.py: `agentic.p?`, `$F`."""
    name = re.split(r"[/\\]", word)[-1]
    return bool(set("$`{") & set(name)) or bool(set("*?[") & set(name)) and fnmatch.fnmatch("agentic.py", name)


def _runs_release(cmd):
    """The command runs `agentic.py release`: a quoted script path is read as a path, other quoted text is blanked."""
    def unquote(m):
        inner = m.group(0)[1:-1]
        return inner if SCRIPT_PATH_RE.fullmatch(inner) else "''"
    return bool(RELEASE_RE.search(QUOTED_RE.sub(unquote, cmd)))


def program_lines(command):
    """Each program of the command with its arguments, out of what wraps it."""
    return [" ".join([part.program, *map(plain, part.args)]) for part in parts(command) if part.program]


def _touches(part, cwd, loops):
    if part.program is None:
        return bool(UNREADABLE_RE.search(" ".join(part.words)))
    looped = re.compile(rf"\$\{{?(?:{'|'.join(map(re.escape, loops))})(?!\w)") if loops else None
    if any(_protected(w, part.base, cwd) or looped and looped.search(w) for w in part.writes):
        return True
    named = {_protected(v, part.base, cwd) for w in _naming_words(part) for v in _values(w)} - {None}
    if looped and any(looped.search(w) for w in part.words):
        named.add(FLOW)
    return GIT in named or FLOW in named and not _reads_the_flow(part, cwd)


def _naming_words(part):
    """The words of the part but those that only leave a path out of a search."""
    before, pattern = "", _pattern(part)
    for word in part.words:
        if word is pattern or part.program in SEARCHERS and before in PATTERN_OPTIONS[:2]:
            before = word
            continue
        searched, before = before, word
        if searched in LEFT_OUT or LEFT_OUT_RE.fullmatch(word) or part.program == "tree" and searched == "-I":
            continue
        if part.program == "find" and searched in FIND_PATTERNS:
            continue
        if part.program == "rg" and (searched in RG_GLOBS and word.startswith("!") or RG_LEFT_OUT_RE.match(word)):
            continue
        yield word


def _pattern(part):
    """What a grep looks for, when its first argument says it."""
    if part.program not in SEARCHERS or any(
            a in PATTERN_OPTIONS or re.match(r"-[a-zA-Z]*[ef]|--(?:regexp|file)=", a) for a in part.args):
        return None
    return next(iter(_plain(part.args, SEARCH_VALUES)), None)


def _values(word):
    """The paths a word may hold: itself, what follows its `=`, what is joined to an option's letter."""
    value = VALUE_RE.fullmatch(word)
    found = [value[1]] if value else []
    if not word.startswith("-"):
        found.append(word)
    elif not word.startswith("--"):
        found.append(word[2:])
    return [f for f in found if f]


def _protected(word, base, cwd):
    """FLOW or GIT when the word names that folder of the repository or a path under it, else None."""
    word = word.replace("\\", "/")
    if base is None and not _absolute(word):
        return _could_be(word)
    path = os.path.join(cwd.translate(LITERAL), base or "", word).replace("\\", "/")
    if not EXPANDED & set(word):
        return _under(plain(path)) or _under(_real(plain(path)))
    # What comes before the first component to expand is a folder, which may be written in another way than the root:
    # through a link, or with the short names of Windows.
    names = path.split("/")
    known = next(i for i, name in enumerate(names) if EXPANDED & set(name))
    folder, rest = plain("/".join(names[:known])) or "/", "/".join(names[known:])
    if _under(folder) or _under(_real(folder)):
        return _under(folder) or _under(_real(folder))
    root, real = _real(str(ROOT)).replace("\\", "/"), _real(folder).replace("\\", "/")
    inside = (real.casefold() + "/").startswith(root.casefold() + "/")
    return _could_be(rest if inside else word)


def _real(path):
    try:
        return os.path.realpath(path)
    except (OSError, ValueError):
        return path


def _under(path):
    """FLOW or GIT when `path`, absolute, is that folder of the root or lies in it."""
    path = os.path.normpath(path).replace("\\", "/")
    for root in {ROOT.as_posix(), _real(str(ROOT)).replace("\\", "/")}:
        if path.casefold().startswith(root.casefold() + "/"):
            first = path[len(root) + 1:].split("/", 1)[0].casefold()
            return first if first in PROTECTED else None
    return None


def _could_be(path):
    """FLOW or GIT when one of the components of the path is that name, or may be once the shell reads it. A wildcard
    at its start matches no name that starts with a dot."""
    in_braces = IN_BRACES_RE.search(path)
    if in_braces:
        return in_braces[1].casefold()
    for component in VARIABLE_RE.sub("*", path).casefold().split("/"):
        if component.startswith("."):
            found = next((name for name in PROTECTED if fnmatch.fnmatchcase(name, component)), None)
            if found:
                return found
    return None


def _reads_the_flow(part, cwd):
    """Whether a part that names a path under .claude/ only reads it, or is the flow or a run of its tests."""
    args = part.args
    if part.program == "find":
        return not FIND_ACTIONS & set(args)
    if part.program == "git":
        return _git_reads(args)
    if PYTHON_RE.fullmatch(part.program) and args[:1] == ["-m"]:
        return args[1:2] != [] and args[1] in TEST_MODULES and not _option_there(part, cwd)
    if PYTHON_RE.fullmatch(part.program) or part.program == "node":
        return bool(args) and not args[0].startswith("-") and _protected(args[0], part.base, cwd) == FLOW
    return part.program in READERS


def _option_there(part, cwd):
    """Whether an option of a test run, such as --basetemp or --junitxml, is what names a path under .claude/."""
    for before, word in zip(part.args[1:], part.args[2:]):
        given = word.startswith("-") or before in ("-o", "-c") or before.startswith("--") and "=" not in before
        if given and before not in TEST_PLACES and any(_protected(v, part.base, cwd) for v in _values(word)) \
                and not word.startswith(tuple(p + "=" for p in TEST_PLACES)):
            return True
    return False


def _git_reads(args):
    while args and args[0] in ("--no-pager", "-P", "-C"):
        args = args[2 if args[0] == "-C" else 1:]
    return bool(args) and args[0] in GIT_READERS and not any(a.startswith("--out") for a in args)


def blind_refusal(command):
    """The refusal, or None, for a command that changes or deletes files when its text does not say which."""
    moved = {name for name, value in ASSIGNED_RE.findall(command) if name == "TMPDIR" or ".." in value}
    for part in parts(command):
        target = _blind_target(part, moved)
        if target:
            return BLIND_REFUSAL.format(program=part.program or "it", target=plain(target.replace(HIDDEN, "$(...)")))
    return None


def _blind_target(part, moved):
    """The target that cannot be read, or None. `moved`: the variables that may take a scratch path out of its place."""
    if part.program is None and CHANGES_RE.search(part.words[0]):
        return "a quote does not close"
    if part.program == "patch":
        return ITS_INPUT
    if part.program not in CHANGERS:
        return None
    named = command_targets(part.program, part.args)
    if part.fed and (named or part.program not in READ_WITHOUT_OPTIONS):
        return ITS_INPUT
    for target in named:
        if SCRATCH_RE.match(target) and ".." not in target.split("/") and not moved & set(re.findall(r"\w+", target)):
            continue
        if (EXPANDED | {"%"}) & set(target) or part.base is None and not _absolute(target):
            return target
    return None


def gate_refusal(command):
    """The refusal, or None, for a gatekeeper's command that is not exactly one agentic.py call, or the read of the
    output of one."""
    command = JOINED_LINES_RE.sub(" ", command).strip()
    return None if GATE_COMMAND_RE.fullmatch(command) or OUTPUT_READ_RE.fullmatch(command) else GATE_REFUSAL


COMMAND_END_RE = re.compile(r"[;&|\n]")
GIT_WORD_RE = re.compile(r"(?<![\w.-])git(?![\w.-])")
GIT_VALUE_OPTIONS = ("-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path", "--config-env")
SHORT_FLAGS_RE = re.compile(r"-([a-zA-Z]+)")
COMMIT_VALUE_FLAGS = set("mFCcuSt")  # what follows one of these in a group of short flags is its value (-uno)


def commit_skips_hooks(cmd):
    """Whether a `git commit` of the line carries -n, alone or grouped (-an). `cmd` comes without its quoted text.
    Only the subcommand counts (`git log --grep commit -n 5` is a log), found past git's own options."""
    for part in COMMAND_END_RE.split(cmd):
        for git in GIT_WORD_RE.finditer(part):
            words = iter(part[git.end():].split())
            for word in words:
                if word in GIT_VALUE_OPTIONS:
                    next(words, None)
                elif not word.startswith("-"):
                    break
            else:
                continue
            if word == "commit" and any(_has_n(w) for w in words):
                return True
    return False


def _has_n(word):
    flags = SHORT_FLAGS_RE.fullmatch(word)
    return bool(flags) and "n" in flags[1] and not COMMIT_VALUE_FLAGS & set(flags[1].partition("n")[0])

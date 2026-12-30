"""How a shell command is read, and the files it writes (designs 0041 and 0127, issue 154).

Pure text handling: it imports nothing of the flow. `parts` cuts a command into its programs; `write_targets` covers
the usual forms of a write (redirections, heredocs, tee, touch, cp, mv, rm and its like, archives, downloads and the
PowerShell cmdlets that change a file); whatever it cannot resolve is left to shell_guard and to close-stage.
"""
import os
import re
import shlex
from collections import namedtuple
from pathlib import Path

from shell_lex import CLOSE, OPEN, plain, simple_commands

HEREDOC_RE = re.compile(r"(?<!<)<<(?!<)-?\s*(['\"]?)([A-Za-z_][\w-]*)\1")
SEPARATORS = ("&&", "||", ";", "|", "\n")
UNRESOLVABLE = set("$`*~%")
CD_COMMANDS = {"cd", "set-location", "pushd", "popd", "sl", "chdir"}
CD_FLAGS = ("-P", "-L", "-e", "-@", "--")
CODE_SHELLS = {"powershell", "pwsh"}
PS_PATH_PARAMS = {"-path", "-filepath", "-literalpath"}
PS_WRITERS = {"set-content", "add-content", "out-file", "new-item"}
PS_MOVERS = {"copy-item", "move-item"}
PS_CHANGERS = {"remove-item", "clear-content", "rename-item"}
PS_SWITCHES = {"-force", "-append", "-noclobber", "-nonewline", "-passthru", "-whatif", "-confirm", "-recurse"}
SHELLS = {"bash", "sh", "zsh", "dash", "ksh", "fish"}
SHELL_KEYWORDS = {"do", "then", "else", "elif", "if", "while", "until", "!", "{", "}"}
ASSIGNMENT_RE = re.compile(r"[A-Za-z_]\w*=.*", re.S)
# Wrappers that run the next program, and their options that take a value.
WRAPPERS = {"env": {"-u", "-C", "--unset", "--chdir"}, "exec": {"-a"},
            "timeout": {"-s", "-k", "--signal", "--kill-after"}, "nice": {"-n", "--adjustment"},
            "xargs": {"-I", "-n", "-L", "-P", "-d", "-E", "-s", "-a", "--max-args", "--max-procs", "--max-chars",
                      "--delimiter", "--arg-file", "--process-slot-var"},
            "time": {"-f", "-o", "--format", "--output"}, "nohup": set(), "setsid": set(),
            "ionice": {"-c", "-n", "--class", "--classdata"},
            "stdbuf": {"-i", "-o", "-e", "--input", "--output", "--error"}, "command": set(),
            "sudo": {"-u", "-g", "-C", "-h", "-p", "-U", "-D", "-R", "-T", "-r", "-t", "--user", "--group", "--host",
                     "--prompt", "--chdir", "--chroot", "--close-from", "--command-timeout", "--role", "--type"}}
RUNNERS = {"uv", "poetry"}  # `uv run` and `poetry run` run the next program
NAME_QUERIES = {"-v", "-V"}  # `command -v x` only looks a name up
ENV_SPLIT_RE = re.compile(r"(?:-S|--split-string)=?(.*)", re.S)
EXEC_ACTIONS = ("-exec", "-execdir", "-ok", "-okdir")
PIPES = ("|", "|&")
IN_A_SUBSHELL = (*PIPES, "&")  # a cd before one of these moves nobody else
CURRENT_DIR_RE = re.compile(r"(^|=)\$(?:PWD(?!\w)|\{PWD\})(?=/|$)")
PROJECT_DIR_RE = re.compile(r"(^|=)\$(?:CLAUDE_PROJECT_DIR(?!\w)|\{CLAUDE_PROJECT_DIR\})(?=/|$)")

# One program of a command. `program`: its base name, "" when the part only assigns, None when its quotes do not
# close; `args`: what follows it, with shell_lex's marks; `words`: every word of the part, what wraps the program and
# the files it reads included; `writes`: the files its redirections write; `base`: the directory its cd commands
# add up to ("" or "a/b/"), None when it cannot be known; `fed`: whether xargs gives it more arguments.
Part = namedtuple("Part", "program args words writes base fed")


def parts(command, slashes=True):
    """The parts of `command`, those of its substitutions and of the text given to a shell included. `slashes`: a
    backslash before a name is a Windows separator, not an escape."""
    return list(_read(command, "", slashes))


def _read(text, base, slashes):
    """The parts of `text`, from the directory `base`."""
    outside, piped, start = [], False, base  # `start`: where the list of commands being read began
    for item in simple_commands(text, slashes):
        if item == OPEN:
            outside.append(base)
            piped, start = False, base
            continue
        if item == CLOSE:
            base = outside.pop() if outside else base
            continue
        for inner in item.inner:
            yield from _read(inner, base, slashes)
        if not item.whole:
            yield Part(None, [], item.words, item.writes, base, False)
            continue
        part, code = _part([_expanded(w) for w in item.words], base)
        yield part._replace(words=part.words + [_expanded(r) for r in item.reads],
                            writes=[_expanded(w) for w in item.writes])
        for text in ([code] if code is not None else []) + _exec_texts(part):
            yield from _read(text, base, slashes)
        if part.program in CD_COMMANDS and not piped and item.ends not in IN_A_SUBSHELL:
            base = _moved(base, part.args)
        piped = item.ends in PIPES
        if item.ends == "&":
            base = start  # the whole list ran aside, its cd commands too
        elif item.ends in (";", "\n"):
            start = base


def _part(words, base):
    """(the Part of a command's words, the text it gives a shell to run or None)."""
    words = _env_split(words)
    tokens = _unwrapped(words)
    wrapping = words[:len(words) - len(tokens)]
    program, args = (_program(plain(tokens[0])), tokens[1:]) if tokens else ("", [])
    at, code = _shell_text(program, args)
    if code is not None:
        args = args[:at] + (args[at + 1:] if program in SHELLS else [])
        words = wrapping + tokens[:1] + args
        code = plain(code)
    return Part(program, args, words, [], base, any(_program(w) == "xargs" for w in wrapping)), code


def _env_split(words):
    """The words with the text of `env -S` as the words it stands for."""
    for i, word in enumerate(words):
        value = ENV_SPLIT_RE.fullmatch(word) if "env" in map(_program, words[:i]) else None
        if value:
            text, rest = (value[1], words[i + 1:]) if value[1] else (" ".join(words[i + 1:i + 2]), words[i + 2:])
            try:
                return words[:i] + shlex.split(plain(text)) + rest
            except ValueError:
                return words[:i] + rest
    return words


def _shell_text(program, args):
    """(its index, the text) that a shell, PowerShell or eval runs as a command, or (0, None)."""
    if program == "eval":
        return 0, " ".join(args)
    for i, arg in enumerate(args[:-1]):
        if program in SHELLS and re.fullmatch(r"-[A-Za-z]*c[A-Za-z]*", arg):
            return i + 1, args[i + 1]
        if program in CODE_SHELLS and arg.casefold() in ("-command", "-c"):
            return i + 1, " ".join(args[i + 1:])
    return 0, None


def _expanded(word):
    """The word with the variables that name a known directory as that directory."""
    project = os.environ.get("CLAUDE_PROJECT_DIR", "").replace("\\", "/")
    word = CURRENT_DIR_RE.sub(r"\1.", word)
    return PROJECT_DIR_RE.sub(lambda m: m[1] + project, word) if project else word


def _moved(base, args):
    """The directory after a cd with those arguments, or None when it cannot be known."""
    target = _first_positional([a for a in args if a not in CD_FLAGS])
    if target is None or not _resolvable(target) or base is None and not _absolute(target):
        return None
    return _joined(base, target).rstrip("/") + "/"


def targets(command):
    """[(path, how)] of what `command` writes: unquoted, with `/` for `\\`. `how`: "into" (what a link points to is
    written), "itself" (the path, a link included, is changed whole), "tree" (the same, through a link) or "over" (a
    link is replaced, a folder is written into). A `{}` is what a find finds: its folders stand for it. Never raises."""
    found = []
    try:
        for part in parts(command):
            for target, how in [(w, "into") for w in part.writes] + _named(part.program, part.args):
                if "{}" not in plain(target) and _resolvable(target) and (part.base is not None or _absolute(target)):
                    found.append((plain(_joined(part.base, target)), how))
    except Exception:  # noqa: BLE001 - the entry point: a parse error leaves the rest to close-stage
        pass
    return list(dict.fromkeys(found))


def write_targets(command):
    """The paths of `targets`, in order and each once."""
    return list(dict.fromkeys(path for path, _ in targets(command)))


def _strip_heredocs(command):
    """Removes heredoc bodies, and the `<<WORD` operators, so their text is not read as commands."""
    out, end = [], None
    for line in command.split("\n"):
        if end is not None:
            if line.strip() == end:
                end = None
            continue
        match = HEREDOC_RE.search(line)
        if match:
            end = match.group(2)
            line = line[:match.start()] + line[match.end():]
        out.append(line)
    return "\n".join(out)


def _segments(command):
    """`command` split at &&, ||, ;, | and newlines outside quotes."""
    parts, current, quote, i = [], [], None, 0
    while i < len(command):
        ch = command[i]
        if quote:
            quote = None if ch == quote else quote
        elif ch in "'\"":
            quote = ch
        else:
            sep = next((s for s in SEPARATORS if command.startswith(s, i)), None)
            if sep:
                parts.append("".join(current))
                current, i = [], i + len(sep)
                continue
        current.append(ch)
        i += 1
    parts.append("".join(current))
    return [p for p in parts if p.strip()]


def command_targets(name, args):
    """The files and folders a command names to write, change or delete them."""
    if name == "touch":
        return _plain(args)
    if name in CHANGERS:
        return CHANGERS[name](args)
    if name in PS_WRITERS:
        target = _first_positional(args)
        return [target] if target else []
    if name in PS_MOVERS:
        value = _ps_param(args, {"-destination"})
        positional = _positionals(args)
        target = value if value is not None else (positional[1] if len(positional) > 1 else None)
        return [target] if target else []
    return []


def _named(name, args):
    """The targets of the command, each with how it is written."""
    if name == "mv":
        folder, sources = _into(args)
        return [(s, "itself") for s in sources if folder] + [(f, "over") for f in folder]
    return [(t, HOW.get(name, "into")) for t in command_targets(name, args)]


def _plain(args, values=()):
    """The arguments that are neither an option nor the value of one of the options in `values`."""
    out, skip = [], False
    for i, arg in enumerate(args):
        if skip:
            skip = False
        elif arg == "--":
            return out + args[i + 1:]
        elif arg.startswith("-") and arg != "-":
            skip = arg in values
        else:
            out.append(arg)
    return out


def _option(args, letter, long, flags="A-Za-z"):
    """The values of an option: after it, after its `=`, or joined to its letter, which may close a group of `flags`."""
    grouped, found = re.compile(rf"-[{flags}]*?{letter}(.*)", re.S), []
    for arg, following in zip(args, args[1:] + [""]):
        match = None if arg.startswith("--") else grouped.fullmatch(arg)
        if arg == long or match and not match[1]:
            found.append(following)
        elif match or arg.startswith(long + "="):
            found.append(match[1] if match else arg[len(long) + 1:])
    return [f for f in found if f and f != "-"]  # `-` is the standard output


def _into(args, values=()):
    """(the targets of a copy or a move, its sources): the value of -t, or the last argument."""
    folder = _option(args, "t", "--target-directory")
    plain = _plain(args, {"-t", "--target-directory", *values})
    if folder:
        return folder, plain
    several = len(plain) > 1 or "{" in "".join(plain)  # `a.py{,.bak}` is two arguments
    return (plain[-1:], plain[:-1]) if several else ([], plain)


def _move(args):
    target, sources = _into(args)
    return sources + target if target else []


def _link(args):
    target, sources = _into(args)
    return target or [s.rstrip("/").rsplit("/", 1)[-1] for s in sources]  # with no name, here with its own


def _install(args):
    values = {"-m", "-o", "-g", "-S"}
    return _plain(args, values) if {"-d", "--directory"} & set(args) else _into(args, values)[0]


def _permissions(args):
    """What follows the mode or the owner; every argument when a reference file or a mode such as -x gives it."""
    given = any(a.startswith("--reference") or re.fullmatch(r"-[rwxXst]+", a) for a in args)
    return _plain(args, {"--reference"})[0 if given else 1:]


def _extracted(args):
    """The archive tar writes, or the folder it extracts into: the directory it is in when it names none."""
    args = ["-" + a if i == 0 and re.fullmatch(r"[A-Za-z]+", a) else a for i, a in enumerate(args)]
    letters = set("".join(re.match(r"-([A-Za-z]+)|", a)[1] or "" for a in args))
    if {"--create", "--append", "--update"} & set(args) or "x" not in letters and letters & set("cru"):
        return _option(args, "f", "--file")
    if not {"--extract", "--get"} & set(args) and "x" not in letters or "O" in letters or "--to-stdout" in args:
        return []
    return [f.rstrip("/") + "/" for f in _option(args, "C", "--directory") or ["."]]


def _found(args):
    """The folders a `find` that deletes or changes what it finds starts from, and the files it prints to."""
    printed = [v for a, v in zip(args, args[1:]) if a in ("-fprint", "-fprintf", "-fls", "-fprint0")]
    named = [_exec_targets(args[i + 1:]) for i, a in enumerate(args) if a in EXEC_ACTIONS]
    printed += [t for found in named for t in found if "{}" not in plain(t)]
    if "-delete" not in args and not any("{}" in plain(t) for found in named for t in found):
        return printed
    starts = []
    for arg in args:
        if (arg.startswith("-") or arg in ("!", "(")) and arg not in ("-H", "-L", "-P"):
            break
        starts += [] if arg.startswith("-") else [arg]
    return [s.rstrip("/") + "/" for s in starts or ["."]] + printed


def _exec_texts(part):
    """The texts that the commands of a `find` give a shell to run."""
    if part.program != "find":
        return []
    codes = [_part(_exec_words(part.args[i + 1:]), "")[1] for i, a in enumerate(part.args) if a in EXEC_ACTIONS]
    return [c for c in codes if c is not None]


def _exec_words(tokens):
    return tokens[:next((i for i, t in enumerate(tokens) if t in (";", "+")), len(tokens))]


def _exec_targets(tokens):
    """What the command `find` runs changes; `{}` stands for what it finds, and for all that cannot be told."""
    part, code = _part(_exec_words(tokens), "")
    inside = [part] if code is None else [part, *_read(code, "", True)]
    if any(_in_place(p) or code is not None and p.program in CHANGERS for p in inside):
        return ["{}"]
    return command_targets(part.program, part.args)


def _in_place(part):
    """Whether it is a sed, a perl or an awk that edits its files."""
    if part.program in ("awk", "gawk"):
        return "-iinplace" in part.args or "inplace" in part.args
    return part.program in ("sed", "perl", "ruby") and any(
        re.match(r"--in-place|-[A-Za-z0-9]*i", a) for a in part.args)


def _downloaded(args):
    """The files of a curl. One saved with the name it has there goes to a folder: no more is known of it."""
    flags = "sSLfkgGiIvNjJRO#0-9"
    named = _option(args, "o", "--output", flags)
    kept = any(a in ("--remote-name", "--remote-name-all") or re.fullmatch(rf"-[{flags}]*O[{flags}]*", a) for a in args)
    return named + ([f.rstrip("/") + "/" for f in _option(args, "\0", "--output-dir") or ["."]] if kept else [])


def _fetched(args):
    """The files of a wget, which saves what it gets unless it is told to print it."""
    flags = "qncNSvrxdb"
    if any(re.match(rf"-[{flags}]*O|--output-document|--spider|--version|--help", a) for a in args):
        return _option(args, "O", "--output-document", flags)
    return [f.rstrip("/") + "/" for f in _option(args, "P", "--directory-prefix", flags) or ["."]] if args else []


def _ps_changed(args):
    target = _first_positional(args)
    return [t for t in target.split(",") if t] if target else []


CHANGERS = {
    "tee": _plain, "rm": _plain, "rmdir": _plain, "unlink": _plain, "mv": _move, "ln": _link, "install": _install,
    "truncate": lambda args: _plain(args, {"-s", "--size", "-r", "--reference"}),
    "cp": lambda args: _into(args)[0],
    "rsync": lambda args: _plain(args, {"-e", "--rsh", "--exclude", "--include", "-f", "--filter"})[1:][-1:],
    "dd": lambda args: [a[len("of="):] for a in args if a.startswith("of=")],
    "tar": _extracted, "find": _found, "chmod": _permissions, "chown": _permissions,
    "curl": _downloaded, "wget": _fetched,
    "sort": lambda args: _option(args, "o", "--output", "bdfgiMhnRrVcCmsuz"),
    **dict.fromkeys(PS_CHANGERS, _ps_changed),
}
HOW = {"rm": "itself", "rmdir": "itself", "unlink": "itself", "ln": "over", "chmod": "tree", "chown": "tree",
       "find": "tree", "remove-item": "itself", "rename-item": "itself"}


def _ps_param(args, names):
    for i, arg in enumerate(args[:-1]):
        if arg.casefold() in names:
            return args[i + 1]
    return None


def _positionals(args):
    """Arguments that are neither a parameter nor a parameter's value."""
    out, skip = [], False
    for arg in args:
        if skip:
            skip = False
        elif arg.startswith("-"):
            skip = arg.casefold() not in PS_SWITCHES and ":" not in arg
        else:
            out.append(arg)
    return out


def _first_positional(args):
    value = _ps_param(args, PS_PATH_PARAMS)
    if value is not None:
        return value
    positional = _positionals(args)
    return positional[0] if positional else None


def _unwrapped(tokens):
    """The words from the program on, past `NAME=value` words, shell keywords and the wrappers; [] for
    `command -v`."""
    i = 0
    while i < len(tokens):
        word = tokens[i]
        if ASSIGNMENT_RE.fullmatch(word) or word in SHELL_KEYWORDS:
            i += 1
            continue
        name = _program(word)
        if name in RUNNERS and tokens[i + 1:i + 2] == ["run"]:
            i = _past_options(tokens, i + 2, set())
            continue
        if name not in WRAPPERS:
            break
        i += 1
        if name == "command" and i < len(tokens) and tokens[i] in NAME_QUERIES:
            return []
        i = _past_options(tokens, i, WRAPPERS[name], name == "env")
        if name == "timeout" and i < len(tokens):
            i += 1  # the duration
    return tokens[i:]


def _past_options(tokens, i, values, assignments=False):
    """The index after the options (and their values) that start at `i`."""
    while i < len(tokens):
        word = tokens[i]
        if word in values:
            i += 2
        elif word.startswith("-") or assignments and ASSIGNMENT_RE.fullmatch(word):
            i += 1
        else:
            break
    return i


def _program(word):
    name = re.split(r"[/\\]", word)[-1].lower()
    return name[:-4] if name.endswith(".exe") else name


def _resolvable(target):
    return bool(target) and not (set(target) & UNRESOLVABLE)


def _absolute(target):
    return target.startswith("/") or bool(re.match(r"[A-Za-z]:", target))


def _joined(prefix, target):
    return target if not prefix or _absolute(target) else prefix + target


FILE_TOOLS = ("Edit", "Write", "NotebookEdit", "MultiEdit")
# Design 0092 (issue 294): the commands a session that only reads runs. Anything else counts as a write: a session
# missed here would let a run start under another one, which is worse than asking to ignore a reader.
READ_PROGRAMS = {"ls", "cat", "head", "tail", "grep", "rg", "wc", "pwd", "echo", "printf", "which", "stat", "file",
                 "du", "df", "tree", "diff", "sort", "uniq", "cut", "jq", "date", "env", "printenv", "whoami",
                 "uname", "true", "false", "test", "[", "cd", "less", "more", "basename", "dirname", "realpath"}
GIT_READS = {"status", "diff", "log", "show", "blame", "rev-parse", "ls-files", "ls-tree", "grep", "describe",
             "shortlog", "cat-file", "for-each-ref", "merge-base", "name-rev", "rev-list", "whatchanged"}
GIT_LISTS = {"branch": ("-a", "-r", "-l", "--list", "-v", "-vv", "--show-current", "--contains"),
             "tag": ("-l", "--list", "--contains"), "remote": ("-v", "show", "get-url"),
             "stash": ("list", "show"), "worktree": ("list",), "config": ("--get", "--get-all", "--list", "-l")}
AGENTIC_READS = {"status", "stats", "sessions-check", "validate", "release-notes", "version-check",
                 "hooks-check", "stack"}
FIND_WRITES = ("-delete", "-exec", "-execdir", "-ok", "-fprint", "-fls")


def writes_here(data, root, git_write_re):
    """Design 0092 (issue 294): a tool call that writes inside `root`: a file tool on a path there, a Bash command
    with a write target there, or a git write. A session that only reads never counts in sessions-check."""
    tinput = data.get("tool_input") if isinstance(data.get("tool_input"), dict) else {}
    tool, cwd = data.get("tool_name"), data.get("cwd") or root
    if tool in FILE_TOOLS:
        paths = [tinput.get("file_path") or tinput.get("notebook_path") or ""]
    elif tool == "Bash":
        command = str(tinput.get("command") or "")
        if git_write_re.search(command) and not reads_only(command) or not _quiet(command):
            return True
        paths = write_targets(command)
    else:
        return False
    return any(isinstance(p, str) and p and _inside(p, root, cwd) for p in paths)


def _quiet(command):
    """The command only reads, once the redirections (judged by their targets) are taken out."""
    return reads_only(re.sub(r"\d?>>?\s*\S+|<\s*\S+", " ", command))


def _inside(path, root, cwd):
    try:
        full = (Path(path) if os.path.isabs(path) else Path(cwd) / path).resolve()
        return full == Path(root).resolve() or Path(root).resolve() in full.parents
    except (OSError, ValueError, RuntimeError):
        return False


def reads_only(command):
    """Design 0092: every part of `command` (split at ; && || | and new lines) only reads."""
    parts = [p for p in re.split(r"&&|\|\||[;|\n]", command) if p.strip()]
    return bool(parts) and all(_reads(p) for p in parts)


def _reads(part):
    try:
        words = shlex.split(part)
    except ValueError:
        return False
    while words and "=" in words[0] and not words[0].startswith("-"):  # FOO=1 cmd
        words = words[1:]
    if not words:
        return True
    name, args = os.path.basename(words[0]), words[1:]
    if name == "find":
        return not any(a in FIND_WRITES for a in args)
    if name == "git":
        return _git_reads([a for a in args if a not in ("--no-pager",)])
    if name.startswith("python") and args[:1] and args[0].endswith("agentic.py"):
        return args[1:2] != [] and args[1] in AGENTIC_READS
    return name in READ_PROGRAMS


def _git_reads(args):
    while args[:1] == ["-C"] and len(args) > 2:
        args = args[2:]
    if not args:
        return True
    sub, rest = args[0], args[1:]
    if sub in GIT_READS:
        return True
    if sub in GIT_LISTS:
        return not rest and sub in ("branch", "tag", "remote", "stash") or bool(rest) and rest[0] in GIT_LISTS[sub]
    return False

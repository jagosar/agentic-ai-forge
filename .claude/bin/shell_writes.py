"""The files a shell command writes, read from its text (design 0041, issue 154).

Pure text handling: it imports nothing of the flow. It covers the usual forms (redirections, heredocs, tee, touch,
cp, mv and the PowerShell cmdlets that write a file); whatever it cannot resolve is left to close-stage.
"""
import os
import re
import shlex
from pathlib import Path

HEREDOC_RE = re.compile(r"<<(?!<)-?\s*(['\"]?)([A-Za-z_][\w-]*)\1")
SEPARATORS = ("&&", "||", ";", "|", "\n")
DISCARDS = {"/dev/null", "$null", "nul"}
UNRESOLVABLE = set("$`*~%")
CD_COMMANDS = {"cd", "set-location", "pushd", "sl", "chdir"}
PS_SHELLS = {"powershell", "pwsh", "powershell.exe", "pwsh.exe"}
PS_PATH_PARAMS = {"-path", "-filepath", "-literalpath"}
PS_WRITERS = {"set-content", "add-content", "out-file", "new-item"}
PS_MOVERS = {"copy-item", "move-item"}
PS_SWITCHES = {"-force", "-append", "-noclobber", "-nonewline", "-passthru", "-whatif", "-confirm", "-recurse"}


def write_targets(command):
    """The paths `command` writes, unquoted, with `/` for `\\`, in order and each once. Never raises."""
    found = []
    try:
        _collect(command.replace("\\", "/"), "", found)
    except Exception:  # noqa: BLE001 - the entry point: a parse error leaves the rest to close-stage
        pass
    return list(dict.fromkeys(found))


def _collect(command, prefix, found):
    """Reads each segment of `command`, joining relative targets to the `cd` prefix; returns False to stop."""
    for segment in _segments(_strip_heredocs(command)):
        rest, redirected = _redirections(segment)
        found.extend(_joined(prefix, t) for t in redirected if _resolvable(t))
        try:
            tokens = shlex.split(rest, posix=True)
        except ValueError:
            continue
        if not tokens:
            continue
        name = tokens[0].casefold()
        if name in CD_COMMANDS:
            target = _first_positional(tokens[1:])
            if target is None or not _resolvable(target):
                return False
            prefix = _joined(prefix, target).rstrip("/") + "/"
            continue
        if name in PS_SHELLS:
            inner = _ps_command(tokens[1:])
            if inner is not None and _collect(inner, prefix, found) is False:
                return False
            continue
        found.extend(_joined(prefix, t) for t in _command_targets(name, tokens[1:]) if _resolvable(t))
    return True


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


def _redirections(segment):
    """(the segment without its output redirections, their file targets)."""
    kept, targets, quote, i = [], [], None, 0
    while i < len(segment):
        ch = segment[i]
        if quote or ch in "'\"":
            quote = (None if ch == quote else quote) if quote else ch
            kept.append(ch)
            i += 1
            continue
        if ch != ">":
            kept.append(ch)
            i += 1
            continue
        while kept and (kept[-1].isdigit() or kept[-1] == "&"):
            kept.pop()  # 2> and &> belong to the operator
        i += 2 if segment.startswith(">>", i) else 1
        while i < len(segment) and segment[i] in " \t":
            i += 1
        if segment.startswith("&", i):
            i += 1
            while i < len(segment) and segment[i].isdigit():
                i += 1
            continue
        word, i = _word(segment, i)
        if word and word.casefold() not in DISCARDS:
            targets.append(word)
    return "".join(kept), targets


def _word(text, i):
    """The shell word that starts at `i`, unquoted, and the index after it."""
    start, quote = i, None
    while i < len(text) and (quote or text[i] not in " \t"):
        if quote:
            quote = None if text[i] == quote else quote
        elif text[i] in "'\"":
            quote = text[i]
        i += 1
    raw = text[start:i]
    try:
        parts = shlex.split(raw, posix=True)
    except ValueError:
        parts = [raw]
    return (parts[0] if parts else ""), i


def _command_targets(name, args):
    """The file arguments a writing command names."""
    plain = [a for a in args if not a.startswith("-")]
    if name in ("tee", "touch"):
        return plain
    if name in ("cp", "mv"):
        return plain[-1:] if len(plain) >= 2 else []
    if name in PS_WRITERS:
        value = _ps_param(args, PS_PATH_PARAMS)
        target = value if value is not None else _first_positional(args)
        return [target] if target else []
    if name in PS_MOVERS:
        value = _ps_param(args, {"-destination"})
        positional = _positionals(args)
        target = value if value is not None else (positional[1] if len(positional) > 1 else None)
        return [target] if target else []
    return []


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


def _ps_command(args):
    for i, arg in enumerate(args[:-1]):
        if arg.casefold() in ("-command", "-c"):
            return args[i + 1]
    return None


def _resolvable(target):
    return bool(target) and not (set(target) & UNRESOLVABLE)


def _joined(prefix, target):
    if not prefix or target.startswith("/") or re.match(r"[A-Za-z]:", target):
        return target
    return prefix + target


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

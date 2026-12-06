"""Inline code and in-place edits in a shell command, read from its text (design 0047, issue 180).

An agent with a zone that runs `python -c`, a program on stdin, `node -e`, `pwsh -Command` or `sed -i` writes files
the hook cannot see; the hook refuses those commands unless the line is exactly one of the manifest's commands.
Also home to `words` and `runs_code`, moved out of manifest_check so the hook never loads it (design 0025).
"""
import re
import shlex
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from core import ManifestError, entities, load_manifest  # noqa: E402
from shell_writes import _segments, _strip_heredocs  # noqa: E402

# The programs whose flags run inline code (issue 118): -Command and -EncodedCommand, and their abbreviations.
CODE_SHELLS = {"powershell", "pwsh"}
FILE_FLAGS = {"-f", "-file"}

INLINE_REFUSAL = ("{owner}: command blocked, `{program}` runs code written inline or edits a file in place, which "
                  "the hook cannot check: write files with Write or Edit, read them with Read or Grep, or put the "
                  "code in a script file inside your zone and run it: {command}")
LINE_CONTINUATION = "\\\n"
PYTHON_RE = re.compile(r"python[\d.]*|py|pypy3?")
ASSIGNMENT_RE = re.compile(r"[A-Za-z_]\w*=.*", re.S)
REDIRECTION_RE = re.compile(r"\d*[<>]|&>")
OPERATOR_ONLY_RE = re.compile(r"\d*(?:>>?|<{1,3})|&>>?")  # a redirection whose target is the next word
PERL_VALUE_RE = re.compile(r"-(?:[IMmxC]|d:)")
RUBY_VALUE_RE = re.compile(r"-(?:[IrCEFx]|0)")
SED_IN_PLACE_RE = re.compile(r"-[A-Za-z]*i")
SHELLS = {"bash", "sh", "zsh", "dash", "ksh", "fish"}
SHELL_KEYWORDS = {"do", "then", "else", "elif", "if", "while", "until", "!", "{", "}"}
AWKS = {"awk", "gawk"}
PYTHON_VALUE_LETTERS = set("WXQ")  # the rest of the cluster is the option's value
INFO_FLAGS = {"-V", "-VV", "-v", "--version", "-h", "--help"}
PS_INFO_FLAGS = {"-v", "--version", "-version", "-h", "-?", "--help"}
NODE_RUNNERS = {"--test", "--run"}  # node runs the test files or a package script it finds, not stdin
# Wrappers that run the next program, and their options that take a value.
WRAPPERS = {"env": {"-u", "-C", "-S", "--unset", "--chdir", "--split-string"}, "exec": {"-a"},
            "timeout": {"-s", "-k", "--signal", "--kill-after"}, "nice": {"-n", "--adjustment"},
            "xargs": {"-I", "-n", "-L", "-P", "-d", "-E", "-s", "-a"}, "time": set(), "nohup": set(),
            "stdbuf": set(), "command": set()}
RUNNERS = {"uv", "poetry"}  # `uv run` and `poetry run` run the next program
NAME_QUERIES = {"-v", "-V"}  # `command -v x` only looks a name up


def words(text):
    """A command's words as a shell reads them, with Windows separators kept: an unquoted \\ is an escape to shlex."""
    text = text.replace("\\", "/")
    try:
        return shlex.split(text)
    except ValueError:
        return text.split()


def is_code_flag(flag):
    return flag in ("-c", "-e", "-ec") or (len(flag) >= 3 and "-command".startswith(flag)) or (
        len(flag) >= 4 and "-encodedcommand".startswith(flag))


def runs_code(tokens):
    """Whether a PowerShell command line (its words) runs inline code: true unless a -File / -f comes before every
    -Command / -EncodedCommand flag (or an abbreviation of them, or a / form). False for any other program."""
    if not tokens:
        return False
    program = re.split(r"[/\\]", tokens[0])[-1].lower()
    program = program[:-4] if program.endswith(".exe") else program
    if program not in CODE_SHELLS:
        return False
    for token in tokens[1:]:
        flag = token.lower()
        flag = "-" + flag[1:] if flag.startswith("/") else flag
        if flag in FILE_FLAGS:
            return False
        if is_code_flag(flag):
            return True
    return True


def inline_program(command, exempt=()):
    """The label of the first segment of `command` that runs inline code or edits a file in place and is not one of
    `exempt` (word lists), as Annex A of design 0047 names it; None when there is none. Never raises."""
    try:
        return _first_inline(command, [list(e) for e in exempt])
    except Exception:  # noqa: BLE001 - the entry point: a parse error leaves the rest to close-stage
        return None


def exact_commands(manifest):
    """The manifest's exact commands (acceptance.command, the verify commands, every `Bash(x)` rule without `:*` of
    the top-level and each entity's allow_bash), each normalised into the word lists of its segments."""
    if not isinstance(manifest, dict):
        return []
    acceptance, verify = manifest.get("acceptance"), manifest.get("verify")
    commands = [acceptance.get("command")] if isinstance(acceptance, dict) else []
    commands += list(verify.values()) if isinstance(verify, dict) else []
    top = manifest.get("allow_bash")
    rules = list(top) if isinstance(top, list) else []
    try:
        rules += [r for ent in entities(manifest).values() for r in ent.get("allow_bash") or []]
    except (ManifestError, AttributeError, TypeError, ValueError):
        pass  # a malformed entity gives no exemptions of its own
    commands += [r[len("Bash("):-1] for r in rules if isinstance(r, str) and r.startswith("Bash(")
                 and r.endswith(")") and not r.endswith(":*)")]
    found = []
    for cmd in commands:
        if isinstance(cmd, str):
            found += [w for w in (_segment_words(s) for s in _normalised(cmd)) if w]
    return found


def inline_refusal(owner_id, command):
    """The hook's refusal for an inline program that is not exactly a manifest command, or None."""
    try:
        exempt = exact_commands(load_manifest())
    except (ManifestError, OSError, ValueError):
        exempt = []
    program = inline_program(command, exempt)
    return INLINE_REFUSAL.format(owner=owner_id, program=program, command=command) if program else None


def _first_inline(command, exempt):
    for segment in _normalised(command):
        tokens = _segment_words(segment)
        if not tokens or tokens in exempt:
            continue
        label = _label(_unwrapped(tokens), exempt)
        if label:
            return label
    return None


def _normalised(command):
    """The segments of `command` once its line continuations are joined and its heredoc bodies dropped."""
    return _segments(_strip_heredocs(command.replace(LINE_CONTINUATION, " ")))


def _segment_words(segment):
    """The segment's words without its redirections (an operator alone takes the next word as its target)."""
    kept, skip = [], False
    for word in words(segment):
        if skip:
            skip = False
        elif OPERATOR_ONLY_RE.fullmatch(word):
            skip = True
        elif not REDIRECTION_RE.match(word):
            kept.append(word)
    return kept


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


def _label(tokens, exempt):
    if not tokens:
        return None
    name, args = _program(tokens[0]), tokens[1:]
    if name in SHELLS:
        return _shell(name, args, exempt)
    if PYTHON_RE.fullmatch(name):
        return _python(name, args)
    if name in ("node", "bun"):
        if NODE_RUNNERS & set(args):
            return None
        return _flagged(name, args, lambda w: w in ("-e", "--eval", "-p", "--print", "-pe"), "-e")
    if name == "php":
        return _flagged(name, args, lambda w: w == "-r", "-r")
    if name == "perl":
        return _clustered("perl", args, PERL_VALUE_RE, "eE")
    if name == "ruby":
        return _clustered("ruby", args, RUBY_VALUE_RE, "e")
    if name == "deno":
        return "deno eval" if next((w for w in args if not w.startswith("-")), None) == "eval" else None
    if name in CODE_SHELLS:
        return _powershell(name, tokens)
    if name == "sed":
        in_place = any(w == "--in-place" or w.startswith("--in-place=") or SED_IN_PLACE_RE.match(w) for w in args)
        return "sed -i" if in_place else None
    if name in AWKS:
        pairs = zip(args, args[1:] + [""])
        in_place = any(w in ("-iinplace", "--include=inplace") or w == "-i" and v == "inplace" for w, v in pairs)
        return f"{name} -i" if in_place else None
    return None


def _python(name, args):
    """`<name> -c` for a `c` in an option cluster before the script or `-m`, the stdin form, or None."""
    info = skip = False
    for word in args:
        if skip:
            skip = False
            continue
        if word == "-":
            return f"{name} (stdin)"
        if not word.startswith("-"):
            return None
        info = info or word in INFO_FLAGS
        if word.startswith("--"):
            continue
        for i, letter in enumerate(word[1:], 1):
            if letter == "m":
                return None
            if letter == "c":
                return f"{name} -c"
            if letter in PYTHON_VALUE_LETTERS:
                skip = i == len(word) - 1  # `-W ignore`: the value is the next word
                break
    return None if info else f"{name} (stdin)"


def _powershell(name, tokens):
    """`<name> -Command` when the line runs inline code, but not a version query or a script named first."""
    args = tokens[1:]
    if args and all(w.lower() in PS_INFO_FLAGS for w in args):
        return None
    first = next((w for w in args if not w.startswith(("-", "/"))), "")
    if first.lower().endswith(".ps1") and args.index(first) == 0:
        return None  # pwsh 6+ reads a first positional as -File
    return f"{name} -Command" if runs_code(tokens) else None


def _flagged(name, args, is_inline, flag):
    """`<name> <flag>` for an inline flag before the first positional, the stdin form, or None (a script, a module,
    an information flag)."""
    info = False
    for word in args:
        if word == "-":
            return f"{name} (stdin)"
        if not word.startswith("-") or word.startswith("-m"):
            return None
        if is_inline(word):
            return f"{name} {flag}"
        info = info or word in INFO_FLAGS
    return None if info else f"{name} (stdin)"


def _clustered(name, args, value_re, inline_letters):
    """Perl and Ruby read option clusters: `i` edits in place (checked first), an inline letter runs code."""
    found, info = None, False
    for word in args:
        if word == "-":
            return f"{name} (stdin)"
        if not word.startswith("-"):
            return found
        info = info or word in INFO_FLAGS
        if word in INFO_FLAGS or word.startswith("--") or value_re.match(word):
            continue
        if "i" in word[1:]:
            return f"{name} -i"
        if set(word[1:]) & set(inline_letters):
            found = found or f"{name} -e"
    return found or (None if info else f"{name} (stdin)")


def _shell(name, args, exempt):
    """A shell runs its `-c` string (read again for inline code), a script, or a program from stdin."""
    skip = info = False
    for i, word in enumerate(args):
        if skip:
            skip = False
        elif word in ("-", "-s"):
            return f"{name} (stdin)"
        elif not word.startswith(("-", "+")):
            return None
        elif not word.startswith("--") and word.endswith("c"):
            return _first_inline(args[i + 1], exempt) if i + 1 < len(args) else None
        else:
            info = info or word in INFO_FLAGS
            skip = not word.startswith("--") and word[-1] in "oO"
    return None if info else f"{name} (stdin)"

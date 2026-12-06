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
PERL_VALUE_RE = re.compile(r"-(?:[IMmxC]|d:)")
SED_IN_PLACE_RE = re.compile(r"-[A-Za-z]*i")
SHELLS = {"bash", "sh", "zsh", "dash"}
SHELL_VALUE_FLAGS = {"-o", "-O", "+o", "+O"}
PYTHON_VALUE_FLAGS = {"-W", "-X", "-Q"}
INFO_FLAGS = {"-V", "-v", "--version", "-h", "--help"}
PS_INFO_FLAGS = {"-v", "--version", "-version", "-h", "-?", "--help"}
WRAPPERS = {"env", "exec", "time", "nohup", "timeout", "command"}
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
    rules = list(manifest.get("allow_bash") or [])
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
    """The segment's words up to its first redirection."""
    tokens = words(segment)
    cut = next((i for i, w in enumerate(tokens) if REDIRECTION_RE.match(w)), len(tokens))
    return tokens[:cut]


def _unwrapped(tokens):
    """The words from the program on, past `NAME=value` words and the wrappers; [] for `command -v`."""
    i = 0
    while i < len(tokens):
        if ASSIGNMENT_RE.fullmatch(tokens[i]):
            i += 1
            continue
        name = _program(tokens[i])
        if name not in WRAPPERS:
            break
        i += 1
        if name == "command" and i < len(tokens) and tokens[i] in NAME_QUERIES:
            return []
        while i < len(tokens) and (tokens[i].startswith("-") or name == "env" and ASSIGNMENT_RE.fullmatch(tokens[i])):
            i += 1
        if name == "timeout" and i < len(tokens):
            i += 1  # the duration
    return tokens[i:]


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
        return _flagged(name, args, lambda w: not w.startswith("--") and w.endswith("c"), "-c", PYTHON_VALUE_FLAGS)
    if name in ("node", "bun"):
        return _flagged(name, args, lambda w: w in ("-e", "--eval", "-p", "--print", "-pe"), "-e")
    if name == "ruby":
        return _flagged(name, args, lambda w: w == "-e", "-e")
    if name == "php":
        return _flagged(name, args, lambda w: w == "-r", "-r")
    if name == "perl":
        return _perl(args)
    if name == "deno":
        return "deno eval" if next((w for w in args if not w.startswith("-")), None) == "eval" else None
    if name in CODE_SHELLS:
        info = bool(args) and all(w.lower() in PS_INFO_FLAGS for w in args)
        return f"{name} -Command" if runs_code(tokens) and not info else None
    if name == "sed":
        in_place = any(w == "--in-place" or w.startswith("--in-place=") or SED_IN_PLACE_RE.match(w) for w in args)
        return "sed -i" if in_place else None
    return None


def _flagged(name, args, is_inline, flag, values=()):
    """`<name> <flag>` for an inline flag before the first positional, the stdin form, or None (a script, a module,
    an information flag)."""
    skip = info = False
    for word in args:
        if skip:
            skip = False
        elif word == "-":
            return f"{name} (stdin)"
        elif not word.startswith("-") or word.startswith("-m"):
            return None
        elif is_inline(word):
            return f"{name} {flag}"
        else:
            info = info or word in INFO_FLAGS
            skip = word in values
    return None if info else f"{name} (stdin)"


def _perl(args):
    found, info = None, False
    for word in args:
        if word == "-":
            return "perl (stdin)"
        if not word.startswith("-"):
            return found
        info = info or word in INFO_FLAGS
        if word in INFO_FLAGS or word.startswith("--") or PERL_VALUE_RE.match(word):
            continue
        if "i" in word[1:]:
            return "perl -i"
        if "e" in word[1:] or "E" in word[1:]:
            found = found or "perl -e"
    return found or (None if info else "perl (stdin)")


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
            skip = word in SHELL_VALUE_FLAGS
    return None if info else f"{name} (stdin)"

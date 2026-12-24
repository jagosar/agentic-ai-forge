"""A shell command that would read the open stdin of the Bash tool, which nobody writes to (design 0119, issue 367): it
comes back only at the command's time limit, an hour in the measured runs. Pure text handling, read as the other
modules of the hook read a command: when in doubt, the command runs.
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from inline_code import LINE_CONTINUATION, SHELL_KEYWORDS, _program, _segment_words, _unwrapped  # noqa: E402

READERS = {"cat", "tac", "nl", "rev", "head", "tail", "wc", "sort", "uniq"}  # they read stdin when no file is named
DASH_IS_STDIN = {"cat", "tac", "nl"}  # beside other files too; to `sort -t -` it may be a value
ALWAYS = {"tee", "tr"}  # they read it whatever they are given
OPENERS = {"do", "then", "case", "{"}
CLOSERS = {"done", "fi", "esac", "}"}
SEPARATORS = {"&&", "||", "|&", ";", "|", "\n"}
PIPES = {"|", "|&"}
STDIN_NAMES = {"-", "/dev/stdin"}
HAS_ITS_INPUT = ("--help", "--version", "--files0-from")
HEREDOC_RE = re.compile(r"<<-?\s*(?:'([^'\n]+)'|\"([^\"\n]+)\"|\\?([\w.-]+))")
TOKEN_RE = re.compile(r"\\.|'[^']*'?|\"(?:\\.|[^\"\\])*\"?|(?<!\S)#[^\n]*|&&|\|\||\|&|[;|\n()`]|<<<|"
                      r"[^\\'\"#&|;\n()`<]+|.", re.S)
REFUSAL = ("{owner}: command blocked, `{program}` has no file and nothing is piped or redirected into it, so it would "
           "wait for input until the command's time limit, and the calls after it too. A heredoc needs no command "
           "after it, and `>` empties the file first: take it out, or give it its input.")


def stdin_refusal(owner_id, command):
    """The hook's refusal for a command that would wait for input, or None. It does not repeat the command."""
    program = waiting_program(command)
    return REFUSAL.format(owner=owner_id, program=program) if program else None


def waiting_program(command):
    """The first program of `command` that would read the shell's own stdin, or None. Never raises."""
    try:
        return _first_waiting(command.replace(LINE_CONTINUATION, " "))
    except Exception:  # noqa: BLE001 - the entry point: a command that cannot be read runs
        return None


def _first_waiting(command):
    depth = 0
    for piece, piped, nested in _pieces(command):
        words = piece.split()
        first = words[0] if words else ""
        if first == "exec" and "<" in piece:
            return None  # from here on the shell's stdin is that file
        opened = first in OPENERS or words[-1:] == ["{"]  # the last one: a function
        if not (depth or nested or opened or piped or first in SHELL_KEYWORDS or "<" in piece):
            program = _waits(_segment_words(piece))
            if program:
                return program
        depth = max(0, depth + opened - (first in CLOSERS))
    return None


def _pieces(command):
    """(text, whether a `|` comes right before it, whether part of it is inside parentheses or backquotes) of each
    piece of the command, without comments nor the heredocs' bodies, whose operator is left as `<`."""
    at, text, piped, parens, ticks, nested, ends = 0, [], False, 0, False, False, []
    while at < len(command):
        heredoc = HEREDOC_RE.match(command, at) if not command.startswith("<<<", at) else None
        token = heredoc.group(0) if heredoc else TOKEN_RE.match(command, at).group(0)
        at += len(token)
        if heredoc:
            ends.append(next(g for g in heredoc.groups() if g))
            text.append(" < ")
        elif token in SEPARATORS:
            if token == "\n":
                at, ends = _past_bodies(command, at, ends), []
            if "".join(text).strip():
                yield "".join(text), piped, nested
                piped = False
            piped = token in PIPES or piped and token == "\n"  # a new line after `|` goes on with it
            text, nested = [], bool(parens or ticks)
        elif not token.startswith("#"):
            parens = max(0, parens + (token == "(") - (token == ")"))
            ticks ^= token == "`"
            nested = nested or token in "()`"
            text.append(token)
    if "".join(text).strip():
        yield "".join(text), piped, nested


def _past_bodies(command, at, ends):
    """The position after the bodies of the heredocs that end with those words, one after another."""
    for end in ends:
        while at < len(command):
            stop = command.find("\n", at)
            stop = len(command) if stop < 0 else stop
            line, at = command[at:stop], stop + 1
            if line.strip() == end:
                break
    return at


def _waits(words):
    """The program of a piece with no input of its own when it reads stdin, or None."""
    if any(_program(w) == "xargs" for w in words) or any(w.startswith(HAS_ITS_INPUT) for w in words):
        return None
    tokens = _unwrapped(words)
    name = _program(tokens[0]) if tokens else ""
    files = [w for w in tokens[1:] if w == "-" or not w.startswith("-")]
    if name in ALWAYS or name in READERS and set(files) <= STDIN_NAMES or \
            name in DASH_IS_STDIN and set(files) & STDIN_NAMES:
        return name
    return None

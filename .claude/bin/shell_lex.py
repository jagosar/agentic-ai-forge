"""A shell command cut into words as the shell does it (design 0127): quotes, escapes, comments, substitutions, heredocs
and redirections. Pure text handling, standard library only: the hook loads it.

A character that the shell would expand but for its quotes is kept as a mark (`LITERAL`), so that `rm 'a[1]'` names one
file and `rm a[1]` does not. `plain` gives a word back as it was written.
"""
import re
from collections import namedtuple

LITERAL = {ord(c): chr(0xE000 + i) for i, c in enumerate("$`*?~[{%")}
PLAIN = {ord(mark): chr(code) for code, mark in LITERAL.items()}
HIDDEN = "$\x02"  # stands in a word for the output of a command, whose own text goes to `inner`
OPEN, CLOSE = "(", ")"  # a subshell begins and ends
DISCARDS = {"/dev/null", "$null", "nul"}
JOINED_LINES_RE = re.compile(r"\\\r?\n")
SEPARATORS = ("&&", "||", "|&", ";", "|", "&")
REDIRECTION_RE = re.compile(r"&>>?|<<<|<<-?|<>|<&|>>|>\||>&|[<>]")
HEREDOC_RE = re.compile(r"<<(?!<)(-?)[ \t]*(?:'([^'\n]+)'|\"([^\"\n]+)\"|\\?([^\s'\";&|<>()]+))")
DESCRIPTOR_RE = re.compile(r"\d*-?")  # what follows >& when it only joins two outputs
WINDOWS_NAME_RE = re.compile(r"[\w.\\-]")
BRACES_RE = re.compile(r"(?<!\$)\{[^{}]*(?:,|\.\.)[^{}]*\}")
KINDS = {"<": "read", "<<<": "text", "<&": "text", "<<": "heredoc", "<<-": "heredoc", ">&": "joined"}

# One command between two separators. `reads` and `writes`: the files of its redirections; `inner`: the text of the
# commands whose output it takes; `ends`: the separator after it; `whole`: False when a quote does not close, and then
# `words` holds only its text.
Simple = namedtuple("Simple", "words reads writes inner ends whole")


class Unclosed(ValueError):
    """A quote or a parenthesis that does not close: a shell runs nothing from there on."""


def plain(word):
    return word.translate(PLAIN)


def simple_commands(text, slashes):
    """The Simple commands of `text` in order, with OPEN and CLOSE around those of a subshell. `slashes`: a backslash
    before a name is a separator of Windows, and becomes `/`."""
    return _Lexer(text, slashes).read()


def _closing(text, at):
    """The index of the parenthesis that closes the one at `at`."""
    depth, i, heredocs = 0, at, []
    while i < len(text):
        ch = text[i]
        heredoc = HEREDOC_RE.match(text, i) if ch == "<" and text[i - 1] != "<" else None
        if heredoc:
            word = next(g for g in heredoc.groups()[1:] if g)
            heredocs.append((word, word != heredoc[4] or "\\" in heredoc[0], bool(heredoc[1])))
            i = heredoc.end() - 1
        elif ch == "\n" and heredocs:
            for end_word, quoted, tabs in heredocs:
                i = _heredoc(text, i + 1, end_word, quoted, tabs)[1] - 1
            heredocs = []
        elif ch == "\\":
            i += 1
        elif ch == "'":
            i = _find(text, "'", i + 1)
        elif ch == '"':
            i = _closing_quote(text, i)
        elif ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if not depth:
                return i
        i += 1
    raise Unclosed(text[at:])


def _heredoc(text, at, end_word, quoted, tabs):
    """(the lines of the heredoc's body that starts at `at`, the index after the line that ends it). A backslash at
    the end of a line joins it to the next one only when the heredoc's word is not quoted."""
    lines, before = [], ""
    while at < len(text):
        stop = text.find("\n", at)
        stop = len(text) if stop < 0 else stop
        line, at = text[at:stop].rstrip("\r"), stop + 1
        line = before + (line.lstrip("\t") if tabs else line)
        if not quoted and (len(line) - len(line.rstrip("\\"))) % 2:
            before = line[:-1]
            continue
        before = ""
        if line == end_word:
            break
        lines.append(line)
    return lines, at


def _is_arithmetic(text, at, end):
    """Whether the parenthesis at `at`, closed at `end`, is the outer one of `((...))`: not of two subshells."""
    return text.startswith("((", at) and _closing(text, at + 1) == end - 1


def _closing_quote(text, at):
    """The index of the double quote that closes the one at `at`."""
    i = at + 1
    while i < len(text) and text[i] != '"':
        if text.startswith("$(", i):
            i = _closing(text, i + 1)
        i += 2 if text[i] == "\\" else 1
    if i >= len(text):
        raise Unclosed(text[at:])
    return i


def _find(text, what, at):
    found = text.find(what, at)
    if found < 0:
        raise Unclosed(text[at:])
    return found


def _closing_tick(text, at):
    i = at + 1
    while i < len(text) and text[i] != "`":
        i += 2 if text[i] == "\\" else 1
    if i >= len(text):
        raise Unclosed(text[at:])
    return i


def _substitutions(text):
    """The commands whose output an expanded text takes: a heredoc's body, an arithmetic, a `${...}`."""
    found, i = [], 0
    while i < len(text):
        if text.startswith("$(", i):
            end = _closing(text, i + 1)
            inside = text[i + 2:end]
            found += _substitutions(inside) if _is_arithmetic(text, i + 1, end) else [inside]
            i = end
        elif text[i] == "`":
            end = _closing_tick(text, i)
            found.append(text[i + 1:end].replace("\\`", "`"))
            i = end
        i += 2 if text[i] == "\\" else 1
    return found


class _Lexer:
    def __init__(self, text, slashes):
        self.text, self.slashes, self.at, self.begin = text, slashes, 0, 0
        self.found, self.heredocs = [], []
        self.word = None  # the pieces of the word being read
        self.quoted = False  # whether some of them were quoted
        self.kind = None  # what the next word is, after a redirection
        self._start()

    def _start(self):
        self.words, self.reads, self.writes, self.inner = [], [], [], []

    def read(self):
        try:
            while self.at < len(self.text):
                self._step(self.text[self.at])
            self._command_ends("")
        except Unclosed:
            rest = self.text[self.begin:]
            self.found.append(Simple([rest], self.reads, self.writes, self.inner, "", False))
        return self.found

    def _step(self, ch):
        joined = JOINED_LINES_RE.match(self.text, self.at)
        if joined:
            self.at = joined.end()
        elif ch in " \t\r":
            self._word_ends()
            self.at += 1
        elif ch == "#" and self.word is None:
            end = self.text.find("\n", self.at)
            self.at = len(self.text) if end < 0 else end
        elif ch == "\n":
            self._command_ends(ch)
            self.at += 1
            self._heredoc_bodies()
        elif ch in "<>" or self.text.startswith("&>", self.at):
            self._redirection()
        elif ch in ";&|":
            separator = next(s for s in SEPARATORS if self.text.startswith(s, self.at))
            self._command_ends(separator)
            self.at += len(separator)
        elif ch in "()":
            self._parenthesis(ch)
        else:
            self._piece(ch, False)

    def _command_ends(self, separator):
        self._word_ends()
        if self.words or self.reads or self.writes or self.inner:
            self.found.append(Simple(self.words, self.reads, self.writes, self.inner, separator, True))
        self._start()
        self.kind, self.begin = None, self.at

    def _word_ends(self):
        if self.word is None:
            return
        word, kind = _settled("".join(self.word)), self.kind
        if kind is None:
            self.words.append(word)
        elif kind == "read":
            self.reads.append(word)
        elif kind == "heredoc":
            self.heredocs.append((plain(word), self.quoted, self.tabs))
        elif kind != "text" and word.casefold() not in DISCARDS \
                and not (kind == "joined" and DESCRIPTOR_RE.fullmatch(word)):
            self.writes.append(word)
        self.word, self.quoted, self.kind = None, False, None

    def _add(self, piece, quoted=False):
        self.word = [*(self.word or []), piece]
        self.quoted = self.quoted or quoted

    def _literal(self, text):
        """`text` as the quotes keep it."""
        self._add((text.replace("\\", "/") if self.slashes else text).translate(LITERAL), True)

    def _redirection(self):
        operator = REDIRECTION_RE.match(self.text, self.at).group(0)
        if operator in "<>" and self.text.startswith("(", self.at + 1):  # <(command) and >(command)
            end = _closing(self.text, self.at + 1)
            self.inner.append(self.text[self.at + 2:end])
            self._add(HIDDEN)
            self.at = end + 1
            return
        if self.word is not None and "".join(self.word).isdigit():
            self.word = None  # 2>
        self._word_ends()
        self.kind, self.tabs = KINDS.get(operator, "write"), operator == "<<-"
        self.at += len(operator)

    def _parenthesis(self, ch):
        if ch == "(" and self.word is None and self.text.startswith("((", self.at):
            end = _closing(self.text, self.at)
            if _is_arithmetic(self.text, self.at, end):
                self.inner += _substitutions(self.text[self.at:end])
                self.at = end + 1
                return
        self._command_ends(ch)
        self.found.append(ch)
        self.at += 1

    def _piece(self, ch, in_quotes):
        """The next piece of a word: what is outside quotes, or inside the double ones."""
        joined = JOINED_LINES_RE.match(self.text, self.at)
        if joined:
            self.at = joined.end()
        elif ch == "\\":
            self._escape(in_quotes)
        elif ch == "$":
            self._dollar(in_quotes)
        elif ch == "`":
            end = _closing_tick(self.text, self.at)
            self.inner.append(self.text[self.at + 1:end].replace("\\`", "`"))
            self._add(HIDDEN)
            self.at = end + 1
        elif in_quotes:
            self._literal(ch)
            self.at += 1
        elif ch == "'":
            end = _find(self.text, "'", self.at + 1)
            self._literal(self.text[self.at + 1:end])
            self.at = end + 1
        elif ch == '"':
            end = _closing_quote(self.text, self.at)
            self._add("", True)
            self.at += 1
            while self.at < end:
                self._piece(self.text[self.at], True)
            self.at = end + 1
        else:
            self._add(ch)
            self.at += 1

    def _escape(self, in_quotes):
        after = self.text[self.at + 1:self.at + 2]
        self.at += 1 + len(after)
        if self.slashes and self.kind != "heredoc" and WINDOWS_NAME_RE.match(after):
            self._add("/" if after == "\\" else "/" + after, True)
        elif in_quotes and after not in tuple('$`"\\'):
            self._literal("\\" + after)
        else:
            self._add((after or "\\").translate(LITERAL), True)

    def _dollar(self, in_quotes):
        text, at = self.text, self.at
        if text.startswith("$(", at):
            end = _closing(text, at + 1)
            self.inner += _substitutions(text[at:end + 1])
            self._add(HIDDEN)
            self.at = end + 1
        elif text.startswith("${", at):
            end = _find(text, "}", at)
            if "$(" in text[at:end] or "`" in text[at:end]:
                start = min(i for i in (text.find("$(", at), text.find("`", at)) if i >= 0)
                end = _find(text, "}", _closing(text, start + 1) if text[start] == "$" else _closing_tick(text, start))
                self.inner += _substitutions(text[at + 2:end])
                self._add(HIDDEN)
            else:
                self._add(text[at:end + 1])
            self.at = end + 1
        elif text.startswith("$'", at) and not in_quotes:
            self._ansi()
        else:
            self._add("" if text.startswith('$"', at) and not in_quotes else "$")
            self.at += 1

    def _ansi(self):
        """$'...', whose escapes the shell reads."""
        end = self.at + 2
        while end < len(self.text) and self.text[end] != "'":
            end += 2 if self.text[end] == "\\" else 1
        if end >= len(self.text):
            raise Unclosed(self.text[self.at:])
        inside = self.text[self.at + 2:end]
        try:
            inside = inside.encode("latin-1", "backslashreplace").decode("unicode_escape")
        except UnicodeDecodeError:
            pass  # it stays as it is written
        self._add(inside.translate(LITERAL), True)
        self.at = end + 1

    def _heredoc_bodies(self):
        """Goes past the bodies of the heredocs of the line that ended. One whose word is not quoted is expanded."""
        for end_word, quoted, tabs in self.heredocs:
            lines, self.at = _heredoc(self.text, self.at, end_word, quoted, tabs)
            if not quoted:
                self.inner += _expanded_body("\n".join(lines))
        self.heredocs, self.begin = [], self.at


def _expanded_body(text):
    try:
        return _substitutions(text)
    except Unclosed:
        return [text]  # read whole, rather than let a command in it go unseen


def _settled(word):
    """The word with the braces, brackets and tildes that expand nothing as literals."""
    if "{" in word and not BRACES_RE.search(word):
        word = re.sub(r"(?<!\$)\{", LITERAL[ord("{")], word)
    if "[" in word and "]" not in word:
        word = word.replace("[", LITERAL[ord("[")])
    return word[:1] + re.sub(r"(?<!=)~", LITERAL[ord("~")], word[1:])

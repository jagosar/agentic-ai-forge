"""The security phase's findings (design 0118, issue 365): the lines that name one, what looks like a secret masked;
what verify says of them; and validate's warning for a scanner that would pass whatever the run writes. Deterministic.
"""
import hashlib
import re

SECRET_LINE_RE = re.compile(r"^\W*(?:finding|secret|match|raw(?: ?result|v2)?)\W*:", re.I)  # detailed output
QUOTED_RE = re.compile(r"""\"[^"]*"\s*:|(["'`])((?:(?!\1).)+)\1""")  # a JSON key, which stays, or a quoted value
OPEN_QUOTE_RE = re.compile(r"""["'`][^"'`]*$""")  # a value that a line's length limit cut
TOKEN_RE = re.compile(r"[\w+/=.-]{20,}")  # a key, a line of a PEM block, a commit
MASK = "***"
LABEL_RE = re.compile(r"^\W*(?:rule ?id|rule|detector ?type|issue|severity|line)\W*:", re.I)
LINE_END_RE = re.compile(r"(?::\d+)+\s*$")  # a fingerprint: path:rule:12
ADVISORY_RE = re.compile(r"\b(?:CVE-\d{4}-\d+|GHSA(?:-\w{4}){3}|RUSTSEC-\d{4}-\d+|GO-\d{4}-\d+|PYSEC-\d{4}-\d+)\b")
NO_ANSWER = (124, 126, 127)  # cut by time, or it could not run
MAX_SHOWN = 10
MAX_EXTENSION = 10  # a longer one is the last part of a token with dots, not a file's
MAX_REPEATS = 200  # as many lines as a scan keeps
ID_CHARS = 8
SETTLE = ("the security phase fails and nobody in this run settled it: fix it or, if it is a false positive, add it to "
          "the scanner's own ignore list")
UNNAMED = "; the command names no finding: run it by hand, and make it print the details"
GIT = "scans what git holds, and a run's code is not committed, nor its new files added"
SILENT = "ends without an error when it finds a secret"
TREE = "gitleaks dir . -v --redact"
FILES = "trufflehog filesystem . --fail"
HOOK = "a script that runs detect-secrets-hook on the files of the working tree"


def _runs(scanner, commands, others):
    """The scanner with one of those subcommands, whatever options come before it, with their values."""
    known = "|".join((*commands, *others))
    options = rf"(?:-\S+\s+(?:(?!(?:{known})(?:\s|$))[^-\s]\S*\s+)?)*"
    return re.compile(rf"(?<![\w-]){scanner}(?:\.exe)?\s+{options}(?:{'|'.join(commands)})(?=\s|$)")


# (the command, unless it matches this too, why the phase would pass whatever the run writes, what to use). Read in the
# scanners' own code and guides; ggshield's could not be read, so nothing is said of it.
BLIND = (
    (_runs("gitleaks", ("git", "detect", "protect"), ("dir", "directory", "file", "stdin")),
     re.compile(r"\s--no-git\b"), GIT, TREE),
    (_runs("trufflehog", ("git", "github", "gitlab"), ("filesystem",)), None, GIT, FILES),
    (_runs("trufflehog", ("filesystem",), ("git", "github", "gitlab")), re.compile(r"\s--fail(?=\s|=|$)"), SILENT,
     FILES),
    (_runs("detect-secrets", ("scan",), ("audit",)), None, SILENT, HOOK),
)


def _is_path(text):
    """Whether it reads as a file's path, absolute or not, or holds an advisory id: what a mask must leave."""
    from verification import FINDING_PATH_RE
    path = text.replace("\\", "/").split(":", 1)[-1] if text[1:2] == ":" else text
    is_file = FINDING_PATH_RE.fullmatch(path.lstrip("./")) and len(path.rsplit(".", 1)[-1]) <= MAX_EXTENSION
    return bool(is_file and not text.startswith("eyJ") or ADVISORY_RE.search(text))  # eyJ: a JSON web token


def masked(lines):
    """The lines without those that print the secret itself, and with quoted values and long mixed tokens masked, but
    for paths and advisory ids. A short secret with no quotes is not recognised: the scanner's own option redacts it."""
    from verification import MAX_TAIL_LINE

    def quoted(m):
        return m.group(0) if not m.group(1) or _is_path(m.group(2)) else f"{m.group(1)}{MASK}{m.group(1)}"

    def token(m):
        text = m.group(0)
        return MASK if re.search(r"\d", text) and re.search(r"[A-Za-z]", text) and not _is_path(text) else text
    def clean(line):
        said = TOKEN_RE.sub(token, QUOTED_RE.sub(quoted, line))
        return said if len(line) < MAX_TAIL_LINE else OPEN_QUOTE_RE.sub(MASK, said)
    return [clean(x) for x in map(str, lines) if not SECRET_LINE_RE.match(x)]


def _names_one(line):
    from verification import FINDING_PATH_RE
    return bool(FINDING_PATH_RE.search(line) or ADVISORY_RE.search(line))


def failing(lines):
    """The finding lines, those that name a file or an advisory id, normalised and without their position: a finding
    that moved is the same one. A line that repeats is counted (`x`, `x #2`): one more of the same kind in the same
    file is a new finding. Sorted."""
    from verification import POSITION_RE, normal_failure
    seen, out = {}, []
    for line in masked(lines):
        text = normal_failure(LINE_END_RE.sub("", POSITION_RE.sub(r"\1", line))) if _names_one(line) else ""
        if text:
            seen[text] = seen.get(text, 0) + 1
            out.append(text if seen[text] == 1 else f"{text} #{seen[text]}")
    return sorted(out)


def is_new(line, new):
    """Whether a line is of one of the new findings: every repeat of it, since the count does not say which."""
    return any(n == text or n.startswith(text + " #") for text in failing([line]) for n in new)


def known(name, failures, counted):
    """A baseline's failures as they are read now: as they are, but for the security phase of an earlier version, which
    kept a fingerprint's line and counted no repeats (counted False): then every repeat of a known one is known."""
    if name != "security" or failures is None or counted:
        return failures
    return [y for x in failing(failures) for y in (x, *(f"{x} #{n}" for n in range(2, MAX_REPEATS + 1)))]


def found(phases, scans):
    """{"security": {"item", "ids"}} for verify's output: the pending item of a security phase that blocks, and a short
    digest of each finding line. {} when it does not block or gave no answer."""
    phase = next((p for p in phases if p.get("name") == "security"), {})
    if phase.get("status") not in ("regression", "fails") or phase.get("timed_out") or phase.get("exit") in NO_ANSWER:
        return {}
    scan = scans.get("security") or []
    new = phase.get("new_failures")
    lines = failing(scan)
    shown = [x.strip() for x in scan if _names_one(x) or (not new and LABEL_RE.match(x))][:MAX_SHOWN]
    item = {"type": "security finding", "severity": "high", "source": "verification",
            "problem": SETTLE + ("" if lines else UNNAMED), "findings": shown}
    ids = [hashlib.sha256(x.encode("utf-8")).hexdigest()[:ID_CHARS] for x in lines]
    return {"security": {"item": item, "ids": ids}}


def blind(command):
    """(why, what to use) for a secret scanner's command that would pass whatever the run writes, or None."""
    text = command if isinstance(command, str) else ""
    return next(((why, use) for rx, but, why, use in BLIND if rx.search(text) and not (but and but.search(text))), None)


def blind_warnings(manifest):
    """One warning for each verify command that runs a secret scanner in a way that cannot fail."""
    verify = manifest.get("verify") if isinstance(manifest.get("verify"), dict) else {}
    return [f"verify.{name} (`{command}`) {said[0]}: the phase passes whatever the run writes; use one that reads the "
            f"working tree and fails on a finding, such as `{said[1]}`"
            for name, command in verify.items() for said in [blind(command)] if said]

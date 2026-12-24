"""The security phase's findings (design 0118, issue 365): the lines that name one, what looks like a secret masked;
what verify says of them; and validate's warning for a scanner that would pass whatever the run writes. Deterministic.
"""
import hashlib
import re
from collections import Counter

SECRET_LINE_RE = re.compile(r"^\W*(?:finding|secret|match|raw(?: ?result|v2)?)\W*:", re.I)  # detailed output
# A JSON key, which stays; or a quoted value, an escaped quote inside it included. The ' of "don't" opens nothing, that
# of a prefixed literal (b'x') does. The branches of a value exclude each other, or a cut one is read again and again.
OPENS = r"""(?:(?<!\w)[bBrRuUfF]{1,2}(?=')|(?<!\w)(?=')|(?=["`]))"""
QUOTED_RE = re.compile(r'''(?P<key>"(?:\\.|[^"\\])*"\s*:)|(?P<pre>''' + OPENS +
                       r''')(?P<mark>["'`])(?P<value>(?:\\.|(?!(?P=mark))[^\\])+)(?P=mark)''')
OPEN_RE = re.compile(QUOTED_RE.pattern + r"|(?P<cut>" + OPENS + r"""["'`].*$)""")  # or one a line's length limit cut
TOKEN_RE = re.compile(r"[\w+/=.-]{20,}")  # a key, a line of a PEM block, a commit
MASK = "***"
LABEL_RE = re.compile(r"^\W*(?:rule ?id|rule|detector ?type|issue|severity|line)\W*:", re.I)
LINE_END_RE = re.compile(r"(?::\d+)+\s*$")  # a fingerprint: path:rule:12
ADVISORY_RE = re.compile(r"\b(?:CVE-\d{4}-\d+|GHSA(?:-\w{4}){3}|RUSTSEC-\d{4}-\d+|GO-\d{4}-\d+|PYSEC-\d{4}-\d+)\b")
NO_ANSWER = (124, 126, 127)  # cut by time, or it could not run
MAX_SHOWN = 20
MAX_CHARS = 200  # of a finding line shown
MAX_EXTENSION = 10  # a longer one is the last part of a token with dots, not a file's
MAX_REPEATS = 200  # as many lines as a scan keeps
ID_CHARS = 8
MODULE_RE = re.compile(r"(?:[a-z0-9-]+\.)+[a-z]{2,}(?:/[\w.@-]{1,19})+")  # github.com/owner/repo/v4
PLACE_RE = re.compile(r"([\w./@+-]+):\d")  # services/Dockerfile:12
NAMED_RE = re.compile(r"^\W*(?:file|location|path|fingerprint)\W*:\s*\S|(?:^|[\s/])\.[A-Za-z][\w.-]*:", re.I)  # .env:12
MARK_RE = re.compile(r"(?i)\bgitleaks:allow\b|\btrufflehog:ignore\b|\bpragma:\s*(?:allow|white)list\b|\bnosec\b|"
                     r"\bnosem(?:grep)?\b|\b(?:trivy|tfsec):ignore\b|\bcheckov:skip\b|\bnolint:[\w,]*gosec\b|"
                     r"\bNOSONAR\b|\bnoqa:[\w, ]*\bS\d{3}\b")
COMMENT_RE = re.compile(r"^(?:#|//|/\*|--|<!--|;|\*|%)")
IGNORE_LISTS = (".gitleaksignore", ".trivyignore", ".trivyignore.yaml", ".semgrepignore", ".secrets.baseline")
PROSE = (".md", ".rst", ".adoc")  # they may name a mark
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
    """Whether it reads as a file's path or a module's, absolute or not, with a position or not, or holds an advisory
    id: what a mask must leave."""
    import path_forms
    from verification import FINDING_PATH_RE
    if ADVISORY_RE.search(text):
        return True
    path = text.replace("\\", "/")
    path = LINE_END_RE.sub("", path.split(":", 1)[-1] if path[1:2] == ":" else path).rstrip(".")
    path = re.sub(r"^(?:file|filename|path|location)=", "", path, flags=re.I)
    path = path[2:] if path.startswith("./") else path
    is_file = FINDING_PATH_RE.fullmatch(path.lstrip("/")) and len(path.rsplit(".", 1)[-1]) <= MAX_EXTENSION
    return bool(is_file and not path.startswith("eyJ") or MODULE_RE.fullmatch(path)  # eyJ: a JSON web token
                or path in path_forms.repo_files())


def _mask_quoted(m):
    said = m.groupdict()
    if said["key"] or said["value"] and _is_path(said["value"]):
        return m.group(0)
    return f"{said['pre']}{said['mark']}{MASK}{said['mark']}" if said["value"] else MASK


def _mask_token(m):
    text = m.group(0)
    return MASK if re.search(r"\d", text) and re.search(r"[A-Za-z]", text) and not _is_path(text) else text


def masked(lines, cut=False):
    """The lines without those that print the secret itself, and with quoted values and long mixed tokens masked, but
    for paths and advisory ids. cut: long lines lost their end, so a value there may have no closing quote. A short
    secret with no quotes is not recognised: the scanner's own option redacts it."""
    from verification import MAX_TAIL_LINE

    def clean(line):
        quotes = OPEN_RE if cut and len(line) >= MAX_TAIL_LINE else QUOTED_RE
        return TOKEN_RE.sub(_mask_token, quotes.sub(_mask_quoted, line))
    return [clean(x) for x in map(str, lines) if not SECRET_LINE_RE.match(x)]


def _names_one(line):
    from verification import FINDING_PATH_RE
    import path_forms
    if FINDING_PATH_RE.search(line) or ADVISORY_RE.search(line) or NAMED_RE.search(line):
        return True
    return any(re.sub(r"^\./", "", m.group(1)) in path_forms.repo_files() for m in PLACE_RE.finditer(line))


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


def _id(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:ID_CHARS]


def found(manifest, phases, scans, suspects):
    """{"security": {"item", "ids", "by"}} for verify's output: the pending item of a security phase that blocks, a
    short digest of each finding line, and those of each package. {} when it does not block or gave no answer."""
    from verification import attribute
    phase = next((p for p in phases if p.get("name") == "security"), {})
    if phase.get("status") not in ("regression", "fails") or phase.get("timed_out") or phase.get("exit") in NO_ANSWER:
        return {}
    scan, new, by = scans.get("security") or [], phase.get("new_failures"), {}
    lines = failing(scan)
    for line in lines:
        for wp in attribute(manifest, [line], by_criteria=False):
            by.setdefault(wp, []).append(_id(line))
    for wp in (w for w, s in suspects.items() if "security" in s["phases"] and w not in by):
        by[wp] = [_id(f"{wp}: {len(scan)} lines")]  # its lines have no form of a finding: they are still its own
        lines.append(f"{wp}: {len(scan)} lines")
    shown = [x.strip()[:MAX_CHARS] for x in scan if _names_one(x) or (not new and LABEL_RE.match(x))]
    more = len(shown) - MAX_SHOWN
    problem = SETTLE + ("" if lines else UNNAMED) + (f"; {more} more lines are not shown: run the command by hand"
                                                     if more > 0 else "")
    item = {"type": "security finding", "severity": "high", "source": "verification", "problem": problem,
            "findings": shown[:MAX_SHOWN]}
    return {"security": {"item": item, "ids": [_id(x) for x in lines], "by": by}}


def _in_head(line):
    """Whether code of HEAD has that whole line, whatever its indentation: code that moves takes its mark along. Never
    a line that is only a comment, whose mark is for the next one."""
    import subprocess

    from core import ROOT
    if COMMENT_RE.match(line):
        return False
    try:
        r = subprocess.run(["git", "grep", "-hF", "-e", line, "HEAD", "--", *(f":!*{x}" for x in PROSE)], cwd=ROOT,
                           capture_output=True)
    except OSError:
        return False
    return line in (x.strip() for x in r.stdout.decode("utf-8", "replace").splitlines())


def silenced(path, old, new):
    """What a change adds to silence a security scanner: a mark, in any file but prose, or an entry of its ignore list.
    Whoever wrote the line is not the judge of its finding."""
    before = Counter(x.strip() for x in (old or "").splitlines())
    added = [x for x in Counter(map(str.strip, new.splitlines())) - before if x]
    if path.rsplit("/", 1)[-1] in IGNORE_LISTS:
        return ["an entry in a security scanner's ignore list"] if added else []
    if path.endswith(PROSE) or len(MARK_RE.findall(new)) <= len(MARK_RE.findall(old or "")):
        return []
    marks = [x for x in added if MARK_RE.search(x)]
    return [] if all(map(_in_head, marks)) else ["a mark that silences a security scanner"]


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

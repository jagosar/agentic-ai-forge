"""The security phase's findings (design 0118, issue 365): only the facts of a scanner's output are kept (a file, its
position, a rule, an advisory), never its text, which may print the secret; what verify says of them; what silences a
scanner; and validate's warning for one that would pass whatever the run writes. Deterministic.
"""
import difflib
import hashlib
import re
from collections import Counter

ADVISORY_RE = re.compile(r"\b(?:CVE-\d{4}-\d+|GHSA(?:-\w{4}){3}|RUSTSEC-\d{4}-\d+|GO-\d{4}-\d+|PYSEC-\d{4}-\d+)\b")
SECRET_LINE_RE = re.compile(r"^\W*(?:finding|secret|match|raw(?: ?result|v2)?)\W*:", re.I)  # detailed output prints it
UNKNOWN_RE = re.compile(r"file\?[0-9a-f]{8}")  # what _name keeps of a file it does not know
WORD_RE = re.compile(UNKNOWN_RE.pattern + r"|(?<![\w./@+-])/?[\w.@+-]+(?:/[\w.@+-]+)*")
FILE_RE = re.compile(r"/?[\w.@+-]+(?:/[\w.@+-]+)*\.[A-Za-z]\w*")
POSITION_RE = re.compile(r":(\d+)(?::\d+)?(?!\w)|\((\d+)(?:,\d+)?\)|\", line (\d+)")
CODE = r"[A-Z]{1,4}\d{2,5}|[A-Z]{2,5}(?:[-_][A-Z]{2,8}){0,2}[-_]\d{1,5}"  # B602, G404, CKV_AWS_20
FINGERPRINT_RE = re.compile(r":([A-Za-z][\w.-]{1,60}):\d+\s*$")  # path:generic-api-key:12, and what may precede it
BEFORE_RE = re.compile(r"\W*(?:fingerprint\W+)?(?:[0-9a-f]{40}:)?", re.I)
DIGEST_RE = re.compile(r" ~([0-9a-f]{4})$")  # what facts adds, of the line's words: two findings never read as one
CHANGES_RE = re.compile(r"(?<!\w)L?\d\w*|\W+")  # a position, a date, a count: a finding that moved is the same
SIMPLE_RE = re.compile(r"[\w./@+-]+")
LABELLED_RE = re.compile(r"""\b(?:rule(?:[ _-]?id)?|check[ _-]?id|detector[ _-]?type)["']?\s*[:=]\s*["']?"""
                         r"""([A-Za-z][\w.-]{1,60})""", re.I)
BRACKETED_RE = re.compile(r"\[([A-Z]{1,4}\d{2,5})\b")
AFTER_RE = re.compile(rf"[\s:\])-]*(?:(?:error|warning)\b[\s:]*)?({CODE})(?![\w.-])")  # after a file
LINE_RE = re.compile(r"^\W*(?:start)?line\W*[:=]\W*(\d+)\W*$", re.I)
NO_ANSWER = (124, 126, 127)  # cut by time, or it could not run
MAX_SHOWN = 20
ID_CHARS = 8
LINE_CHARS = 4  # enough to tell findings apart, and too few to confirm a guess of the secret
SAME_CODE = 0.6  # how alike two lines are for one to be the other edited
MARK_RE = re.compile(r"(?i)\bgitleaks:allow\b|\btrufflehog:ignore\b|\bpragma:\s*(?:allow|white)list\b|\bnosec\b|"
                     r"\bnosem(?:grep)?\b|\b(?:trivy|tfsec):ignore\b|\bcheckov:skip\b|\bNOSONAR\b|"
                     r"\bnolint\b(?!:)|\bnolint:[\w,\s-]*\b(?:all|gosec)\b|\bnoqa\b(?!:)|\bnoqa:[\w, ]*\bS\d{3}\b")
IGNORE_LISTS = (".gitleaksignore", ".trivyignore", ".trivyignore.yaml", ".semgrepignore", ".secrets.baseline")
PROSE = (".md", ".rst", ".adoc")  # they may name a mark
SETTLE = ("the security phase fails and nobody in this run settled it: fix it or, if it is a false positive, add it to "
          "the scanner's own ignore list")
UNNAMED = "; the command names no file, rule or advisory: run it by hand, and make it print the details"
GIT = "scans what git holds, and a run's code is not committed, nor its new files added"
SILENT = "ends without an error when it finds a secret"
TREE = "gitleaks dir src -v --redact"
FILES = "trufflehog filesystem src --fail"
RECORD = ("reads the whole repository, .claude/state included, where the flow keeps diffs with the lines that a fix "
          "removed, unless its configuration leaves that folder out")
LEFT_OUT_RE = re.compile(r"\.claude(?:[\\/]+)?(?:state|['\"$)])")
HOOK = "a script that runs detect-secrets-hook on the files of the working tree"


def _runs(scanner, commands, others):
    """The scanner with one of those subcommands, whatever options come before it, with their values."""
    known = "|".join((*commands, *others))
    options = rf"(?:-\S+\s+(?:(?!(?:{known})(?:\s|$))[^-\s]\S*\s+)?)*"
    return re.compile(rf"(?<![\w-]){scanner}(?:\.exe)?\s+{options}(?:{'|'.join(commands)})(?=\s|$)")


def _whole_tree(scanner, commands):
    """The scanner on the repository's root: `.` or `./` as a word of its own."""
    return re.compile(rf"(?<![\w-]){scanner}(?:\.exe)?\s(?:.*\s)?(?:{commands})(?:\s.*)?\s\./?(?=\s|$)")


# (the command, unless it matches this too, why the phase would pass whatever the run writes, what to use). Read in the
# scanners' own code and guides; ggshield's could not be read, so nothing is said of it.
BLIND = (
    (_runs("gitleaks", ("git", "detect", "protect"), ("dir", "directory", "file", "stdin")),
     re.compile(r"\s--no-git\b"), GIT, TREE),
    (_runs("trufflehog", ("git", "github", "gitlab"), ("filesystem",)), None, GIT, FILES),
    (_runs("trufflehog", ("filesystem",), ("git", "github", "gitlab")), re.compile(r"\s--fail(?=\s|=|$)"), SILENT,
     FILES),
    (_runs("detect-secrets", ("scan",), ("audit",)), None, SILENT, HOOK),
    (_whole_tree("gitleaks", "dir|directory|detect"), None, RECORD, TREE),
    (_whole_tree("trufflehog", "filesystem"), re.compile(r"\s(?:-x|--exclude-paths)(?=\s|=)"), RECORD, FILES),
    (re.compile(r"(?<![\w-])gitleaks(?:\.exe)?\s(?:.*\s)?(?:dir|directory)(?:\s+[^-\s&|;<>\d]\S*){2}"), None, RECORD,
     TREE),
)


def _known_files():
    """(the repository's files, their names, what the plan owns, the paths no plain word holds, such as
    `app/[slug]/page.tsx`): what the output may name."""
    import path_forms
    from core import ManifestError, load_manifest
    files = set(path_forms.repo_files())
    try:
        owned = path_forms.owned(load_manifest())
    except (ManifestError, OSError, SystemExit):  # facts are read without a plan too
        owned = []
    odd = sorted((f for f in files | {o for o in owned if not o.endswith("/")} if not SIMPLE_RE.fullmatch(f)), key=len,
                 reverse=True)
    return files, {f.rsplit("/", 1)[-1] for f in files}, owned, odd


def _name(word, known_files):
    """What to keep of a word: a file's path or name as it is; of one that only looks like a file, a digest, so that it
    counts and says nothing; None for any other."""
    from core import owns
    files, names, owned, _ = known_files
    if word in files or word in names or FILE_RE.fullmatch(word) and any(owns(o, word) for o in owned):
        return word
    return f"file?{_id(word)}" if FILE_RE.fullmatch(word) else None


def _fact(line, known_files):
    """(the finding, the fact) of a line: its files, rules and advisories, with a digest of the line, and nothing else
    of it. The finding has no position, and is "" when the line names no file or advisory."""
    import path_forms
    if SECRET_LINE_RE.match(line):
        return "", ""
    said = DIGEST_RE.search(line)
    line = path_forms.whole(DIGEST_RE.sub("", line))
    digest = said.group(1) if said else _id(" ".join(CHANGES_RE.sub(" ", line).split()))[:LINE_CHARS]
    plain, placed = [], []

    def add(text, place=""):
        if text not in plain:
            plain.append(text)
            placed.append(text + place)

    def name_file(name, start, end):
        at = POSITION_RE.match(line, end)
        rule = AFTER_RE.match(line, at.end() if at else end)
        whole = not at and not UNKNOWN_RE.fullmatch(name) and BEFORE_RE.fullmatch(line[:start])
        mark = FINGERPRINT_RE.match(line, end) if whole else None
        place = next((g for g in at.groups() if g), "") if at else mark and line[mark.end(1) + 1:].strip()
        add(name, f":{place}" if place else "")
        for m in (rule, mark):
            if m:
                add(f"rule={m.group(1)}")
    for path in (o for o in known_files[3] if o in line):
        name_file(path, line.index(path), line.index(path) + len(path))
        line = line.replace(path, " " * len(path))
    for m in WORD_RE.finditer(line):
        word = m.group(0).rstrip(".")
        name = word if UNKNOWN_RE.fullmatch(word) else _name(word, known_files)
        if name is not None:
            name_file(name, m.start(), m.start() + len(word))
    for m in (*LABELLED_RE.finditer(line), *BRACKETED_RE.finditer(line)):
        add(f"rule={m.group(1)}")
    for m in ADVISORY_RE.finditer(line):
        add(m.group(0))
    if any(not x.startswith("rule=") for x in plain):
        return " ".join([*plain, f"~{digest}"]), " ".join([*placed, f"~{digest}"])
    only = LINE_RE.match(line)
    return "", " ".join(placed) or (f"line={only.group(1)}" if only else "")


def facts(lines):
    """The lines of a scanner's output reduced to what they name, with positions; a line that names nothing goes."""
    known_files = _known_files()
    return [x for x in (_fact(str(line), known_files)[1] for line in lines) if x]


def environment(line):
    """The words of a line that say the environment failed, or None. `errno.EACCES` or 'EACCES' is code it shows."""
    from verification import ENVIRONMENT_RE
    return next((m.group(0) for m in ENVIRONMENT_RE.finditer(str(line)) if line[:m.start()][-1:] not in tuple(".'\"`")),
                None)


def failing(lines):
    """The findings: the lines that name a file or an advisory, without their position, so one that moved is the same.
    A line that repeats is counted (`x`, `x #2`): one more of the same kind in the same file is a new one. Sorted."""
    known_files, seen, out = _known_files(), Counter(), []
    for line in lines:
        text = _fact(str(line), known_files)[0]
        if text:
            seen[text] += 1
            out.append(text if seen[text] == 1 else f"{text} #{seen[text]}")
    return sorted(out)


def is_new(line, new):
    """Whether a line is of one of the new findings: every repeat of it, since the count does not say which."""
    return any(n == text or n.startswith(text + " #") for text in failing([line]) for n in new)


def known(name, failures, counted, found):
    """A baseline's failures as they are read now: as they are, but for the security phase of an earlier version, which
    kept the tool's text without its position (counted False): then what names the same as a known one is known."""
    if name != "security" or failures is None or counted:
        return failures
    old = {x.split(" ~")[0] for x in failing(failures)}
    return [x for x in found if x.split(" ~")[0] in old]


def _id(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:ID_CHARS]


def found(manifest, phases, scans):
    """{"security": {"item", "ids", "by"}} for verify's output: the pending item of a security phase that blocks, a
    short digest of each finding, and those of each package. {} when it does not block or gave no answer."""
    from verification import attribute
    phase = next((p for p in phases if p.get("name") == "security"), {})
    if phase.get("status") not in ("regression", "fails") or phase.get("timed_out") or phase.get("exit") in NO_ANSWER:
        return {}
    scan, by = scans.get("security") or [], {}
    lines = failing(scan)
    for line in lines:
        for wp in attribute(manifest, [line], by_criteria=False):
            by.setdefault(wp, []).append(_id(line))
    more = len(scan) - MAX_SHOWN
    problem = SETTLE + ("" if lines else UNNAMED) + (f"; {more} more lines are not shown: run the command by hand"
                                                     if more > 0 else "")
    item = {"type": "security finding", "severity": "high", "source": "verification", "problem": problem,
            "findings": scan[:MAX_SHOWN]}
    return {"security": {"item": item, "ids": [_id(x) for x in lines], "by": by}}


def _in_head(line):
    """Whether code of HEAD has that whole line, whatever its indentation: code that moves takes its mark along."""
    import subprocess

    from core import ROOT
    asked = ["git", "grep", "-hF", "--no-line-number", "--no-column", "--no-color", "-e", line, "HEAD", "--"]
    try:
        r = subprocess.run([*asked, *(f":!*{x}" for x in PROSE)], cwd=ROOT, capture_output=True)
    except OSError:
        return False
    return line in (x.strip() for x in r.stdout.decode("utf-8", "replace").splitlines())


def _code(line):
    """What a marked line has before its mark: "" for a comment alone, whose mark is for the next line. Code has a
    word, or closes what an earlier line opened, a long string included."""
    code = line[:MARK_RE.search(line).start()]
    return code if re.search(r"[\w)\]}]|\"{3}|'{3}", code) else ""


def silenced(path, old, new):
    """What a change adds to silence a security scanner: a mark, in any file but prose, or an entry of its ignore list.
    Whoever wrote the line is not the judge of its finding. A marked line of code may move, or be edited."""
    before, after = (Counter(x.strip() for x in (text or "").splitlines()) for text in (old, new))
    added, gone = [x for x in after - before if x], [x for x in before - after if x]
    if path.rsplit("/", 1)[-1] in IGNORE_LISTS:
        return ["an entry in a security scanner's ignore list"] if added else []
    if path.endswith(PROSE):
        return []
    edited = [c for c in (_code(x) for x in gone if MARK_RE.search(x)) if c]

    def allowed(line):
        code = _code(line)
        return bool(code) and (_in_head(line) or any(difflib.SequenceMatcher(None, c, code).ratio() >= SAME_CODE
                                                     for c in edited))
    return [] if all(allowed(x) for x in added if MARK_RE.search(x)) else ["a mark that silences a security scanner"]


def blind(command):
    """(why, what to use) for a secret scanner's command that would pass whatever the run writes, or None."""
    text = command if isinstance(command, str) else ""
    said = next(((why, use) for rx, but, why, use in BLIND if rx.search(text) and not (but and but.search(text))), None)
    return None if said == (RECORD, TREE) and _left_out(text) else said


def _left_out(command):
    """Whether the configuration that gitleaks reads names .claude or its state: a person left them out of the scan."""
    from core import CONFIG_OPTION_RE, ROOT
    named = CONFIG_OPTION_RE.search(command)
    try:
        text = (ROOT / (named.group(1) if named else ".gitleaks.toml")).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    return any(LEFT_OUT_RE.search(x) for x in text.splitlines() if not x.lstrip().startswith("#"))


def blind_warnings(manifest):
    """One warning for each verify command that runs a secret scanner in a way that cannot fail."""
    verify = manifest.get("verify") if isinstance(manifest.get("verify"), dict) else {}
    return [f"verify.{name} (`{command}`) {said[0]}: its result does not say how the run's code is; use one "
            f"that reads the folders of the code in the working tree and fails on a finding, such as `{said[1]}`"
            for name, command in verify.items() for said in [blind(command)] if said]

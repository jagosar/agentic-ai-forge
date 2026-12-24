"""The security phase's findings (design 0118, issue 365): the lines that name one, never the secret itself; what verify
says of them; and validate's warning for a scanner that reads git, where a run's code is not yet. Deterministic.
"""
import re

SECRET_RE = re.compile(r"^\s*(?:Finding|Secret|Match)\s*:", re.I)  # the lines of detailed output that hold it
LABEL_RE = re.compile(r"^\W*(?:rule ?id|rule|issue|severity|line)\s*:", re.I)
LINE_END_RE = re.compile(r":\d+\s*$")  # a fingerprint: path:rule:12
NO_ANSWER = (124, 126, 127)  # cut by time, or it could not run
ADVISORY_RE = re.compile(r"\b(?:CVE-\d{4}-\d+|GHSA(?:-\w{4}){3}|RUSTSEC-\d{4}-\d+|GO-\d{4}-\d+|PYSEC-\d{4}-\d+)\b")
MAX_SHOWN = 10
MAX_LINES = 50
SETTLE = ("the security phase fails and nobody in this run settled it: fix it or, if it is a false positive, add it to "
          "the scanner's own ignore list")
UNNAMED = "; the command names no finding: run it by hand, and make it print the details"
# (scanner, the command reads git, unless it matches this too, what reads the working tree)
READS_GIT = (
    (re.compile(r"\bgitleaks(?:\.exe)?\s+(?:-\S+\s+)*(?:git|detect|protect)(?=\s|$)"), re.compile(r"\s--no-git\b"),
     "gitleaks dir . -v --redact"),
    (re.compile(r"\btrufflehog(?:\.exe)?\s+(?:-\S+\s+)*(?:git|github|gitlab)(?=\s|$)"), None,
     "trufflehog filesystem ."),
    (re.compile(r"\bdetect-secrets\s+(?:-\S+\s+)*scan(?=\s|$)"), re.compile(r"\s--all-files\b"),
     "detect-secrets scan --all-files"),
    (re.compile(r"\bggshield\s+(?:-\S+\s+)*secret\s+scan\s+(?:-\S+\s+)*(?:repo|commit-range|pre-commit|pre-push|ci)"
                r"(?=\s|$)"), None, "ggshield secret scan path -r ."),
)


def without_secrets(result):
    """run_logged's result with the lines that print the secret itself taken out of tail and scan."""
    kept = {k: [x for x in result.get(k) or [] if not SECRET_RE.match(str(x))] for k in ("tail", "scan")}
    return dict(result, **kept)


def _names_one(line):
    from verification import FINDING_PATH_RE
    return not SECRET_RE.match(line) and bool(FINDING_PATH_RE.search(line) or ADVISORY_RE.search(line))


def failing(lines):
    """The finding lines, those that name a file or an advisory id, normalised and without their position: a finding
    that moved is the same one. A line that repeats is counted (`x`, `x #2`): one more of the same kind in the same
    file is a new finding. Sorted."""
    from verification import POSITION_RE, normal_failure
    seen, out = {}, []
    for line in lines:
        text = normal_failure(LINE_END_RE.sub("", POSITION_RE.sub(r"\1", line))) if _names_one(line) else ""
        if text:
            seen[text] = seen.get(text, 0) + 1
            out.append(text if seen[text] == 1 else f"{text} #{seen[text]}")
    return sorted(out)


def is_new(line, new):
    """Whether a line is of one of the new findings: every repeat of it, since the count does not say which."""
    return any(n == text or n.startswith(text + " #") for text in failing([line]) for n in new)


def known(name, failures):
    """A baseline's failures as they are read now: one of an earlier version kept a fingerprint's line."""
    return failing(failures) if name == "security" and failures is not None else failures


def found(phases, scans):
    """{"security": {"item", "lines"}} for verify's output: the pending item of a security phase that blocks, and its
    finding lines. {} when it does not block or gave no answer."""
    phase = next((p for p in phases if p.get("name") == "security"), {})
    if phase.get("status") not in ("regression", "fails") or phase.get("timed_out") or phase.get("exit") in NO_ANSWER:
        return {}
    scan = scans.get("security") or []
    new = phase.get("new_failures")
    lines = failing(scan)
    shown = [x.strip() for x in scan if _names_one(x) or (not new and LABEL_RE.match(x))][:MAX_SHOWN]
    if len(lines) > MAX_LINES:
        lines = [*lines[:MAX_LINES], f"{len(lines)} findings"]
    item = {"type": "security finding", "severity": "high", "source": "verification",
            "problem": SETTLE + ("" if lines else UNNAMED), "findings": shown}
    return {"security": {"item": item, "lines": lines}}


def reads_git(command):
    """The command to use instead of one that scans what git holds, or None."""
    text = command if isinstance(command, str) else ""
    return next((use for rx, but, use in READS_GIT if rx.search(text) and not (but and but.search(text))), None)


def git_only_warnings(manifest):
    """One warning for each verify command that runs a secret scanner over what git holds."""
    verify = manifest.get("verify") if isinstance(manifest.get("verify"), dict) else {}
    return [f"verify.{name} (`{command}`) scans what git holds, and a run's code is not committed, nor its new files "
            f"added: the scan passes without reading them; use a command that reads the working tree, such as `{use}`"
            for name, command in verify.items() for use in [reads_git(command)] if use]

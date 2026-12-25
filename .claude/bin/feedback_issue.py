"""The feedback report as a public issue (design 0102, issue 245): its rounded form, the link the person opens and
submits, when to offer it, and the check of an issue that says it is one. No model, and no request to the network: the
person sends it, with their own account.
"""
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

from core import CONFIG, STATE
from feedback import (
    ACTED, CODES, ENGINES, PENDING, PHASES, RESULTS, STAGES, SYSTEMS, STACK_SIGNALS, _dict, _number, last_report)
from run_history import STOP_CLASSES
from stop_reasons import ABOUT, CLOSE, LOST, SAID

REPOSITORY = "jagosar/agentic-ai-forge"
ISSUES = f"https://github.com/{REPOSITORY}/issues/new"
TEMPLATE = "field-report.yml"
URL_MAX = 7500  # encoded; what VS Code uses for the same purpose
BODY_MAX = 65536
CHOICE = STATE / "feedback-choice.json"
DAYS_BETWEEN = 7
OFFERS_KEPT = 50
NONE = "none"
COMMAND = "python3 .claude/bin/agentic.py feedback"
NOT_A_STOP = (None, "open-items")

VERSION_RE = re.compile(r"[0-9]{1,4}(\.[0-9]{1,4}){1,2}")
HEADING = "### Report"
# (first value of the range, its text), from the highest
COUNTS = ((8, "8+"), (4, "4-7"), (2, "2-3"), (1, "1"), (0, "0"))
FIXES = ((3, "3+"), (2, "2"), (1, "1"), (0, "0"))
CALLS = ((100, "100+"), (30, "30-99"), (10, "10-29"), (1, "1-9"), (0, "0"))
MINUTES = ((180, "180+"), (60, "60-179"), (30, "30-59"), (5, "5-29"), (0, "<5"))
TOKENS = ((10_000_000, "10M+"), (2_000_000, "2M-9.9M"), (500_000, "500k-1.9M"), (100_000, "100k-499k"), (0, "<100k"))


def _one(words):
    return lambda text: text == NONE or text in words


def _many(words):
    """A list of known words, sorted and with no repeats, joined with ", "."""
    def check(text):
        found = text.split(", ")
        return text == NONE or (all(w in words for w in found) and found == sorted(set(found)))
    return check


def _is_version(text):
    return text in ("dev", "other") or bool(VERSION_RE.fullmatch(text))


def _is_kind(text):
    """[stage/]code[/phase+phase], as feedback._kind writes it."""
    parts = text.split("/")
    if text == NONE:
        return True
    code = 1 if len(parts) > 1 and parts[0] in (*STAGES, "other") and parts[1] in CODES else 0  # budget is both
    if parts[code] not in CODES or len(parts) > code + 2:
        return False
    phases = parts[code + 1].split("+") if len(parts) == code + 2 else []
    return all(p in (*PHASES, "other") for p in phases) and phases == sorted(set(phases))


def _texts(ranges):
    return _one([text for _, text in ranges])


FIELDS = {
    "schema": lambda text: text == "1", "flow_version": _is_version, "engine": _one((*ENGINES, "other")),
    "os": _one((*SYSTEMS.values(), "other")), "stack": _many((*STACK_SIGNALS, "other")),
    "result": _one((*RESULTS, "other")), "stage": _one((*STAGES, "other")),
    "stop_class": _one((*STOP_CLASSES, "other")),
    "stop_code": _one(CODES), "kind": _is_kind, "previous": _one((*RESULTS, "unfinished", "other")),
    "previous_stop": _one((*CODES, "other")), "same_plan": _one(("yes", "no")), "packages": _texts(COUNTS),
    "waves": _texts(COUNTS), "fix_cycles": _texts(FIXES), "agent_calls": _texts(CALLS), "minutes": _texts(MINUTES),
    "tokens": _texts(TOKENS), "acted": _many((*ACTED, "gate_denials")), "pending": _many((*PENDING, "other")),
    "blocked": _many([f"{said}/{about}" for said in SAID for about in ABOUT]), "close": _many(CLOSE),
    "lost": _one(LOST),
}
ADDED = ("blocked", "close", "lost")  # design 0122: the last ones; an issue of an earlier version has none of them


def _good(key, value):
    """The value as text when it is good for that key, else "none"."""
    return value if isinstance(value, str) and FIELDS[key](value) else NONE


def _range(value, ranges):
    number = _number(value)
    return NONE if number is None else next((text for first, text in ranges if number >= first), NONE)


def _joined(words):
    return ", ".join(sorted(set(words))) or NONE


def _tokens(report):
    rows = report.get("tokens")
    if not isinstance(rows, dict):
        return None
    return sum(_number(_dict(row).get(name)) or 0 for row in rows.values() for name in ("input", "output"))


def _pairs(blocked):
    """"said/about" of each reason a package was not done."""
    return [f"{said}/{about}" for said, row in _dict(blocked).items() for about in _dict(row)]


def public(report):
    """{key: text} of a report: every key of FIELDS, rounded. An ill-typed value reads as none."""
    report = _dict(report)
    plan, previous, seconds, why = (_dict(report.get(key)) for key in ("plan", "previous", "seconds", "why"))
    close = why.get("close") if isinstance(why.get("close"), list) else []
    stack = [s for s in report["stack"] if isinstance(s, str)] if isinstance(report.get("stack"), list) else []
    total, same, version = _number(seconds.get("total")), previous.get("same_plan"), report.get("flow_version")
    found = {
        "stack": _joined(stack + (["other"] if _number(report.get("other_languages")) else [])),
        "previous": previous.get("result"), "previous_stop": previous.get("stop_code"),
        "same_plan": {True: "yes", False: "no"}.get(same) if isinstance(same, bool) else None,
        "packages": _range(plan.get("packages"), COUNTS), "waves": _range(plan.get("waves"), COUNTS),
        "fix_cycles": _range(report.get("fix_cycles"), FIXES), "agent_calls": _range(report.get("agent_calls"), CALLS),
        "minutes": _range(None if total is None else total // 60, MINUTES), "tokens": _range(_tokens(report), TOKENS),
        "acted": _joined(k for k, n in _dict(report.get("acted")).items() if isinstance(k, str) and _number(n)),
        "pending": _joined(k for k in _dict(report.get("pending")) if isinstance(k, str)),
        "blocked": _joined(_pairs(why.get("blocked"))), "close": _joined(w for w in close if isinstance(w, str)),
        "lost": why.get("lost"), "schema": "1",
        "flow_version": version if isinstance(version, str) and _is_version(version) else "other",
    }
    return {key: _good(key, found.get(key, report.get(key))) for key in FIELDS}


def render(fields):
    return "\n".join(f"{key}: {value}" for key, value in fields.items())


def read_fields(text):
    """The fields of a report's text, or None: each key once and in order, each value good, and nothing else. All
    of ADDED may be missing: they read as none."""
    lines = [line for line in text.split("\n") if line]
    if len(lines) == len(FIELDS) - len(ADDED):
        lines += [f"{key}: {NONE}" for key in ADDED]
    if len(lines) != len(FIELDS):
        return None
    fields = {}
    for line, (key, check) in zip(lines, FIELDS.items()):
        name, separator, value = line.partition(": ")
        if name != key or not separator or not check(value):
            return None
        fields[key] = value
    return fields


def read_issue(body):
    """("ok", fields), ("bad", None), or ("other", None) for an issue with no report. Nothing refused is repeated."""
    if not isinstance(body, str):
        return "other", None
    if len(body) > BODY_MAX:
        return "bad", None
    lines = body.replace("\r\n", "\n").split("\n")
    if HEADING not in lines:
        return "other", None
    start = lines.index(HEADING) + 1
    end = next((i for i in range(start, len(lines)) if lines[i].startswith("### ")), len(lines))
    section = [line for line in lines[start:end] if line]
    if len(section) > 1 and section[0] in ("```text", "```") and section[-1] == "```":
        section = section[1:-1]
    fields = read_fields("\n".join(section)) if lines.count(HEADING) == 1 else None
    return ("ok", fields) if fields else ("bad", None)


def subject(report):
    """What a report is about: the kind of its stop, or a run before it that died."""
    report = _dict(report)
    return "unfinished" if report.get("stop_code") in NOT_A_STOP else str(report.get("kind"))


def link(fields):
    """The address of a new issue with the form filled in; None when it is too long or would not read back."""
    if read_fields(render(fields)) != fields:
        return None
    about = "unfinished" if fields["stop_code"] in (NONE, "open-items") else fields["kind"]
    query = {"template": TEMPLATE, "title": f"Field report: {about}", "report": render(fields)}
    url = f"{ISSUES}?{urlencode(query)}"
    return url if len(url) <= URL_MAX else None


def _read_json(path, missing):
    """The file's object; `missing` when there is no file; None when it cannot be read or is no object."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return missing
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def setting(environ, config, choice):
    """"on", "off" or "ask". The repository's config can only say off; the variable wins over the kept choice."""
    if environ.get("DO_NOT_TRACK", "") not in ("", "0") or config is None or config.get("feedback", True) is not True:
        return "off"
    if environ.get("AGENTIC_FEEDBACK") in ("on", "off"):
        return environ["AGENTIC_FEEDBACK"]
    allowed = choice.get("allowed")
    return "ask" if not isinstance(allowed, bool) else "on" if allowed else "off"


def _when(row):
    """The time of an offer, or None when the row does not hold one with its zone."""
    try:
        at = datetime.fromisoformat(row["at"])
    except (KeyError, TypeError, ValueError):
        return None
    return at if at.tzinfo else None


def _offers(choice):
    rows = _dict(choice).get("offered")
    return [row for row in rows if isinstance(row, dict) and _when(row)] if isinstance(rows, list) else []


def worth(report, choice, now):
    """Whether a report adds something: the run stopped, or the one before died; not offered yet for this version; and
    DAYS_BETWEEN since the last offer."""
    report = _dict(report)
    died = _dict(report.get("previous")).get("result") == "unfinished"
    if report.get("stop_code") in NOT_A_STOP and not died:
        return False
    offers, about = _offers(choice), (subject(report), report.get("flow_version"))
    if any((row.get("kind"), row.get("flow_version")) == about for row in offers):
        return False
    return not any(timedelta(0) <= now - _when(row) < timedelta(days=DAYS_BETWEEN) for row in offers)


def _keep(choice):
    try:
        CHOICE.parent.mkdir(parents=True, exist_ok=True)
        CHOICE.write_text(json.dumps(choice, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        return False
    return True


def _choice():
    data = _dict(_read_json(CHOICE, {}))
    allowed = data.get("allowed")
    return {"allowed": allowed if isinstance(allowed, bool) else None, "offered": _offers(data)}


def allow(value):
    """Keeps the person's answer, "yes" or "never"; False when it could not be written."""
    return _keep({**_choice(), "allowed": value == "yes"})


QUESTION = (
    "ASK: May the flow offer you a report for its maintainers when a run stops? It shows you a short text with nothing "
    "of your project in it, and a link to a public GitHub issue: nothing is sent unless you open the link and press "
    "Submit. "
    f"Keep the answer with `{COMMAND} --allow yes` or `{COMMAND} --allow never`.")


def _offer_text(text, url, known=()):
    return "\n".join([
        "This run stopped, or the one before it died. You can report it to the flow's maintainers:", "", text, "",
        *known, *([""] if known else []),
        f"Where it goes: a public issue of {REPOSITORY}, with your GitHub account.",
        "Opening the link hands this text to GitHub's form; it is published only when you press Submit. "
        "The flow sends nothing itself, and cannot know whether you did.", "", url, "",
        f"No more offers: `{COMMAND} --allow never`."])


def offer(now=None):
    """The text to show, "" when there is nothing to offer. An offer is noted when it is made. Never fails."""
    now, choice = now or datetime.now(timezone.utc), _choice()
    state = setting(os.environ, _read_json(CONFIG, {}), choice)
    try:
        report = last_report() if state != "off" else None
    except OSError:
        report = None
    if not worth(report, choice, now):
        return ""
    known = _known(report)
    if any(k["advice"] == "upgrade" for k in known[0]):  # from before a fix this flow knows: nothing to report
        return "\n".join(known[1])
    if state == "ask":
        return QUESTION
    fields = public(report)
    url = link(fields)
    if url is None:
        return ""
    row = {"kind": subject(report), "flow_version": report.get("flow_version"), "at": now.isoformat()}
    _keep({**choice, "offered": (choice["offered"] + [row])[-OFFERS_KEPT:]})
    return _offer_text(render(fields), url, known[1])


def _known(report):
    """(items, sentences) of what is known of a report's kind (design 0106); empty when the file cannot be used."""
    import known_problems
    try:
        entries, kind, version = known_problems.load(), report.get("kind"), report.get("flow_version")
        return known_problems.known(kind, version, entries), known_problems.lines(kind, version, entries)
    except (OSError, ValueError, TypeError, KeyError):
        return [], []


def attended(environ=None, stdin=None, stdout=None):
    """Whether a person is at the terminal: both streams are one, and CI is not set."""
    environ = os.environ if environ is None else environ
    streams = (sys.stdin if stdin is None else stdin, sys.stdout if stdout is None else stdout)
    try:
        return not environ.get("CI") and all(callable(getattr(s, "isatty", None)) and s.isatty() for s in streams)
    except (OSError, ValueError):  # a closed stream
        return False


def terminal_offer():
    """Prints the offer at the end of a fallback run a person started (design 0106). Never raises."""
    try:
        text = offer() if attended() else ""
        if text:
            print(text)
    except (OSError, ValueError):
        pass


def command(args, stdin):
    """(text, exit code) of `feedback --offer`, `--allow yes|never` and `--check`; None for any other use."""
    if args == ["--offer"]:
        return offer(), 0
    if args == ["--check"]:
        verdict, fields = read_issue(stdin())
        known = _known(fields)[0] if fields else []
        answer = {"verdict": verdict, **({"fields": fields} if fields else {}), **({"known": known} if known else {})}
        return json.dumps(answer), 3 if verdict == "bad" else 0
    if args in (["--allow", "yes"], ["--allow", "never"]):
        kept = allow(args[1])
        return (f"Kept: {args[1]}.", 0) if kept else (f"The answer could not be kept in {CHOICE.name}.", 1)
    return None

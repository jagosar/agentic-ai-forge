"""The module-level helpers of the fallback engine (pipeline.py): pure functions and constants with no state of the
Pipeline class, moved here to keep pipeline.py within the quality limits (design 0032)."""
import concurrent.futures
import json
import re

from findings import blocks, text_sum
from lint_scan import MISSING_SYMBOL_RE


def lines_json(output):
    """The last line of the output that is a JSON object, parsed; None if there is none."""
    lines = [ln for ln in str(output or "").strip().split("\n") if ln.strip().startswith("{")]
    try:
        return json.loads(lines[-1]) if lines else None
    except ValueError:
        return None


def compact(value):
    """JSON as the workflow's JSON.stringify writes it, so both engines send agents the same text."""
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False)


PLACEHOLDER_RE = re.compile(r"\{(\w+)\}")


def render(template, **values):
    """Every {name} of the template replaced in one pass: inserted text (a printed rule, a caller) is never expanded."""
    return PLACEHOLDER_RE.sub(lambda m: str(values[m.group(1)]) if m.group(1) in values else m.group(0), template)


GUIDES_SENTENCE = (" Follow each of these verification guides step by step and report every step in guide_steps, with "
                   "its evidence: {paths}.")


def guides_sentence(paths):
    """What fills the QA prompt's {guides} (design 0057): the sentence naming the guides, or "" without any."""
    return GUIDES_SENTENCE.format(paths=", ".join(paths)) if paths else ""


# Design 0097 (issue 326): while the run owes its one full verification, QA does not run the whole suite either.
SUITE_AGAIN = " and the full suite again"
QA_AT_END = (" This run verifies the whole project once, at its end: do not run the full suite now, whatever your "
             "instructions say. Run the tests in your zone and those of the packages named above, if any.")
NOT_VERIFIED_WHOLE = "no full verification has passed on the final files: the last one was partial, or failed"


def qa_texts(template, owed):
    """(the QA prompt's template, what goes after the prompt): with no full suite while a full verification is owed."""
    return (template.replace(SUITE_AGAIN, ""), QA_AT_END) if owed else (template, "")


def unrun_item(files):
    """Design 0097 (issue 312): the pending item, never blocking, of the run's test files that no report mentions."""
    return {"type": "tests never run", "files": files, "problem": "no test of these new files appears in the reports "
            "of verify.tests or of the acceptance command: no suite runs them, or their names differ"}


def brief(ident):
    """Where `agentic.py briefs` writes the slice of architecture.md an agent reads."""
    return f".claude/state/briefs/{ident}.md"


def threaded(thunks):
    if not thunks:
        return []
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(thunks)) as pool:
        return list(pool.map(lambda t: t(), thunks))


# verify and baseline run the whole suite: each goes in a gatekeeper call of its own, so it fits in one Bash timeout.
WAVE_TAIL = ["verify", "open-stage review", "callers"]
VERIFY_HEAD = "verify --no-acceptance"  # design 0080: acceptance gets a gatekeeper call of its own
VERIFY_TAIL = ["verify --acceptance-only", "open-stage review", "callers"]
SHARED = ", Bash budget shared"  # a phase cut short by the call's budget (design 0080)
ANSWERED = (0, 1, 3)  # agentic.py's own exits: success, die(), a refusal; any other with no JSON is a crash
RETRY_OUTPUT = 300  # characters of a crashed step's output kept in environment_retries
NOT_RUN_RE = re.compile(r"^\s*not run:", re.I)  # an implementer check it could not run
HOOKS_DEAD = ("the guardrail hook is not running in this session: run `agentic.py hooks-check` for the cause, "
              "or use /implement fallback")
# Claude Code's workflow cache replays a call that returned, so a lost answer is relaunched, never resumed (0045).
RELAUNCH = ("relaunch the run, not a resume (which would replay this answer): with no `start_wave` if it stopped at "
            "prepare, baseline or wave 0, else with `start_wave` set to the wave after the last one that closed, "
            "and with `only_wps` listing the blocked packages when the others of that wave are done")
# Design 0091: a relaunch with amended_acs that stops at wave 0 keeps its start_wave and its criteria.
RELAUNCH_AMENDED = RELAUNCH.replace(
    "with no `start_wave` if it stopped at prepare, baseline or wave 0",
    "if it stopped at wave 0, with the same `start_wave` and `amended_acs` (an earlier `start_wave` when an amended "
    "criterion's tests were already green)")
AMENDED_SCOPE = " Only these amended criteria are in scope: {acs}."


def wave0_texts(prompts, amended, at_brief):
    """Design 0091: (the test-author's first prompt, the flag of wave 0's close, the scope the audit and revision
    prompts end with) for a run, amended or not."""
    if not amended:
        return render(prompts["test_author"], brief=at_brief), "", ""
    acs = ", ".join(amended)
    return render(prompts["test_author_amended"], acs=acs, brief=at_brief), " --amended", AMENDED_SCOPE.format(acs=acs)


WP_WORD_RE = re.compile(r"[\w-]+")  # an only_wps id: safe on the gate's command line
AC_WORD_RE = re.compile(r"AC-\d+")  # an amended criterion (design 0091)


def diffs_read(spec_r, std_r):
    """The review diff files each reviewer reports it read whole (design 0078, issue 249): [] when not a list."""
    return {axis: list(r.get("diffs_read")) if isinstance(r.get("diffs_read"), list) else []
            for axis, r in (("spec", spec_r), ("standards", std_r))}


def open_command(wave, only):
    """The gate that opens a wave: `--only` names the packages a relaunch reruns (design 0077, issue 239)."""
    return f"open-stage {wave}" + (f" --only {','.join(only)}" if only else "")


def first_wave_only(by_wave, start_wave, only):
    """by_wave with the relaunch's first wave cut to the packages in only, in their order (design 0077)."""
    if not only or start_wave is None or start_wave not in by_wave:
        return by_wave
    return {**by_wave, start_wave: [wp for wp in by_wave[start_wave] if wp in only]}
LOST = ("the gatekeeper returned no usable result (a timeout or garbled output); the command may have run anyway: "
        "check `agentic.py status`, then " + RELAUNCH)
BASELINE_ERROR = ("the baseline could not be measured: a verify command did not run, timed out or failed for the "
                  "environment (see `environment_failures` in the baseline)")


class Halted(BaseException):
    """Someone ran `agentic.py stop`: not an error of an agent, so it is not swallowed with them."""


CALLERS_PROMPT = ("\nCallers, outside the diff, of the public symbols this change defines or modifies "
                  "(the reviewer must read them), as JSON:\n{items}\nA change that breaks one of them is a finding "
                  "on the package that "
                  "owns the changed symbol, even though the caller's file was not touched.{truncated}")
CALLERS_TRUNCATED = " The list is truncated; the whole list is in .claude/state/runs/callers.json."


def callers_of(step):
    """(callers, truncated) a `callers` step reported; ([], False) when the step is missing, failed or is not its
    JSON."""
    found = lines_json(step["output"]) if step else None
    items = found.get("callers") if isinstance(found, dict) else None
    return (items, bool(found.get("truncated"))) if isinstance(items, list) and items else ([], False)


CONCERNS_PROMPT = ("\nThe implementers finished with these concerns about the correctness of their own work, "
                   "as JSON:\n{items}\nReturn a verdict for each one in concern_verdicts, by its id: confirmed (and "
                   "report it as a finding with its severity) or dismissed, with evidence (a file:line you read, or a "
                   "command you ran and its output). A concern you cannot settle either way gets no verdict: it goes "
                   "to a person.")


FLAKY_PROBLEM = "the package says these tests fail intermittently, not because of its code: a person decides"
RETRIED_PROBLEM = "these tests failed, and passed when rerun alone: a person decides whether they are flaky"


def is_flaky(report):
    """A BLOCKED report whose blocker says in "flaky" and carries the evidence in a non-empty `options`
    (design 0049)."""
    if not isinstance(report, dict):
        return False
    blocker = report.get("blocker")
    return (report.get("status") == "BLOCKED" and isinstance(blocker, dict) and blocker.get("in") == "flaky"
            and isinstance(blocker.get("options"), list) and bool(blocker["options"]))


DONE_STATUSES = ("DONE", "DONE_WITH_CONCERNS")


def handed_over(by_wp, wp_ids, reports, gone):
    """Design 0099 (issue 332): {wp: [packages]} of the packages of a fix wave whose BLOCKED does not stop the run: each
    defect they got is a part of a split finding, and a sibling part is with another package. `by_wp`: the cycle's
    defects; `gone`: the packages of its earlier waves whose report was not DONE."""
    mine = dict(zip(wp_ids, reports))

    def can(wp):
        return wp not in gone and (wp not in mine or (mine[wp] or {}).get("status") in DONE_STATUSES)

    def sibling(wp, defect):
        group = defect.get("split_from")
        return group and next((o for o in sorted(by_wp) if o != wp and can(o) and any(
            group in (d.get("split_from"), d.get("fingerprint")) for d in by_wp[o])), None)
    found = {}
    for wp, rep in mine.items():
        if not rep or rep.get("status") != "BLOCKED" or (rep.get("blocker") or {}).get("in") in ("acceptance", "flaky"):
            continue
        to = [sibling(wp, d) for d in by_wp[wp]]
        if to and all(to):
            found[wp] = sorted(set(to))
    return found


def wave_states(wp_ids, reports, fix_count=None, handed=()):
    """The close-stage marks of a wave. DONE and DONE_WITH_CONCERNS are done; no report is error; anything else
    (NEEDS_CONTEXT after its re-dispatch, BLOCKED, or a status outside the schema) is a blocker. In a fix wave
    (fix_count given) each mark carries the attempt in this run, @N, which names the diff the next attempt reads,
    and a flaky claim with evidence is done (design 0049), as is a package in `handed` (designs 0099 and 0115)."""
    def mark(wp, rep):
        done = wp in handed or (rep or {}).get("status") in DONE_STATUSES
        if done or rep and fix_count is not None and is_flaky(rep):
            return "done"
        return "blocker" if rep else "error"
    return [f"{wp}={mark(wp, rep)}" + ("" if fix_count is None else f"@{fix_count.get(wp, 0) + 1}")
            for wp, rep in zip(wp_ids, reports)]


def failing_lines(phase):
    """A failing phase's lines for a fix: its new failures, else its failing lines, else the end of its output."""
    for key in ("new_failures", "failing_lines"):
        if isinstance(phase.get(key), list) and phase[key]:
            return phase[key]
    return phase.get("tail") or []


OUTSIDE_ZONE = "OUTSIDE OWNERSHIP"
OTHER_CLOSE_FAILURES = ("git state changed during the stage", "GUARDRAIL HOOK SAW NO FLOW AGENT", "CONTENT NOT ALLOWED",
                        "THE FLOW CHANGED")
OUTSIDE_ZONE_PROBLEM = "QA wrote files outside its zone: move or delete them, then rerun QA"


CHANGED_TEST = "a test of an earlier cycle was changed to match this plan: check what it still tests"
SECURITY_FIX = ("remove the finding from your files; if it is a false positive, change nothing to silence the scanner: "
                "answer BLOCKED, with `missing` beginning by `security:`, then the rule, the file and the line")
WAVE_CHECK_FAILED = ("the wave was not opened: after wave {wave} these phases fail and nobody in the run could fix "
                     "them: {phases}")
NO_REST = "; the phases after the first red one could not be run"
NO_OWNER = "a verification phase fails and no work package owns the failure (see verification)"
TIMED_OUT_HINT = ("raise command_timeout_s in .claude/agentic.json, and BASH_MAX_TIMEOUT_MS in .claude/settings.json "
                  "if it does not fit")


GATE_TIMEOUT_NOTE = ("; the gatekeeper's Bash call timed out (exit 124) at {labels} and was not retried, since the "
                     "command may have run: check `agentic.py status`, then " + RELAUNCH)


def gate_timeout_note(labels):
    """The stop detail's note for gatekeeper calls that timed out (design 0043); "" when none did."""
    return GATE_TIMEOUT_NOTE.format(labels=", ".join(labels)) if labels else ""


def open_defects_note(open_):
    """"; QA's open defects: D1 (WP-07), ..." for the stop's detail, or "" when QA has none."""
    if not open_:
        return ""
    return "; QA's open defects: " + ", ".join(
        "{} ({})".format(d["id"], d["wp"] if isinstance(d["wp"], str) else "no WP") for d in open_)


def about_security(defects, why):
    """Whether a package's reason is about its security defect: the only one it had, or the answer says so."""
    asked = [d.get("fix") == SECURITY_FIX for d in defects]
    return any(asked) and (all(asked) or re.match(r"\W*security\s*:", why, re.I) is not None)


def defect_parts(phases):
    """The phases of a suspect as its defects take them (design 0118): security goes on its own, since a package may fix
    the rest and be unable to settle that one."""
    rest = [p for p in phases if p != "security"]
    return ([rest] if rest or not phases else []) + ([["security"]] if "security" in phases else [])


def old_tests_note(v):
    """The old tests a failed verification names (design 0117, issue 361), for the stop's detail; "" for none."""
    old = ((v.get("at_suspects") if isinstance(v, dict) else None) or {}).get("old")
    return f"; tests of an earlier cycle that nobody owns in this plan: {', '.join(old)}" if old else ""


def changed_tests(old, changed):
    """A pending item for each old test the test-author changed; changed: what the close said, None when it did not."""
    return [{"type": "changed test", "source": "test-author", "file": f, "problem": CHANGED_TEST} for f in old
            if changed is None or f in changed]


def verification_stop_detail(v, open_, rest=""):
    """Why a failed verification with no owner stops: the phases cut by time, by name, or NO_OWNER (design 0042); then
    rest, the note of RepairMixin.run_rest (design 0117)."""
    phases = (v.get("phases") if isinstance(v, dict) else None) or []
    timed = [f"{p.get('name')} after {p.get('timeout_s')} s" + (SHARED if p.get("budget_shared") else "")
             for p in phases if isinstance(p, dict) and p.get("timed_out")]
    head = f"verification timed out ({', '.join(timed)}): {TIMED_OUT_HINT}" if timed else NO_OWNER
    return head + rest + open_defects_note(open_)


def outside_zone_files(output):
    """The paths close-stage lists under OUTSIDE OWNERSHIP: the indented lines right after it, in order."""
    lines = str(output or "").replace("\r", "").split("\n")
    start = next((i for i, line in enumerate(lines) if OUTSIDE_ZONE in line), None)
    files = []
    for line in lines[start + 1:] if start is not None else []:
        if not line.strip() or not line.startswith((" ", "\t")):
            break
        files.append(line.strip())
    return files


def only_outside_zone(output):
    """A close that failed only for files outside the zone: none of the other close failures is in its output."""
    text = str(output or "")
    return OUTSIDE_ZONE in text and not any(other in text for other in OTHER_CLOSE_FAILURES)


def gate_line(output):
    """The stop gate's denials in a close-stage output ("GATE: WP-01=1 WP-02=0"), per package; {} if absent."""
    m = re.search(r"^GATE: (.*)$", str(output or ""), re.M)
    return {k: int(v) for k, v in re.findall(r"(WP-\d+|AT|QA)=(\d+)", m.group(1))} if m else {}


def concern_item(wp, text):
    """A pending item for a DONE_WITH_CONCERNS doubt: no severity, so it never blocks; the reviewer weighs it."""
    return {"type": "concern", "source": wp, "wp": wp, "problem": text}


# Design 0094 (issue 311): a concern the Spec review did not settle with evidence goes to a person.
CONCERN_FACT = "the review gave this concern no verdict with evidence"
CONCERN_CHECK = "check the package's work against the concern by hand"


def concern_ids(pending):
    """The concerns still without a verdict, as [{"id": "C1", "wp", "problem"}, ...] in order."""
    open_ = [p for p in pending if p.get("type") == "concern" and "verdict" not in p]
    return [{"id": f"C{n}", "wp": p["wp"], "problem": p["problem"]} for n, p in enumerate(open_, 1)]


def concerns_prompt(pending, wps=None):
    """The review prompt's concerns part: "" when no concern waits for a verdict. With wps, only those packages'
    concerns, with the ids they have among all of them (design 0095)."""
    ids = [c for c in concern_ids(pending) if wps is None or c["wp"] in wps]
    return render(CONCERNS_PROMPT, items=compact(ids)) if ids else ""


def concern_verdicts(pending, verdicts, findings=()):
    """A new list: each concern concern_ids lists takes its verdict by id (the last one for an id wins): confirmed with
    a Spec finding on its package, or dismissed with evidence; any other becomes a needs-validation item for a person.
    Other items are unchanged."""
    found = {f.get("wp") for f in findings or [] if isinstance(f, dict)}
    given = {v.get("id"): v for v in (verdicts if isinstance(verdicts, list) else []) if isinstance(v, dict)}
    ids = iter(concern_ids(pending))
    out = []
    for p in pending:
        if p.get("type") != "concern" or "verdict" in p:
            out.append(p)
            continue
        v = given.get(next(ids)["id"]) or {}
        evidence = v.get("evidence") if isinstance(v.get("evidence"), str) else ""
        if v.get("verdict") == "confirmed" and p["wp"] in found:
            out.append({**p, "verdict": "confirmed"})
        elif v.get("verdict") == "dismissed" and evidence.strip():
            out.append({**p, "verdict": "dismissed", "evidence": evidence})
        else:
            out.append({"type": "needs validation", "source": "reviewer", "wp": p["wp"], "file": None,
                        "kind": "concern", "claim": p["problem"], "problem": p["problem"], "fact": CONCERN_FACT,
                        "how_to_check": CONCERN_CHECK})
    return out


# Design 0095 (issue 317): a reviewer does not read a large plan whole, so each axis reviews it in groups of packages.
REVIEW_GROUP_WPS, REVIEW_GROUP_LINES = 4, 1500  # not measured: c45 left diffs unread with 8 packages
GROUP_PROMPT = ("\nThis review is split by package: review only {wps} in this call, and read their diffs: {paths}. "
                "Other calls cover the other packages.")
UNOWNED_PROMPT = (" Review also the changed files that belong to no package, such as the acceptance tests: git status "
                  "shows them.")
MERGED_KEYS = ("findings", "diffs_read", "needs_validation", "concern_verdicts", "failure_paths")


def review_calls(packages):
    """The reviewer calls a first review of that many packages takes, at least: long diffs may split it further."""
    return 2 * max(1, -(-packages // REVIEW_GROUP_WPS))


def review_groups(diffs, most=None):
    """The review index's entries in groups, in order: at most REVIEW_GROUP_WPS entries and REVIEW_GROUP_LINES lines,
    an entry over that alone. [[]] without diffs. most: the groups the budget pays for; more are joined into it."""
    groups = [[]]
    for d in diffs:
        lines = sum(x.get("lines") or 0 for x in groups[-1]) + (d.get("lines") or 0)
        if groups[-1] and (len(groups[-1]) >= REVIEW_GROUP_WPS or lines > REVIEW_GROUP_LINES):
            groups.append([])
        groups[-1].append(d)
    if most is None or len(groups) <= most:
        return groups
    size = -(-len(diffs) // most)
    return [diffs[i:i + size] for i in range(0, len(diffs), size)]


def group_suffix(groups, group):
    """What a group's prompt adds to the axis's: "" when the review is not split. The first group also takes the
    changed files no package owns, so no change goes unreviewed."""
    if len(groups) == 1:
        return ""
    suffix = render(GROUP_PROMPT, wps=compact([d["wp"] for d in group]), paths=compact([d["path"] for d in group]))
    return suffix + (UNOWNED_PROMPT if group is groups[0] else "")


def merge_reviews(reports):
    """The groups' reports of one axis as one: their lists joined in group order, FAIL when any failed."""
    if len(reports) == 1:
        return reports[0]
    merged = {**reports[0], **{k: [x for r in reports for x in r.get(k) or []] for k in MERGED_KEYS}}
    return {**merged, "status": "FAIL" if any(r.get("status") == "FAIL" for r in reports) else "PASS"}


def failure_path_item(groups, reports):
    """Design 0095 (issue 318): a pending item, never blocking, when a group's diffs add calls out of the process and
    its Spec report has no failure-path verdict; None when every group with such calls has one."""
    reads = sum(d.get("reads") or 0 for g, r in zip(groups, reports) if not r.get("failure_paths") for d in g)
    if not reads:
        return None
    return {"type": "failure paths not recorded", "source": "reviewer", "reads": reads,
            "problem": f"the package diffs add {reads} lines that read from outside the process, and the Spec review "
                       "recorded no failure-path verdict on them"}


def side_findings(found):
    """Design 0095 (issue 315): the lint and security lines of a zone's suspects and the files they name, or None. A
    missing symbol is left out: the package's code owes it, not the test."""
    lines = [str(x) for x in (found.get("lines") or [] if isinstance(found, dict) else [])]
    lines = [x for x in lines if x.startswith(("lint: ", "security: ")) and not MISSING_SYMBOL_RE.search(x)]
    files = [f for f in found.get("files") or [] if any(f in x.replace("\\", "/") for x in lines)] if lines else []
    return {"files": files, "lines": lines} if files else None


def close_refused(output):
    """Whether a close-stage found something the stage must not do, whatever state its agent reported."""
    return any(x in str(output or "") for x in (OUTSIDE_ZONE, *OTHER_CLOSE_FAILURES))


def weak_test(finding):
    """Design 0088 (issue 283): a test-auditor finding still open after the revision, as a needs-validation item's
    keys (the auditor can be wrong: a person checks it, the run goes on)."""
    return dict(finding, kind="weak test", claim=finding.get("problem"), fact=finding.get("evidence"),
                how_to_check="run the test against an empty or trivial implementation: it must fail")


def untested_items(wp, report):
    """A needs-validation item for each check the implementer reported it could not run (passed false, a detail that
    starts with "not run:"): never a blocker; the person runs it."""
    checks = report.get("checks") if isinstance(report, dict) else None
    return [{"type": "needs validation", "source": wp, "wp": wp, "file": None, "kind": "tests not run",
             "problem": c["command"], "claim": c["command"], "fact": c["detail"], "how_to_check": f"run {c['command']}"}
            for c in checks or [] if not_run(c)]


def not_run(check):
    """A check reported as not run: passed false and a detail that starts with "not run:"."""
    return (isinstance(check, dict) and check.get("passed") is False and isinstance(check.get("command"), str)
            and isinstance(check.get("detail"), str) and bool(NOT_RUN_RE.match(check["detail"])))


def missing_context(report):
    """What a NEEDS_CONTEXT report asked for, as text, or None when the report is malformed (then it is a blocker)."""
    mc = report.get("missing_context")
    if not isinstance(mc, dict) or not isinstance(mc.get("what"), str):
        return None
    return mc["what"] + (f" (section {mc['section']})" if isinstance(mc.get("section"), str) and mc["section"] else "")


def pending_key(d):
    """One pending item per package, source, file and problem: the same defect is listed once, not once per cycle."""
    return (d.get("wp"), d.get("source"), d.get("file"), d.get("problem") or d.get("repro"))


def left_open(finding, said):
    """The finding with what its re-review says is still open (design 0126); said: {fingerprint: its verdict entry}."""
    evidence = (said.get(finding.get("fingerprint")) or {}).get("evidence")
    return {**finding, "still_open": evidence} if isinstance(evidence, str) and evidence.strip() else finding


REVIEW_SOURCES = {"spec": "reviewer", "standards": "standards-reviewer"}
AXES = ("spec", "standards")
AXIS_NAMES = {"spec": "Spec", "standards": "Standards"}
NO_RE_REVIEW = {"spec": "the reviewer returned no re-review report",
                "standards": "the standards reviewer returned no re-review report"}
RE_REVIEW_SCHEMA = "re-review"
POINTED_RULES = " Rules you must follow (language and common): {paths}."


def rules_of(plan):
    """(text for the prompts, how it arrived): the printed rules when they arrived whole, else their paths."""
    text = plan.get("rules_text")
    if isinstance(text, str) and text and text_sum(text) == plan.get("rules_sum"):
        return text, "printed"
    if plan.get("rules"):
        return render(POINTED_RULES, paths=", ".join(plan["rules"])), "pointed"
    return "", "none"


def tests_blocked(wp_ids, reports):
    """The packages that are BLOCKED by the acceptance tests (blocker.in "acceptance"), sorted."""
    return sorted(wp for wp, rep in zip(wp_ids, reports) if rep and rep.get("status") == "BLOCKED"
                  and isinstance(rep.get("blocker"), dict) and rep["blocker"].get("in") == "acceptance")


def repaired_item(wp):
    """The pending item of an acceptance test repaired after the review, which no judge reads (design 0104)."""
    return {"type": "needs validation", "source": "test-author", "wp": wp, "file": None, "kind": "repaired test",
            "claim": "the repaired test may check less than its criterion asks",
            "fact": "the test-author changed acceptance tests after the review, and no judge read that change",
            "how_to_check": "read its diff against the criterion"}


def repairable(wp_ids, reports):
    """(blocked, others) of a wave whose acceptance tests can be repaired: the packages they block, and the other ones
    that did not finish, both sorted (design 0115, issue 358). ([], []) with none blocked by a test, or when one of the
    others gave no report."""
    blocked = tests_blocked(wp_ids, reports)
    others = sorted(wp for wp, rep in zip(wp_ids, reports) if wp not in blocked
                    and (rep or {}).get("status") not in DONE_STATUSES)
    return ([], []) if not blocked or not all(rep for rep in reports) else (blocked, others)


def still_open(wps, reports):
    """The end of a stop's detail: the packages of `wps` that are not done, each with why."""
    def why(rep):
        blocker = rep.get("blocker")
        return (blocker.get("in") if isinstance(blocker, dict) else None) or rep.get("status") or "no report"
    left = [f"{wp} ({why(rep or {})})" for wp, rep in sorted(zip(wps, reports), key=lambda x: x[0])
            if (rep or {}).get("status") not in DONE_STATUSES]
    return f"; the acceptance tests were repaired, and these packages are still open: {', '.join(left)}"


def stuck_fixes(wp_ids, reports, closed):
    """{wp: missing} of the packages of a fix wave that say why they cannot fix what they got (design 0115, issue 355):
    BLOCKED, with a text in blocker.missing, not in `closed` (handed over, or waiting for the tests' repair) and not
    for the acceptance tests or a flaky one, which have rules of their own."""
    found = {}
    for wp, rep in zip(wp_ids, reports):
        blocker = rep.get("blocker") if rep and rep.get("status") == "BLOCKED" else None
        if wp in closed or not isinstance(blocker, dict) or blocker.get("in") in ("acceptance", "flaky"):
            continue
        if isinstance(blocker.get("missing"), str) and blocker["missing"].strip():
            found[wp] = blocker["missing"]
    return found

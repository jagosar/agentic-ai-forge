"""The agentic-implement pipeline, driven from Python: the engine of the fallback mode and of CI.

It is the same pipeline as .claude/workflows/agentic-implement.js, step by step: the same agents, the same prompts and
schemas (.claude/workflows/pipeline-spec.json), the same routing and the same limits. The native workflow runs inside
Claude Code; this one runs `claude -p` processes, so it works wherever the CLI does. Keep both in step:
test_pipeline.py runs the same scenarios (conformance.json) against the two and fails if they diverge.

`Pipeline` knows nothing about processes: it receives
  gate(cmds, label)                      -> {"steps": [{"cmd", "exit_code", "output"}]} or None
  agent(prompt, agent_type, label, id, **opts) -> the agent's structured report (a dict) or None
which agentic.py binds to real commands and real `claude -p` runs, and the tests bind to a simulated world. `opts`
holds only what a call sets: model= (the last fix attempt, escalated), resume=True (the other fix attempts: continue
the package's own session, which only the fallback can) and schema= (a re-review, whose report is not the agent's).
"""
import re

from pipeline_repair import RepairMixin
from findings import (
    blocks, claims_unseen, conflict_item, docs_skip_reason, owned, pinned_args, qa_environment_blocked,
    qa_not_run_items, qa_triage, red_test_items, guide_step_items, split_pinned, verification_evidence,
)
from pipeline_parts import (  # noqa: F401 - re-exported: launch.py and the tests read them as pipeline.<name>
    lines_json, compact, PLACEHOLDER_RE, render, brief, threaded, WAVE_TAIL, ANSWERED, RETRY_OUTPUT, NOT_RUN_RE,
    open_command, first_wave_only, WP_WORD_RE, AC_WORD_RE, diffs_read, weak_test,
    HOOKS_DEAD, LOST, Halted, CALLERS_PROMPT, CALLERS_TRUNCATED, callers_of, CONCERNS_PROMPT, wave_states,
    failing_lines, gate_line, concern_item, untested_items, not_run, missing_context, pending_key, REVIEW_SOURCES,
    AXES, AXIS_NAMES, NO_RE_REVIEW, RE_REVIEW_SCHEMA, POINTED_RULES, rules_of, repairable,
    OUTSIDE_ZONE_PROBLEM, outside_zone_files, only_outside_zone, NO_OWNER, open_defects_note, verification_stop_detail,
    gate_timeout_note, BASELINE_ERROR, FLAKY_PROBLEM, RETRIED_PROBLEM, is_flaky, guides_sentence, RELAUNCH,
    RELAUNCH_AMENDED, wave0_texts, concerns_prompt, concern_verdicts, review_calls,
    qa_texts, unrun_item, left_open, SECURITY_FIX, defect_parts)


def without_cleared(v, cleared):
    """The verification with the phases QA's report cleared taken out of its suspects (a suspect left with none goes)."""
    if not cleared or not isinstance(v, dict):
        return v
    suspects = {}
    for wp, info in (v.get("suspects") or {}).items():
        phases = [p for p in (info.get("phases") or []) if p not in cleared]
        if phases:
            suspects[wp] = {**info, "phases": phases}
    return {**v, "suspects": suspects}


class Pipeline(RepairMixin):
    def __init__(self, spec, gate, agent, parallel=threaded, log=lambda m: None, start_wave=None, phase=lambda t: None,
                 wave_done=lambda wave: None, only_wps=None, amended_acs=None):
        self.spec = spec
        self.prompts = spec["prompts"]
        self.blocking = set(spec["constants"]["blocking"])
        self.refute_confidence = spec["constants"]["refute_confidence"]
        self._gate, self._agent, self.parallel, self.log, self.phase = gate, agent, parallel, log, phase
        # 2 or "2" (the workflow's args may carry it as text)
        self.start_wave = int(start_wave) if isinstance(start_wave, str) and start_wave.isdigit() else start_wave
        self.wave_done = wave_done
        self.only_wps = [w for w in only_wps or [] if WP_WORD_RE.fullmatch(str(w))] if self.start_wave is not None else []
        self.amended = [a for a in amended_acs or [] if AC_WORD_RE.fullmatch(str(a))] if self.start_wave is not None else []
        self.plan = None
        self.rules = ""
        self.fix_count, self.fix_history, self.limit_pending, self.flaky_pending = {}, {}, [], []
        self.security_pending, self.security_why = [], {}  # design 0118: the last finding; {wp: (why not, its ids)}
        self.security_left = set()  # what the run went on with
        self.stuck, self.stuck_pending = {}, []  # packages that cannot fix what they got, and those findings (0115)
        self.qa_pending = []  # the last QA's design and no-WP items: they stay listed whatever comes after
        self.outside_zone_pending = []  # files QA left outside its zone: kept across QA rounds (design 0041)
        self.conflict_pending = []  # Standards findings an acceptance test pins: listed, never fixed in this run
        self.needs_review = []  # the last review's needs-validation items
        self.concern_pending = []  # DONE_WITH_CONCERNS doubts, kept across cycles and handed to every review
        self.audit_pending, self.unread_pending = [], []  # weak tests (design 0088); unread review diffs (0090)
        self.context_given = set()  # packages already re-dispatched once with the whole document
        self.repaired_waves, self.handed_waves = set(), set()  # once per wave: designs 0032 and 0082; 0124
        self.test_files_repaired = False  # the test-file repair runs once per run (design 0046)
        self.qa_tests_repaired = False  # the QA test repair runs once per run (design 0062)
        self.at_tests_repaired = False  # the repair of old acceptance tests, once per run (design 0064)
        self.side_repaired = set()  # the zones whose lint findings were repaired beside a fix cycle (design 0095)
        self.red_tried = {}  # {(wp, id): why not} of the minor defects with a red test that had their fix (0124)
        self.scope_next = None  # the packages the next post-fix verify is scoped to (design 0063)
        self.owes_full = False  # a scoped verify passed after the last full one (design 0097, issue 326)
        self.unrun_pending = []  # the last full verify's test files no suite runs (design 0097, issue 312)
        # The review after the first full one is scoped: the confirmed findings of the packages fixed since then.
        self.reviewed, self.fixed_since_review, self.fix_count_at_review = False, set(), {}
        # QA after its first pass re-checks the packages fixed since, unless only Standards findings were fixed.
        self.fixed_since_qa, self.fix_count_at_qa, self.sources_since_qa = set(), {}, set()
        self.last_confirmed = {axis: [] for axis in AXES}
        self.new_pending = []  # what a re-review found that was not open: listed, never fixed in this run
        self.layout_pending, self.layout_by = [], {}  # findings that only move white space, and those of a fix (0126)
        self.run = {"result": "REVIEW", "stages": [], "baseline": None, "work_packages": {}, "verification": None,
                    "review": None, "qa": None, "test_audit": None, "docs": None, "fix_cycles": 0, "pending": [],
                    "not_checked": [], "gate_denials": {}, "verification_failures": [], "agent_calls": 0,
                    "environment_retries": [], "qa_passes": [], "acceptance_repairs": [], "qa_known_failures": [],
                    "gate_timeouts": [], "test_file_repairs": [], "flaky_claims": [], "verifier_model": None,
                    "qa_test_repairs": [], "mechanical_closed": [], "at_test_repairs": [], "verification_rest": None,
                    "wave_checks": [], "verifications": {"mode": "full", "full": 0, "scoped": 0},
                    "handed_over": [], "layout_sent": [], "review_cost": {"groups": [], "calls": 0}}
        self.launches = None  # implementations still to come after a fix cycle inside a wave (design 0124)
        self.not_done, self.checking = set(), None  # this fix cycle's packages not DONE (0099); the wave checked (0120)

    # ---------- utilities ----------
    def stop(self, stage, detail, **extra):
        detail += gate_timeout_note(self.run["gate_timeouts"])
        if self.plan and self.plan.get("docs") and not self.run["docs"]:  # design 0097 (issue 325)
            extra = {"docs": {"skipped": f"the run stopped at {stage}"}, **extra}
        return {**self.run, "result": "REVIEW", "failed_stage": stage, "detail": detail, "relaunch": RELAUNCH_AMENDED if self.amended else RELAUNCH, **extra}

    def seq(self, cmds, label):
        """Several commands in one call; None if the gate failed. Stops at the first step that fails."""
        try:
            res = self._gate(cmds, label)
        except Exception as e:  # noqa: BLE001 - a gate that blows up is a failed gate, never a crash of the pipeline
            self.log(f"{label} failed: {e}")
            return None
        return res if res and isinstance(res.get("steps"), list) else None

    def close_seq(self, cmds, label):
        """seq, adding the stop gate's denials its first step (a close-stage) reports to the run's record."""
        res = self.seq(cmds, label)
        self.add_gate_denials((self.step(res, 0) or {}).get("output"))
        return res

    def add_gate_denials(self, output):
        for ident, n in gate_line(output).items():
            if n:
                self.run["gate_denials"][ident] = self.run["gate_denials"].get(ident, 0) + n

    def seq_retry(self, cmds, label):
        """seq, once more when the reply was lost or its last step crashed before agentic.py answered (an exit other
        than 0, 1 and 3 with no JSON line): only for prepare and a lone open-stage, which can be repeated safely."""
        res = self.seq(cmds, label)
        last = res["steps"][-1] if res and res["steps"] else None
        if last is not None and last.get("exit_code") == 124:  # the command may have run: never twice (0043)
            self.run["gate_timeouts"].append(label)
            self.log(f"{label}: the gatekeeper timed out (exit 124), not retried")
            return res
        crashed = last is not None and last.get("exit_code") not in ANSWERED and lines_json(last.get("output")) is None
        if res is not None and not crashed:
            return res
        self.run["environment_retries"].append({"label": label, "cmd": " + ".join(cmds),
                                                "exit_code": last.get("exit_code") if last else None,
                                                "output": str(last.get("output") if last else "")[:RETRY_OUTPUT]})
        self.log(f"{label}: retried once (environment error)")
        return self.seq(cmds, label)

    @staticmethod
    def step(res, i):
        return res["steps"][i] if res and i < len(res["steps"]) else None

    @staticmethod
    def ok(st):
        return bool(st) and st["exit_code"] == 0

    def call(self, agent_type, label, prompt, id=None, model=None, resume=False, schema=None):
        opts = {k: v for k, v in (("model", model), ("resume", resume), ("schema", schema)) if v}
        self.run["agent_calls"] += 1  # before the call: one that fails was still paid for
        try:
            report = self._agent(prompt, agent_type, label, id, **opts)
        except Exception as e:  # noqa: BLE001
            self.log(f"{label} failed: {e}")
            return None
        # Every report says what it did not check; the run keeps them per call, fix calls and revisions included.
        items = report.get("not_checked") if isinstance(report, dict) else None
        if isinstance(items, list) and items:
            self.run["not_checked"].append({"agent": agent_type, "label": label, "items": items})
        return report

    @staticmethod
    def needs_item(source, item):
        """A needs-validation item for pending, with its declared keys only: a severity an agent adds must never block."""
        out = {"type": "needs validation", "source": source, "wp": item.get("wp"), "file": item.get("file")}
        if isinstance(item.get("line"), int) and not isinstance(item.get("line"), bool):
            out["line"] = item["line"]
        out.update(kind=item.get("kind"), claim=item.get("claim"), fact=item.get("fact"), how_to_check=item.get("how_to_check"))
        return out

    @staticmethod
    def changed_by(out, ident):
        m = re.search(rf"^{ident}: \d+ file\(s\) changed(?:: (.*))?$", str(out or ""), re.M)
        return None if not m else (m.group(1).split(", ") if m.group(1) else [])

    def unchanged_claims(self, report, out, ident):
        seen = self.changed_by(out, ident)
        if not (report and isinstance(report.get("files"), list) and seen is not None):
            return []
        return claims_unseen(report["files"], seen, self.plan.get("root"))

    def pending_now(self):
        return [*self.qa_pending, *self.outside_zone_pending, *self.limit_pending, *self.stuck_pending,
                *self.flaky_pending,
                *self.conflict_pending, *concern_verdicts(self.concern_pending, []), *self.new_pending,
                *self.audit_pending, *self.unread_pending, *self.unrun_pending,
                *self.security_pending, *self.layout_pending]

    def split_by_limit(self, defects, keep=False):
        eligible = []
        self.list_stuck([d for d in defects if d["wp"] in self.stuck], self.limit_pending if keep else None)
        for d in (d for d in defects if d["wp"] not in self.stuck):
            if self.fix_count.get(d["wp"], 0) < self.fix_limit(d["wp"]):
                eligible.append(d)
            elif not any(pending_key(p) == pending_key(d) for p in self.limit_pending):
                self.limit_pending.append({"type": "fix limit reached", **d})
        return eligible

    @staticmethod
    def group_by_wp(defects):
        by = {}
        for d in defects:
            by.setdefault(d["wp"], []).append(d)
        return by

    def waves_of(self, by):
        return sorted({self.plan["wave_of"][wp] for wp in by})

    def record_verification_failure(self, v):
        """Keeps each failed verification in the result: the run's last verification overwrites the earlier ones."""
        v = v if isinstance(v, dict) else {}
        failing = [{"name": p.get("name"), "status": p.get("status"), "tail": p.get("tail") or []}
                   for p in v.get("phases") or [] if p.get("status") in ("regression", "fails")]
        self.run["verification_failures"].append({"fix_cycle": self.run["fix_cycles"], "blocking": v.get("blocking") or [],
                                                  "suspects": v.get("suspects") or {}, "failing": failing})

    def verification_defects(self, v):
        v = v or {}
        suspects = v.get("suspects") or {}
        out = []
        for wp, info in suspects.items():
            if wp not in self.plan["wave_of"]:
                continue
            for part in defect_parts(info.get("phases") or []):
                own, said = part == ["security"], {**v, "suspects": {**suspects, wp: {**info, "phases": part}}}
                acs = [] if own else info.get("acs") or []
                out.append({"source": "verification", "severity": "high", "wp": wp,
                            "file": (info.get("files") or [""])[0], **({"fix": SECURITY_FIX} if own else {}),
                            "problem": f"verification fails ({', '.join(part)})"
                                       + (f" on {', '.join(acs)}" if acs else ""),
                            "evidence": verification_evidence(said, wp, self.plan["wave_of"])})
        return out

    # ---------- the pipeline ----------
    def execute(self):
        try:
            return self._execute()
        except Halted:
            return self.stop("stopped", "the run was stopped with `agentic.py stop`")

    def _execute(self):
        self.phase("Prepare")
        # hooks-check goes first: a session whose guardrail hook does not fire must not pay for a single agent.
        first = self.seq_retry(["hooks-check", "pipeline-plan", "briefs"], "prepare")
        hook_step = self.step(first, 0)
        if hook_step and not self.ok(hook_step):
            return self.stop("prepare", LOST if hook_step["exit_code"] == 124 else HOOKS_DEAD, gate=hook_step)
        plan_step = self.step(first, 1)
        self.plan = lines_json(plan_step["output"]) if self.ok(plan_step) else None
        # Only a pipeline-plan that ran and refused the manifest says the manifest is invalid; a lost reply does not.
        if first is None:
            return self.stop("prepare", LOST)
        if not self.plan:
            return self.stop("prepare", "pipeline-plan failed: the manifest is not valid"
                             if plan_step and plan_step["exit_code"] == 1 else "pipeline-plan produced no readable output",
                             gate=plan_step)
        plan = self.plan
        self.rules, self.run["rules"] = rules_of(plan)
        self.run["verifier_model"] = plan.get("verifier_model")
        if plan.get("scoped_until_final"):
            self.run["verifications"]["mode"] = "scoped-until-final"
        short = self.budget_at_start()
        if short:
            return short
        if not self.ok(self.step(first, 2)):
            return self.stop("prepare", "briefs failed", gate=self.step(first, 2))
        if self.start_wave is None:
            self.phase("Baseline")
            base = self.step(self.seq(["baseline"], "baseline"), 0)
            if not base:
                return self.stop("baseline", LOST)
            self.run["baseline"] = lines_json(base["output"])
            if not self.ok(base):
                return self.stop("baseline", BASELINE_ERROR, gate=base)

        if (self.start_wave is None or self.amended) and plan["acceptance"]:  # design 0091: the amended criteria
            stopped = self.wave_zero()
            if stopped:
                return stopped

        self.phase("Waves")
        waves = [w for w in plan["waves"] if self.start_wave is None or w >= self.start_wave]
        by_wave = first_wave_only({int(k): v for k, v in plan["work_packages"].items()}, self.start_wave, self.only_wps)
        built = self.run_waves(waves, by_wave, None, False)
        if built.get("stopped"):
            return built["stopped"]
        return self.judge(built["post"])

    def wave_zero(self):
        plan = self.plan
        self.phase("Wave 0")
        if plan["type"] == "refactor":
            base = self.step(self.seq(["acceptance --expect green"], "baseline"), 0)
            self.run["stages"].append({"stage": "baseline", "ok": self.ok(base), "check": base and base["output"]})
            if not self.ok(base):
                return self.stop("wave 0", "the existing suite is not green before the refactor", gate=base)
            return None
        open_ = self.step(self.seq_retry(["open-stage acceptance"], "open-stage acceptance"), 0)
        if not self.ok(open_):
            return self.stop("wave 0", "the acceptance stage could not be opened", gate=open_)
        prompt, amend, scope = wave0_texts(self.prompts, self.amended, brief("AT"))  # design 0091
        round_ = 0
        while True:
            label = "test-author (revision)" if round_ else "test-author"
            at = self.call("test-author", label, prompt, "AT")
            state = "done" if at and at.get("status") == "DONE" else "blocker"
            close = self.step(self.close_seq([f"close-stage acceptance AT={state} --expect red{amend}"], "close-stage acceptance"), 0)
            self.run["stages"].append({"stage": "wave 0 (revision)" if round_ else "wave 0", "ok": self.ok(close),
                                       "test_author": at, "check": close["output"]})
            if not self.ok(close):
                return self.stop("wave 0", "the test-author cannot test some criterion: architecture.md needs review"
                                 if at and at.get("status") == "BLOCKER"
                                 else "acceptance did not end up red for the right reason (or files outside its zone were touched)",
                                 test_author=at)
            if not at or at.get("status") != "DONE":
                return self.stop("wave 0", "the test-author returned no usable report", test_author=at)
            # Red is not enough: a test can fail only because the code does not exist yet and still pass an empty stub.
            audit = self.call("test-auditor", "test-auditor (revision)" if round_ else "test-auditor",
                              render(self.prompts["test_auditor"], brief=brief("AT"), coverage=compact(at.get("coverage"))) + scope,
                              "REVIEW")
            if not audit:
                return self.stop("wave 0", "the test-auditor returned no report")
            weak = [f for f in audit["findings"] if blocks(f, self.blocking)] + self.at_lint()  # design 0090
            self.run["test_audit"] = {"rounds": round_ + 1, "weak": weak,
                                      "advisory": [f for f in audit["findings"] if not blocks(f, self.blocking)]}
            if not weak:
                return None
            if round_ >= self.spec["constants"]["audit_rounds"] - 1:  # design 0088: the auditor can be wrong
                self.audit_pending += [self.needs_item("test-auditor", weak_test(f)) for f in weak]
                self.run["pending"] = self.pending_now()
                return None
            reopen = self.step(self.seq_retry(["open-stage acceptance"], "open-stage acceptance"), 0)
            if not self.ok(reopen):
                return self.stop("wave 0", "the acceptance stage could not be reopened", gate=reopen)
            prompt = render(self.prompts["test_author_revision"], brief=brief("AT"), weak=compact(weak)) + scope
            round_ += 1

    def launch_wave(self, wave, wp_ids, defects_by_wp):
        plan = self.plan

        def thunk(wp):
            def go():
                if not defects_by_wp:
                    prompt = render(self.prompts["implement"], wp=wp, brief=brief(wp))
                else:
                    attempt = self.fix_count.get(wp, 0) + 1
                    retry = ""
                    previous = (self.fix_history.get(wp) or [])[-2:-1]
                    if attempt > 1 and not (previous and self.only_minor(previous[0])):
                        retry = render(self.prompts["fix_retry"], attempt=attempt, max=self.fix_limit(wp),
                                       previous=compact(previous[0] if previous else None),
                                       diff=f".claude/state/runs/{wp}.fix-{attempt - 1}.diff")
                    prompt = render(self.prompts["fix"], wp=wp, brief=brief(wp), retry=retry,
                                    defects=compact([*defects_by_wp[wp], *self.layout_by.get(wp, [])]))
                opts = self.attempt_options(wp) if defects_by_wp else {}
                return self.call(plan["agents"].get(wp) or "implementer", f"{wp} (fix)" if defects_by_wp else wp, prompt, wp,
                                 **opts)
            return go
        reports = self.parallel([thunk(wp) for wp in wp_ids])
        reports = self.with_context(wp_ids, reports, bool(defects_by_wp))
        for wp, rep in zip(wp_ids, reports):
            self.run["work_packages"][wp] = rep
            if rep and rep.get("status") == "DONE_WITH_CONCERNS":
                self.concern_pending.extend(concern_item(wp, c) for c in rep.get("concerns") or [] if isinstance(c, str))
            for item in untested_items(wp, rep):
                if not any(pending_key(p) == pending_key(item) for p in self.concern_pending):
                    self.concern_pending.append(item)
        handed = ()
        if defects_by_wp:
            handed = [*self.hand_over(defects_by_wp, wp_ids, reports), *self.await_tests(wp_ids, reports)]
            handed += self.note_stuck(defects_by_wp, wp_ids, reports, handed)
        marks = wave_states(wp_ids, reports, self.fix_count if defects_by_wp else None, handed)
        return f"close-stage {wave} {' '.join(marks)}{' --fix' if defects_by_wp else ''}"

    def attempt_options(self, wp):
        """The last allowed fix attempt (2 or later) runs on the escalation model, fresh; any other continues the
        package's session. The prompt is the same either way."""
        attempt, model = self.fix_count.get(wp, 0) + 1, self.plan.get("escalation_model")
        if attempt >= 2 and attempt == self.fix_limit(wp) and model:
            return {"model": model}
        return {"resume": True}

    def with_context(self, wp_ids, reports, fixing):
        """NEEDS_CONTEXT in an implement wave: one more call, with the whole document, the first time only. The second
        report replaces the first. In a fix wave the agent already had the code and the defects: it stays as it is."""
        plan = self.plan

        def again(wp, rep):
            missing = missing_context(rep)
            if fixing or wp in self.context_given or missing is None:
                return None
            self.context_given.add(wp)
            prompt = render(self.prompts["implement_full"], wp=wp, missing=missing, brief=brief(wp))
            return lambda: self.call(plan["agents"].get(wp) or "implementer", f"{wp} (context)", prompt, wp)
        thunks = {wp: again(wp, rep) for wp, rep in zip(wp_ids, reports) if rep and rep.get("status") == "NEEDS_CONTEXT"}
        pending = [(wp, th) for wp, th in thunks.items() if th]
        if not pending:
            return reports
        second = dict(zip([wp for wp, _ in pending], self.parallel([th for _, th in pending])))
        return [second.get(wp, rep) for wp, rep in zip(wp_ids, reports)]

    def run_waves(self, waves, by_wave, defects_by_wp, opened):
        fixing = bool(defects_by_wp)
        if not waves:
            return {"post": (self.verify_tail() or {}).get("steps") or []}
        for i, wave in enumerate(waves):
            where = f"fix wave {wave}" if fixing else f"wave {wave}"
            last = i == len(waves) - 1
            chained = not last and (fixing or not self.plan.get("after_wave"))
            if not opened:
                if not fixing and (stopped := self.check_before(wave)):
                    return {"stopped": stopped}
                only = None if fixing or wave != self.start_wave else self.only_wps
                open_ = self.seq_retry([open_command(wave, only)], f"open-stage {wave}")
                if not self.ok(self.step(open_, 0)):
                    return {"stopped": self.stop(where, "the stage could not be opened")}
            close_cmd = self.launch_wave(wave, by_wave[wave], defects_by_wp)
            res = self.seq([close_cmd] + ([f"open-stage {waves[i + 1]}"] if chained else []), f"close-stage {wave}")
            close = self.step(res, 0)
            if not close:
                return {"stopped": self.stop(where, LOST)}
            good = self.ok(close)
            self.run["stages"].append({"stage": f"wave {wave} (fix)" if fixing else f"wave {wave}", "ok": good,
                                       "check": close["output"]})
            self.add_gate_denials(close["output"])
            repaired = False
            if not good and not fixing:
                out = self.unblock(wave, by_wave[wave], close["output"])
                if out and out.get("stopped"):
                    return out
                repaired = good = bool(out)
            if not good:
                return {"stopped": self.stop(where, "the fix ended with blockers or writes outside ownership" if fixing else
                                             "the wave ended with blockers, missing reports or writes outside ownership")}
            if not fixing:
                self.wave_done(wave)
            if last:
                if fixing and (stopped := self.repair_after_fixes(wave, defects_by_wp)):
                    return stopped
                return {"post": (self.verify_tail() or {}).get("steps") or []}
            if repaired or not chained:  # a close that failed carried the next open-stage, which did not run
                opened = False
                continue
            if not self.ok(self.step(res, 1)):
                return {"stopped": self.stop(f"wave {waves[i + 1]}", "the stage could not be opened")}
            opened = True

    def fix_cycle(self, defects, opened):
        short = self.budget_for_cycle(defects)
        if short:
            return {"stopped": short}
        self.run["fix_cycles"] += 1
        self.phase("Fixes")
        by = self.group_by_wp(defects)
        for wp in by:
            self.fix_history[wp] = self.fix_history.get(wp, []) + [by[wp]]
        self.not_done, self.awaiting_tests, self.layout_by = set(), [], self.layout_for(by)
        waves = self.waves_of(by)
        by_wave = {w: sorted(wp for wp in by if self.plan["wave_of"][wp] == w) for w in waves}
        if self.plan.get("scoped_until_final"):  # design 0097: every fix is verified in scope, not only this one's
            self.scope_next = sorted(by)
        out = self.run_waves(waves, by_wave, by, opened)
        self.sent_layout(out)
        for wp in by:
            self.fix_count[wp] = self.fix_count.get(wp, 0) + 1
        for wp in by:
            if is_flaky(self.run["work_packages"].get(wp)):
                self.record_flaky(wp, self.run["work_packages"][wp]["blocker"])
        self.fixed_since_review |= set(by)
        self.fixed_since_qa |= set(by)
        self.sources_since_qa |= {d.get("source") for d in defects}
        return out

    def note_retried(self, verification):
        """What a verification passed but a person should see: each phase that passed only on its retry (design 0076,
        issue 241), and the run's test files that no suite runs (design 0097, issue 312)."""
        unrun = verification.get("unrun_tests") if isinstance(verification, dict) else None
        if isinstance(unrun, list):
            self.unrun_pending = [unrun_item(unrun)] if unrun else []
        flaky = verification.get("flaky") if isinstance(verification, dict) else None
        for f in (f for f in flaky if isinstance(f, dict)) if isinstance(flaky, list) else []:
            item = {"type": "flaky test", "severity": "medium", "tier": "finish", "wp": None,
                    "problem": RETRIED_PROBLEM, "phase": f.get("phase"), "tests": f.get("tests")}
            if item not in self.flaky_pending:
                self.flaky_pending.append(item)
        return verification

    def record_flaky(self, wp, blocker):
        """A flaky claim with evidence ends the package's fixing and goes to a person (design 0049)."""
        self.run["flaky_claims"].append({"wp": wp, "fix_cycle": self.run["fix_cycles"], "tests": blocker.get("missing"),
                                         "evidence": blocker.get("options")})
        self.flaky_pending.append({"type": "flaky test", "severity": "medium", "tier": "floor", "wp": wp,
                                   "problem": FLAKY_PROBLEM, "tests": blocker.get("missing"),
                                   "evidence": blocker.get("options")})
        self.fix_count[wp] = self.fix_limit(wp)

    # ---------- the budget, in model agent calls ----------
    def budget_at_start(self):
        """A stop when the budget cannot pay for wave 0, every package once, both reviewers, QA and the docs."""
        plan, most = self.plan, self.plan.get("max_agent_calls")
        if most is None:
            return None
        wave0 = 2 if (self.start_wave is None or self.amended) and plan["acceptance"] and plan["type"] != "refactor" else 0
        by_wave = first_wave_only({int(k): v for k, v in plan["work_packages"].items()}, self.start_wave, self.only_wps)
        packages = sum(len(wps) for w, wps in by_wave.items() if self.start_wave is None or w >= self.start_wave)
        minimum = wave0 + packages + review_calls(len(plan["wave_of"])) + 1 + (1 if plan.get("docs") else 0)
        if minimum <= most:
            return None
        return self.stop("budget", f"the budget of {most} agent calls cannot fund the run: it needs at least {minimum}")

    def cycle_cost(self, defects):
        """The agent calls a fix cycle of these defects takes, with the review, QA and docs after it."""
        packages = set(self.group_by_wp(defects))
        scope = packages | self.fixed_since_review
        reviewers = (review_calls(len(self.plan["wave_of"])) if not self.reviewed else
                     sum(1 for axis in AXES if any(f.get("wp") in scope for f in self.last_confirmed[axis])))
        later = self.launches or (0 if self.checking is None else self.packages_after(self.checking))
        return len(packages) + later + reviewers + 1 + (1 if self.plan.get("docs") else 0)

    def budget_for_cycle(self, defects):
        """A stop, with the cycle's defects in pending, when the cycle and the review and QA after it do not fit."""
        most = self.plan.get("max_agent_calls")
        if most is None:
            return None
        needed = self.cycle_cost(defects)
        left = most - self.run["agent_calls"]
        if needed <= left:
            return None
        self.run["pending"] = self.run["pending"] + [{"type": "over budget", **d} for d in defects]
        return self.stop("budget", f"the budget of {most} agent calls cannot fund another fix cycle and the review "
                                   f"and QA after it: {needed} needed, {left} left")

    def review_stage(self, post):
        """The first review of the run is full; every later one re-reviews what the fixes since were meant to close."""
        before = self.run["agent_calls"]
        out = self.re_review(post) if self.reviewed else self.review(post)
        self.run["review_cost"]["calls"] += self.run["agent_calls"] - before  # design 0099, issue 334
        return out

    def reviewed_now(self, by_axis):
        """What the next review starts from: these confirmed findings, and no package fixed since."""
        self.reviewed, self.last_confirmed = True, by_axis
        self.fixed_since_review, self.fix_count_at_review = set(), dict(self.fix_count)

    def re_review(self, post):
        """Each axis re-reviews its open findings (the previous review's confirmed ones of the packages fixed since)
        against the fixes' diffs, by fingerprint, without verifiers. A missing verdict is NOT_ADDRESSED; what is new
        goes to pending and never starts a fix cycle. Returns {"confirmed": [...]} or {"stopped": <result>}."""
        self.phase("Review")
        scope = self.fixed_since_review
        open_ = {axis: [f for f in self.last_confirmed[axis] if f.get("wp") in scope] for axis in AXES}
        diffs = ", ".join(f".claude/state/runs/{wp}.fix-{n}.diff" for wp in sorted(scope)
                          for n in range(self.fix_count_at_review.get(wp, 0) + 1, self.fix_count.get(wp, 0) + 1))
        asked = [axis for axis in AXES if open_[axis]]
        reports = dict(zip(asked, self.parallel([
            (lambda axis=axis: self.call(REVIEW_SOURCES[axis], f"{REVIEW_SOURCES[axis]} (re-review)", render(
                self.prompts["re_review"], axis=AXIS_NAMES[axis], findings=compact(open_[axis]), diffs=diffs,
                rules=self.rules if axis == "standards" else ""), "REVIEW", schema=RE_REVIEW_SCHEMA))
            for axis in asked])))
        for axis in asked:
            if not reports[axis]:
                return {"stopped": self.stop("review", NO_RE_REVIEW[axis])}
        record, new = {}, []
        for axis in AXES:
            report = reports.get(axis) or {}
            said = {v.get("fingerprint"): v for v in report.get("verdicts") or [] if isinstance(v, dict)}
            addressed = [f for f in open_[axis] if said.get(f["fingerprint"], {}).get("verdict") == "ADDRESSED"]
            record[axis] = {"confirmed": [left_open(f, said) if f in open_[axis] else f for f in self.last_confirmed[axis]
                                          if f not in addressed], "refuted": [], "advisory": [], "addressed": addressed}
            new += [{**f, "axis": axis} for f in report.get("new_findings") or [] if isinstance(f, dict)]
        record["standards"]["waived"] = []
        for f in new:
            item = {"type": "new finding", "source": REVIEW_SOURCES[f["axis"]], **f}
            if not any(pending_key(p) == pending_key(item) for p in self.new_pending):
                self.new_pending.append(item)
        self.run["review"] = {"scoped": True, **record, **{k: record["spec"][k] + record["standards"][k]
                                                           for k in ("confirmed", "refuted", "advisory")},
                              "waived": [], "new": new, "opened": self.ok(post[1] if len(post) > 1 else None),
                              "callers": 0, "failure_paths": (self.run["review"] or {}).get("failure_paths") or []}
        return self.close_review({axis: record[axis]["confirmed"] for axis in AXES})

    def check_pins(self, by_axis):
        """The Standards findings an acceptance test pins leave the fix queue: each becomes a pending item. One lone
        gate call, and only when some finding may be pinned; a step that fails or answers no JSON pins nothing."""
        root, standards, pinned = self.plan.get("root"), by_axis["standards"], []
        args = pinned_args(standards, root)
        if args:
            st = self.step(self.seq(["pinned " + " ".join(args)], "pinned"), 0)
            standards, pinned = split_pinned(standards, root, lines_json(st["output"]) if self.ok(st) else None)
            for item in map(conflict_item, pinned):
                if not any(pending_key(p) == pending_key(item) for p in self.conflict_pending):
                    self.conflict_pending.append(item)
        review = self.run["review"]
        review["standards"].update({"confirmed": standards, "pinned": pinned})
        review["confirmed"] = by_axis["spec"] + standards
        return {"spec": by_axis["spec"], "standards": standards}

    def close_review(self, by_axis):
        by_axis = self.check_pins(by_axis)
        confirmed = by_axis["spec"] + by_axis["standards"]
        self.reviewed_now(by_axis)
        after = self.seq([f"close-stage review REVIEW={'fail' if confirmed else 'pass'}", "open-stage qa"], "close-stage review")
        if not self.ok(self.step(after, 0)):
            return {"stopped": self.stop("review", "files changed during the review stage (the reviewer must not write)")}
        return {"confirmed": confirmed}

    def qa_stage(self):
        """QA's pass: whole the first time. After fixes, a re-check of the packages fixed since its last pass; or no
        call at all, its report standing, when every defect fixed since came from the standards reviewer. Returns
        the report that stands, or None when QA gave none."""
        run, sources = self.run, self.sources_since_qa
        self.phase("QA")
        # A report the environment blocked validated nothing: it is never kept, and never re-checked in part.
        full = not run["qa"] or not sources or qa_environment_blocked(run["qa"])
        mode = "full" if full else "kept" if sources == {"standards-reviewer"} else "scoped"
        if mode == "full":
            guides = guides_sentence(self.plan.get("qa_guides") or [])
            template, at_end = qa_texts(self.prompts["qa"], self.owes_full)
            report = self.call("qa", "qa", render(template, guides=guides, rules=self.rules) + at_end, "QA")
        elif mode == "scoped":
            scope = sorted(self.fixed_since_qa)
            diffs = ", ".join(f".claude/state/runs/{wp}.fix-{n}.diff" for wp in scope
                              for n in range(self.fix_count_at_qa.get(wp, 0) + 1, self.fix_count.get(wp, 0) + 1))
            template, at_end = qa_texts(self.prompts["qa_recheck"], self.owes_full)
            report = self.call("qa", "qa (re-check)", render(
                template, wps=", ".join(scope), diffs=diffs, defects=compact(run["qa"]["defects"]),
                rules=self.rules) + at_end, "QA", resume=True)
        if mode != "kept":
            if not report:
                return None
            run["qa"] = report
            self.fixed_since_qa, self.fix_count_at_qa, self.sources_since_qa = set(), dict(self.fix_count), set()
        run["qa_passes"].append({"mode": mode, "status": run["qa"]["status"], "defects": len(run["qa"]["defects"])})
        return run["qa"]

    def failed_verification(self, v):
        """A failed verification (design 0036): ("post", post) when QA's report clears it, so the review follows;
        ("again", post) after a fix cycle; ("end", result) when the run stops or ends. The packages that own what a
        failing phase mentions, or the package of an open QA defect a failing line names, get it as a defect; if
        nobody owns it, a person decides."""
        run = self.run
        self.record_verification_failure(run["verification"])
        triage = self.triaged()
        self.note_security()
        if triage["all_cleared"]:
            return self.cleared(v)
        defects = self.verification_defects(self.without_left(without_cleared(run["verification"], triage["cleared"])))
        owned = {d["wp"] for d in defects}
        defects += [d for d in triage["defects"] if d["wp"] in self.plan["wave_of"] and d["wp"] not in owned]
        if not defects:
            repaired = self.leave_security(v, triage) if self.left_before(triage) else None
            repaired = repaired or self.repair_qa_tests(run["verification"]) or self.repair_at_tests(run["verification"])
            repaired = repaired or self.leave_security(v, triage)
            return repaired or ("end", self.stop("verification", verification_stop_detail(
                run["verification"], triage["open"], self.run_rest())))
        eligible = self.split_by_limit(defects)
        run["pending"] = self.pending_now()
        left = None if eligible else self.leave_security(v, triage)
        if left:
            return left
        if not eligible:
            run["detail"] = self.run_rest()[2:] or run.get("detail")
            if self.plan.get("docs"):
                run["docs"] = {"skipped": docs_skip_reason([], (run["qa"] or {}).get("status"), run["pending"],
                                                           self.blocking)}
            return "end", run
        stopped = self.side_repairs(run["verification"], eligible)  # design 0095
        if stopped:
            return "end", stopped
        self.scope_next = sorted({d["wp"] for d in eligible})
        fixed = self.fix_cycle(eligible, False)
        if fixed.get("stopped"):
            return "end", fixed["stopped"]
        return "again", fixed["post"]

    def judge(self, post):
        plan, run = self.plan, self.run
        while True:
            self.phase("Verification")
            v = post[0] if post else None
            if not v:
                return self.stop("verification", LOST)
            run["verification"] = self.note_retried(lines_json(v["output"]))
            if not self.ok(v):
                kind, value = self.failed_verification(v)
                if kind == "end":
                    return value
                post = value
                if kind == "again":
                    continue
            else:
                self.security_pending = []
            self.forget_verified(v)
            reviewed = self.review_stage(post)
            if "stopped" in reviewed:
                return reviewed["stopped"]
            reviewed = self.repair_test_files(reviewed["confirmed"])  # design 0046
            if "stopped" in reviewed:
                return reviewed["stopped"]
            confirmed = reviewed["confirmed"]

            qa = self.qa_stage()
            if not qa:
                return self.stop("qa", "QA returned no report")

            def blocking_impl(d):
                return d["kind"] == "implementation" and blocks(d, self.blocking)
            impl = ([{"source": REVIEW_SOURCES[f["axis"]], **f} for f in confirmed]
                    + [{"source": "qa", **d} for d in qa["defects"] if blocking_impl(d)])
            impl = [d for d in impl if d["wp"] in plan["wave_of"]]
            impl += self.red_minor(qa, impl)
            design = [d for d in qa["defects"] if d["kind"] == "design"]
            unassigned = [d for d in confirmed + [d for d in qa["defects"] if blocking_impl(d)] if d["wp"] not in plan["wave_of"]]
            baseline = ([{"type": "design", **d} for d in design] + [{"type": "no WP", **d} for d in unassigned]
                        + self.needs_review + [self.needs_item("qa", i) for i in qa.get("needs_validation") or []]
                        + qa_not_run_items(qa) + red_test_items(qa) + self.red_left(qa) + guide_step_items(qa))
            close_qa = f"close-stage qa QA={'pass' if qa['status'] == 'PASS' else 'fail'}"

            self.qa_pending, self.stuck_pending = baseline, []  # judged: the next line lists what is open
            eligible = self.split_by_limit(impl) if impl else []
            run["pending"] = self.pending_now()
            if not eligible:
                kind, value = self.end_run(self.close_mechanical(impl), qa, close_qa)  # design 0062
                if kind == "end":
                    return value
                post = value
                continue

            first_wave = self.waves_of(self.group_by_wp(eligible))[0]
            fin = self.close_seq([close_qa, f"open-stage {first_wave}"], "close-stage qa")
            if not self.ok(self.step(fin, 0)):
                stopped = self.qa_outside_zone(self.step(fin, 0), first_wave)
                if stopped:
                    return stopped
            elif not self.ok(self.step(fin, 1)):
                return self.stop(f"fix wave {first_wave}", "the stage could not be opened")
            fixed = self.fix_cycle(eligible, True)
            if fixed.get("stopped"):
                return fixed["stopped"]
            post = fixed["post"]

    def qa_outside_zone(self, closed, first_wave):
        """QA's close failed while it reported owned defects: when only for files outside its zone, they become a
        pending item and the fix wave opens (design 0041); any other failure stops. None means go on."""
        output = (closed or {}).get("output")
        if not only_outside_zone(output):
            return self.stop("qa", "files changed during the QA stage outside its zone")
        files = outside_zone_files(output)
        if not any(p["files"] == files for p in self.outside_zone_pending):
            self.outside_zone_pending.append({"type": "outside zone", "severity": "high", "zone": "QA", "files": files,
                                              "problem": OUTSIDE_ZONE_PROBLEM})
        self.run["pending"] = self.pending_now()
        opened = self.seq_retry([f"open-stage {first_wave}"], f"open-stage {first_wave}")
        if not self.ok(self.step(opened, 0)):
            return self.stop(f"fix wave {first_wave}", "the stage could not be opened")
        return None

    def document(self, steps):
        """Living documentation. `steps`: the [codemap, open-stage docs] results that came with the call that closed QA."""
        run, plan = self.run, self.plan
        self.phase("Documentation")

        def note(problem, severity="medium", **more):
            run["pending"].append({"type": "documentation", "severity": severity, "problem": problem, **more})
        run["docs"] = {"codemap": None, "report": None, "ownership_ok": False, "check": None}
        i = 0
        if plan.get("codemap"):
            cm, i = self.step({"steps": steps}, i), i + 1
            run["docs"]["codemap"] = lines_json(cm["output"]) if self.ok(cm) else None
        if not self.ok(self.step({"steps": steps}, i)):
            note("the documentation stage could not be opened")
            return
        doc = self.call("doc-updater", "doc-updater", self.prompts["doc_updater"], "DOCS")
        fin = self.seq([f"close-stage docs DOCS={'done' if doc and doc.get('status') == 'DONE' else 'blocker'}", "docs-check"],
                       "close-stage docs")
        close, check = self.step(fin, 0), self.step(fin, 1)
        run["docs"].update(report=doc, ownership_ok=self.ok(close))
        run["docs"]["check"] = lines_json(check["output"]) if check else None
        if self.ok(close) and not run["docs"]["check"]:
            note("the documentation check did not run or its output could not be read")
        if self.recheck_docs(doc, close):  # design 0090
            note("the project's checks fail on the documentation", "high", checks=run["docs"]["check"]["checks"])
        run["stages"].append({"stage": "documentation", "ok": run["docs"]["ownership_ok"] and self.ok(check),
                              "check": close["output"]})
        ghost = self.unchanged_claims(doc, close and close["output"], "DOCS")
        if doc and doc.get("status") == "DONE" and ghost:
            note("the doc-updater claims changes that are not on disk", files=ghost)
        if not doc or doc.get("status") != "DONE":
            note(f"doc-updater blocked: {doc.get('blocker')}" if doc else "the doc-updater returned no report")
        elif not run["docs"]["ownership_ok"]:
            note("the doc-updater wrote outside its zone (see docs.check)", "high")
        broken = (run["docs"]["check"] or {}).get("broken") or []
        if broken:
            note(f"{len(broken)} broken link(s) or path(s) in the documentation", broken=broken)
        if doc and doc.get("unverified"):
            note("claims the doc-updater could not verify", "low", unverified=doc["unverified"])

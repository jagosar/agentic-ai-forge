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
    QA_NOT_RUN_DETAIL, blocks, claims_unseen, docs_safe, conflict_item, owned, pinned_args, qa_environment_blocked,
    qa_not_run_items, qa_triage, red_test_items, guide_step_items, split_by_owner, split_pinned, verification_evidence, waiver_for, with_fingerprints
)
from pipeline_parts import (  # noqa: F401 - re-exported: launch.py and the tests read them as pipeline.<name>
    lines_json, compact, PLACEHOLDER_RE, render, brief, threaded, WAVE_TAIL, ANSWERED, RETRY_OUTPUT, NOT_RUN_RE,
    open_command, first_wave_only, WP_WORD_RE, AC_WORD_RE, diffs_read, weak_test,
    HOOKS_DEAD, LOST, Halted, CALLERS_PROMPT, CALLERS_TRUNCATED, callers_of, CONCERNS_PROMPT, wave_states,
    failing_lines, gate_line, concern_item, untested_items, not_run, missing_context, pending_key, REVIEW_SOURCES,
    AXES, AXIS_NAMES, NO_RE_REVIEW, RE_REVIEW_SCHEMA, POINTED_RULES, rules_of, acceptance_blocked,
    OUTSIDE_ZONE_PROBLEM, outside_zone_files, only_outside_zone, NO_OWNER, open_defects_note, verification_stop_detail,
    gate_timeout_note, BASELINE_ERROR, FLAKY_PROBLEM, RETRIED_PROBLEM, is_flaky, guides_sentence, RELAUNCH,
    RELAUNCH_AMENDED, wave0_texts, concerns_prompt, concern_verdicts)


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
        self.qa_pending = []  # the last QA's design and no-WP items: they stay listed whatever comes after
        self.outside_zone_pending = []  # files QA left outside its zone: kept across QA rounds (design 0041)
        self.conflict_pending = []  # Standards findings an acceptance test pins: listed, never fixed in this run
        self.needs_review = []  # the last review's needs-validation items
        self.concern_pending = []  # DONE_WITH_CONCERNS doubts, kept across cycles and handed to every review
        self.audit_pending, self.unread_pending = [], []  # weak tests (design 0088); unread review diffs (0090)
        self.context_given = set()  # packages already re-dispatched once with the whole document
        self.repaired_waves = set()  # the acceptance repair runs once per wave (designs 0032, 0082)
        self.test_files_repaired = False  # the test-file repair runs once per run (design 0046)
        self.qa_tests_repaired = False  # the QA test repair runs once per run (design 0062)
        self.at_tests_repaired = False  # the repair of old acceptance tests, once per run (design 0064)
        self.scope_next = None  # the packages the next post-fix verify is scoped to (design 0063)
        # The review after the first full one is scoped: the confirmed findings of the packages fixed since then.
        self.reviewed, self.fixed_since_review, self.fix_count_at_review = False, set(), {}
        # QA after its first pass re-checks the packages fixed since, unless only Standards findings were fixed.
        self.fixed_since_qa, self.fix_count_at_qa, self.sources_since_qa = set(), {}, set()
        self.last_confirmed = {axis: [] for axis in AXES}
        self.new_pending = []  # what a re-review found that was not open: listed, never fixed in this run
        self.run = {"result": "REVIEW", "stages": [], "baseline": None, "work_packages": {}, "verification": None,
                    "review": None, "qa": None, "test_audit": None, "docs": None, "fix_cycles": 0, "pending": [],
                    "not_checked": [], "gate_denials": {}, "verification_failures": [], "agent_calls": 0,
                    "environment_retries": [], "qa_passes": [], "acceptance_repairs": [], "qa_known_failures": [],
                    "gate_timeouts": [], "test_file_repairs": [], "flaky_claims": [], "verifier_model": None,
                    "qa_test_repairs": [], "mechanical_closed": [], "at_test_repairs": []}

    # ---------- utilities ----------
    def stop(self, stage, detail, **extra):
        detail += gate_timeout_note(self.run["gate_timeouts"])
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
        return [*self.qa_pending, *self.outside_zone_pending, *self.limit_pending, *self.flaky_pending,
                *self.conflict_pending, *concern_verdicts(self.concern_pending, []), *self.new_pending,
                *self.audit_pending, *self.unread_pending]

    def split_by_limit(self, defects):
        eligible = []
        for d in defects:
            if self.fix_count.get(d["wp"], 0) < self.plan["max_fix_cycles"]:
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
            acs = info.get("acs") or []
            out.append({"source": "verification", "severity": "high", "wp": wp, "file": (info.get("files") or [""])[0],
                        "problem": f"verification fails ({', '.join(info.get('phases') or [])})"
                                   + (f" on {', '.join(acs)}" if acs else ""),
                        "evidence": verification_evidence(v, wp, self.plan["wave_of"])})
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
                    if attempt > 1:
                        history = self.fix_history.get(wp, [])
                        previous = history[-2] if len(history) >= 2 else None
                        retry = render(self.prompts["fix_retry"], attempt=attempt, max=plan["max_fix_cycles"],
                                       previous=compact(previous),
                                       diff=f".claude/state/runs/{wp}.fix-{attempt - 1}.diff")
                    prompt = render(self.prompts["fix"], wp=wp, brief=brief(wp), defects=compact(defects_by_wp[wp]),
                                    retry=retry)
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
        marks = wave_states(wp_ids, reports, self.fix_count if defects_by_wp else None)
        return f"close-stage {wave} {' '.join(marks)}{' --fix' if defects_by_wp else ''}"

    def attempt_options(self, wp):
        """The last allowed fix attempt (2 or later) runs on the escalation model, fresh; any other continues the
        package's session. The prompt is the same either way."""
        attempt, model = self.fix_count.get(wp, 0) + 1, self.plan.get("escalation_model")
        if attempt >= 2 and attempt == self.plan["max_fix_cycles"] and model:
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
            tail = self.verify_tail()
            return {"post": (tail and tail["steps"]) or []}
        for i, wave in enumerate(waves):
            if not opened:
                only = None if fixing or wave != self.start_wave else self.only_wps
                open_ = self.seq_retry([open_command(wave, only)], f"open-stage {wave}")
                if not self.ok(self.step(open_, 0)):
                    return {"stopped": self.stop(f"{'fix ' if fixing else ''}wave {wave}", "the stage could not be opened")}
            close_cmd = self.launch_wave(wave, by_wave[wave], defects_by_wp)
            last = i == len(waves) - 1
            res = self.seq([close_cmd] + ([] if last else [f"open-stage {waves[i + 1]}"]), f"close-stage {wave}")
            close = self.step(res, 0)
            if not close:
                return {"stopped": self.stop(f"fix wave {wave}" if fixing else f"wave {wave}", LOST)}
            good = self.ok(close)
            self.run["stages"].append({"stage": f"wave {wave} (fix)" if fixing else f"wave {wave}", "ok": good,
                                       "check": close["output"]})
            self.add_gate_denials(close["output"])
            repaired = False
            if not good and not fixing:
                out = self.repair_acceptance(wave, by_wave[wave], close["output"])
                if out and out.get("stopped"):
                    return out
                repaired = good = bool(out)
            if not good:
                return {"stopped": self.stop(f"fix wave {wave}" if fixing else f"wave {wave}",
                                             "the fix ended with blockers or writes outside ownership" if fixing
                                             else "the wave ended with blockers, missing reports or writes outside ownership")}
            if not fixing:
                self.wave_done(wave)
            if last:
                tail = self.verify_tail()
                return {"post": (tail and tail["steps"]) or []}
            if repaired:  # the close that failed carried the next open-stage, which did not run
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
        waves = self.waves_of(by)
        by_wave = {w: sorted(wp for wp in by if self.plan["wave_of"][wp] == w) for w in waves}
        out = self.run_waves(waves, by_wave, by, opened)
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
        """Each phase verification passed only on its retry goes to a person (design 0076, issue 241)."""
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
        self.fix_count[wp] = self.plan["max_fix_cycles"]

    # ---------- the budget, in model agent calls ----------
    def budget_at_start(self):
        """A stop when the budget cannot pay for wave 0, every package once, both reviewers, QA and the docs."""
        plan, most = self.plan, self.plan.get("max_agent_calls")
        if most is None:
            return None
        wave0 = 2 if (self.start_wave is None or self.amended) and plan["acceptance"] and plan["type"] != "refactor" else 0
        by_wave = first_wave_only({int(k): v for k, v in plan["work_packages"].items()}, self.start_wave, self.only_wps)
        packages = sum(len(wps) for w, wps in by_wave.items() if self.start_wave is None or w >= self.start_wave)
        minimum = wave0 + packages + 2 + 1 + (1 if plan.get("docs") else 0)
        if minimum <= most:
            return None
        return self.stop("budget", f"the budget of {most} agent calls cannot fund the run: it needs at least {minimum}")

    def budget_for_cycle(self, defects):
        """A stop, with the cycle's defects in pending, when the cycle and the review and QA after it do not fit."""
        most = self.plan.get("max_agent_calls")
        if most is None:
            return None
        packages = set(self.group_by_wp(defects))
        scope = packages | self.fixed_since_review
        reviewers = (len(AXES) if not self.reviewed else
                     sum(1 for axis in AXES if any(f.get("wp") in scope for f in self.last_confirmed[axis])))
        needed = len(packages) + reviewers + 1 + (1 if self.plan.get("docs") else 0)
        left = most - self.run["agent_calls"]
        if needed <= left:
            return None
        self.run["pending"] = self.run["pending"] + [{"type": "over budget", **d} for d in defects]
        return self.stop("budget", f"the budget of {most} agent calls cannot fund another fix cycle and the review "
                                   f"and QA after it: {needed} needed, {left} left")

    def review_stage(self, post):
        """The first review of the run is full; every later one re-reviews what the fixes since were meant to close."""
        return self.re_review(post) if self.reviewed else self.review(post)

    def reviewed_now(self, by_axis):
        """What the next review starts from: these confirmed findings, and no package fixed since."""
        self.reviewed, self.last_confirmed = True, by_axis
        self.fixed_since_review, self.fix_count_at_review = set(), dict(self.fix_count)

    def review(self, post):
        """Both reviewers in parallel, one verifier per finding that blocks, the record per axis (never reranked).
        Returns {"confirmed": [...]} or {"stopped": <result>}."""
        self.phase("Review")
        concerns = concerns_prompt(self.concern_pending)  # design 0094: only concerns still without a verdict
        found, truncated = callers_of(post[2] if len(post) > 2 else None)
        callers = ("" if not found else render(CALLERS_PROMPT, items=compact(found),
                                               truncated=CALLERS_TRUNCATED if truncated else ""))
        prompts = (render(self.prompts["reviewer"], concerns=concerns, callers=callers),
                   render(self.prompts["standards_reviewer"], rules=self.rules))
        spec_r, std_r = self.parallel([lambda: self.call("reviewer", "reviewer", prompts[0], "REVIEW"),
            lambda: self.call("standards-reviewer", "standards-reviewer", prompts[1], "REVIEW")])
        if not spec_r:
            return {"stopped": self.stop("review", "the reviewer returned no report")}
        if not std_r:
            return {"stopped": self.stop("review", "the standards reviewer returned no report")}
        spec_r, std_r = self.read_unread(post, spec_r, std_r, prompts)  # design 0090
        self.concern_pending = concern_verdicts(self.concern_pending, spec_r.get("concern_verdicts"), spec_r["findings"])
        waivers = self.plan.get("waivers") or []
        marked = with_fingerprints([{**f, "axis": "spec"} for f in spec_r["findings"]]
                                   + [{**f, "axis": "standards"} for f in std_r["findings"]])
        axes = {"spec": marked[:len(spec_r["findings"])], "standards": marked[len(spec_r["findings"]):]}
        own = lambda items: owned(items, self.plan.get("owners"), self.plan.get("root"))  # noqa: E731 - issue 159
        waived = own([{**f, "waiver": w["reason"]} for f in axes["standards"] for w in [waiver_for(f, waivers)] if w])
        graves = [f for f in axes["spec"] + axes["standards"] if blocks(f, self.blocking, waivers)]
        ask = lambda f: self.call("verifier", f"verify {f['file']}", render(self.prompts["verifier"],  # noqa: E731
                                  finding=compact(f)), "REVIEW", model=self.plan.get("verifier_model"))
        verdicts = self.parallel([lambda f=f: ask(f) for f in graves])
        # A finding is only dismissed if the verifier refutes it with confidence. Uncertainty never downgrades a blocker.
        refuted = [f for f, vd in zip(graves, verdicts)
                   if vd and vd.get("is_real") is False and vd.get("confidence", 0) >= self.refute_confidence]
        record = {}
        for axis, items in axes.items():
            mine = [f for f in graves if f["axis"] == axis]
            confirmed = split_by_owner([f for f in mine if f not in refuted], self.plan.get("owners"), self.plan.get("root"))
            record[axis] = {"confirmed": confirmed, "refuted": own([f for f in mine if f in refuted]),
                            "advisory": own([f for f in items if f not in graves and not waiver_for(f, waivers)])}
        record["standards"]["waived"] = waived
        self.run["review"] = {"scoped": False, **record, **{k: record["spec"][k] + record["standards"][k]
                                                            for k in ("confirmed", "refuted", "advisory")},
                              "waived": waived, "opened": self.ok(post[1] if len(post) > 1 else None),
                              "callers": len(found), "diffs_read": diffs_read(spec_r, std_r)}
        self.needs_review = [self.needs_item("reviewer", i) for i in spec_r.get("needs_validation") or []]
        return self.close_review({axis: record[axis]["confirmed"] for axis in AXES})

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
            said = {v.get("fingerprint"): v.get("verdict") for v in report.get("verdicts") or [] if isinstance(v, dict)}
            addressed = [f for f in open_[axis] if said.get(f["fingerprint"]) == "ADDRESSED"]
            record[axis] = {"confirmed": [f for f in self.last_confirmed[axis] if f not in addressed], "refuted": [],
                            "advisory": [], "addressed": addressed}
            new += [{**f, "axis": axis} for f in report.get("new_findings") or [] if isinstance(f, dict)]
        record["standards"]["waived"] = []
        for f in new:
            item = {"type": "new finding", "source": REVIEW_SOURCES[f["axis"]], **f}
            if not any(pending_key(p) == pending_key(item) for p in self.new_pending):
                self.new_pending.append(item)
        self.run["review"] = {"scoped": True, **record, **{k: record["spec"][k] + record["standards"][k]
                                                           for k in ("confirmed", "refuted", "advisory")},
                              "waived": [], "new": new, "opened": self.ok(post[1] if len(post) > 1 else None),
                              "callers": 0}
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
            report = self.call("qa", "qa", render(self.prompts["qa"], guides=guides, rules=self.rules), "QA")
        elif mode == "scoped":
            scope = sorted(self.fixed_since_qa)
            diffs = ", ".join(f".claude/state/runs/{wp}.fix-{n}.diff" for wp in scope
                              for n in range(self.fix_count_at_qa.get(wp, 0) + 1, self.fix_count.get(wp, 0) + 1))
            report = self.call("qa", "qa (re-check)", render(
                self.prompts["qa_recheck"], wps=", ".join(scope), diffs=diffs, defects=compact(run["qa"]["defects"]),
                rules=self.rules), "QA", resume=True)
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
        triage = qa_triage(run["verification"], run["qa"])
        for k in triage["known"]:
            if not any(x["phase"] == k["phase"] and x["line"] == k["line"] for x in run["qa_known_failures"]):
                run["qa_known_failures"].append({"fix_cycle": run["fix_cycles"], **k})
        if triage["all_cleared"] and str(v.get("cmd")).startswith("verify --scope"):  # design 0063: confirm it
            return "again", (self.full_verify() or {}).get("steps") or []
        if triage["all_cleared"]:
            res = self.seq(["open-stage review", "callers"], "open-stage review")
            if not self.ok(self.step(res, 0)):
                return "end", self.stop("verification", "the review stage could not be opened")
            return "post", [v] + res["steps"]
        defects = self.verification_defects(without_cleared(run["verification"], triage["cleared"]))
        owned = {d["wp"] for d in defects}
        defects += [d for d in triage["defects"] if d["wp"] in self.plan["wave_of"] and d["wp"] not in owned]
        if not defects:
            repaired = self.repair_qa_tests(run["verification"]) or self.repair_at_tests(run["verification"])
            return repaired or ("end", self.stop("verification", verification_stop_detail(run["verification"],
                                                                                          triage["open"])))
        eligible = self.split_by_limit(defects)
        run["pending"] = self.pending_now()
        if not eligible:
            return "end", run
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
            design = [d for d in qa["defects"] if d["kind"] == "design"]
            unassigned = [d for d in confirmed + [d for d in qa["defects"] if blocking_impl(d)] if d["wp"] not in plan["wave_of"]]
            baseline = ([{"type": "design", **d} for d in design] + [{"type": "no WP", **d} for d in unassigned]
                        + self.needs_review + [self.needs_item("qa", i) for i in qa.get("needs_validation") or []]
                        + qa_not_run_items(qa) + red_test_items(qa) + guide_step_items(qa))
            close_qa = f"close-stage qa QA={'pass' if qa['status'] == 'PASS' else 'fail'}"

            eligible = self.split_by_limit(impl) if impl else []
            self.qa_pending = baseline
            run["pending"] = self.pending_now()
            if not eligible:
                impl = self.close_mechanical(impl)  # design 0062
                run["detail"] = QA_NOT_RUN_DETAIL if qa_environment_blocked(qa) else run.get("detail")
                run["result"] = ("REVIEW" if impl or qa["status"] == "BLOCKER"
                                 or any(blocks(p, self.blocking) for p in run["pending"]) else "OK")
                docs = plan.get("docs") and (run["result"] == "OK" or docs_safe(
                    impl, qa["status"], run["pending"], self.blocking))
                fin = self.close_seq([close_qa] + ((["codemap"] if plan.get("codemap") else []) + ["open-stage docs"] if docs else []),
                               "close-stage qa")
                if not self.ok(self.step(fin, 0)):
                    return self.stop("qa", "files changed during the QA stage outside its zone")
                if docs:
                    self.document(fin["steps"][1:])
                    if any(blocks(p, self.blocking) for p in run["pending"]):
                        run["result"] = "REVIEW"
                return run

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

"""The test-author's repairs, as a mixin of the Python engine's Pipeline (designs 0032 and 0046).

The acceptance repair: a wave blocked only by the acceptance tests sends the test-author to fix them, once per wave.
The test-file repair: a confirmed review finding on an acceptance file that no package owns sends the test-author to
fix it, once per run; the acceptance suite must stay green and a clean-context re-review checks each finding against
the test-author's diff. Both mirror agentic-implement.js. The mixin uses Pipeline's step, ok, seq, seq_retry,
close_seq, call, stop, launch_wave and add_gate_denials; it never imports pipeline (no cycle).
"""
from findings import blocks, mechanical_args, mechanical_key, owned
from pipeline_parts import (
    AXES, AXIS_NAMES, LOST, RE_REVIEW_SCHEMA, REVIEW_SOURCES, WAVE_TAIL, VERIFY_HEAD, VERIFY_TAIL, acceptance_blocked,
    brief, compact,
    lines_json, pending_key, render
)

AT_DIFF = ".claude/state/runs/AT.fix-1.diff"  # the test-author's changes, written by close-stage acceptance --fix
NOT_REOPENED = "the acceptance stage could not be reopened to fix its findings"
FIX_FAILED_CLOSE = "the test-author's fix did not pass the close of the acceptance stage (see stages)"
REVIEW_WROTE = "files changed during the review stage (the reviewer must not write)"
QA_NOT_OPENED = "the QA stage could not be opened to repair its tests"
QA_REPAIR_WROTE = "files changed during the QA test repair outside its zone"
AT_NOT_OPENED = "the acceptance stage could not be opened to repair its tests"
AT_REPAIR_FAILED = "the test-author's repair of old tests did not pass the close of the acceptance stage"
UNREAD_PROMPT = ("You left these package diffs unread, as JSON: {unread}. Read each one whole with the Read tool, "
                 "in parts of about 400 lines, report your findings on them and list them in diffs_read.")
UNREAD_KEYS = ("findings", "diffs_read", "needs_validation", "concern_verdicts")
DOC_CHECKS_PROMPT = ("Fix the documentation you wrote: the project's checks (lint, quality, the acceptance tests "
                     "that read your files) report these lines on your files, as JSON:\n{lines}\n"
                     "Change only what they name.")


def has_read(report, path):
    """Design 0090: a reviewer read `path` (relative), whether it listed it relative, as ./path or absolute."""
    return any(("/" + str(x).replace("\\", "/")).endswith("/" + path) for x in report.get("diffs_read") or [])


class RepairMixin:
    def recheck_docs(self, doc, close):
        """Design 0090 (issue 290): the doc-updater fixes, once, the lines the project's checks report on its files.
        Returns the lines still failing."""
        docs = self.run["docs"]
        lines = (docs["check"] or {}).get("checks") or []
        done = doc and doc.get("status") == "DONE"
        opened = lines and done and self.ok(close) and self.ok(self.step(
            self.seq_retry(["open-stage docs"], "open-stage docs"), 0))
        if opened:
            prompt = DOC_CHECKS_PROMPT.format(lines=compact(lines))
            fix = self.call("doc-updater", "doc-updater (checks)", prompt, "DOCS")
            state = "done" if fix and fix.get("status") == "DONE" else "blocker"
            fin = self.seq([f"close-stage docs DOCS={state}", "docs-check"], "close-stage docs")
            docs["ownership_ok"] = docs["ownership_ok"] and self.ok(self.step(fin, 0))
            again = lines_json(self.step(fin, 1)["output"]) if self.step(fin, 1) else None
            docs["check"] = again or docs["check"]  # an unreadable second check keeps the lines
        return (docs["check"] or {}).get("checks") or []

    def at_lint(self):
        """Design 0090 (issue 277): verify.lint's findings in the acceptance files, when the plan has a lint phase."""
        if "lint" not in (self.plan.get("verify") or []):
            return []
        found = lines_json((self.step(self.seq_retry(["at-lint"], "at-lint"), 0) or {}).get("output"))
        return list((found or {}).get("findings") or [])

    def read_unread(self, post, spec_r, std_r, prompts):
        """Design 0090 (issue 249): each axis that left package diffs of `open-stage review` unread reads them once
        more; what stays unread is a high pending item, so the run never ends OK. Returns the merged reports."""
        opened = lines_json(post[1]["output"]) if len(post) > 1 and post[1] else None
        diffs = [d.get("path") for d in (opened or {}).get("diffs") or [] if isinstance(d, dict)]
        self.unread_pending = []
        axes = ((spec_r, "reviewer", prompts[0]), (std_r, "standards-reviewer", prompts[1]))
        merged = self.parallel([lambda r=r, a=a, p=p: self._read_unread(r, a, diffs, p) for r, a, p in axes])
        self.run["pending"] = self.pending_now()
        return merged

    def _read_unread(self, report, agent_type, diffs, first):
        unread = [p for p in diffs if not has_read(report, p)]
        prompt = f"{first}\n\n{UNREAD_PROMPT.format(unread=compact(unread))}"  # the first review's context too
        again = self.call(agent_type, f"{agent_type} (unread diffs)", prompt, "REVIEW") if unread else None
        merged = dict(report, **{k: (report.get(k) or []) + (again.get(k) or []) for k in UNREAD_KEYS}) if again \
            else report
        left = [p for p in diffs if not has_read(merged, p)]
        if left:
            self.unread_pending.append({"type": "review unread", "severity": "high", "source": agent_type,
                                        "problem": f"{agent_type} did not read these package diffs: {', '.join(left)}",
                                        "diffs": left})
        return merged

    def repair_acceptance(self, wave, wp_ids, output):
        """A wave blocked only by the acceptance tests, once per wave (design 0082): the test-author repairs them,
        then only the blocked packages run again. None when it does not apply; {"stopped"} or {"ok"} otherwise."""
        reports = [self.run["work_packages"].get(wp) for wp in wp_ids]
        blocked = acceptance_blocked(wp_ids, reports)
        strays = "OUTSIDE OWNERSHIP" in str(output or "")
        if wave in self.repaired_waves or not blocked or strays or not self.fits_repair(wave, blocked):
            return None
        self.repaired_waves.add(wave)
        where = f"wave {wave}"
        open_ = self.step(self.seq_retry(["open-stage acceptance"], "open-stage acceptance"), 0)
        if not self.ok(open_):
            return {"stopped": self.stop(where, "the acceptance stage could not be reopened to repair the tests")}
        blockers = [{"wp": wp, "missing": self.run["work_packages"][wp]["blocker"].get("missing")} for wp in blocked]
        prompt = render(self.prompts["test_author_repair"], brief=brief("AT"), wave=wave, blockers=compact(blockers))
        at = self.call("test-author", "test-author (repair)", prompt, "AT")
        status = at.get("status") if at else None
        state = "done" if status == "DONE" else "blocker"
        close = self.step(self.close_seq([f"close-stage acceptance AT={state}"], "close-stage acceptance"), 0)
        self.run["stages"].append({"stage": f"acceptance repair (wave {wave})", "ok": self.ok(close),
                                   "check": close and close["output"]})
        self.run["acceptance_repairs"].append({"wave": wave, "wps": blocked, "test_author": status})
        if status != "DONE" or not self.ok(close):
            return {"stopped": self.stop(where, "the test-author could not repair the acceptance tests")}
        reopen = f"open-stage {wave} --only {','.join(blocked)}"  # design 0084: the close then names only these
        if not self.ok(self.step(self.seq_retry([reopen], f"open-stage {wave}"), 0)):
            return {"stopped": self.stop(where, "the stage could not be opened")}
        again = self.step(self.seq([self.launch_wave(wave, blocked, None)], f"close-stage {wave}"), 0)
        if not again:
            return {"stopped": self.stop(where, LOST)}
        self.run["stages"].append({"stage": f"wave {wave} (after repair)", "ok": self.ok(again),
                                   "check": again["output"]})
        self.add_gate_denials(again["output"])
        if not self.ok(again):
            return {"stopped": self.stop(
                where, "the wave ended with blockers, missing reports or writes outside ownership")}
        return {"ok": True}

    def fits_repair(self, wave, blocked):
        """Whether the budget pays for the repair and the rest of the run, counted as budget_at_start counts it."""
        most = self.plan.get("max_agent_calls")
        if most is None:
            return True
        later = sum(len(ids) for w, ids in self.plan["work_packages"].items() if int(w) > int(wave))
        needed = 1 + len(blocked) + later + len(AXES) + 1 + (1 if self.plan.get("docs") else 0)
        return needed <= most - self.run["agent_calls"]

    def test_file_findings(self, confirmed):
        """The confirmed findings no package owns whose file is in the acceptance zone (design 0046)."""
        at_files = self.plan.get("at_files") or []
        loose = [f for f in confirmed if f.get("wp") not in self.plan["wave_of"]]
        if not at_files or not loose:
            return []
        named = owned(loose, {"AT": at_files}, self.plan.get("root"))
        return [f for f, n in zip(loose, named) if isinstance(n, dict) and n.get("wp") == "AT"]

    def fits_test_files(self, mine):
        most = self.plan.get("max_agent_calls")
        if most is None:
            return True
        axes = len({f.get("axis") for f in mine})
        return 1 + axes + 1 + (1 if self.plan.get("docs") else 0) <= most - self.run["agent_calls"]

    def repair_test_files(self, confirmed):
        """Design 0046: the test-author fixes the confirmed findings on its own files, once per run; the suite stays
        green, a re-review checks each one, and QA's stage is reopened. {"confirmed"} or {"stopped"}."""
        mine = [] if self.test_files_repaired else self.test_file_findings(confirmed)
        if not mine or not self.fits_test_files(mine):
            return {"confirmed": confirmed}
        self.test_files_repaired = True
        if not self.ok(self.step(self.seq_retry(["open-stage acceptance"], "open-stage acceptance"), 0)):
            return {"stopped": self.stop("review", NOT_REOPENED)}
        prompt = render(self.prompts["test_author_findings"], brief=brief("AT"), findings=compact(mine))
        at = self.call("test-author", "test-author (findings)", prompt, "AT")
        status = at.get("status") if at else None
        cmd = ("close-stage acceptance AT=done@1 --expect green --fix" if status == "DONE"
               else "close-stage acceptance AT=blocker")
        close = self.step(self.close_seq([cmd], "close-stage acceptance"), 0)
        self.run["stages"].append({"stage": "acceptance findings", "ok": self.ok(close),
                                   "check": close and close["output"]})
        if status == "DONE" and not self.ok(close):
            return {"stopped": self.stop("review", FIX_FAILED_CLOSE)}
        addressed = []
        if status == "DONE":
            checked = self.re_review_test_files(mine)
            if "stopped" in checked:
                return checked
            addressed = checked["addressed"]
        elif not self.ok(self.step(self.seq_retry(["open-stage qa"], "open-stage qa"), 0)):
            return {"stopped": self.stop("review", "the stage could not be opened")}
        self.forget_addressed(addressed)
        self.run["test_file_repairs"].append({"findings": len(mine), "test_author": status,
                                              "addressed": len(addressed)})
        return {"confirmed": [f for f in confirmed if f not in addressed]}

    def re_review_test_files(self, mine):
        """A clean-context re-review of the test-author's fix, per axis, against its diff; then QA's stage reopens.
        {"addressed": [...]} or {"stopped"}."""
        if not self.ok(self.step(self.seq(["open-stage review"], "open-stage review"), 0)):
            return {"stopped": self.stop("review", "the review stage could not be opened")}
        asked = [axis for axis in AXES if any(f.get("axis") == axis for f in mine)]
        reports = dict(zip(asked, self.parallel([
            (lambda axis=axis: self.call(REVIEW_SOURCES[axis], f"{REVIEW_SOURCES[axis]} (test files)", render(
                self.prompts["re_review"], axis=AXIS_NAMES[axis], findings=compact(
                    [f for f in mine if f.get("axis") == axis]), diffs=AT_DIFF,
                rules=self.rules if axis == "standards" else ""), "REVIEW", schema=RE_REVIEW_SCHEMA))
            for axis in asked])))
        addressed = []
        for axis in asked:
            report = reports.get(axis) or {}
            said = {v.get("fingerprint"): v.get("verdict") for v in report.get("verdicts") or [] if isinstance(v, dict)}
            addressed += [f for f in mine if f.get("axis") == axis and said.get(f.get("fingerprint")) == "ADDRESSED"]
            for f in report.get("new_findings") or []:
                item = {"type": "new finding", "source": REVIEW_SOURCES[axis], **f, "axis": axis}
                if isinstance(f, dict) and not any(pending_key(p) == pending_key(item) for p in self.new_pending):
                    self.new_pending.append(item)
        kept = len(addressed) < len(mine)
        after = self.seq([f"close-stage review REVIEW={'fail' if kept else 'pass'}", "open-stage qa"],
                         "close-stage review")
        if not self.ok(self.step(after, 0)):
            return {"stopped": self.stop("review", REVIEW_WROTE)}
        if not self.ok(self.step(after, 1)):
            return {"stopped": self.stop("review", "the stage could not be opened")}
        return {"addressed": addressed}

    def forget_addressed(self, addressed):
        """The findings the re-review addressed leave the review's record, so a later re-review does not bring them
        back as open."""
        if not addressed:
            return
        for axis in AXES:
            self.last_confirmed[axis] = [f for f in self.last_confirmed[axis] if f not in addressed]
        review = self.run.get("review")
        if isinstance(review, dict):
            for axis in AXES:
                if isinstance(review.get(axis), dict) and isinstance(review[axis].get("confirmed"), list):
                    review[axis]["confirmed"] = [f for f in review[axis]["confirmed"] if f not in addressed]
            if isinstance(review.get("confirmed"), list):
                review["confirmed"] = [f for f in review["confirmed"] if f not in addressed]

    def fits_qa_repair(self):
        most = self.plan.get("max_agent_calls")
        return most is None or 2 + (1 if self.plan.get("docs") else 0) <= most - self.run["agent_calls"]

    def repair_qa_tests(self, verification):
        """A failing test of QA's zone goes back to QA once per run (design 0062, issue 220): ("again", post) after
        the repair, a fix cycle of its defects or a new verify; ("end", result) when the stage fails; None when the
        repair does not apply, so the caller stops as before."""
        found = (verification or {}).get("qa_suspects") if isinstance(verification, dict) else None
        files = found.get("files") if isinstance(found, dict) else None
        if self.qa_tests_repaired or not isinstance(files, list) or not files or not self.fits_qa_repair():
            return None
        self.qa_tests_repaired = True
        if not self.ok(self.step(self.seq(["open-stage qa"], "open-stage qa"), 0)):
            return "end", self.stop("verification", QA_NOT_OPENED)
        failing = compact({"files": files, "lines": found.get("lines") or []})
        prompt = render(self.prompts["qa_repair"], failing=failing, rules=self.rules)
        report = self.call("qa", "qa (test repair)", prompt, "QA")
        status = report.get("status") if isinstance(report, dict) else None
        if not self.ok(self.step(self.close_seq([f"close-stage qa QA={'pass' if status == 'PASS' else 'fail'}"],
                                                "close-stage qa"), 0)):
            return "end", self.stop("verification", QA_REPAIR_WROTE)
        defects = report.get("defects") if isinstance(report, dict) and isinstance(report.get("defects"), list) else []
        self.run["qa_test_repairs"].append({"files": files, "status": status, "defects": defects})
        impl = [{"source": "qa", **d} for d in defects if isinstance(d, dict) and d.get("kind") == "implementation"
                and blocks(d, self.blocking) and d.get("wp") in self.plan["wave_of"]]
        eligible = self.split_by_limit(impl) if impl else []
        if eligible:
            fixed = self.fix_cycle(eligible, False)
            return ("end", fixed["stopped"]) if fixed.get("stopped") else ("again", fixed["post"])
        tail = self.full_verify()
        return "again", (tail or {}).get("steps") or []

    def repair_at_tests(self, verification):
        """A failing acceptance test no package owns goes back to the test-author once per run (design 0064, issue
        226): ("again", steps) after its repair, ("end", result) when the close fails, None when the repair does not
        apply or the test-author keeps the test, so the caller stops as before."""
        found = (verification or {}).get("at_suspects") if isinstance(verification, dict) else None
        files = found.get("files") if isinstance(found, dict) else None
        if self.at_tests_repaired or not isinstance(files, list) or not files or not self.fits_qa_repair():
            return None
        self.at_tests_repaired = True
        if not self.ok(self.step(self.seq_retry(["open-stage acceptance"], "open-stage acceptance"), 0)):
            return "end", self.stop("verification", AT_NOT_OPENED)
        failing = compact({"files": files, "lines": found.get("lines") or []})
        prompt = render(self.prompts["at_repair"], brief=brief("AT"), failing=failing)
        at = self.call("test-author", "test-author (old tests)", prompt, "AT")
        status = at.get("status") if isinstance(at, dict) else None
        cmd = ("close-stage acceptance AT=done@1 --expect green --fix" if status == "DONE"
               else "close-stage acceptance AT=blocker")
        closed = self.ok(self.step(self.close_seq([cmd], "close-stage acceptance"), 0))
        self.run["at_test_repairs"].append({"files": files, "status": status})
        if status != "DONE":
            return None
        if not closed:
            return "end", self.stop("verification", AT_REPAIR_FAILED)
        tail = self.full_verify()
        return "again", (tail or {}).get("steps") or []

    def close_mechanical(self, impl):
        """Pending reflex findings on a quality limit that hold now are closed (design 0062, issue 221): removed
        from pending and from `impl`, and recorded in mechanical_closed. A missing answer closes nothing."""
        args = mechanical_args(self.run["pending"], self.blocking)
        if not args:
            return impl
        answer = self.step(self.seq([f"mechanical {' '.join(args)}"], "mechanical"), 0)
        found = lines_json(answer["output"]) if self.ok(answer) else None
        closed = {k for k in (found or {}).get("closed") or [] if k in args} if isinstance(found, dict) else set()
        if not closed:
            return impl

        def shut(item):
            return mechanical_key(item, self.blocking) in closed

        self.run["mechanical_closed"] += [p for p in self.run["pending"] if shut(p)]
        for bucket in (self.limit_pending, self.conflict_pending, self.new_pending, self.qa_pending):
            bucket[:] = [p for p in bucket if not shut(p)]
        self.run["pending"] = self.pending_now()
        return [d for d in impl if not shut(d)]

    def full_verify(self):
        """The full verify and the review's opening; with acceptance tests, acceptance in a gatekeeper call of its
        own after the other phases pass (design 0080, issue 261)."""
        if not self.plan.get("acceptance"):
            return self.seq(WAVE_TAIL, "verify")
        head = self.seq([VERIFY_HEAD], "verify")
        step = self.step(head, 0)  # design 0093: a failed head that did not cut still runs acceptance
        then = self.ok(step) or (lines_json(step["output"]) or {}).get("acceptance") == "next" if step else False
        return self.seq(VERIFY_TAIL, "verify") if then else head

    def verify_tail(self):
        """The verify after a stage (design 0063): after a fix cycle that follows a failed verification, a scoped
        verify of the fixed packages; when it passes, the full verify with the review's opening, as always."""
        wps, self.scope_next = self.scope_next, None
        if not self.plan.get("verify_scoped") or not wps:
            return self.full_verify()
        scoped = self.seq([f"verify --scope {' '.join(wps)}"], "verify")
        return self.full_verify() if self.ok(self.step(scoped, 0)) else scoped

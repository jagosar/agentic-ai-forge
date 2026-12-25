"""The test-author's repairs, as a mixin of the Python engine's Pipeline (designs 0032 and 0046).

The acceptance repair: a wave blocked by the acceptance tests sends the test-author to fix them, once per wave.
The test-file repair: a confirmed review finding on an acceptance file that no package owns sends the test-author to
fix it, once per run; the acceptance suite must stay green and a clean-context re-review checks each finding against
the test-author's diff. Both mirror agentic-implement.js. The mixin uses Pipeline's step, ok, seq, seq_retry,
close_seq, call, stop, launch_wave and add_gate_denials; it never imports pipeline (no cycle).
"""
from findings import (
    QA_NOT_RUN_DETAIL, blocks, docs_safe, docs_skip_reason, mechanical_args, mechanical_key, owned,
    qa_environment_blocked, split_by_owner, waiver_for, with_fingerprints
)
from reuse import SUITE_OWED
from pipeline_parts import (
    CALLERS_PROMPT, CALLERS_TRUNCATED, callers_of, close_refused, concern_ids, concern_verdicts, concerns_prompt,
    diffs_read, failure_path_item, group_suffix, merge_reviews, review_calls, review_groups, side_findings,
    AXES, AXIS_NAMES, LOST, RE_REVIEW_SCHEMA, REVIEW_SOURCES, WAVE_TAIL, VERIFY_HEAD, VERIFY_TAIL, repairable,
    brief, compact, changed_tests, old_tests_note, NO_REST, SECURITY_FIX, WAVE_CHECK_FAILED,
    first_wave_only, about_security,
    lines_json, pending_key, render, qa_texts, NOT_VERIFIED_WHOLE,
    DONE_STATUSES, handed_over, repaired_item, still_open, stuck_fixes, tests_blocked,
)

AT_DIFF = ".claude/state/runs/AT.fix-1.diff"  # the test-author's changes, written by close-stage acceptance --fix
NOT_REOPENED = "the acceptance stage could not be reopened to fix its findings"
FIX_FAILED_CLOSE = "the test-author's fix did not pass the close of the acceptance stage (see stages)"
REVIEW_WROTE = "files changed during the review stage (the reviewer must not write)"
QA_NOT_OPENED = "the QA stage could not be opened to repair its tests"
QA_REPAIR_WROTE = "files changed during the QA test repair outside its zone"
AT_NOT_OPENED = "the acceptance stage could not be opened to repair its tests"
AT_REPAIR_FAILED = "the test-author's repair of old tests did not pass the close of the acceptance stage"
SIDE_REFUSED = "the close of the stage refused what the repair of its lint findings changed (see stages)"
SIDE_REPAIR = ("Lint or security findings name tests of your zone, as JSON:\n{failing}\nFix each finding in the test "
               "without changing what the test checks. Do not touch production code. Other tests may fail until the "
               "packages' fix that follows: leave them, and do not repeat the rest of your work.")
SIDES = (  # zone, its suspects, the stage, the agent, the run's record, the states of a finished and a failed repair
    ("QA", "qa_suspects", "qa", "qa", "qa_test_repairs", "PASS", "pass", "fail"),
    ("AT", "at_suspects", "acceptance", "test-author", "at_test_repairs", "DONE", "done@1 --fix", "blocker"))
UNREAD_PROMPT = ("You left these package diffs unread, as JSON: {unread}. Read each one whole with the Read tool, "
                 "in parts of about 400 lines, report your findings on them and list them in diffs_read.")
UNREAD_KEYS = ("findings", "diffs_read", "needs_validation", "concern_verdicts", "failure_paths")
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

    def review(self, post):
        """Both axes in parallel, one verifier per finding that blocks, the record per axis (never reranked).
        Returns {"confirmed": [...]} or {"stopped": <result>}."""
        self.phase("Review")
        found, truncated = callers_of(post[2] if len(post) > 2 else None)
        callers = ("" if not found else render(CALLERS_PROMPT, items=compact(found),
                                               truncated=CALLERS_TRUNCATED if truncated else ""))
        first = self._first_reviews(post, callers)
        if isinstance(first, dict):
            return {"stopped": first}
        spec_r, std_r = first
        self.concern_pending = concern_verdicts(self.concern_pending, spec_r.get("concern_verdicts"),
                                                spec_r["findings"])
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
        # Only a confident refutation dismisses a finding: uncertainty never downgrades a blocker.
        refuted = [f for f, vd in zip(graves, verdicts)
                   if vd and vd.get("is_real") is False and vd.get("confidence", 0) >= self.refute_confidence]
        record = {}
        for axis, items in axes.items():
            mine = [f for f in graves if f["axis"] == axis]
            confirmed = split_by_owner([f for f in mine if f not in refuted], self.plan.get("owners"),
                                       self.plan.get("root"), found, truncated)
            record[axis] = {"confirmed": confirmed, "refuted": own([f for f in mine if f in refuted]),
                            "advisory": own([f for f in items if f not in graves and not waiver_for(f, waivers)])}
        record["standards"]["waived"] = waived
        self.run["review"] = {"scoped": False, **record, **{k: record["spec"][k] + record["standards"][k]
                                                            for k in ("confirmed", "refuted", "advisory")},
                              "waived": waived, "opened": self.ok(post[1] if len(post) > 1 else None),
                              "callers": len(found), "diffs_read": diffs_read(spec_r, std_r),
                              "failure_paths": spec_r.get("failure_paths") or []}
        self.needs_review = [self.needs_item("reviewer", i) for i in spec_r.get("needs_validation") or []]
        return self.close_review({axis: record[axis]["confirmed"] for axis in AXES})

    def most_groups(self):
        """The groups of a review the budget pays for, with QA and the docs after it; None without a budget."""
        most = self.plan.get("max_agent_calls")
        return None if most is None else max(1, (most - self.run["agent_calls"] - 1 - bool(self.plan.get("docs"))) // 2)

    def _first_reviews(self, post, callers):
        """Design 0095 (issue 317): each axis's reports, one call per group of packages, each group's unread diffs read
        once more, merged; or a stop when a reviewer returns nothing. Returns (spec, standards) or the stop."""
        opened = lines_json(post[1]["output"]) if len(post) > 1 and post[1] else None
        diffs = [d for d in (opened or {}).get("diffs") or [] if isinstance(d, dict)]
        groups, seen = review_groups(diffs, self.most_groups()), {d.get("wp") for d in diffs}
        self.run["review_cost"]["groups"] = [{"wps": len(g), "lines": sum(d.get("lines") or 0 for d in g)}
                                             for g in groups]
        loose = {c["wp"] for c in concern_ids(self.concern_pending)} - seen  # no diff: the first group shows them
        calls = []
        for axis in ("reviewer", "standards-reviewer"):
            for n, group in enumerate(groups, 1):
                wps = None if len(groups) == 1 else {d["wp"] for d in group} | (loose if n == 1 else set())
                base = (render(self.prompts["reviewer"], concerns=concerns_prompt(self.concern_pending, wps),
                               callers=callers) if axis == "reviewer"
                        else render(self.prompts["standards_reviewer"], rules=self.rules))
                calls.append((axis, axis + (f" (group {n})" if len(groups) > 1 else ""),
                              [d.get("path") for d in group], base + group_suffix(groups, group)))
        reports = self.parallel([lambda c=c: self.call(c[0], c[1], c[3], "REVIEW") for c in calls])
        for axis, name in (("reviewer", "the reviewer"), ("standards-reviewer", "the standards reviewer")):
            if any(not r for r, c in zip(reports, calls) if c[0] == axis):
                return self.stop("review", f"{name} returned no report")
        self.unread_pending = []
        read = self.parallel([lambda r=r, c=c: self._read_unread(r, *c) for r, c in zip(reports, calls)])
        spec, standards = merge_reviews(read[:len(groups)]), merge_reviews(read[len(groups):])
        item = failure_path_item(groups, read)
        self.unread_pending += [item] if item else []
        self.run["pending"] = self.pending_now()
        return spec, standards

    def _read_unread(self, report, agent_type, label, diffs, first):
        """Design 0090 (issue 249): the diffs of its group a reviewer left unread, read once more; what stays unread is
        a high pending item, so the run never ends OK. Returns the merged report."""
        unread = [p for p in diffs if not has_read(report, p)]
        prompt = f"{first}\n\n{UNREAD_PROMPT.format(unread=compact(unread))}"  # the first review's context too
        again = self.call(agent_type, f"{label} (unread diffs)", prompt, "REVIEW") if unread else None
        merged = dict(report, **{k: (report.get(k) or []) + (again.get(k) or []) for k in UNREAD_KEYS}) if again \
            else report
        left = [p for p in diffs if not has_read(merged, p)]
        if left:
            self.unread_pending.append({"type": "review unread", "severity": "high", "source": agent_type,
                                        "problem": f"{agent_type} did not read these package diffs: {', '.join(left)}",
                                        "diffs": left})
        return merged

    def repair_acceptance(self, wave, wp_ids, output):
        """A wave blocked by the acceptance tests, once per wave (design 0082): the test-author repairs them, then only
        the packages they block run again. With another package not done beside them (design 0115), the wave stops
        after that. None when it does not apply; {"stopped"} or {"ok"} otherwise."""
        blocked, others = repairable(wp_ids, [self.run["work_packages"].get(wp) for wp in wp_ids])
        strays = close_refused(output) if others else "OUTSIDE OWNERSHIP" in str(output or "")
        if wave in self.repaired_waves or not blocked or strays or not self.fits_repair(wave, blocked, others):
            return None
        self.repaired_waves.add(wave)
        where = f"wave {wave}"
        stopped = self.repair_tests(wave, blocked, where)
        if stopped:
            return stopped
        both = ",".join(sorted(blocked + others))  # design 0084: the close then names only these
        reopen = f"open-stage {wave} --only {both}"
        if not self.ok(self.step(self.seq_retry([reopen], f"open-stage {wave}"), 0)):
            return {"stopped": self.stop(where, "the stage could not be opened")}
        close = " ".join([self.launch_wave(wave, blocked, None), *(f"{wp}=blocker" for wp in others)])
        again = self.step(self.seq([close], f"close-stage {wave}"), 0)
        if not again:
            return {"stopped": self.stop(where, LOST)}
        self.run["stages"].append({"stage": f"wave {wave} (after repair)", "ok": self.ok(again),
                                   "check": again["output"]})
        self.add_gate_denials(again["output"])
        if others or not self.ok(again):
            both = blocked + others
            known = others and not close_refused(again["output"])  # else the sentence names it
            left = still_open(both, [self.run["work_packages"].get(wp) for wp in both]) if known else ""
            return {"stopped": self.stop(
                where, f"the wave ended with blockers, missing reports or writes outside ownership{left}")}
        return {"ok": True}

    def repair_tests(self, wave, wps, where, **extra):
        """The test-author repairs the acceptance tests that block these packages, in a stage of its own; `extra` goes
        in the record. {"stopped"} when any of it fails, else None."""
        open_ = self.step(self.seq_retry(["open-stage acceptance"], "open-stage acceptance"), 0)
        if not self.ok(open_):
            return {"stopped": self.stop(where, "the acceptance stage could not be reopened to repair the tests")}
        blockers = [{"wp": wp, "missing": self.run["work_packages"][wp]["blocker"].get("missing")} for wp in wps]
        prompt = render(self.prompts["test_author_repair"], brief=brief("AT"), wave=wave, blockers=compact(blockers))
        at = self.call("test-author", "test-author (repair)", prompt, "AT")
        status = at.get("status") if at else None
        state = "done" if status == "DONE" else "blocker"
        close = self.step(self.close_seq([f"close-stage acceptance AT={state}"], "close-stage acceptance"), 0)
        self.run["stages"].append({"stage": f"acceptance repair (wave {wave})", "ok": self.ok(close),
                                   "check": close and close["output"]})
        self.run["acceptance_repairs"].append({"wave": wave, "wps": wps, "test_author": status, **extra})
        if status != "DONE" or not self.ok(close):
            return {"stopped": self.stop(where, "the test-author could not repair the acceptance tests")}
        return None

    def await_tests(self, wp_ids, reports):
        """The packages of this fix wave blocked by the acceptance tests (design 0104): repaired after the cycle's last
        wave, so their wave closes."""
        waiting = tests_blocked(wp_ids, reports)
        self.awaiting_tests += waiting
        return waiting

    def repair_after_fixes(self, wave, defects_by_wp):
        """The repair of the tests that block packages of this fix cycle, once, before its verification (design 0104,
        issue 338). None when nothing waits or it went well. No package runs again: the verification and the re-review
        say what is left."""
        wps, self.awaiting_tests = sorted(self.awaiting_tests), []
        if not wps:
            return None
        where, most = f"fix wave {wave}", self.plan.get("max_agent_calls")
        after = self.cycle_cost([d for defects in defects_by_wp.values() for d in defects]) - len(defects_by_wp)
        if most is not None and 1 + after > most - self.run["agent_calls"]:
            return {"stopped": self.stop(where, "the fix ended with blockers or writes outside ownership")}
        stopped = self.repair_tests(wave, wps, where, fix_cycle=self.run["fix_cycles"])
        if not stopped and self.reviewed:  # later judges read the packages' diffs, not this one
            self.new_pending += [repaired_item(wp) for wp in wps]
        return stopped

    def fits_repair(self, wave, blocked, others=()):
        """Whether the budget pays for the repair and the rest of the run, counted as budget_at_start counts it. With
        `others` the run stops after the repair."""
        most = self.plan.get("max_agent_calls")
        if most is None or others:
            return most is None or 1 + len(blocked) <= most - self.run["agent_calls"]
        later = self.packages_after(wave)
        docs = 1 if self.plan.get("docs") else 0
        needed = 1 + len(blocked) + later + review_calls(len(self.plan["wave_of"])) + 1 + docs
        return needed <= most - self.run["agent_calls"]

    def packages_after(self, wave):
        """The packages this run launches after that wave: a relaunch may run only some of its first one."""
        by = {int(w): ids for w, ids in self.plan["work_packages"].items()}
        return sum(len(ids) for w, ids in first_wave_only(by, self.start_wave, self.only_wps).items() if w > int(wave))

    def wave_check(self, wave):
        return self.seq_retry([f"after-wave {wave}"], f"after-wave {wave}")

    def check_before(self, wave):
        """The check a wave needs before it opens (design 0120, issue 370), or None: the stop when it does not pass."""
        before = [w for w in self.plan["waves"] if w < wave] if self.plan.get("after_wave") else []
        return self.wave_checked(before[-1], wave) if before else None

    def wave_checked(self, wave, following):
        """The check after `wave`, before `following` opens: None when it passes, at once or after its fixes; else the
        stop. The packages that broke something fix it as after a failed verification, within the same limit."""
        check, fixed = self.step(self.wave_check(wave), 0), False
        while True:
            v = lines_json(check["output"]) if check else None
            if not isinstance(v, dict) or not isinstance(v.get("blocking"), list):
                return self.stop(f"wave {following}", LOST)
            self.run["wave_checks"].append({"wave": wave, "ok": self.ok(check), "blocking": v["blocking"],
                                            "noted": v.get("noted") or [], "unchecked": v.get("unchecked") or []})
            if self.ok(check):
                break
            eligible, fixed = self.split_by_limit(self.verification_defects(v)), True
            self.run["pending"] = self.pending_now()
            if not eligible:
                return self.stop(f"wave {following}",
                                 WAVE_CHECK_FAILED.format(wave=wave, phases=", ".join(v["blocking"])))
            self.checking = wave
            out = self.fix_cycle(eligible, False)
            self.checking = None
            if out.get("stopped"):
                return out["stopped"]
            check = out["post"][0] if out["post"] else None
        if fixed:
            self.forget_verified({})
            self.phase("Waves")
        return None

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

    def docs_now(self, impl, qa_status):
        """Whether the docs stage runs at the run's end; when it does not, the result says why (design 0095, #316)."""
        run = self.run
        docs = self.plan.get("docs") and (run["result"] == "OK" or docs_safe(impl, qa_status, run["pending"],
                                                                             self.blocking))
        if self.plan.get("docs") and not docs:
            run["docs"] = {"skipped": docs_skip_reason(impl, qa_status, run["pending"], self.blocking)}
        return docs

    def hand_over(self, by_wp, wp_ids, reports):
        """The packages of this fix wave whose blocked part a sibling's package has (design 0099), recorded."""
        handed = handed_over(by_wp, wp_ids, reports, self.not_done)
        self.not_done |= {wp for wp, r in zip(wp_ids, reports) if (r or {}).get("status") not in DONE_STATUSES}
        self.run["handed_over"] += [{
            "wp": wp, "to": to, "findings": [d.get("fingerprint") for d in by_wp[wp]],
            "fix_cycle": self.run["fix_cycles"], "blocker": reports[wp_ids.index(wp)].get("blocker")}
            for wp, to in handed.items()]
        return handed

    def list_stuck(self, defects, bucket=None):
        """The findings of packages in `stuck`, for a person, each once: in stuck_pending, which the next judges empty,
        or in limit_pending, which lasts, for what no later report holds."""
        bucket = self.stuck_pending if bucket is None else bucket
        for d in defects:
            if not any(pending_key(p) == pending_key(d) for p in self.limit_pending + self.stuck_pending):
                bucket.append({"type": "blocked fix", **d, "blocker": self.stuck[d["wp"]]})

    def forget_verified(self, v):
        """A verification passed: what an earlier one said of a stuck package is no longer so, and a package with
        nothing else blocked can take a fix again. A scoped one says nothing of a package at its fix limit."""
        self.stuck_pending = [p for p in self.stuck_pending if p.get("source") != "verification"]
        if not str(v.get("cmd")).startswith("verify --scope"):
            self.limit_pending = [p for p in self.limit_pending if p.get("source") != "verification"]
        still = {p["wp"] for p in self.limit_pending + self.stuck_pending if p["type"] == "blocked fix"}
        self.stuck = {wp: why for wp, why in self.stuck.items() if wp in still}
        self.run["pending"] = self.pending_now()

    def note_stuck(self, by_wp, wp_ids, reports, closed):
        """Design 0115 (issue 355): the packages of this fix wave that cannot fix what they got. They are not launched
        again, a person gets their findings with the reason, and the run goes on. Returns their ids."""
        stuck = stuck_fixes(wp_ids, reports, closed)
        by = ((self.run["verification"] or {}).get("security") or {}).get("by") or {}
        for wp, why in stuck.items():  # design 0118: one that is only on the security finding leaves the rest open
            security = about_security(by_wp[wp], why)
            if security:
                self.security_why[wp] = (why, set(by.get(wp) or []))
            if not security or all(d.get("fix") == SECURITY_FIX for d in by_wp[wp]):
                self.stuck[wp] = why
        self.list_stuck([d for wp in stuck if wp in self.stuck for d in by_wp[wp]])
        if stuck:
            self.note_security()
        return list(stuck)

    def outcome(self, impl, qa):
        """Sets the run's result from what is left, and says whether the docs stage runs."""
        run = self.run
        run["result"] = ("REVIEW" if impl or qa["status"] == "BLOCKER"
                         or any(blocks(p, self.blocking) for p in run["pending"]) else "OK")
        return self.docs_now(impl, qa["status"])

    def to_docs(self, docs):
        return (["codemap"] if docs and self.plan.get("codemap") else []) + (["open-stage docs"] if docs else [])

    def end_run(self, impl, qa, close_qa):
        """The run's end, with nothing left to fix: ("end", result), or ("again", steps) when the full verification that
        a scoped one left owed (design 0097, issue 326), or QA's partial suite (0123), fails: the loop treats it as any
        failed one."""
        run, docs = self.run, self.outcome(impl, qa)
        decides = run["result"] == "OK" or docs
        cmds = [f"{close_qa} --end" if decides else close_qa]
        cmds += [] if decides and self.owes_full else self.to_docs(docs)
        steps = (self.close_seq(cmds, "close-stage qa") or {}).get("steps") or []
        first = steps[0] if steps else None
        partial = decides and not self.ok(first) and SUITE_OWED in str((first or {}).get("output"))
        if not self.ok(first) and not partial:
            return "end", self.stop("qa", "files changed during the QA stage outside its zone")
        if partial or decides and self.owes_full:
            self.owes_full = True
            run["result"], run["docs"] = "REVIEW", None  # until this verification passes
            tail = self.full_verify(review=False)
            if self.owes_full:
                return "again", (tail or {}).get("steps") or []
            run["verification"] = self.note_retried(lines_json(self.step(tail, 0)["output"]))
            run["pending"] = self.pending_now()
            docs = self.outcome(impl, qa)
            opened = self.close_seq(self.to_docs(docs), "open-stage docs") if docs else None
            steps = [None, *((opened or {}).get("steps") or [])]
        notes = ([QA_NOT_RUN_DETAIL] if qa_environment_blocked(qa) else []) + ([NOT_VERIFIED_WHOLE] if self.owes_full
                                                                               else [])
        run["detail"] = "; ".join(notes) or run.get("detail")
        if docs:
            self.document(steps[1:])
            if any(blocks(p, self.blocking) for p in run["pending"]):
                run["result"] = "REVIEW"
        return "end", run

    def side_repairs(self, verification, eligible):
        """Design 0095 (issue 315): beside a package fix cycle, the lint and security findings in the tests of QA and of
        the acceptance zone go back to their agents, each zone once per run and only while the cycle still fits the
        budget. The closes run no test: the packages' defect may fail them, and the cycle's verification judges. A
        test that fails for its own reasons waits for that verification. Returns a stop, or None."""
        most = self.plan.get("max_agent_calls")
        for zone, key, stage, agent, record, good, passed, failed in SIDES:
            found = side_findings((verification or {}).get(key))
            fits = most is None or self.cycle_cost(eligible) + 1 <= most - self.run["agent_calls"]
            if not found or zone in self.side_repaired or not fits:
                continue
            self.side_repaired.add(zone)
            if not self.ok(self.step(self.seq_retry([f"open-stage {stage}"], f"open-stage {stage}"), 0)):
                return self.stop("verification", QA_NOT_OPENED if zone == "QA" else AT_NOT_OPENED)
            report = self.call(agent, f"{agent} (lint repair)", render(SIDE_REPAIR, failing=compact(found)), zone)
            status = report.get("status") if isinstance(report, dict) else None
            cmd = f"close-stage {stage} {zone}={passed if status == good else failed}"
            close = self.step(self.close_seq([cmd], f"close-stage {stage}"), 0)
            self.run[record].append({"files": found["files"], "status": status})
            if not close or close_refused(close["output"]):
                return self.stop("verification", SIDE_REFUSED)
        return None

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
        template, at_end = qa_texts(self.prompts["qa_repair"], self.plan.get("scoped_until_final"))
        prompt = render(template, failing=failing, rules=self.rules) + at_end
        report = self.call("qa", "qa (test repair)", prompt, "QA")
        status = report.get("status") if isinstance(report, dict) else None
        if not self.ok(self.step(self.close_seq([f"close-stage qa QA={'pass' if status == 'PASS' else 'fail'}"],
                                                "close-stage qa"), 0)):
            return "end", self.stop("verification", QA_REPAIR_WROTE)
        defects = report.get("defects") if isinstance(report, dict) and isinstance(report.get("defects"), list) else []
        self.run["qa_test_repairs"].append({"files": files, "status": status, "defects": defects})
        impl = [{"source": "qa", **d} for d in defects if isinstance(d, dict) and d.get("kind") == "implementation"
                and blocks(d, self.blocking) and d.get("wp") in self.plan["wave_of"]]
        eligible = self.split_by_limit(impl, keep=True) if impl else []
        self.run["pending"] = self.pending_now()
        if eligible:
            fixed = self.fix_cycle(eligible, False)
            mine = [p for p in self.stuck_pending if pending_key(p) in map(pending_key, eligible)]
            self.limit_pending += mine  # blocked just now: no later report holds them either
            self.stuck_pending = [p for p in self.stuck_pending if p not in mine]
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
        old = found.get("old") or []  # design 0117: of nobody in this plan, open only for this repair
        opening = "open-stage acceptance" + (" --old" if old else "")
        if not self.ok(self.step(self.seq_retry([opening], "open-stage acceptance"), 0)):
            return "end", self.stop("verification", AT_NOT_OPENED)
        failing = compact({"files": files, "lines": found.get("lines") or [], **({"old": old} if old else {})})
        prompt = render(self.prompts["at_repair"], brief=brief("AT"), failing=failing)
        at = self.call("test-author", "test-author (old tests)", prompt, "AT")
        status = at.get("status") if isinstance(at, dict) else None
        # An old test is judged by the verification that follows: acceptance may be red for a package's own reasons.
        done = "AT=done@1 --fix" if old else "AT=done@1 --expect green --fix"
        cmd = f"close-stage acceptance {done if status == 'DONE' else 'AT=blocker'}"
        close = self.step(self.close_seq([cmd], "close-stage acceptance"), 0)
        closed, more = self.ok(close), {"old": old} if old else {}
        if old and status != "DONE":
            more["blocker"] = at.get("blocker") if isinstance(at, dict) else None
        self.run["at_test_repairs"].append({"files": files, "status": status, **more})
        seen = self.changed_by((close or {}).get("output"), "AT")
        self.new_pending += changed_tests(old if status == "DONE" or seen else [], seen)
        self.run["pending"] = self.pending_now()
        if status != "DONE" and close and not close_refused(close["output"]):
            return None
        if not closed:
            return "end", self.stop("verification", AT_REPAIR_FAILED)
        tail = self.full_verify()
        return "again", (tail or {}).get("steps") or []

    def note_security(self):
        """Design 0118 (issue 365): the security finding of this verification is pending, with what each package said of
        its own part of it."""
        v = self.run["verification"] if isinstance(self.run["verification"], dict) else {}
        found = v.get("security") or {}
        ids = set(found.get("ids") or [])
        why = "; ".join(f"{wp}: {said}" for wp, (said, its) in sorted(self.security_why.items()) if ids & its)
        self.security_pending = [{**found["item"], **({"blocker": why} if why else {})}] if found else []
        self.run["pending"] = self.pending_now()

    def without_left(self, v):
        """The verification without the security phase of each suspect whose findings the run already went on with:
        nobody gets one twice."""
        by = ((v or {}).get("security") or {}).get("by") or {}
        left = {wp for wp, ids in by.items() if set(ids) <= self.security_left}
        kept = {wp: {**s, "phases": [p for p in s.get("phases") or [] if p != "security" or wp not in left]}
                for wp, s in ((v or {}).get("suspects") or {}).items()} if left else {}
        return {**v, "suspects": {wp: s for wp, s in kept.items() if s["phases"]}} if left else v

    def left_before(self, triage):
        """Whether the run already went on with every finding, and QA and the test-author have nothing to repair."""
        v = self.run["verification"] if isinstance(self.run["verification"], dict) else {}
        theirs = [p for k in ("qa_suspects", "at_suspects") for p in (v.get(k) or {}).get("phases") or []]
        return set((v.get("security") or {}).get("ids") or []) <= self.security_left \
            and all(p in triage["cleared"] for p in theirs)

    def leave_security(self, v, triage):
        """With only the security phase red and nobody left to fix it, the run goes on to the review and QA: its item
        keeps the result from OK. None when something else is red too."""
        last = self.run["verification"] if isinstance(self.run["verification"], dict) else {}
        red = [b for b in last.get("blocking") or [] if b not in triage["cleared"]]
        if red != ["security"] or not last.get("security"):
            return None
        self.security_left |= set(last["security"]["ids"])
        return self.cleared(v)

    def cleared(self, v):
        """A failed verification that holds no reason to stop: a scoped one is confirmed by a full one, or owes it
        (designs 0063, 0097); then the review opens."""
        if str(v.get("cmd")).startswith("verify --scope"):
            if not self.plan.get("scoped_until_final"):
                return "again", (self.full_verify() or {}).get("steps") or []
            self.owes_full = True  # the full one runs at the end
        res = self.seq(["open-stage review", "callers"], "open-stage review")
        if not self.ok(self.step(res, 0)):
            return "end", self.stop("verification", "the review stage could not be opened")
        return "post", [v] + res["steps"]

    def run_rest(self):
        """Design 0117 (issue 362): the run ends at this verification, so what it left out runs once and the result
        says it. Returns the note for its detail: the old tests nobody owns, and what the rest gave."""
        v = self.run["verification"] if isinstance(self.run["verification"], dict) else {}
        old = old_tests_note(v)
        if not any(p.get("cut_after") for p in v.get("phases") or [] if isinstance(p, dict)):
            return old
        found = lines_json((self.step(self.seq(["verify --rest"], "verify --rest"), 0) or {}).get("output"))
        if not isinstance(found, dict) or not isinstance(found.get("note"), str):
            return old + NO_REST
        self.run["verification_rest"] = found.get("phases") or []
        return old + found["note"]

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
        for bucket in (self.limit_pending, self.stuck_pending, self.conflict_pending, self.new_pending,
                       self.qa_pending):
            bucket[:] = [p for p in bucket if not shut(p)]
        self.run["pending"] = self.pending_now()
        return [d for d in impl if not shut(d)]

    def full_verify(self, review=True):
        """The full verify and the review's opening (left out at the run's end); with acceptance tests, acceptance in a
        gatekeeper call of its own after the other phases pass (design 0080, issue 261)."""
        if not self.plan.get("acceptance"):
            return self.verified("full", self.seq(WAVE_TAIL if review else WAVE_TAIL[:1], "verify"))
        head = self.seq([VERIFY_HEAD], "verify")
        step = self.step(head, 0)  # design 0093: a failed head that did not cut still runs acceptance
        then = self.ok(step) or (lines_json(step["output"]) or {}).get("acceptance") == "next" if step else False
        return self.verified("full", self.seq(VERIFY_TAIL if review else VERIFY_TAIL[:1], "verify") if then else head)

    def verified(self, kind, result):
        """Counts a verification that answered; a full one that passes settles what the scoped ones left owed."""
        answer = self.step(result, 0)
        self.run["verifications"][kind] += 1 if answer else 0
        if self.ok(answer):  # without scoped_until_final a full one always follows, so nothing is owed
            self.owes_full = kind == "scoped" and bool(self.plan.get("scoped_until_final"))
        return result

    def verify_tail(self):
        """The verify after a stage (design 0063): after a fix cycle that follows a failed verification, a scoped
        verify of the fixed packages; when it passes, the full verify with the review's opening, as always. With
        scoped_until_final (design 0097), after every fix cycle, and the review follows it with no full verify."""
        wps, self.scope_next = self.scope_next, None
        if self.checking is not None:  # design 0120: between two waves, the check that failed is what must pass
            return self.wave_check(self.checking)
        if not self.plan.get("verify_scoped") or not wps:
            return self.full_verify()
        until_final = self.plan.get("scoped_until_final")
        cmds = [f"verify --scope {' '.join(wps)}"] + (WAVE_TAIL[1:] if until_final else [])
        scoped = self.verified("scoped", self.seq(cmds, "verify"))
        return scoped if until_final or not self.ok(self.step(scoped, 0)) else self.full_verify()

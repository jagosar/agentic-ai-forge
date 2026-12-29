"""What the fallback engine does with work that another package, or QA, says is not right yet (design 0124): a change
that a blocked package needs in a file of a finished one (issue 377), and a minor defect with a test QA left red (378).
The native workflow has the same functions; conformance.json holds both to it. No model decides here.
"""
from findings import ASCII_LOWER, HERE_RE, LINE_SUFFIX, _named, _owner_of, _paths, _without_root, blocks, qa_triage
from pipeline_parts import DONE_STATUSES, LOST, close_refused, is_flaky, still_open, tests_blocked

LAYOUT_NOTE = "Layout only: correct it along with the others. It is never a reason to answer BLOCKED."
WAVE_STOPPED = "the wave ended with blockers, missing reports or writes outside ownership"


def red_key(defect):
    return defect.get("wp"), defect.get("id")


def is_done(report):
    return (report or {}).get("status") in DONE_STATUSES


def asks_package(report):
    """Whether a report is BLOCKED with blocker.in "package" and a text in `missing`."""
    blocker = (report or {}).get("blocker")
    return (report or {}).get("status") == "BLOCKED" and isinstance(blocker, dict) and blocker.get("in") == "package" \
        and isinstance(blocker.get("missing"), str) and bool(blocker["missing"].strip())


def finished_owners(wp, wave, reports, plan, before=()):
    """{package: [files]} that the `missing` of wp's report names, when all of them finished: of an earlier wave, or of
    this one and done, in this run or (`before`) in the one it relaunches. {} otherwise."""
    owners, wave_of = plan.get("owners") or {}, plan["wave_of"]
    text = _without_root(reports[wp]["blocker"]["missing"], plan.get("root") or "")
    low = HERE_RE.sub("", text).translate(ASCII_LOWER)
    found = {o: _named(owners[o], low) for o in sorted(owners) if o != wp and o in wave_of}
    found = {o: files for o, files in found.items() if files}
    ended = all(wave_of[o] < wave or wave_of[o] == wave and (o in before or is_done(reports.get(o)))
                for o in found)
    return found if ended else {}


def only_red_tests(impl, qa, pending, blocking):
    """Whether nothing but tests QA left red keeps the run from OK."""
    held = [p for p in pending if blocks(p, blocking)]
    return qa["status"] != "BLOCKER" and not any(blocks(d, blocking) for d in impl) \
        and any(p["type"] == "red test" for p in pending) and all(p["type"] == "red test" for p in held)


def has_report(verification, name):
    """Whether that phase was read from its report, so each of its lines is a test."""
    return any(p.get("name") == name and p.get("report") == "read" for p in (verification or {}).get("phases") or [])


def explains(triage, verification):
    """Whether QA's red tests are what a full verification fails on: each phase that blocks is cleared by them, or has
    one of them and no report, so the lines of its output (a count, a trace) cannot tell what else fails in it."""
    blocking, known = (verification or {}).get("blocking") or [], {k["phase"] for k in triage["known"]}
    return bool(blocking) and all(b in triage["cleared"] or b in known and not has_report(verification, b)
                                  for b in blocking)


def whole_but_red(verification, rest):
    """Whether a full verification that QA's red tests explain did look at everything, with the `rest` it cut: nothing
    ran out of time, was lost or fails there (a failure there is not triaged), and it was not the build that failed,
    since nothing runs after it."""
    phases, after = verification.get("phases") or [], rest or []
    lost = any(p.get("cut_after") == "build" or rest is None and p.get("cut_after") for p in phases)
    return not lost and not any(p.get("timed_out") for p in [*phases, *after]) \
        and not any(p.get("status") in ("regression", "fails") for p in after)


class OwnerMixin:
    def unblock(self, wave, wp_ids, output):
        """What a red close of an implementation wave can still do: {"ok"} when the wave went on, {"stopped"}, or None
        when nothing applies."""
        return self.repair_acceptance(wave, wp_ids, output) or self.hand_to_owners(wave, wp_ids, output)

    def resume_wave(self, wave, blocked, others=()):
        """Only the packages that were blocked run again, once what blocked them changed. With another one not done
        beside them (design 0115) the wave stops after that."""
        where, both = f"wave {wave}", sorted([*blocked, *others])  # design 0084: the close then names only these
        reopen = f"open-stage {wave} --only {','.join(both)}"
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
            known = others and not close_refused(again["output"])  # else the sentence names it
            left = still_open(both, [self.run["work_packages"].get(wp) for wp in both]) if known else ""
            return {"stopped": self.stop(where, WAVE_STOPPED + left)}
        return {"ok": True}

    def owners(self, wp, wave):
        """finished_owners of a package of this run. A relaunch with only_wps leaves out only packages that are done."""
        before = [o for o, w in self.plan["wave_of"].items() if self.only_wps and w == self.start_wave
                  and o not in self.only_wps]
        return finished_owners(wp, wave, self.run["work_packages"], self.plan, before)

    def asked(self, wave, wps):
        """The end of a stop's detail: what each package asks for, and of whom."""
        out = ""
        for wp in wps:
            to = self.owners(wp, wave)
            whose = " and ".join(f"{', '.join(files)}, of {o}" for o, files in to.items())
            out += f"; {wp} asks for a change in {whose or 'a file of no finished package'}"
        return out

    def owner_defects(self, wave, wps):
        """[(the package that asks, the defect of an owner)]."""
        out = []
        for wp in wps:
            text = self.run["work_packages"][wp]["blocker"]["missing"]
            for o, files in self.owners(wp, wave).items():
                out.append((wp, {"source": "package", "tier": "floor", "severity": "high", "wp": o, "file": files[0],
                                 "problem": f"{wp} cannot finish without a change in this package", "evidence": text,
                                 "fix": text}))
        return out

    def hand_to_owners(self, wave, wp_ids, output):
        """A wave blocked only by changes its packages need in files of finished ones (issue 377), once per wave: the
        owners make them in a fix cycle, and the packages that asked run again. None when no package asks."""
        reports, where = self.run["work_packages"], f"wave {wave}"
        open_ = [wp for wp in wp_ids if not is_done(reports.get(wp))]
        wps = [wp for wp in open_ if asks_package(reports.get(wp))]
        if not wps or close_refused(output):
            return None
        defects = self.owner_defects(wave, wps)
        takes = wps == open_ and {wp for wp, _ in defects} == set(wps) and all(
            d["wp"] not in self.stuck and self.fix_count.get(d["wp"], 0) < self.fix_limit(d["wp"])
            for _, d in defects)
        if wave in self.handed_waves or not takes:
            return {"stopped": self.stop(where, WAVE_STOPPED + self.asked(wave, wps))}
        self.handed_waves.add(wave)
        stopped = self.change_owners(wave, wps, defects)
        self.launches = None
        self.phase("Waves")
        return {"stopped": stopped} if stopped else self.resume_wave(wave, wps)

    def change_owners(self, wave, wps, defects):
        """The fix cycle of the owners and, with after_wave, the check of the wave before: None, or the stop."""
        earlier = [w for w in self.plan["waves"] if w < wave] if self.plan.get("after_wave") else []
        owners = {d["wp"] for _, d in defects}
        counts, history = dict(self.fix_count), {wp: list(self.fix_history.get(wp, [])) for wp in owners}
        blockers = {wp: self.run["work_packages"][wp]["blocker"] for wp in wps}
        self.checking, self.launches = earlier[-1] if earlier else 0, len(wps) + self.packages_after(wave)
        out = self.fix_cycle([d for _, d in defects], False)
        self.checking = None
        self.run["handed_over"] += [{"wp": wp, "to": [d["wp"] for asks, d in defects if asks == wp], "wave": wave,
                                     "fix_cycle": self.run["fix_cycles"], "findings": [], "blocker": blockers[wp]}
                                    for wp in wps]
        if out.get("stopped"):
            return out["stopped"]
        reports = {wp: self.run["work_packages"].get(wp) for wp in owners}  # the cycle settled these two (0104, 0049)
        made = {wp for wp, rep in reports.items() if is_done(rep) or tests_blocked([wp], [rep]) or is_flaky(rep)}
        for wp in (wp for wp in made if not is_flaky(reports[wp])):  # no failed attempt: a later fix is not told so
            self.fix_count[wp], self.fix_history[wp] = counts.get(wp, 0), history[wp]
        left = [f"; {d['wp']} did not make the change {wp} asked for" for wp, d in defects if d["wp"] not in made]
        if left:
            return self.stop(f"wave {wave}", WAVE_STOPPED + "".join(left))
        return self.wave_checked(earlier[-1], wave, out["post"][0] if out["post"] else None) if earlier else None

    def red_minor(self, qa, taken):
        """QA's implementation defects that do not block and left a test red (issue 378): each goes to its package once
        in a run, and a package gets one cycle of nothing else, whatever names QA gives them. Only when the budget pays
        for it and the tests have a report: without one, a test that stays red could not be told from a new failure."""
        red = {t.get("defect") for t in qa.get("red_tests") or [] if isinstance(t, dict)}
        found = [{"source": "qa", **d} for d in qa["defects"] if d["kind"] == "implementation"
                 and not blocks(d, self.blocking) and d["id"] in red and d["wp"] in self.plan["wave_of"]
                 and d["wp"] not in self.stuck and self.fix_count.get(d["wp"], 0) < self.fix_limit(d["wp"])
                 and red_key(d) not in self.red_tried
                 and not any(map(self.only_minor, self.fix_history.get(d["wp"], [])))]
        most = self.plan.get("max_agent_calls")
        if not found or not has_report(self.run["verification"], "tests"):
            return []
        if most is not None and self.cycle_cost([*taken, *found]) > most - self.run["agent_calls"]:
            return []
        self.red_tried.update({red_key(d): None for d in found})
        return found

    def only_minor(self, defects):
        return all(red_key(d) in self.red_tried and not blocks(d, self.blocking) for d in defects)

    def layout_for(self, by):
        """{wp: its layout findings, with the note} of the packages of a fix cycle (design 0126, issue 388): only those
        whose files are all of that package, which may not touch another's. They go to its prompt, not among its
        defects, so nothing that judges the fix counts them."""
        owners, root, out = self.plan.get("owners") or {}, self.plan.get("root") or "", {}
        for f in self.layout_pending:
            paths = [LINE_SUFFIX.sub("", HERE_RE.sub("", p)) for p in _paths(f.get("file"), root)]
            if f.get("wp") in by and (not owners or all(_owner_of(p, owners) == f["wp"] for p in paths)):
                out.setdefault(f["wp"], []).append({**{k: v for k, v in f.items() if k != "type"}, "note": LAYOUT_NOTE})
        return out

    def sent_layout(self, out):
        """The layout findings of a package that finished its fix leave pending, recorded in layout_sent; those of one
        that did not, and all of a cycle that stopped, stay."""
        done = {wp for wp in self.layout_by if not out.get("stopped") and is_done(self.run["work_packages"].get(wp))}
        taken = {x.get("fingerprint") for wp in done for x in self.layout_by[wp]}
        sent = [f for f in self.layout_pending if f.get("wp") in done and f.get("fingerprint") in taken]
        self.layout_pending, self.layout_by = [f for f in self.layout_pending if f not in sent], {}
        self.run["layout_sent"] += [{"fix_cycle": self.run["fix_cycles"], "wp": f["wp"], "file": f.get("file"),
                                     "problem": f.get("problem")} for f in sent]
        if sent:
            self.run["pending"] = self.pending_now()

    def fix_limit(self, wp):
        """The fix attempts of a package: a cycle that gave it only minor defects takes none from the others."""
        return self.plan["max_fix_cycles"] + sum(map(self.only_minor, self.fix_history.get(wp, [])))

    def minor_blocked(self, by_wp, wp_ids, reports, closed):
        """The packages that only had minor defects with a red test and did not fix them: none stops the run nor is
        stuck, and what each one said is kept for `red_left`."""
        found = [wp for wp, rep in zip(wp_ids, reports) if not is_done(rep) and wp not in closed
                 and self.only_minor(by_wp[wp])]
        for wp, rep in zip(wp_ids, reports):
            if wp in found:
                blocker = (rep or {}).get("blocker")
                missing = blocker.get("missing") if isinstance(blocker, dict) else None
                why = missing if isinstance(missing, str) and missing.strip() else \
                    f"its fix gave {(rep or {}).get('status') or 'no report'}"
                self.red_tried.update({red_key(d): why for d in by_wp[wp]})
        return found

    def red_left(self, qa):
        """The minor defects that QA still reports and whose package said why it cannot fix them, for a person."""
        return [{"type": "blocked fix", "source": "qa", **d, "blocker": self.red_tried[red_key(d)]}
                for d in qa["defects"] if self.red_tried.get(red_key(d))]

    def triaged(self):
        """qa_triage of the last verification; the lines QA's red tests explain are recorded once."""
        run = self.run
        triage = qa_triage(run["verification"], run["qa"])
        for k in triage["known"]:
            if not any(x["phase"] == k["phase"] and x["line"] == k["line"] for x in run["qa_known_failures"]):
                run["qa_known_failures"].append({"fix_cycle": run["fix_cycles"], **k})
        return triage

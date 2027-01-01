"""A run of the fallback engine that `agentic.py stop` can find (design 0128), and the arguments of `run-pipeline`.

`run-pipeline` records itself and every agent it starts in `.claude/state/fallback-runs.json`. `stop` marks the run and
ends its agents; the run asks before each command and each agent, so the command it is on finishes and nothing starts
after it.
"""
import contextlib
import os
import re

import compat
from core import STATE, die, locked_json

RUNS = STATE / "fallback-runs.json"  # {pid of the run: {"mark", "stop", "agents": {pid: label}}}
AMENDED_FLAG = "--amended"


# ---------- the run's side ----------

@contextlib.contextmanager
def registered():
    """This process as a run that `stop` can find, for the block."""
    me, entry = str(os.getpid()), {"mark": compat.process_mark(os.getpid()), "stop": False, "agents": {}}
    locked_json(RUNS, lambda runs: dict(runs, **{me: entry}))
    try:
        yield
    finally:
        locked_json(RUNS, lambda runs: {pid: run for pid, run in runs.items() if pid != me})


def _read():
    """The runs on record. Reading creates no file."""
    return locked_json(RUNS, lambda runs: None) if RUNS.exists() else {}


def stopping():
    """Whether `stop` has asked this process's run to end."""
    return bool(_read().get(str(os.getpid()), {}).get("stop"))


@contextlib.contextmanager
def agent(proc, label):
    """An agent this run has started, for the block, which waits for it. One that starts when the run is already
    stopping is ended at once. Outside a registered run, nothing."""
    me, pid = str(os.getpid()), str(proc.pid)

    def noted(agents):
        def update(runs):
            return dict(runs, **{me: dict(runs[me], agents=agents(runs[me]["agents"]))}) if me in runs else None
        return locked_json(RUNS, update).get(me, {}) if RUNS.exists() else {}

    # The same write notes the agent and reads `stop`: either `stop` sees the agent, or the agent sees `stop`.
    if noted(lambda agents: dict(agents, **{pid: label})).get("stop"):
        compat.kill_tree(proc.pid)
    try:
        yield
    finally:
        noted(lambda agents: {p: name for p, name in agents.items() if p != pid})


def closed_waves(steps):
    """The waves whose close is among those steps and went well: a run that halts right after one keeps it, or a
    --resume would run it again. The close of a fix is of a wave that was kept already."""
    closes = (re.match(r"close-stage (\d+)\b(?!.*--fix\b)", s["cmd"]) for s in steps if s["exit_code"] == 0)
    return [int(m[1]) for m in closes if m]


# ---------- the side of `stop` ----------

def ask_runs():
    """Asks every fallback run to end. Returns {pid: whether it could be told to be that run}; {} when none runs. An
    entry whose process is gone, or is another by now, is dropped."""
    told = {}

    def update(runs):
        kept = {}
        for pid, run in runs.items():
            mark, now = run.get("mark"), compat.process_mark(int(pid))
            if not compat.alive(int(pid)) or mark and now and mark != now:
                continue
            told[int(pid)] = bool(mark and now)
            kept[pid] = dict(run, stop=True)
        return kept
    if RUNS.exists():
        locked_json(RUNS, update)
    return told


def _agents(runs):
    """{pid of the run told apart: {pid: label}} of the agents they have now."""
    now = _read()
    return {run: {int(pid): label for pid, label in now.get(str(run), {}).get("agents", {}).items()}
            for run, told in runs.items() if told}


def agents_of(runs):
    """The pids of the agents that the runs told apart have now."""
    return {pid for agents in _agents(runs).values() for pid in agents}


def end_agents(runs, closed=()):
    """Ends the agents those runs still have. Returns the lines to print; `closed`: the pids `stop` has closed and
    named. An agent's pid is still its own: the run, which was told apart, has not waited for it."""
    agents, lines = _agents(runs), []
    for run, told in runs.items():
        if not told:
            lines.append(f"run-pipeline (pid {run}): asked to stop; it could not be told apart, so its agents were not "
                         "ended.")
            continue
        for pid in agents[run]:
            compat.kill_tree(pid)
        ended = ", ".join(label for pid, label in agents[run].items() if pid not in closed)
        lines.append(f"run-pipeline (pid {run}): stopping after the command it is on" + (f"; ended {ended}." if ended
                                                                                         else "."))
    return lines


# ---------- the arguments of run-pipeline ----------

def pipeline_args(args):
    """(start_wave, only_wps, resume) of `run-pipeline [--start-wave N [--only ID,ID]] [--resume]` (design 0077)."""
    resume = "--resume" in args
    rest = [a for a in args if a != "--resume"]
    if rest[:1] == ["--start-wave"] and len(rest) in (2, 4) and rest[1].isdigit() \
            and (len(rest) == 2 or rest[2] == "--only"):
        return int(rest[1]), rest[3].split(",") if len(rest) == 4 else [], resume
    if rest:
        die("Uso: run-pipeline [--start-wave N [--only ID,ID]] [--resume]")
    return None, [], resume

def amended_args(args):
    """Design 0091 (issue 291): (the other args, the amended criteria) of `run-pipeline ... --amended AC-1,AC-2`. The
    criteria need a --start-wave: wave 0 then rewrites only their acceptance tests before that wave."""
    if AMENDED_FLAG not in args:
        return list(args), []
    i = args.index(AMENDED_FLAG)
    acs = args[i + 1].split(",") if i + 1 < len(args) else []
    if "--start-wave" not in args or not acs or not all(re.fullmatch(r"AC-\d+", a) for a in acs):
        die("Uso: run-pipeline --start-wave N [--only ID,ID] --amended AC-NNN,AC-NNN")
    return list(args[:i]) + list(args[i + 2:]), acs

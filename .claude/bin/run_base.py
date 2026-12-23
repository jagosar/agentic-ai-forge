"""The commit a run began from (design 0105, issue 348): kept when the baseline runs, so the review diffs of a
relaunch on committed work still show that work. Local state; nothing here raises.
"""
import json
import subprocess

from core import ROOT, STATE
from pins_scan import plan_title

BASE = STATE / "run-base.json"


def _git(*args):
    """The command's output, or None when it failed or there is no git."""
    try:
        r = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                           errors="replace")
    except OSError:
        return None
    return r.stdout.strip() if r.returncode == 0 else None


def record():
    """HEAD's commit and the plan's title into BASE; BASE is removed when there is no git, no commit or no plan. A
    write that fails is ignored: the diffs are then against HEAD."""
    head, title = _git("rev-parse", "-q", "--verify", "HEAD"), plan_title()
    try:
        if not head or not title:
            BASE.unlink(missing_ok=True)
            return
        STATE.mkdir(parents=True, exist_ok=True)
        BASE.write_text(json.dumps({"commit": head, "title": title}), encoding="utf-8")
    except OSError:
        pass


def commit():
    """The commit to diff from, or None: BASE's when its title is the plan's first line now and the commit is an
    ancestor of HEAD with no merge commit after it."""
    try:
        data = json.loads(BASE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    found = data.get("commit") if isinstance(data, dict) else None
    if not isinstance(found, str) or not found.isalnum() or data.get("title") != plan_title():
        return None
    if _git("merge-base", "--is-ancestor", found, "HEAD") is None:
        return None
    # A merge since the base brought other people's commits: a diff from the base would show them as the packages'.
    return found if _git("rev-list", "--merges", "-n", "1", f"{found}..HEAD") == "" else None

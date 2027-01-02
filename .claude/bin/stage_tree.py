"""The git tree that holds the whole working state when a stage opens or closes: what a stage wrote is compared with
it."""
import os
import shutil
import stat
import subprocess

from core import ROOT, STATE

GIT_ADDS = (stat.S_ISREG, stat.S_ISLNK, stat.S_ISDIR)  # a folder is a submodule, or a repository inside


def git_tree():
    """Hash of a tree holding the whole working state (tracked, modified and new files), built in a temporary index so
    that the real one is left alone. None if this is not a git repo. What git cannot add stays out (design 0129): Claude
    Code's sandbox puts a device in the place of each file it protects, and one of them fails the whole command."""
    try:
        git_index = _git("rev-parse", "--git-path", "index").strip()
        tmp = STATE / "tree.idx"
        tmp.unlink(missing_ok=True)
        if (ROOT / git_index).exists():
            shutil.copy2(ROOT / git_index, tmp)  # with its date: git looks again at what is as new as the index
        env = dict(os.environ, GIT_INDEX_FILE=str(tmp))
        left_out = [f":(exclude,literal){path}" for path in not_added()]
        _git("add", "-A", *(["--", ".", *left_out] if left_out else []), env=env)
        tree = _git("write-tree", env=env).strip()
        tmp.unlink(missing_ok=True)
        return tree
    except (subprocess.CalledProcessError, OSError):
        return None


def not_added():
    """The paths git lists that it cannot add: neither a file, nor a link, nor a folder."""
    listed = _git("ls-files", "-co", "--exclude-standard", "-z").split("\0")
    return sorted({path for path in listed if path and not _can_be_added(path)})


def _can_be_added(path):
    try:
        mode = (ROOT / path).lstat().st_mode
    except OSError:  # gone: a deletion, which git adds
        return True
    return any(is_kind(mode) for is_kind in GIT_ADDS)


def _git(*args, env=None):
    """What git prints. Names come and go as the system writes them, whatever their bytes."""
    return os.fsdecode(subprocess.run(["git", *args], cwd=ROOT, env=env, capture_output=True, check=True).stdout)

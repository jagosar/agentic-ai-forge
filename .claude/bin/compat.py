"""The operating-system layer of the flow: the only module that knows whether it runs on Windows or on POSIX.

`agentic.py` and `upgrade.py` use it for file locks, process groups and killing, finding executables (`.cmd` files on
Windows), UTF-8 standard streams and line-ending-independent content hashes. Every function decides on IS_WINDOWS at
call time, so tests can patch it and check both branches on any system.
"""
import contextlib
import errno
import hashlib
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

IS_WINDOWS = os.name == "nt"
MARK_TIMEOUT_S = 5
MARK_IS_QUICK = os.path.exists("/proc/self/stat")  # elsewhere another program is asked, which may take seconds
STAT_START_TIME = 18  # the 22nd field of /proc/<pid>/stat, counted after the state, which is the 3rd
DEAD_STATES = ("Z", "X")
LOCK_RETRY_S = 0.05  # msvcrt's LK_LOCK gives up after ~10 s with OSError: keep trying while another process holds it
# The errors that mean "someone else holds the lock". Any other OSError is real and must not be retried forever.
LOCK_BUSY_ERRNOS = {errno.EDEADLK, getattr(errno, "EDEADLOCK", errno.EDEADLK), errno.EACCES}


@contextlib.contextmanager
def locked(fh):
    """Exclusive lock of an open file for the block. The data is flushed before the lock is released."""
    if IS_WINDOWS:
        import msvcrt
        fh.seek(0)
        while True:
            try:
                msvcrt.locking(fh.fileno(), msvcrt.LK_LOCK, 1)
                break
            except OSError as e:
                if e.errno not in LOCK_BUSY_ERRNOS:
                    raise
                time.sleep(LOCK_RETRY_S)
        try:
            yield fh
        finally:
            fh.flush()
            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
    else:
        import fcntl
        fcntl.flock(fh, fcntl.LOCK_EX)
        try:
            yield fh
        finally:
            fh.flush()
            fcntl.flock(fh, fcntl.LOCK_UN)


def _try_lock(fh) -> bool:
    """One try at an exclusive lock, without waiting; False when somebody else holds it."""
    try:
        if IS_WINDOWS:
            import msvcrt
            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError as e:
        if e.errno not in LOCK_BUSY_ERRNOS | {errno.EAGAIN, errno.EWOULDBLOCK}:
            raise
        return False


def _unlock(fh) -> None:
    if IS_WINDOWS:
        import msvcrt
        fh.seek(0)
        msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
    else:
        import fcntl
        fcntl.flock(fh, fcntl.LOCK_UN)


@contextlib.contextmanager
def locked_within(fh, seconds: float):
    """An exclusive lock of an open file for the block, waiting at most `seconds` (0: one try). Yields whether it was
    taken; the system releases it when the process dies (design 0098)."""
    deadline = time.monotonic() + seconds
    taken = _try_lock(fh)
    while not taken and time.monotonic() < deadline:
        time.sleep(LOCK_RETRY_S)
        taken = _try_lock(fh)
    try:
        yield taken
    finally:
        if taken:
            _unlock(fh)


def group_kwargs() -> dict:
    """Popen arguments that start the child in its own process group, so kill_tree can end it with its children."""
    if IS_WINDOWS:
        return {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
    return {"start_new_session": True}


def kill_tree(pid: int) -> None:
    """Ends the process and its children. Never raises: the process may already be gone."""
    try:
        if IS_WINDOWS:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(pid)], stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL)
        else:
            import signal
            os.killpg(pid, signal.SIGTERM)
    except (OSError, subprocess.SubprocessError):
        pass


def _stat(pid):
    """(the state, the fields after it) that Linux gives for a process; ("", []) when it gives none."""
    try:
        stat = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8", errors="replace")
        state, *fields = stat.rpartition(")")[2].split()  # the program's name, before it, may hold anything
        return state, fields
    except (OSError, ValueError):
        return "", []


def process_mark(pid: int):
    """Something that tells this process from any later one with the same pid (its start time), or None when it cannot
    be read: no such process, no tool to ask, or no answer in time."""
    if not IS_WINDOWS and MARK_IS_QUICK:
        state, fields = _stat(pid)
        return None if state in DEAD_STATES or len(fields) <= STAT_START_TIME else fields[STAT_START_TIME]
    ask = ["powershell", "-NoProfile", "-NonInteractive", "-Command", f"(Get-Process -Id {int(pid)}).StartTime.Ticks"] \
        if IS_WINDOWS else ["ps", "-o", "lstart=", "-p", str(pid)]
    try:
        r = subprocess.run(ask, capture_output=True, text=True, timeout=MARK_TIMEOUT_S, stdin=subprocess.DEVNULL,
                           encoding="utf-8", errors="replace",
                           env=dict(os.environ, LC_ALL="C", TZ="UTC"))
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout.strip() or None if r.returncode == 0 else None


def alive(pid: int) -> bool:
    """Whether some process that has not ended has that pid; True when it cannot be told."""
    if not IS_WINDOWS:
        if _stat(pid)[0] in DEAD_STATES:
            return False
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        except OSError:
            pass  # another user's
        return True
    try:
        r = subprocess.run(["tasklist", "/FI", f"PID eq {int(pid)}", "/NH", "/FO", "CSV"], capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=MARK_TIMEOUT_S,
                           stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return True
    return r.returncode != 0 or f'"{pid}"' in r.stdout


def end(proc: subprocess.Popen, grace: float = 5) -> None:
    """Ends the process and its children and waits for it. A child that ignores the request is killed after
    `grace` seconds, so a timeout can never wait forever."""
    kill_tree(proc.pid)
    try:
        proc.communicate(timeout=grace)
    except subprocess.TimeoutExpired:
        if not IS_WINDOWS:
            import signal
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except OSError:
                pass
        proc.communicate()


def split(command: str) -> list[str]:
    """shlex.split for a command a person wrote. On Windows a backslash is a path separator, not an escape
    (`C:\\Tools\\claude.exe`, `.\\gradlew.bat`), and Windows takes the forward slash it becomes."""
    import shlex  # not at the top: every hook call loads this module
    return shlex.split(command.replace("\\", "/") if IS_WINDOWS else command)


def resolve(argv: list[str]) -> list[str]:
    """A copy of argv with the program replaced by its full path when it is on PATH (on Windows, `npm` becomes
    `npm.cmd` through PATHEXT). Unchanged otherwise, so the caller still gets FileNotFoundError."""
    if not argv:
        return list(argv)
    found = shutil.which(argv[0])
    return [found or argv[0], *argv[1:]]


def utf8_stdio() -> None:
    """Standard output and error in UTF-8, whatever the console's encoding."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


def read_stdin_text() -> str:
    """Standard input decoded as UTF-8 (hooks and the workflow send UTF-8 JSON)."""
    return sys.stdin.buffer.read().decode("utf-8")


def content_hash(path) -> str:
    """sha256 of the file with CRLF turned into LF: a checkout with Windows line endings counts as the same content."""
    return hashlib.sha256(Path(path).read_bytes().replace(b"\r\n", b"\n")).hexdigest()

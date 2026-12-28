"""The sandbox on a Mac. Needs no administrator and installs nothing.

The code runs under Seatbelt, the sandbox that macOS itself uses. Everything is forbidden but
what the profile names: Python, the libraries of macOS, and an empty folder for each run. It
gets no network, no other programs and no contact with those that are running. macOS has no
limit on memory that holds, so we watch it and stop the code. Only the standard library is
used here.
"""

import ctypes
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

MEMORY = 300 * 1024 * 1024
DISK = 64 * 1024 * 1024
MAX_OUTPUT = 50_000
MAX_FILES = 2_000
#: No core dumps, files of at most 64 MB (in blocks of 512 bytes), and few open files.
LIMITS = f'ulimit -c 0 && ulimit -f {DISK // 512} && ulimit -n 256 && exec "$@"'

PROFILE = """(version 1)
(deny default)
(allow process-exec (literal {python}))
(allow file-read* file-map-executable
  (subpath {home})
  (subpath "/usr/lib")
  (subpath "/System/Library")
  (subpath "/System/Volumes/Preboot/Cryptexes/OS")
  (subpath "/private/var/db/dyld"))
(allow file-read*
  (literal "/")
  (literal "/dev/null")
  (literal "/dev/random")
  (literal "/dev/urandom")
  (literal "/private/etc/localtime")
  (subpath "/private/var/db/timezone")
  (subpath "/usr/share/locale")
  (subpath "/usr/share/zoneinfo"))
(allow file-read-metadata (literal "/etc") (literal "/var") (literal "/tmp") {parents})
(allow file-read* file-write* (subpath {folder}))
(allow file-write-data (literal "/dev/null"))
(allow sysctl-read
  (sysctl-name-prefix "hw.")
  (sysctl-name "kern.argmax")
  (sysctl-name "kern.hostname")
  (sysctl-name "kern.osproductversion")
  (sysctl-name "kern.osrelease")
  (sysctl-name "kern.ostype")
  (sysctl-name "kern.osversion")
  (sysctl-name "kern.usrstack64")
  (sysctl-name "kern.version"))
(allow signal (target self))
"""


class Used(ctypes.Structure):
    """rusage_info_v0 in <sys/resource.h>."""

    _fields_ = (
        ("uuid", ctypes.c_uint8 * 16),
        ("times", ctypes.c_uint64 * 2),
        ("wakeups", ctypes.c_uint64 * 2),
        ("pageins", ctypes.c_uint64),
        ("wired", ctypes.c_uint64),
        ("resident", ctypes.c_uint64),
        ("footprint", ctypes.c_uint64),
        ("started", ctypes.c_uint64),
        ("ended", ctypes.c_uint64),
    )


def prepare(box: Path) -> None:
    box.mkdir(mode=0o700, parents=True, exist_ok=True)


def approved(box: Path) -> bool:
    """Only after sandbox.check() has seen that the walls hold on this computer."""
    return (box / "provad").exists()


def approve(box: Path, holds: bool) -> None:
    if holds:
        (box / "provad").touch()
    else:
        remove(box)


def remove(box: Path) -> None:
    shutil.rmtree(box, ignore_errors=True)


def _quoted(path: Path) -> str:
    return '"' + str(path).replace("\\", "\\\\").replace('"', '\\"') + '"'


def profile(python: Path, home: Path, folder: Path) -> str:
    """All paths must be the real ones, since Seatbelt does not follow links."""
    parents = sorted({*python.parents, *home.parents, *folder.parents})
    return PROFILE.format(
        python=_quoted(python),
        home=_quoted(home),
        folder=_quoted(folder),
        parents=" ".join(f"(literal {_quoted(p)})" for p in parents if p.name),
    )


def _memory(pid: int) -> int:
    """What the process uses, compressed memory included. 0 when it has ended."""
    used = Used()
    libproc = ctypes.CDLL("/usr/lib/libproc.dylib")
    return used.footprint if libproc.proc_pid_rusage(pid, 0, ctypes.byref(used)) == 0 else 0


def _size(folder: Path) -> tuple[int, int]:
    total = count = 0
    for root, folders, files in os.walk(folder):
        count += len(folders)
        for name in files:
            count += 1
            try:
                total += os.lstat(os.path.join(root, name)).st_size
            except OSError:
                pass
    return total, count


def _kill(child: subprocess.Popen) -> None:
    try:
        os.killpg(child.pid, signal.SIGKILL)
    except OSError:
        pass


_one_at_a_time = threading.Lock()


def run(box: Path, code: str, seconds: float) -> dict[str, Any]:
    """The same answer as runner.py gives."""
    with _one_at_a_time:
        prepare(box)
        folder = Path(tempfile.mkdtemp(prefix="arbete-", dir=box)).resolve()
        try:
            (folder / "program.py").write_text(code, encoding="utf-8", newline="\n")
            return _follow(folder, seconds)
        finally:
            shutil.rmtree(folder, ignore_errors=True)


def _follow(folder: Path, seconds: float) -> dict[str, Any]:
    python = Path(sys.executable).resolve()
    rules = profile(python, Path(sys.base_prefix).resolve(), folder)
    begun = time.monotonic()
    child = subprocess.Popen(
        [
            "/bin/sh", "-c", LIMITS, "sh",
            "/usr/bin/nice", "-n", "5",
            "/usr/bin/sandbox-exec", "-p", rules,
            python, "-I", "-B", "-X", "utf8", "-u", folder / "program.py",
        ],
        cwd=folder,
        # Nothing about the user. The profile lets it see the name of the computer, for uname().
        env={"HOME": str(folder), "TMPDIR": str(folder), "PATH": "/usr/bin:/bin"},
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )  # fmt: skip
    output = bytearray()
    flooded = threading.Event()

    def read() -> None:
        while part := child.stdout.read1(65536):
            output.extend(part[: MAX_OUTPUT - len(output)])
            if len(output) >= MAX_OUTPUT:
                flooded.set()
                _kill(child)
                return

    reader = threading.Thread(target=read, daemon=True)
    reader.start()
    state = ""
    try:
        while child.poll() is None:
            size, count = _size(folder)
            if time.monotonic() - begun > seconds:
                state = "timeout"
            elif _memory(child.pid) > MEMORY:
                state = "memory"
            elif size > DISK or count > MAX_FILES:
                state = "disk"
            if state:
                break
            time.sleep(0.01)
    finally:
        took = time.monotonic() - begun
        if child.poll() is None:
            _kill(child)
        child.wait()
        reader.join(1)
    text = bytes(output).decode("utf-8", errors="replace").replace("\r\n", "\n")
    text = text.replace(str(folder) + os.sep, "").replace("\x00", "")
    if flooded.is_set():
        state = "flood"
    elif state == "disk":
        state, text = "error", text + "\nProgrammet stoppades: det skrev för mycket till disken.\n"
    return {
        "state": state or ("ok" if child.returncode == 0 else "error"),
        "output": text,
        "seconds": round(took, 2),
    }

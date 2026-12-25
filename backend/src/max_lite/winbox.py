"""The sandbox on Windows, for the USB stick. Needs no administrator and installs nothing.

The code runs in an AppContainer of the strictest kind (LPAC), which Windows gives no
network and no files but those that name it. Those are a copy of Python that it can read,
and an empty folder for each run. A job object limits memory, processes and time, and ends
everything at once. Only the standard library is used here.
"""

import ctypes
import os
import shutil
import subprocess
import sys
import threading
import time
import uuid
from ctypes import wintypes
from pathlib import Path
from typing import Any

NAME = os.environ.get("MAX_LITE_BOX", "max-lite-sticka-kod")
MEMORY = 300 * 1024 * 1024
DISK = 64 * 1024 * 1024
MAX_OUTPUT = 50_000
MAX_FILES = 2_000
#: Python itself, without what only the app uses.
#: _wmi would crash there, and Python manages without.
SKIP = ("_ssl.pyd", "libssl-3.dll", "_msi.pyd", "_wmi.pyd", "winsound.pyd", "*._pth", "__pycache__")

DWORD, HANDLE, SIZE, PTR = wintypes.DWORD, wintypes.HANDLE, ctypes.c_size_t, ctypes.c_void_p


class StartupInfo(ctypes.Structure):
    _fields_ = (
        ("cb", DWORD),
        ("texts", PTR * 3),
        ("sizes", DWORD * 7),
        ("flags", DWORD),
        ("show", wintypes.WORD),
        ("reserved", wintypes.WORD),
        ("reserved2", PTR),
        ("stdin", HANDLE),
        ("stdout", HANDLE),
        ("stderr", HANDLE),
        ("attributes", PTR),
    )


class ProcessInfo(ctypes.Structure):
    _fields_ = (("process", HANDLE), ("thread", HANDLE), ("pid", DWORD), ("tid", DWORD))


class Capabilities(ctypes.Structure):
    _fields_ = (("sid", PTR), ("list", PTR), ("count", DWORD), ("reserved", DWORD))


class Capability(ctypes.Structure):
    _fields_ = (("sid", PTR), ("attributes", DWORD))


class SecurityAttributes(ctypes.Structure):
    _fields_ = (("length", DWORD), ("descriptor", PTR), ("inherit", wintypes.BOOL))


class Limits(ctypes.Structure):
    _fields_ = (
        ("times", ctypes.c_int64 * 2),
        ("flags", DWORD),
        ("sizes", SIZE * 2),
        ("processes", DWORD),
        ("affinity", SIZE),
        ("priority", DWORD),
        ("scheduling", DWORD),
        ("counters", ctypes.c_uint64 * 6),
        ("process_memory", SIZE),
        ("job_memory", SIZE),
        ("peaks", SIZE * 2),
    )


class Used(ctypes.Structure):
    _fields_ = (
        ("times", ctypes.c_int64 * 4),
        ("counts", DWORD * 4),
        ("operations", ctypes.c_uint64 * 3),
        ("read", ctypes.c_uint64),
        ("written", ctypes.c_uint64),
        ("other", ctypes.c_uint64),
    )


def _load() -> tuple[Any, Any, Any]:
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    userenv = ctypes.WinDLL("userenv")
    advapi = ctypes.WinDLL("advapi32", use_last_error=True)
    kernel.CreateJobObjectW.restype = HANDLE
    kernel.CreateJobObjectW.argtypes = [PTR, wintypes.LPCWSTR]
    kernel.SetInformationJobObject.argtypes = [HANDLE, ctypes.c_int, PTR, DWORD]
    kernel.QueryInformationJobObject.argtypes = [HANDLE, ctypes.c_int, PTR, DWORD, PTR]
    kernel.TerminateJobObject.argtypes = [HANDLE, wintypes.UINT]
    kernel.InitializeProcThreadAttributeList.argtypes = [PTR, DWORD, DWORD, PTR]
    kernel.UpdateProcThreadAttribute.argtypes = [PTR, DWORD, SIZE, PTR, SIZE, PTR, PTR]
    kernel.DeleteProcThreadAttributeList.argtypes = [PTR]
    kernel.CreateProcessW.argtypes = [
        wintypes.LPCWSTR, wintypes.LPWSTR, PTR, PTR, wintypes.BOOL, DWORD, PTR,
        wintypes.LPCWSTR, PTR, PTR,
    ]  # fmt: skip
    kernel.WaitForSingleObject.argtypes = [HANDLE, DWORD]
    kernel.GetExitCodeProcess.argtypes = [HANDLE, PTR]
    kernel.CloseHandle.argtypes = [HANDLE]
    kernel.CreatePipe.argtypes = [PTR, PTR, PTR, DWORD]
    kernel.SetHandleInformation.argtypes = [HANDLE, DWORD, DWORD]
    kernel.LocalFree.argtypes = [PTR]
    userenv.DeriveAppContainerSidFromAppContainerName.argtypes = [wintypes.LPCWSTR, PTR]
    userenv.CreateAppContainerProfile.argtypes = [*[wintypes.LPCWSTR] * 3, PTR, DWORD, PTR]
    userenv.DeleteAppContainerProfile.argtypes = [wintypes.LPCWSTR]
    advapi.ConvertSidToStringSidW.argtypes = [PTR, PTR]
    advapi.FreeSid.argtypes = [PTR]
    return kernel, userenv, advapi


def _ok(result: Any) -> None:
    if not result:
        raise ctypes.WinError(ctypes.get_last_error())


def _sid() -> tuple[PTR, str]:
    kernel, userenv, advapi = _load()
    sid, text = PTR(), wintypes.LPWSTR()
    if userenv.DeriveAppContainerSidFromAppContainerName(NAME, ctypes.byref(sid)):
        raise OSError("Windows kan inte isolera program.")
    _ok(advapi.ConvertSidToStringSidW(sid, ctypes.byref(text)))
    name = text.value
    kernel.LocalFree(text)
    return sid, name


def _may_read_registry() -> Capability:
    """The one thing it is given: Python does not start without the settings of Windows."""
    derive = ctypes.WinDLL("kernelbase", use_last_error=True).DeriveCapabilitySidsFromName
    derive.argtypes = [wintypes.LPCWSTR, PTR, PTR, PTR, PTR]
    groups, sids = ctypes.POINTER(PTR)(), ctypes.POINTER(PTR)()
    counts = (DWORD(), DWORD())
    _ok(
        derive(
            "registryRead", ctypes.byref(groups), ctypes.byref(counts[0]), ctypes.byref(sids),
            ctypes.byref(counts[1]),
        )
    )  # fmt: skip
    return Capability(sids[0], 4)  # SE_GROUP_ENABLED


def _profile() -> Path:
    """Windows wants to know of the AppContainer. This is forgotten again after each run."""
    _, userenv, advapi = _load()
    forget()
    sid = PTR()
    if userenv.CreateAppContainerProfile(NAME, NAME, NAME, None, 0, ctypes.byref(sid)):
        raise OSError("Windows kan inte isolera program.")
    advapi.FreeSid(sid)
    return Path(os.environ["LOCALAPPDATA"], "Packages", NAME)


def forget() -> None:
    _load()[1].DeleteAppContainerProfile(NAME)


def _allow(folder: Path, rights: str) -> None:
    subprocess.run(
        [Path(os.environ["SystemRoot"], "System32", "icacls.exe"), folder, "/grant",
         f"*{_sid()[1]}:(OI)(CI){rights}", "/q"],
        check=True, capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW,
    )  # fmt: skip


def prepare(box: Path) -> None:
    """Puts a Python that the code may read in the folder, which must be on an NTFS disk."""
    ready = box / "klar"
    if ready.exists():
        return
    shutil.rmtree(box, ignore_errors=True)
    box.mkdir(parents=True)
    source = Path(sys._base_executable).parent
    shutil.copytree(source, box / "python", ignore=shutil.ignore_patterns(*SKIP))
    _allow(box / "python", "(RX)")
    ready.touch()


def approved(box: Path) -> bool:
    """Only after sandbox.check() has seen that the walls hold on this computer."""
    return (box / "provad").exists()


def approve(box: Path, holds: bool) -> None:
    if holds:
        (box / "provad").touch()
    else:
        remove(box)


def remove(box: Path) -> None:
    forget()
    shutil.rmtree(box, ignore_errors=True)


def _size(folder: Path) -> tuple[int, int]:
    total = count = 0
    for root, _, files in os.walk(folder):
        for name in files:
            count += 1
            try:
                total += os.lstat(os.path.join(root, name)).st_size
            except OSError:
                pass
    return total, count


def _start(command: list[str], folder: Path, job: HANDLE) -> tuple[ProcessInfo, int]:
    """The process and the descriptor its output is read from."""
    import msvcrt

    kernel, _, advapi = _load()
    inherit = SecurityAttributes(ctypes.sizeof(SecurityAttributes), None, True)
    ends = [HANDLE() for _ in range(4)]
    out_read, out_write, in_read, in_write = ends
    _ok(
        kernel.CreatePipe(ctypes.byref(out_read), ctypes.byref(out_write), ctypes.byref(inherit), 0)
    )
    _ok(kernel.CreatePipe(ctypes.byref(in_read), ctypes.byref(in_write), ctypes.byref(inherit), 0))
    kernel.SetHandleInformation(out_read, 1, 0)
    kernel.SetHandleInformation(in_write, 1, 0)

    sid, _ = _sid()
    held = (HANDLE * 2)(out_write, in_read)
    jobs = (HANDLE * 1)(job)
    registry = _may_read_registry()
    rules = Capabilities(sid, ctypes.addressof(registry), 1, 0)
    strict = DWORD(1)
    no_children = DWORD(1)
    no_screen = ctypes.c_uint64(1 << 28)
    wanted = (
        (0x20009, rules),  # SECURITY_CAPABILITIES: an AppContainer
        (0x2000F, strict),  # ALL_APPLICATION_PACKAGES_POLICY: opt out, which makes it an LPAC
        (0x20002, held),  # HANDLE_LIST: nothing else of ours goes with it
        (0x2000D, jobs),  # JOB_LIST: inside the limits from the first instruction
        (0x2000E, no_children),  # CHILD_PROCESS_POLICY
        (0x20007, no_screen),  # MITIGATION_POLICY: no windows, screen or clipboard at all
    )
    size = SIZE()
    kernel.InitializeProcThreadAttributeList(None, len(wanted), 0, ctypes.byref(size))
    attributes = ctypes.create_string_buffer(size.value)
    info = ProcessInfo()
    # Nothing about the user or the computer.
    environment = {
        "LOCALAPPDATA": str(folder),  # Windows changes it to the folder of the profile
        "PYTHONUTF8": "1",
        "SystemRoot": os.environ["SystemRoot"],
        "TEMP": str(folder),
        "TMP": str(folder),
    }
    block = ctypes.create_unicode_buffer(
        "".join(f"{k}={v}\0" for k, v in environment.items()) + "\0"
    )
    try:
        _ok(
            kernel.InitializeProcThreadAttributeList(attributes, len(wanted), 0, ctypes.byref(size))
        )
        for kind, value in wanted:
            _ok(
                kernel.UpdateProcThreadAttribute(
                    attributes, 0, kind, ctypes.byref(value), ctypes.sizeof(value), None, None
                )
            )
        start = StartupInfo(flags=0x100, stdin=in_read, stdout=out_write, stderr=out_write)
        start.cb = ctypes.sizeof(start)
        start.attributes = ctypes.cast(attributes, PTR)
        # EXTENDED_STARTUPINFO | UNICODE_ENVIRONMENT | DETACHED_PROCESS | BELOW_NORMAL_PRIORITY
        flags = 0x80000 | 0x400 | 0x8 | 0x4000
        _ok(
            kernel.CreateProcessW(
                command[0], ctypes.create_unicode_buffer(subprocess.list2cmdline(command)),
                None, None, True, flags, block, str(folder), ctypes.byref(start),
                ctypes.byref(info),
            )
        )  # fmt: skip
        kernel.CloseHandle(info.thread)
        return info, msvcrt.open_osfhandle(out_read.value, os.O_RDONLY)
    except OSError:
        kernel.CloseHandle(out_read)
        raise
    finally:
        kernel.DeleteProcThreadAttributeList(attributes)
        for end in (out_write, in_read, in_write):
            kernel.CloseHandle(end)
        advapi.FreeSid(sid)


def _job() -> HANDLE:
    kernel, _, _ = _load()
    job = kernel.CreateJobObjectW(None, None)
    _ok(job)
    # KILL_ON_JOB_CLOSE | DIE_ON_UNHANDLED_EXCEPTION | JOB_MEMORY | ACTIVE_PROCESS
    limits = Limits(flags=0x2000 | 0x400 | 0x200 | 0x8, processes=1, job_memory=MEMORY)
    _ok(kernel.SetInformationJobObject(job, 9, ctypes.byref(limits), ctypes.sizeof(limits)))
    # No clipboard, no windows of others, no logging out.
    screen = DWORD(0xFF)
    _ok(kernel.SetInformationJobObject(job, 4, ctypes.byref(screen), ctypes.sizeof(screen)))
    return job


_one_at_a_time = threading.Lock()


def run(box: Path, code: str, seconds: float) -> dict[str, Any]:
    """The same answer as runner.py gives."""
    with _one_at_a_time:
        prepare(box)
        kernel, _, _ = _load()
        folder = box / f"arbete-{uuid.uuid4().hex}"
        folder.mkdir()
        job = None
        try:
            (folder / "program.py").write_text(code, encoding="utf-8", newline="\n")
            _allow(folder, "(M)")
            profile = _profile()
            job = _job()
            python = str(box / "python" / "python.exe")
            begun = time.monotonic()
            command = [python, "-I", "-X", "utf8", "-u", str(folder / "program.py")]
            child, output_from = _start(command, folder, job)
            return _follow(kernel, job, child, output_from, (folder, profile), begun, seconds)
        finally:
            if job:
                kernel.CloseHandle(job)  # and with it whatever is still running
            for _ in range(20):
                shutil.rmtree(folder, ignore_errors=True)
                if not folder.exists():
                    break
                time.sleep(0.05)
            forget()


def _follow(kernel, job, child, output_from, folders, begun, seconds) -> dict[str, Any]:
    output = bytearray()
    flooded = threading.Event()

    def read() -> None:
        with open(output_from, "rb", buffering=0) as pipe:
            while part := pipe.read(65536):
                output.extend(part[: MAX_OUTPUT - len(output)])
                if len(output) >= MAX_OUTPUT:
                    flooded.set()
                    kernel.TerminateJobObject(job, 1)
                    return

    reader = threading.Thread(target=read, daemon=True)
    reader.start()
    state = ""
    used = Used()
    while kernel.WaitForSingleObject(child.process, 50) != 0:
        if time.monotonic() - begun > seconds:
            state = "timeout"
            break
        kernel.QueryInformationJobObject(job, 8, ctypes.byref(used), ctypes.sizeof(used), None)
        size, count = map(sum, zip(*map(_size, folders), strict=True))
        if used.written > DISK + MAX_OUTPUT or size > DISK or count > MAX_FILES:
            state = "disk"
            break
    took = time.monotonic() - begun
    kernel.TerminateJobObject(job, 1)
    kernel.WaitForSingleObject(child.process, 5_000)
    ended = DWORD()
    kernel.GetExitCodeProcess(child.process, ctypes.byref(ended))
    kernel.CloseHandle(child.process)
    reader.join(1)
    if flooded.is_set():
        state = "flood"
    text = bytes(output).decode("utf-8", errors="replace").replace("\r\n", "\n")
    text = text.replace(str(folders[0]) + os.sep, "").replace("\x00", "")
    if state == "disk":
        state, text = "error", text + "\nProgrammet stoppades: det skrev för mycket till disken.\n"
    # STATUS_NO_MEMORY, STATUS_COMMITMENT_LIMIT
    if not state and ended.value in (0xC0000017, 0xC000012D):
        state = "memory"
    return {
        "state": state or ("ok" if ended.value == 0 else "error"),
        "output": text,
        "seconds": round(took, 2),
    }

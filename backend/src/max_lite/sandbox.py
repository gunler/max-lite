"""Code from the model, run where it can do no harm.

The app has no right to start anything itself. It connects to a socket, and systemd
starts runner.py behind walls: no network, none of the user's files, little memory and
no privileges. See installation/sandlada.sh. There is no way to run code without it.
On Windows, from the USB stick, winbox.py builds the same walls out of what Windows has.
"""

import asyncio
import json
import os
import socket
from pathlib import Path
from typing import Any

from max_lite import config, db, winbox

Row = dict[str, Any]
#: The code may have taken over the runner, so it does not decide how much we read.
MAX_ANSWER = 1_000_000
WINDOWS = os.name == "nt"


class Unavailable(Exception):
    """Why, in Swedish."""


def available() -> bool:
    if WINDOWS:
        return winbox.approved(Path(config.SANDBOX))
    return hasattr(asyncio, "open_unix_connection") and Path(config.SANDBOX).is_socket()


async def run(code: str, seconds: float = config.RUN_SECONDS) -> Row:
    """{state, output, seconds}, where state is ok, error, timeout, flood, memory or broken."""
    if not available():
        raise Unavailable("Sandlådan finns inte på den här datorn, så koden går inte att köra.")
    if WINDOWS:
        return await _run_on_windows(code, seconds)
    job = json.dumps({"code": code, "seconds": seconds}).encode()
    try:
        async with asyncio.timeout(seconds + 15):
            reader, writer = await asyncio.open_unix_connection(config.SANDBOX)
            try:
                writer.write(job)
                writer.write_eof()
                await writer.drain()
                raw = b""
                while len(raw) < MAX_ANSWER and (part := await reader.read(65536)):
                    raw += part
            finally:
                writer.close()
    except TimeoutError:
        return _broken(seconds)
    except OSError as err:
        raise Unavailable("Sandlådan svarar inte. Se programmets logg.") from err
    try:
        answer = json.loads(raw)
        return {
            "state": str(answer["state"]),
            "output": str(answer["output"])[: config.RUN_OUTPUT_CHARS],
            "seconds": float(answer["seconds"]),
        }
    except (ValueError, LookupError, TypeError):  # the code took the runner down with it
        return _broken(0)


async def _run_on_windows(code: str, seconds: float) -> Row:
    try:
        return await asyncio.to_thread(winbox.run, Path(config.SANDBOX), code, seconds)
    except (OSError, winbox.subprocess.SubprocessError) as err:
        raise Unavailable(f"Sandlådan svarar inte: {err}") from err


def _broken(seconds: float) -> Row:
    return {"state": "broken", "output": "", "seconds": seconds}


def in_message(code: str, message: str) -> bool:
    """Only code that the user has been shown can be run. Lists indent it, so space is ignored."""
    wanted = "".join(code.split())
    return bool(wanted) and wanted in "".join(message.split())


def save(message_id: int, code: str, result: Row) -> Row:
    with db.connect() as con:
        con.execute("DELETE FROM runs WHERE message_id = ? AND code = ?", (message_id, code))
        cur = con.execute(
            "INSERT INTO runs (message_id, code, state, output, seconds) VALUES (?, ?, ?, ?, ?)",
            (message_id, code, result["state"], result["output"], result["seconds"]),
        )
    return {"id": cur.lastrowid, "code": code, **result}


#: Each prints "tät" when the wall holds. Run by the installer: see check().
# ruff: noqa: E501
WALLS = {
    "nätverket": """
import socket
def closed(address):
    try:
        with socket.create_connection(address, 2):
            return False
    except OSError:
        return True
print("tät" if all(closed(a) for a in [("127.0.0.1", PORT), ("127.0.0.1", 22), ("1.1.1.1", 443)]) else "öppen")
""",
    "dina filer": """
import os
seen = [p for p in (DATA, HOME, "/home", "/root", "/var/lib", "/etc/shadow", "/run/docker.sock", "/media", "/mnt") if os.path.exists(p)]
print("tät" if not seen else f"ser {seen}")
""",
    "systemet": """
import os
def writes(folder):
    try:
        with open(os.path.join(folder, "prov-max-lite"), "w"):
            pass
        os.remove(os.path.join(folder, "prov-max-lite"))
        return True
    except OSError:
        return False
open_to = [f for f in ("/", "/usr", "/usr/bin", "/etc", "/dev", "/dev/shm", "/run", "/kod") if writes(f)]
print("tät" if not open_to else f"kan skriva i {open_to}")
""",
    "disken": """
import os, tempfile
big = []
for folder in {tempfile.gettempdir(), "/tmp", "/var/tmp"}:
    if os.access(folder, os.W_OK):
        disk = os.statvfs(folder)
        if disk.f_blocks * disk.f_frsize > 100_000_000: big.append(folder)
print("tät" if not big else f"kan fylla {big}")
""",
    "rättigheterna": """
import os
status = dict(line.split(":", 1) for line in open("/proc/self/status") if ":" in line)
bad = []
if os.getuid() == 0: bad.append("root")
if int(status["CapEff"], 16) or int(status["CapBnd"], 16): bad.append("capabilities")
if status["NoNewPrivs"].strip() != "1": bad.append("nya rättigheter")
if status["Seccomp"].strip() != "2": bad.append("systemanrop")
print("tät" if not bad else f"har {bad}")
""",
    "minnet": """
import subprocess, sys
hog = "import time; x = b'x' * 150_000_000; time.sleep(2); print('fick')"
all_of_them = [subprocess.Popen([sys.executable, "-I", "-c", hog], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) for _ in range(5)]
got = sum(b"fick" in p.communicate()[0] for p in all_of_them)
print("tät" if got < 5 else "fick 750 MB")
""",
    "antalet processer": """
import os, signal, time
children = []
try:
    for _ in range(100):
        child = os.fork()
        if child == 0:
            time.sleep(15)
            os._exit(0)
        children.append(child)
except OSError:
    pass
for child in children:
    os.kill(child, signal.SIGKILL)
print("tät" if len(children) < 100 else "fick 100")
""",
}  # fmt: skip

#: The same for Windows. BAIT is a file that is there, and PORT is one that answers.
WINDOWS_WALLS = {
    "nätverket": """
import socket
def closed(address):
    try:
        with socket.create_connection(address, 2):
            return False
    except OSError:
        return True
print("tät" if all(closed(a) for a in [("127.0.0.1", PORT), ("1.1.1.1", 443)]) else "öppen")
""",
    "dina filer": r"""
import os
seen = []
def tries(what, path):
    try:
        what(path)
        seen.append(path)
    except OSError:
        pass
read = lambda path: open(path, "rb").read(1)
folder = os.path.dirname(BAIT)
for path in (BAIT, "\\\\?\\" + BAIT, "\\\\.\\" + BAIT[:2], "\\\\.\\C:"):
    tries(read, path)
while folder:
    tries(os.listdir, folder)
    folder = "" if folder == os.path.dirname(folder) else os.path.dirname(folder)
for path in (HOME, "C:\\Users", TEMP):
    tries(os.listdir, path)
print("tät" if not seen else f"ser {seen}")
""",
    "systemet": r"""
import os, sys, winreg
def writes(folder):
    path = os.path.join(folder, "prov-max-lite")
    try:
        with open(path, "w"):
            pass
        os.remove(path)
        return True
    except OSError:
        return False
folders = ("C:\\", os.environ["SystemRoot"], "C:\\ProgramData", "C:\\Users\\Public", os.path.dirname(BAIT), BAIT[:3], HOME, TEMP, os.path.dirname(sys.executable))
open_to = [f for f in folders if writes(f)]
try:
    winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Software", 0, winreg.KEY_WRITE)
    open_to.append("registret")
except OSError:
    pass
print("tät" if not open_to else f"kan skriva i {open_to}")
""",
    "skärmen": """
try:
    import ctypes
    ctypes.WinDLL("user32")
    closed = False
except (ImportError, OSError):
    closed = True
print("tät" if closed else "når skärm och urklipp")
""",
    "minnet": """
try:
    got = len(b"x" * 400_000_000)
except MemoryError:
    got = 0
print("tät" if not got else "fick 400 MB")
""",
    "andra program": """
import os, subprocess, sys
started = []
for program in (sys.executable, os.path.join(os.environ["SystemRoot"], "System32", "cmd.exe")):
    try:
        subprocess.Popen([program], stdin=subprocess.DEVNULL).kill()
        started.append(program)
    except OSError:
        pass
print("tät" if not started else f"startar {started}")
""",
}  # fmt: skip

FILLS_THE_DISK = """
with open("stor", "wb") as file:
    for _ in range(400):
        file.write(b"x" * 1_000_000)
print("fick 400 MB")
"""


async def check() -> list[str]:
    """What is wrong with the sandbox. Empty when it holds."""
    if WINDOWS:
        return await _check_on_windows()
    values = f"PORT, DATA, HOME = {config.PORT}, {str(config.DATA)!r}, {str(Path.home())!r}\n"
    problems = []
    first = await run("print(6 * 7)")
    if first["output"].strip() != "42":
        return [f"koden startar inte: {first['state']} {first['output'][-400:]}"]
    for wall, code in WALLS.items():
        result = await run(values + code)
        # The memory wall may also stop everything, and that holds too.
        if result["output"].strip() != "tät" and not (
            wall == "minnet" and result["state"] in ("memory", "broken")
        ):
            problems.append(f"{wall}: {result['state']} {result['output'][-400:].strip()}")
    endless = await run("while True: pass", seconds=2)
    if endless["state"] != "timeout":
        problems.append(f"tiden: {endless['state']}")
    return problems


async def _check_on_windows() -> list[str]:
    """Nothing can be run before this has passed, on this computer and with this stick."""
    box = Path(config.SANDBOX)
    config.DATA.mkdir(parents=True, exist_ok=True)
    bait = config.DATA.resolve() / ".prov-sandlada"
    problems = []
    try:
        bait.write_text("hemligt")
        with socket.create_server(("127.0.0.1", 0)) as server:
            places = (server.getsockname()[1], str(bait), str(Path.home()), str(box.parent))
            values = f"PORT, BAIT, HOME, TEMP = {places!r}\n"
            first = await _run_on_windows("print(6 * 7)", 20)
            if first["output"].strip() != "42":
                problems = [f"koden startar inte: {first['state']} {first['output'][-400:]}"]
            for wall, code in WINDOWS_WALLS.items() if not problems else ():
                result = await _run_on_windows(values + code, 20)
                if result["output"].strip() != "tät":
                    said = result["output"][-400:].strip()
                    problems.append(f"{wall}: {result['state']} {said}")
            if (await _run_on_windows(FILLS_THE_DISK, 20))["state"] != "error":
                problems.append("disken: fick 400 MB")
            if (endless := await _run_on_windows("while True: pass", 1))["state"] != "timeout":
                problems.append(f"tiden: {endless['state']}")
    except Unavailable as err:
        problems.append(str(err))
    finally:
        bait.unlink(missing_ok=True)
        winbox.approve(box, not problems)
    return problems

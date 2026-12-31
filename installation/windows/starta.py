"""Runs MAX Lite from the USB stick on Windows. Nothing is installed.

Everything runs as long as this window is open, and everything saved is on the stick.
Uses the Python that is on the stick.
"""

import ctypes
import json
import os
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
import webbrowser
from ctypes import wintypes
from pathlib import Path

sys.dont_write_bytecode = True
from max_lite import winbox  # noqa: E402

HERE = Path(__file__).resolve().parent
STICK = HERE.parent
ENGINE = HERE / "motor"
MODELS = STICK / "modeller"
DATA = STICK / "data"
LOGS = STICK / "loggar"
#: What tells the two MAX Lite apart, from installation/variant.sh, so both can run at once.
VARIANT = json.loads((HERE / "variant.json").read_text(encoding="utf-8"))
NAME, ID = VARIANT["name"], VARIANT["id"]
#: Not 8080, where llama.cpp has its own page and a browser may remember that one.
PORT, CHAT_PORT, SEARCH_PORT = VARIANT["ports"]
START_S = 900
#: Code from the answers runs here, on the disk of the computer. Gone when we stop.
BOX = Path(tempfile.gettempdir(), f"{ID}-sticka-sandlada")
LOW_MEMORY_MB = 5_000
#: Others on the network can reach it with this. Windows then asks about the firewall.
NETWORK = "--natverk" in sys.argv
NO_GPU = "--utan-gpu" in sys.argv
NEW_PASSWORD = "--byt-losenord" in sys.argv
QUIET = "--prov" in sys.argv  # for tests: no browser, and no waiting for Enter

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
kernel32.CreateJobObjectW.restype = wintypes.HANDLE
kernel32.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
kernel32.SetInformationJobObject.argtypes = [
    wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD,
]  # fmt: skip
kernel32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]


class Stop(Exception):
    """Why it cannot go on, in Swedish."""


class Limits(ctypes.Structure):
    _fields_ = (
        ("times", ctypes.c_int64 * 2),
        ("flags", wintypes.DWORD),
        ("sizes", ctypes.c_size_t * 2),
        ("processes", wintypes.DWORD),
        ("affinity", ctypes.c_size_t),
        ("classes", wintypes.DWORD * 2),
        ("counters", ctypes.c_uint64 * 6),
        ("memory", ctypes.c_size_t * 4),
    )


class Memory(ctypes.Structure):
    _fields_ = (
        ("length", wintypes.DWORD),
        ("load", wintypes.DWORD),
        ("total", ctypes.c_uint64),
        ("available", ctypes.c_uint64),
        ("more", ctypes.c_uint64 * 5),
    )


def close_together() -> wintypes.HANDLE:
    """All that we start ends with us, also when the window is just closed."""
    job = kernel32.CreateJobObjectW(None, None)
    limits = Limits(flags=0x2000)  # KILL_ON_JOB_CLOSE
    ok = job and kernel32.SetInformationJobObject(
        job, 9, ctypes.byref(limits), ctypes.sizeof(limits)
    )
    if not ok:
        raise Stop("Windows lät inte MAX Lite hålla ordning på sina program.")
    return job


def free_memory_mb() -> int:
    memory = Memory(length=ctypes.sizeof(Memory))
    kernel32.GlobalMemoryStatusEx(ctypes.byref(memory))
    return memory.available // 1_048_576


def taken(port: int) -> bool:
    with socket.socket() as sock:
        sock.settimeout(0.5)
        return sock.connect_ex(("127.0.0.1", port)) == 0


def answers(url: str) -> bool:
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(url, timeout=3):
            return True
    except OSError:
        return False


def graphics() -> list[str]:
    """What the engine can use. Empty when the processor has to do it all."""
    try:
        listed = subprocess.run(
            [ENGINE / "llama-server.exe", "--list-devices"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=90,
            check=False,
        )  # fmt: skip
    except subprocess.TimeoutExpired:
        return []
    lines = (listed.stdout + listed.stderr).split("Available devices:")[-1].splitlines()
    found = [line.split(":", 1) for line in lines if line.startswith("  ") and ":" in line]
    return [name.strip() for _, name in found]


class Runner:
    def __init__(self) -> None:
        self.job = close_together()
        self.running: dict[str, subprocess.Popen] = {}

    def start(self, name: str, command: list, says: str = "", **environment: str) -> None:
        """`says` is what the program gets on standard input."""
        with (LOGS / f"{name}.txt").open("wb") as log:
            process = subprocess.Popen(
                command,
                stdin=subprocess.PIPE if says else subprocess.DEVNULL,
                stdout=log,
                stderr=subprocess.STDOUT,
                env={**os.environ, **environment},
                # Ctrl+C is for this program, which then stops the others in order.
                creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
            )
        self.running[name] = process
        if not kernel32.AssignProcessToJobObject(self.job, int(process._handle)):
            process.kill()
            raise Stop("Windows lät inte MAX Lite hålla ordning på sina program.")
        if says:
            process.stdin.write(says.encode())
            process.stdin.close()

    def serve(self, name: str, port: int, gpu: bool, *arguments: str | Path) -> None:
        # How much fits on the graphics card differs, so the engine decides that by itself.
        device = [] if gpu else ["--device", "none", "--n-gpu-layers", "0"]
        self.start(
            name,
            [ENGINE / "llama-server.exe", "--host", "127.0.0.1", "--port", str(port),
             "--parallel", "1", "--cache-ram", "0", "--no-ui", *device, *arguments],
        )  # fmt: skip

    def wait(self, name: str, url: str) -> bool:
        """False when it gave up."""
        end = time.monotonic() + START_S
        while not answers(url):
            if self.running[name].poll() is not None or time.monotonic() > end:
                return False
            time.sleep(0.5)
        return True

    def stop(self) -> None:
        app = self.running.get("max-lite")
        if app and app.poll() is None:
            app.send_signal(signal.CTRL_BREAK_EVENT)
            try:
                app.wait(8)
            except subprocess.TimeoutExpired:
                pass
        for process in self.running.values():
            if process.poll() is None:
                process.kill()
                process.wait(10)
        winbox.remove(BOX)


def addresses() -> list[str]:
    found = [f"http://127.0.0.1:{PORT}"]
    if NETWORK:
        known = socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)
        own = {info[4][0] for info in known}
        found += [f"http://{ip}:{PORT}" for ip in sorted(own) if not ip.startswith("127.")]
    return found


def ask_password(app: list[str], environment: dict[str, str]) -> str:
    """What opens the data, or nothing when it has no password. Never saved anywhere."""
    if QUIET and not (DATA / "las.json").exists():
        return ""
    env = {**os.environ, **environment}
    if NEW_PASSWORD and subprocess.run([*app, "byt-las"], env=env, check=False).returncode:
        raise Stop("Lösenordet är inte bytt.")
    asked = subprocess.run(
        [*app, "las"], env=env, stdout=subprocess.PIPE, encoding="utf-8", check=False
    )
    if asked.returncode:
        raise Stop("Stickan är inte upplåst.")
    return asked.stdout


def run(runner: Runner) -> None:
    models = json.loads((HERE / "modeller.json").read_text(encoding="utf-8"))
    for name in models.values():
        if not (MODELS / name).is_file():
            raise Stop(f"Modellen {name} saknas i {MODELS}.")
    for port in (PORT, CHAT_PORT, SEARCH_PORT):
        if taken(port):
            raise Stop(f"Port {port} används redan. Är {NAME} redan igång?")
    try:
        DATA.mkdir(exist_ok=True)
        LOGS.mkdir(exist_ok=True)
        (DATA / ".prov").write_bytes(b"")
        (DATA / ".prov").unlink()
    except OSError as err:
        raise Stop("Stickan går inte att skriva på.") from err

    cards = [] if NO_GPU else graphics()
    if cards:
        print(f"Grafikkort: {', '.join(cards)}")
    else:
        print("Inget grafikkort används. Svaren tar längre tid.")
    if (free := free_memory_mb()) < LOW_MEMORY_MB:
        print(f"Bara {free} MB ledigt minne. Stäng andra program om det går långsamt.")

    environment = {
        "MAX_LITE_DATA": str(DATA),
        "MAX_LITE_HOST": "0.0.0.0" if NETWORK else "127.0.0.1",
        "MAX_LITE_PORT": str(PORT),
        "MAX_LITE_LLM_URL": f"http://127.0.0.1:{CHAT_PORT}",
        "MAX_LITE_SEARCH_URL": f"http://127.0.0.1:{SEARCH_PORT}",
        "MAX_LITE_JOURNAL": "DELETE",
        "MAX_LITE_SANDBOX": str(BOX),
        "MAX_LITE_COOKIE": f"{ID.replace('-', '_')}_sticka",
        "MAX_LITE_BOX": f"{ID}-sticka-kod",
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONUTF8": "1",
    }
    app = [sys.executable, "-m", "max_lite"]
    key = ask_password(app, environment)
    begun = time.monotonic()
    print("Läser modellerna från stickan. Första gången tar det längst ...")
    winbox.remove(BOX)  # left behind if the computer lost its power
    runner.start("sandlada", [*app, "prova-sandlada"], **environment)
    runner.start("max-lite", [*app, "starta"], says=key, **environment)

    def search(gpu: bool) -> bool:
        runner.serve(
            "sok", SEARCH_PORT, gpu, "-m", MODELS / models["search"], "--alias", "bge-m3",
            "--embeddings", "--pooling", "cls", "--ctx-size", "2048", "--batch-size", "2048",
            "--ubatch-size", "2048",
        )  # fmt: skip
        return runner.wait("sok", f"http://127.0.0.1:{SEARCH_PORT}/health")

    def chat(gpu: bool) -> bool:
        runner.serve(
            "chatt", CHAT_PORT, gpu, "-m", MODELS / models["chat"], "--mmproj",
            MODELS / models["vision"], "--alias", "chatt", "--ctx-size", "36864", "--jinja",
            "--lazy-mode", "on", "--load-mode", "mmap", "--temp", "1.0", "--top-p", "0.95",
            "--image-max-tokens", "1120",  # with the default, letters and receipts are read worse
        )  # fmt: skip
        return runner.wait("chatt", f"http://127.0.0.1:{CHAT_PORT}/health")

    # One at a time, so the second knows how much of the graphics card is left.
    for name, start in (("sok", search), ("chatt", chat)):
        if cards and start(True):
            continue
        if cards:
            print("Grafikkortet räckte inte till. Provar med processorn ...")
            (LOGS / f"{name}.txt").replace(LOGS / f"{name}-grafikkort.txt")
        if not start(False):
            raise Stop(f"Modellen startade inte. Se {LOGS / name}.txt")
    if not runner.wait("max-lite", f"http://127.0.0.1:{PORT}/api/health"):
        raise Stop(f"Programmet startade inte. Se {LOGS / 'max-lite'}.txt")

    try:
        safe = runner.running["sandlada"].wait(120) == 0
    except subprocess.TimeoutExpired:
        safe = False
        runner.running["sandlada"].kill()
        winbox.remove(BOX)
    del runner.running["sandlada"]
    if safe:
        print("Sandlådan håller tätt, så kod går att köra.")
    else:
        print("Sandlådan klarade inte provet, så kod går inte att köra. Allt annat fungerar.")
        print(f"Se {LOGS / 'sandlada'}.txt")

    print(f"\n{NAME} är igång från stickan ({time.monotonic() - begun:.0f} s). Öppna:")
    for address in addresses():
        print(f"  {address}")
    print()
    subprocess.run(
        [*app, "kod"], env={**os.environ, **environment}, input=key, encoding="utf-8", check=False
    )
    print("\nLåt fönstret vara öppet. Tryck Ctrl+C för att stoppa.")
    if not QUIET:
        webbrowser.open(f"http://127.0.0.1:{PORT}")
    while True:
        time.sleep(1)
        for name, process in runner.running.items():
            if process.poll() is not None:
                raise Stop(f"Något stannade. Se {LOGS / name}.txt")


def main() -> int:
    os.chdir(os.environ.get("SystemRoot", "C:\\"))  # so the stick can be ejected
    kernel32.SetConsoleTitleW(NAME)
    # Closing with Ctrl+Break should be as gentle as with Ctrl+C.
    signal.signal(signal.SIGBREAK, signal.default_int_handler)
    runner, code = None, 0
    try:
        runner = Runner()
        run(runner)
    except KeyboardInterrupt:
        pass
    except Stop as err:
        print(f"\nSTOPP: {err}")
        code = 1
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    if runner:
        print("\nStänger ...")
        runner.stop()
    print("Stoppat. Mata ut stickan innan du drar ur den.")
    if not QUIET:
        signal.signal(signal.SIGINT, signal.default_int_handler)
        try:
            input("Tryck Enter för att stänga fönstret.")
        except (EOFError, KeyboardInterrupt):
            pass
    return code


if __name__ == "__main__":
    sys.exit(main())

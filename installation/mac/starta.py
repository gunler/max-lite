"""Runs MAX Lite on a Mac, from the folder it is in. Nothing is installed anywhere else.

Everything runs as long as this window is open, and everything saved is in the folder.
Started by Starta-Mac.command, with the Python that comes with it. The first time it
downloads the models, unless they are there already, as on a USB stick.
"""

import hashlib
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
import webbrowser
from pathlib import Path

from max_lite import macbox

HERE = Path(__file__).resolve().parent
FOLDER = HERE.parent
ENGINE = HERE / "motor"
MODELS = FOLDER / "modeller"
DATA = FOLDER / "data"
LOGS = FOLDER / "loggar"
#: What tells the two MAX Lite apart, from installation/variant.sh, so both can run at once.
VARIANT = json.loads((HERE / "variant.json").read_text(encoding="utf-8"))
NAME, ID = VARIANT["name"], VARIANT["id"]
PORT, CHAT_PORT, SEARCH_PORT = VARIANT["ports"]
START_S = 900
#: Code from the answers runs here. Gone when we stop.
BOX = Path(tempfile.gettempdir(), f"{ID}-sandlada").resolve()
LOW_MEMORY = 8 * 1024**3
#: Others on the network can reach it with this. macOS may then ask about the firewall.
NETWORK = "--natverk" in sys.argv
NO_GPU = "--utan-gpu" in sys.argv
NEW_PASSWORD = "--byt-losenord" in sys.argv
QUIET = "--prov" in sys.argv  # for tests: no browser and no question about a password


class Stop(Exception):
    """Why it cannot go on, in Swedish."""


def say(text: str = "") -> None:
    try:
        print(text, flush=True)
    except OSError:  # the window is closed, but there is still a lot to stop
        pass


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


def fetch(model: dict) -> None:
    """Goes on where it was the last time. A file with the right name is always whole."""
    target, part = MODELS / model["file"], MODELS / (model["file"] + ".del")
    if target.is_file() and target.stat().st_size == model["bytes"]:
        return
    MODELS.mkdir(exist_ok=True)
    have = part.stat().st_size if part.exists() else 0
    if have > model["bytes"]:
        part.unlink()
        have = 0
    if shutil.disk_usage(MODELS).free < model["bytes"] - have + 1_000_000_000:
        raise Stop(f"Disken är för full. {model['file']} är {model['bytes'] / 1e9:.1f} GB.")
    if have < model["bytes"]:
        say(f"Hämtar {model['file']} ({model['bytes'] / 1e9:.1f} GB) ...")
        done = subprocess.run(
            ["/usr/bin/curl", "-fL", "--retry", "5", "--progress-bar", "-C", "-", "-o", part,
             model["url"]],
            check=False,
        )  # fmt: skip
        if done.returncode:
            raise Stop("Hämtningen bröts. Starta igen, så fortsätter den där den var.")
    say("Kontrollerar filen ...")
    with part.open("rb") as file:
        right = hashlib.file_digest(file, "sha256").hexdigest() == model["sha"]
    if not right:
        part.unlink()
        raise Stop(f"{model['file']} har fel innehåll och är borttagen. Starta igen.")
    part.replace(target)


def graphics() -> list[str]:
    """What the engine can use. Empty when the processor has to do it all."""
    try:
        listed = subprocess.run(
            [ENGINE / "llama-server", "--list-devices"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=90,
            check=False,
        )  # fmt: skip
    except subprocess.TimeoutExpired:
        return []
    lines = (listed.stdout + listed.stderr).split("Available devices:")[-1].splitlines()
    found = [line.split(":", 1) for line in lines if line.startswith("  ") and ":" in line]
    # BLAS is a way to use the processor.
    return [name.strip() for kind, name in found if "BLAS" not in kind]


class Runner:
    def __init__(self) -> None:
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
                start_new_session=True,
            )
        self.running[name] = process
        if says:
            process.stdin.write(says.encode())
            process.stdin.close()

    def serve(self, name: str, port: int, gpu: bool, *arguments: str | Path) -> None:
        device = [] if gpu else ["--device", "none", "--n-gpu-layers", "0"]
        self.start(
            name,
            [ENGINE / "llama-server", "--host", "127.0.0.1", "--port", str(port),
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
            app.terminate()
            try:
                app.wait(8)
            except subprocess.TimeoutExpired:
                pass
        for process in self.running.values():
            if process.poll() is None:
                process.kill()
                process.wait(10)
        macbox.remove(BOX)


def addresses() -> list[str]:
    found = [f"http://127.0.0.1:{PORT}"]
    if NETWORK:
        # The name that a Mac has on the network at home, and its address there.
        named = subprocess.run(
            ["/usr/sbin/scutil", "--get", "LocalHostName"],
            capture_output=True, text=True, check=False,
        ).stdout.strip()  # fmt: skip
        if named:
            found.append(f"http://{named}.local:{PORT}")
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            try:
                sock.connect(("192.0.2.1", 9))  # sends nothing, only chooses the way out
                found.append(f"http://{sock.getsockname()[0]}:{PORT}")
            except OSError:
                pass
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
        raise Stop("Samtalen är inte upplåsta.")
    return asked.stdout


def run(runner: Runner) -> None:
    for port in (PORT, CHAT_PORT, SEARCH_PORT):
        if taken(port):
            raise Stop(f"Port {port} används redan. Är {NAME} redan igång?")
    try:
        DATA.mkdir(mode=0o700, exist_ok=True)
        LOGS.mkdir(mode=0o700, exist_ok=True)
        (DATA / ".prov").write_bytes(b"")
        (DATA / ".prov").unlink()
    except OSError as err:
        raise Stop(f"Mappen {FOLDER} går inte att skriva i.") from err
    models = json.loads((HERE / "modeller.json").read_text(encoding="utf-8"))
    for model in models.values():
        fetch(model)
    files = {use: MODELS / model["file"] for use, model in models.items()}

    cards = [] if NO_GPU else graphics()
    if cards:
        say(f"Grafikkort: {', '.join(cards)}")
    else:
        say("Inget grafikkort används. Svaren tar längre tid.")
    if os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE") <= LOW_MEMORY:
        say("Datorn har 8 GB minne. Stäng andra program om det går långsamt.")

    environment = {
        "MAX_LITE_DATA": str(DATA),
        "MAX_LITE_HOST": "0.0.0.0" if NETWORK else "127.0.0.1",
        "MAX_LITE_PORT": str(PORT),
        "MAX_LITE_LLM_URL": f"http://127.0.0.1:{CHAT_PORT}",
        "MAX_LITE_SEARCH_URL": f"http://127.0.0.1:{SEARCH_PORT}",
        "MAX_LITE_JOURNAL": "DELETE",
        "MAX_LITE_SANDBOX": str(BOX),
        "MAX_LITE_COOKIE": f"{ID.replace('-', '_')}_mac",
    }
    app = [sys.executable, "-m", "max_lite"]
    key = ask_password(app, environment)
    begun = time.monotonic()
    say("Läser modellerna. Första gången tar det längst ...")
    macbox.remove(BOX)  # left behind if the computer lost its power
    runner.start("sandlada", [*app, "prova-sandlada"], **environment)
    runner.start("max-lite", [*app, "starta"], says=key, **environment)

    def search(gpu: bool) -> bool:
        runner.serve(
            "sok", SEARCH_PORT, gpu, "-m", files["search"], "--alias", "bge-m3",
            "--embeddings", "--pooling", "cls", "--ctx-size", "2048", "--batch-size", "2048",
            "--ubatch-size", "2048",
        )  # fmt: skip
        return runner.wait("sok", f"http://127.0.0.1:{SEARCH_PORT}/health")

    def chat(gpu: bool) -> bool:
        runner.serve(
            "chatt", CHAT_PORT, gpu, "-m", files["chat"], "--mmproj", files["vision"],
            "--alias", "chatt", "--ctx-size", "36864", "--jinja",
            "--lazy-mode", "on", "--load-mode", "mmap", "--temp", "1.0", "--top-p", "0.95",
            "--image-max-tokens", "1120",  # with the default, letters and receipts are read worse
        )  # fmt: skip
        return runner.wait("chatt", f"http://127.0.0.1:{CHAT_PORT}/health")

    for name, start in (("sok", search), ("chatt", chat)):
        if cards and start(True):
            continue
        if cards:
            say("Grafikkortet räckte inte till. Provar med processorn ...")
            if runner.running[name].poll() is None:
                runner.running[name].kill()
                runner.running[name].wait(10)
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
        macbox.remove(BOX)
    del runner.running["sandlada"]
    if safe:
        say("Sandlådan håller tätt, så kod går att köra.")
    else:
        say("Sandlådan klarade inte provet, så kod går inte att köra. Allt annat fungerar.")
        say(f"Se {LOGS / 'sandlada'}.txt")

    say(f"\n{NAME} är igång ({time.monotonic() - begun:.0f} s). Öppna:")
    for address in addresses():
        say(f"  {address}")
    say()
    subprocess.run(
        [*app, "kod"], env={**os.environ, **environment}, input=key, encoding="utf-8", check=False
    )
    say("\nLåt fönstret vara öppet. Tryck Ctrl+C för att stoppa.")
    if not QUIET:
        webbrowser.open(f"http://127.0.0.1:{PORT}")
    while True:
        time.sleep(1)
        for name, process in runner.running.items():
            if process.poll() is not None:
                raise Stop(f"Något stannade. Se {LOGS / name}.txt")


def main() -> int:
    os.chdir("/")  # so a stick can be ejected
    # Closing the window should be as gentle as Ctrl+C.
    signal.signal(signal.SIGHUP, signal.default_int_handler)
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    runner, code = Runner(), 0
    try:
        run(runner)
    except KeyboardInterrupt:
        pass
    except Stop as err:
        say(f"\nSTOPP: {err}")
        code = 1
    finally:
        for name in (signal.SIGINT, signal.SIGHUP, signal.SIGTERM):
            signal.signal(name, signal.SIG_IGN)
        if runner.running:
            say("\nStänger ...")
        runner.stop()
    say("Stoppat.")
    return code


if __name__ == "__main__":
    sys.exit(main())

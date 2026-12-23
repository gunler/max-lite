"""Runs inside the sandbox: one program from standard input, the result to standard output.

systemd starts it fresh for every run and throws everything away afterwards. The walls
are in installation/sandlada.sh. The limits here only give kinder messages than those.
Uses nothing but the standard library, since the rest of MAX Lite is not in here.
"""

import json
import os
import signal
import subprocess
import sys
import tempfile
import threading
import time

MAX_OUTPUT = 50_000
MEMORY = 256 * 1024 * 1024


def limit() -> None:
    import resource

    resource.setrlimit(resource.RLIMIT_AS, (MEMORY, MEMORY))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))


def kill(child: subprocess.Popen) -> None:
    try:
        if os.name == "posix":
            os.killpg(child.pid, signal.SIGKILL)
        else:
            child.kill()
    except OSError:
        pass


def run(code: str, seconds: float) -> dict:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        path = os.path.join(folder, "program.py")
        with open(path, "w", encoding="utf-8", newline="\n") as file:
            file.write(code)
        posix = {"preexec_fn": limit, "start_new_session": True} if os.name == "posix" else {}
        begun = time.monotonic()
        child = subprocess.Popen(
            [sys.executable, "-I", "-X", "utf8", "-u", path],
            cwd=folder,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            **posix,
        )
        output = bytearray()
        flooded = threading.Event()

        def read() -> None:
            while part := child.stdout.read1(65536):
                output.extend(part[: MAX_OUTPUT - len(output)])
                if len(output) >= MAX_OUTPUT:
                    flooded.set()
                    kill(child)
                    return

        reader = threading.Thread(target=read, daemon=True)
        reader.start()
        late = False
        try:
            child.wait(seconds)
        except subprocess.TimeoutExpired:
            late = True
        took = time.monotonic() - begun
        kill(child)  # also what it started and left behind
        child.wait()
        reader.join(1)
        text = output.decode("utf-8", errors="replace").replace("\r\n", "\n")
        text = text.replace(folder + os.sep, "").replace("\x00", "")
    if flooded.is_set():
        state = "flood"
    elif late:
        state = "timeout"
    elif os.name == "posix" and child.returncode == -signal.SIGKILL:
        state = "memory"
    else:
        state = "ok" if child.returncode == 0 else "error"
    return {"state": state, "output": text, "seconds": round(took, 2)}


if __name__ == "__main__":
    job = json.loads(sys.stdin.buffer.read())
    answer = json.dumps(run(job["code"], job["seconds"]))
    sys.stdout.buffer.write(answer.encode())
    sys.stdout.buffer.flush()

"""Builds dist-mac/MAX-Lite-mac.tar.gz, MAX Lite for a Mac with Apple silicon.

    cd backend; uv run python ../scripts/paketera-mac.py

Runs on Windows, Mac and Linux. The package has no links, so it also works from an exFAT stick.
"""

import hashlib
import io
import json
import re
import shutil
import subprocess
import sys
import tarfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "hamtat" / "mac"
OUT = ROOT / "dist-mac"
MAC = OUT / "mac"

# Exactly what was tested. Downloaded once.
ENGINE = (
    "llama-b13643-bin-macos-arm64.tar.gz",
    "https://github.com/ggml-org/llama.cpp/releases/download/b13643/",
    "b27b271d323e297cf9d7092d9797d74c63f0aff1283e541711b67231e08a8def",
)
PYTHON = (
    "cpython-3.12.16+20261215-aarch64-apple-darwin-install_only_stripped.tar.gz",
    "https://github.com/astral-sh/python-build-standalone/releases/download/20261215/",
    "608715a9847420a9928bdf8d2fb8138b85fdd688880a5f957c25513160597255",
)
#: The server and what it is linked with, by the names it asks for.
ENGINE_FILES = (
    "llama-server", "libllama-server-impl.dylib", "libllama-common.1.dylib", "libmtmd.1.dylib",
    "libllama.1.dylib", "libggml.1.dylib", "libggml-base.1.dylib", "libggml-cpu.1.dylib",
    "libggml-blas.1.dylib", "libggml-metal.1.dylib", "libggml-rpc.1.dylib", "LICENSE",
)  # fmt: skip
#: Of Python only what a program needs: no windows, no pip and nothing to build with.
PYTHON_FILES = re.compile(
    r"python/(bin/python3\.12$|lib/python3\.12/(?!site-packages/|idlelib/|turtledemo/|tkinter/"
    r"|lib2to3/|ensurepip/|config-|turtle\.py|lib-dynload/(_tkinter|_xxtestfuzz)\.|.*__pycache__))"
)
PROGRAMS = {"Starta-Mac.command", "llama-server", "python3.12"}


def download(name: str, base: str, sha: str) -> Path:
    path = CACHE / name
    if not path.exists():
        CACHE.mkdir(parents=True, exist_ok=True)
        part = path.with_name(name + ".del")
        with (
            urllib.request.urlopen(base + name.replace("+", "%2B")) as answer,
            part.open("wb") as f,
        ):
            shutil.copyfileobj(answer, f)
        part.replace(path)
    if hashlib.sha256(path.read_bytes()).hexdigest() != sha:
        sys.exit(f"{path} har fel kontrollsumma.")
    return path


def values() -> dict[str, str]:
    """The same names and models as on the Jetson."""
    found: dict[str, str] = {}
    for name in ("variant.sh", "gemensamt.sh"):
        for line in (ROOT / "installation" / name).read_text("utf-8").splitlines():
            if match := re.fullmatch(r'([A-Z_]+)="?([^"\s]+(?: [^"]+)?)"?', line):
                text = re.sub(r"\$([A-Z_]+)", lambda m: found.get(m[1], m[0]), match[2])
                found[match[1]] = text
    return found


def step(what: str, command: list, folder: Path) -> None:
    print(f"== {what}", flush=True)
    command[0] = shutil.which(command[0]) or command[0]
    if subprocess.run(command, cwd=folder, check=False).returncode:
        sys.exit(f"{what} misslyckades.")


def unpack() -> None:
    print("== Motorn och Python", flush=True)
    with tarfile.open(download(*ENGINE)) as tar:
        top = tar.getnames()[0].split("/")[0]
        for name in ENGINE_FILES:
            data = tar.extractfile(f"{top}/{name}").read()  # follows links
            for needed in re.findall(rb"@rpath/([\w.-]+\.dylib)", data):
                if needed.decode() not in ENGINE_FILES:
                    sys.exit(f"{name} behöver {needed.decode()}, som inte är med.")
            (MAC / "motor" / name).write_bytes(data)
    with tarfile.open(download(*PYTHON)) as tar:
        for member in tar:
            if member.isdir() or not PYTHON_FILES.match(member.name):
                continue
            target = MAC / member.name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(tar.extractfile(member).read())


def pack(folder: str, target: Path, port: int) -> None:
    """Rights are set here, since Windows has none. See Starta-Mac.command for mac.ny."""

    def add(name: str, data: bytes) -> None:
        info = tarfile.TarInfo(f"{folder}/{name}")
        info.size = len(data)
        info.mode = 0o755 if Path(name).name in PROGRAMS else 0o644
        tar.addfile(info, io.BytesIO(data))

    with tarfile.open(target, "w:gz", format=tarfile.PAX_FORMAT) as tar:
        for name in ("Starta-Mac.command", "LAS-MIG-MAC.txt"):
            text = (ROOT / "installation" / "mac" / name).read_bytes()
            add(name, text.replace(b"\r\n", b"\n"))
        add("mac.ny/klar", b"")
        for file in sorted(MAC.rglob("*")):
            if file.is_file() and "__pycache__" not in file.parts:
                add(f"mac.ny/{file.relative_to(MAC).as_posix()}", file.read_bytes())
        add("mac.ny/klar", str(port).encode())


def main() -> None:
    v = values()
    if OUT.exists():
        shutil.rmtree(OUT)
    for name in ("motor", "bibliotek"):
        (MAC / name).mkdir(parents=True)
    unpack()

    frontend, backend, library = ROOT / "frontend", ROOT / "backend", MAC / "bibliotek"
    if not (frontend / "node_modules").exists():
        quiet = ["--no-audit", "--no-fund", "--loglevel", "error"]
        step("Paket", ["npm", "ci", *quiet], frontend)
    step("Gränssnitt", ["npm", "run", "build", "--silent"], frontend)
    needs = str(OUT / "krav.txt")
    export = ["uv", "export", "-q", "--frozen", "--no-dev", "--no-emit-project", "-o", needs]
    step("Beroenden", export, backend)
    step(
        "Python-paket för Mac",
        ["uv", "pip", "install", "-q", "--python-platform", "aarch64-apple-darwin",
         "--python-version", "3.12", "--only-binary", ":all:", "--require-hashes",
         "--target", str(library), "-r", needs],
        backend,
    )  # fmt: skip
    shutil.rmtree(library / "bin", ignore_errors=True)  # commands with the paths of this computer
    ignored = shutil.ignore_patterns("__pycache__")
    shutil.copytree(backend / "src" / "max_lite", library / "max_lite", ignore=ignored)
    if not (library / "max_lite" / "web" / "index.html").exists():
        sys.exit("Gränssnittet saknas i paketet.")
    shutil.copy(ROOT / "installation" / "mac" / "starta.py", MAC)

    models = {
        use: {
            "file": v[key], "url": v[f"{key}_URL"], "sha": v[f"{key}_SHA"],
            "bytes": int(v[f"{key}_BYTES"]),
        }
        for use, key in (("chat", "MODEL"), ("vision", "VISION"), ("search", "SEARCH"))
    }  # fmt: skip
    ports = [int(v[f"WINDOWS_{x}PORT"]) for x in ("", "MODEL_", "SEARCH_")]
    about = {"name": v["NAME"], "id": v["ID"], "ports": ports}
    for name, content in (("modeller", models), ("variant", about)):
        (MAC / f"{name}.json").write_text(json.dumps(content, ensure_ascii=False), "utf-8")
    licenses = [sys.executable, str(ROOT / "scripts" / "licenser.py"), str(MAC)]
    step("Licenser", [*licenses, str(MAC / "LICENSER.txt")], ROOT)

    target = OUT / f"{v['FOLDER']}-mac.tar.gz"
    pack(v["FOLDER"], target, ports[0])
    print(f"Klart: dist-mac/{target.name} ({target.stat().st_size / 1e6:.0f} MB)")
    print(f"sha256 {hashlib.sha256(target.read_bytes()).hexdigest()}")


main()

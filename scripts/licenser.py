"""Writes LICENSER.txt for Windows or Mac, and stops the build if a text is missing.

Run by paketera-windows.ps1 and paketera-mac.py: licenser.py FOLDER OUTPUT, where the folder is
named windows or mac. Texts that the packages leave out are saved in installation/windows/licenser,
and those for the Python on a Mac in installation/mac/licenser, for exactly the versions below.
When one of them changes, its text has to be checked again.
"""

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SAVED = ROOT / "installation" / "windows" / "licenser"
MAC_SAVED = ROOT / "installation" / "mac" / "licenser"
MAC_PYTHON = "3.12.16+20261215"
CHECKED = {"llama": "b13643", "python": "3.12.10", "sqlcipher3": "0.6.2", "pillow": "13.0.0"}
LICENSE_FILE = re.compile(r"(?i)(licen[cs]e|copying|notice)")

INTRO = """MAX Lite: licenser
==================

MAX Lite har MIT-licensen, först nedan. Programmet innehåller också delar som andra har
gjort. De har egna licenser, och texterna följer här.

- FreeType: Portions of this software are copyright (c) The FreeType Project
  (https://www.freetype.org). All rights reserved.
- JPEG: This software is based in part on the work of the Independent JPEG Group.
- certifi har Mozilla Public License 2.0 och är oförändrat. Källkoden finns på
  https://github.com/certifi/python-certifi och licensen på https://mozilla.org/MPL/2.0/
{microsoft}- SQLite är fritt för alla (public domain).
- Modellerna ingår inte i programmet. De hämtas för sig och har egna licenser.
"""
MICROSOFT = """- msvcp140.dll och vcruntime140*.dll är Microsofts C++-bibliotek, copyright Microsoft
  Corporation, oförändrade och under Microsofts villkor. De får bara användas på Windows,
  och får inte ändras eller spridas i strid med dem.
"""


def fail(text: str) -> None:
    sys.exit(f"Licenser: {text}")


def saved(name: str) -> str:
    file = SAVED / f"{name}.txt"
    if not file.is_file():
        fail(f"{file} saknas.")
    return file.read_text("utf-8")


def read(file: Path, top: Path) -> str:
    """The text, with "#include ./SHARED/Apache-2.0.txt" replaced by that file."""
    text = file.read_text("utf-8", "replace")

    def include(found: re.Match) -> str:
        for folder in file.parents:
            if (folder / found[1]).is_file():
                return read(folder / found[1], top)
            if folder == top:
                break
        fail(f"{file} hänvisar till {found[1]}, som saknas.")

    return re.sub(r"(?m)^#include (\S+)\s*$", include, text)


def python_packages(library: Path) -> list[tuple[str, str]]:
    parts = []
    names = {}
    for info in sorted(library.glob("*.dist-info"), key=lambda x: x.name.lower()):
        name, version = info.name.removesuffix(".dist-info").rsplit("-", 1)
        names[name.lower()] = version
        files = [
            x for x in sorted(info.rglob("*"))
            if x.is_file()
            and (LICENSE_FILE.search(x.name) or "licenses" in x.relative_to(info).parts[:-1])
        ]
        if not files:
            fail(f"{name} {version} har ingen licenstext.")
        for file in files:
            label = file.name if len(files) > 1 else ""
            parts.append((f"{name} {version} {label}".strip(), read(file, info)))
    for name in ("sqlcipher3", "pillow"):
        if names.get(name) != CHECKED[name]:
            fail(f"{name} är nu {names.get(name)}. Kontrollera vad som är inbyggt i den.")
    return parts


def rust_parts(library: Path) -> str:
    """The compiled Rust parts, which the packages list but whose texts they leave out."""
    text = saved("rust")
    for file in library.glob("*.dist-info/sboms/*.cyclonedx.json"):
        for part in json.loads(file.read_text("utf-8"))["components"]:
            ours = "path+file" in part.get("bom-ref", "")  # the package itself
            if ours or not part.get("purl", "").startswith("pkg:cargo/"):
                continue
            if f"\n{part['name']} {part['version']} | " not in text:
                fail(f"Rust-delen {part['name']} {part['version']} saknas i rust.txt.")
    return text


def web_packages() -> list[tuple[str, str]]:
    frontend = ROOT / "frontend"
    lock = json.loads((frontend / "package-lock.json").read_text("utf-8"))["packages"]
    parts = []
    for path, about in sorted(lock.items()):
        if not path or about.get("dev") or about.get("optional"):
            continue
        name = f"{path.split('node_modules/')[-1]} {about['version']}"
        found = sorted((frontend / path).glob("*"))
        files = [x for x in found if x.is_file() and LICENSE_FILE.match(x.name)]
        if not files:
            fail(f"{name} i gränssnittet har ingen licenstext.")
        parts += [(name, x.read_text("utf-8", "replace")) for x in files]
    if not parts:
        fail("Hittar inga paket i gränssnittet.")
    return parts


def engine_and_python(folder: Path, mac: bool) -> list[tuple[str, str]]:
    if not mac:
        openmp, python = folder / "motor" / "LICENSE-LLVM-OpenMP", folder / "python" / "LICENSE.txt"
        return [
            ("Motorn: LLVM OpenMP", openmp.read_text("utf-8")),
            ("Python", python.read_text("utf-8", "replace")),
        ]
    python = folder / "python" / "lib" / "python3.12" / "LICENSE.txt"
    inside = sorted(MAC_SAVED.glob("*.txt"))
    if not inside:
        fail(f"{MAC_SAVED} är tom.")
    return [
        ("Python", python.read_text("utf-8", "replace")),
        *((f"Python: {x.stem}", x.read_text("utf-8")) for x in inside),
    ]


def main() -> None:
    folder, target = Path(sys.argv[1]), Path(sys.argv[2])
    mac = folder.name == "mac"
    library = folder / "bibliotek"
    script = "paketera-mac.py" if mac else "paketera-windows.ps1"
    build = (ROOT / "scripts" / script).read_text("utf-8-sig")
    engine = f"llama-{CHECKED['llama']}-bin"
    python = f"cpython-{MAC_PYTHON}-" if mac else f"python-{CHECKED['python']}-embed"
    if engine not in build or python not in build:
        fail("Motorn eller Python har bytt version. Kontrollera deras licenser.")
    parts = [
        ("MAX Lite", (ROOT / "LICENSE").read_text("utf-8")),
        ("Motorn: llama.cpp och det som är inbyggt i den", saved("motorn")),
        *engine_and_python(folder, mac),
        ("Python: inbyggda delar", saved("python-delar")),
        ("SQLCipher, inbyggt i sqlcipher3", saved("sqlcipher")),
        ("OpenSSL, inbyggt i Python, sqlcipher3 och cryptography", saved("openssl")),
        ("Raqm, inbyggt i Pillow", saved("raqm")),
        *python_packages(library),
        ("Rust-delar", rust_parts(library)),
        *web_packages(),
    ]
    # Many packages share a text word for word.
    texts: dict[str, list[str]] = {}
    for name, text in parts:
        text = "\n".join(line.rstrip() for line in text.replace("\r\n", "\n").strip().split("\n"))
        if len(text) < 100:
            fail(f"Texten för {name} är för kort.")
        texts.setdefault(text, []).append(name)
    line = "=" * 78
    body = [f"{line}\n{chr(10).join(names)}\n{line}\n\n{text}\n" for text, names in texts.items()]
    intro = INTRO.format(microsoft="" if mac else MICROSOFT)
    end = "\n" if mac else "\r\n"
    target.write_text(intro + "\n\n" + "\n\n".join(body), "utf-8-sig", newline=end)
    print(f"{len(parts)} delar, {len(texts)} texter")


main()

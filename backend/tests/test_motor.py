"""Puts the engine for the Jetson in place: see installation/motor.py."""

import hashlib
import importlib.util
import io
import random
import re
import tarfile
from pathlib import Path

import pytest

HERE = Path(__file__).parents[2] / "installation"
spec = importlib.util.spec_from_file_location("motor", HERE / "motor.py")
motor = importlib.util.module_from_spec(spec)
spec.loader.exec_module(motor)

some = random.Random(1)
FILES = {"llama-server": some.randbytes(50_000), "libllama.so.1": some.randbytes(60_000)}


@pytest.fixture
def engine(tmp_path):
    """The archives, with a link and a file that is not wanted, as in the real ones."""
    archives = []
    for number, (name, raw) in enumerate(FILES.items()):
        archives.append(tmp_path / f"{number}.tar.gz")
        with tarfile.open(archives[-1], "w:gz") as out:
            for called, content in (("../../annat", raw[:99]), (f"x/{name}.2.0", raw)):
                entry = tarfile.TarInfo(called)
                entry.size = len(content)
                out.addfile(entry, io.BytesIO(content))
            link = tarfile.TarInfo(f"x/{name}")
            link.type, link.linkname = tarfile.SYMTYPE, "/etc/passwd"
            out.addfile(link)
    lines = [f"fil|{n}|{hashlib.sha256(raw).hexdigest()}|{len(raw)}" for n, raw in FILES.items()]
    listing = tmp_path / "motor.txt"
    listing.write_text("\n".join(["version|b1", "arkiv|a|b|c|1", *lines]), "utf-8")
    return motor.wanted(listing), tmp_path / "motor" / "b1", archives


def there(folder: Path) -> dict[str, bytes]:
    return {x.name: x.read_bytes() for x in folder.iterdir()}


def test_only_the_wanted_files_are_put_in_place(engine, tmp_path):
    files, target, archives = engine
    assert not motor.whole(files, target)
    motor.put(files, target, archives)
    assert there(target) == FILES and motor.whole(files, target)
    assert [x.name for x in target.parent.iterdir()] == ["b1"]
    # From a folder, as on the stick, and over one that is damaged.
    copy = tmp_path / "sticka"
    copy.mkdir()
    (copy / "llama-server").write_bytes(b"trasig")
    motor.put(files, copy, [target])
    assert there(copy) == FILES


@pytest.mark.parametrize("damage", ["missing", "changed", "cut"])
def test_a_damaged_source_changes_nothing(engine, damage):
    files, target, archives = engine
    motor.put(files, target, archives)
    before = there(target)
    if damage == "missing":
        archives = archives[:1]
    else:
        raw = bytearray(archives[1].read_bytes())
        raw[len(raw) // 2] ^= 255
        archives[1].write_bytes(raw if damage == "changed" else raw[: len(raw) // 2])
    with pytest.raises((OSError, EOFError, ValueError, tarfile.TarError)):
        motor.put(files, target, archives)
    assert there(target) == before
    (target / "libllama.so.1").write_bytes(FILES["libllama.so.1"][::-1])
    assert not motor.whole(files, target)


def test_the_list_is_about_the_engine_that_is_installed():
    version = re.search(
        r"^ENGINE_VERSION=(\w+)$", (HERE / "gemensamt.sh").read_text("utf-8"), re.MULTILINE
    )[1]
    lines = (HERE / "motor.txt").read_text("utf-8").splitlines()
    assert lines[0] == f"version|{version}"
    archives = [x.split("|") for x in lines if x.startswith("arkiv|")]
    assert len(archives) == 2 and all(f"/download/{version}/" in x[2] for x in archives)
    assert "llama-server" in motor.wanted(HERE / "motor.txt")

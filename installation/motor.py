"""Puts the engine in place, or checks one that is there. Every file has its checksum in motor.txt.
  python3 motor.py LIST TARGET [ARCHIVES, or a folder with the files]

TARGET is swapped in when everything is whole: a damaged source or a power cut changes nothing."""

import hashlib
import os
import shutil
import sys
import tarfile
from contextlib import suppress
from pathlib import Path

PIECE = 1 << 20


def wanted(listing: Path) -> dict[str, tuple[str, int]]:
    """Name: checksum and size."""
    lines = [x.split("|") for x in listing.read_text("utf-8").splitlines()]
    return {x[1]: (x[2], int(x[3])) for x in lines if x[0] == "fil"}


def summed(source, target=None) -> str:
    found = hashlib.sha256()
    while part := source.read(PIECE):
        found.update(part)
        if target:
            target.write(part)
    return found.hexdigest()


def whole(files: dict[str, tuple[str, int]], folder: Path) -> bool:
    for name, (sha, size) in files.items():
        file = folder / name
        if not file.is_file() or file.stat().st_size != size:
            return False
        with file.open("rb") as raw:
            if summed(raw) != sha:
                return False
    return True


def pieces(source: Path):
    """Every file in the source. Its name there is never used as a path."""
    if source.is_dir():
        for file in source.iterdir():
            if file.is_file():
                with file.open("rb") as raw:
                    yield file.stat().st_size, raw
        return
    with tarfile.open(source, "r|gz") as archive:
        for entry in archive:
            if entry.isfile():
                yield entry.size, archive.extractfile(entry)


def put(files: dict[str, tuple[str, int]], target: Path, sources: list[Path]) -> None:
    new, old = target.with_name(target.name + ".ny"), target.with_name(target.name + ".bort")
    shutil.rmtree(new, ignore_errors=True)
    new.mkdir(parents=True)
    sizes = {size for _, size in files.values()}
    names = {sha: name for name, (sha, _) in files.items()}
    for source in sources:
        for size, raw in pieces(source):
            if size not in sizes:
                continue
            part = new / "del"
            with part.open("wb") as out:
                name = names.get(summed(raw, out))
                out.flush()
                os.fsync(out.fileno())
            if name is None:
                part.unlink()
                continue
            with suppress(OSError):  # a USB stick has no such thing
                part.chmod(0o755)
            part.replace(new / name)
    if not whole(files, new):
        shutil.rmtree(new, ignore_errors=True)
        raise ValueError("den är inte hel")
    shutil.rmtree(old, ignore_errors=True)
    if target.exists():
        target.rename(old)
    new.rename(target)
    shutil.rmtree(old, ignore_errors=True)


if __name__ == "__main__":
    listing, target, *sources = map(Path, sys.argv[1:])
    try:
        if sources:
            put(wanted(listing), target, sources)
        elif not whole(wanted(listing), target):
            sys.exit(1)
    except (OSError, EOFError, ValueError, tarfile.TarError) as err:
        sys.exit(f"Motorn gick inte att läsa: {err}")

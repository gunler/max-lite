"""Writes the engine on the USB stick as an image that "docker load" can read, so installing
needs no internet.   python3 motor.py FOLDER SHA-OF-THE-MANIFEST NAME | docker load

Everything is checked against that one checksum while it is written. What Docker needs to find
the image comes last, so if a file is damaged there is no image at all."""

import hashlib
import io
import json
import sys
import tarfile
from pathlib import Path


class Checked:
    """A file that has been read to the end has the right checksum, or there is an error."""

    def __init__(self, path: Path) -> None:
        self.file, self.sha, self.sum = path.open("rb"), path.name, hashlib.sha256()

    def read(self, size: int = -1) -> bytes:
        raw = self.file.read(size)
        self.sum.update(raw)
        return raw

    def finish(self) -> None:
        self.file.close()
        if self.sum.hexdigest() != self.sha:
            raise ValueError(f"{self.sha} är skadad")


def whole(path: Path) -> bytes:
    file = Checked(path)
    raw = file.read()
    file.finish()
    return raw


def write(folder: Path, sha: str, name: str, target) -> None:
    manifest = json.loads(whole(folder / sha))
    config = manifest["config"]["digest"].removeprefix("sha256:")
    layers = [x["digest"].removeprefix("sha256:") for x in manifest["layers"]]
    with tarfile.open(fileobj=target, mode="w|", bufsize=1 << 20) as out:

        def add(called: str, size: int, file) -> None:
            entry = tarfile.TarInfo(called)
            entry.size = size
            out.addfile(entry, file)

        for layer in layers:
            file = Checked(folder / layer)
            add(f"{layer}.tar.gz", (folder / layer).stat().st_size, file)
            file.finish()
        raw = whole(folder / config)
        add(f"{config}.json", len(raw), io.BytesIO(raw))
        about = [
            {
                "Config": f"{config}.json",
                "RepoTags": [name],
                "Layers": [f"{layer}.tar.gz" for layer in layers],
            }
        ]
        raw = json.dumps(about).encode()
        add("manifest.json", len(raw), io.BytesIO(raw))


if __name__ == "__main__":
    try:
        write(Path(sys.argv[1]), sys.argv[2], sys.argv[3], sys.stdout.buffer)
    except (OSError, ValueError, KeyError) as err:
        sys.exit(f"Motorn på stickan går inte att läsa: {err}")

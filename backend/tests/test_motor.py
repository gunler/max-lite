"""The engine on the stick, as an image for Docker: see installation/motor.py."""

import gzip
import hashlib
import importlib.util
import io
import json
import tarfile
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location(
    "motor", Path(__file__).parents[2] / "installation" / "motor.py"
)
motor = importlib.util.module_from_spec(spec)
spec.loader.exec_module(motor)


@pytest.fixture
def image(tmp_path):
    def save(raw: bytes) -> dict:
        sha = hashlib.sha256(raw).hexdigest()
        (tmp_path / sha).write_bytes(raw)
        return {"digest": f"sha256:{sha}"}

    layers = [save(gzip.compress(x * 5000)) for x in (b"ett", b"tva")]
    manifest = save(json.dumps({"config": save(b'{"os":"linux"}'), "layers": layers}).encode())
    return tmp_path, manifest["digest"][7:], [x["digest"][7:] for x in layers]


def test_the_image_is_whole(image):
    folder, sha, layers = image
    out = io.BytesIO()
    motor.write(folder, sha, "motor:1", out)
    out.seek(0)
    with tarfile.open(fileobj=out) as tar:
        (about,) = json.load(tar.extractfile("manifest.json"))
        assert about["RepoTags"] == ["motor:1"]
        assert tar.extractfile(about["Config"]).read() == b'{"os":"linux"}'
        read = [tar.extractfile(x).read() for x in about["Layers"]]
    assert [hashlib.sha256(x).hexdigest() for x in read] == layers


@pytest.mark.parametrize("which", ["manifest", "layer"])
def test_a_damaged_file_gives_no_image(image, which):
    folder, sha, layers = image
    file = folder / (sha if which == "manifest" else layers[-1])
    raw = bytearray(file.read_bytes())
    raw[-3] ^= 1
    file.write_bytes(raw)
    out = io.BytesIO()
    with pytest.raises(ValueError):
        motor.write(folder, sha, "motor:1", out)
    assert b"manifest.json" not in out.getvalue()

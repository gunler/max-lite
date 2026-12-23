"""Pictures in the chat. Kept as JPEG of a size the model can use."""

import base64
import io
import time
import uuid
from pathlib import Path

from PIL import Image, ImageOps

from max_lite import config, db, vault

FORMATS = ("JPEG", "PNG", "WEBP", "GIF", "BMP")
UNUSED_AGE_S = 24 * 3600


class BadPicture(Exception):
    """Why, in Swedish."""


def jpeg(image: Image.Image) -> bytes:
    image.thumbnail((config.MAX_PICTURE_SIDE, config.MAX_PICTURE_SIDE))
    out = io.BytesIO()
    image.save(out, "JPEG", quality=88)
    return out.getvalue()


def save(raw: bytes) -> str:
    try:
        with Image.open(io.BytesIO(raw), formats=FORMATS) as image:
            if image.width * image.height > config.MAX_PIXELS:
                raise BadPicture("Bilden har för många bildpunkter.")
            image.draft("RGB", (config.MAX_PICTURE_SIDE * 2, config.MAX_PICTURE_SIDE * 2))
            upright = ImageOps.exif_transpose(image).convert("RGBA")
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as err:
        raise BadPicture("Bilden går inte att läsa. Använd JPEG, PNG eller WEBP.") from err
    flat = Image.new("RGB", upright.size, "white")  # or see-through parts become black
    flat.paste(upright, mask=upright.getchannel("A"))
    picture_id = uuid.uuid4().hex
    path(picture_id).parent.mkdir(exist_ok=True)
    vault.write(path(picture_id), jpeg(flat))
    with db.connect() as con:
        con.execute("INSERT INTO pictures (id, created) VALUES (?, ?)", (picture_id, time.time()))
    return picture_id


def path(picture_id: str) -> Path:
    return config.DATA / "bilder" / f"{picture_id}.jpg"


def read(picture_id: str) -> bytes:
    return vault.read(path(picture_id))


def attach(picture_ids: list[str], message_id: int) -> None:
    with db.connect() as con:
        for picture_id in picture_ids:
            con.execute(
                "UPDATE pictures SET message_id = ? WHERE id = ? AND message_id IS NULL",
                (message_id, picture_id),
            )


def unused(picture_ids: list[str]) -> bool:
    """Whether all of them exist and wait to be sent."""
    with db.connect() as con:
        return all(
            con.execute(
                "SELECT 1 FROM pictures WHERE id = ? AND message_id IS NULL", (one,)
            ).fetchone()
            for one in picture_ids
        )


def exists(picture_id: str) -> bool:
    with db.connect() as con:
        row = con.execute("SELECT 1 FROM pictures WHERE id = ?", (picture_id,)).fetchone()
    return row is not None and path(picture_id).is_file()


def data_url(raw: bytes) -> str:
    return f"data:image/jpeg;base64,{base64.b64encode(raw).decode()}"


def clean() -> None:
    """Removes pictures that were never sent, and files whose conversation is gone."""
    with db.connect() as con:
        con.execute(
            "DELETE FROM pictures WHERE message_id IS NULL AND created < ?",
            (time.time() - UNUSED_AGE_S,),
        )
        kept = {row["id"] for row in con.execute("SELECT id FROM pictures")}
    for file in (config.DATA / "bilder").glob("*.jpg"):
        if file.stem not in kept:
            file.unlink(missing_ok=True)

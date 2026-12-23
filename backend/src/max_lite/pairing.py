"""Pairing devices with a one-time code.

The code is shown on the Jetson, or on a device that is already paired. The
device then gets a long random token in a cookie. Only hashes are stored, so
the database does not let anyone in.
"""

import hashlib
import secrets
import time
import uuid

from max_lite import config
from max_lite.db import Row, connect

COOKIE = config.COOKIE
COOKIE_AGE_S = 365 * 24 * 3600
CODE_AGE_S = 15 * 60
#: No 0/O, 1/I/L: the code is read from one screen and typed on another.
ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"
CODE_LENGTH = 8

MAX_FAILURES = 10
FAILURE_WINDOW_S = 10 * 60
_failures: list[float] = []


class TooManyAttempts(Exception):
    pass


def _hash(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


def new_code() -> str:
    """A fresh code. Any earlier one stops working."""
    code = "".join(secrets.choice(ALPHABET) for _ in range(CODE_LENGTH))
    with connect() as con:
        con.execute(
            "INSERT OR REPLACE INTO pairing_code VALUES (1, ?, ?)",
            (_hash(code), time.time() + CODE_AGE_S),
        )
    return f"{code[:4]}-{code[4:]}"


def pair(code: str, device_name: str) -> str | None:
    """The token for the new device, or None when the code is wrong or too old."""
    now = time.time()
    _failures[:] = [t for t in _failures if t > now - FAILURE_WINDOW_S]
    if len(_failures) >= MAX_FAILURES:
        raise TooManyAttempts
    clean = "".join(c for c in code.upper() if c.isalnum())
    token = secrets.token_urlsafe(32)
    with connect() as con:
        # Deleting is the check, so two devices cannot use the same code.
        used = con.execute(
            "DELETE FROM pairing_code WHERE code_hash = ? AND expires > ?", (_hash(clean), now)
        )
        if used.rowcount == 0:
            _failures.append(now)
            return None
        con.execute(
            "INSERT INTO devices VALUES (?, ?, ?, ?, ?)",
            (uuid.uuid4().hex, device_name.strip()[:60] or "Enhet", _hash(token), now, now),
        )
    return token


def device_for(token: str | None) -> Row | None:
    if not token:
        return None
    now = time.time()
    with connect() as con:
        device = con.execute(
            "SELECT id, name, created, seen FROM devices WHERE token_hash = ?", (_hash(token),)
        ).fetchone()
        if device and device["seen"] < now - 60:  # not a write for every request
            con.execute("UPDATE devices SET seen = ? WHERE id = ?", (now, device["id"]))
    return device


def list_devices() -> list[Row]:
    with connect() as con:
        return con.execute(
            "SELECT id, name, created, seen FROM devices ORDER BY seen DESC"
        ).fetchall()


def remove_device(device_id: str) -> bool:
    with connect() as con:
        return con.execute("DELETE FROM devices WHERE id = ?", (device_id,)).rowcount > 0

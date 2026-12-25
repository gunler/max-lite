"""A password for the data on the USB stick.

The database is encrypted by SQLCipher, and the documents and pictures by AES-GCM, all with one
random key. That key is in las.json, locked with the password, so a new password does not mean
that everything is written again. Without the password the data is lost: there is no way around.

The installation on the Jetson has no password, for it must start by itself."""

import getpass
import hashlib
import hmac
import io
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import unicodedata
from contextlib import closing
from pathlib import Path

from max_lite import backup, config

DATABASE = "max-lite.db"
LOCK = "las.json"
FOLDERS = ("dokument", "bilder")
MIN_PASSWORD = 10
TRIES = 5
# About half a second and 128 MB, so guessing is slow. Saved in the file, so it can be raised.
SCRYPT = {"n": 2**17, "r": 8, "p": 1}
SEALED = b"MAXLITE1"

_key: bytes | None = None


class Problem(Exception):
    """Said to the user as it is."""


# ---------- For the rest of the app ----------


def is_protected() -> bool:
    return (config.DATA / LOCK).is_file()


def use(key: bytes | None) -> None:
    global _key
    _key = key


def database_key() -> str | None:
    """For SQLCipher, or nothing when the data has no password."""
    if _key is None:
        if is_protected():
            raise Problem("Datan är låst med lösenord.")
        return None
    return _database_key(_key)


def write(path: Path, raw: bytes) -> None:
    path.write_bytes(raw if _key is None else _seal(_key, raw))


def read(path: Path) -> bytes:
    raw = path.read_bytes()
    return raw if _key is None else _unseal(_key, raw)


def source(path: Path) -> Path | io.BytesIO:
    """To read a large file from. It is only held in memory when it is encrypted."""
    return path if _key is None else io.BytesIO(read(path))


def _aes(key: bytes):
    # Only the stick needs it, and memory is tight on the Jetson.
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    return AESGCM(key)


def _open(key: bytes, nonce: bytes, locked: bytes) -> bytes | None:
    """Nothing when the key is wrong or a single bit is changed."""
    from cryptography.exceptions import InvalidTag

    try:
        return _aes(key).decrypt(nonce, locked, SEALED)
    except InvalidTag:
        return None


def _part(key: bytes, name: bytes) -> bytes:
    return hmac.digest(key, name, "sha256")


def _database_key(key: bytes) -> str:
    return f"x'{_part(key, b'database').hex()}'"


def _seal(key: bytes, raw: bytes) -> bytes:
    nonce = os.urandom(12)
    return SEALED + nonce + _aes(_part(key, b"files")).encrypt(nonce, raw, SEALED)


def _unseal(key: bytes, raw: bytes) -> bytes:
    if not raw.startswith(SEALED):
        raise Problem("Filen är inte krypterad som den ska.")
    at = len(SEALED)
    opened = _open(_part(key, b"files"), raw[at : at + 12], raw[at + 12 :])
    if opened is None:
        raise Problem("Filen är skadad.")
    return opened


# ---------- The password ----------


def _stretch(password: str, salt: bytes, n: int, r: int, p: int) -> bytes:
    # The same letter can be typed as one sign or two, depending on the computer.
    text = unicodedata.normalize("NFC", password).encode()
    return hashlib.scrypt(text, salt=salt, n=n, r=r, p=p, maxmem=256 * n * r, dklen=32)


def _save_lock(folder: Path, key: bytes, password: str) -> None:
    salt, nonce = os.urandom(16), os.urandom(12)
    locked = _aes(_stretch(password, salt, **SCRYPT)).encrypt(nonce, key, SEALED)
    lock = {"scrypt": SCRYPT, "salt": salt.hex(), "nonce": nonce.hex(), "key": locked.hex()}
    part = folder / f"{LOCK}.ny"
    with part.open("w", encoding="utf-8") as out:
        json.dump(lock, out)
        out.flush()
        os.fsync(out.fileno())
    part.replace(folder / LOCK)


def unlock(password: str) -> bytes | None:
    """The key, or nothing when the password is wrong."""
    try:
        lock = json.loads((config.DATA / LOCK).read_text(encoding="utf-8"))
        salt, nonce, locked = (bytes.fromhex(lock[x]) for x in ("salt", "nonce", "key"))
        stretched = _stretch(password, salt, **lock["scrypt"])
    except (OSError, ValueError, KeyError, TypeError) as err:
        raise Problem(f"Filen {LOCK} är skadad, och utan den går inget att låsa upp.") from err
    return _open(stretched, nonce, locked)


# ---------- Encrypting what is there ----------


def protect(password: str, origin: Path | None = None) -> bytes:
    """Encrypts the data where it is, or a copy of the data in another folder.

    Everything is written and read back beside the old data before anything is removed."""
    fresh, plain = _beside()
    shutil.rmtree(fresh, ignore_errors=True)
    fresh.mkdir(parents=True)
    key = os.urandom(32)
    try:
        if origin is None:
            _copy(config.DATA, config.DATA / DATABASE, fresh, key)
        else:
            _from_other(origin, fresh, key)
        _save_lock(fresh, key, password)  # last: with it the copy is whole
    except (OSError, sqlite3.Error, _cipher().Error) as err:
        shutil.rmtree(fresh, ignore_errors=True)
        raise Problem(f"Det gick inte att kryptera. Inget har ändrats: {err}") from err
    if config.DATA.exists():
        config.DATA.rename(plain)
    fresh.rename(config.DATA)
    shutil.rmtree(plain, ignore_errors=True)
    return key


def copy_plain(origin: Path) -> None:
    fresh, _ = _beside()
    shutil.rmtree(fresh, ignore_errors=True)
    fresh.mkdir(parents=True)
    _from_other(origin, fresh, None)
    if config.DATA.exists():
        config.DATA.rmdir()  # only an empty one
    fresh.rename(config.DATA)


def copy_out(target: Path) -> None:
    """The data on the stick as an installation wants it: without a password, and without the
    devices, which are paired again. Nothing on the stick is changed. take_key() comes first."""
    if (target / DATABASE).exists() or (target / LOCK).exists():
        raise Problem(f"Det finns redan samtal i {target}.")
    if not (config.DATA / DATABASE).is_file():
        raise Problem("Det finns inget att kopiera på stickan.")
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        with tempfile.TemporaryDirectory(prefix="data-ny-", dir=target.parent) as work:
            fresh, plain = Path(work, "data"), Path(work, DATABASE)
            fresh.mkdir(mode=0o700)
            if _key is None:
                plain = config.DATA / DATABASE
            else:
                _decrypt_database(config.DATA / DATABASE, plain, _database_key(_key))
            backup.snapshot(plain, fresh / DATABASE)
            for folder in FOLDERS:
                for file in (config.DATA / folder).glob("*.*"):
                    (fresh / folder).mkdir(exist_ok=True)
                    (fresh / folder / file.name).write_bytes(read(file))
            if target.exists():
                target.rmdir()  # only an empty one
            fresh.rename(target)
    except (OSError, sqlite3.Error, _cipher().Error) as err:
        raise Problem(f"Det gick inte att kopiera från stickan: {err}") from err


def recover() -> None:
    """Finishes what was cut off in protect(), if the stick was pulled out then."""
    fresh, plain = _beside()
    has_data = (config.DATA / DATABASE).is_file() or is_protected()
    if not has_data and plain.is_dir():
        if config.DATA.exists():
            config.DATA.rmdir()  # made by the start script, and empty
        (fresh if (fresh / LOCK).is_file() else plain).rename(config.DATA)
    shutil.rmtree(fresh, ignore_errors=True)
    if is_protected():
        shutil.rmtree(plain, ignore_errors=True)


def _beside() -> tuple[Path, Path]:
    return config.DATA.with_name("data.las-ny"), config.DATA.with_name("data.olast")


def _cipher():
    import sqlcipher3  # only the stick needs it

    return sqlcipher3


def _from_other(origin: Path, target: Path, key: bytes | None) -> None:
    """A copy of data that may be in use. The devices are left out: they are paired again."""
    if not (origin / DATABASE).is_file():
        raise Problem(f"Det finns inget att kopiera i {origin}.")
    # On the disk where the data is already readable, never readable on the stick.
    with tempfile.TemporaryDirectory(prefix="sticka-", dir=origin.parent) as work:
        database = Path(work, DATABASE)
        backup.snapshot(origin / DATABASE, database)
        _copy(origin, database, target, key)


def _copy(origin: Path, database: Path, target: Path, key: bytes | None) -> None:
    if database.is_file():
        if key is None:
            shutil.copyfile(database, target / DATABASE)
        else:
            _encrypt_database(database, target / DATABASE, _database_key(key))
    for folder in FOLDERS:
        for file in (origin / folder).glob("*.*"):
            (target / folder).mkdir(exist_ok=True)
            raw = file.read_bytes()
            copy = target / folder / file.name
            copy.write_bytes(raw if key is None else _seal(key, raw))
            if key is not None and _unseal(key, copy.read_bytes()) != raw:
                raise OSError("stickan läser inte det som skrevs")


def _decrypt_database(database: Path, target: Path, key: str) -> None:
    with closing(_cipher().connect(database)) as con:
        con.execute(f'PRAGMA key = "{key}"')
        (version,) = con.execute("PRAGMA user_version").fetchone()
        con.execute("ATTACH DATABASE ? AS plain KEY ''", (str(target),))
        con.execute("SELECT sqlcipher_export('plain')").fetchall()
        con.execute(f"PRAGMA plain.user_version = {version}")
        con.commit()
        con.execute("DETACH DATABASE plain")


def _encrypt_database(database: Path, target: Path, key: str) -> None:
    with closing(_cipher().connect(database)) as con:
        (version,) = con.execute("PRAGMA user_version").fetchone()
        con.execute("ATTACH DATABASE ? AS locked KEY ?", (str(target), key))
        con.execute("SELECT sqlcipher_export('locked')").fetchall()
        con.execute(f"PRAGMA locked.user_version = {version}")
        con.commit()
        con.execute("DETACH DATABASE locked")
    with closing(_cipher().connect(target)) as con:
        con.execute(f'PRAGMA key = "{key}"')
        if con.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise OSError("databasen blev skadad på stickan")


# ---------- In the terminal ----------


def ask_key(origin: Path | None = None) -> bytes | None:
    """Asks for the password, or for a new one when there is none. Nothing: no password."""
    recover()
    if is_protected():
        return _ask_password("Lösenord: ")
    if origin:
        _say("Stickan kan skyddas med ett lösenord. Utan det kan den som hittar den läsa allt.")
    else:
        _say("Stickan har inget lösenord. Den som hittar den kan läsa allt på den.")
    _say("Glömmer du lösenordet går inget att få tillbaka. Tips: fyra ord som inte hör ihop.")
    password = _ask_new("Välj ett lösenord, eller tryck Enter för att vara utan: ")
    if password is None:
        if origin:
            copy_plain(origin)
        return None
    _say("Krypterar. Låt stickan sitta i ...")
    key = protect(password, origin)
    _say("Klart. Lösenordet behövs vid varje start.")
    return key


def change_password() -> None:
    recover()
    if not is_protected():
        raise Problem("Stickan har inget lösenord att byta.")
    key = _ask_password("Lösenordet du har nu: ")
    password = _ask_new("Nytt lösenord, eller tryck Enter för att avbryta: ")
    if password is None:
        raise Problem("Lösenordet är inte bytt.")
    _save_lock(config.DATA, key, password)
    _say("Lösenordet är bytt.")


def take_key() -> None:
    """For a program that the start script runs: the key comes on standard input."""
    if not is_protected():
        return
    if sys.stdin.isatty():
        use(_ask_password("Lösenord: "))
        return
    try:
        key = bytes.fromhex(sys.stdin.readline().strip())
    except ValueError:
        key = b""
    if len(key) != 32:
        raise Problem("Datan är låst med lösenord.")
    use(key)


def _ask_password(prompt: str) -> bytes:
    for _ in range(TRIES):
        if key := unlock(getpass.getpass(prompt)):
            return key
        _say("Fel lösenord.")
    raise Problem("Fel lösenord för många gånger.")


def _ask_new(prompt: str) -> str | None:
    while password := getpass.getpass(prompt):
        if len(password) < MIN_PASSWORD:
            _say(f"Det är för kort. Använd minst {MIN_PASSWORD} tecken.")
        elif getpass.getpass("Samma lösenord en gång till: ") != password:
            _say("De två var inte lika. Försök igen.")
        else:
            return password
    return None


def _say(text: str) -> None:
    print(text, file=sys.stderr, flush=True)  # standard output is for the key

"""Everything the user has, in one file: conversations, memories, documents, pictures and looks.

The devices are left out. A copy must not let in a phone that was disconnected after it was made,
and the file may end up somewhere else. Restoring keeps the devices the computer has now."""

import json
import os
import re
import shutil
import sqlite3
import tempfile
import zipfile
import zlib
from contextlib import closing
from datetime import datetime
from pathlib import Path

from max_lite import __version__, config

DATABASE = "max-lite.db"
ABOUT = "kopia.json"
KEPT = re.compile(r"(dokument|bilder)/[0-9A-Za-z-]+\.[a-z0-9]+")


class Problem(Exception):
    """Said to the user as it is."""


def save(folder: Path) -> tuple[Path, int]:
    """Makes a copy in the folder, also while MAX Lite runs. Returns it, and how many files
    that the database knows of but that were not on the disk."""
    source = config.DATA / DATABASE
    if not source.is_file():
        raise Problem("Det finns inget att kopiera än.")
    if (config.DATA / "las.json").exists():
        raise Problem("Datan har lösenord. Kopiera hela mappen data i stället.")
    if not folder.is_dir():
        raise Problem(f"Mappen finns inte: {folder}")
    made = datetime.now()
    target = folder / f"max-lite-kopia-{made:%Y-%m-%d-%H%M%S}.zip"
    try:
        # Next to the copy, and not in /tmp, which may be small. Only the user can read it.
        with tempfile.TemporaryDirectory(prefix=".max-lite-kopia-", dir=folder) as work:
            database, part = Path(work, DATABASE), Path(work, "kopia.zip")
            snapshot(source, database)
            missing = 0
            with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED, strict_timestamps=False) as out:
                about = {"version": __version__, "created": made.isoformat(timespec="seconds")}
                out.writestr(ABOUT, json.dumps(about))
                out.write(database, DATABASE)
                for name in _files(database):
                    try:
                        out.write(config.DATA / name, name)
                    except FileNotFoundError:  # removed since the snapshot
                        missing += 1
            with zipfile.ZipFile(part) as copy:
                if copy.testzip():
                    raise Problem("Kopian blev skadad när den skrevs. Prova en annan disk.")
            part.chmod(0o600)
            with part.open("rb+") as file:
                os.fsync(file.fileno())
            part.replace(target)
    except (OSError, sqlite3.Error) as err:
        raise Problem(f"Det gick inte att göra kopian: {err}") from err
    return target, missing


def check(file: Path) -> str:
    """Reads the whole copy without changing anything. Returns what is in it."""
    fresh = _unpack(file)
    try:
        with closing(sqlite3.connect(fresh / DATABASE)) as con:
            count = [
                con.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
                for table in ("conversations", "memories", "documents")
            ]
    finally:
        shutil.rmtree(fresh, ignore_errors=True)
    with zipfile.ZipFile(file) as copy:
        created = json.loads(copy.read(ABOUT))["created"].replace("T", " ")
    return (
        f"Kopian från {created} har {count[0]} samtal, {count[1]} minnen och {count[2]} dokument."
    )


def restore(file: Path) -> Path | None:
    """Puts the copy in place of what is here. MAX Lite must be stopped.
    Returns where the old data is now: nothing is deleted."""
    fresh = _unpack(file)
    try:
        _keep_devices(config.DATA / DATABASE, fresh / DATABASE)
        old = None
        if config.DATA.exists():
            old = config.DATA.with_name(f"data-fore-{datetime.now():%Y-%m-%d-%H%M%S}")
            config.DATA.rename(old)
        try:
            fresh.rename(config.DATA)
        except OSError:
            if old:
                old.rename(config.DATA)
            raise
    except (OSError, sqlite3.Error) as err:
        raise Problem(f"Det gick inte att återställa. Inget har ändrats: {err}") from err
    finally:
        shutil.rmtree(fresh, ignore_errors=True)
    return old


def snapshot(source: Path, target: Path) -> None:
    with (
        closing(sqlite3.connect(source, timeout=10)) as old,
        closing(sqlite3.connect(target)) as new,
    ):
        old.backup(new)
        new.execute("PRAGMA journal_mode = DELETE")
        new.execute("DELETE FROM devices")
        new.execute("DELETE FROM pairing_code")
        new.commit()
        new.execute("VACUUM")  # what was deleted is not in the copy either


def _files(database: Path) -> list[str]:
    with closing(sqlite3.connect(database)) as con:
        documents = con.execute("SELECT id || kind FROM documents").fetchall()
        pictures = con.execute("SELECT id || '.jpg' FROM pictures").fetchall()
    return [f"dokument/{name}" for (name,) in documents] + [
        f"bilder/{name}" for (name,) in pictures
    ]


def _unpack(file: Path) -> Path:
    """The copy in a new folder beside the data, when all of it is whole."""
    if not file.is_file():
        raise Problem(f"Filen finns inte: {file}")
    config.DATA.parent.mkdir(parents=True, exist_ok=True)
    fresh = Path(tempfile.mkdtemp(prefix="data-ny-", dir=config.DATA.parent))
    try:
        with zipfile.ZipFile(file) as copy:
            names = copy.namelist()
            if ABOUT not in names or DATABASE not in names:
                raise Problem("Filen är ingen kopia från MAX Lite.")
            if any(n not in (ABOUT, DATABASE) and not KEPT.fullmatch(n) for n in names):
                raise Problem("Filen innehåller annat än en kopia från MAX Lite.")
            if _number(json.loads(copy.read(ABOUT))["version"]) > _number(__version__):
                raise Problem("Kopian är från en nyare version. Uppdatera MAX Lite först.")
            if sum(i.file_size for i in copy.infolist()) > shutil.disk_usage(fresh).free:
                raise Problem("Kopian får inte plats på disken.")
            for name in names:
                if name == ABOUT:
                    continue
                (fresh / name).parent.mkdir(exist_ok=True)
                # Fails on a wrong checksum.
                with copy.open(name) as packed, (fresh / name).open("wb") as out:
                    shutil.copyfileobj(packed, out)
        with closing(sqlite3.connect(fresh / DATABASE)) as con:
            if con.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise Problem("Kopian är skadad.")
    except BaseException as err:
        shutil.rmtree(fresh, ignore_errors=True)
        if isinstance(err, OSError):
            raise Problem(f"Det gick inte att läsa kopian: {err}") from err
        if isinstance(err, zipfile.BadZipFile | zlib.error | sqlite3.Error | EOFError):
            raise Problem("Kopian är skadad, eller ingen kopia från MAX Lite.") from err
        if isinstance(err, ValueError | KeyError | TypeError):
            raise Problem("Filen är ingen kopia från MAX Lite.") from err
        raise
    return fresh


def _keep_devices(now: Path, fresh: Path) -> None:
    rows = []
    if now.is_file():
        try:
            with closing(sqlite3.connect(now, timeout=10)) as con:
                rows = con.execute(
                    "SELECT id, name, token_hash, created, seen FROM devices"
                ).fetchall()
        except sqlite3.Error:
            pass  # a broken database is a reason to restore: the devices are paired again
    with closing(sqlite3.connect(fresh)) as con, con:
        con.execute("DELETE FROM devices")
        con.executemany(
            "INSERT INTO devices (id, name, token_hash, created, seen) VALUES (?, ?, ?, ?, ?)", rows
        )


def _number(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in version.split("."))

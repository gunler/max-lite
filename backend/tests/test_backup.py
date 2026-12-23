import json
import sqlite3
import sys
import zipfile

import pytest

from max_lite import __main__, backup, config, db, pairing


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    tmp_path = tmp_path / "hem"
    monkeypatch.setattr(config, "DATA", tmp_path / "data")
    db.init()
    return tmp_path


def fill(title: str = "Båten") -> None:
    talk = db.create_conversation(title)
    message = db.add_message(talk["id"], "user", "Hej åäö")
    for folder in ("dokument", "bilder"):
        (config.DATA / folder).mkdir(exist_ok=True)
    (config.DATA / "dokument" / "d1.md").write_text("Lån", encoding="utf-8")
    (config.DATA / "bilder" / "p1.jpg").write_bytes(b"bild")
    with db.connect() as con:
        con.execute(
            "INSERT INTO documents (id, name, kind, digest, state, created)"
            " VALUES ('d1', 'Lån.md', '.md', 'x', 'ready', 1)"
        )
        con.execute("INSERT INTO pictures VALUES ('p1', ?, 1)", (message["id"],))


def titles() -> list[str]:
    return [c["title"] for c in db.list_conversations()]


def device(name: str) -> None:
    assert pairing.pair(pairing.new_code(), name)


def device_names() -> list[str]:
    with db.connect() as con:
        return [row["name"] for row in con.execute("SELECT name FROM devices ORDER BY name")]


def change(file, target, **new) -> None:
    """The same copy with some files replaced or added."""
    with zipfile.ZipFile(file) as old, zipfile.ZipFile(target, "w") as out:
        for name in old.namelist():
            if name not in new:
                out.writestr(name, old.read(name))
        for name, content in new.items():
            out.writestr(name, content)


def test_all_comes_back_and_the_old_is_kept(home):
    fill()
    file, missing = backup.save(home)
    assert not missing
    assert "1 samtal, 0 minnen och 1 dokument" in backup.check(file)
    db.delete_conversation(db.list_conversations()[0]["id"])
    (config.DATA / "dokument" / "d1.md").unlink()
    db.create_conversation("Efteråt")
    old = backup.restore(file)
    db.init()
    assert titles() == ["Båten"]
    assert (config.DATA / "dokument" / "d1.md").read_text(encoding="utf-8") == "Lån"
    assert (config.DATA / "bilder" / "p1.jpg").read_bytes() == b"bild"
    with sqlite3.connect(old / "max-lite.db") as con:
        assert con.execute("SELECT title FROM conversations").fetchall() == [("Efteråt",)]
    con.close()
    # No work folders left behind.
    assert sorted(p.name for p in home.iterdir()) == sorted(["data", old.name, file.name])


def test_a_disconnected_device_stays_out(home):
    device("Gamla mobilen")
    file, _ = backup.save(home)
    with zipfile.ZipFile(file) as copy:
        assert b"Gamla mobilen" not in copy.read("max-lite.db")
    with db.connect() as con:
        con.execute("DELETE FROM devices")
    device("Nya mobilen")
    backup.restore(file)
    assert device_names() == ["Nya mobilen"]


def test_deleted_text_is_not_in_the_copy(home):
    db.delete_conversation(db.create_conversation("Hemligheten")["id"])
    file, _ = backup.save(home)
    with zipfile.ZipFile(file) as copy:
        assert b"Hemligheten" not in copy.read("max-lite.db")


def test_a_copy_is_made_while_the_database_is_in_use(home):
    fill()
    with db.connect() as con:
        con.execute("UPDATE conversations SET title = 'Inte klart'")
        file, _ = backup.save(home)
    backup.restore(file)
    assert titles() == ["Båten"]


def test_restores_on_an_empty_or_broken_computer(home):
    fill()
    file, _ = backup.save(home)
    (config.DATA / "max-lite.db").write_bytes(b"trasig" * 1000)
    backup.restore(file)
    assert titles() == ["Båten"]
    config.DATA.rename(home / "borta")
    assert backup.restore(file) is None
    assert titles() == ["Båten"]


def test_a_missing_file_is_told(home):
    fill()
    (config.DATA / "bilder" / "p1.jpg").unlink()
    assert backup.save(home)[1] == 1


@pytest.mark.parametrize(
    ("new", "words"),
    [
        ({"../ut.txt": "x"}, "annat än"),
        ({"dokument/../../ut.txt": "x"}, "annat än"),
        ({"max-lite.db": "inte en databas" * 99}, "skadad"),
        ({"kopia.json": json.dumps({"version": "99.0.0", "created": "x"})}, "nyare version"),
        ({"kopia.json": "[]"}, "ingen kopia"),
    ],
)
def test_bad_copies_change_nothing(home, new, words):
    fill()
    file, _ = backup.save(home)
    change(file, home / "dalig.zip", **new)
    before = sorted(home.rglob("*"))
    with pytest.raises(backup.Problem, match=words):
        backup.restore(home / "dalig.zip")
    assert sorted(home.rglob("*")) == before
    assert titles() == ["Båten"]


def test_damaged_and_missing_files_are_refused(home):
    fill()
    file, _ = backup.save(home)
    raw = bytearray(file.read_bytes())
    raw[len(raw) // 2] ^= 0xFF
    (home / "skadad.zip").write_bytes(raw)
    (home / "halv.zip").write_bytes(raw[: len(raw) // 2])
    for name in ("skadad.zip", "halv.zip", "finns-inte.zip"):
        with pytest.raises(backup.Problem):
            backup.restore(home / name)
    assert titles() == ["Båten"]


def test_the_commands(home, monkeypatch, capsys):
    fill()

    def run(*args: str) -> str:
        monkeypatch.setattr(sys, "argv", ["max-lite", *args])
        __main__.main()
        return capsys.readouterr().out

    assert "Kopian är klar" in run("kopia", str(home))
    file = str(next(home.glob("*.zip")))
    assert "1 samtal" in run("prova-kopia", file)
    assert "Återställt" in run("aterstall", file)
    with pytest.raises(SystemExit, match="finns inte"):
        run("aterstall", str(home / "nej.zip"))
    with pytest.raises(SystemExit):
        run("kopia")

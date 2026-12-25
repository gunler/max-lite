import io
import sqlite3
import sys

import pytest

from max_lite import __main__, config, db, library, pictures, vault

PASSWORD = "häst batteri gaffel"
SECRETS = [w.encode() for w in ("Hemligheten", "Kaffebryggaren", "Bankkoden")]


@pytest.fixture
def home(tmp_path, monkeypatch):
    """A stick with a conversation, a memory-like word, a document and a picture."""
    monkeypatch.setattr(config, "DATA", tmp_path / "sticka" / "data")
    monkeypatch.setattr(config, "JOURNAL", "DELETE")
    db.init()
    fill()
    return tmp_path / "sticka"


def fill() -> None:
    db.add_message(db.create_conversation("Hemligheten")["id"], "user", "Bankkoden")
    (config.DATA / "dokument").mkdir()
    (config.DATA / "bilder").mkdir()
    (config.DATA / "dokument" / "d1.md").write_bytes(b"Kaffebryggaren")
    with db.connect() as con:
        con.execute(
            "INSERT INTO documents (id, name, kind, digest, state, created)"
            " VALUES ('d1', 'a.md', '.md', 'x', 'ready', 1)"
        )
        con.execute("INSERT INTO passages VALUES (1, 'd1', 0, NULL, '', 'Kaffebryggaren', x'00')")
        con.execute("INSERT INTO passage_words (rowid, words) VALUES (1, 'Kaffebryggaren')")
        con.execute("INSERT INTO devices VALUES ('e', 'Mobil', 'h', 1, 1)")


def readable(folder) -> list[bytes]:
    everything = b"".join(p.read_bytes() for p in folder.rglob("*") if p.is_file())
    return [w for w in SECRETS if w in everything or w.lower() in everything]


def titles() -> list[str]:
    return [c["title"] for c in db.list_conversations()]


def test_nothing_can_be_read_without_the_password(home):
    assert readable(home) == SECRETS
    vault.protect(PASSWORD)
    assert readable(home) == []
    assert [p.name for p in home.iterdir()] == ["data"]
    with pytest.raises(vault.Problem):
        db.list_conversations()
    with pytest.raises(sqlite3.DatabaseError):
        sqlite3.connect(config.DATA / "max-lite.db").execute("SELECT * FROM messages")
    assert vault.unlock("fel lösenord här") is None
    vault.use(vault.unlock(PASSWORD))
    db.init()
    assert titles() == ["Hemligheten"]
    assert vault.read(config.DATA / "dokument" / "d1.md") == b"Kaffebryggaren"
    with db.connect() as con:
        found = con.execute("SELECT rowid FROM passage_words WHERE words MATCH 'kaffe*'").fetchall()
        assert len(found) == 1 and con.execute("SELECT name FROM devices").fetchone()


def test_the_whole_app_works_with_a_password(home, client, says, follow):
    vault.use(vault.protect(PASSWORD))
    db.init()
    from PIL import Image

    out = io.BytesIO()
    Image.new("RGB", (40, 40), "red").save(out, "PNG")
    picture = client.post("/api/pictures", content=out.getvalue()).json()["id"]
    shown = client.get(f"/api/pictures/{picture}")
    assert Image.open(io.BytesIO(shown.content)).format == "JPEG"
    assert pictures.path(picture).read_bytes().startswith(vault.SEALED)
    asked = says("Bankkoden är 1234")
    res = client.post(
        "/api/documents", content=b"Bankkoden till garaget", headers={"X-File-Name": "b.md"}
    )
    assert res.status_code == 200
    for _ in range(200):
        states = [d["state"] for d in client.get("/api/documents").json()]
        if set(states) == {"ready"}:
            break
    turn = client.post("/api/ask", json={"text": "Bankkoden garaget?", "pictures": [picture]})
    follow(turn.json()["turn"])
    assert asked[0][0][-1]["content"][0]["image_url"]["url"].startswith("data:image/jpeg")
    assert readable(home) == []
    empty = client.post("/api/documents", content=b"", headers={"X-File-Name": "c.md"})
    assert empty.status_code == 422


@pytest.fixture
def client(home, stranger):
    from max_lite import pairing

    assert stranger.post("/api/pair", json={"code": pairing.new_code(), "name": "T"}).is_success
    return stranger


@pytest.mark.parametrize("moment", ["writing", "moved", "swapped"])
def test_the_stick_is_pulled_out_while_encrypting(home, moment):
    fresh, plain = vault._beside()
    vault.protect(PASSWORD)
    # What is on the stick at each moment, put back by hand.
    if moment == "swapped":  # both are there
        plain.mkdir()
        (plain / "max-lite.db").write_bytes(b"Bankkoden")
    elif moment == "moved":
        config.DATA.rename(fresh)
        plain.mkdir()
        config.DATA.mkdir()  # by the start script
    else:
        config.DATA.rename(fresh)
        (fresh / vault.LOCK).unlink()
        db.init()
        db.create_conversation("Kvar")
    vault.recover()
    assert [p.name for p in home.iterdir()] == ["data"]
    if moment == "writing":
        assert titles() == ["Kvar"]
    else:
        vault.use(vault.unlock(PASSWORD))
        assert titles() == ["Hemligheten"]
        assert readable(home) == []


def test_a_failure_changes_nothing(home, monkeypatch):
    monkeypatch.setattr(vault, "_unseal", lambda *_: b"annat")
    with pytest.raises(vault.Problem, match="Inget har ändrats"):
        vault.protect(PASSWORD)
    assert titles() == ["Hemligheten"]
    assert [p.name for p in home.iterdir()] == ["data"]


@pytest.mark.parametrize("password", [PASSWORD, ""])
def test_a_copy_from_the_installation(home, tmp_path, monkeypatch, password):
    origin = config.DATA
    stick = tmp_path / "ny" / "data"
    monkeypatch.setattr(config, "DATA", stick)
    monkeypatch.setattr(vault.getpass, "getpass", lambda _: password)
    key = vault.ask_key(origin)
    assert (key is None) == (not password)
    assert readable(stick) == ([] if password else SECRETS)
    vault.use(key)
    db.init()
    assert titles() == ["Hemligheten"]
    with db.connect() as con:
        assert not con.execute("SELECT 1 FROM devices").fetchone()
    assert [p.name for p in origin.parent.iterdir()] == ["data"]


def test_a_damaged_file_is_told(home):
    vault.use(vault.protect(PASSWORD))
    file = config.DATA / "dokument" / "d1.md"
    raw = bytearray(file.read_bytes())
    raw[-1] ^= 1
    file.write_bytes(raw)
    with pytest.raises(vault.Problem, match="skadad"):
        vault.read(file)


def test_the_commands(home, monkeypatch, capsys):
    answers: list[str] = []
    monkeypatch.setattr(vault.getpass, "getpass", lambda _: answers.pop(0))

    def run(*args: str, says: str = "") -> str:
        vault.use(None)
        monkeypatch.setattr(sys, "argv", ["max-lite", *args])
        monkeypatch.setattr(sys, "stdin", io.StringIO(says))
        __main__.main()
        return capsys.readouterr().out

    answers += [""]
    assert run("las") == "" and not vault.is_protected()
    answers += ["kort", PASSWORD, "inte samma sak", PASSWORD, PASSWORD]
    key = run("las")
    assert len(bytes.fromhex(key)) == 32 and not answers
    # The same letters typed on another computer.
    answers += ["fel lösenord", "ha\u0308st batteri gaffel"]
    assert run("las") == key
    assert "Engångskod" in run("kod", says=key)
    with pytest.raises(SystemExit, match="låst"):
        run("kod")
    answers += [PASSWORD, "nytt lösenord 2", "nytt lösenord 2"]
    run("byt-las")
    answers += ["nytt lösenord 2"]
    assert run("las") == key
    answers += [PASSWORD] * vault.TRIES
    with pytest.raises(SystemExit, match="för många"):
        run("las")
    with pytest.raises(SystemExit, match="lösenord"):
        run("kopia", str(home))


def test_what_is_removed_is_not_left_in_the_file(home):
    assert library.remove("d1")
    db.delete_conversation(db.list_conversations()[0]["id"])
    assert readable(home) == []


def test_what_was_removed_before_is_cleaned_out_once(home):
    old = sqlite3.connect(config.DATA / "max-lite.db")
    old.execute("PRAGMA secure_delete = OFF")
    old.execute("DELETE FROM conversations")
    old.execute("DELETE FROM messages")
    old.execute("PRAGMA user_version = 0")
    old.commit()
    old.close()
    assert b"Bankkoden" in readable(home)
    db.init()
    assert readable(home) == [b"Kaffebryggaren"]


@pytest.mark.parametrize("password", [PASSWORD, None])
def test_from_the_stick_to_an_installation(home, tmp_path, monkeypatch, password):
    key = vault.protect(password) if password else None
    before = {p: p.read_bytes() for p in home.rglob("*") if p.is_file()}
    target = tmp_path / "dator" / "data"
    target.mkdir(parents=True)  # as the installer leaves it
    monkeypatch.setattr(sys, "argv", ["max-lite", "till-dator", str(target)])
    monkeypatch.setattr(sys, "stdin", io.StringIO((key or b"").hex()))
    __main__.main()
    assert {p: p.read_bytes() for p in home.rglob("*") if p.is_file()} == before
    assert len(readable(target)) == len(SECRETS)
    assert [p.name for p in target.parent.iterdir()] == ["data"]

    vault.use(None)
    monkeypatch.setattr(config, "DATA", target)
    db.init()
    with db.connect() as con:
        assert len(con.execute("SELECT id FROM conversations").fetchall()) == 1
        assert con.execute("SELECT id FROM devices").fetchall() == []
        found = "SELECT rowid FROM passage_words WHERE passage_words MATCH 'Kaffebryggaren'"
        assert len(con.execute(found).fetchall()) == 1
    # Never on top of what is there.
    monkeypatch.setattr(config, "DATA", home / "data")
    vault.use(key)
    with pytest.raises(vault.Problem):
        vault.copy_out(target)


def test_nothing_goes_to_the_computer_with_the_wrong_key(home, tmp_path):
    vault.protect(PASSWORD)
    vault.use(b"x" * 32)
    with pytest.raises(vault.Problem):
        vault.copy_out(tmp_path / "dator" / "data")
    assert list((tmp_path / "dator").iterdir()) == []

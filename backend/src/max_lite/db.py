"""SQLite storage: conversations, memories, the profile and paired devices."""

import json
import sqlite3
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from max_lite import config, vault

SCHEMA = """
CREATE TABLE IF NOT EXISTS conversations (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    created REAL NOT NULL,
    updated REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
    content TEXT NOT NULL,
    -- ok, stopped (by the user), cut (hit the length limit) or error
    state TEXT NOT NULL DEFAULT 'ok',
    created REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS messages_by_conversation ON messages(conversation_id, id);
CREATE TABLE IF NOT EXISTS memories (
    id TEXT PRIMARY KEY,
    text TEXT NOT NULL,
    created REAL NOT NULL,
    -- the question it came from, if the model saved it
    message_id INTEGER REFERENCES messages(id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS memories_by_message ON memories(message_id);
CREATE TABLE IF NOT EXISTS documents (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    kind TEXT NOT NULL,
    digest TEXT NOT NULL UNIQUE,
    -- waiting, reading, ready or error
    state TEXT NOT NULL,
    problem TEXT NOT NULL DEFAULT '',
    -- scanned pages, which are slow
    done INTEGER NOT NULL DEFAULT 0,
    total INTEGER NOT NULL DEFAULT 0,
    created REAL NOT NULL,
    -- which model the vectors are from: they cannot be compared across models
    search_model TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS passages (
    id INTEGER PRIMARY KEY,
    document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    place INTEGER NOT NULL,
    page INTEGER,
    heading TEXT NOT NULL,
    text TEXT NOT NULL,
    vector BLOB NOT NULL
);
CREATE INDEX IF NOT EXISTS passages_by_document ON passages(document_id, place);
CREATE VIRTUAL TABLE IF NOT EXISTS passage_words
    USING fts5(words, tokenize = "unicode61 remove_diacritics 0");
CREATE TABLE IF NOT EXISTS pictures (
    id TEXT PRIMARY KEY,
    message_id INTEGER REFERENCES messages(id) ON DELETE CASCADE,
    created REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS pictures_by_message ON pictures(message_id);
-- What an answer was built on. A copy, so it stays when the document is removed.
CREATE TABLE IF NOT EXISTS sources (
    message_id INTEGER PRIMARY KEY REFERENCES messages(id) ON DELETE CASCADE,
    passages TEXT NOT NULL
);
-- Code from an answer that the user has run. One for each piece of code, the last.
CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY,
    message_id INTEGER NOT NULL REFERENCES messages(id) ON DELETE CASCADE,
    code TEXT NOT NULL,
    -- ok, error, timeout, flood, memory or broken
    state TEXT NOT NULL,
    output TEXT NOT NULL,
    seconds REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS runs_by_message ON runs(message_id);
-- Long work in the background. See jobs.py.
CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY,
    -- summary, question or research
    kind TEXT NOT NULL,
    title TEXT NOT NULL,
    -- waiting, running, done or error
    state TEXT NOT NULL,
    problem TEXT NOT NULL DEFAULT '',
    done INTEGER NOT NULL DEFAULT 0,
    total INTEGER NOT NULL DEFAULT 0,
    -- what is read so far, as JSON, so a restart does not begin again
    notes TEXT NOT NULL DEFAULT '[]',
    conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    message_id INTEGER NOT NULL REFERENCES messages(id) ON DELETE CASCADE,
    document_id TEXT,
    created REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS profile (
    only_row INTEGER PRIMARY KEY CHECK (only_row = 1),
    name TEXT NOT NULL,
    accent TEXT NOT NULL,
    accessory TEXT NOT NULL,
    tone TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS devices (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    token_hash TEXT NOT NULL UNIQUE,
    created REAL NOT NULL,
    seen REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS pairing_code (
    only_row INTEGER PRIMARY KEY CHECK (only_row = 1),
    code_hash TEXT NOT NULL,
    expires REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS mail_account (
    only_row INTEGER PRIMARY KEY CHECK (only_row = 1),
    address TEXT NOT NULL,
    validity INTEGER NOT NULL DEFAULT 0,  -- the uids are only good as long as this is the same
    checked REAL,
    problem TEXT NOT NULL DEFAULT '',
    name TEXT NOT NULL DEFAULT '',  -- what the user signs with
    server TEXT NOT NULL DEFAULT ''  -- JSON, or empty for Gmail
);
CREATE TABLE IF NOT EXISTS mails (
    uid INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    address TEXT NOT NULL,
    subject TEXT NOT NULL,
    sent REAL NOT NULL,
    seen INTEGER NOT NULL DEFAULT 0,
    bulk INTEGER NOT NULL,
    attachments TEXT NOT NULL,  -- JSON: the names
    text TEXT NOT NULL,
    sorted INTEGER NOT NULL DEFAULT 0,
    summary TEXT NOT NULL DEFAULT '',
    tag TEXT NOT NULL DEFAULT '',
    need TEXT NOT NULL DEFAULT '',  -- svara, göra, läsa
    message_id TEXT NOT NULL,
    refs TEXT NOT NULL,
    answer_to TEXT NOT NULL,  -- where an answer goes, not always the sender
    draft TEXT NOT NULL DEFAULT '',
    answer TEXT NOT NULL DEFAULT '',  -- the last one sent
    answered REAL,
    remind REAL,
    done INTEGER NOT NULL DEFAULT 0
);
"""

Row = dict[str, Any]


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    """One connection per use: committed when all went well, always closed."""
    con = _open(config.DATA / "max-lite.db")
    try:
        con.execute("PRAGMA secure_delete = ON")  # writes zeros over what is deleted
        con.row_factory = lambda cur, row: {
            col[0]: value for col, value in zip(cur.description, row, strict=True)
        }
        con.execute("PRAGMA foreign_keys = ON")
        # SQLite's own LIKE only ignores case for a-z, not for å, ä and ö.
        con.create_function("fold", 1, lambda s: (s or "").casefold(), deterministic=True)
        with con:
            yield con
    finally:
        con.close()


def _open(path: Path) -> sqlite3.Connection:
    key = vault.database_key()
    if key is None:
        return sqlite3.connect(path, timeout=10)
    import sqlcipher3  # only the stick needs it

    con = sqlcipher3.connect(path, timeout=10)
    con.execute(f'PRAGMA key = "{key}"')
    return con


def init() -> None:
    config.DATA.mkdir(parents=True, exist_ok=True, mode=0o700)
    with connect() as con:
        con.execute(f"PRAGMA journal_mode = {config.JOURNAL}")
        columns = {row["name"] for row in con.execute("PRAGMA table_info(mails)")}
        if columns and "message_id" not in columns:  # before 0.10.0: they are fetched again
            con.execute("DROP TABLE mails")
        con.executescript(SCHEMA)
        columns = {row["name"] for row in con.execute("PRAGMA table_info(mail_account)")}
        if "name" not in columns:
            con.execute("ALTER TABLE mail_account ADD COLUMN name TEXT NOT NULL DEFAULT ''")
        if "server" not in columns:  # before 1.2.0 there was only Gmail
            con.execute("ALTER TABLE mail_account ADD COLUMN server TEXT NOT NULL DEFAULT ''")
        columns = {row["name"] for row in con.execute("PRAGMA table_info(documents)")}
        if "search_model" not in columns:  # before 0.3.2
            con.execute("ALTER TABLE documents ADD COLUMN search_model TEXT NOT NULL DEFAULT ''")
        if con.execute("PRAGMA user_version").fetchone()["user_version"] < 1:
            _clean_out(con)


def _clean_out(con: sqlite3.Connection) -> None:
    """Once: removes what was deleted before 0.8.0 but is still in the file."""
    # The words of a document are otherwise only marked as deleted.
    con.execute("INSERT INTO passage_words (passage_words, rank) VALUES ('secure-delete', 1)")
    con.execute("INSERT INTO passage_words (passage_words) VALUES ('optimize')")
    con.commit()
    con.execute("VACUUM")
    con.execute("PRAGMA user_version = 1")


def create_conversation(title: str) -> Row:
    now = time.time()
    row = {"id": uuid.uuid4().hex, "title": title, "created": now, "updated": now}
    with connect() as con:
        con.execute("INSERT INTO conversations VALUES (:id, :title, :created, :updated)", row)
    return row


def list_conversations(search: str = "") -> list[Row]:
    query = "SELECT * FROM conversations c"
    args: tuple[str, ...] = ()
    if needle := search.strip().casefold():
        query += (
            " WHERE instr(fold(c.title), ?) OR EXISTS (SELECT 1 FROM messages m"
            " WHERE m.conversation_id = c.id AND instr(fold(m.content), ?))"
        )
        args = (needle, needle)
    with connect() as con:
        return con.execute(query + " ORDER BY c.updated DESC LIMIT 200", args).fetchall()


def get_conversation(conversation_id: str) -> Row | None:
    with connect() as con:
        return con.execute(
            "SELECT * FROM conversations WHERE id = ?", (conversation_id,)
        ).fetchone()


def delete_conversation(conversation_id: str) -> bool:
    with connect() as con:
        gone = con.execute("DELETE FROM conversations WHERE id = ?", (conversation_id,))
        return gone.rowcount > 0


def add_message(
    conversation_id: str, role: str, content: str, state: str = "ok", sources: list[Row] = ()
) -> Row:
    now = time.time()
    with connect() as con:
        cur = con.execute(
            "INSERT INTO messages (conversation_id, role, content, state, created)"
            " VALUES (?, ?, ?, ?, ?)",
            (conversation_id, role, content, state, now),
        )
        con.execute("UPDATE conversations SET updated = ? WHERE id = ?", (now, conversation_id))
        if sources:
            con.execute(
                "INSERT INTO sources VALUES (?, ?)",
                (cur.lastrowid, json.dumps(sources, ensure_ascii=False)),
            )
        return {
            "id": cur.lastrowid,
            "role": role,
            "content": content,
            "state": state,
            "created": now,
            "remembered": [],
            "pictures": [],
            "sources": list(sources),
            "runs": [],
        }


def get_message(message_id: int) -> Row | None:
    with connect() as con:
        return con.execute("SELECT * FROM messages WHERE id = ?", (message_id,)).fetchone()


def list_messages(conversation_id: str) -> list[Row]:
    with connect() as con:
        messages = con.execute(
            "SELECT id, role, content, state, created FROM messages"
            " WHERE conversation_id = ? ORDER BY id",
            (conversation_id,),
        ).fetchall()
        memories = con.execute(
            "SELECT memories.id, text, message_id FROM memories"
            " JOIN messages ON messages.id = message_id"
            " WHERE conversation_id = ? ORDER BY memories.created",
            (conversation_id,),
        ).fetchall()
        pictures = con.execute(
            "SELECT pictures.id, message_id FROM pictures"
            " JOIN messages ON messages.id = message_id"
            " WHERE conversation_id = ? ORDER BY pictures.created",
            (conversation_id,),
        ).fetchall()
        sources = {
            row["message_id"]: json.loads(row["passages"])
            for row in con.execute(
                "SELECT message_id, passages FROM sources"
                " JOIN messages ON messages.id = message_id WHERE conversation_id = ?",
                (conversation_id,),
            )
        }
        runs = con.execute(
            "SELECT runs.id, message_id, code, runs.state, output, seconds FROM runs"
            " JOIN messages ON messages.id = message_id WHERE conversation_id = ? ORDER BY runs.id",
            (conversation_id,),
        ).fetchall()
    for message in messages:
        message["runs"] = [
            {key: value for key, value in run.items() if key != "message_id"}
            for run in runs
            if run["message_id"] == message["id"]
        ]
        message["pictures"] = [p["id"] for p in pictures if p["message_id"] == message["id"]]
        message["sources"] = sources.get(message["id"], [])
        message["remembered"] = [
            {"id": m["id"], "text": m["text"]} for m in memories if m["message_id"] == message["id"]
        ]
    return messages

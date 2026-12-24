import asyncio
import json
from collections.abc import Callable, Iterator

import pytest
from fastapi.testclient import TestClient

from max_lite import app as app_module
from max_lite import config, db, library, llm, mail, pairing, vault
from max_lite.jobs import Jobs
from max_lite.turns import Turns


@pytest.fixture(autouse=True)
def fresh(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(config, "DATA", tmp_path)
    vault.use(None)
    monkeypatch.setitem(vault.SCRYPT, "n", 2**10)  # quick
    turns = Turns()
    monkeypatch.setattr(app_module, "turns", turns)
    monkeypatch.setattr(app_module, "shelf", library.Library(turns.model))
    monkeypatch.setattr(app_module, "work", Jobs(turns.model))
    monkeypatch.setattr(app_module, "mailbox", mail.Mailbox(turns.model))
    pairing._failures.clear()
    db.init()


@pytest.fixture
def stranger() -> Iterator[TestClient]:
    with TestClient(app_module.app) as client:
        yield client


@pytest.fixture
def client(stranger: TestClient) -> TestClient:
    res = stranger.post("/api/pair", json={"code": pairing.new_code(), "name": "Test"})
    assert res.status_code == 200
    return stranger


@pytest.fixture
def says(monkeypatch) -> Callable[..., list]:
    """Makes the model say these pieces. Returns what it was asked."""

    def setup(*pieces: str | Exception, delay: float = 0) -> list:
        asked: list = []

        async def stream(messages, think):
            asked.append((messages, think))
            for piece in pieces:
                await asyncio.sleep(delay)
                if isinstance(piece, Exception):
                    raise piece
                yield piece if isinstance(piece, llm.Piece) else llm.Piece("text", piece)

        monkeypatch.setattr(llm, "stream", stream)
        return asked

    return setup


@pytest.fixture(autouse=True)
def finds(monkeypatch) -> Callable[..., list[str]]:
    """What the model finds worth saving. Nothing, unless a test says so."""
    questions: list[str] = []

    def setup(found: str | Exception, save: bool = True) -> list[str]:
        async def fill(question, schema):
            questions.append(question)
            if isinstance(found, Exception):
                raise found
            return {"spara": save, "minne": found}

        monkeypatch.setattr(llm, "fill", fill)
        return questions

    setup("", False)
    return setup


@pytest.fixture
def follow(client: TestClient) -> Callable[..., list[dict]]:
    def read(turn: str, start: int = 0) -> list[dict]:
        res = client.get(f"/api/turns/{turn}/events", params={"start": start})
        assert res.status_code == 200
        return [json.loads(x[6:]) for x in res.text.splitlines() if x.startswith("data: ")]

    return read

"""Long work: behind the chat, through restarts, and with its result in a conversation."""

import asyncio
import time

import pytest

from max_lite import app as app_module
from max_lite import config, db, jobs, llm
from max_lite.jobs import Jobs
from max_lite.model import Model


@pytest.fixture(autouse=True)
def ready(monkeypatch):
    async def health():
        return "ready"

    async def embed(texts):
        raise llm.ModelError("ingen sökmodell")

    monkeypatch.setattr(llm, "health", health)
    monkeypatch.setattr(llm, "embed", embed)
    monkeypatch.setattr(jobs, "RETRY_S", 0.01)


@pytest.fixture
def writes(monkeypatch) -> dict:
    """What the model is asked to write. `hold` makes it wait."""
    state = {"asked": [], "hold": 0.0, "fail": None}

    async def write(question):
        state["asked"].append(question)
        await asyncio.sleep(state["hold"])
        if state["fail"]:
            raise state["fail"]
        return f"Anteckning {len(state['asked'])}"

    monkeypatch.setattr(llm, "write", write)
    return state


def document(texts: list[str], document_id: str = "d1") -> str:
    with db.connect() as con:
        con.execute(
            "INSERT INTO documents (id, name, kind, digest, state, created)"
            " VALUES (?, 'Rapport.pdf', '.pdf', ?, 'ready', 1)",
            (document_id, document_id),
        )
        for place, text in enumerate(texts):
            con.execute(
                "INSERT INTO passages (document_id, place, heading, text, vector)"
                " VALUES (?, ?, 'Rubrik', ?, x'')",
                (document_id, place, text),
            )
    return document_id


def until(client, state: str, count: int = 1) -> list[dict]:
    end = time.monotonic() + 5
    while time.monotonic() < end:
        rows = client.get("/api/jobs").json()
        if sum(row["state"] == state for row in rows) >= count:
            return rows
        time.sleep(0.02)
    raise AssertionError(client.get("/api/jobs").json())


def messages(client, job: dict) -> list[dict]:
    return client.get(f"/api/conversations/{job['conversation_id']}").json()["messages"]


def test_a_long_document_is_read_in_parts(client, writes):
    document([f"stycke {i} " + "x" * 5_000 for i in range(6)])
    job = client.post("/api/documents/d1/summary").json()
    assert job["title"] == "Sammanfattning av Rapport.pdf"
    done = until(client, "done")[0]
    assert (done["done"], done["total"]) == (3, 4)
    asked = writes["asked"]
    assert len(asked) == 4 and "del 1 av 3" in asked[0] and "stycke 5" in asked[2]
    assert all(f"Anteckning {i}" in asked[3] for i in (1, 2, 3))
    question, answer = messages(client, job)
    assert question["content"] == "Sammanfatta hela Rapport.pdf"
    assert answer["content"].startswith("Anteckning 4") and "i 3 delar" in answer["content"]
    # Taken off the list, the answer stays.
    assert client.delete(f"/api/jobs/{job['id']}").status_code == 200
    assert client.get("/api/jobs").json() == []
    assert len(messages(client, job)) == 2


def test_a_short_document_is_read_at_once(client, writes):
    document(["kort"])
    client.post("/api/documents/d1/summary")
    until(client, "done")
    assert len(writes["asked"]) == 1


def test_very_many_notes_are_merged(client, writes, monkeypatch):
    monkeypatch.setattr(config, "JOB_PART_CHARS", 40)
    document(["y" * 39 for _ in range(5)])
    client.post("/api/documents/d1/summary")
    until(client, "done")
    assert len(writes["asked"]) > 6


def test_the_same_summary_is_not_queued_twice(client, writes):
    writes["hold"] = 1
    document(["kort"])
    first = client.post("/api/documents/d1/summary").json()
    assert client.post("/api/documents/d1/summary").json()["id"] == first["id"]


def test_a_question_in_the_background(client, says):
    asked = says("Svaret", llm.Piece("cut"))
    res = client.post("/api/ask", json={"text": "Svår fråga?", "background": True}).json()
    assert res["turn"] is None
    until(client, "done")
    assert asked[0][1] is True, "it thinks"
    answer = messages(client, res["job"])[-1]
    assert (answer["content"], answer["state"]) == ("Svaret", "cut")


def test_the_chat_goes_first(client, writes, says, follow):
    says("Hej!")
    writes["hold"] = 1.5
    document(["kort"])
    client.post("/api/documents/d1/summary")
    until(client, "running")
    time.sleep(0.1)
    begun = time.monotonic()
    turn = client.post("/api/ask", json={"text": "Hej"}).json()["turn"]
    events = follow(turn)
    assert events[-1]["state"] == "ok" and time.monotonic() - begun < 1
    assert {"type": "state", "value": "queued"} not in events
    until(client, "done")
    assert len(writes["asked"]) == 2, "the step was done again"


def test_a_conversation_waits_for_its_job(client, writes, says):
    writes["hold"] = 2
    document(["kort"])
    job = client.post("/api/documents/d1/summary").json()
    body = {"text": "Hej", "conversation_id": job["conversation_id"]}
    assert client.post("/api/ask", json=body).status_code == 409
    # Stopped: the question without an answer goes too, and so does the conversation.
    until(client, "running")
    assert client.delete(f"/api/jobs/{job['id']}").status_code == 200
    assert client.get(f"/api/conversations/{job['conversation_id']}").status_code == 404
    assert client.get("/api/jobs").json() == []


def test_removing_the_conversation_stops_the_job(client, writes):
    writes["hold"] = 2
    document(["kort"], "d1")
    document(["annat"], "d2")
    first = client.post("/api/documents/d1/summary").json()
    client.post("/api/documents/d2/summary")
    until(client, "running")
    writes["hold"] = 0
    client.delete(f"/api/conversations/{first['conversation_id']}")
    assert len(until(client, "done")) == 1


def test_a_failed_job_can_be_tried_again(client, writes):
    writes["fail"] = llm.ModelError("Modellen orkade inte.")
    document(["kort"])
    job = client.post("/api/documents/d1/summary").json()
    assert until(client, "error")[0]["problem"] == "Modellen orkade inte."
    writes["fail"] = None
    client.post(f"/api/jobs/{job['id']}/retry")
    assert until(client, "done")[0]["problem"] == ""
    assert client.post("/api/jobs/finnsinte/retry").status_code == 404


def test_goes_on_after_a_restart(writes):
    document([f"stycke {i} " + "x" * 9_000 for i in range(3)])
    row = db.create_conversation("Sammanfattning")
    said = db.add_message(row["id"], "user", "Sammanfatta")
    with db.connect() as con:
        con.execute(
            "INSERT INTO jobs (id, kind, title, state, notes, conversation_id, message_id,"
            " document_id, created) VALUES ('j', 'summary', 't', 'running',"
            " '[\"första\"]', ?, ?, 'd1', 1)",
            (row["id"], said["id"]),
        )

    async def go():
        work = Jobs(Model())
        work.start()
        for _ in range(200):
            await asyncio.sleep(0.01)
            if jobs.get("j")["state"] == "done":
                break
        await work.stop()

    asyncio.run(go())
    assert len(writes["asked"]) == 3 and "del 2 av 3" in writes["asked"][0]
    assert "första" in writes["asked"][2]


def test_the_queue_has_an_end(client, writes, monkeypatch):
    monkeypatch.setattr(jobs, "MAX_WAITING", 1)
    writes["hold"] = 2
    document(["kort"])
    client.post("/api/documents/d1/summary")
    res = client.post("/api/ask", json={"text": "Fråga", "background": True})
    assert res.status_code == 409 and len(client.get("/api/conversations").json()) == 1


def test_stopping_background_work_is_not_a_chat():
    async def go():
        model = Model()
        task = asyncio.create_task(model.behind(lambda: asyncio.sleep(10)))
        await asyncio.sleep(0.01)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        async with model:
            assert model.taken
        assert not model.taken
        assert await model.behind(lambda: asyncio.sleep(0, "klar")) == "klar"

    asyncio.run(asyncio.wait_for(go(), 2))


def test_the_app_has_one_model():
    assert app_module.work._model is app_module.shelf._model is app_module.turns.model

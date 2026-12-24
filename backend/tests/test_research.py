"""A report from many searches: made in parts, kept through restarts, with its sources."""

import pytest
from test_jobs import messages, until

from max_lite import llm, research, web

PLAN = ["Vad kostar bron?", "Vem bygger bron?"]


@pytest.fixture(autouse=True)
def world(monkeypatch) -> dict:
    state = {"searched": [], "more": ["När är bron klar?"], "down": False}

    async def health():
        return "ready"

    async def fill(question, schema):
        return {"sokord": question.split("Sista frågan: ")[1]}

    async def write(question):
        if "Skriv om användarens" in question:
            return "Berätta om bron i Sundsvall"
        if "börja raden med -" in question:
            asked = PLAN if "första sökning" in question else state["more"]
            return "Här är de:\n" + "\n".join(f"- {q}" for q in asked)
        if "anteckningar från en genomgång" in question:
            return "# Bron blir dyr."
        if "Vem bygger" in question.split("Frågan: ")[1]:
            return "INGET SVAR."
        return "Bron kostar 45 miljoner."

    async def search(query, question):
        if state["down"]:
            raise web.Unreachable("Jag når inte webben just nu.")
        state["searched"].append(query)
        url = f"https://www.bro{len(state['searched'])}.example/a_(b)"
        text = "Bron kostar 45 miljoner."
        return [{"name": "Om ](x) bron", "url": url, "page": None, "heading": "", "text": text}]

    monkeypatch.setattr(llm, "health", health)
    monkeypatch.setattr(llm, "fill", fill)
    monkeypatch.setattr(llm, "write", write)
    monkeypatch.setattr(web, "search", search)
    monkeypatch.setattr(research, "PAUSE_S", 0)
    monkeypatch.setattr(research, "WAIT_S", 0)
    return state


def ask(client, text="Berätta om bron", **more):
    return client.post("/api/ask", json={"text": text, "web": True, "background": True, **more})


def test_a_report_with_sources(client, world):
    job = ask(client).json()["job"]
    assert job["kind"] == "research"
    done = until(client, "done")[0]
    assert (done["done"], done["total"]) == (4, 5)
    assert world["searched"] == ["Berätta om bron", *PLAN, "När är bron klar?"]
    answer = messages(client, job)[1]
    text = answer["content"]
    assert text.startswith("Bron blir dyr.\n\n## Vad kostar bron?\nBron kostar 45 miljoner.")
    assert "Källor: [bro2.example](https://www.bro2.example/a_%28b%29)" in text
    assert "## Hittade inget svar på\n- Vem bygger bron?" in text
    assert "Bygger på 2 webbsidor" in text
    assert [s["url"][12:16] for s in answer["sources"]] == ["bro2", "bro4"]


def test_the_same_question_is_not_asked_twice(client, world):
    world["more"] = ["Vad kostar bron egentligen?"]
    ask(client)
    until(client, "done")
    assert len(world["searched"]) == 3


def test_goes_on_where_it_was(client, world, monkeypatch):
    real = web.search

    async def breaks(query, question):
        if len(world["searched"]) == 2:
            world["down"] = True
        return await real(query, question)

    monkeypatch.setattr(web, "search", breaks)
    job = ask(client).json()["job"]
    assert until(client, "error")[0]["problem"] == "Jag når inte webben just nu."
    monkeypatch.setattr(web, "search", real)
    world["down"] = False
    client.post(f"/api/jobs/{job['id']}/retry")
    until(client, "done")
    assert world["searched"] == ["Berätta om bron", *PLAN, "När är bron klar?"]


def test_nothing_found(client, world, monkeypatch):
    async def search(query, question):
        return []

    monkeypatch.setattr(web, "search", search)
    ask(client)
    assert "hittade inget" in until(client, "error")[0]["problem"]


def test_a_follow_up_stands_by_itself(client, world, says, follow):
    says("Den är lång.")
    first = client.post("/api/ask", json={"text": "Hur lång är bron?"}).json()
    follow(first["turn"])
    ask(client, "Berätta mer om den", conversation_id=first["conversation"]["id"])
    until(client, "done")
    assert world["searched"][0] == "Berätta om bron i Sundsvall"


def test_neither_picture_nor_document(client):
    assert ask(client, document_id="d1").status_code in (404, 422)


@pytest.mark.parametrize(
    ("said", "nothing"),
    [
        ("Texten nämner inte nackdelarna med Pi 5. Den beskriver VOSK.", True),
        ("Nej, texten anger inte specifika kostnader. Den säger att", True),
        ("Det finns ingen uppgift om priset i texten.", True),
        ("Den genomsnittliga elproduktionen anges inte i de tillhandahållna texterna.", True),
        ("Pi 5 saknar neural accelerator. Texten nämner inte priset.", False),
        ("Enligt texten kostar det 5 000 kr.", False),
        ("Nej, bygglov behövs inte.", False),
    ],
)
def test_an_answer_that_says_nothing(said, nothing):
    assert bool(research.SAYS_NOTHING.match(said)) is nothing

"""The profile and the memory, through the web and through the model."""

from datetime import date

import pytest

from max_lite import config, memory, profile, prompt
from max_lite.llm import ModelError

LOOK = {"name": "Bosse", "accent": "#2f6f9f", "accessory": "fedora", "tone": "lekfull"}


def ask(client, text="Hej", **more):
    res = client.post("/api/ask", json={"text": text, **more})
    assert res.status_code == 200, res.text
    return res.json()


def texts(client) -> list[str]:
    return [m["text"] for m in client.get("/api/memories").json()]


def test_first_start_and_later_changes(client, says, follow):
    assert client.get("/api/profile").json()["chosen"] is False
    assert client.put("/api/profile", json={**LOOK, "name": "  Bosse \n "}).status_code == 200
    assert client.get("/api/profile").json() == {**LOOK, "chosen": True}
    client.put("/api/profile", json={**LOOK, "tone": "saklig"})
    asked = says("Hej")
    follow(ask(client)["turn"])
    system = asked[0][0][0]["content"]
    assert "Du heter Bosse" in system and "saklig" in system and "lekfull" not in system


@pytest.mark.parametrize(
    "wrong",
    [{"name": " "}, {"name": "x" * 25}, {"accent": "red"}, {"accessory": "x"}, {"tone": ""}],
)
def test_bad_profiles(client, wrong):
    assert client.put("/api/profile", json={**LOOK, **wrong}).status_code == 422
    assert client.get("/api/profile").json()["chosen"] is False


def test_only_paired_devices_get_in(stranger):
    assert stranger.get("/api/profile").status_code == 401
    assert stranger.get("/api/memories").status_code == 401
    assert stranger.put("/api/profile", json=LOOK).status_code == 401


def test_the_user_controls_the_memory(client):
    first = client.post("/api/memories", json={"text": " Gillar\n kaffe "}).json()
    assert client.post("/api/memories", json={"text": "gillar KAFFE"}).json()["id"] == first["id"]
    client.post("/api/memories", json={"text": "Bor i Karlskrona"})
    url = f"/api/memories/{first['id']}"
    assert client.put(url, json={"text": "Gillar te"}).json()["text"] == "Gillar te"
    assert texts(client) == ["Gillar te", "Bor i Karlskrona"]
    assert client.delete(url).status_code == 200
    assert client.delete(url).status_code == 404
    assert client.put(url, json={"text": "x"}).status_code == 404
    assert client.delete("/api/memories").status_code == 200
    assert texts(client) == []


def test_the_memory_has_a_limit(client, monkeypatch):
    monkeypatch.setattr(config, "MEMORY_CHARS", 10)
    first = client.post("/api/memories", json={"text": "12345678"}).json()
    res = client.post("/api/memories", json={"text": "123"})
    assert res.status_code == 409 and "fullt" in res.json()["detail"]
    url = f"/api/memories/{first['id']}"
    assert client.put(url, json={"text": "1234567890"}).status_code == 200
    assert client.put(url, json={"text": "12345678901"}).status_code == 409
    assert client.post("/api/memories", json={"text": " "}).status_code == 409
    assert client.post("/api/memories", json={"text": "x" * 301}).status_code == 409


def test_it_is_remembered_in_the_next_conversation(client, says, finds, follow):
    asked = says("Fin hund!")
    finds("Hunden heter Bosse.")
    turn = ask(client, "Min hund heter Bosse")
    events = follow(turn["turn"])
    # Saved before the answer, so the model already reads it.
    assert [e["type"] for e in events][:3] == ["state", "remembered", "state"]
    assert "- Hunden heter Bosse." in asked[0][0][0]["content"]
    # The question shows what was saved, also when the page is opened again.
    url = f"/api/conversations/{turn['conversation']['id']}"
    question, answer = client.get(url).json()["messages"]
    assert [m["text"] for m in question["remembered"]] == ["Hunden heter Bosse."]
    assert answer["remembered"] == []
    follow(ask(client, "Vad heter hunden?")["turn"])
    assert "- Hunden heter Bosse." in asked[1][0][0]["content"]
    # It outlives the conversation, but not the user removing it.
    client.delete(url)
    assert texts(client) == ["Hunden heter Bosse."]


def test_nothing_is_saved_when_the_model_says_no(client, says, finds, follow):
    says("Okej")
    finds("Användaren är trött.", save=False)
    follow(ask(client, "Jag är trött idag")["turn"])
    assert texts(client) == []
    follow(ask(client, "Kom ihåg att jag är trött")["turn"])
    assert texts(client) == ["Användaren är trött."], "asked for in plain words"


@pytest.mark.parametrize("found", ["", "x" * 301, "Lösenordet är x", ModelError("Trasig.")])
def test_a_request_that_failed_is_told(client, says, finds, follow, found):
    says("Det har jag sparat!")
    finds(found)
    end = follow(ask(client, "Kom ihåg att jag har en katt")["turn"])[-1]
    assert end["state"] == "ok" and "Det sparades inte" in end["message"]["content"]
    assert texts(client) == []
    end = follow(ask(client, "Jag har en katt")["turn"])[-1]
    assert end["message"]["content"] == "Det har jag sparat!"


def test_forgetting_is_never_only_said(client, says, follow):
    asked = says("Jag har glömt det.")
    client.post("/api/memories", json={"text": "Har en katt"})
    end = follow(ask(client, "Glöm att jag har en katt")["turn"])[-1]
    assert asked == [] and "Anpassa" in end["message"]["content"]


@pytest.mark.parametrize(
    ("message", "told"),
    [
        ("Jag heter Per", "Jag heter Per"),
        ("Jag kör en Jetson. Hur ser jag minnet?", "Jag kör en Jetson."),
        ("Kan du komma ihåg att jag är 40?", "Kan du komma ihåg att jag är 40?"),
        ("Vad heter jag?", ""),
        ("Vad är 17 gånger 6?", ""),
        ("Rätta: jag heter Kalle", ""),
        ("Kom ihåg mitt lösenord: blomma", ""),
        ("Glöm att jag har en katt", ""),
        ("Jag " + "x" * 1000, ""),
    ],
)  # fmt: skip
def test_only_what_may_be_a_memory_is_looked_at(message, told):
    assert memory.told(message) == told


def test_the_open_instruction_is_left_out_when_something_was_found():
    question = [{"role": "user", "content": "Vad heter borgmästaren?"}]
    passage = {"name": "a.md", "page": None, "heading": "", "text": "Text."}

    def start(**more):
        return prompt.build(question, date.today(), profile.get(), [], **more)[0]["content"]

    assert start().startswith(prompt.OPEN)
    assert prompt.OPEN not in start(passages=[passage])
    assert prompt.OPEN not in start(last="Mailet och frågan")


@pytest.mark.parametrize(
    ("message", "found", "kept"),
    [
        ("Min dator är långsam just nu.", "Användaren har en långsam dator just nu.", False),
        ("Jag ska till affären om en stund.", "Användaren ska till affären om en stund.", False),
        ("Jag satt länge i telefonkö idag.", "Användaren satt länge i telefonkö i dag.", False),
        # The fact beside it is what counts, and what the user asks for is always saved.
        ("Idag började jag på Volvo.", "Användaren jobbar på Volvo.", True),
        ("Kom ihåg att jag fastar idag.", "Användaren fastar idag.", True),
        ("Från och med nu ska du svara kort.", "Användaren vill ha korta svar.", True),
    ],
)
def test_what_is_soon_over_is_not_saved(client, says, finds, follow, message, found, kept):
    finds(found)
    says("Okej.")
    follow(ask(client, message)["turn"])
    assert texts(client) == ([found] if kept else [])


def test_the_model_is_reminded_of_the_memories_when_the_question_is_about_the_user():
    def last(question, memories=({"text": "Hunden heter Bosse."},), **more):
        rows = [{"role": "user", "content": question}]
        return prompt.build(rows, date.today(), profile.get(), list(memories), **more)[-1][
            "content"
        ]

    assert last("Vad heter min hund?").endswith(prompt.RECALL)
    assert last("Hej!") == "Hej!"
    assert last("Vad heter min hund?", memories=()) == "Vad heter min hund?"
    assert prompt.RECALL not in last("Vad står det i mitt mail?", last="Mailet och frågan")


def test_the_model_knows_that_the_talk_leaves_the_board():
    start = prompt.system(date.today(), profile.get(), [])
    assert "stannar där" not in start and "skickas också till en server" in start


def test_a_look_from_the_ordinary_max_lite_becomes_a_disguise():
    profile.save("Bosse", "#c9a227", "sailor-cap", "lekfull")
    now = profile.get()
    assert (now["name"], now["tone"], now["chosen"]) == ("Bosse", "lekfull", True)
    assert (now["accent"], now["accessory"]) == ("#4a505c", "incognito")

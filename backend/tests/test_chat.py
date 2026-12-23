import time
from datetime import date

from max_lite import config, db, profile, prompt
from max_lite.app import title_for
from max_lite.llm import ModelError, Piece


def ask(client, text="Hej", **more):
    res = client.post("/api/ask", json={"text": text, **more})
    assert res.status_code == 200, res.text
    return res.json()


def test_answer_streams_and_is_saved(client, says, follow):
    asked = says("Hej ", "på dig")
    turn = ask(client)
    events = follow(turn["turn"])
    assert [e["value"] for e in events if e["type"] == "state"] == ["thinking", "writing"]
    assert "".join(e["value"] for e in events if e["type"] == "text") == "Hej på dig"
    assert events[-1]["type"] == "end" and events[-1]["message"]["content"] == "Hej på dig"
    saved = client.get(f"/api/conversations/{turn['conversation']['id']}").json()
    assert [m["role"] for m in saved["messages"]] == ["user", "assistant"]
    assert saved["turn"] is None
    assert asked[0][1] is False


def test_reconnecting_reads_on_where_it_was(client, says, follow):
    says("a", "b", "c")
    turn = ask(client)["turn"]
    everything = follow(turn)
    assert follow(turn, 3) == everything[3:]
    res = client.get(f"/api/turns/{turn}/events", headers={"last-event-id": "2"})
    assert res.text.startswith("id: 3\n") and res.text.count("data: ") == len(everything) - 3


def test_the_model_gets_the_conversation_and_thinking(client, says, follow):
    asked = says("Svar")
    first = ask(client, "Ett")
    follow(first["turn"])
    follow(ask(client, "Två", conversation_id=first["conversation"]["id"], think=True)["turn"])
    messages, think = asked[1]
    assert think is True
    assert [m["content"] for m in messages[1:]] == ["Ett", "Svar", "Två"]


def test_stop_keeps_what_was_said(client, says, follow):
    says(*["ord "] * 200, delay=0.02)
    turn = ask(client)
    time.sleep(0.2)
    detail = client.get(f"/api/conversations/{turn['conversation']['id']}").json()
    assert detail["turn"] == turn["turn"]
    assert client.post(f"/api/turns/{turn['turn']}/stop").status_code == 200
    end = follow(turn["turn"])[-1]
    assert end["state"] == "stopped" and end["message"]["content"].startswith("ord")


def test_one_answer_at_a_time(client, says, follow):
    says(*["ord "] * 20, delay=0.02)
    first = ask(client)
    again = {"text": "igen", "conversation_id": first["conversation"]["id"]}
    assert client.post("/api/ask", json=again).status_code == 409
    second = ask(client, "Annat samtal")
    states = [e.get("value") for e in follow(second["turn"]) if e["type"] == "state"]
    assert states == ["queued", "thinking", "writing"]


def test_stopping_a_queued_turn_ends_it(client, says, follow):
    says(*["ord "] * 50, delay=0.02)
    first, second = ask(client), ask(client, "Annat")
    client.post(f"/api/turns/{second['turn']}/stop")
    assert follow(second["turn"])[-1]["state"] == "stopped"
    client.post(f"/api/turns/{first['turn']}/stop")


def test_errors_are_told_and_partial_text_is_kept(client, says, follow):
    says("Halvt", ModelError("Kontakten bröts."))
    end = follow(ask(client)["turn"])[-1]
    assert (end["state"], end["problem"]) == ("error", "Kontakten bröts.")
    assert end["message"]["content"] == "Halvt"
    says()
    end = follow(ask(client)["turn"])[-1]
    assert end["state"] == "error" and end["message"] is None and end["problem"]
    says(RuntimeError("hemligt"))
    end = follow(ask(client)["turn"])[-1]
    assert end["state"] == "error" and "hemligt" not in end["problem"]


def test_cut_answers_are_marked(client, says, follow):
    says("Långt", Piece("cut"))
    assert follow(ask(client)["turn"])[-1]["message"]["state"] == "cut"


def test_deleting_stops_the_answer(client, says):
    says(*["ord "] * 200, delay=0.02)
    turn = ask(client)
    url = f"/api/conversations/{turn['conversation']['id']}"
    assert client.delete(url).status_code == 200
    assert client.get(url).status_code == 404
    assert client.get("/api/conversations").json() == []


def test_search_finds_swedish_text_whatever_the_case(client, says, follow):
    says("Ät ett ÄPPLE")
    follow(ask(client, "Vad ska jag göra?")["turn"])
    says("Nej")
    follow(ask(client, "100% säker")["turn"])
    find = lambda q: [c["title"] for c in client.get("/api/conversations", params={"q": q}).json()]  # noqa: E731
    assert find("äpple") == ["Vad ska jag göra?"]
    assert find("%") == ["100% säker"]
    assert len(find("")) == 2


def test_bad_questions(client):
    assert client.post("/api/ask", json={"text": "  "}).status_code == 422
    assert client.post("/api/ask", json={"text": "a", "conversation_id": "x"}).status_code == 404
    assert client.get("/api/turns/x/events").status_code == 404


def test_title():
    assert title_for("Hej   där\nmer") == "Hej där"
    assert len(title_for("a" * 200)) == 60


def test_history_is_cut_in_large_steps():
    chat = [
        {"role": ("user", "assistant")[i % 2], "content": f"{i:04d}" + "x" * 996} for i in range(80)
    ]
    starts = {prompt.recent(chat[:n])[0]["content"][:4] for n in range(62, 80)}
    assert len(starts) <= 2, "a moving start makes the model read everything again"
    for n in range(1, 80):
        window = prompt.recent(chat[:n])
        assert window[-1] is chat[n - 1]
        assert sum(len(m["content"]) for m in window) <= config.HISTORY_CHARS


def test_prompt_alternates_and_starts_with_the_user():
    rows = [
        {"role": "assistant", "content": "kvar efter klippning"},
        {"role": "user", "content": "ett"},
        {"role": "user", "content": "två"},
    ]
    built = prompt.build(rows, date(2026, 12, 22), profile.get(), [])
    assert "tisdag 22 december 2026" in built[0]["content"]
    assert built[1:] == [{"role": "user", "content": "ett\n\ntvå"}]


def test_page_and_headers(client):
    res = client.get("/api/status")
    assert "default-src 'self'" in res.headers["content-security-policy"]
    assert res.headers["cache-control"] == "no-store"
    assert db.get_conversation("x") is None

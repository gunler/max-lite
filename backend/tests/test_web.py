"""Web search, from the button to the sources. Nothing here reaches the internet."""

import asyncio
import socket
from datetime import date

import httpx
import pytest

from max_lite import llm, prompt, sources, web

HITS = """
<a class="result__a" href="https://duckduckgo.com/y.js?ad_domain=x">Annons</a>
<a class="result__snippet" href="#">Köp nu</a>
<a class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fvader.example%2Foslo">V&auml;der <b>Oslo</b></a>
<a class="result__snippet" href="#">Prognos f&ouml;r Oslo</a>
<a class="result__a" href="https://trasig.example/">Trasig sida</a>
<a class="result__snippet" href="#">Oslo hade 17 grader.</a>
"""  # noqa: E501
PAGE = """<html><head><title>x</title><style>p{}</style></head><body><nav>Meny Oslo</nav>
<h1>Oslo</h1><p>I Oslo blir det <b>23 grader</b> i morgon.</p>
<script>alert("Oslo")</script></body></html>"""


@pytest.fixture
def outside(monkeypatch):
    """A small internet. Returns the requests that were made."""
    asked = []

    def answer(request: httpx.Request) -> httpx.Response:
        asked.append(request)
        if request.url.host == "html.duckduckgo.com":
            return httpx.Response(state["status"], text=state["hits"])
        if request.url.host == "vader.example":
            return httpx.Response(200, html=PAGE)
        return httpx.Response(500)

    state = {"status": 200, "hits": HITS}
    monkeypatch.setattr(web, "_OnlyOutside", lambda: httpx.MockTransport(answer))

    async def no_vectors(texts):
        raise llm.ModelError("nej")

    monkeypatch.setattr(llm, "embed", no_vectors)
    asked_and_state = type("Outside", (), {"asked": asked, "state": state})
    return asked_and_state


def words(monkeypatch, found):
    async def fill(question, schema):
        if "sokord" not in schema["properties"]:
            return {"spara": False, "minne": ""}
        if isinstance(found, Exception):
            raise found
        return {"sokord": found}

    monkeypatch.setattr(llm, "fill", fill)


def ask(client, text="Hur varmt blir det i Oslo?", **more):
    return client.post("/api/ask", json={"text": text, "web": True, **more})


def test_answer_with_sources(client, says, follow, outside, monkeypatch):
    words(monkeypatch, "väder Oslo")
    calls = says("Det blir 23 grader i morgon enligt vader.example.")
    events = follow(ask(client).json()["turn"])
    assert {"type": "state", "value": "browsing", "about": "väder Oslo"} in events
    source = events[-1]["message"]["sources"][0]
    assert source["url"] == "https://vader.example/oslo"
    assert source["name"] == "Väder Oslo"
    read = calls[0][0][-1]["content"]
    assert "I Oslo blir det 23 grader i morgon." in read
    assert "Oslo hade 17 grader." in read  # the snippet, since the page was broken
    assert "Meny" not in read and "alert" not in read and "Köp nu" not in read
    assert b"Hur+varmt" not in outside.asked[0].content


def test_nothing_is_sent_unless_asked(client, says, follow, outside):
    says("Hej!")
    follow(client.post("/api/ask", json={"text": "Hur varmt är det?"}).json()["turn"])
    assert outside.asked == []


def test_the_question_when_the_model_finds_no_words(client, says, follow, outside, monkeypatch):
    words(monkeypatch, llm.ModelError("nej"))
    says("23 grader")
    events = follow(ask(client).json()["turn"])
    assert any(e.get("about") == "Hur varmt blir det i Oslo?" for e in events)


def test_no_hits(client, says, follow, outside, monkeypatch):
    words(monkeypatch, "qwzx")
    outside.state["hits"] = "<p>Inget</p>"
    calls = says("Hittar på något")
    end = follow(ask(client).json()["turn"])[-1]
    assert end["message"]["content"] == "Jag sökte på webben efter ”qwzx” men hittade inget."
    assert calls == []


def test_refused(client, says, follow, outside, monkeypatch):
    words(monkeypatch, "väder")
    outside.state["status"] = 202
    says("x")
    end = follow(ask(client).json()["turn"])[-1]
    assert end["state"] == "error" and "Söktjänsten" in end["problem"]


@pytest.mark.parametrize(
    "address",
    ["127.0.0.1", "192.168.1.1", "10.0.0.5", "169.254.169.254", "100.64.0.1", "::1", "fe80::1",
     "fd00::1", "::ffff:127.0.0.1", "0.0.0.0", "224.0.0.1"],
)  # fmt: skip
def test_never_to_the_home_network(address, monkeypatch):
    def look_up(host, port, *args, **more):
        family = socket.AF_INET6 if ":" in address else socket.AF_INET
        return [(family, socket.SOCK_STREAM, 6, "", (address, 0))]

    monkeypatch.setattr(socket, "getaddrinfo", look_up)

    async def get():
        async with web._client() as client:
            await client.get("http://elak.example/")

    with pytest.raises(httpx.ConnectError, match="not an address"):
        asyncio.run(get())


def test_main_text_and_unclosed_tags():
    long = "Text om hamnen. " * 40
    assert web.text_of(f"<body><div>Reklam</div><main><h2>Hamn</h2><p>{long}</main>") == (
        f"Hamn\n{long.strip()}"
    )
    assert web.text_of("<head><title>x</title><body><p>Kort<br>text</p>") == "Kort\ntext"
    assert web.text_of("<table><tr><td>A</td><td>1</td></tr></table>") == "A | 1"


def test_the_site_in_the_answer_is_a_source():
    passage = {"name": "Väder Lund", "url": "https://www.foreca.se/lund", "page": None,
               "heading": "", "text": "Max 6° Min 5°"}  # fmt: skip
    assert sources.of("Enligt www.foreca.se blir det 6° som högst.", [passage]) == [passage]
    assert sources.of("Det blir 6°.", [passage, {**passage, "text": "Mer"}]) == [passage]
    assert sources.of("Jag vet inte.", [{**passage, "url": None}]) == []


def test_tomorrow_is_spelled_out():
    passage = {"name": "Väder", "url": "https://vader.example/", "text": "31 dec: 3°"}
    read = prompt.with_web("Och imorgon?", [passage], date(2026, 12, 31))
    assert "torsdag 31 december 2026, och imorgon är det fredag 1 januari 2027" in read

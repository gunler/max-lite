"""The real client against a small server that behaves like llama-server."""

import asyncio
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from max_lite import config, llm


def chunk(delta: dict, reason: str | None = None) -> str:
    return "data: " + json.dumps({"choices": [{"delta": delta, "finish_reason": reason}]}) + "\n\n"


@pytest.fixture
def server(monkeypatch):
    state = {"status": 200, "body": "", "asked": None, "key": None}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def _send(self, body: str) -> None:
            self.send_response(state["status"])
            self.end_headers()
            self.wfile.write(body.encode())

        def do_GET(self):
            self._send("{}")

        def do_POST(self):
            state["key"] = self.headers["authorization"]
            state["asked"] = json.loads(self.rfile.read(int(self.headers["content-length"])))
            self._send(state["body"])

    http = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=http.serve_forever, daemon=True).start()
    monkeypatch.setattr(config, "LLM_URL", f"http://127.0.0.1:{http.server_port}")
    yield state
    http.shutdown()


def run(think: bool = False) -> list[llm.Piece]:
    async def collect():
        return [p async for p in llm.stream([{"role": "user", "content": "hej"}], think)]

    return asyncio.run(collect())


def test_text_thoughts_and_length(server):
    server["body"] = (
        chunk({"role": "assistant", "content": None})
        + chunk({"reasoning_content": "hmm"})
        + chunk({"content": "Å"})
        + chunk({}, "length")
        + 'data: {"choices": [], "usage": {}}\n\ndata: [DONE]\n\n'
    )
    assert [(p.kind, p.text) for p in run(True)] == [("thought", "hmm"), ("text", "Å"), ("cut", "")]
    assert server["asked"]["chat_template_kwargs"] == {"enable_thinking": True}
    assert "temperature" not in server["asked"]


REAL_FILL = llm.fill  # the tests replace it


def test_fill(server):
    def said(content) -> str:
        return json.dumps({"choices": [{"message": {"content": content}}]})

    server["body"] = said('{"a": 1}')
    assert asyncio.run(REAL_FILL("fråga", {"type": "object"})) == {"a": 1}
    assert server["asked"]["response_format"]["json_schema"]["schema"] == {"type": "object"}
    for wrong in (said("hej"), said("[]"), said(None), "{}", "x"):
        server["body"] = wrong
        with pytest.raises(llm.ModelError):
            asyncio.run(REAL_FILL("fråga", {}))


def test_quick_answers_use_a_low_temperature(server):
    server["body"] = chunk({"content": "x"}, "stop")
    run()
    assert server["asked"]["temperature"] == 0.2


@pytest.mark.parametrize(
    ("status", "body", "words"),
    [
        (503, "", "laddas"),
        (500, "trasig", "500"),
        (200, chunk({"content": "halv"}), "mitt i"),
        (200, 'data: {"error": {"message": "slut"}}\n\n', "slut"),
        (200, "data: {trasig\n\n", "bröts"),
    ],
)
def test_problems_become_swedish(server, status, body, words):
    server.update(status=status, body=body)
    with pytest.raises(llm.ModelError, match=words):
        run()


def test_health(server, monkeypatch):
    assert asyncio.run(llm.health()) == "ready"
    server["status"] = 503
    assert asyncio.run(llm.health()) == "loading"
    monkeypatch.setattr(config, "LLM_URL", "http://127.0.0.1:9")
    assert asyncio.run(llm.health()) == "down"
    with pytest.raises(llm.ModelError, match="svarar inte"):
        run()


def test_the_key_is_only_sent_when_there_is_one(server, monkeypatch):
    server["body"] = json.dumps({"data": [{"index": 0, "embedding": [1.0]}]})
    monkeypatch.setattr(config, "SEARCH_URL", config.LLM_URL)
    asyncio.run(llm.embed(["hej"]))
    assert server["key"] is None
    monkeypatch.setattr(config, "LLM_KEY", "hemlig")
    asyncio.run(llm.embed(["hej"]))
    assert server["key"] == "Bearer hemlig"

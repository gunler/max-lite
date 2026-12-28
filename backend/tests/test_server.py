"""Choosing a server, against small ones that behave like Ollama, LM Studio and OpenAI."""

import asyncio
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from max_lite import backup, config, db, library, llm, server
from max_lite.server import Server


@pytest.fixture
def host():
    """`rejects`: fields that give 400, as at OpenAI."""
    state = {
        "key": "",
        "rejects": set(),
        "delta": [{"content": "Hej"}],
        "asked": [],
        "says": "unknown field",
    }

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def _send(self, status: int, body: str) -> None:
            self.send_response(status)
            self.end_headers()
            self.wfile.write(body.encode())

        def _let_in(self) -> bool:
            good = not state["key"] or self.headers["Authorization"] == f"Bearer {state['key']}"
            if not good:
                self._send(401, "{}")
            return good

        def do_GET(self):
            if self._let_in():
                names = [{"id": "qwen"}, {"id": "bge-m3"}]
                self._send(200, json.dumps({"data": names}))

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["content-length"])))
            if not self._let_in():
                return
            state["asked"].append((self.path, body))
            if state["rejects"] & set(body):
                self._send(400, json.dumps({"error": state["says"]}))
            elif self.path == "/v1/embeddings":
                if body["model"] != "bge-m3":
                    self._send(400, "{}")
                    return
                data = [{"index": i, "embedding": [1.0, 2.0]} for i in range(len(body["input"]))]
                self._send(200, json.dumps({"data": data}))
            elif body.get("stream"):
                chunks = [{"choices": [{"delta": d}]} for d in state["delta"]]
                chunks.append({"choices": [{"delta": {}, "finish_reason": "stop"}]})
                self._send(200, "".join(f"data: {json.dumps(c)}\n\n" for c in chunks))
            else:
                text = "".join(d["content"] for d in state["delta"])
                self._send(200, json.dumps({"choices": [{"message": {"content": text}}]}))

    http = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=http.serve_forever, daemon=True).start()
    state["url"] = f"127.0.0.1:{http.server_port}"
    llm._ways.clear()
    yield state
    http.shutdown()


def use(host, search_model: str = "") -> None:
    server.save(Server(server.address(host["url"]), host["key"], "qwen", search_model))


def answer(think: bool = False) -> list[tuple[str, str]]:
    async def collect():
        asked = [{"role": "user", "content": "hej"}]
        return [(p.kind, p.text) async for p in llm.stream(asked, think)]

    return asyncio.run(collect())


@pytest.mark.parametrize(
    ("written", "whole"),
    [
        ("192.168.1.20:11434", "http://192.168.1.20:11434/v1"),
        (" http://dator:1234/ ", "http://dator:1234/v1"),
        ("http://dator:1234/v1/", "http://dator:1234/v1"),
        ("https://exempel.se/api/v1", "https://exempel.se/api/v1"),
        ("", ""),
    ],
)
def test_address(written, whole):
    assert server.address(written) == whole


@pytest.mark.parametrize(
    "written", ["ftp://x", "http://", "http://a:b@x", "http://x:port", "x?a=1"]
)
def test_wrong_address(written):
    with pytest.raises(server.Wrong):
        server.address(written)


def test_nothing_chosen(client):
    assert client.get("/api/status").json()["model"] == "unset"
    assert client.get("/api/server").json()["url"] == ""
    with pytest.raises(llm.ModelError, match="Ingen server"):
        answer()


def test_choosing(client, host):
    host["key"] = "hemlig"
    body = {"url": host["url"], "key": "fel"}
    res = client.post("/api/server/models", json=body)
    assert res.status_code == 502 and "nyckeln" in res.json()["detail"]
    body["key"] = "hemlig"
    assert client.post("/api/server/models", json=body).json() == ["bge-m3", "qwen"]
    res = client.put("/api/server", json={**body, "model": "qwen", "search_model": "bge-m3"})
    assert res.json() == {
        "url": f"http://{host['url']}/v1",
        "has_key": True,
        "model": "qwen",
        "search_model": "bge-m3",
    }
    assert client.get("/api/status").json()["model"] == "ready"
    # The saved key is used without being sent to the page, but only for the same server.
    assert client.post("/api/server/models", json={"url": host["url"]}).status_code == 200
    assert server.key_for("http://annan/v1", None) == ""


def test_wrong_choices(client, host):
    body = {"url": host["url"], "key": ""}
    assert client.put("/api/server", json={**body, "model": "finns-inte"}).status_code == 400
    res = client.put("/api/server", json={**body, "model": "qwen", "search_model": "qwen"})
    assert res.status_code == 400 and "sökmodell" in res.json()["detail"]
    res = client.post("/api/server/models", json={"url": "127.0.0.1:9"})
    assert res.status_code == 502 and "Når inte" in res.json()["detail"]
    assert server.get().url == ""


def test_a_stranger_may_not_choose(stranger, host):
    assert stranger.get("/api/server").status_code == 401
    assert stranger.post("/api/server/models", json={"url": host["url"]}).status_code == 401
    assert stranger.put("/api/server", json={}).status_code == 401


def test_the_key_is_not_in_a_backup(host, tmp_path_factory):
    host["key"] = "hemlig"
    use(host)
    file, _ = backup.save(tmp_path_factory.mktemp("kopia"))
    assert b"hemlig" not in file.read_bytes()
    import zipfile

    with zipfile.ZipFile(file) as kept:
        assert server.FILE not in kept.namelist()


def test_a_strict_server_is_asked_in_its_own_way(host):
    host["rejects"] = {"chat_template_kwargs", "reasoning_effort", "max_tokens", "temperature"}
    use(host)
    assert answer() == [("text", "Hej")]
    assert len(host["asked"]) == 4
    assert host["asked"][-1][1]["max_completion_tokens"] == config.ANSWER_TOKENS
    answer()
    assert len(host["asked"]) == 5  # it is remembered
    assert asyncio.run(llm.write("hej")) == "Hej"
    assert len(host["asked"]) == 6


def test_when_no_way_is_right(host):
    host["rejects"] = {"messages"}
    use(host)
    with pytest.raises(llm.ModelError, match="unknown field"):
        answer()


@pytest.mark.parametrize(
    "said",
    [
        "Multimodal data provided, but model does not support multimodal requests.",
        "image input is not supported - hint: you may need to provide the mmproj",
        "Model does not support images",
    ],
)
def test_a_model_that_cannot_see(host, said):
    host["rejects"], host["says"] = {"messages"}, said
    use(host)
    with pytest.raises(llm.ModelError, match="kan inte se bilder"):
        answer()
    with pytest.raises(llm.ModelError, match="kan inte se bilder"):
        asyncio.run(llm.transcribe("data:image/png;base64,"))


def test_thoughts_from_ollama(host):
    host["delta"] = [{"reasoning": "hmm"}, {"content": "Hej"}]
    use(host)
    assert answer(True) == [("thought", "hmm"), ("text", "Hej")]


def test_thoughts_in_the_answer(host):
    host["delta"] = [{"content": c} for c in "\n<think>hmm</think>\n\nHej <b>"]
    use(host)
    pieces = answer(True)
    assert "".join(t for k, t in pieces if k == "thought") == "hmm"
    assert "".join(t for k, t in pieces if k == "text") == "Hej <b>"
    assert asyncio.run(llm.write("hej")) == "Hej <b>"


def _document(vector: bytes, model: str) -> None:
    with db.connect() as con:
        con.execute(
            "INSERT INTO documents (id, name, kind, digest, state, created, search_model)"
            " VALUES ('d', 'Fyren', '.md', 'x', 'ready', 1, ?)",
            (model,),
        )
        cur = con.execute(
            "INSERT INTO passages (document_id, place, page, heading, text, vector)"
            " VALUES ('d', 0, NULL, '', 'Fyren byggdes 1887 av granit.', ?)",
            (vector,),
        )
        con.execute(
            "INSERT INTO passage_words (rowid, words) VALUES (?, 'Fyren byggdes 1887 av granit.')",
            (cur.lastrowid,),
        )


def test_searching_without_a_search_model(host):
    use(host)
    _document(b"", "")
    assert len(asyncio.run(library.search("När byggdes fyren?"))) == 1
    assert asyncio.run(library.search("Hur planterar man tomater?")) == []
    assert host["asked"] == []


def test_a_new_search_model_gives_new_vectors(host):
    _document(b"", "")
    use(host, "bge-m3")
    asyncio.run(library._renew_vectors())
    with db.connect() as con:
        assert con.execute("SELECT search_model FROM documents").fetchone() == {
            "search_model": "bge-m3"
        }
        assert len(con.execute("SELECT vector FROM passages").fetchone()["vector"]) == 8

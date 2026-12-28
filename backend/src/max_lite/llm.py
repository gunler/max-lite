"""Talking to the chosen server through OpenAI's API. They all speak it a little differently."""

import json
import math
import re
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any, Literal

import httpx

from max_lite import config, server
from max_lite.server import Server

#: Reading a long conversation takes a while before the first word comes.
FIRST_WORD_TIMEOUT_S = 180
FILL_TIMEOUT_S = 30
PAGE_TIMEOUT_S = 240
PAGE_TOKENS = 2_500
WRITE_TIMEOUT_S = 240
WRITE_TOKENS = 1_200
EMBED_TIMEOUT_S = 60
LIST_TIMEOUT_S = 8


class ModelError(Exception):
    """Something the user should read, in Swedish."""


@dataclass(frozen=True, slots=True)
class Piece:
    kind: Literal["text", "thought", "cut"]
    text: str = ""


#: The way of asking that each server and model took, so the others are not tried every time.
_ways: dict[tuple[str, str, bool], int] = {}


def _asked(body: dict[str, Any], think: bool) -> list[dict[str, Any]]:
    """The same question in different ways, the best first. A server that does not know a
    field ignores it or says 400, and then the next one is tried."""
    template = {"chat_template_kwargs": {"enable_thinking": think}}  # llama.cpp, vLLM
    effort = {"reasoning_effort": "medium" if think else "none"}  # Ollama, LM Studio
    bare = {k: v for k, v in body.items() if k not in ("max_tokens", "temperature")}
    return [
        {**body, **template, **effort},
        {**body, **template},
        body,
        {**bare, "max_completion_tokens": body["max_tokens"]},  # OpenAI's newer models
    ]


def _chosen() -> Server:
    chosen = server.get()
    if not chosen.url:
        raise ModelError("Ingen server är vald. Öppna Anpassa och välj en.")
    return chosen


#: What Ollama, llama.cpp and LM Studio say about a picture, each in its own words.
NO_PICTURES = re.compile(
    r"(image|multimodal|vision).*support|support.*(image|multimodal|vision)", re.I
)


def _refused(status: int, detail: str) -> ModelError:
    if NO_PICTURES.search(detail):
        return ModelError(
            "Modellen kan inte se bilder. Välj en med bildstöd under Anpassa, "
            "eller börja ett nytt samtal utan bild."
        )
    if status in (401, 403):
        return ModelError("Servern godtog inte nyckeln. Ändra den under Anpassa.")
    if status == 503:
        return ModelError("Modellen håller på att laddas. Försök igen om en stund.")
    return ModelError(f"Modellen svarade med fel {status}: {detail[:300]}")


class _Thoughts:
    """Some servers leave the thoughts in the answer, between <think> and </think>."""

    START, END = "<think>", "</think>"

    def __init__(self) -> None:
        self._where: Literal["before", "in", "between", "after"] = "before"
        self._held = ""

    def sort(self, text: str) -> list[Piece]:
        self._held += text
        pieces: list[Piece] = []
        if self._where == "before":
            begun = self._held.lstrip()
            if self.START.startswith(begun):  # may still become the tag
                return []
            if begun.startswith(self.START):
                self._where, self._held = "in", begun[len(self.START) :]
            else:
                self._where = "after"
        if self._where == "in":
            thought, end, rest = self._held.partition(self.END)
            if end:
                self._where, self._held = "between", rest
            else:  # the end of it may be the beginning of the tag
                cut = max(0, len(thought) - len(self.END) + 1)
                thought, self._held = thought[:cut], thought[cut:]
            if thought:
                pieces.append(Piece("thought", thought))
        if self._where == "between":
            self._held = self._held.lstrip()
            if self._held:
                self._where = "after"
        if self._where == "after" and self._held:
            pieces.append(Piece("text", self._held))
            self._held = ""
        return pieces

    def rest(self) -> list[Piece]:
        held, self._held = self._held, ""
        return [Piece("thought" if self._where == "in" else "text", held)] if held else []


async def stream(messages: list[dict[str, Any]], think: bool) -> AsyncIterator[Piece]:
    chosen = _chosen()
    body: dict[str, Any] = {
        "model": chosen.model,
        "messages": messages,
        "stream": True,
        "max_tokens": config.ANSWER_TOKENS + (config.THINKING_TOKENS if think else 0),
    }
    if not think:
        # The tests on the Jetson: without thinking a low temperature is safer.
        body["temperature"] = 0.2
    which = (chosen.url, chosen.model, think)
    ways = _asked(body, think)
    refused: ModelError | None = None
    for way in range(_ways.get(which, 0), len(ways)):
        try:
            async for piece in _stream(chosen, ways[way]):
                _ways[which] = way
                yield piece
            return
        except _NotUnderstood as err:  # always before the first piece
            refused = refused or err
    raise refused or ModelError("Modellen svarade inte som den skulle.")


class _NotUnderstood(ModelError):
    """The server did not take the question as it was put."""


async def _stream(chosen: Server, body: dict[str, Any]) -> AsyncIterator[Piece]:
    timeout = httpx.Timeout(FIRST_WORD_TIMEOUT_S, connect=5)
    thoughts = _Thoughts()
    finished = False
    try:
        async with (
            httpx.AsyncClient(timeout=timeout, trust_env=False, headers=chosen.headers) as client,
            client.stream("POST", f"{chosen.url}/chat/completions", json=body) as res,
        ):
            if res.status_code >= 400:
                detail = (await res.aread()).decode(errors="replace")
                if res.status_code in (400, 422):
                    raise _NotUnderstood(str(_refused(res.status_code, detail)))
                raise _refused(res.status_code, detail)
            async for line in res.aiter_lines():
                if not line.startswith("data:") or line.strip() == "data: [DONE]":
                    continue
                data = json.loads(line[5:])
                if data.get("error"):
                    raise ModelError(f"Modellen avbröt svaret: {data['error']}")
                for choice in data.get("choices") or []:
                    delta = choice.get("delta") or {}
                    if thought := delta.get("reasoning_content") or delta.get("reasoning"):
                        yield Piece("thought", thought)
                    if text := delta.get("content"):
                        for piece in thoughts.sort(text):
                            yield piece
                    if reason := choice.get("finish_reason"):
                        finished = True
                        for piece in thoughts.rest():
                            yield piece
                        if reason == "length":
                            yield Piece("cut")
    except httpx.ConnectError as err:
        raise ModelError("Servern med modellen svarar inte. Är den igång?") from err
    except httpx.TimeoutException as err:
        raise ModelError("Modellen svarade inte i tid.") from err
    except (httpx.HTTPError, ValueError) as err:
        raise ModelError("Kontakten med modellen bröts.") from err
    if not finished:
        raise ModelError("Modellen slutade mitt i svaret.")


async def fill(question: str, schema: dict[str, Any]) -> dict[str, Any]:
    """A short question outside the conversation. The answer is JSON that fits the schema."""
    form = {"name": "svar", "strict": True, "schema": schema}
    text = await _say(
        question, 200, FILL_TIMEOUT_S, response_format={"type": "json_schema", "json_schema": form}
    )
    try:
        answer = json.loads(text)
    except ValueError:
        answer = None
    if not isinstance(answer, dict):
        raise ModelError("Modellen svarade inte som den skulle.")
    return answer


async def transcribe(picture: str) -> str:
    """The text on a scanned page. `picture` is a data URL."""
    content = [
        {"type": "image_url", "image_url": {"url": picture}},
        {
            "type": "text",
            "text": "Skriv av all text på sidan, ordagrant och i läsordning. Skriv tabeller rad "
            "för rad med | mellan kolumnerna. Lägg inte till något eget. Finns det ingen text "
            "svarar du bara INGEN TEXT.",
        },
    ]
    text = await _say(content, PAGE_TOKENS, PAGE_TIMEOUT_S)
    return "" if text.strip().strip(".").upper() == "INGEN TEXT" else text


async def write(question: str) -> str:
    """A longer text outside the conversation, for the jobs."""
    return await _say(question, WRITE_TOKENS, WRITE_TIMEOUT_S)


async def _say(content: str | list[dict[str, Any]], tokens: int, seconds: int, **more: Any) -> str:
    """One question outside the conversation, and the whole answer at once."""
    chosen = _chosen()
    body = {
        "model": chosen.model,
        "messages": [{"role": "user", "content": content}],
        "max_tokens": tokens,
        "temperature": 0,
        **more,
    }
    which = (chosen.url, chosen.model, False)
    ways = _asked(body, False)
    first = _ways.get(which, 0)
    refused: ModelError | None = None
    data = None
    for way in range(first, len(ways)):
        try:
            data = await _post(chosen, "/chat/completions", ways[way], seconds)
        except _NotUnderstood as err:
            refused = refused or err
            continue
        _ways[which] = way
        break
    else:
        raise refused or ModelError("Modellen svarade inte som den skulle.")
    try:
        text = data["choices"][0]["message"]["content"]
    except (LookupError, TypeError) as err:
        raise ModelError("Modellen svarade inte som den skulle.") from err
    if not isinstance(text, str):
        raise ModelError("Modellen svarade inte som den skulle.")
    thoughts = _Thoughts()
    return "".join(p.text for p in [*thoughts.sort(text), *thoughts.rest()] if p.kind == "text")


async def embed(texts: list[str], at: Server | None = None) -> list[list[float]]:
    """Where the texts are in meaning. Another model on the same server does this."""
    chosen = at or _chosen()
    if not chosen.search_model:
        raise ModelError("Ingen sökmodell är vald.")
    body = {"model": chosen.search_model, "input": texts}
    data = await _post(chosen, "/embeddings", body, EMBED_TIMEOUT_S)
    try:
        vectors = [r["embedding"] for r in sorted(data["data"], key=lambda r: r["index"])]
    except (LookupError, TypeError) as err:
        raise ModelError("Sökmodellen svarade inte som den skulle.") from err
    if len(vectors) != len(texts) or not all(math.isfinite(x) for v in vectors for x in v):
        raise ModelError("Sökmodellen svarade inte som den skulle.")
    return vectors


async def _post(chosen: Server, path: str, body: dict[str, Any], seconds: int) -> Any:
    try:
        async with httpx.AsyncClient(
            timeout=seconds, trust_env=False, headers=chosen.headers
        ) as client:
            res = await client.post(f"{chosen.url}{path}", json=body)
            if res.status_code in (400, 422):
                raise _NotUnderstood(str(_refused(res.status_code, res.text)))
            if res.status_code >= 400:
                raise _refused(res.status_code, res.text)
            return res.json()
    except httpx.ConnectError as err:
        raise ModelError("Servern med modellen svarar inte. Är den igång?") from err
    except httpx.TimeoutException as err:
        raise ModelError("Modellen svarade inte i tid.") from err
    except (httpx.HTTPError, ValueError) as err:
        raise ModelError("Modellen svarade inte som den skulle.") from err


async def models(url: str, key: str) -> list[str]:
    """What the server has to choose from."""
    try:
        async with httpx.AsyncClient(
            timeout=LIST_TIMEOUT_S, trust_env=False, headers=Server(url, key, "", "").headers
        ) as client:
            res = await client.get(f"{url}/models")
        if res.status_code in (401, 403):
            raise ModelError("Servern godtog inte nyckeln.")
        res.raise_for_status()
        names = [m["id"] for m in res.json().get("data") or []]
    except (httpx.ConnectError, httpx.TimeoutException) as err:
        raise ModelError(
            "Når inte servern. Är den igång, och får den ta emot anrop från nätverket?"
        ) from err
    except (httpx.HTTPError, httpx.InvalidURL, ValueError, LookupError, TypeError,
            AttributeError) as err:  # fmt: skip
        raise ModelError("Det svarar något där, men inte med en lista över modeller.") from err
    return sorted({str(name) for name in names}, key=str.casefold)


async def health() -> Literal["ready", "loading", "down", "unset"]:
    chosen = server.get()
    if not chosen.url:
        return "unset"
    try:
        async with httpx.AsyncClient(timeout=4, trust_env=False, headers=chosen.headers) as client:
            res = await client.get(f"{chosen.url}/models")
    except (httpx.HTTPError, httpx.InvalidURL):
        return "down"
    if res.status_code == 503:
        return "loading"
    return "ready" if res.status_code == 200 else "down"

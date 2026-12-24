"""Talking to llama-server through its OpenAI-compatible API."""

import json
import math
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any, Literal

import httpx

from max_lite import config

#: Reading a long conversation takes a while before the first word comes.
FIRST_WORD_TIMEOUT_S = 180
FILL_TIMEOUT_S = 30
PAGE_TIMEOUT_S = 240
PAGE_TOKENS = 2_500
WRITE_TIMEOUT_S = 240
WRITE_TOKENS = 1_200
EMBED_TIMEOUT_S = 60


def _key() -> dict[str, str]:
    return {"Authorization": f"Bearer {config.LLM_KEY}"} if config.LLM_KEY else {}


class ModelError(Exception):
    """Something the user should read, in Swedish."""


@dataclass(frozen=True, slots=True)
class Piece:
    kind: Literal["text", "thought", "cut"]
    text: str = ""


async def stream(messages: list[dict[str, Any]], think: bool) -> AsyncIterator[Piece]:
    body: dict[str, Any] = {
        "model": config.LLM_MODEL,
        "messages": messages,
        "stream": True,
        "max_tokens": config.ANSWER_TOKENS + (config.THINKING_TOKENS if think else 0),
        "chat_template_kwargs": {"enable_thinking": think},
    }
    if not think:
        # The tests on the Jetson: without thinking a low temperature is safer.
        body["temperature"] = 0.2
    timeout = httpx.Timeout(FIRST_WORD_TIMEOUT_S, connect=5)
    finished = False
    try:
        async with (
            httpx.AsyncClient(timeout=timeout, trust_env=False, headers=_key()) as client,
            client.stream("POST", f"{config.LLM_URL}/v1/chat/completions", json=body) as res,
        ):
            if res.status_code == 503:
                raise ModelError("Modellen håller på att laddas. Försök igen om en stund.")
            if res.status_code >= 400:
                detail = (await res.aread()).decode(errors="replace")[:300]
                raise ModelError(f"Modellen svarade med fel {res.status_code}: {detail}")
            async for line in res.aiter_lines():
                if not line.startswith("data:") or line.strip() == "data: [DONE]":
                    continue
                data = json.loads(line[5:])
                if "error" in data:
                    raise ModelError(f"Modellen avbröt svaret: {data['error']}")
                for choice in data.get("choices") or []:
                    delta = choice.get("delta") or {}
                    if thought := delta.get("reasoning_content"):
                        yield Piece("thought", thought)
                    if text := delta.get("content"):
                        yield Piece("text", text)
                    if reason := choice.get("finish_reason"):
                        finished = True
                        if reason == "length":
                            yield Piece("cut")
    except httpx.ConnectError as err:
        raise ModelError("Modellen svarar inte. Den kanske håller på att starta.") from err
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
    body = {
        "model": config.LLM_MODEL,
        "messages": [{"role": "user", "content": content}],
        "max_tokens": tokens,
        "temperature": 0,
        "chat_template_kwargs": {"enable_thinking": False},
        **more,
    }
    data = await _post(f"{config.LLM_URL}/v1/chat/completions", body, seconds)
    try:
        text = data["choices"][0]["message"]["content"]
    except (LookupError, TypeError) as err:
        raise ModelError("Modellen svarade inte som den skulle.") from err
    if not isinstance(text, str):
        raise ModelError("Modellen svarade inte som den skulle.")
    return text


async def embed(texts: list[str]) -> list[list[float]]:
    """Where the texts are in meaning. Another model does this, see config.SEARCH_URL."""
    body = {"model": config.SEARCH_MODEL, "input": texts}
    data = await _post(f"{config.SEARCH_URL}/v1/embeddings", body, EMBED_TIMEOUT_S)
    try:
        vectors = [r["embedding"] for r in sorted(data["data"], key=lambda r: r["index"])]
    except (LookupError, TypeError) as err:
        raise ModelError("Sökmodellen svarade inte som den skulle.") from err
    if len(vectors) != len(texts) or not all(math.isfinite(x) for v in vectors for x in v):
        raise ModelError("Sökmodellen svarade inte som den skulle.")
    return vectors


async def _post(url: str, body: dict[str, Any], seconds: int) -> Any:
    try:
        async with httpx.AsyncClient(timeout=seconds, trust_env=False, headers=_key()) as client:
            res = await client.post(url, json=body)
            res.raise_for_status()
            return res.json()
    except httpx.ConnectError as err:
        raise ModelError("Modellen svarar inte. Den kanske håller på att starta.") from err
    except (httpx.HTTPError, ValueError) as err:
        raise ModelError("Modellen svarade inte som den skulle.") from err


async def health() -> Literal["ready", "loading", "down"]:
    try:
        async with httpx.AsyncClient(timeout=2, trust_env=False) as client:
            res = await client.get(f"{config.LLM_URL}/health")
    except httpx.HTTPError:
        return "down"
    return "ready" if res.status_code == 200 else "loading"

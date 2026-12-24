"""Searching the web, only for a question where the user has turned it on.

What leaves the house is the search words and the addresses of the pages that are read. The
question goes no further than to the model, and neither do the memories. Everything that
comes back is written by strangers: it is only ever shown to the model as text.
"""

import asyncio
import io
import ipaddress
import logging
import math
import re
import socket
from collections import Counter
from datetime import date
from html.parser import HTMLParser
from typing import Any
from urllib.parse import parse_qs, urlsplit

import httpx

from max_lite import config, db, library, llm, reading

logger = logging.getLogger(__name__)

SEARCH = "https://html.duckduckgo.com/html/"
#: Says what it is. DuckDuckGo answers that, but not a program that pretends to be a browser.
HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; MAX-Lite)",
    "Accept-Language": "sv,en;q=0.7",
}
SEARCH_SECONDS = 12
PAGE_SECONDS = 8
MAX_PAGE_BYTES = 5_000_000
MAX_PAGE_CHARS = 60_000
MAX_REDIRECTS = 5
#: Shorter ones, mostly from the search engine, are only used when there is nothing else.
MIN_CHARS = 250
RESULTS = 8
PAGES = 4
#: Passages that the search model compares with the question. It takes time on the Jetson.
COMPARED = 16
MOST_FROM_ONE_PAGE = 3
MAX_QUERY_CHARS = 200

QUESTION = (
    "Skriv sökorden som en sökmotor på webben behöver för att svara på användarens sista "
    "fråga. Använd få och tydliga ord, på samma språk som frågan. Byt ut ord som det, där och "
    "han mot vad de syftar på i samtalet. Låt ord som idag, imorgon och senaste "
    "stå kvar som de är, och skriv aldrig ut ett datum i stället. Idag är det {today}."
    "\n\nSamtalet:\n{talk}\n\nSista frågan: {question}"
)
SCHEMA = {
    "type": "object",
    "properties": {"sokord": {"type": "string"}},
    "required": ["sokord"],
    "additionalProperties": False,
}


class Unreachable(Exception):
    """Nothing could be searched. Something the user should read, in Swedish."""


def talk(messages: list[db.Row]) -> str:
    """What was said just before the last question."""
    said = (
        f"{'Användaren' if m['role'] == 'user' else 'Du'}: {m['content'][:400]}"
        for m in messages[-5:-1]
    )
    return "\n".join(said) or "(inget)"


async def words_for(messages: list[db.Row], today: date) -> str:
    """What to search for. A question like "and in Oslo?" is nothing to a search engine."""
    question = messages[-1]["content"][:2_000]
    try:
        answer = await llm.fill(
            QUESTION.format(today=today, talk=talk(messages), question=question), SCHEMA
        )
        found = " ".join(str(answer.get("sokord", "")).split())
    except llm.ModelError as err:
        logger.warning("searching with the question as it is: %s", err)
        found = ""
    return (found or " ".join(library.query(messages).split()))[:MAX_QUERY_CHARS]


async def search(query: str, question: str) -> list[db.Row]:
    """The best passages from the web, in the same form as those from the documents."""
    results = await _results(query)
    pages = await asyncio.gather(*(_page(result["url"]) for result in results[:PAGES]))
    passages: list[db.Row] = []
    for at, result in enumerate(results):
        page = pages[at] if at < len(pages) else []
        found = await asyncio.to_thread(reading.split, page)
        rows = [{"heading": p.heading, "text": p.text, "page": p.page} for p in found]
        # A page that cannot be read still has the lines that the search engine shows.
        rows = rows or [{"heading": "", "text": result["snippet"], "page": None}]
        passages += [
            {"name": result["title"], "url": result["url"], **row} for row in rows if row["text"]
        ]
    # A line like "see the weather here" answers nothing, and Bolt E2B retells it anyway.
    real = [p for p in passages if len(p["text"]) >= MIN_CHARS]
    return await _best(f"{query} {question}", real or passages)


async def _results(query: str) -> list[dict[str, str]]:
    try:
        async with asyncio.timeout(SEARCH_SECONDS), _client() as client:
            answer = await client.post(SEARCH, data={"q": query, "kl": "se-sv"})
    except (httpx.HTTPError, TimeoutError, OSError) as err:
        logger.warning("web search failed: %s", type(err).__name__)
        raise Unreachable(
            "Jag når inte webben just nu. Kontrollera internet, eller stäng av Webb och fråga igen."
        ) from err
    # 202 is a page that asks whether you are a human.
    if answer.status_code != 200:
        logger.warning("web search refused: %s", answer.status_code)
        raise Unreachable(
            "Söktjänsten tar inte emot fler sökningar just nu. Vänta en stund och försök igen."
        )
    reader = _Results()
    reader.feed(answer.text)
    reader.close()
    found: dict[str, dict[str, str]] = {}
    for result in reader.found:
        url = _real(result["url"])
        if url and url not in found:
            title = " ".join(result["title"].split()) or urlsplit(url).netloc
            snippet = " ".join(result["snippet"].split())
            found[url] = {"url": url, "title": title[:200], "snippet": snippet}
    return list(found.values())[:RESULTS]


def _real(url: str) -> str:
    """The address itself, or nothing for an advertisement."""
    if url.startswith("//"):
        url = f"https:{url}"
    try:
        parts = urlsplit(url)
        host = parts.hostname or ""
    except ValueError:
        return ""
    if host == "duckduckgo.com" or host.endswith(".duckduckgo.com"):
        if parts.path != "/l/":
            return ""
        return _real(parse_qs(parts.query).get("uddg", [""])[0])
    return url if parts.scheme in ("http", "https") and host else ""


async def _page(url: str) -> list[reading.Page]:
    """The text of a page, or nothing. One bad page must not spoil the answer."""
    try:
        async with (
            asyncio.timeout(PAGE_SECONDS),
            _client() as client,
            client.stream("GET", url) as answer,
        ):
            if answer.status_code != 200:
                return []
            kind = answer.headers.get("content-type", "").split(";")[0].strip().lower()
            if kind not in ("text/html", "application/xhtml+xml", "text/plain", "application/pdf"):
                return []
            content = bytearray()
            async for piece in answer.aiter_bytes():
                content += piece
                if len(content) > MAX_PAGE_BYTES:
                    if kind == "application/pdf":  # half a file cannot be read
                        return []
                    break
            charset = answer.charset_encoding
        return await asyncio.to_thread(_read, bytes(content), kind, charset)
    except (httpx.HTTPError, httpx.InvalidURL, TimeoutError, OSError) as err:
        logger.info("a web page was not read: %s", type(err).__name__)
    except Exception:  # whatever strangers put in a page
        logger.exception("a web page could not be understood")
    return []


def _read(content: bytes, kind: str, charset: str | None) -> list[reading.Page]:
    if kind == "application/pdf":
        try:
            pages = reading.read(io.BytesIO(content), ".pdf")
        except (reading.Unreadable, ImportError):  # there is no PDF reader on Android
            return []
        kept, size = [], 0
        for page in pages:
            if size > MAX_PAGE_CHARS:
                break
            kept.append(page)
            size += len(page.text)
        return kept
    if not charset:
        named = re.search(rb"<meta[^>]+charset=[\"']?([\w-]+)", content[:4_000], re.IGNORECASE)
        charset = named[1].decode("ascii", "replace") if named else "utf-8"
    try:
        text = content.decode(charset, "replace")
    except LookupError:
        text = content.decode("utf-8", "replace")
    if kind != "text/plain":
        text = text_of(text)
    return [reading.Page(text[:MAX_PAGE_CHARS])]


async def _best(question: str, passages: list[db.Row]) -> list[db.Row]:
    asked = library.words(question)
    texts = [f"{p['name']} {p['heading']} {p['text']}".casefold() for p in passages]
    # The start of a word is enough, as for the documents.
    has = [{w for w in asked if re.search(rf"\b{re.escape(w)}", text)} for text in texts]
    common = Counter(w for words in has for w in words)
    worth = {w: math.log(1 + len(passages) / n) for w, n in common.items()}
    by_word = sorted(range(len(passages)), key=lambda i: -sum(worth[w] for w in has[i]))
    by_word = by_word[:COMPARED]
    orders = [by_word]
    if config.FILES and len(by_word) > 1:
        try:
            near = await library.likeness(
                question, [(passages[i]["name"], passages[i]["heading"], passages[i]["text"])
                           for i in by_word]
            )  # fmt: skip
            orders.append([i for _, i in sorted(zip(near, by_word, strict=True), reverse=True)])
        except llm.ModelError as err:
            logger.warning("choosing by words only: %s", err)
    scores: Counter[int] = Counter()
    for order in orders:
        for place, i in enumerate(order):
            scores[i] += 1 / (60 + place)
    chosen: list[db.Row] = []
    taken: Counter[str] = Counter()
    # By length: a line from the search engine must not take the place of a real passage.
    left = config.PASSAGES_PER_ANSWER * config.PASSAGE_CHARS
    for i, _ in scores.most_common():
        if len(passages[i]["text"]) <= left and taken[passages[i]["url"]] < MOST_FROM_ONE_PAGE:
            taken[passages[i]["url"]] += 1
            left -= len(passages[i]["text"])
            chosen.append(passages[i])
    return chosen


def _client() -> httpx.AsyncClient:
    return httpx.AsyncClient(
        transport=_OnlyOutside(),
        headers=HEADERS,
        timeout=PAGE_SECONDS,
        follow_redirects=True,
        max_redirects=MAX_REDIRECTS,
        trust_env=False,
    )


class _OnlyOutside(httpx.AsyncBaseTransport):
    """Never to the router, the model servers or anything else at home, whatever a page says.

    The name is looked up once and the connection goes to that very address, so it cannot
    point somewhere else a moment later. Redirects come through here too.
    """

    def __init__(self) -> None:
        # No connection is reused: they are told apart by address, and many sites share one.
        self._inner = httpx.AsyncHTTPTransport(
            trust_env=False, limits=httpx.Limits(max_keepalive_connections=0)
        )

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        host = request.url.host
        if request.url.port not in (None, 80, 443):
            raise httpx.UnsupportedProtocol("only ordinary web addresses")
        address = await outside(host)
        extensions: dict[str, Any] = {**request.extensions, "sni_hostname": host}
        # A new one: the old must keep its name for relative redirects.
        return await self._inner.handle_async_request(
            httpx.Request(
                request.method,
                request.url.copy_with(host=address),
                headers=request.headers,
                stream=request.stream,
                extensions=extensions,
            )
        )

    async def aclose(self) -> None:
        await self._inner.aclose()


async def outside(host: str) -> str:
    """An address on the internet for the name."""
    found = await asyncio.get_running_loop().getaddrinfo(host, None, type=socket.SOCK_STREAM)
    addresses = [ipaddress.ip_address(entry[4][0].split("%")[0]) for entry in found]
    for address in addresses:
        inner = getattr(address, "ipv4_mapped", None) or address
        if not inner.is_global or inner.is_multicast:
            raise httpx.ConnectError("not an address on the internet")
    if not addresses:
        raise httpx.ConnectError("no address")
    return str(min(addresses, key=lambda a: a.version))


class _Results(HTMLParser):
    """The hits on DuckDuckGo's page without JavaScript."""

    def __init__(self) -> None:
        super().__init__()
        self.found: list[dict[str, str]] = []
        self._into = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag != "a":
            return
        named = dict(attrs)
        classes = (named.get("class") or "").split()
        if "result__a" in classes:
            self.found.append({"url": named.get("href") or "", "title": "", "snippet": ""})
            self._into = "title"
        elif "result__snippet" in classes and self.found:
            self._into = "snippet"

    def handle_endtag(self, tag: str) -> None:
        if tag == "a":
            self._into = ""

    def handle_data(self, data: str) -> None:
        if self._into:
            self.found[-1][self._into] += data


class _Text(HTMLParser):
    SKIP = frozenset(
        "script style noscript template svg nav footer aside button select iframe head".split()
    )
    BLOCKS = frozenset(
        "p div section article main header li ul ol table tr br hr dt dd dl blockquote pre "
        "figcaption h1 h2 h3 h4 h5 h6".split()
    )

    def __init__(self) -> None:
        super().__init__()
        self.all: list[str] = []
        self.main: list[str] = []
        self._skipping: list[str] = []
        self._in_main = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "body":  # not everyone closes <head>
            self._skipping.clear()
        if tag in self.SKIP:
            self._skipping.append(tag)
        if tag in ("main", "article"):
            self._in_main += 1
        if tag in self.BLOCKS:
            self._add("\n")
        if tag in ("td", "th"):
            self._add(" | ")

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in self.BLOCKS:
            self._add("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in self._skipping:
            while self._skipping.pop() != tag:
                pass
        if tag in self.BLOCKS:
            self._add("\n")
        if tag in ("main", "article"):
            self._in_main = max(self._in_main - 1, 0)

    def handle_data(self, data: str) -> None:
        self._add(re.sub(r"\s+", " ", data))

    def _add(self, text: str) -> None:
        if self._skipping:
            return
        self.all.append(text)
        if self._in_main:
            self.main.append(text)


def text_of(html: str) -> str:
    """What a person reads on the page, without menus.

    Headings are not marked: a forecast has one for each hour, and would be split to crumbs.
    """
    reader = _Text()
    reader.feed(html)
    reader.close()
    main = _tidy(reader.main)
    return main if len(main) > 400 else _tidy(reader.all)


def _tidy(parts: list[str]) -> str:
    lines = (" ".join(line.split()).removeprefix("| ") for line in "".join(parts).split("\n"))
    return "\n".join(line for line in lines if line.strip("| "))

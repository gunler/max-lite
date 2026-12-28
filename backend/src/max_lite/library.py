"""The documents: reading them in the background, and finding the right passage.

The app decides when to search, not the model. Passages are found both by
meaning (vectors) and by words (FTS5), since codes and names are best found
letter by letter.
"""

import asyncio
import logging
import math
import re
import sqlite3
import time
import uuid
from array import array
from collections import Counter
from functools import partial
from pathlib import Path

from max_lite import config, db, llm, pictures, reading, server, vault
from max_lite.model import Model

logger = logging.getLogger(__name__)

EMBED_AT_ONCE = 8
RETRY_S = 10
#: In the queue, instead of a document.
RENEW = ""
#: Everyday words say nothing about the subject, and drown the good matches.
COMMON_WORDS = frozenset(
    "alla att av bli blir de dem den det detta dig din du där eller en ett man men mig min mitt "
    "måste med mot när nu och om oss på sig ska som till upp ut var vad varför vem vi vid vill "
    "våra vår är är får få för från gör går göra gå ha har hur här i in inte jag kan någon något "
    "några ofta också så sin sitt över under efter innan finns länge vilken vilket vilka ur "
    "står dokumentet dokumenten filen berätta sammanfatta".split()
)
#: Words that stand for something said before, and ways to go on from it.
POINTS_BACK = re.compile(
    r"\b(det|den|de|dem|detta|dessa|denna|dess|deras|där|dit|därifrån|då|han|hon|honom|henne|hans"
    r"|hennes|sådana?|sådant|samma)\b|^\W*(och|men|eller|så|utveckla|fortsätt|förklara mer)\b",
    re.IGNORECASE,
)
THANKS = re.compile(r"\W*(tack|ok|okej|bra|toppen|perfekt|hej|hejdå)\b", re.IGNORECASE)
FOLLOWS_BACK = 3  # questions, with the last one
#: Questions no document answers. Some passages are near everything, and this shows which.
EVERYDAY = (
    "Vad heter huvudstaden i Peru?",
    "Skriv ett kort tal till ett bröllop.",
    "Hur planterar man tomater?",
    "Vad är tolv delat med fyra?",
    "Hallå där!",
    "Vilka filmer är bra?",
    "Förklara fotosyntesen.",
    "Hur sover jag bättre?",
)
COLUMNS = "id, name, kind, state, problem, done, total, created"


def list_all() -> list[db.Row]:
    with db.connect() as con:
        return con.execute(f"SELECT {COLUMNS} FROM documents ORDER BY created DESC").fetchall()


def get(document_id: str) -> db.Row | None:
    with db.connect() as con:
        return con.execute(
            f"SELECT {COLUMNS} FROM documents WHERE id = ?", (document_id,)
        ).fetchone()


def file(document: db.Row) -> Path:
    return config.DATA / "dokument" / f"{document['id']}{document['kind']}"


def _update(document_id: str, **values: object) -> None:
    names = ", ".join(f"{name} = ?" for name in values)
    with db.connect() as con:
        con.execute(f"UPDATE documents SET {names} WHERE id = ?", (*values.values(), document_id))


def remove(document_id: str) -> bool:
    document = get(document_id)
    if document is None:
        return False
    with db.connect() as con:
        _remove_passages(con, document_id)
        con.execute("DELETE FROM documents WHERE id = ?", (document_id,))
    file(document).unlink(missing_ok=True)
    return True


def _remove_passages(con: sqlite3.Connection, document_id: str) -> None:
    con.execute(
        "DELETE FROM passage_words WHERE rowid IN (SELECT id FROM passages WHERE document_id = ?)",
        (document_id,),
    )
    con.execute("DELETE FROM passages WHERE document_id = ?", (document_id,))


class Library:
    """Reads new documents, one at a time."""

    def __init__(self, model: Model) -> None:
        self._model = model  # shared with the chat, which goes first
        self._queue: asyncio.Queue[str] = asyncio.Queue()
        self._task: asyncio.Task[None] | None = None

    def start(self) -> None:
        for document in reversed(list_all()):
            if document["state"] in ("waiting", "reading"):  # stopped in the middle
                self._queue.put_nowait(document["id"])
        self._task = asyncio.create_task(self._run())

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)

    def add(self, name: str, kind: str, digest: str, upload: Path) -> db.Row:
        """Takes over the uploaded file. The same file again gives the document we have."""
        with db.connect() as con:
            known = con.execute("SELECT id FROM documents WHERE digest = ?", (digest,)).fetchone()
        if known:
            upload.unlink()
            return get(known["id"]) or {}
        document_id = uuid.uuid4().hex
        target = file({"id": document_id, "kind": kind})
        target.parent.mkdir(exist_ok=True)
        upload.replace(target)
        with db.connect() as con:
            con.execute(
                "INSERT INTO documents (id, name, kind, digest, state, created)"
                " VALUES (?, ?, ?, ?, 'waiting', ?)",
                (document_id, name, kind, digest, time.time()),
            )
        self._queue.put_nowait(document_id)
        return get(document_id) or {}

    def retry(self, document_id: str) -> None:
        _update(document_id, state="waiting", problem="", done=0, total=0)
        self._queue.put_nowait(document_id)

    def renew(self) -> None:
        """After a change of server. Takes its turn among the documents."""
        global _everyday
        _everyday = []
        self._queue.put_nowait(RENEW)

    async def _run(self) -> None:
        await self._renew()
        await self._work()

    async def _renew(self) -> None:
        # The server may be off, so this can take a few tries.
        while True:
            try:
                await _renew_vectors()
                break
            except llm.ModelError as err:
                logger.warning("waiting to renew the vectors: %s", err)
                await asyncio.sleep(RETRY_S)
            except Exception:
                logger.exception("could not renew the vectors")
                break

    async def _work(self) -> None:
        while True:
            document_id = await self._queue.get()
            if document_id == RENEW:
                await self._renew()
                continue
            document = get(document_id)
            if document is None:  # removed while it waited
                continue
            try:
                await self._read(document)
            except (reading.Unreadable, llm.ModelError) as err:
                _update(document["id"], state="error", problem=str(err))
            except Exception:
                if get(document["id"]) is not None:  # not just removed
                    logger.exception("could not read a document")
                    _update(document["id"], state="error", problem="Något gick fel. Se loggen.")

    async def _read(self, document: db.Row) -> None:
        document_id = document["id"]
        _update(document_id, state="reading", problem="", done=0, total=0)
        source = await asyncio.to_thread(vault.source, file(document))
        pages = await asyncio.to_thread(reading.read, source, document["kind"])
        scanned = [page for page in pages if page.scanned]
        if len(scanned) > config.MAX_SCANNED_PAGES:
            raise reading.Unreadable(
                f"Filen har {len(scanned)} inskannade sidor. "
                f"Högst {config.MAX_SCANNED_PAGES} går att läsa."
            )
        _update(document_id, total=len(scanned))
        for done, page in enumerate(scanned, 1):
            picture = await asyncio.to_thread(reading.page_picture, source, page.number)
            if picture:
                page.text = await self._model.behind(
                    partial(llm.transcribe, pictures.data_url(picture))
                )
            if get(document_id) is None:
                return
            _update(document_id, done=done)

        passages = reading.split(pages)
        if not passages:
            raise reading.Unreadable("Hittade ingen text i filen.")
        model = server.get().search_model
        vectors = (
            await _embed(document["name"], [(p.heading, p.text) for p in passages])
            if model
            else [b""] * len(passages)
        )
        if server.get().search_model != model:
            raise llm.ModelError("Sökmodellen byttes under tiden. Försök igen.")
        with db.connect() as con:
            if not con.execute("SELECT 1 FROM documents WHERE id = ?", (document_id,)).fetchone():
                return
            _remove_passages(con, document_id)
            for place, (passage, vector) in enumerate(zip(passages, vectors, strict=True)):
                cur = con.execute(
                    "INSERT INTO passages (document_id, place, page, heading, text, vector)"
                    " VALUES (?, ?, ?, ?, ?, ?)",
                    (
                        document_id, place, passage.page, passage.heading, passage.text,
                        vector,
                    ),
                )  # fmt: skip
                con.execute(
                    "INSERT INTO passage_words (rowid, words) VALUES (?, ?)",
                    (cur.lastrowid, f"{passage.heading}\n{passage.text}"),
                )
            con.execute(
                "UPDATE documents SET state = 'ready', search_model = ? WHERE id = ?",
                (model, document_id),
            )


async def _embed(name: str, passages: list[tuple[str, str]]) -> list[bytes]:
    """One vector for each (heading, text)."""
    vectors: list[bytes] = []
    for at in range(0, len(passages), EMBED_AT_ONCE):
        texts = [
            f"title: {' – '.join(filter(None, (name, heading)))} | text: {text}"
            for heading, text in passages[at : at + EMBED_AT_ONCE]
        ]
        vectors += [_unit(vector).tobytes() for vector in await llm.embed(texts)]
    return vectors


async def _renew_vectors() -> None:
    """After a change of search model. The text is kept, so no page is read again."""
    model = server.get().search_model
    if not model:  # the old vectors may be of use again
        return
    with db.connect() as con:
        old = con.execute(
            "SELECT id, name FROM documents WHERE state = 'ready' AND search_model != ?",
            (model,),
        ).fetchall()
    for document in old:
        with db.connect() as con:
            passages = con.execute(
                "SELECT id, heading, text FROM passages WHERE document_id = ?", (document["id"],)
            ).fetchall()
        vectors = await _embed(document["name"], [(p["heading"], p["text"]) for p in passages])
        if server.get().search_model != model:  # changed again, and that is next in the queue
            return
        with db.connect() as con:
            con.executemany(
                "UPDATE passages SET vector = ? WHERE id = ?",
                [(v, p["id"]) for v, p in zip(vectors, passages, strict=True)],
            )
            con.execute(
                "UPDATE documents SET search_model = ? WHERE id = ?",
                (model, document["id"]),
            )


def _unit(vector: list[float]) -> array:
    length = math.sqrt(math.sumprod(vector, vector)) or 1.0
    return array("f", (x / length for x in vector))


def words(text: str) -> list[str]:
    found = re.findall(r"\w+(?:[-.]\w+)*", text.casefold())
    return [
        w
        for w in dict.fromkeys(found)
        if (len(w) > 2 or (len(w) == 2 and w.isdigit())) and w not in COMMON_WORDS
    ]


def _says_it(con: sqlite3.Connection, asked: list[str]) -> bool:
    """Whether a passage has a number or code from the question, or most of its words.

    Tables and codes mean little to the search model.
    """
    hits: Counter[int] = Counter()
    for word in asked:
        code = any(char.isdigit() for char in word)
        query = f'"{word}"' if code else f'"{word}"*'
        for row in con.execute(
            "SELECT rowid AS id FROM passage_words WHERE words MATCH ?", (query,)
        ):
            if code:
                return True
            hits[row["id"]] += 1
    return bool(hits) and max(hits.values()) >= max(2, len(asked) * 0.6)


async def search(question: str, document_id: str | None = None) -> list[db.Row]:
    """The best passages, or none when nothing has to do with the question.

    With a chosen document something is always found, and a short one is read whole.
    """
    if document_id:
        with db.connect() as con:
            whole = con.execute(
                f"SELECT {PASSAGE} WHERE document_id = ? ORDER BY place", (document_id,)
            ).fetchall()
        if sum(len(p["text"]) for p in whole) <= config.WHOLE_DOCUMENT_CHARS:
            return whole
    model = server.get().search_model
    try:
        vector = await _towards(question) if model else None
    except llm.ModelError as err:
        logger.warning("searching by words only: %s", err)
        vector = None
    return await asyncio.to_thread(_search, question, vector, model, document_id)


_everyday: list[float] = []


async def _towards(question: str) -> list[float]:
    """The meaning of the question, less what it shares with everyday questions."""
    global _everyday
    if not _everyday:
        vectors = [_unit(v) for v in await llm.embed([_as_query(q) for q in EVERYDAY])]
        _everyday = [sum(column) / len(vectors) for column in zip(*vectors, strict=True)]
    (vector,) = await llm.embed([_as_query(question)])
    return [a - b for a, b in zip(_unit(vector), _everyday, strict=True)]


async def likeness(question: str, passages: list[tuple[str, str, str]]) -> list[float]:
    """How near the question each (name, heading, text) is, for passages from elsewhere."""
    towards = await _towards(question)
    titled = [(" – ".join(filter(None, (name, head))), text) for name, head, text in passages]
    return [math.sumprod(towards, array("f", v)) for v in await _embed("", titled)]


def _as_query(text: str) -> str:
    return f"task: search result | query: {text}"


PASSAGE = (
    "passages.id, document_id, documents.name AS name, page, heading, text"
    " FROM passages JOIN documents ON documents.id = document_id"
)


def query(messages: list[db.Row]) -> str:
    """What to look for. "And how long?" means nothing without the question before it, and
    a question that stands by itself only gets worse with it."""
    asked = [m["content"] for m in messages if m["role"] == "user"]
    first = len(asked) - 1
    while first and len(asked) - first < FOLLOWS_BACK and _leans(asked[first]):
        first -= 1
    return " ".join([*(a[-500:] for a in asked[first:-1]), asked[-1][:2_000]])


def _leans(question: str) -> bool:
    """Whether it points back at what was said before."""
    if THANKS.match(question) and "?" not in question:
        return False
    return bool(POINTS_BACK.search(question)) or not words(question)


def any_ready() -> bool:
    with db.connect() as con:
        return con.execute("SELECT 1 FROM documents WHERE state = 'ready'").fetchone() is not None


def _search(
    question: str, vector: list[float] | None, model: str, document_id: str | None
) -> list[db.Row]:
    only, args = ("AND document_id = ?", (document_id,)) if document_id else ("", ())
    near: dict[int, float] = {}
    by_word: list[int] = []
    asked = words(question)
    with db.connect() as con:
        if vector:
            for row in con.execute(
                "SELECT passages.id, vector FROM passages JOIN documents"
                f" ON documents.id = document_id WHERE search_model = ? {only}",
                (model, *args),
            ):
                near[row["id"]] = math.sumprod(vector, array("f", row["vector"]))
        if asked:
            # The start of a word is enough: Swedish puts its endings last.
            query = " OR ".join(f'"{w}"*' for w in asked)
            by_word = [
                row["id"]
                for row in con.execute(
                    "SELECT passages.id FROM passage_words JOIN passages"
                    f" ON passages.id = passage_words.rowid WHERE words MATCH ? {only}"
                    " ORDER BY bm25(passage_words) LIMIT 20",
                    (query, *args),
                )
            ]
        by_meaning = sorted(near, key=lambda i: -near[i])[:20]
        if not document_id:
            far = not near or near[by_meaning[0]] < config.MIN_LIKENESS
            if far and not _says_it(con, asked):
                return []
        scores: Counter[int] = Counter()
        for order in (by_meaning, by_word):
            for place, passage_id in enumerate(order):
                scores[passage_id] += 1 / (60 + place)
        chosen = [i for i, _ in scores.most_common(config.PASSAGES_PER_ANSWER)]
        found = {
            row["id"]: row
            for i in chosen
            for row in con.execute(f"SELECT {PASSAGE} WHERE passages.id = ?", (i,))
        }
    return [found[i] for i in chosen]

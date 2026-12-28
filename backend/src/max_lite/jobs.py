"""Long work, one job at a time, while the chat goes first.

A job belongs to a conversation, and its result is an answer there. The row in the table
is only for following it, and is gone when the user has seen the result. Jobs go on
after a restart, and keep the parts that are already read.
"""

import asyncio
import json
import logging
import time
import uuid
from collections.abc import Awaitable, Callable
from datetime import date
from functools import partial

from max_lite import (
    config,
    db,
    library,
    llm,
    mail,
    mailchat,
    memory,
    pictures,
    profile,
    prompt,
    research,
    sources,
    web,
)
from max_lite.model import Model

logger = logging.getLogger(__name__)

MAX_WAITING = 20
#: How often to look for a model that is loading.
RETRY_S = 5
COLUMNS = (
    "jobs.id, kind, jobs.title, state, problem, done, total, conversation_id, document_id, "
    "jobs.created"
)

NOTES = (
    "Här är del {part} av {parts} av dokumentet ”{name}”. Skriv ner det viktigaste i den här "
    "delen som korta punkter på svenska: vad det handlar om, beslut, resultat, problem, namn, "
    "datum och belopp. Skriv av siffror och namn exakt. Skilj på det som har hänt och det som "
    "ska hända eller beslutas senare. Högst 150 ord. Lägg inte till något som inte står i texten."
    "\n\n---\n{text}\n---"
)
MERGE = (
    "Här är anteckningar från en del av dokumentet ”{name}”, i ordning. Slå ihop dem till en "
    "kortare lista med korta punkter på svenska. Behåll det viktigaste, och skriv av siffror och "
    "namn exakt. Högst 250 ord.\n\n---\n{text}\n---"
)
SUMMARY = (
    "{what} Skriv en sammanfattning på svenska av hela dokumentet. Börja med en eller två "
    "meningar om vad det är och vad det kom fram till. Skriv sedan det viktigaste som punkter, i "
    "den ordning det kommer. Avsluta med vad som återstår eller ska hända, om det står. Skriv av "
    "siffror och namn exakt. Skilj på det som har hänt och det som ska hända eller beslutas "
    "senare. Högst 300 ord. Lägg inte till något som inte står här."
    "\n\n---\n{text}\n---"
)


class Broken(Exception):
    """Why the job cannot be done, in Swedish."""


def list_all() -> list[db.Row]:
    with db.connect() as con:
        return con.execute(f"SELECT {COLUMNS} FROM jobs ORDER BY created, rowid").fetchall()


def get(job_id: str) -> db.Row | None:
    with db.connect() as con:
        return con.execute(f"SELECT {COLUMNS} FROM jobs WHERE id = ?", (job_id,)).fetchone()


def active_in(conversation_id: str) -> bool:
    """The question waits for its answer. A failed job does too: it can be tried again."""
    with db.connect() as con:
        return (
            con.execute(
                "SELECT 1 FROM jobs WHERE conversation_id = ? AND state != 'done'",
                (conversation_id,),
            ).fetchone()
            is not None
        )


def _update(job_id: str, **values: object) -> None:
    names = ", ".join(f"{name} = ?" for name in values)
    with db.connect() as con:
        con.execute(f"UPDATE jobs SET {names} WHERE id = ?", (*values.values(), job_id))


def _parts(texts: list[str], size: int) -> list[str]:
    """Joined in order to parts of at most `size`, but never a text cut in two."""
    parts: list[str] = []
    for text in texts:
        if parts and len(parts[-1]) + len(text) < size:
            parts[-1] += f"\n\n{text}"
        else:
            parts.append(text)
    return parts


class Jobs:
    def __init__(self, model: Model) -> None:
        self._model = model
        self._news = asyncio.Event()
        self._task: asyncio.Task[None] | None = None
        self._now: tuple[db.Row, asyncio.Task[None]] | None = None

    @property
    def busy(self) -> bool:
        return self._now is not None

    def start(self) -> None:
        with db.connect() as con:
            con.execute("UPDATE jobs SET state = 'waiting' WHERE state = 'running'")
        self._task = asyncio.create_task(self._run())

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)

    def add(
        self, kind: str, title: str, conversation_id: str, question: str,
        document_id: str | None = None, picture_ids: list[str] = (),
    ) -> tuple[db.Row, db.Row]:  # fmt: skip
        """The job, and the question as it stands in the conversation."""
        message = db.add_message(conversation_id, "user", question)
        if picture_ids:
            pictures.attach(picture_ids, message["id"])
            message["pictures"] = list(picture_ids)
        job_id = uuid.uuid4().hex
        with db.connect() as con:
            con.execute(
                "INSERT INTO jobs (id, kind, title, state, conversation_id, message_id,"
                " document_id, created) VALUES (?, ?, ?, 'waiting', ?, ?, ?, ?)",
                (job_id, kind, title, conversation_id, message["id"], document_id, time.time()),
            )
        self._news.set()
        return get(job_id) or {}, message

    def retry(self, job_id: str) -> None:
        with db.connect() as con:
            con.execute(
                "UPDATE jobs SET state = 'waiting', problem = '' WHERE id = ? AND state = 'error'",
                (job_id,),
            )
        self._news.set()

    async def remove(self, job_id: str) -> bool:
        """Stops it too. A question that never got its answer goes with it."""
        await self._interrupt(lambda job: job["id"] == job_id)
        with db.connect() as con:
            job = con.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
            if job is None:
                return False
            con.execute("DELETE FROM jobs WHERE id = ?", (job_id,))
            if job["state"] != "done":
                con.execute("DELETE FROM messages WHERE id = ?", (job["message_id"],))
                con.execute(
                    "DELETE FROM conversations WHERE id = ? AND NOT EXISTS"
                    " (SELECT 1 FROM messages WHERE conversation_id = conversations.id)",
                    (job["conversation_id"],),
                )
        pictures.clean()
        return True

    async def leave(self, conversation_id: str) -> None:
        """Before the conversation is removed. The rows go with it."""
        await self._interrupt(lambda job: job["conversation_id"] == conversation_id)

    async def _interrupt(self, which: Callable[[db.Row], bool]) -> None:
        if self._now and which(self._now[0]):
            task = self._now[1]
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    async def _run(self) -> None:
        while True:
            self._news.clear()
            with db.connect() as con:
                job = con.execute(
                    "SELECT * FROM jobs WHERE state = 'waiting' ORDER BY created, rowid LIMIT 1"
                ).fetchone()
            if job is None:
                await self._news.wait()
                continue
            task = asyncio.create_task(self._do(job))
            self._now = job, task
            try:
                await asyncio.wait([task])
            finally:
                self._now = None
                if not task.done():  # the app is closing
                    task.cancel()
                    await asyncio.gather(task, return_exceptions=True)

    async def _do(self, job: db.Row) -> None:
        if get(job["id"]) is None:  # removed just now
            return
        # At once, so a job that is interrupted is not picked again before it is removed.
        _update(job["id"], state="running", problem="")
        try:
            if job["kind"] == "summary":
                said, state, found = await self._summary(job), "ok", []
            elif job["kind"] == "research":
                said, state, found = await self._research(job)
            else:
                said, state, found = await self._answer(job)
            if not said.strip():
                raise Broken("Modellen svarade med ingenting.")
            db.add_message(job["conversation_id"], "assistant", said, state, found)
            _update(job["id"], state="done", notes="[]")
        except (Broken, llm.ModelError, web.Unreachable) as err:
            _update(job["id"], state="error", problem=str(err))
        except Exception:
            logger.exception("a job failed")
            _update(job["id"], state="error", problem="Något gick fel. Se loggen.")

    async def _step[T](self, step: Callable[[], Awaitable[T]]) -> T:
        # After a restart the model needs a minute or two. That is no reason to give up.
        while await llm.health() != "ready":  # noqa: ASYNC110
            await asyncio.sleep(RETRY_S)
        return await self._model.behind(step)

    async def _answer(self, job: db.Row) -> tuple[str, str, list[db.Row]]:
        messages = db.list_messages(job["conversation_id"])
        question, document_id = messages[-1], job["document_id"]
        passages: list[db.Row] = []
        found, last = None, ""
        if not document_id and not question["pictures"]:
            found = mailchat.about(messages)
        if found and found.text:
            last = mailchat.ask(question["content"], found, date.today())
        elif document_id or (library.any_ready() and not question["pictures"]):
            passages = await library.search(library.query(messages), document_id)
        asked = prompt.build(
            messages, date.today(), profile.get(), memory.list_all(), passages,
            document_id is not None, mail.account() is not None, last,
        )  # fmt: skip

        async def think() -> tuple[str, str]:
            said, state = "", "ok"
            async for piece in llm.stream(asked, True):
                if piece.kind == "text":
                    said += piece.text
                elif piece.kind == "cut":
                    state = "cut"
            return said, state

        said, state = await self._step(think)
        if last:
            return f"{said}\n\n{found.warning}".strip(), state, found.refs()
        return said, state, sources.of(said, passages, job["title"]) if passages else []

    async def _research(self, job: db.Row) -> tuple[str, str, list[db.Row]]:
        def save(state: research.State) -> None:
            _update(
                job["id"],
                done=1 + len(state["parts"]),
                # The plan before, and the report after.
                total=len(state["plan"]) + (0 if state["more"] else research.MORE) + 2,
                notes=json.dumps(state, ensure_ascii=False),
            )

        found = json.loads(job["notes"]) or {}
        messages = db.list_messages(job["conversation_id"])
        said, read = await research.run(mailchat.without(messages), found, self._step, save)
        return said, "ok", read

    async def _summary(self, job: db.Row) -> str:
        with db.connect() as con:
            rows = con.execute(
                "SELECT heading, text FROM passages WHERE document_id = ? ORDER BY place",
                (job["document_id"],),
            ).fetchall()
        document = library.get(job["document_id"])
        if document is None or not rows:
            raise Broken("Dokumentet finns inte längre.")
        name, texts, heading = document["name"], [], ""
        for row in rows:
            new = row["heading"] and row["heading"] != heading
            texts.append(f"## {row['heading']}\n{row['text']}" if new else row["text"])
            heading = row["heading"]
        parts = _parts(texts, config.JOB_PART_CHARS)
        if len(parts) == 1:
            _update(job["id"], done=0, total=1)
            what = f"Här är dokumentet ”{name}”."
            return await self._step(partial(llm.write, SUMMARY.format(what=what, text=parts[0])))

        notes: list[str] = json.loads(job["notes"])
        _update(job["id"], done=len(notes), total=len(parts) + 1)
        for number, text in enumerate(parts[len(notes) :], len(notes) + 1):
            question = NOTES.format(part=number, parts=len(parts), name=name, text=text)
            notes.append(await self._step(partial(llm.write, question)))
            _update(job["id"], done=number, notes=json.dumps(notes, ensure_ascii=False))
        while len(merged := _parts(notes, config.JOB_PART_CHARS)) > 1:
            if len(merged) == len(notes):  # each as long as a part: they cannot be joined
                raise Broken("Dokumentet är för långt för att sammanfattas.")
            notes = [
                await self._step(partial(llm.write, MERGE.format(name=name, text=text)))
                for text in merged
            ]
        what = f"Här är anteckningar från alla delar av dokumentet ”{name}”, i ordning."
        question = SUMMARY.format(what=what, text=merged[0])
        said = await self._step(partial(llm.write, question))
        return f"{said.strip()}\n\n*Hela dokumentet är läst, i {len(parts)} delar.*"

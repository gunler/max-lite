"""Answers in progress.

A turn runs in the background and not in the web request. The phone can lock
its screen and come back: the events are kept, so it reads on where it was.
There is one model, so turns wait for each other.
"""

import asyncio
import logging
import uuid
from collections.abc import AsyncIterator
from datetime import date
from typing import Any

from max_lite import db, library, llm, memory, pictures, profile, prompt, sources, web
from max_lite.model import Model

logger = logging.getLogger(__name__)

KEEP_FINISHED = 20

Event = dict[str, Any]


class Busy(Exception):
    """The conversation already has an answer on its way."""


class Turn:
    def __init__(
        self, conversation_id: str, question: db.Row, think: bool,
        document_id: str | None = None, on_web: bool = False,
    ) -> None:  # fmt: skip
        self.id = uuid.uuid4().hex
        self.conversation_id = conversation_id
        self.question = question
        self.think = think
        self.document_id = document_id
        self.on_web = on_web
        self.passages: list[db.Row] = []
        self.events: list[Event] = []
        self.finished = False
        self.task: asyncio.Task[None] | None = None
        self._news = asyncio.Event()

    def emit(self, event: Event, last: bool = False) -> None:
        self.events.append(event)
        self.finished = self.finished or last
        self._news.set()
        self._news = asyncio.Event()  # the next wait is for the next event

    async def follow(self, start: int = 0) -> AsyncIterator[tuple[int, Event]]:
        at = max(start, 0)
        while True:
            news = self._news
            while at < len(self.events):
                yield at, self.events[at]
                at += 1
            if self.finished:
                return
            if news is self._news:
                await news.wait()


class Turns:
    def __init__(self) -> None:
        self._all: dict[str, Turn] = {}
        #: There is one model. The library uses it too, for scanned pages.
        self.model = Model()

    def get(self, turn_id: str) -> Turn | None:
        return self._all.get(turn_id)

    def active_in(self, conversation_id: str) -> Turn | None:
        for turn in self._all.values():
            if turn.conversation_id == conversation_id and not turn.finished:
                return turn
        return None

    def start(
        self, conversation_id: str, question: str, think: bool,
        picture_ids: list[str] = (), document_id: str | None = None,
        on_web: bool = False,
    ) -> tuple[Turn, db.Row]:  # fmt: skip
        if self.active_in(conversation_id):
            raise Busy
        message = db.add_message(conversation_id, "user", question)
        if picture_ids:
            pictures.attach(picture_ids, message["id"])
            message["pictures"] = list(picture_ids)
        turn = Turn(conversation_id, message, think, document_id, on_web)
        done = [t.id for t in self._all.values() if t.finished]
        for old in done[:-KEEP_FINISHED]:
            del self._all[old]
        self._all[turn.id] = turn
        turn.task = asyncio.create_task(self._run(turn))
        return turn, message

    async def stop(self, turn: Turn) -> None:
        if turn.task and not turn.finished:
            turn.task.cancel()
            await asyncio.gather(turn.task, return_exceptions=True)
            if not turn.finished:  # cancelled before it had begun
                self._end(turn, "", "stopped")

    async def stop_all(self) -> None:
        for turn in list(self._all.values()):
            await self.stop(turn)

    async def _run(self, turn: Turn) -> None:
        said, state, problem = "", "ok", ""
        try:
            if self.model.taken:
                turn.emit({"type": "state", "value": "queued"})
            async with self.model:
                turn.emit({"type": "state", "value": "thinking"})
                question = turn.question["content"]
                if memory.FORGET.match(question):
                    # The model says that it has forgotten, but it cannot.
                    said = memory.CANNOT_FORGET
                    turn.emit({"type": "text", "value": said})
                    self._end(turn, said, state)
                    return
                # Before the answer, so the model reads what is really saved.
                saved, not_saved = await memory.find(question, turn.question["id"])
                if saved:
                    turn.emit({"type": "remembered", "id": saved["id"], "text": saved["text"]})
                messages = db.list_messages(turn.conversation_id)
                if turn.on_web:
                    turn.emit({"type": "state", "value": "browsing"})
                    query = await web.words_for(messages, date.today())
                    # The user sees what is sent out of the house.
                    turn.emit({"type": "state", "value": "browsing", "about": query})
                    turn.passages = await web.search(query, question)
                    if not turn.passages:
                        # Without anything to read, the model makes something up.
                        said = f"Jag sökte på webben efter ”{query}” men hittade inget."
                        turn.emit({"type": "text", "value": said})
                        self._end(turn, said, state)
                        return
                    turn.emit({"type": "state", "value": "thinking"})
                # A picture is what the question is about, unless a document was chosen.
                elif turn.document_id or (library.any_ready() and not turn.question["pictures"]):
                    turn.emit({"type": "state", "value": "searching"})
                    turn.passages = await library.search(library.query(messages), turn.document_id)
                    turn.emit({"type": "state", "value": "thinking"})
                if turn.question["pictures"]:
                    turn.emit({"type": "state", "value": "looking"})
                messages = prompt.build(
                    messages,
                    date.today(),
                    profile.get(),
                    memory.list_all(),
                    turn.passages,
                    turn.document_id is not None,
                )
                async for piece in llm.stream(messages, turn.think):
                    if piece.kind == "text":
                        if not said:
                            turn.emit({"type": "state", "value": "writing"})
                        said += piece.text
                        turn.emit({"type": "text", "value": piece.text})
                    elif piece.kind == "cut":
                        state = "cut"
                if said.strip() and not_saved:
                    # Whatever the model said about it.
                    said += f"\n\n{not_saved}"
                    turn.emit({"type": "text", "value": f"\n\n{not_saved}"})
            if not said.strip():
                state, problem = "error", "Modellen svarade med ingenting. Försök igen."
        except asyncio.CancelledError:
            state = "stopped"
        except (llm.ModelError, web.Unreachable) as err:
            state, problem = "error", str(err)
        except Exception:
            logger.exception("turn failed")
            state, problem = "error", "Något gick fel i MAX Lite. Se loggen."
        self._end(turn, said, state, problem)

    def _end(self, turn: Turn, said: str, state: str, problem: str = "") -> None:
        message = None
        if said.strip():
            try:
                message = db.add_message(
                    turn.conversation_id,
                    "assistant",
                    said,
                    state,
                    sources.of(said, turn.passages, turn.question["content"]),
                )
            except Exception:  # the turn must end, or the page waits for ever
                logger.exception("could not save the answer")
                state, problem = "error", "Svaret kunde inte sparas."
        turn.emit(
            {"type": "end", "state": state, "message": message, "problem": problem}, last=True
        )

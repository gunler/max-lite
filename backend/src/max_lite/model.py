"""Whose turn it is. There is one model, and it does one thing at a time."""

import asyncio
from collections.abc import Awaitable, Callable
from types import TracebackType


class Model:
    """`async with model` for the chat, `await model.behind(step)` for everything else.

    The chat never waits for background work: a step in progress is stopped, and done
    again from its beginning when the chat is quiet. So keep the steps short.
    """

    def __init__(self) -> None:
        self._lock = asyncio.Lock()
        self._chats = 0  # has the model, or waits for it
        self._quiet = asyncio.Event()
        self._quiet.set()
        self._step: asyncio.Future | None = None

    @property
    def taken(self) -> bool:
        """An answer is on its way, so the next one has to wait."""
        return self._chats > 0

    async def __aenter__(self) -> None:
        self._chats += 1
        self._quiet.clear()
        if self._step:
            self._step.cancel()
        try:
            await self._lock.acquire()
        except BaseException:
            self._leave()
            raise

    async def __aexit__(
        self, kind: type[BaseException] | None, err: BaseException | None, tb: TracebackType | None
    ) -> None:
        self._lock.release()
        self._leave()

    def _leave(self) -> None:
        self._chats -= 1
        if not self._chats:
            self._quiet.set()

    async def behind[T](self, step: Callable[[], Awaitable[T]]) -> T:
        me = asyncio.current_task()
        while True:
            await self._quiet.wait()
            async with self._lock:
                if self._chats:
                    continue
                self._step = asyncio.ensure_future(step())
                try:
                    return await self._step
                except asyncio.CancelledError:
                    if me and me.cancelling():  # not the chat: we are being stopped
                        raise
                finally:
                    self._step = None

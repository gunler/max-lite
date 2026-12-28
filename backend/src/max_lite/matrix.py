"""The face on the LED matrix of the Arduino UNO Q: a hat, glasses, and eyes that show what
the assistant is doing. Drawn here and sent, only when it changes, through Arduino's own
router to the sketch in installation/ansikte, which does nothing but show it."""

import asyncio
import logging
import os
from collections.abc import Awaitable, Callable

from max_lite import config

logger = logging.getLogger(__name__)

SOCKET = os.environ.get("MAX_LITE_ROUTER", "/run/arduino-router.sock")
#: The picture stands right with the USB-C port to the right. This file among the data turns it.
#: `max-lite-007 ansikte vand` makes and removes it.
TURNED = "ansikte-vand"

WIDTH, HEIGHT = 13, 8
TICK_S = 0.1
REPLY_S = 2
RETRY_S = 15
HEALTH_S = 30
#: The sketch goes dark when it has heard nothing for a minute.
REPEAT_S = 20
#: How long the end of an answer shows.
AFTER_S = 4
#: Then the light is turned down, until something happens.
DIM_AFTER_S = 600

#: What it does, and how much it has said so far.
Doing = tuple[str, int]

HAT = (
    "....11111....",
    "...1111111...",
    ".44444444444.",
)
#: They hang from the brim, so there is air between them and the mouth.
GLASSES = (
    ".3...333...3.",
    "..333...333..",
)
CROSSES = (
    "..7.7...7.7..",
    "...7.....7...",
    "..7.7...7.7..",
)
MOUTHS = {
    "flat": (".............", "....55555...."),
    "smile": ("...5.....5...", "....55555...."),
    "grin": ("...6666666...", "....66666...."),
    "small": (".............", ".....555....."),
    "open": ("....55555....", "....5...5...."),
    "round": (".....555.....", ".....555....."),
    "frown": ("....55555....", "...5.....5..."),
    "none": (".............", "............."),
}
#: The mouth while it writes: one step for every few letters, so it talks as fast as it writes.
TALK = ("open", "small", "round", "flat", "open", "round", "small")
LETTERS_PER_STEP = 6
LEFT_EYE, RIGHT_EYE, EYE_ROW = 3, 9, 3


class Canvas:
    def __init__(self) -> None:
        self.dots = bytearray(WIDTH * HEIGHT)

    def set(self, x: int, y: int, light: int) -> None:
        if 0 <= x < WIDTH and 0 <= y < HEIGHT:
            self.dots[y * WIDTH + x] = light

    def put(self, rows: tuple[str, ...], top: int) -> None:
        for y, row in enumerate(rows, top):
            for x, dot in enumerate(row):
                if dot != ".":
                    self.set(x, y, int(dot))

    def eyes(self, look: int = 0, light: int = 7) -> None:
        for middle in (LEFT_EYE, RIGHT_EYE):
            self.set(middle + look, EYE_ROW, light)


def _sweep(tick: int, steps: int) -> int:
    """-1, 0, 1, 0 and again: the eyes follow the lines."""
    return (-1, 0, 1, 0)[tick // steps % 4]


def draw(doing: str, tick: int, said: int = 0) -> bytes:
    """The face after `tick` tenths of a second of doing this. 104 dots, each 0 to 7."""
    c = Canvas()
    if doing == "asleep":
        # Hat down over the eyes, and a z that rises.
        c.put(tuple(row.translate(str.maketrans("14", "12")) for row in HAT), 2)
        c.put((".............", "....22222...."), 6)
        step = tick // 6 % 4
        if step < 3:
            c.set(10 + step, 2 - step, 5 - step)
        return bytes(c.dots)

    # The hat is lifted when an answer is done.
    lifted = doing == "done" and tick // 4 % 4 in (1, 2)
    c.put(HAT[1:] if lifted else HAT, 0)
    if doing == "error":
        c.put(CROSSES, 3)
        c.put(MOUTHS["frown"], 6)
        return bytes(c.dots)
    c.put(GLASSES, 3)

    mouth = "flat"
    if doing == "resting":
        at = tick % 90
        if at not in (40, 41, 86, 87):  # a blink now and then
            c.eyes(-1 if 50 <= at < 62 else 1 if 66 <= at < 78 else 0)
        mouth = "smile"
    elif doing == "queued":
        c.eyes(0, 4 if tick // 5 % 2 else 7)
    elif doing == "thinking":
        # Light runs along the brim, and dots where the mouth was.
        beam = tick % 16
        for x, light in ((beam, 7), (beam - 1, 6), (beam - 2, 5)):
            if 0 < x < WIDTH - 1:
                c.set(x, 2, light)
        c.eyes(1, 6)
        mouth = "none"
        for dot in range(tick // 4 % 4):
            c.set(4 + 2 * dot, 7, 6)
    elif doing in ("searching", "browsing", "mailing"):
        c.eyes(_sweep(tick, 2))
        mouth = "small"
    elif doing == "looking":
        # Big eyes, one at a time as through a magnifying glass.
        big = LEFT_EYE if tick // 8 % 2 else RIGHT_EYE
        c.eyes()
        for x in (big - 1, big, big + 1):
            c.set(x, EYE_ROW, 7)
            c.set(x, EYE_ROW + 1, 7)
        mouth = "round"
    elif doing == "writing":
        c.eyes(0 if tick % 30 else -1)
        mouth = TALK[said // LETTERS_PER_STEP % len(TALK)]
    elif doing == "running":
        # Ones and zeros in the glasses.
        for middle in (LEFT_EYE, RIGHT_EYE):
            for x in (-1, 0, 1):
                on = (tick // 2 + 5 * (middle + x) + (tick // 2) * (middle + x)) % 3
                c.set(middle + x, EYE_ROW, 7 if on == 0 else 1)
    elif doing == "working":
        c.eyes(_sweep(tick, 6), 5)
    elif doing == "done":
        c.eyes()
        mouth = "grin"
    c.put(MOUTHS[mouth], 6)
    return bytes(c.dots)


def dimmed(dots: bytes) -> bytes:
    return bytes(min(dot, 1 + (dot > 5)) if dot else 0 for dot in dots)


def _call(number: int, dots: bytes) -> bytes:
    """MessagePack-RPC, by hand: it is only this one call. [0, number, "ansikte", [dots]]"""
    name = b"ansikte"
    head = bytes((0x94, 0x00, number, 0xA0 | len(name)))
    return head + name + bytes((0x91, 0xC4, len(dots))) + dots


class Face:
    def __init__(self, doing: Callable[[], Doing], health: Callable[[], Awaitable[str]]) -> None:
        self._doing = doing
        self._health = health
        self._server_gone = False
        self._tasks: list[asyncio.Task[None]] = []

    def start(self) -> None:
        if os.path.exists(SOCKET):  # not an UNO Q otherwise
            self._tasks = [asyncio.create_task(self._run()), asyncio.create_task(self._watch())]

    async def stop(self) -> None:
        for task in self._tasks:
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)

    async def _watch(self) -> None:
        while True:
            self._server_gone = await self._health() in ("down", "unset")
            await asyncio.sleep(HEALTH_S)

    async def _run(self) -> None:
        told = False
        while True:
            try:
                await self._show()
            except (OSError, EOFError, TimeoutError) as err:
                if not told:  # once: another sketch may be there for good
                    logger.warning("no face on the LED matrix: %s", err or type(err).__name__)
                told = True
            except Exception:
                logger.exception("the face stopped")
                return
            await asyncio.sleep(RETRY_S)

    async def _show(self) -> None:
        reader, writer = await asyncio.open_unix_connection(SOCKET)
        clock = asyncio.get_running_loop().time
        try:
            shown, sent, number = b"", 0.0, 0
            before, since = "", clock()
            while True:
                doing, said = self._doing()
                if doing == "resting" and self._server_gone:
                    doing = "asleep"
                now = clock()
                if doing != before:
                    before, since = doing, now
                dots = draw(doing, int((now - since) / TICK_S), said)
                if doing in ("resting", "asleep") and now - since > DIM_AFTER_S:
                    dots = dimmed(dots)
                if not (config.DATA / TURNED).exists():
                    dots = dots[::-1]
                if dots != shown or now - sent > REPEAT_S:
                    number = (number + 1) % 128
                    writer.write(_call(number, dots))
                    await writer.drain()
                    # [1, number, error, result]
                    reply = await asyncio.wait_for(reader.read(1_000), REPLY_S)
                    if not reply:
                        raise EOFError("the router hung up")
                    if reply[:4] != bytes((0x94, 0x01, number, 0xC0)):
                        raise OSError(f"the sketch did not take it: {reply[4:120]!r}")
                    shown, sent = dots, now
                await asyncio.sleep(TICK_S)
        finally:
            writer.close()

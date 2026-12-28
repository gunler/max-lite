import asyncio
from collections.abc import Callable

import pytest

from max_lite import app, config, matrix
from max_lite.turns import Turn, Turns

ALL = (
    "resting asleep queued thinking searching browsing mailing looking writing running "
    "working done error"
).split()


@pytest.mark.parametrize("doing", ALL)
def test_every_face_fits_the_matrix(doing: str) -> None:
    for tick in range(200):
        dots = matrix.draw(doing, tick, tick)
        assert len(dots) == 104
        assert max(dots) <= 7
        assert any(dots)
        assert max(matrix.dimmed(dots)) <= 2


def test_the_faces_can_be_told_apart() -> None:
    told_alike = {"browsing", "mailing"}  # the same search, in other places
    films = {tuple(matrix.draw(d, t, t) for t in range(100)) for d in ALL if d not in told_alike}
    assert len(films) == len(ALL) - len(told_alike)


def test_the_mouth_moves_with_the_words() -> None:
    assert matrix.draw("writing", 1, 0) != matrix.draw("writing", 1, matrix.LETTERS_PER_STEP)
    assert matrix.draw("writing", 1, 0) == matrix.draw("writing", 2, 0)


def _turn(turns: Turns, name: str) -> Turn:
    turn = Turn(name, {"id": name, "content": ""}, False)
    turns._all[name] = turn
    return turn


def test_the_face_follows_the_turn() -> None:
    turns = Turns()
    assert turns.doing(4) is None
    first, second = _turn(turns, "a"), _turn(turns, "b")
    second.emit({"type": "state", "value": "queued"})
    first.emit({"type": "state", "value": "writing"})
    first.emit({"type": "text", "value": "hej"})
    assert turns.doing(4) == ("writing", 3)
    first.emit({"type": "end", "state": "ok"}, last=True)
    assert turns.doing(4) == ("queued", 0)
    second.emit({"type": "end", "state": "error"}, last=True)
    assert turns.doing(4) == ("error", 0)
    assert turns.doing(-1) is None


def test_it_rests_when_nothing_goes_on() -> None:
    assert app.doing() == ("resting", 0)


class _Router:
    """Stands in for both ends of the connection."""

    def __init__(self, error: bytes = b"\xc0") -> None:
        self.sent: list[bytes] = []
        self.error = error

    def write(self, data: bytes) -> None:
        self.sent.append(data)

    async def drain(self) -> None: ...

    def close(self) -> None: ...

    async def read(self, _: int) -> bytes:
        return bytes((0x94, 0x01, self.sent[-1][2])) + self.error + b"\xc3"


@pytest.fixture
def show(monkeypatch) -> Callable[..., list[bytes]]:
    def run(router: _Router, health: str = "ready") -> list[bytes]:
        async def connect(_: str) -> tuple[_Router, _Router]:
            return router, router

        async def answer() -> str:
            return health

        async def go() -> None:
            face = matrix.Face(lambda: ("resting", 0), answer)
            watch = asyncio.create_task(face._watch())
            await asyncio.sleep(0)
            try:
                await asyncio.wait_for(face._show(), 0.3)
            finally:
                watch.cancel()

        monkeypatch.setattr(asyncio, "open_unix_connection", connect, raising=False)
        with pytest.raises(TimeoutError):
            asyncio.run(go())
        return router.sent

    return run


def test_a_face_is_sent_once_and_the_right_way_up(show) -> None:
    [sent] = show(_Router())
    assert sent[:15] == b"\x94\x00\x01\xa7ansikte\x91\xc4\x68" + sent[14:15]
    assert sent[14:] == matrix.draw("resting", 0)[::-1]
    (config.DATA / matrix.TURNED).touch()
    [sent] = show(_Router())
    assert sent[14:] == matrix.draw("resting", 0)


def test_it_sleeps_when_the_server_is_gone(show) -> None:
    assert show(_Router(), "down")[0][14:] == matrix.draw("asleep", 0)[::-1]


def test_a_sketch_that_does_not_know_it() -> None:
    async def go() -> None:
        router = _Router(b"\x92\x02\xa1x")

        async def connect(_: str) -> tuple[_Router, _Router]:
            return router, router

        real = getattr(asyncio, "open_unix_connection", None)
        asyncio.open_unix_connection = connect
        try:
            with pytest.raises(OSError, match="did not take it"):
                await matrix.Face(lambda: ("resting", 0), None)._show()
        finally:
            asyncio.open_unix_connection = real

    asyncio.run(go())

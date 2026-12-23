"""Which passages an answer is built on.

Bolt E2B cannot be trusted to say so, and its answers get worse when asked to. The app
compares the answer with the passages instead.
"""

from pathlib import Path

from max_lite import library
from max_lite.db import Row

ENOUGH = 3
MOST = 5


def of(answer: str, passages: list[Row], question: str = "") -> list[Row]:
    said = set(library.words(answer))
    asked = set(library.words(question))
    scored = []
    for passage in passages:
        shared = said & set(library.words(passage["text"]))
        points = sum(_worth(word, asked) for word in shared)
        if points and Path(passage["name"]).stem.casefold() in answer.casefold():
            points += ENOUGH
        scored.append(points)
    best = max(scored, default=0)
    if best < ENOUGH:
        return []
    order = sorted(range(len(passages)), key=lambda i: -scored[i])
    return [
        {key: passages[i][key] for key in ("name", "page", "heading", "text")}
        for i in order[:MOST]
        if scored[i] >= max(ENOUGH, best / 2)
    ]


def _worth(word: str, asked: set[str]) -> float:
    if word in asked:  # repeated from the question, so it need not come from the passage
        return 0.5
    return ENOUGH if any(char.isdigit() for char in word) else 1

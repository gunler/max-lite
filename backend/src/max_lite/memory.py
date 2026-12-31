"""What the assistant remembers between conversations.

Everything is in every prompt, so the total size is limited. The user sees,
changes and removes it all.

The model is not given a tool for this. Bolt E2B said "saved" without using it.
Instead the app asks a question of its own before the answer, see `find`.
"""

import logging
import re
import time
import uuid

from max_lite import config, db, llm

logger = logging.getLogger(__name__)

QUESTION = """Läs användarens meddelande:
\"\"\"
{text}
\"\"\"

Berättar användaren där ett nytt faktum om sig själv, sin familj eller sina saker som gäller \
även om en månad, eller ber dig komma ihåg något eller alltid svara på ett visst sätt? Det \
räknas även om meddelandet också innehåller en uppgift. Frågor, hälsningar och hur användaren \
mår just idag räknas inte.
Svara med JSON. "spara" är true eller false. "minne" är faktumet som en kort mening som \
börjar med "Användaren", eller tom text."""
SCHEMA = {
    "type": "object",
    "properties": {"spara": {"type": "boolean"}, "minne": {"type": "string"}},
    "required": ["spara", "minne"],
    "additionalProperties": False,
}
#: Longer than this is pasted text, not someone telling about themselves.
MAX_TOLD_CHARS = 1_000

#: The user asks for it in plain words.
ASKED = re.compile(
    r"\bkom ihåg\b|\b(kan|vill) du (komma ihåg|minnas|spara)\b|\bglöm inte( bort)? att\b"
    r"|\blägg \w+ på minnet\b|\bspara \w* ?i (ditt )?minnet\b",
    re.IGNORECASE,
)
PERSONAL = re.compile(
    r"\b(jag|mig|min|mitt|mina|vi|oss|vår|vårt|våra|du ska|alltid|aldrig|från och med nu)\b",
    re.IGNORECASE,
)
#: Text that follows is material to work on.
TASK = re.compile(
    r"\s*(kan du )?(rätta|översätt|korrigera|sammanfatta|skriv|förbättra)", re.IGNORECASE
)
FORGET = re.compile(
    r"\s*(kan du |snälla )?glöm(ma)? (bort )?(att|allt)\b|.*\bta bort\b.*\bminnet\b", re.IGNORECASE
)
CANNOT_FORGET = (
    "Jag kan inte glömma något själv. Öppna **Anpassa** och tryck på krysset vid det minne du "
    "vill ta bort. Där kan du också välja **Glöm allt**."
)
#: Soon over. Bolt E2B saves these too, and a stricter question made it save more of them or
#: mix up who is who. Looked for in what it wants to save, so a fact told beside it is kept.
PASSING = re.compile(
    r"\bjust nu\b|\bom en (liten )?stund\b|\bi ?(dag|kväll|natt|morse)\b"
    r"|\bi (förmiddags|eftermiddags)\b|\bnyss\b",
    re.IGNORECASE,
)
SECRET = re.compile(
    r"lösenord|password|pin-?kod|portkod|api-?nyckel|personnummer|kontonummer|kortnummer",
    re.IGNORECASE,
)


def told(message: str) -> str:
    """The part where the user may tell something worth keeping, or nothing."""
    if len(message) > MAX_TOLD_CHARS or SECRET.search(message) or FORGET.match(message):
        return ""
    if ASKED.search(message):
        return message
    if TASK.match(message):
        return ""
    # A question beside it makes the model overlook what was told.
    sentences = re.split(r"(?<=[.!?])\s+|\n+", message)
    rest = " ".join(one for one in sentences if not one.rstrip().endswith("?"))
    return rest if PERSONAL.search(rest) else ""


async def find(message: str, message_id: int) -> tuple[db.Row | None, str]:
    """Saves what the message tells. Returns the new memory, if any, and what the user
    has to know when they asked for it and it was not saved."""
    text = told(message)
    if not text:
        return None, ""
    asked = bool(ASKED.search(message))
    try:
        answer = await llm.fill(QUESTION.format(text=text), SCHEMA)
        found = str(answer.get("minne") or "") if answer.get("spara") or asked else ""
        if SECRET.search(found):
            raise Refused("Lösenord, koder och nummer sparas inte.")
        if not asked and PASSING.search(found):
            return None, ""
        if found.strip():
            memory, new = add(found, message_id)
            return (memory if new else None), ""
        problem = "Jag förstod inte vad jag skulle spara."
    except Refused as err:
        problem = str(err)
    except llm.ModelError as err:
        logger.warning("could not look for memories: %s", err)
        problem = str(err)
    return None, f"Det sparades inte i minnet. {problem}" if asked else ""


class Refused(Exception):
    """Why it was not saved, in Swedish."""


def list_all() -> list[db.Row]:
    with db.connect() as con:
        return con.execute("SELECT id, text, created FROM memories ORDER BY created, id").fetchall()


def add(text: str, message_id: int | None = None) -> tuple[db.Row, bool]:
    """The memory, and whether it is new. `message_id` is the question it came from."""
    text = _clean(text)
    known = list_all()
    for memory in known:
        if memory["text"].casefold() == text.casefold():
            return memory, False
    _check_room(known, text)
    row = {"id": uuid.uuid4().hex, "text": text, "created": time.time()}
    with db.connect() as con:
        con.execute(
            "INSERT INTO memories (id, text, created, message_id) VALUES (?, ?, ?, ?)",
            (row["id"], text, row["created"], message_id),
        )
    return row, True


def change(memory_id: str, text: str) -> db.Row | None:
    text = _clean(text)
    _check_room([m for m in list_all() if m["id"] != memory_id], text)
    with db.connect() as con:
        con.execute("UPDATE memories SET text = ? WHERE id = ?", (text, memory_id))
        return con.execute(
            "SELECT id, text, created FROM memories WHERE id = ?", (memory_id,)
        ).fetchone()


def remove(memory_id: str) -> bool:
    with db.connect() as con:
        return con.execute("DELETE FROM memories WHERE id = ?", (memory_id,)).rowcount > 0


def remove_all() -> None:
    with db.connect() as con:
        con.execute("DELETE FROM memories")


def _clean(text: str) -> str:
    text = " ".join(text.split())
    if not text:
        raise Refused("Texten är tom.")
    if len(text) > config.MEMORY_ITEM_CHARS:
        raise Refused(f"Ett minne får vara högst {config.MEMORY_ITEM_CHARS} tecken.")
    return text


def _check_room(others: list[db.Row], text: str) -> None:
    if sum(len(m["text"]) for m in others) + len(text) > config.MEMORY_CHARS:
        raise Refused("Minnet är fullt. Ta bort något under Anpassa först.")

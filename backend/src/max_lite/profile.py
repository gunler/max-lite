"""Who the assistant is: its name, looks and tone. One for the whole household."""

from typing import Literal, get_args

from max_lite import db

Tone = Literal["varm", "saklig", "lekfull", "larare"]
Accessory = Literal[
    "none", "gold-anchor", "sailor-cap", "captain-cap", "knit-cap", "santa-hat",
    "straw-hat", "skipper-cap", "antenna", "space-helmet", "iron-hat", "crown",
]  # fmt: skip

TONES: dict[Tone, str] = {
    "varm": "Du är varm, nyfiken och rak.",
    "saklig": "Du är saklig och kortfattad. Gå rakt på svaret, utan småprat och utan utrop.",
    "lekfull": "Du är lekfull och har glimten i ögat. Skämta gärna lite, men aldrig så att "
    "svaret blir otydligt.",
    "larare": "Du är en lugn och tålmodig lärare. Förklara steg för steg med enkla ord och "
    "ett exempel när det hjälper.",
}
assert set(TONES) == set(get_args(Tone))

DEFAULT: db.Row = {
    "name": "MAX Lite",
    "accent": "#c9a227",
    "accessory": "sailor-cap",
    "tone": "varm",
}


def get() -> db.Row:
    """The choices, or the standard ones. `chosen` is false until the first start is done."""
    with db.connect() as con:
        row = con.execute("SELECT name, accent, accessory, tone FROM profile").fetchone()
    return {**(row or DEFAULT), "chosen": row is not None}


def save(name: str, accent: str, accessory: Accessory, tone: Tone) -> db.Row:
    with db.connect() as con:
        con.execute(
            "INSERT OR REPLACE INTO profile (only_row, name, accent, accessory, tone)"
            " VALUES (1, ?, ?, ?, ?)",
            (name, accent, accessory, tone),
        )
    return get()

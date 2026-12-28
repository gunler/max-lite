"""Which server runs the models: Ollama, LM Studio or anything else with OpenAI's API."""

import json
import os
from dataclasses import asdict, dataclass
from urllib.parse import urlsplit

from max_lite import config, vault

#: Beside the database, like the way in to the mail: so the key is never in a backup.
FILE = "server.key"


class Wrong(ValueError):
    """Something the user should read, in Swedish."""


@dataclass(frozen=True, slots=True)
class Server:
    #: With the version, as in http://192.168.1.20:11434/v1. Empty until one is chosen.
    url: str
    key: str
    model: str
    #: Gives the vectors. Empty: the documents are searched by words only.
    search_model: str

    @property
    def headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.key}"} if self.key else {}


def address(text: str) -> str:
    """The address as the user writes it, made whole: 192.168.1.20:11434 is enough."""
    text = text.strip()
    if not text:
        return ""
    if "://" not in text:
        text = f"http://{text}"
    text = text.rstrip("/")
    try:
        parts = urlsplit(text)
        good = parts.scheme in ("http", "https") and parts.hostname and parts.port != 0
    except ValueError:
        good = False
    if not good or parts.username is not None or parts.query or parts.fragment:
        raise Wrong("Adressen ser inte rätt ut. Skriv till exempel 192.168.1.20:11434.")
    return text if parts.path else f"{text}/v1"


def get() -> Server:
    try:
        return Server(**json.loads(vault.read(config.DATA / FILE)))
    except (OSError, ValueError, TypeError, vault.Problem):
        return Server(address(config.LLM_URL), "", config.LLM_MODEL, config.SEARCH_MODEL)


def key_for(url: str, key: str | None) -> str:
    """None is the key we have, but it never goes to another server than its own."""
    if key is not None:
        return key.strip()
    now = get()
    return now.key if now.url == url else ""


def save(server: Server) -> None:
    """Changed in one step, so a power cut leaves the old or the new."""
    path = config.DATA / f"{FILE}.new"
    path.unlink(missing_ok=True)
    os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
    vault.write(path, json.dumps(asdict(server)).encode())
    path.replace(config.DATA / FILE)

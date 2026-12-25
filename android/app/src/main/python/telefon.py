"""Runs the backend inside the Android app. Called from Engine.java."""

import os
import threading
import time

_server = None


def start(data: str, port: int, llm_url: str, search_url: str, key: str) -> None:
    """Returns when the page can be opened. Without search_url there are no pictures and documents."""
    global _server
    os.environ.update(
        MAX_LITE_DATA=data,
        MAX_LITE_HOST="127.0.0.1",
        MAX_LITE_PORT=str(port),
        MAX_LITE_LLM_URL=llm_url,
        MAX_LITE_LLM_KEY=key,
        MAX_LITE_FILES="1" if search_url else "0",
        MAX_LITE_SEARCH_URL=search_url,
        # Nothing answers there: the app has no sandbox, so code can be read but not run.
        MAX_LITE_SANDBOX=os.path.join(data, "ingen-sandlada"),
    )
    import uvicorn  # after the settings, which are read when max_lite is imported

    from max_lite.app import app

    _server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=port, access_log=False,
                       timeout_graceful_shutdown=3)
    )  # fmt: skip
    thread = threading.Thread(target=_server.run, name="max-lite", daemon=True)
    thread.start()
    while not _server.started:
        if not thread.is_alive():
            raise RuntimeError("the backend did not start")
        time.sleep(0.05)


def engine(words: str) -> None:
    """What the model runs on, and how fast it was. Shown next to the version."""
    from max_lite import config

    config.ENGINE = words


def cookie(old: str | None) -> str:
    """name=token for the app's own web view, which never has to type a code.

    Other apps on the phone reach the same address, and they are stopped by the pairing."""
    from max_lite import pairing

    name = pairing.COOKIE
    for part in (old or "").split(";"):
        key, _, token = part.strip().partition("=")
        if key == name and pairing.device_for(token):
            return f"{name}={token}"
    return f"{name}={pairing.pair(pairing.new_code(), 'Den här telefonen')}"


def stop() -> None:
    if _server:
        _server.should_exit = True

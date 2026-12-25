"""Logging in to Hotmail and Outlook.com. Microsoft takes no passwords from mail programs.

The user types a short code on Microsoft's own page, in any browser. The app never sees the
password. It gets a key to the mail only, which the user can take back at Microsoft."""

import json
import os
import re
import time
from typing import Any

import certifi
import httpx

from max_lite.mailserver import Problem

URL = "https://login.microsoftonline.com/consumers/oauth2/v2.0"
SCOPE = (
    "https://outlook.office.com/IMAP.AccessAsUser.All "
    "https://outlook.office.com/SMTP.Send offline_access"
)
#: The program must be registered at Microsoft. The number is not a secret. Without one here
#: the user is asked for it.
APP = os.environ.get("MAX_LITE_MICROSOFT_APP", "")
APP_ID = re.compile(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}")
#: The page is opened by the user, so it must be Microsoft's.
PAGE = re.compile(r"https://([a-z0-9-]+\.)*(microsoft|microsoftonline|live)\.com/[!-~]*")
TIMEOUT_S = 30
EARLY_S = 120

#: The access token in use: which key it came from, the token, and when it ends.
_fresh: tuple[str, str, float] | None = None


def _ask(what: str, **data: str) -> dict[str, Any]:
    try:
        # trust_env would let the surroundings send the key through a proxy.
        with httpx.Client(
            verify=httpx.create_ssl_context(verify=certifi.where(), trust_env=False),
            trust_env=False,
            timeout=TIMEOUT_S,
        ) as client:
            said = client.post(f"{URL}/{what}", data=data).json()
    except (httpx.HTTPError, OSError, ValueError) as err:
        raise Unreachable("Jag når inte Microsoft. Kontrollera internet.") from err
    if not isinstance(said, dict):
        raise Unreachable("Microsoft svarade konstigt. Försök igen om en stund.")
    return said


class Unreachable(Problem):
    """Worth another try."""


def begin(app: str) -> dict[str, Any]:
    """The code for the user, and where to type it."""
    if not APP_ID.fullmatch(app):
        raise Problem("Program-ID:t ser ut som 00000000-0000-0000-0000-000000000000.")
    said = _ask("devicecode", client_id=app, scope=SCOPE)
    if "device_code" not in said:
        raise Problem(
            "Microsoft godtog inte program-ID:t. Kontrollera att appen är för personliga "
            "konton och att offentliga klientflöden är tillåtna."
        )
    page = str(said.get("verification_uri", ""))
    if not PAGE.fullmatch(page):
        raise Problem("Microsoft svarade konstigt. Försök igen om en stund.")
    return {
        "device": str(said["device_code"]),
        "code": str(said.get("user_code", "")),
        "page": page,
        "wait": max(int(said.get("interval", 5)), 1),
        "ends": time.time() + int(said.get("expires_in", 900)),
    }


def finished(app: str, device: str) -> str | None:
    """The key to save, or nothing as long as the user is not through."""
    said = _ask(
        "token",
        grant_type="urn:ietf:params:oauth:grant-type:device_code",
        client_id=app,
        device_code=device,
    )
    if "refresh_token" in said and "access_token" in said:
        return _keep(app, said)
    match said.get("error"):
        case "authorization_pending" | "slow_down" | "temporarily_unavailable":
            return None
        case "authorization_declined" | "access_denied":
            raise Problem("Du sade nej hos Microsoft, så inget är anslutet.")
        case "expired_token":
            raise Problem("Koden gäller inte längre. Börja om.")
    raise Problem(
        "Microsoft godtog inte inloggningen. Kontrollera att offentliga klientflöden är "
        "tillåtna för appen."
    )


def token(key: str) -> tuple[str, str]:
    """A token for the servers, and the key to save from now on: Microsoft may change it."""
    if _fresh and _fresh[0] == key and time.time() < _fresh[2]:
        return _fresh[1], key
    try:
        kept = json.loads(key)
        app, refresh = kept["app"], kept["refresh"]
    except (ValueError, KeyError, TypeError) as err:
        raise Problem("Inloggningen finns inte kvar. Koppla bort Hotmail och anslut igen.") from err
    said = _ask(
        "token", grant_type="refresh_token", client_id=app, refresh_token=refresh, scope=SCOPE
    )
    if "access_token" in said:
        key = _keep(app, {"refresh_token": refresh, **said})
        assert _fresh
        return _fresh[1], key
    if said.get("error") in ("invalid_grant", "interaction_required"):
        raise Problem("Microsoft vill att du loggar in igen. Koppla bort Hotmail och anslut igen.")
    raise Problem("Microsoft svarade inte som väntat. Jag försöker igen om en stund.")


def forget() -> None:
    global _fresh
    _fresh = None


def _keep(app: str, said: dict[str, Any]) -> str:
    global _fresh
    key = json.dumps({"app": app, "refresh": said["refresh_token"]})
    ends = time.time() + int(said.get("expires_in", 3600)) - EARLY_S
    _fresh = (key, str(said["access_token"]), ends)
    return key

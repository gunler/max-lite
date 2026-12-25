"""Which servers the mail goes through, and how to log in there. Always over TLS."""

import imaplib
import re
import smtplib
import ssl
from collections.abc import Callable
from contextlib import suppress
from dataclasses import asdict, dataclass

import certifi

TIMEOUT_S = 30
HOST = re.compile(r"(?=.{4,253}$)[A-Za-z0-9-]{1,63}(\.[A-Za-z0-9-]{1,63})+")
#: IMAP sends the name as it is written, so nothing that means something there.
LOGIN = re.compile(r"[!#$&'+,./0-9:;<=>?@A-Z\[^_`a-z|}~-]{1,200}")


class Problem(Exception):
    """Said to the user as it is."""


@dataclass(frozen=True)
class Server:
    kind: str
    name: str  # what it is called in what the user reads
    imap: str
    imap_port: int
    smtp: str
    smtp_port: int
    login: str = ""  # when it is not the address

    def saved(self) -> dict[str, str | int]:
        return asdict(self)


GMAIL = Server("gmail", "Gmail", "imap.gmail.com", 993, "smtp.gmail.com", 465)
MICROSOFT = Server(
    "microsoft", "Hotmail", "outlook.office365.com", 993, "smtp-mail.outlook.com", 587
)


def own(imap: str, imap_port: int, smtp: str, smtp_port: int, login: str) -> Server:
    """The user's own choice of servers."""
    imap, smtp, login = imap.strip().lower(), smtp.strip().lower(), login.strip()
    for host in (imap, smtp):
        if not HOST.fullmatch(host):
            raise Problem("Servrarna skrivs som imap.exempel.se och smtp.exempel.se.")
    if login and not LOGIN.fullmatch(login):
        raise Problem("Användarnamnet innehåller tecken som inte går att använda.")
    return Server("own", "mailservern", imap, imap_port, smtp, smtp_port, login)


@dataclass(frozen=True)
class Key:
    """What opens the mailbox: a password, or a token from Microsoft."""

    secret: str
    is_token: bool = False


def _safe() -> ssl.SSLContext:
    # Python on the stick has no certificates of its own, and must not go without.
    return ssl.create_default_context(cafile=certifi.where())


def _bearer(who: str, key: Key) -> Callable[[object], str]:
    """A second question is the reason for a no, and gets an empty answer."""
    answers = iter([f"user={who}\x01auth=Bearer {key.secret}\x01\x01"])
    return lambda _=None: next(answers, "")


# ---------- Reading ----------


def open_inbox(server: Server, address: str, key: Key) -> imaplib.IMAP4:
    who = server.login or address
    con: imaplib.IMAP4 | None = None
    try:
        if server.imap_port == 143:  # begins in the open, and must turn to TLS before the login
            con = imaplib.IMAP4(server.imap, 143, timeout=TIMEOUT_S)
            con.starttls(_safe())
        else:
            con = imaplib.IMAP4_SSL(
                server.imap, server.imap_port, ssl_context=_safe(), timeout=TIMEOUT_S
            )
    except ssl.SSLCertVerificationError as err:
        close_inbox(con)
        raise Problem(_untrusted(server.imap)) from err
    except (OSError, imaplib.IMAP4.error) as err:
        close_inbox(con)
        raise Problem(f"Jag når inte {server.name}. Kontrollera {_what(server)}.") from err
    try:
        if key.is_token:
            bearer = _bearer(who, key)
            con.authenticate("XOAUTH2", lambda said: bearer(said).encode())
        else:
            con.login(who, key.secret)
    except imaplib.IMAP4.abort as err:
        close_inbox(con)
        raise Problem(f"Kontakten med {server.name} bröts. Försök igen om en stund.") from err
    except imaplib.IMAP4.error as err:
        close_inbox(con)
        raise Problem(_refused(server)) from err
    except OSError as err:
        close_inbox(con)
        raise Problem(f"Kontakten med {server.name} bröts.") from err
    return con


def close_inbox(con: imaplib.IMAP4 | None) -> None:
    if con:
        with suppress(OSError, imaplib.IMAP4.error):
            con.logout()


# ---------- Sending ----------


def open_outbox(server: Server, address: str, key: Key) -> smtplib.SMTP:
    who = server.login or address
    con: smtplib.SMTP | None = None
    # The name of this computer is nobody else's business.
    here = "localhost"
    try:
        if server.smtp_port == 465:
            con = smtplib.SMTP_SSL(
                server.smtp, 465, local_hostname=here, context=_safe(), timeout=TIMEOUT_S
            )
        else:
            con = smtplib.SMTP(
                server.smtp, server.smtp_port, local_hostname=here, timeout=TIMEOUT_S
            )
            con.starttls(context=_safe())  # fails when the server has no TLS
    except ssl.SSLCertVerificationError as err:
        close_outbox(con)
        raise Problem(_untrusted(server.smtp)) from err
    except (OSError, smtplib.SMTPException) as err:
        close_outbox(con)
        where = f"{server.name} för att skicka"
        raise Problem(f"Jag når inte {where}. Kontrollera {_what(server)}.") from err
    try:
        if key.is_token:
            con.ehlo()
            con.auth("XOAUTH2", _bearer(who, key))
        else:
            _log_in(con, who, key.secret)
    except smtplib.SMTPAuthenticationError as err:
        close_outbox(con)
        raise Problem(_refused(server, sending=True)) from err
    except (OSError, smtplib.SMTPException) as err:
        close_outbox(con)
        raise Problem(f"Kontakten med {server.name} bröts vid inloggningen.") from err
    return con


def _log_in(con: smtplib.SMTP, who: str, password: str) -> None:
    """As smtplib does it, but a no is still a no when the server then hangs up, as Gmail does."""
    con.ehlo()
    offered = con.esmtp_features.get("auth", "").upper().split()
    refused: smtplib.SMTPAuthenticationError | None = None
    con.user, con.password = who, password
    for way in ("PLAIN", "LOGIN"):
        if way not in offered:
            continue
        try:
            con.auth(way, getattr(con, f"auth_{way.lower()}"))
            return
        except smtplib.SMTPAuthenticationError as err:
            refused = err
        except (OSError, smtplib.SMTPException) as err:
            raise refused or err from err
    if refused:
        raise refused
    con.login(who, password)  # something older, or it says that there is no way in


def close_outbox(con: smtplib.SMTP | None) -> None:
    if con:
        with suppress(OSError, smtplib.SMTPException):
            con.quit()


# ---------- What the user reads ----------


def _what(server: Server) -> str:
    return "servernamnen, portarna och internet" if server.kind == "own" else "internet"


def _untrusted(host: str) -> str:
    return f"{host} har inget giltigt certifikat, så jag ansluter inte. Kontrollera servernamnet."


def _refused(server: Server, sending: bool = False) -> str:
    if server.kind == "gmail":
        return "Gmail godtog inte adressen och applösenordet."
    if server.kind == "own":
        way = " för att skicka" if sending else ""
        return f"Mailservern godtog inte användarnamnet och lösenordet{way}."
    if sending:
        return "Microsoft godtog inte att jag skickar från adressen."
    return (
        "Microsoft släppte inte in mig i inkorgen. Kontrollera att adressen är den du loggade in "
        "med, och att IMAP är påslaget på outlook.com: Inställningar, E-post, Vidarebefordran "
        "och IMAP."
    )

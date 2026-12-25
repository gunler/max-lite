"""Sends one answer. Only the button in the app leads here, never the model."""

import re
import smtplib
from datetime import datetime
from email.headerregistry import Address
from email.message import EmailMessage
from email.utils import formatdate, make_msgid

from max_lite import db, mailserver, prompt
from max_lite.mailserver import Key, Problem, Server

MAX_REFERENCES = 20
RE = re.compile(r"(re|sv)\s*:", re.IGNORECASE)


def letter(address: str, name: str, mail: db.Row, text: str) -> EmailMessage:
    """The answer to one mail, with that mail quoted under it. It goes to one address only."""
    made = EmailMessage()
    made["From"] = Address(display_name=name, addr_spec=address)
    made["To"] = mail["answer_to"]
    subject = mail["subject"]
    made["Subject"] = subject if RE.match(subject) else f"Re: {subject}".strip()
    made["Date"] = formatdate(localtime=True)
    # Without a domain it would be the name of this computer.
    made["Message-ID"] = make_msgid(domain=address.rpartition("@")[2])
    if mail["message_id"]:
        made["In-Reply-To"] = mail["message_id"]
        before = [ref for ref in mail["refs"].split() if ref != mail["message_id"]]
        made["References"] = " ".join([*before[-MAX_REFERENCES:], mail["message_id"]])
    sent = prompt.day(datetime.fromtimestamp(mail["sent"]).date())
    quoted = "\n".join(f"> {line}".rstrip() for line in mail["text"].split("\n"))
    who = mail["name"] or mail["address"]
    made.set_content(f"{text.strip()}\n\n{who} skrev {sent}:\n{quoted}\n")
    return made


def send(server: Server, address: str, key: Key, made: EmailMessage) -> None:
    try:
        con = mailserver.open_outbox(server, address, key)
    except Problem as err:
        raise Problem(f"Mailet skickades inte. {err}") from err
    try:
        con.send_message(made)
    except (
        smtplib.SMTPRecipientsRefused,
        smtplib.SMTPSenderRefused,
        smtplib.SMTPDataError,
    ) as err:
        raise Problem(f"Mailet skickades inte: {server.name} sade nej till det.") from err
    except (OSError, smtplib.SMTPException) as err:
        look = "" if server.kind == "own" else f"Titta i Skickat i {server.name} innan du försöker "
        raise Problem(
            "Kontakten bröts medan mailet skickades, så jag vet inte om det kom iväg. "
            + (f"{look}igen." if look else "Fråga mottagaren innan du försöker igen.")
        ) from err
    finally:
        mailserver.close_outbox(con)

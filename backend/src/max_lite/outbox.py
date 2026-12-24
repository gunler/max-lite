"""Sends one answer through Gmail. Only the button in the app leads here, never the model."""

import re
import smtplib
import ssl
from contextlib import suppress
from datetime import datetime
from email.headerregistry import Address
from email.message import EmailMessage
from email.utils import formatdate, make_msgid

import certifi

from max_lite import db, prompt

HOST = "smtp.gmail.com"
PORT = 465
TIMEOUT_S = 30
MAX_REFERENCES = 20
RE = re.compile(r"(re|sv)\s*:", re.IGNORECASE)


class Problem(Exception):
    """Said to the user as it is."""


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


def send(address: str, password: str, made: EmailMessage) -> None:
    safe = ssl.create_default_context(cafile=certifi.where())
    try:
        # The name of this computer is nobody else's business.
        con = smtplib.SMTP_SSL(
            HOST, PORT, local_hostname="localhost", context=safe, timeout=TIMEOUT_S
        )
    except (OSError, smtplib.SMTPException) as err:
        raise Problem("Mailet skickades inte: jag når inte Gmail. Kontrollera internet.") from err
    try:
        try:
            con.login(address, password)
        except smtplib.SMTPAuthenticationError as err:
            raise Problem("Mailet skickades inte: Gmail godtog inte applösenordet.") from err
        except (OSError, smtplib.SMTPException) as err:
            raise Problem("Mailet skickades inte: kontakten med Gmail bröts.") from err
        try:
            con.send_message(made)
        except (
            smtplib.SMTPRecipientsRefused,
            smtplib.SMTPSenderRefused,
            smtplib.SMTPDataError,
        ) as err:
            raise Problem("Mailet skickades inte: Gmail sade nej till det.") from err
        except (OSError, smtplib.SMTPException) as err:
            raise Problem(
                "Kontakten bröts medan mailet skickades, så jag vet inte om det kom iväg. "
                "Titta i Skickat i Gmail innan du försöker igen."
            ) from err
    finally:
        with suppress(OSError, smtplib.SMTPException):
            con.quit()

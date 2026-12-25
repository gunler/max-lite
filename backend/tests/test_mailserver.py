import imaplib
import json
import smtplib
import socketserver
import ssl
import threading
import time

import pytest
from test_mail import ANSWER, Gmail, Smtp, fills, letter, until  # noqa: F401

from max_lite import config, db, mail, mailserver, microsoft

APP = "00001111-aaaa-2222-bbbb-3333cccc4444"
OWN = {"imap": "imap.exempel.se", "smtp": "smtp.exempel.se", "smtp_port": 587, "login": "per"}


class Imap(Gmail):
    def __init__(self):
        super().__init__()
        self.hosts = []
        self.plain = False

    def __call__(self, host, port, ssl_context=None, timeout=None):
        self.hosts.append((host, port))
        if self.down:
            raise self.down
        return self

    def starttls(self, context):
        assert context.check_hostname and not self.logins
        self.plain = True

    def authenticate(self, way, answer):
        self.logins.append((way, answer(b"")))
        if self.refuses:
            assert answer(b"eyJzdGF0dXMiOiI0MDAifQ==") == b""
            raise imaplib.IMAP4.error("AUTHENTICATE failed.")


class Out(Smtp):
    def __init__(self):
        super().__init__()
        self.steps = []

    def __call__(self, host, port, local_hostname, timeout, context=None):
        self.steps.append((host, port))
        self._maybe("connect")
        return self

    def starttls(self, context):
        assert context.check_hostname
        self._maybe("starttls")
        self.steps.append("tls")

    def login(self, address, password):
        self.steps.append("login")
        super().login(address, password)

    def auth(self, way, answer):
        self.steps.append("login")
        self.logins.append((way, answer()))
        self._maybe("login")


@pytest.fixture
def imap(monkeypatch):
    fake = Imap()
    monkeypatch.setattr(imaplib, "IMAP4_SSL", fake)
    return fake


@pytest.fixture
def out(monkeypatch):
    fake = Out()
    monkeypatch.setattr(smtplib, "SMTP", fake)
    monkeypatch.setattr(smtplib, "SMTP_SSL", fake)
    return fake


def connect(client, password="hemligt ord", **server):
    body = {"address": "per@exempel.se", "password": password, "server": OWN | server}
    return client.put("/api/mail/account", json=body)


def test_any_server_can_be_used(client, imap, out, fills):  # noqa: F811
    imap.inbox = {1: letter().as_bytes()}
    assert connect(client).status_code == 200
    box = until(client, lambda b: b["mails"] and b["left"] == 0)
    assert box["account"]["kind"] == "own" and "hemligt" not in json.dumps(box)
    assert set(imap.hosts) == {("imap.exempel.se", 993)}
    assert set(imap.logins) == {("per", "hemligt ord")}  # the space belongs to it
    # Sending is tried at once, without sending anything, and never logs in before TLS.
    assert out.steps == [("smtp.exempel.se", 587), "tls", "login"] and not out.sent
    assert client.post("/api/mail/1/send", json=ANSWER).status_code == 200
    assert len(out.sent) == 1 and out.sent[0]["From"].addresses[0].addr_spec == "per@exempel.se"


def test_no_password_is_sent_without_tls(client, imap, out):
    out.fails["starttls"] = smtplib.SMTPNotSupportedError("no STARTTLS")
    assert connect(client).status_code == 422
    assert not out.logins
    assert client.get("/api/mail").json()["account"] is None
    assert not (config.DATA / mail.SECRET).exists()


def talk(takes, hangs_up):
    """A real server on this computer, which says what it takes. Returns how the login went."""

    class Talk(socketserver.StreamRequestHandler):
        def handle(self):
            self.wfile.write(b"220 hej\r\n")
            tries = 0
            while line := self.rfile.readline().upper():
                if line.startswith(b"EHLO"):
                    self.wfile.write(b"250-hej\r\n250 AUTH LOGIN PLAIN\r\n")
                elif line.startswith(b"AUTH"):
                    tries += 1
                    if tries == 2 and hangs_up:
                        return
                    if line.startswith(b"AUTH LOGIN") and takes == "LOGIN":
                        self.wfile.write(b"334 UGFzc3dvcmQ6\r\n")
                        self.rfile.readline()
                        self.wfile.write(b"235 ja\r\n")
                    else:
                        self.wfile.write(b"535 nej\r\n")

    with socketserver.TCPServer(("127.0.0.1", 0), Talk) as server:
        threading.Thread(target=server.handle_request, daemon=True).start()
        with smtplib.SMTP(*server.server_address, local_hostname="localhost", timeout=5) as con:
            mailserver._log_in(con, "per", "fel")


@pytest.mark.parametrize("hangs_up", [True, False])
def test_a_refused_password_is_not_called_a_lost_connection(hangs_up):
    with pytest.raises(smtplib.SMTPAuthenticationError):
        talk(None, hangs_up)


def test_a_server_that_only_takes_the_other_way_works():
    talk("LOGIN", False)


def test_a_false_certificate_is_refused(client, imap, out):
    imap.down = ssl.SSLCertVerificationError("self-signed")
    res = connect(client)
    assert res.status_code == 422 and "certifikat" in res.json()["detail"]
    assert not imap.logins


@pytest.mark.parametrize(
    "wrong",
    [
        {"imap": "exempel"},
        {"imap": "https://imap.exempel.se"},
        {"smtp": "smtp.exempel.se/x"},
        {"login": "per a"},
        {"login": "per\r\nA1 DELETE INBOX"},
        {"imap_port": 0},
        {"password": "blåbär"},
        {"password": "a\r\nb"},
    ],
)
def test_wrong_details_never_reach_a_server(client, imap, out, wrong):
    assert connect(client, **wrong).status_code == 422
    assert not imap.hosts and not out.steps


@pytest.fixture
def ms(monkeypatch):
    """What Microsoft says, in order. The last one is said again and again."""
    asked, says = [], {"devicecode": [], "token": []}
    says["devicecode"] = [
        {
            "device_code": "DEV",
            "user_code": "ABCD1234",
            "verification_uri": "https://www.microsoft.com/link",
            "interval": 1,
            "expires_in": 900,
        }
    ]

    def ask(what, **data):
        asked.append((what, data))
        said = says[what]
        now = said.pop(0) if len(said) > 1 else said[0]
        if isinstance(now, Exception):
            raise now
        return now

    monkeypatch.setattr(microsoft, "_ask", ask)
    real = mail.asyncio.sleep

    async def soon(_):
        await real(0.01)

    monkeypatch.setattr(mail.asyncio, "sleep", soon)
    microsoft.forget()
    return asked, says


def tokens(number):
    return {"access_token": f"A{number}", "refresh_token": f"R{number}", "expires_in": 3600}


def begin(client, app=APP):
    return client.post("/api/mail/microsoft", json={"address": "per@hotmail.com", "app": app})


PENDING = {"error": "authorization_pending"}


def test_hotmail_logs_in_with_a_code(client, imap, out, fills, ms):  # noqa: F811
    _, says = ms
    says["token"] = [PENDING]
    imap.inbox = {1: letter().as_bytes()}
    assert begin(client).status_code == 200
    box = client.get("/api/mail").json()
    assert box["account"] is None
    assert box["signing"] == {
        "code": "ABCD1234",
        "page": "https://www.microsoft.com/link",
        "problem": "",
    }
    says["token"] = [microsoft.Unreachable("nät"), PENDING, tokens(1)]
    box = until(client, lambda b: b["mails"] and b["left"] == 0)
    assert box["signing"] is None and box["account"]["kind"] == "microsoft"
    assert set(imap.hosts) == {("outlook.office365.com", 993)}
    assert set(imap.logins) == {("XOAUTH2", b"user=per@hotmail.com\x01auth=Bearer A1\x01\x01")}
    kept = json.loads((config.DATA / mail.SECRET).read_text())
    assert kept == {"app": APP, "refresh": "R1"}
    assert client.post("/api/mail/1/send", json=ANSWER).status_code == 200
    assert out.steps == [("smtp-mail.outlook.com", 587), "tls", "login"]
    assert out.logins == [("XOAUTH2", "user=per@hotmail.com\x01auth=Bearer A1\x01\x01")]


def signed_in(client, says):
    says["token"] = [tokens(1)]
    begin(client)
    until(client, lambda b: b["account"] and b["account"]["checked"])


def test_the_key_is_renewed_and_saved(client, imap, fills, ms, monkeypatch):  # noqa: F811
    asked, says = ms
    signed_in(client, says)
    later = time.time() + 3600
    monkeypatch.setattr(microsoft.time, "time", lambda: later)
    says["token"] = [tokens(2)]
    client.post("/api/mail/check")
    assert asked[-1][1]["refresh_token"] == "R1"
    assert b"Bearer A2" in imap.logins[-1][1]
    assert json.loads((config.DATA / mail.SECRET).read_text())["refresh"] == "R2"


def test_a_login_taken_back_at_microsoft_is_explained(client, imap, fills, ms):  # noqa: F811
    _, says = ms
    signed_in(client, says)
    microsoft.forget()
    says["token"] = [{"error": "invalid_grant"}]
    client.post("/api/mail/check")
    assert "loggar in igen" in client.get("/api/mail").json()["account"]["problem"]


@pytest.mark.parametrize("error", ["authorization_declined", "expired_token", "invalid_client"])
def test_a_failed_login_saves_nothing(client, imap, ms, error):
    ms[1]["token"] = [{"error": error}]
    begin(client)
    box = until(client, lambda b: b["signing"]["problem"])
    assert box["signing"]["code"] == "" and box["account"] is None
    assert not imap.logins and not (config.DATA / mail.SECRET).exists()


def test_closed_imap_is_explained(client, imap, ms):
    imap.refuses = True
    ms[1]["token"] = [tokens(1)]
    begin(client)
    box = until(client, lambda b: b["signing"]["problem"])
    assert "IMAP är påslaget" in box["signing"]["problem"]
    assert not (config.DATA / mail.SECRET).exists()


def test_the_login_can_be_stopped(client, imap, ms):
    ms[1]["token"] = [PENDING]
    begin(client)
    client.delete("/api/mail/account")
    assert client.get("/api/mail").json()["signing"] is None
    count = len(ms[0])
    time.sleep(0.05)
    assert len(ms[0]) == count


def test_a_strange_page_is_never_shown(client, ms):
    ms[1]["devicecode"][0]["verification_uri"] = "https://microsoft.com.evil.example/link"
    assert begin(client).status_code == 422
    assert begin(client, app="abc").status_code == 422
    assert client.get("/api/mail").json()["signing"] is None


def test_an_account_from_before_is_still_gmail(client):
    with db.connect() as con:
        con.execute("ALTER TABLE mail_account DROP COLUMN server")
        con.execute("INSERT INTO mail_account (only_row, address) VALUES (1, 'p@x.se')")
    db.init()
    assert mail.account()["kind"] == "gmail"

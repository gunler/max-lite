"""The web server: pages, API and who is let in."""

import asyncio
import hashlib
import io
import json
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import unquote, urlsplit

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, FiniteFloat, field_validator

from max_lite import (
    __version__,
    config,
    db,
    jobs,
    library,
    llm,
    mail,
    mailserver,
    matrix,
    memory,
    microsoft,
    pairing,
    pictures,
    profile,
    reading,
    sandbox,
    server,
    vault,
)
from max_lite.jobs import Jobs
from max_lite.turns import Busy, Turn, Turns

MAX_BODY_BYTES = 1_000_000
OPEN_PATHS = {"/api/health", "/api/pair"}
UPLOADS = {
    "/api/documents": config.MAX_DOCUMENT_BYTES,
    "/api/pictures": config.MAX_PICTURE_BYTES,
}
#: The model's answers are shown as Markdown. Nothing in them may load from elsewhere.
SECURITY_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
        "object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}

turns = Turns()
running = asyncio.Lock()
shelf = library.Library(turns.model)
work = Jobs(turns.model)
mailbox = mail.Mailbox(turns.model)


def doing() -> matrix.Doing:
    """For the face on the LED matrix. The same order as moodFor in frontend/src/mood.ts."""
    if running.locked() and not turns.doing(0):
        return "running", 0
    return turns.doing(matrix.AFTER_S) or ("working" if work.busy else "resting", 0)


face = matrix.Face(doing, llm.health)
GONE = "Mailet finns inte kvar i inkorgen."


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    db.init()
    pictures.clean()
    shelf.start()
    work.start()
    mailbox.start()
    face.start()
    yield
    await face.stop()
    await mailbox.stop()
    await work.stop()
    await shelf.stop()
    await turns.stop_all()


app = FastAPI(title="MAX Lite", version=__version__, lifespan=lifespan, docs_url=None,
              redoc_url=None, openapi_url=None)  # fmt: skip


@app.middleware("http")
async def guard(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    response = _refusal(request) or await call_next(request)
    for name, value in SECURITY_HEADERS.items():
        response.headers.setdefault(name, value)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


def _refusal(request: Request) -> Response | None:
    path = request.url.path
    if not path.startswith("/api/"):
        return None
    if request.method not in ("GET", "HEAD"):
        # Another site, or another service on this machine, must not act as the user.
        origin = request.headers.get("origin")
        if origin and urlsplit(origin).netloc != request.headers.get("host"):
            return JSONResponse({"detail": "Fel ursprung."}, 403)
    if request.method in ("POST", "PUT"):
        # Checked before the body is read, since pairing is open to everyone.
        length = request.headers.get("content-length", "")
        if "transfer-encoding" in request.headers or int(length or 0) > UPLOADS.get(
            path, MAX_BODY_BYTES
        ):
            return JSONResponse({"detail": "Det var för mycket på en gång."}, 413)
    if path in OPEN_PATHS:
        return None
    device = pairing.device_for(request.cookies.get(pairing.COOKIE))
    if device is None:
        return JSONResponse({"detail": "Enheten är inte kopplad."}, 401)
    request.state.device = device
    return None


class PairBody(BaseModel):
    code: str = Field(max_length=40)
    name: str = Field(default="", max_length=60)


class AskBody(BaseModel):
    text: str = Field(min_length=1, max_length=config.MAX_QUESTION_CHARS)
    think: bool = False
    conversation_id: str | None = None
    pictures: list[str] = Field(default=[], max_length=config.MAX_PICTURES)
    document_id: str | None = None
    #: The mail that the question is about, when one is shown at the box.
    mail_uid: int | None = None
    #: Search the web first. The only thing that sends anything out of the house.
    web: bool = False
    #: Later, after some thinking, while the chat goes on. With `web` it is a report.
    background: bool = False


class Code(BaseModel):
    code: str = Field(min_length=1, max_length=100_000)


class ProfileBody(BaseModel):
    name: str = Field(max_length=24)
    accent: str = Field(pattern=r"^#[0-9a-f]{6}$")
    accessory: profile.Accessory
    tone: profile.Tone

    @field_validator("name")
    @classmethod
    def one_line(cls, name: str) -> str:
        name = " ".join(name.split())
        if not name:
            raise ValueError("empty")
        return name


class ServerBody(BaseModel):
    imap: str = Field(max_length=253)
    imap_port: int = Field(993, ge=1, le=65_535)
    smtp: str = Field(max_length=253)
    smtp_port: int = Field(465, ge=1, le=65_535)
    login: str = Field("", max_length=200)


class MailBody(BaseModel):
    address: str = Field(max_length=200)
    password: str = Field(max_length=200)
    server: ServerBody | None = None  # without it, Gmail


class MicrosoftBody(BaseModel):
    address: str = Field(max_length=200)
    app: str = Field("", max_length=100)


class MailChange(BaseModel):
    done: bool = False
    remind: FiniteFloat | None = None
    draft: str = Field("", max_length=mail.MAX_ANSWER)


class DraftBody(BaseModel):
    wish: str = Field("", max_length=1_000)
    name: str = Field("", max_length=100)


class SendBody(BaseModel):
    to: str = Field(max_length=200)
    name: str = Field("", max_length=100)
    text: str = Field(max_length=mail.MAX_ANSWER)


class MemoryBody(BaseModel):
    text: str = Field(max_length=2_000)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "version": __version__}


@app.post("/api/pair")
def pair(body: PairBody) -> Response:
    try:
        token = pairing.pair(body.code, body.name)
    except pairing.TooManyAttempts:
        raise HTTPException(429, "För många försök. Vänta tio minuter.") from None
    if token is None:
        raise HTTPException(403, "Koden är fel eller för gammal.")
    response = JSONResponse({"ok": True})
    # Not "secure": the first version runs over plain http on the local network.
    response.set_cookie(
        pairing.COOKIE, token, max_age=pairing.COOKIE_AGE_S, httponly=True, samesite="strict"
    )
    return response


@app.get("/api/status")
async def status() -> dict[str, str | bool]:
    return {
        "model": await llm.health(),
        "version": __version__,
        "sandbox": sandbox.available(),
    }


class AddressBody(BaseModel):
    url: str = Field(min_length=1, max_length=300)
    #: None: the one that is saved.
    key: str | None = Field(None, max_length=500, pattern=r"^[\x21-\x7e]*$")

    @field_validator("url")
    @classmethod
    def whole(cls, url: str) -> str:
        return url.strip()


class ServerChoice(AddressBody):
    model: str = Field(min_length=1, max_length=300)
    search_model: str = Field("", max_length=300)


def _server(body: AddressBody) -> tuple[str, str]:
    try:
        url = server.address(body.url)
    except server.Wrong as err:
        raise HTTPException(400, str(err)) from err
    if not url:
        raise HTTPException(400, "Skriv adressen till servern.")
    return url, server.key_for(url, body.key)


@app.get("/api/server")
def get_server() -> dict[str, str | bool]:
    """Never the key, only that there is one."""
    now = server.get()
    return {
        "url": now.url,
        "has_key": bool(now.key),
        "model": now.model if now.url else "",
        "search_model": now.search_model if now.url else "",
    }


@app.post("/api/server/models")
async def server_models(body: AddressBody) -> list[str]:
    try:
        return await llm.models(*_server(body))
    except llm.ModelError as err:
        raise HTTPException(502, str(err)) from err


@app.put("/api/server")
async def put_server(body: ServerChoice) -> dict[str, str | bool]:
    chosen = server.Server(*_server(body), body.model, body.search_model)
    try:
        if chosen.model not in await llm.models(chosen.url, chosen.key):
            raise HTTPException(400, "Modellen finns inte på servern.")
    except llm.ModelError as err:
        raise HTTPException(502, str(err)) from err
    if chosen.search_model:
        try:
            await llm.embed(["prov"], chosen)
        except llm.ModelError as err:
            raise HTTPException(
                400, f"{chosen.search_model} går inte att söka med. Välj en annan sökmodell."
            ) from err
    server.save(chosen)
    shelf.renew()
    return get_server()


@app.get("/api/devices")
def devices(request: Request) -> list[db.Row]:
    mine = request.state.device["id"]
    return [{**d, "current": d["id"] == mine} for d in pairing.list_devices()]


@app.post("/api/devices/code")
def device_code() -> dict[str, str | int]:
    return {"code": pairing.new_code(), "minutes": pairing.CODE_AGE_S // 60}


@app.delete("/api/devices/{device_id}")
def remove_device(device_id: str) -> dict[str, bool]:
    if not pairing.remove_device(device_id):
        raise HTTPException(404, "Enheten finns inte.")
    return {"ok": True}


@app.get("/api/profile")
def get_profile() -> db.Row:
    return profile.get()


@app.put("/api/profile")
def put_profile(body: ProfileBody) -> db.Row:
    return profile.save(body.name, body.accent, body.accessory, body.tone)


@app.get("/api/memories")
def memories() -> list[db.Row]:
    return memory.list_all()


@app.post("/api/memories")
def add_memory(body: MemoryBody) -> db.Row:
    try:
        return memory.add(body.text)[0]
    except memory.Refused as err:
        raise HTTPException(409, str(err)) from None


@app.put("/api/memories/{memory_id}")
def change_memory(memory_id: str, body: MemoryBody) -> db.Row:
    try:
        row = memory.change(memory_id, body.text)
    except memory.Refused as err:
        raise HTTPException(409, str(err)) from None
    if row is None:
        raise HTTPException(404, "Minnet finns inte längre.")
    return row


@app.delete("/api/memories/{memory_id}")
def remove_memory(memory_id: str) -> dict[str, bool]:
    if not memory.remove(memory_id):
        raise HTTPException(404, "Minnet finns inte längre.")
    return {"ok": True}


@app.delete("/api/memories")
def remove_memories() -> dict[str, bool]:
    memory.remove_all()
    return {"ok": True}


@app.get("/api/documents")
def documents() -> list[db.Row]:
    return library.list_all()


@app.post("/api/documents")
async def add_document(request: Request) -> db.Row:
    name = " ".join(unquote(request.headers.get("x-file-name", "")).split())[-150:]
    kind = Path(name).suffix.lower()
    if kind not in reading.KINDS:
        raise HTTPException(415, "Biblioteket tar PDF, Word (.docx), text och Markdown.")
    upload = config.DATA / f"{uuid.uuid4().hex}.del"
    digest = hashlib.sha256()
    try:
        # With a password nothing readable may touch the stick, so it waits in memory.
        with io.BytesIO() if vault.is_protected() else upload.open("wb") as out:
            async for part in request.stream():
                digest.update(part)
                out.write(part)
            if not out.tell():
                raise HTTPException(422, "Filen är tom.")
            if isinstance(out, io.BytesIO):
                await run_in_threadpool(vault.write, upload, out.getvalue())
        return shelf.add(name, kind, digest.hexdigest(), upload)
    finally:
        upload.unlink(missing_ok=True)


@app.delete("/api/documents/{document_id}")
def remove_document(document_id: str) -> dict[str, bool]:
    if not library.remove(document_id):
        raise HTTPException(404, "Dokumentet finns inte längre.")
    return {"ok": True}


@app.post("/api/documents/{document_id}/retry")
async def retry_document(document_id: str) -> db.Row:
    if _document(document_id)["state"] == "error":
        shelf.retry(document_id)
    return _document(document_id)


@app.post("/api/documents/{document_id}/summary")
async def summarize(document_id: str) -> db.Row:
    """All of the document, however long. The answer to a question only reads the best passages."""
    document = _document(document_id)
    if document["state"] != "ready":
        raise HTTPException(409, "Dokumentet är inte läst än.")
    for job in jobs.list_all():
        if (
            job["document_id"] == document_id
            and job["kind"] == "summary"
            and job["state"] != "done"
        ):
            return job
    _room_for_job()
    title = f"Sammanfattning av {document['name']}"
    row = db.create_conversation(title)
    return work.add(
        "summary", title, row["id"], f"Sammanfatta hela {document['name']}", document_id
    )[0]


@app.get("/api/mail")
def inbox() -> dict[str, object]:
    mails = mail.list_all()
    left = sum(not m["sorted"] and m["uid"] not in mailbox.odd for m in mails)
    return {
        "account": mail.account(),
        "mails": mails,
        "left": left,
        "signing": mailbox.signing,
        "needs_app": not microsoft.APP,
    }


@app.put("/api/mail/account")
async def connect_mail(body: MailBody) -> dict[str, bool]:
    try:
        server = mailserver.own(**body.server.model_dump()) if body.server else mailserver.GMAIL
        await mailbox.connect(body.address, body.password, server)
    except mail.Problem as err:
        raise HTTPException(422, str(err)) from err
    return {"ok": True}


@app.post("/api/mail/microsoft")
async def connect_microsoft(body: MicrosoftBody) -> dict[str, bool]:
    try:
        await mailbox.connect_microsoft(body.address, body.app)
    except mail.Problem as err:
        raise HTTPException(422, str(err)) from err
    return {"ok": True}


@app.delete("/api/mail/account")
async def disconnect_mail() -> dict[str, bool]:
    await mailbox.disconnect()
    return {"ok": True}


@app.post("/api/mail/check")
async def check_mail() -> dict[str, bool]:
    await mailbox.check()
    return {"ok": True}


@app.get("/api/mail/{uid}")
def read_mail(uid: int) -> db.Row:
    if found := mail.get(uid):
        return found
    raise HTTPException(404, GONE)


@app.patch("/api/mail/{uid}")
def change_mail(uid: int, body: MailChange) -> dict[str, bool]:
    try:
        if not mail.change(uid, body.model_dump(exclude_unset=True)):
            raise HTTPException(404, GONE)
    except mail.Problem as err:
        raise HTTPException(422, str(err)) from err
    return {"ok": True}


@app.post("/api/mail/{uid}/draft")
async def draft_answer(uid: int, body: DraftBody) -> dict[str, str]:
    try:
        return {"text": await mailbox.draft(uid, body.wish, body.name)}
    except mail.Gone as err:
        raise HTTPException(404, GONE) from err
    except (mail.Problem, llm.ModelError) as err:
        raise HTTPException(503, str(err)) from err


@app.post("/api/mail/{uid}/send")
async def send_answer(uid: int, body: SendBody) -> dict[str, bool]:
    try:
        await mailbox.send(uid, body.to, body.name, body.text)
    except mail.Gone as err:
        raise HTTPException(404, GONE) from err
    except mail.Problem as err:
        raise HTTPException(422, str(err)) from err
    return {"ok": True}


@app.get("/api/jobs")
def list_jobs() -> list[db.Row]:
    return jobs.list_all()


@app.post("/api/jobs/{job_id}/retry")
async def retry_job(job_id: str) -> db.Row:
    work.retry(job_id)
    if job := jobs.get(job_id):
        return job
    raise HTTPException(404, "Jobbet finns inte längre.")


@app.delete("/api/jobs/{job_id}")
async def remove_job(job_id: str) -> dict[str, bool]:
    """Stops it, or takes a finished one off the list. Its answer stays in the conversation."""
    if not await work.remove(job_id):
        raise HTTPException(404, "Jobbet finns inte längre.")
    return {"ok": True}


def _room_for_job() -> None:
    if sum(job["state"] != "done" for job in jobs.list_all()) >= jobs.MAX_WAITING:
        raise HTTPException(409, "Kön är full. Vänta tills något jobb är klart.")


@app.post("/api/pictures")
async def add_picture(request: Request) -> dict[str, str]:
    raw = await request.body()
    try:
        return {"id": await run_in_threadpool(pictures.save, raw)}
    except pictures.BadPicture as err:
        raise HTTPException(415, str(err)) from None


@app.get("/api/pictures/{picture_id}")
def picture(picture_id: str) -> Response:
    if not pictures.exists(picture_id):
        raise HTTPException(404, "Bilden finns inte längre.")
    return Response(pictures.read(picture_id), media_type="image/jpeg")


@app.get("/api/conversations")
def conversations(q: str = "") -> list[db.Row]:
    return db.list_conversations(q)


@app.get("/api/conversations/{conversation_id}")
async def conversation(conversation_id: str) -> db.Row:
    row = _conversation(conversation_id)
    # No await between the two: a turn that ends in between would show up in neither.
    turn = turns.active_in(conversation_id)
    return {**row, "messages": db.list_messages(conversation_id), "turn": turn.id if turn else None}


@app.delete("/api/conversations/{conversation_id}")
async def delete_conversation(conversation_id: str) -> dict[str, bool]:
    _conversation(conversation_id)
    if turn := turns.active_in(conversation_id):
        await turns.stop(turn)
    await work.leave(conversation_id)
    db.delete_conversation(conversation_id)
    pictures.clean()
    return {"ok": True}


@app.post("/api/ask")
async def ask(body: AskBody) -> db.Row:
    text = body.text.strip()
    if not text:
        raise HTTPException(422, "Frågan är tom.")
    if len(set(body.pictures)) < len(body.pictures) or not pictures.unused(body.pictures):
        raise HTTPException(404, "Bilden finns inte längre. Lägg till den igen.")
    if body.document_id and _document(body.document_id)["state"] != "ready":
        raise HTTPException(409, "Dokumentet är inte läst än.")
    if body.web and body.document_id:
        raise HTTPException(422, "Webb går inte ihop med ett valt dokument.")
    if body.web and body.background and body.pictures:
        raise HTTPException(422, "En djupsökning kan inte utgå från en bild.")
    if body.conversation_id:
        row = _conversation(body.conversation_id)
        if jobs.active_in(row["id"]):
            raise HTTPException(
                409, "Det här samtalet väntar på ett jobb. Starta ett nytt så länge."
            )
    else:
        row = None
    if body.background:
        _room_for_job()
        if row and turns.active_in(row["id"]):
            raise HTTPException(409, "Vänta tills svaret är klart.")
        row = row or db.create_conversation(title_for(text))
        job, message = work.add(
            "research" if body.web else "question",
            title_for(text), row["id"], text, body.document_id, body.pictures,
        )  # fmt: skip
        return {"conversation": row, "message": message, "turn": None, "job": job}
    row = row or db.create_conversation(title_for(text))
    try:
        turn, message = turns.start(
            row["id"], text, body.think, body.pictures, body.document_id, body.web, body.mail_uid
        )
    except Busy:
        raise HTTPException(409, "Vänta tills svaret är klart.") from None
    return {"conversation": row, "message": message, "turn": turn.id, "job": None}


@app.post("/api/messages/{message_id}/runs")
async def run_code(message_id: int, body: Code) -> db.Row:
    """Runs code from an answer. Every call is a yes from the user."""
    message = db.get_message(message_id)
    if message is None or message["role"] != "assistant":
        raise HTTPException(404, "Svaret finns inte längre.")
    if not sandbox.in_message(body.code, message["content"]):
        raise HTTPException(422, "Koden står inte i svaret.")
    if running.locked():
        raise HTTPException(409, "Något annat körs just nu. Vänta tills det är klart.")
    async with running:
        try:
            result = await sandbox.run(body.code)
        except sandbox.Unavailable as err:
            raise HTTPException(503, str(err)) from None
    if db.get_message(message_id) is None:
        raise HTTPException(404, "Svaret finns inte längre.")
    return sandbox.save(message_id, body.code, result)


@app.get("/api/turns/{turn_id}/events")
async def events(request: Request, turn_id: str, start: int = 0) -> StreamingResponse:
    turn = _turn(turn_id)
    # The browser reconnects by itself and says what it saw last.
    last = request.headers.get("last-event-id", "")
    if last.isdecimal():
        start = int(last) + 1

    async def lines() -> AsyncIterator[str]:
        async for number, event in turn.follow(start):
            yield f"id: {number}\ndata: {json.dumps(event, ensure_ascii=False)}\n\n"

    return StreamingResponse(lines(), media_type="text/event-stream")


@app.post("/api/turns/{turn_id}/stop")
async def stop(turn_id: str) -> dict[str, bool]:
    await turns.stop(_turn(turn_id))
    return {"ok": True}


def title_for(text: str) -> str:
    line = " ".join(text.splitlines()[0].split())
    return line if len(line) <= 60 else f"{line[:59].rstrip()}…"


def _conversation(conversation_id: str) -> db.Row:
    row = db.get_conversation(conversation_id)
    if row is None:
        raise HTTPException(404, "Samtalet finns inte.")
    return row


def _document(document_id: str) -> db.Row:
    row = library.get(document_id)
    if row is None:
        raise HTTPException(404, "Dokumentet finns inte längre.")
    return row


def _turn(turn_id: str) -> Turn:
    turn = turns.get(turn_id)
    if turn is None:
        raise HTTPException(404, "Svaret finns inte längre.")
    return turn


@app.get("/")
def page() -> Response:
    index = config.WEB / "index.html"
    if not index.is_file():
        return Response("Gränssnittet är inte byggt.", 503, media_type="text/plain; charset=utf-8")
    # The page names its assets by content, so only the page itself can be stale.
    return FileResponse(index, headers={"Cache-Control": "no-cache"})


if config.WEB.is_dir():
    app.mount("/", StaticFiles(directory=config.WEB), name="web")

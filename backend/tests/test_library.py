"""Documents and pictures, from upload to answer."""

import asyncio
import io
import time
import zipfile
import zlib
from datetime import date
from urllib.parse import quote

import pytest
from PIL import Image, ImageDraw

from max_lite import config, db, library, llm, pictures, profile, prompt, reading, sources
from max_lite.reading import Page


@pytest.fixture(autouse=True)
def model(monkeypatch) -> dict:
    """Vectors that are near when the texts share words, and a page that says what we want."""
    state = {"page": "Inskannad text om segling", "embed": None}

    async def embed(texts):
        if state["embed"]:
            raise state["embed"]
        vectors = []
        for text in texts:
            vector = [0.0] * 256
            for word in library.words(text.split("text: ")[-1].split("query: ")[-1]):
                vector[zlib.crc32(word.encode()) % 256] += 1
            vectors.append(vector if any(vector) else [1e-3] * 256)
        return vectors

    async def transcribe(picture):
        assert picture.startswith("data:image/jpeg;base64,")
        return state["page"]

    monkeypatch.setattr(llm, "embed", embed)
    monkeypatch.setattr(llm, "transcribe", transcribe)
    monkeypatch.setattr(config, "MIN_LIKENESS", 0.2)
    return state


def upload(client, name: str, content: bytes, wait: bool = True) -> dict:
    res = client.post("/api/documents", content=content, headers={"x-file-name": quote(name)})
    assert res.status_code == 200, res.text
    document = res.json()
    for _ in range(200):
        document = next(d for d in client.get("/api/documents").json() if d["id"] == document["id"])
        if not wait or document["state"] in ("ready", "error"):
            break
        time.sleep(0.02)
    return document


def ask(client, text="Hej", **more) -> dict:
    res = client.post("/api/ask", json={"text": text, **more})
    assert res.status_code == 200, res.text
    return res.json()


def text_pdf(*pages: str) -> bytes:
    objects = ["<</Type/Catalog/Pages 2 0 R>>", ""]
    kids = []
    for text in pages:
        stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET"
        objects.append(f"<</Length {len(stream)}>>stream\n{stream}\nendstream")
        objects.append(
            f"<</Type/Page/Parent 2 0 R/MediaBox[0 0 595 842]/Contents {len(objects)} 0 R"
            "/Resources<</Font<</F1<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>>>>>>>"
        )
        kids.append(f"{len(objects)} 0 R")
    objects[1] = f"<</Type/Pages/Count {len(kids)}/Kids[{' '.join(kids)}]>>"
    body = "%PDF-1.4\n"
    places = []
    for number, content in enumerate(objects, 1):
        places.append(len(body))
        body += f"{number} 0 obj{content}endobj\n"
    table = "".join(f"{at:010d} 00000 n \n" for at in places)
    size = len(objects) + 1
    return (
        f"{body}xref\n0 {size}\n0000000000 65535 f \n{table}"
        f"trailer<</Size {size}/Root 1 0 R>>\nstartxref\n{len(body)}\n%%EOF"
    ).encode("latin-1")


def docx(body: str) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        archive.writestr(
            "word/document.xml",
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            f"<w:body>{body}</w:body></w:document>",
        )
    return out.getvalue()


def picture(kind="PNG", size=(80, 40), **more) -> bytes:
    image = Image.new("RGB", size, "white")
    ImageDraw.Draw(image).rectangle((5, 5, 30, 30), fill="black")
    out = io.BytesIO()
    image.save(out, kind, **more)
    return out.getvalue()


def test_a_document_is_read_and_answers_show_where_it_says_so(client, says, follow):
    asked = says("Du får låna dem i högst fjorton dagar, för då lånas de ut.")
    text = "# Lån\nBärbara datorer lånas ut i fjorton dagar.\n# Kaffe\nBryggaren stängs klockan 16."
    document = upload(client, "Rutiner åäö.md", text.encode())
    assert (document["state"], document["name"]) == ("ready", "Rutiner åäö.md")
    turn = ask(client, "Hur länge får jag låna bärbara datorer?")
    events = follow(turn["turn"])
    states = [e["value"] for e in events if e["type"] == "state"]
    assert states == ["thinking", "searching", "thinking", "writing"]
    question = asked[0][0][-1]["content"]
    assert "Ur Rutiner åäö.md, Lån:\nBärbara datorer" in question
    source = events[-1]["message"]["sources"][0]
    assert source["heading"] == "Lån" and "fjorton" in source["text"]
    # The passages are not part of the conversation, and the sources outlive the document.
    assert client.delete(f"/api/documents/{document['id']}").status_code == 200
    saved = client.get(f"/api/conversations/{turn['conversation']['id']}").json()["messages"]
    assert saved[0]["content"] == "Hur länge får jag låna bärbara datorer?"
    assert saved[1]["sources"] == [source]
    assert not list((config.DATA / "dokument").iterdir())
    follow(ask(client, "Hur länge får jag låna bärbara datorer?")["turn"])
    assert "Utdrag" not in asked[1][0][-1]["content"]


def test_other_questions_are_left_alone(client, says, follow):
    asked = says("Hej")
    upload(client, "a.txt", b"Bryggaren rengors varje fredag.")
    end = follow(ask(client, "Skriv en dikt om havet")["turn"])[-1]
    assert asked[0][0][-1]["content"] == "Skriv en dikt om havet"
    assert end["message"]["sources"] == []


def test_a_chosen_document_is_always_used(client, says, follow, monkeypatch):
    asked = says("Kort sagt")
    document = upload(client, "a.txt", b"Forsta stycket.\nAndra stycket.")
    follow(ask(client, "Sammanfatta", document_id=document["id"])["turn"])
    assert "Andra stycket." in asked[0][0][-1]["content"]
    monkeypatch.setattr(config, "WHOLE_DOCUMENT_CHARS", 5)
    follow(ask(client, "Xyz", document_id=document["id"])["turn"])
    assert "Forsta stycket." in asked[1][0][-1]["content"]
    assert client.post("/api/ask", json={"text": "a", "document_id": "x"}).status_code == 404


def test_a_code_is_found_however_little_it_means(client, says, follow, monkeypatch):
    asked = says("Svar")
    upload(client, "a.txt", b"PRN-204 star i korridoren.")
    monkeypatch.setattr(config, "MIN_LIKENESS", 5)
    follow(ask(client, "Vad vet vi om PRN-204?")["turn"])
    follow(ask(client, "Vad finns i korridoren?")["turn"])
    follow(ask(client, "Star PRN i korridoren?")["turn"])
    assert "korridoren." in asked[0][0][-1]["content"]
    assert "Appen letade" in asked[2][0][-1]["content"], "most of the words are there"
    assert asked[1][0][-1]["content"] == "Vad finns i korridoren?"


def test_sources_come_from_what_the_answer_says():
    def passage(name, text):
        return {"id": 1, "name": name, "page": None, "heading": "", "text": text}

    table = passage("inv.txt", "LAB-03 | 64 GB | B204")
    loan = passage("lan.md", "Bärbara datorer får lånas hem i högst fjorton dagar mot kvittens.")
    both = [loan, table]
    names = lambda *args: [s["name"] for s in sources.of(*args)]  # noqa: E731
    assert names("LAB-03", both) == ["inv.txt"]
    assert names("Du får låna en bärbar i högst fjorton dagar mot kvittens.", both) == ["lan.md"]
    assert names("17 gånger 6 är 102.", both) == []
    # Saying the question back is no sign that the passage was used.
    question = "Hur många LAB-03 med 64 GB?"
    assert names("Jag vet inte hur många LAB-03 med 64 GB.", both, question) == []


def test_follow_up_questions_search_with_the_one_before(client, says, follow):
    asked = says("Svar")
    upload(client, "a.txt", "Bärbara datorer lånas ut i fjorton dagar.".encode())
    first = ask(client, "Får jag låna bärbara datorer?")
    follow(first["turn"])
    follow(ask(client, "Och hur länge?", conversation_id=first["conversation"]["id"])["turn"])
    assert "fjorton" in asked[1][0][-1]["content"]


@pytest.mark.parametrize(
    ("asked", "sought"),
    [
        (["Får jag låna datorn?", "Vad händer om jag tappar den i golvet på vägen hem?"], 2),
        (["Får jag låna datorn?", "Och hur länge?"], 2),
        (["Får jag låna datorn?", "Hur länge?", "Berätta mer om det"], 3),
        (["Får jag låna datorn?", "Och hur länge?", "Berätta mer om det"], 3),
        (["Får jag låna datorn?", "Vad är 17 gånger 6?"], 1),
        (["Får jag låna datorn?", "Tack, det var bra!"], 1),
        (["Berätta om det"], 1),
    ],
)
def test_what_a_follow_up_question_looks_for(asked, sought):
    messages = [{"role": "user", "content": text} for text in asked]
    assert library.query(messages) == " ".join(asked[-sought:])


def test_words_are_enough_when_the_search_model_is_down(client, says, follow, model):
    asked = says("Svar")
    upload(client, "a.txt", b"Felkod 0x8007000E betyder minnesbrist.")
    model["embed"] = llm.ModelError("Nere.")
    follow(ask(client, "Vad betyder 0x8007000E?")["turn"])
    assert "minnesbrist" in asked[0][0][-1]["content"]


def test_pdf_with_text_and_scanned_pages(client, says, follow):
    pages = reading.read(_file(text_pdf("Sidan handlar om larm och nycklar.", "")), ".pdf")
    assert [(p.number, p.scanned) for p in pages] == [(1, False), (2, True)]
    assert "larm" in pages[0].text
    document = upload(client, "skannad.pdf", picture("PDF", (600, 800)))
    assert (document["state"], document["done"], document["total"]) == ("ready", 1, 1)
    asked = says("Inskannad text om segling")
    end = follow(ask(client, "Vad gäller för segling?")["turn"])[-1]
    assert "Inskannad text om segling" in asked[0][0][-1]["content"]
    assert end["message"]["sources"][0]["page"] == 1


def _file(content: bytes):
    path = config.DATA / "prov"
    path.write_bytes(content)
    return path


def test_word():
    def p(text, style=""):
        return f'<w:p><w:pPr><w:pStyle w:val="{style}"/></w:pPr><w:r><w:t>{text}</w:t></w:r></w:p>'

    cell = lambda text: f"<w:tc>{p(text)}</w:tc>"  # noqa: E731
    body = p("Lån", "Rubrik1") + p("Text") + f"<w:tbl><w:tr>{cell('A')}{cell('B')}</w:tr></w:tbl>"
    assert reading.read(_file(docx(body)), ".docx")[0].text == "# Lån\n\nText\n\nA | B"


@pytest.mark.parametrize(
    ("name", "content", "words"),
    [
        ("a.pdf", b"inte en pdf", "skadad"),
        ("a.docx", b"inte en zip", "skadad"),
        ("a.txt", b"  \n ", "ingen text"),
    ],
)
def test_broken_documents_say_why(client, name, content, words):
    document = upload(client, name, content)
    assert document["state"] == "error" and words in document["problem"]


def test_a_document_can_be_tried_again(client, model):
    model["embed"] = llm.ModelError("Sökmodellen svarar inte.")
    document = upload(client, "a.txt", b"Text om batar")
    assert document["problem"] == "Sökmodellen svarar inte."
    model["embed"] = None
    client.post(f"/api/documents/{document['id']}/retry")
    assert upload(client, "a.txt", b"Text om batar")["state"] == "ready", "the same file again"
    assert len(client.get("/api/documents").json()) == 1


def test_uploads_that_are_refused(client, stranger, monkeypatch):
    def send(name, content=b"x"):
        return client.post("/api/documents", content=content, headers={"x-file-name": name})

    assert send("a.exe").status_code == 415
    assert send("a.txt", b"").status_code == 422
    assert client.post("/api/pictures", content=b"inte en bild").status_code == 415
    assert send("a.txt", b"x" * 2_000_000).status_code == 200, "larger than other requests"
    assert client.post("/api/ask", content=b"x" * 2_000_000).status_code == 413
    client.cookies.clear()
    assert send("a.txt").status_code == 401
    assert client.post("/api/pictures", content=picture()).status_code == 401
    assert not list(config.DATA.glob("*.del"))


def test_a_new_search_model_gives_old_documents_new_vectors(client, says, follow, monkeypatch):
    asked = says("Svar")
    upload(client, "a.txt", "Bärbara datorer lånas ut i fjorton dagar.".encode())
    with db.connect() as con:  # as 0.3.1 left it: other vectors, and no name
        con.execute("ALTER TABLE documents DROP COLUMN search_model")
        con.execute("UPDATE passages SET vector = ?", (b"\0" * 768 * 4,))
    db.init()
    question = "Hur länge får jag låna bärbara datorer?"
    follow(ask(client, question)["turn"])  # the words are enough until then
    assert "fjorton" in asked[0][0][-1]["content"]

    async def read_again(*_):
        raise AssertionError("no page should be read again")

    monkeypatch.setattr(llm, "transcribe", read_again)
    asyncio.run(library._renew_vectors())
    with db.connect() as con:
        assert con.execute("SELECT search_model FROM documents").fetchone() == {
            "search_model": config.SEARCH_MODEL
        }
        assert len(con.execute("SELECT vector FROM passages").fetchone()["vector"]) == 256 * 4
    follow(ask(client, question)["turn"])
    assert "fjorton" in asked[1][0][-1]["content"]


def test_splitting():
    long = "En mening om båtar. " * 200
    passages = reading.split([Page(f"# Ett\n{long}\n## Två\nKort."), Page("Sista", 2)])
    assert all(len(p.text) <= config.PASSAGE_CHARS + 50 for p in passages)
    assert passages[0].heading == "Ett" and passages[-2].heading == "Två"
    assert (passages[-1].text, passages[-1].page) == ("Sista", 2)
    joined = " ".join(p.text for p in passages if p.heading == "Ett")
    assert joined.split() == long.split()


def test_a_picture_is_shown_to_the_model_and_kept(client, says, follow):
    asked = says("En svart ruta")
    picture_id = client.post("/api/pictures", content=picture()).json()["id"]
    turn = ask(client, "Vad är det här?", pictures=[picture_id])
    assert turn["message"]["pictures"] == [picture_id]
    assert "looking" in [e.get("value") for e in follow(turn["turn"])]
    shown, text = asked[0][0][-1]["content"]
    assert shown["image_url"]["url"].startswith("data:image/jpeg;base64,")
    assert text["text"] == f"Vad är det här?{prompt.LOOK}"
    # Later questions in the conversation still have it.
    follow(ask(client, "Vilken färg?", conversation_id=turn["conversation"]["id"])["turn"])
    assert asked[1][0][1]["content"][0]["type"] == "image_url"
    res = client.get(f"/api/pictures/{picture_id}")
    assert res.headers["content-type"] == "image/jpeg"
    # Sent once only, and gone with the conversation.
    again = {"text": "a", "pictures": [picture_id]}
    assert client.post("/api/ask", json=again).status_code == 404
    client.delete(f"/api/conversations/{turn['conversation']['id']}")
    assert client.get(f"/api/pictures/{picture_id}").status_code == 404
    assert not pictures.path(picture_id).exists()


def test_pictures_are_turned_upright_and_made_smaller(client):
    exif = Image.Exif()
    exif[0x0112] = 6  # taken with the phone on its side
    raw = picture("JPEG", (4000, 2000), exif=exif)
    picture_id = client.post("/api/pictures", content=raw).json()["id"]
    with Image.open(pictures.path(picture_id)) as image:
        assert image.size == (800, 1600)


def test_only_the_newest_pictures_are_sent():
    ids = [pictures.save(picture()) for _ in range(6)]
    rows = []
    for number, one in enumerate(ids):
        rows.append({"role": "user", "content": str(number), "pictures": [one]})
        rows.append({"role": "assistant", "content": "ok", "pictures": []})
    built = prompt.build(rows[:-1], date(2026, 12, 22), profile.get(), [])
    assert [isinstance(m["content"], list) for m in built if m["role"] == "user"] == [
        False, False, True, True, True, True,
    ]  # fmt: skip

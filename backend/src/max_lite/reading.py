"""Gets the text out of files: PDF, Word, plain text and Markdown."""

import io
import re
import zipfile
from dataclasses import dataclass
from pathlib import Path
from threading import Lock
from xml.etree import ElementTree

from max_lite import config, pictures

KINDS = (".pdf", ".docx", ".txt", ".md")
#: A page with less text than this is seen as a scanned picture.
MIN_PAGE_CHARS = 25
MAX_XML_BYTES = 60_000_000
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"

_pdfium = Lock()  # it cannot do two things at once


class Unreadable(Exception):
    """Why, in Swedish."""


@dataclass(slots=True)
class Page:
    text: str
    #: Only PDF files have page numbers.
    number: int | None = None
    #: The page has no text of its own and must be read as a picture.
    scanned: bool = False


Source = Path | io.BytesIO


@dataclass(frozen=True, slots=True)
class Passage:
    text: str
    heading: str
    page: int | None


def read(path: Source, kind: str) -> list[Page]:
    if kind == ".pdf":
        return _pdf(path)
    if kind == ".docx":
        return [Page(_docx(path))]
    raw = path.read_bytes() if isinstance(path, Path) else path.getvalue()
    try:
        return [Page(raw.decode("utf-8-sig"))]
    except UnicodeDecodeError:
        return [Page(raw.decode("cp1252", errors="replace"))]


def _pdf(path: Source) -> list[Page]:
    import pypdfium2 as pdfium  # not in the Android app, see scripts/paketera-android.ps1

    with _pdfium:
        try:
            pdf = pdfium.PdfDocument(path)
        except pdfium.PdfiumError as err:
            raise Unreadable("PDF-filen är skadad eller låst med lösenord.") from err
        try:
            if len(pdf) > config.MAX_PAGES:
                raise Unreadable(
                    f"Filen har {len(pdf)} sidor. Högst {config.MAX_PAGES} går att läsa."
                )
            pages = []
            for number, page in enumerate(pdf, 1):
                text = page.get_textpage().get_text_range().replace("\r\n", "\n").strip()
                scanned = len(text) < MIN_PAGE_CHARS
                pages.append(Page(text, number, scanned))
            return pages
        except pdfium.PdfiumError as err:
            raise Unreadable("PDF-filen är skadad.") from err
        finally:
            pdf.close()


def page_picture(path: Source, number: int) -> bytes | None:
    """The page as JPEG, or nothing when it is blank."""
    import pypdfium2 as pdfium  # not in the Android app, see scripts/paketera-android.ps1

    with _pdfium:
        pdf = pdfium.PdfDocument(path)
        try:
            page = pdf[number - 1]
            scale = min(config.MAX_PICTURE_SIDE / max(page.get_size()), 4)
            image = page.render(scale=scale).to_pil().convert("RGB")
        except pdfium.PdfiumError as err:
            raise Unreadable(f"Sidan {number} är skadad.") from err
        finally:
            pdf.close()
    darkest, lightest = image.convert("L").getextrema()
    return None if lightest - darkest < 30 else pictures.jpeg(image)


def _docx(path: Source) -> str:
    try:
        with zipfile.ZipFile(path) as archive:
            if archive.getinfo("word/document.xml").file_size > MAX_XML_BYTES:
                raise Unreadable("Word-filen är för stor.")
            body = ElementTree.parse(io.BytesIO(archive.read("word/document.xml"))).getroot()
    except (zipfile.BadZipFile, KeyError, ElementTree.ParseError, RuntimeError) as err:
        raise Unreadable("Word-filen är skadad eller låst med lösenord.") from err
    lines: list[str] = []
    _blocks(body.find(f"{W}body"), lines)
    return "\n\n".join(lines)


def _blocks(parent: ElementTree.Element | None, lines: list[str]) -> None:
    for block in parent if parent is not None else ():
        if block.tag == f"{W}p":
            text = _runs(block).strip()
            style = block.find(f"{W}pPr/{W}pStyle")
            name = style.get(f"{W}val", "") if style is not None else ""
            if text:
                # Swedish Word calls its headings "Rubrik1".
                heading = re.match(r"(heading|rubrik|title)", name, re.IGNORECASE)
                lines.append(f"# {text}" if heading else text)
        elif block.tag == f"{W}tbl":
            rows = [
                " | ".join(
                    " ".join(_runs(p).strip() for p in cell.iter(f"{W}p"))
                    for cell in row.findall(f"{W}tc")
                )
                for row in block.iter(f"{W}tr")
            ]
            lines.append("\n".join(rows))
        elif block.tag == f"{W}sdt":  # a box around ordinary content
            _blocks(block.find(f"{W}sdtContent"), lines)


def _runs(paragraph: ElementTree.Element) -> str:
    parts = []
    for node in paragraph.iter():
        if node.tag == f"{W}t":
            parts.append(node.text or "")
        elif node.tag == f"{W}tab":
            parts.append("\t")
        elif node.tag in (f"{W}br", f"{W}cr"):
            parts.append("\n")
    return "".join(parts)


def split(pages: list[Page]) -> list[Passage]:
    """Passages of about config.PASSAGE_CHARS. A heading or a new page starts a new one."""
    found: list[Passage] = []
    heading = ""
    for page in pages:
        waiting: list[str] = []
        size = 0

        def flush(page: Page = page) -> None:
            nonlocal size
            text = "\n".join(waiting).strip()  # noqa: B023
            if text:
                found.append(Passage(text, heading, page.number))  # noqa: B023
            waiting.clear()  # noqa: B023
            size = 0

        for line in page.text.splitlines():
            if title := re.match(r"#{1,6}\s+(.+)", line):
                flush()
                heading = title[1].strip()[:120]
                continue
            for piece in _pieces(line.strip()):
                if size + len(piece) > config.PASSAGE_CHARS and size:
                    flush()
                waiting.append(piece)
                size += len(piece) + 1
        flush()
    return found


def _pieces(line: str) -> list[str]:
    """A long line in sentences, and a very long sentence in parts."""
    if len(line) <= config.PASSAGE_CHARS:
        return [line]
    pieces: list[str] = []
    for sentence in re.split(r"(?<=[.!?])\s+", line):
        for at in range(0, len(sentence), config.PASSAGE_CHARS):
            part = sentence[at : at + config.PASSAGE_CHARS]
            if pieces and len(pieces[-1]) + len(part) < config.PASSAGE_CHARS:
                pieces[-1] += f" {part}"
            else:
                pieces.append(part)
    return pieces

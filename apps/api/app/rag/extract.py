"""Text extraction for uploaded knowledge documents (PDF, DOCX, HTML, Markdown, plain text)."""

import io
import re
import unicodedata
import zipfile
from html.parser import HTMLParser

MAX_BYTES = 10 * 1024 * 1024
MAX_PDF_PAGES = 300
ALLOWED = {".pdf", ".docx", ".html", ".htm", ".md", ".markdown", ".txt"}


class ExtractionError(ValueError):
    pass


class _HTMLText(HTMLParser):
    BLOCK = {"p", "div", "br", "li", "tr", "section", "article", "h1", "h2", "h3", "h4", "h5", "h6", "table", "ul", "ol"}

    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "noscript", "nav", "footer"):
            self._skip += 1
        elif tag in ("h1", "h2", "h3", "h4"):
            self.parts.append("\n\n## ")
        elif tag in self.BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript", "nav", "footer") and self._skip:
            self._skip -= 1
        elif tag in self.BLOCK:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self._skip:
            self.parts.append(data)


def _pdf(data: bytes) -> str:
    try:
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(data))
    except Exception as e:  # malformed or encrypted PDF
        raise ExtractionError(f"Could not read PDF ({e.__class__.__name__})") from e
    if reader.is_encrypted:
        raise ExtractionError("Encrypted PDFs are not supported")
    if len(reader.pages) > MAX_PDF_PAGES:
        raise ExtractionError(f"PDF has more than {MAX_PDF_PAGES} pages")
    pages = []
    for i, page in enumerate(reader.pages, 1):
        text = page.extract_text() or ""
        if text.strip():
            pages.append(f"[Page {i}]\n{text}")
    return "\n\n".join(pages)


def _docx(data: bytes) -> str:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            info = z.getinfo("word/document.xml")
            if info.file_size > 50 * 1024 * 1024:
                raise ExtractionError("DOCX is too large")
            xml = z.read("word/document.xml").decode("utf-8", errors="ignore")
    except (zipfile.BadZipFile, KeyError) as e:
        raise ExtractionError("Not a valid DOCX file") from e
    xml = re.sub(r"</w:p>", "\n", xml)
    xml = re.sub(r"<w:tab/>", "\t", xml)
    return re.sub(r"<[^>]+>", "", xml)


def _html(data: bytes) -> str:
    p = _HTMLText()
    p.feed(data.decode("utf-8", errors="ignore"))
    return "".join(p.parts)


def normalise(text: str) -> str:
    text = unicodedata.normalize("NFC", text).replace("\x00", "")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t\u00a0]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def extract_text(data: bytes, filename: str) -> str:
    if len(data) > MAX_BYTES:
        raise ExtractionError("File is larger than 10 MB")
    ext = ("." + filename.rsplit(".", 1)[-1].lower()) if "." in filename else ""
    if ext not in ALLOWED:
        raise ExtractionError("Supported files: PDF, DOCX, HTML, Markdown, plain text")
    if ext == ".pdf":
        if not data.startswith(b"%PDF"):
            raise ExtractionError("File is not a PDF")
        text = _pdf(data)
    elif ext == ".docx":
        text = _docx(data)
    elif ext in (".html", ".htm"):
        text = _html(data)
    else:
        text = data.decode("utf-8", errors="ignore")
    text = normalise(text)
    if len(text) < 40:
        raise ExtractionError("No readable text found (scanned PDFs need OCR first)")
    return text

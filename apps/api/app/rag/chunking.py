"""Split documents into overlapping, heading-aware passages for retrieval."""

import re
from dataclasses import dataclass

TARGET_CHARS = 900
OVERLAP_CHARS = 150
_HEADING = re.compile(r"^(#{1,6}\s+.+|\d+(\.\d+)*[.)]?\s+[A-Z\u0A00-\u0A7F\u0900-\u097F].{0,100}|[A-Z][A-Z0-9 ,&/()\-]{4,80})$")


@dataclass
class Chunk:
    ordinal: int
    heading: str | None
    text: str


def _sections(text: str) -> list[tuple[str | None, str]]:
    sections: list[tuple[str | None, list[str]]] = [(None, [])]
    for line in text.split("\n"):
        stripped = line.strip()
        if stripped and len(stripped) <= 110 and _HEADING.match(stripped) and not stripped.endswith((".", ",", ";")):
            sections.append((stripped.lstrip("#").strip(), []))
        else:
            sections[-1][1].append(line)
    return [(h, "\n".join(body).strip()) for h, body in sections if "\n".join(body).strip()]


def _split_long(paragraph: str) -> list[str]:
    if len(paragraph) <= TARGET_CHARS:
        return [paragraph]
    sentences = re.split(r"(?<=[.!?।])\s+", paragraph)
    out, cur = [], ""
    for s in sentences:
        while len(s) > TARGET_CHARS:  # a single very long "sentence" (tables, lists)
            out.append(s[:TARGET_CHARS])
            s = s[TARGET_CHARS:]
        if len(cur) + len(s) + 1 > TARGET_CHARS and cur:
            out.append(cur)
            cur = s
        else:
            cur = f"{cur} {s}".strip()
    if cur:
        out.append(cur)
    return out


def chunk_text(text: str, title: str) -> list[Chunk]:
    chunks: list[Chunk] = []
    for heading, body in _sections(text):
        paragraphs = [p for para in re.split(r"\n\s*\n", body) for p in _split_long(para.strip()) if p]
        cur = ""
        for para in paragraphs:
            if cur and len(cur) + len(para) + 2 > TARGET_CHARS:
                chunks.append(Chunk(len(chunks), heading, cur))
                tail = cur[-OVERLAP_CHARS:]
                tail = tail[tail.find(" ") + 1:] if " " in tail else tail
                cur = f"{tail}\n\n{para}"
            else:
                cur = f"{cur}\n\n{para}".strip()
        if cur:
            chunks.append(Chunk(len(chunks), heading, cur))
    if not chunks and text.strip():
        chunks.append(Chunk(0, None, text.strip()[:TARGET_CHARS]))
    for c in chunks:  # headings are re-attached so each passage stands on its own
        c.heading = (c.heading or title)[:300]
    return chunks

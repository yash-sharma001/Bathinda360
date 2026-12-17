"""Hybrid retrieval over APPROVED knowledge passages.

1. Full-text: PostgreSQL ``ts_rank_cd`` over an English (stemmed) + simple (any script) index, OR-matching
   the query's content words, so Punjabi and Hindi text is searchable too.
2. Vectors (only when an embedding provider is configured): cosine similarity to the query embedding.
3. Reciprocal rank fusion (k=60) merges both rankings.
"""

import logging
import math
import re
import unicodedata
import uuid
from dataclasses import dataclass, field

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.models import KnowledgeChunk, KnowledgeDocument
from app.rag import embeddings

log = logging.getLogger("bathinda360.rag")
RRF_K = 60
_STOP = set("""a an and are as at be by can do does for from how i if in into is it its me my of on or our please
should so tell that the their there this to was we what when where which who why will with you your hi hello
kya hai ka ki ke ko se me mein kaise""".split())


@dataclass
class Passage:
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    title: str
    heading: str | None
    text: str
    publisher: str
    source_url: str | None
    source_type: str
    is_demo: bool
    audience: str
    score: float = 0.0
    matched_by: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {"chunk_id": str(self.chunk_id), "document_id": str(self.document_id), "title": self.title, "heading": self.heading,
                "text": self.text, "publisher": self.publisher, "source_url": self.source_url, "source_type": self.source_type,
                "is_demo": self.is_demo, "audience": self.audience, "score": round(self.score, 4), "matched_by": self.matched_by}


def tokens(query: str) -> list[str]:
    out = []
    for raw in query.lower().split():
        word = "".join(ch for ch in raw if unicodedata.category(ch)[0] in ("L", "M", "N"))
        if len(word) > 1 and word not in _STOP and word not in out:
            out.append(word)
    return out[:24]


def _lexical(db: Session, query: str, audiences: list[str], limit: int) -> list[tuple[uuid.UUID, float]]:
    words = tokens(query)
    if not words:
        return []
    tsq = " | ".join(words)
    rows = db.execute(text(
        "SELECT c.id, ts_rank_cd(c.tsv, q.q, 32) AS score "
        "FROM knowledge_chunks c JOIN knowledge_documents d ON d.id = c.document_id, "
        "(SELECT to_tsquery('english', :q) || to_tsquery('simple', :q) AS q) q "
        "WHERE d.status = 'APPROVED' AND d.audience = ANY(:aud) AND c.tsv @@ q.q "
        "ORDER BY score DESC LIMIT :lim"), {"q": tsq, "aud": audiences, "lim": limit}).all()
    return [(r[0], float(r[1])) for r in rows]


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


def _vector(db: Session, query: str, audiences: list[str], limit: int) -> list[tuple[uuid.UUID, float]]:
    if not embeddings.enabled():
        return []
    try:
        qv = embeddings.embed([query], kind="query")[0]
    except embeddings.EmbeddingError as e:
        log.warning("query embedding failed: %s", e)
        return []
    rows = db.execute(
        select(KnowledgeChunk.id, KnowledgeChunk.embedding).join(KnowledgeDocument)
        .where(KnowledgeDocument.status == "APPROVED", KnowledgeDocument.audience.in_(audiences),
               KnowledgeChunk.embedding.is_not(None)).limit(20000)).all()
    scored = [(cid, _cosine(qv, emb)) for cid, emb in rows if emb and len(emb) == len(qv)]
    scored.sort(key=lambda r: r[1], reverse=True)
    return [r for r in scored[:limit] if r[1] > 0.2]


def search(db: Session, query: str, *, audiences: list[str] | None = None, k: int = 6) -> list[Passage]:
    audiences = audiences or ["PUBLIC"]
    query = re.sub(r"\s+", " ", query).strip()[:500]
    if not query:
        return []
    lexical = _lexical(db, query, audiences, 30)
    vector = _vector(db, query, audiences, 30)
    fused: dict[uuid.UUID, float] = {}
    matched: dict[uuid.UUID, list[str]] = {}
    for name, ranking in (("full-text", lexical), ("semantic", vector)):
        for rank, (cid, _score) in enumerate(ranking):
            fused[cid] = fused.get(cid, 0.0) + 1.0 / (RRF_K + rank + 1)
            matched.setdefault(cid, []).append(name)
    if not fused:
        return []
    top = sorted(fused, key=fused.get, reverse=True)[: max(k * 2, k)]
    rows = db.execute(select(KnowledgeChunk, KnowledgeDocument).join(KnowledgeDocument).where(KnowledgeChunk.id.in_(top))).all()
    by_id = {c.id: (c, d) for c, d in rows}
    out: list[Passage] = []
    per_doc: dict[uuid.UUID, int] = {}
    for cid in top:
        if cid not in by_id:
            continue
        c, d = by_id[cid]
        if per_doc.get(d.id, 0) >= 3:  # keep the context diverse
            continue
        per_doc[d.id] = per_doc.get(d.id, 0) + 1
        out.append(Passage(chunk_id=c.id, document_id=d.id, title=d.title, heading=c.heading, text=c.text, publisher=d.publisher,
                           source_url=d.source_url, source_type=d.source_type, is_demo=d.is_demo, audience=d.audience,
                           score=fused[cid], matched_by=matched[cid]))
        if len(out) >= k:
            break
    return out


def _match(word: str, query_words: set[str]) -> bool:
    return word in query_words or any(len(q) >= 5 and word.startswith(q[:5]) for q in query_words)


def overlap(query: str, passage: str) -> int:
    """Distinct query words (or 5-letter stems) found in a passage."""
    qw = set(tokens(query))
    pw = set(tokens(passage[:4000]))
    return sum(1 for q in qw if q in pw or (len(q) >= 5 and any(w.startswith(q[:5]) for w in pw)))


def best_sentences(passage_text: str, query: str, n: int = 2) -> str:
    """Extractive snippet for answers given without a language model."""
    words = set(tokens(query))
    sentences = [s.strip() for s in re.split(r"(?<=[.!?।])\s+|\n+", passage_text) if len(s.strip()) > 20]
    if not sentences:
        return passage_text[:300]
    ranked = sorted(range(len(sentences)), key=lambda i: (-sum(1 for w in set(tokens(sentences[i])) if _match(w, words)), i))
    chosen = sorted(ranked[:n])
    return " ".join(sentences[i] for i in chosen)[:500]

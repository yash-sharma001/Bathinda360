"""Ingestion: store documents, chunk them, embed them (optional) and build the full-text index.

System sources (service links, the app guide, service deadlines, departments, city updates) are regenerated
from the database by ``sync_system_sources``; only changed sources are re-indexed (content hash).
"""

import hashlib
import logging
import uuid
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import delete, select, text
from sqlalchemy.orm import Session

from app.models import Announcement, ComplaintCategory, Department, KnowledgeChunk, KnowledgeDocument, SystemSetting, User
from app.rag import embeddings
from app.rag.chunking import chunk_text
from app.rag.extract import normalise

log = logging.getLogger("bathinda360.rag")
SOURCES = Path(__file__).parent / "sources"
SYSTEM_PUBLISHER = "Bathinda 360 (built-in)"


def sha256(text_: str) -> str:
    return hashlib.sha256(text_.encode("utf-8")).hexdigest()


def find_duplicate(db: Session, digest: str) -> KnowledgeDocument | None:
    return db.scalar(select(KnowledgeDocument).where(KnowledgeDocument.content_sha256 == digest,
                                                     KnowledgeDocument.status != "ARCHIVED").limit(1))


def create_document(db: Session, *, title: str, raw_text: str, source_type: str, publisher: str, audience: str = "PUBLIC",
                    language: str = "en", source_url: str | None = None, file_name: str | None = None,
                    mime_type: str | None = None, uploaded_by: User | None = None, system_key: str | None = None,
                    status: str = "DRAFT", is_demo: bool = False) -> KnowledgeDocument:
    body = normalise(raw_text)
    doc = KnowledgeDocument(title=title.strip()[:200], raw_text=body, content_sha256=sha256(body), source_type=source_type,
                            publisher=publisher[:160], audience=audience, language=language, source_url=source_url,
                            file_name=file_name, mime_type=mime_type, uploaded_by_id=uploaded_by.id if uploaded_by else None,
                            system_key=system_key, status=status, is_demo=is_demo)
    if status == "APPROVED":
        doc.approved_at = datetime.now(UTC)
    db.add(doc)
    db.flush()
    index_document(db, doc)
    return doc


def index_document(db: Session, doc: KnowledgeDocument) -> None:
    """(Re)build the chunks of one document. Embedding failures leave full-text search working."""
    db.execute(delete(KnowledgeChunk).where(KnowledgeChunk.document_id == doc.id))
    chunks = chunk_text(doc.raw_text, doc.title)
    vectors: list[list[float]] | None = None
    doc.embedding_model = None
    doc.ingest_error = None
    if embeddings.enabled() and chunks:
        try:
            vectors = embeddings.embed([f"{doc.title}\n{c.heading}\n{c.text}" for c in chunks], kind="document")
            doc.embedding_model = embeddings.model_name()
        except embeddings.EmbeddingError as e:
            doc.ingest_error = f"Embeddings skipped: {e}"[:300]
            log.warning("embedding failed for %s: %s", doc.id, e)
    for i, c in enumerate(chunks):
        db.add(KnowledgeChunk(id=uuid.uuid4(), document_id=doc.id, ordinal=c.ordinal, heading=c.heading, text=c.text,
                              embedding=vectors[i] if vectors else None))
    db.flush()
    db.execute(text(
        "UPDATE knowledge_chunks SET tsv = "
        "setweight(to_tsvector('english', coalesce(heading, '')), 'A') || to_tsvector('english', text) || "
        "setweight(to_tsvector('simple', coalesce(heading, '')), 'B') || to_tsvector('simple', text) "
        "WHERE document_id = :d"), {"d": doc.id})
    doc.chunk_count = len(chunks)
    doc.ingest_status = "INDEXED" if chunks else "FAILED"
    if not chunks:
        doc.ingest_error = "No text to index"


# ------------------------------------------------------------------ system sources

def _service_links(db: Session) -> tuple[str, bool]:
    s = db.get(SystemSetting, "official_service_links")
    items = (s.value.get("items") if s else []) or []
    lines = ["# Official Bathinda services and where to go",
             "Bathinda 360 does not process official transactions. Use these authorised services:"]
    for it in items:
        lines.append(f"\n## {it.get('label')}\nRun by: {it.get('authority')}. Website: {it.get('url')}")
    lines.append("\n## Which authority handles what\nThe Municipal Corporation Bathinda (MC) handles municipal services in "
                 "corporation areas: complaints, property tax, water and sewerage, sanitation, streetlights and municipal roads. "
                 "The Bathinda Development Authority (BDA) is a separate authority for planned development areas; BDA-area "
                 "services and grievances go through BDA e-services. Punjab mSeva is the Department of Local Government "
                 "Punjab portal for urban municipal services online.")
    return "\n".join(lines), False


def _deadlines(db: Session) -> tuple[str, bool]:
    cats = db.scalars(select(ComplaintCategory).where(ComplaintCategory.is_active.is_(True)).order_by(ComplaintCategory.name)).all()
    lines = ["# Complaint categories, departments and resolution deadlines",
             "These are the target resolution times configured in Bathinda 360 for each complaint category. "
             "They are platform settings for this demo, not official Municipal Corporation service standards."]
    for c in cats:
        hours = c.sla_hours
        when = f"{hours} hours" if hours < 48 else f"{hours // 24} days"
        dept = c.department.name if c.department else "the responsible department"
        lines.append(f"\n## {c.name}\nHandled by {dept}. Target resolution time: {when}. Default priority: {c.default_priority.lower()}.")
    return "\n".join(lines), True


def _departments(db: Session) -> tuple[str, bool]:
    depts = db.scalars(select(Department).where(Department.is_active.is_(True)).order_by(Department.name)).all()
    lines = ["# Departments in Bathinda 360", "The departments set up in this Bathinda 360 demo and the issues each handles."]
    for d in depts:
        cats = [c.name for c in db.scalars(select(ComplaintCategory).where(ComplaintCategory.department_id == d.id,
                                                                           ComplaintCategory.is_active.is_(True)))]
        lines.append(f"\n## {d.name}\n{d.description or ''}\nHandles: {', '.join(cats) or 'general issues'}.")
    return "\n".join(lines), any(d.is_demo for d in depts)


def _upsert_system(db: Session, key: str, title: str, body: str, *, audience: str = "PUBLIC", is_demo: bool = False,
                   source_url: str | None = None, publisher: str = SYSTEM_PUBLISHER, active: bool = True) -> str:
    doc = db.scalar(select(KnowledgeDocument).where(KnowledgeDocument.system_key == key))
    body = normalise(body)
    digest = sha256(body)
    if doc is None:
        if not active:
            return "skipped"
        create_document(db, title=title, raw_text=body, source_type="SYSTEM", publisher=publisher, audience=audience,
                        system_key=key, status="APPROVED", is_demo=is_demo, source_url=source_url)
        return "created"
    target_status = "APPROVED" if active else "ARCHIVED"
    changed = doc.content_sha256 != digest or doc.title != title[:200] or doc.audience != audience
    if changed:
        doc.title, doc.raw_text, doc.content_sha256, doc.audience, doc.is_demo, doc.source_url = (
            title[:200], body, digest, audience, is_demo, source_url)
        index_document(db, doc)
    if doc.status != target_status:
        doc.status = target_status
        changed = True
    return "updated" if changed else "unchanged"


def sync_system_sources(db: Session) -> dict:
    result: dict[str, int] = {"created": 0, "updated": 0, "unchanged": 0, "skipped": 0}

    def bump(r: str) -> None:
        result[r] = result.get(r, 0) + 1

    body, demo = _service_links(db)
    bump(_upsert_system(db, "service_links", "Official Bathinda services and where to go", body, is_demo=demo))
    bump(_upsert_system(db, "app_help", "How to use Bathinda 360", (SOURCES / "app-help.md").read_text(encoding="utf-8")))
    body, demo = _deadlines(db)
    bump(_upsert_system(db, "service_deadlines", "Complaint categories and resolution deadlines", body, is_demo=demo))
    body, demo = _departments(db)
    bump(_upsert_system(db, "departments", "Departments and what they handle", body, is_demo=demo))
    bump(_upsert_system(db, "existing_services_research", "Existing digital services in Bathinda — research notes",
                        (SOURCES / "existing-services.md").read_text(encoding="utf-8"), audience="STAFF"))

    now = datetime.now(UTC)
    anns = db.scalars(select(Announcement)).all()
    for a in anns:
        active = a.status == "PUBLISHED" and (a.valid_until is None or a.valid_until > now)
        scope = f"Ward {a.ward.number}" if getattr(a, "ward", None) is not None else "City-wide"
        body = (f"# {a.title}\n{a.body}\n\nPublished {a.published_at:%d %b %Y} by {a.issuer_label}. Scope: {scope}. "
                f"Type: {a.category.replace('_', ' ').lower()}, {a.severity.lower()}."
                + (f" Valid until {a.valid_until:%d %b %Y}." if a.valid_until else ""))
        bump(_upsert_system(db, f"announcement:{a.id}", f"City update: {a.title}", body, is_demo=a.is_demo,
                            publisher=a.issuer_label, source_url=f"/info/updates/{a.id}", active=active))
    return result


def reindex_all(db: Session) -> int:
    docs = db.scalars(select(KnowledgeDocument).where(KnowledgeDocument.status != "ARCHIVED")).all()
    for d in docs:
        index_document(db, d)
    return len(docs)

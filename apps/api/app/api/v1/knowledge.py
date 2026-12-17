"""Knowledge base administration (RAG sources) and the AI interaction log.

Uploaded documents start as DRAFT: they are indexed so officials can preview the passages and test search,
but no assistant can use them until someone with knowledge:manage APPROVES them.
"""

import uuid
from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select

from app.core.deps import DB, require
from app.core.errors import AppError, Conflict, NotFound
from app.core.ratelimit import limiter
from app.core.rbac import P
from app.models import AIInteraction, KnowledgeChunk, KnowledgeDocument, User
from app.rag import evaluate, extract, index, retrieve
from app.services import audit

router = APIRouter(tags=["knowledge"])
Manager = Annotated[User, Depends(require(P.KNOWLEDGE_MANAGE))]


def _doc(d: KnowledgeDocument) -> dict:
    return {"id": str(d.id), "title": d.title, "source_type": d.source_type, "system_key": d.system_key, "source_url": d.source_url,
            "publisher": d.publisher, "language": d.language, "audience": d.audience, "status": d.status, "file_name": d.file_name,
            "ingest_status": d.ingest_status, "ingest_error": d.ingest_error, "chunk_count": d.chunk_count,
            "embedding_model": d.embedding_model, "is_demo": d.is_demo, "characters": len(d.raw_text),
            "approved_at": d.approved_at, "created_at": d.created_at, "updated_at": d.updated_at}


@router.get("/knowledge/documents")
def list_documents(db: DB, user: Manager, status: str | None = None, q: str | None = Query(None, max_length=100),
                   include_system: bool = True):
    stmt = select(KnowledgeDocument).order_by(KnowledgeDocument.source_type != "UPLOAD", KnowledgeDocument.updated_at.desc())
    if status:
        stmt = stmt.where(KnowledgeDocument.status == status)
    if not include_system:
        stmt = stmt.where(KnowledgeDocument.source_type != "SYSTEM")
    if q:
        like = f"%{q}%"
        stmt = stmt.where(or_(KnowledgeDocument.title.ilike(like), KnowledgeDocument.publisher.ilike(like)))
    docs = db.scalars(stmt.limit(500)).all()
    counts = dict(db.execute(select(KnowledgeDocument.status, func.count()).group_by(KnowledgeDocument.status)).all())
    return {"items": [_doc(d) for d in docs], "counts": counts}


@router.get("/knowledge/documents/{doc_id}")
def get_document(doc_id: uuid.UUID, db: DB, user: Manager):
    d = db.get(KnowledgeDocument, doc_id)
    if d is None:
        raise NotFound("Document not found")
    chunks = db.scalars(select(KnowledgeChunk).where(KnowledgeChunk.document_id == d.id).order_by(KnowledgeChunk.ordinal).limit(60)).all()
    return {**_doc(d), "chunks": [{"ordinal": c.ordinal, "heading": c.heading, "text": c.text, "has_embedding": c.embedding is not None}
                                  for c in chunks]}


@router.post("/knowledge/documents", status_code=201)
@limiter.limit("20/minute")
async def upload_document(
    request: Request,
    db: DB,
    user: Manager,
    title: Annotated[str, Form(min_length=3, max_length=200)],
    publisher: Annotated[str, Form(min_length=2, max_length=160)],
    audience: Annotated[Literal["PUBLIC", "STAFF"], Form()] = "PUBLIC",
    language: Annotated[Literal["en", "pa", "hi"], Form()] = "en",
    source_url: Annotated[str | None, Form(max_length=500)] = None,
    text: Annotated[str | None, Form(max_length=200_000)] = None,
    file: Annotated[UploadFile | None, File()] = None,
):
    if file is not None and file.filename:
        data = await file.read(extract.MAX_BYTES + 1)
        try:
            raw = extract.extract_text(data, file.filename)
        except extract.ExtractionError as e:
            raise AppError(str(e), code="unreadable_document", status_code=422)
        file_name, mime, source_type = file.filename[:200], (file.content_type or "")[:100], "UPLOAD"
    elif text and len(text.strip()) >= 40:
        raw, file_name, mime, source_type = text, None, "text/plain", "TEXT"
    else:
        raise AppError("Attach a file or paste at least 40 characters of text", code="empty_document", status_code=422)
    if source_url and not source_url.startswith(("https://", "http://")):
        raise AppError("Source URL must start with http:// or https://", code="bad_url", status_code=422)
    dup = index.find_duplicate(db, index.sha256(extract.normalise(raw)))
    if dup:
        raise Conflict(f"The same content is already in the knowledge base as “{dup.title}”", details={"document_id": str(dup.id)})
    d = index.create_document(db, title=title, raw_text=raw, source_type=source_type, publisher=publisher, audience=audience,
                              language=language, source_url=source_url, file_name=file_name, mime_type=mime, uploaded_by=user)
    audit.record(db, "knowledge.upload", actor=user, entity_type="knowledge_document", entity_id=d.id,
                 after={"title": d.title, "audience": d.audience, "chunks": d.chunk_count}, request=request)
    db.commit()
    return _doc(d)


class StatusIn(BaseModel):
    status: Literal["APPROVED", "ARCHIVED", "DRAFT"]
    audience: Literal["PUBLIC", "STAFF"] | None = None


@router.patch("/knowledge/documents/{doc_id}")
def set_status(doc_id: uuid.UUID, body: StatusIn, request: Request, db: DB, user: Manager):
    d = db.get(KnowledgeDocument, doc_id)
    if d is None:
        raise NotFound("Document not found")
    if d.source_type == "SYSTEM":
        raise Conflict("Built-in sources are kept in step with the platform automatically and cannot be changed here")
    if body.status == "APPROVED" and d.ingest_status != "INDEXED":
        raise Conflict("The document has no indexed text; re-index it before approving")
    before = {"status": d.status, "audience": d.audience}
    d.status = body.status
    if body.audience:
        d.audience = body.audience
    if body.status == "APPROVED":
        d.approved_by_id, d.approved_at = user.id, datetime.now(UTC)
    audit.record(db, f"knowledge.{body.status.lower()}", actor=user, entity_type="knowledge_document", entity_id=d.id,
                 before=before, after={"status": d.status, "audience": d.audience}, request=request)
    db.commit()
    return _doc(d)


@router.post("/knowledge/documents/{doc_id}/reindex")
def reindex(doc_id: uuid.UUID, request: Request, db: DB, user: Manager):
    d = db.get(KnowledgeDocument, doc_id)
    if d is None:
        raise NotFound("Document not found")
    index.index_document(db, d)
    audit.record(db, "knowledge.reindex", actor=user, entity_type="knowledge_document", entity_id=d.id,
                 after={"chunks": d.chunk_count}, request=request)
    db.commit()
    return _doc(d)


@router.post("/knowledge/sync")
def sync(request: Request, db: DB, user: Manager):
    res = index.sync_system_sources(db)
    audit.record(db, "knowledge.sync", actor=user, after=res, request=request)
    db.commit()
    return res


class SearchIn(BaseModel):
    query: str = Field(min_length=2, max_length=300)
    audience: Literal["PUBLIC", "STAFF"] = "PUBLIC"


@router.post("/knowledge/search")
def test_search(body: SearchIn, db: DB, user: Manager):
    aud = ["PUBLIC"] if body.audience == "PUBLIC" else ["PUBLIC", "STAFF"]
    return {"items": [p.as_dict() for p in retrieve.search(db, body.query, audiences=aud, k=8)]}


@router.post("/knowledge/evaluate")
def run_eval(db: DB, user: Manager):
    return evaluate.run(db)


@router.get("/ai/interactions")
def interactions(db: DB, user: Manager, channel: str | None = None, limit: int = Query(50, ge=1, le=200)):
    stmt = select(AIInteraction).order_by(AIInteraction.created_at.desc()).limit(limit)
    if channel:
        stmt = stmt.where(AIInteraction.channel == channel)
    rows = db.scalars(stmt).all()
    total = db.scalar(select(func.count(AIInteraction.id))) or 0
    rated = db.execute(select(AIInteraction.helpful, func.count()).where(AIInteraction.helpful.is_not(None))
                       .group_by(AIInteraction.helpful)).all()
    return {"total": total, "feedback": {("helpful" if k else "not_helpful"): v for k, v in rated},
            "items": [{"id": str(r.id), "channel": r.channel, "question": r.question, "answer": r.answer[:600], "mode": r.mode,
                       "model": r.model, "citations": r.citations, "tool_calls": r.tool_calls, "grounding": r.grounding,
                       "latency_ms": r.latency_ms, "input_tokens": r.input_tokens, "output_tokens": r.output_tokens,
                       "helpful": r.helpful, "created_at": r.created_at} for r in rows]}

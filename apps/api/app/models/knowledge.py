"""Knowledge base for retrieval-augmented answers (RAG) and the AI interaction log.

Documents are only searchable once an authorised official has APPROVED them. ``audience`` decides who may
retrieve a passage: PUBLIC passages can be shown to anyone, STAFF passages only to signed-in staff.
"""

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import DemoFlag, Timestamps, UUIDPk, utcnow


class KnowledgeDocument(UUIDPk, Timestamps, DemoFlag, Base):
    __tablename__ = "knowledge_documents"
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    source_type: Mapped[str] = mapped_column(String(12), nullable=False)  # UPLOAD | TEXT | SYSTEM
    system_key: Mapped[str | None] = mapped_column(String(80), unique=True)  # SYSTEM sources, e.g. "service_links"
    source_url: Mapped[str | None] = mapped_column(String(500))
    publisher: Mapped[str] = mapped_column(String(160), nullable=False)
    language: Mapped[str] = mapped_column(String(10), default="en", nullable=False)
    audience: Mapped[str] = mapped_column(String(10), default="PUBLIC", nullable=False)  # PUBLIC | STAFF
    status: Mapped[str] = mapped_column(String(12), default="DRAFT", nullable=False, index=True)  # DRAFT | APPROVED | ARCHIVED
    file_name: Mapped[str | None] = mapped_column(String(200))
    mime_type: Mapped[str | None] = mapped_column(String(100))
    content_sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    raw_text: Mapped[str] = mapped_column(Text, nullable=False)
    ingest_status: Mapped[str] = mapped_column(String(12), default="PENDING", nullable=False)  # PENDING | INDEXED | FAILED
    ingest_error: Mapped[str | None] = mapped_column(String(300))
    chunk_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    embedding_model: Mapped[str | None] = mapped_column(String(80))
    uploaded_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    approved_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    chunks: Mapped[list["KnowledgeChunk"]] = relationship(back_populates="document", cascade="all, delete-orphan",
                                                          passive_deletes=True, order_by="KnowledgeChunk.ordinal")


class KnowledgeChunk(UUIDPk, Base):
    __tablename__ = "knowledge_chunks"
    __table_args__ = (Index("ix_knowledge_chunks_tsv", "tsv", postgresql_using="gin"),)
    document_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("knowledge_documents.id", ondelete="CASCADE"), index=True, nullable=False)
    ordinal: Mapped[int] = mapped_column(Integer, nullable=False)
    heading: Mapped[str | None] = mapped_column(String(300))
    text: Mapped[str] = mapped_column(Text, nullable=False)
    tsv = mapped_column(TSVECTOR)
    embedding: Mapped[list[float] | None] = mapped_column(ARRAY(Float))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    document: Mapped[KnowledgeDocument] = relationship(back_populates="chunks")


class AIInteraction(UUIDPk, Timestamps, Base):
    """One question answered by an AI feature. Questions are stored after personal data is redacted."""

    __tablename__ = "ai_interactions"
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    channel: Mapped[str] = mapped_column(String(20), nullable=False, index=True)  # ASSISTANT | HELP | WHATSAPP
    question: Mapped[str] = mapped_column(Text, nullable=False)
    mode: Mapped[str] = mapped_column(String(10), nullable=False)  # ai | rules
    model: Mapped[str | None] = mapped_column(String(80))
    answer: Mapped[str] = mapped_column(Text, nullable=False)
    citations: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    tool_calls: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    grounding: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    input_tokens: Mapped[int | None] = mapped_column(Integer)
    output_tokens: Mapped[int | None] = mapped_column(Integer)
    helpful: Mapped[bool | None] = mapped_column(Boolean)
    feedback_note: Mapped[str | None] = mapped_column(String(300))

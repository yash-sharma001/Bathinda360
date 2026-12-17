"""Knowledge base (RAG) documents and chunks, AI interaction log

Revision ID: a91d3e5c7b20
Revises: f8b2c6d1a947
Create Date: 2026-12-17
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "a91d3e5c7b20"
down_revision = "f8b2c6d1a947"
branch_labels = None
depends_on = None


def _ts() -> list:
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    ]


def upgrade() -> None:
    op.create_table(
        "knowledge_documents",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("source_type", sa.String(12), nullable=False),
        sa.Column("system_key", sa.String(80), unique=True),
        sa.Column("source_url", sa.String(500)),
        sa.Column("publisher", sa.String(160), nullable=False),
        sa.Column("language", sa.String(10), server_default="en", nullable=False),
        sa.Column("audience", sa.String(10), server_default="PUBLIC", nullable=False),
        sa.Column("status", sa.String(12), server_default="DRAFT", nullable=False),
        sa.Column("file_name", sa.String(200)),
        sa.Column("mime_type", sa.String(100)),
        sa.Column("content_sha256", sa.String(64), nullable=False),
        sa.Column("raw_text", sa.Text(), nullable=False),
        sa.Column("ingest_status", sa.String(12), server_default="PENDING", nullable=False),
        sa.Column("ingest_error", sa.String(300)),
        sa.Column("chunk_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("embedding_model", sa.String(80)),
        sa.Column("uploaded_by_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("approved_by_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("approved_at", sa.DateTime(timezone=True)),
        sa.Column("is_demo", sa.Boolean(), server_default="false", nullable=False),
        *_ts(),
    )
    op.create_index("ix_knowledge_documents_status", "knowledge_documents", ["status"])
    op.create_index("ix_knowledge_documents_content_sha256", "knowledge_documents", ["content_sha256"])
    op.create_index("ix_knowledge_documents_is_demo", "knowledge_documents", ["is_demo"])
    op.create_index("ix_knowledge_documents_created_at", "knowledge_documents", ["created_at"])
    op.create_table(
        "knowledge_chunks",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("document_id", sa.Uuid(), sa.ForeignKey("knowledge_documents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("ordinal", sa.Integer(), nullable=False),
        sa.Column("heading", sa.String(300)),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("tsv", postgresql.TSVECTOR()),
        sa.Column("embedding", postgresql.ARRAY(sa.Float())),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_knowledge_chunks_document_id", "knowledge_chunks", ["document_id"])
    op.create_index("ix_knowledge_chunks_tsv", "knowledge_chunks", ["tsv"], postgresql_using="gin")
    op.create_table(
        "ai_interactions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("channel", sa.String(20), nullable=False),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("mode", sa.String(10), nullable=False),
        sa.Column("model", sa.String(80)),
        sa.Column("answer", sa.Text(), nullable=False),
        sa.Column("citations", postgresql.JSONB(), server_default="[]", nullable=False),
        sa.Column("tool_calls", postgresql.JSONB(), server_default="[]", nullable=False),
        sa.Column("grounding", postgresql.JSONB(), server_default="{}", nullable=False),
        sa.Column("latency_ms", sa.Integer(), server_default="0", nullable=False),
        sa.Column("input_tokens", sa.Integer()),
        sa.Column("output_tokens", sa.Integer()),
        sa.Column("helpful", sa.Boolean()),
        sa.Column("feedback_note", sa.String(300)),
        *_ts(),
    )
    op.create_index("ix_ai_interactions_user_id", "ai_interactions", ["user_id"])
    op.create_index("ix_ai_interactions_channel", "ai_interactions", ["channel"])
    op.create_index("ix_ai_interactions_created_at", "ai_interactions", ["created_at"])


def downgrade() -> None:
    op.drop_table("ai_interactions")
    op.drop_table("knowledge_chunks")
    op.drop_table("knowledge_documents")

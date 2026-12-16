"""WhatsApp channel: message log, conversation sessions, user opt-in

Revision ID: f8b2c6d1a947
Revises: e7a4c1d9f2b3
Create Date: 2026-12-16
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "f8b2c6d1a947"
down_revision = "e7a4c1d9f2b3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("whatsapp_opt_in", sa.Boolean(), server_default="false", nullable=False))
    op.create_table(
        "whatsapp_messages",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("phone", sa.String(20), nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("direction", sa.String(3), nullable=False),  # IN | OUT
        sa.Column("kind", sa.String(20), nullable=False),  # TEXT | LOCATION | IMAGE | BUTTON | TEMPLATE
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("payload", postgresql.JSONB(), server_default="{}", nullable=False),
        sa.Column("status", sa.String(30), nullable=False),  # RECEIVED | SIMULATED_NOT_SENT | SENT | FAILED
        sa.Column("provider_message_id", sa.String(120)),
        sa.Column("error", sa.Text()),
        sa.Column("complaint_id", sa.Uuid(), sa.ForeignKey("complaints.id", ondelete="SET NULL")),
        sa.Column("is_demo", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_whatsapp_messages_phone_created", "whatsapp_messages", ["phone", "created_at"])
    op.create_index("ix_whatsapp_messages_provider_id", "whatsapp_messages", ["provider_message_id"])
    op.create_table(
        "whatsapp_sessions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("phone", sa.String(20), nullable=False, unique=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("state", sa.String(40), server_default="IDLE", nullable=False),
        sa.Column("data", postgresql.JSONB(), server_default="{}", nullable=False),
        sa.Column("last_inbound_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("whatsapp_sessions")
    op.drop_index("ix_whatsapp_messages_provider_id", table_name="whatsapp_messages")
    op.drop_index("ix_whatsapp_messages_phone_created", table_name="whatsapp_messages")
    op.drop_table("whatsapp_messages")
    op.drop_column("users", "whatsapp_opt_in")

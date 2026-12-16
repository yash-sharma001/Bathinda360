"""announcements (Info Center and city updates)

Revision ID: c4d81e7a2b55
Revises: b31c5e2f9a10
Create Date: 2026-12-14 09:00:00
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "c4d81e7a2b55"
down_revision: Union[str, None] = "b31c5e2f9a10"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "announcements",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("category", sa.String(length=30), nullable=False),
        sa.Column("severity", sa.String(length=20), nullable=False, server_default="INFO"),
        sa.Column("ward_id", sa.Uuid(), sa.ForeignKey("wards.id"), nullable=True),
        sa.Column("department_id", sa.Uuid(), sa.ForeignKey("departments.id"), nullable=True),
        sa.Column("author_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("author_role", sa.String(length=40), nullable=True),
        sa.Column("issuer_label", sa.String(length=120), nullable=False),
        sa.Column("link_url", sa.String(length=300), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="PUBLISHED"),
        sa.Column("published_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("valid_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("withdrawn_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("withdrawn_by_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("recipients_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("is_demo", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_announcements_category", "announcements", ["category"])
    op.create_index("ix_announcements_ward_id", "announcements", ["ward_id"])
    op.create_index("ix_announcements_is_demo", "announcements", ["is_demo"])
    op.create_index("ix_announcements_status_published", "announcements", ["status", "published_at"])
    op.create_index("ix_notifications_entity", "notifications", ["entity_type", "entity_id"])


def downgrade() -> None:
    op.drop_index("ix_notifications_entity", table_name="notifications")
    for ix in ("ix_announcements_status_published", "ix_announcements_is_demo", "ix_announcements_ward_id", "ix_announcements_category"):
        op.drop_index(ix, table_name="announcements")
    op.drop_table("announcements")

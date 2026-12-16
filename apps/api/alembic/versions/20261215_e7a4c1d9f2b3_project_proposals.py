"""ward project proposals: Mayor approval and fund sanction

Revision ID: e7a4c1d9f2b3
Revises: d5e92f3c8b61
Create Date: 2026-12-15 13:00:00
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "e7a4c1d9f2b3"
down_revision: Union[str, None] = "d5e92f3c8b61"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("municipal_projects", sa.Column("approval_status", sa.String(20), server_default="APPROVED", nullable=False))
    op.create_index("ix_municipal_projects_approval_status", "municipal_projects", ["approval_status"])
    op.add_column("municipal_projects", sa.Column("proposed_by_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=True))
    op.create_index("ix_municipal_projects_proposed_by_id", "municipal_projects", ["proposed_by_id"])
    op.add_column("municipal_projects", sa.Column("proposed_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("municipal_projects", sa.Column("justification", sa.Text(), nullable=True))
    op.add_column("municipal_projects", sa.Column("estimated_cost", sa.Numeric(16, 2), nullable=True))
    op.add_column("municipal_projects", sa.Column("decided_by_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=True))
    op.add_column("municipal_projects", sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("municipal_projects", sa.Column("decision_note", sa.Text(), nullable=True))

    op.create_table(
        "project_fund_requests",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("project_id", sa.Uuid(), sa.ForeignKey("municipal_projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(12), nullable=False),
        sa.Column("amount_requested", sa.Numeric(16, 2), nullable=False),
        sa.Column("purpose", sa.Text(), nullable=False),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("approved_amount", sa.Numeric(16, 2), nullable=True),
        sa.Column("requested_by_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("decided_by_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decision_note", sa.Text(), nullable=True),
        sa.Column("is_demo", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_project_fund_requests_project_id", "project_fund_requests", ["project_id"])
    op.create_index("ix_project_fund_requests_status", "project_fund_requests", ["status"])
    op.create_index("ix_project_fund_requests_is_demo", "project_fund_requests", ["is_demo"])
    op.create_index("ix_project_fund_requests_created_at", "project_fund_requests", ["created_at"])


def downgrade() -> None:
    op.drop_table("project_fund_requests")
    for col in ("decision_note", "decided_at", "decided_by_id", "estimated_cost", "justification", "proposed_at"):
        op.drop_column("municipal_projects", col)
    op.drop_index("ix_municipal_projects_proposed_by_id", table_name="municipal_projects")
    op.drop_column("municipal_projects", "proposed_by_id")
    op.drop_index("ix_municipal_projects_approval_status", table_name="municipal_projects")
    op.drop_column("municipal_projects", "approval_status")

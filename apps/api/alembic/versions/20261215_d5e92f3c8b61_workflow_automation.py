"""workflow automation: auto-assignment, duty status, deadlines, completion confirmation

Revision ID: d5e92f3c8b61
Revises: c4d81e7a2b55
Create Date: 2026-12-15 09:00:00
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "d5e92f3c8b61"
down_revision: Union[str, None] = "c4d81e7a2b55"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("departments", sa.Column("auto_assign", sa.Boolean(), server_default="true", nullable=False))
    op.add_column("departments", sa.Column("max_open_per_officer", sa.Integer(), server_default="12", nullable=False))

    op.add_column("users", sa.Column("duty_status", sa.String(12), server_default="ON_DUTY", nullable=False))
    op.add_column("users", sa.Column("duty_updated_at", sa.DateTime(timezone=True), nullable=True))

    op.add_column("complaints", sa.Column("start_due_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("complaints", sa.Column("work_started_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("complaints", sa.Column("confirm_requested_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("complaints", sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("complaints", sa.Column("confirmed_by_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=True))
    op.add_column("complaints", sa.Column("confirmation_method", sa.String(20), nullable=True))
    op.add_column("complaints", sa.Column("rework_count", sa.SmallInteger(), server_default="0", nullable=False))
    op.add_column("complaints", sa.Column("routed_automatically", sa.Boolean(), server_default="false", nullable=False))
    op.add_column("complaints", sa.Column("workflow_flags", postgresql.JSONB(), server_default="{}", nullable=False))
    op.create_index("ix_complaints_confirm_requested_at", "complaints", ["confirm_requested_at"])

    op.alter_column("complaint_assignments", "assigned_by_id", existing_type=sa.Uuid(), nullable=True)
    op.add_column("complaint_assignments", sa.Column("method", sa.String(10), server_default="MANUAL", nullable=False))
    op.add_column("complaint_assignments", sa.Column("reason", sa.Text(), nullable=True))

    # Existing complaints awaiting sign-off: the request for confirmation dates from the last submission.
    op.execute("""
        UPDATE complaints c SET confirm_requested_at = h.created_at
        FROM (SELECT complaint_id, max(created_at) AS created_at FROM complaint_status_history
              WHERE to_status = 'PENDING_APPROVAL' GROUP BY complaint_id) h
        WHERE c.id = h.complaint_id AND c.status = 'PENDING_APPROVAL'
    """)


def downgrade() -> None:
    op.drop_column("complaint_assignments", "reason")
    op.drop_column("complaint_assignments", "method")
    op.execute("UPDATE complaint_assignments SET assigned_by_id = (SELECT id FROM users LIMIT 1) WHERE assigned_by_id IS NULL")
    op.alter_column("complaint_assignments", "assigned_by_id", existing_type=sa.Uuid(), nullable=False)
    op.drop_index("ix_complaints_confirm_requested_at", table_name="complaints")
    for col in ("workflow_flags", "routed_automatically", "rework_count", "confirmation_method", "confirmed_by_id",
                "confirmed_at", "confirm_requested_at", "work_started_at", "start_due_at"):
        op.drop_column("complaints", col)
    op.drop_column("users", "duty_updated_at")
    op.drop_column("users", "duty_status")
    op.drop_column("departments", "max_open_per_officer")
    op.drop_column("departments", "auto_assign")

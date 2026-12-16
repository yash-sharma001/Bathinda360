import uuid
from datetime import datetime

from geoalchemy2 import Geometry
from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import DemoFlag, Timestamps, UUIDPk
from app.models.identity import Department, User, Ward


class ComplaintStatus:
    SUBMITTED = "SUBMITTED"
    ASSIGNED = "ASSIGNED"
    IN_PROGRESS = "IN_PROGRESS"
    PENDING_APPROVAL = "PENDING_APPROVAL"
    RESOLVED = "RESOLVED"
    CLOSED = "CLOSED"
    REJECTED = "REJECTED"
    REOPENED = "REOPENED"

    ALL = [SUBMITTED, ASSIGNED, IN_PROGRESS, PENDING_APPROVAL, RESOLVED, CLOSED, REJECTED, REOPENED]
    OPEN = [SUBMITTED, ASSIGNED, IN_PROGRESS, PENDING_APPROVAL, REOPENED]
    DONE = [RESOLVED, CLOSED]


class Priority:
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"
    ALL = [LOW, MEDIUM, HIGH, CRITICAL]


class ComplaintCategory(UUIDPk, Timestamps, DemoFlag, Base):
    __tablename__ = "complaint_categories"
    code: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    name_pa: Mapped[str | None] = mapped_column(String(150))
    name_hi: Mapped[str | None] = mapped_column(String(150))
    department_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("departments.id"), index=True)
    default_priority: Mapped[str] = mapped_column(String(10), default=Priority.MEDIUM, nullable=False)
    sla_hours: Mapped[int] = mapped_column(Integer, default=72, nullable=False)
    keywords: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    authority: Mapped[str] = mapped_column(String(20), default="MC", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    department: Mapped[Department | None] = relationship(lazy="joined")


class Complaint(UUIDPk, Timestamps, DemoFlag, Base):
    __tablename__ = "complaints"
    __table_args__ = (
        Index("ix_complaints_status_ward", "status", "ward_id"),
        Index("ix_complaints_status_dept", "status", "department_id"),
        UniqueConstraint("source", "external_ref", name="uq_complaints_source_external_ref"),
    )

    reference_no: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    category_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("complaint_categories.id"), index=True)
    department_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("departments.id"), index=True)
    ward_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("wards.id"), index=True)
    citizen_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), index=True)
    status: Mapped[str] = mapped_column(String(30), default=ComplaintStatus.SUBMITTED, nullable=False, index=True)
    priority: Mapped[str] = mapped_column(String(10), default=Priority.MEDIUM, nullable=False, index=True)
    authority: Mapped[str] = mapped_column(String(20), default="MC", nullable=False)

    # AI suggestion is advisory; a human must accept it during triage.
    ai_suggestion: Mapped[dict | None] = mapped_column(JSONB)
    ai_reviewed_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    ai_reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    triaged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)
    location = mapped_column(Geometry("POINT", srid=4326, spatial_index=True), nullable=True)
    address_text: Mapped[str | None] = mapped_column(String(255))
    landmark: Mapped[str | None] = mapped_column(String(255))

    source: Mapped[str] = mapped_column(String(40), default="B360_WEB", nullable=False)
    external_ref: Mapped[str | None] = mapped_column(String(120))
    duplicate_of_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("complaints.id"))

    sla_due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    first_response_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    escalation_level: Mapped[int] = mapped_column(SmallInteger, default=0, nullable=False)
    last_escalated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    current_assignee_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), index=True)

    # Workflow: deadlines, completion confirmation and automation bookkeeping.
    start_due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    work_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    confirm_requested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    confirmed_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    confirmation_method: Mapped[str | None] = mapped_column(String(20))  # CITIZEN | COUNCILLOR | COMMISSIONER
    rework_count: Mapped[int] = mapped_column(SmallInteger, default=0, server_default="0", nullable=False)
    routed_automatically: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false", nullable=False)
    workflow_flags: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}", nullable=False)

    category: Mapped[ComplaintCategory | None] = relationship(lazy="joined")
    department: Mapped[Department | None] = relationship(lazy="joined")
    ward: Mapped[Ward | None] = relationship(lazy="joined")
    citizen: Mapped[User | None] = relationship(foreign_keys=[citizen_id], lazy="joined")
    current_assignee: Mapped[User | None] = relationship(foreign_keys=[current_assignee_id], lazy="joined")
    confirmed_by: Mapped[User | None] = relationship(foreign_keys=[confirmed_by_id], lazy="joined")


class ComplaintAssignment(UUIDPk, Timestamps, Base):
    __tablename__ = "complaint_assignments"
    complaint_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("complaints.id", ondelete="CASCADE"), nullable=False, index=True)
    assignee_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    # Null for automatic assignments (method AUTO); reason explains how the officer was chosen.
    assigned_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    method: Mapped[str] = mapped_column(String(10), default="MANUAL", server_default="MANUAL", nullable=False)  # MANUAL | AUTO
    reason: Mapped[str | None] = mapped_column(Text)
    department_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("departments.id"))
    note: Mapped[str | None] = mapped_column(Text)
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    assignee: Mapped[User] = relationship(foreign_keys=[assignee_id], lazy="joined")
    assigned_by: Mapped[User | None] = relationship(foreign_keys=[assigned_by_id], lazy="joined")


class ComplaintStatusHistory(UUIDPk, Timestamps, Base):
    __tablename__ = "complaint_status_history"
    complaint_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("complaints.id", ondelete="CASCADE"), nullable=False, index=True)
    from_status: Mapped[str | None] = mapped_column(String(30))
    to_status: Mapped[str] = mapped_column(String(30), nullable=False)
    changed_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    note: Mapped[str | None] = mapped_column(Text)
    is_public: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    changed_by: Mapped[User | None] = relationship(lazy="joined")


class Attachment(UUIDPk, Timestamps, DemoFlag, Base):
    __tablename__ = "attachments"
    __table_args__ = (Index("ix_attachments_entity", "entity_type", "entity_id"),)
    entity_type: Mapped[str] = mapped_column(String(40), nullable=False)  # complaint | infrastructure_issue | project_update | collection_log
    entity_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    complaint_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("complaints.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(40), default="EVIDENCE", nullable=False)  # CITIZEN_EVIDENCE | RESOLUTION_EVIDENCE | INSPECTION | PROGRESS
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    stored_path: Mapped[str] = mapped_column(String(500), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(100), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)
    uploaded_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    ai_analysis: Mapped[dict | None] = mapped_column(JSONB)


class Comment(UUIDPk, Timestamps, Base):
    __tablename__ = "comments"
    complaint_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("complaints.id", ondelete="CASCADE"), nullable=False, index=True)
    author_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    is_internal: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    author: Mapped[User] = relationship(lazy="joined")


class Feedback(UUIDPk, Timestamps, DemoFlag, Base):
    __tablename__ = "feedback"
    complaint_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("complaints.id", ondelete="CASCADE"), unique=True, nullable=False)
    citizen_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    rating: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    satisfied: Mapped[bool] = mapped_column(Boolean, nullable=False)
    comment: Mapped[str | None] = mapped_column(Text)


class EscalationRule(UUIDPk, Timestamps, Base):
    __tablename__ = "escalation_rules"
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    category_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("complaint_categories.id"))
    department_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("departments.id"))
    priority: Mapped[str | None] = mapped_column(String(10))
    level: Mapped[int] = mapped_column(SmallInteger, nullable=False)  # 1 = dept head, 2 = commissioner
    hours_after_sla: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    escalate_to_role: Mapped[str] = mapped_column(String(40), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

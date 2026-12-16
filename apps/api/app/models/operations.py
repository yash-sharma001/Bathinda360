"""Sanitation, infrastructure and municipal project models."""

import uuid
from datetime import date, datetime, time
from decimal import Decimal

from geoalchemy2 import Geometry
from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    Time,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import DemoFlag, Timestamps, UUIDPk
from app.models.identity import Department, Ward

# ---------------------------------------------------------------- sanitation


class SanitationWorker(UUIDPk, Timestamps, DemoFlag, Base):
    __tablename__ = "sanitation_workers"
    employee_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    role: Mapped[str] = mapped_column(String(40), default="SWEEPER", nullable=False)  # SWEEPER | DRIVER | SUPERVISOR | HELPER
    ward_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("wards.id"), index=True)
    phone: Mapped[str | None] = mapped_column(String(20))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    ward: Mapped[Ward | None] = relationship(lazy="joined")


class WorkerAttendance(UUIDPk, Timestamps, DemoFlag, Base):
    __tablename__ = "worker_attendance"
    __table_args__ = (UniqueConstraint("worker_id", "attendance_date", name="uq_attendance_worker_date"),)
    worker_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("sanitation_workers.id", ondelete="CASCADE"), nullable=False, index=True)
    attendance_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False)  # PRESENT | ABSENT | LEAVE | LATE
    check_in_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    marked_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    source: Mapped[str] = mapped_column(String(20), default="MANUAL", nullable=False)


class SanitationVehicle(UUIDPk, Timestamps, DemoFlag, Base):
    __tablename__ = "sanitation_vehicles"
    registration_no: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    vehicle_type: Mapped[str] = mapped_column(String(40), nullable=False)  # TIPPER | COMPACTOR | TRACTOR_TROLLEY | E_RICKSHAW
    capacity_kg: Mapped[int | None] = mapped_column(Integer)
    ward_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("wards.id"), index=True)
    driver_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("sanitation_workers.id"))
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE", nullable=False)  # ACTIVE | MAINTENANCE | IDLE
    gps_source: Mapped[str] = mapped_column(String(20), default="NONE", nullable=False)  # NONE | SIMULATED | DEVICE
    last_latitude: Mapped[float | None] = mapped_column(Float)
    last_longitude: Mapped[float | None] = mapped_column(Float)
    last_ping_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    ward: Mapped[Ward | None] = relationship(lazy="joined")
    driver: Mapped[SanitationWorker | None] = relationship(lazy="joined")


class Route(UUIDPk, Timestamps, DemoFlag, Base):
    __tablename__ = "routes"
    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    ward_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("wards.id"), index=True)
    vehicle_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("sanitation_vehicles.id"), index=True)
    path = mapped_column(Geometry("LINESTRING", srid=4326), nullable=True)
    schedule_days: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)  # ["MON", "TUE", ...]
    shift_start: Mapped[time | None] = mapped_column(Time)
    shift_end: Mapped[time | None] = mapped_column(Time)
    stops: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)  # [{"name":..., "lat":..., "lng":...}]
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    ward: Mapped[Ward | None] = relationship(lazy="joined")
    vehicle: Mapped[SanitationVehicle | None] = relationship(lazy="joined")


class CollectionLog(UUIDPk, Timestamps, DemoFlag, Base):
    __tablename__ = "collection_logs"
    route_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("routes.id", ondelete="CASCADE"), nullable=False, index=True)
    vehicle_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("sanitation_vehicles.id"))
    ward_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("wards.id"), index=True)
    collection_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False)  # COMPLETED | PARTIAL | MISSED
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    stops_covered: Mapped[int | None] = mapped_column(Integer)
    weight_kg: Mapped[float | None] = mapped_column(Float)
    notes: Mapped[str | None] = mapped_column(Text)
    logged_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))

    route: Mapped[Route] = relationship(lazy="joined")


# ------------------------------------------------------------ infrastructure


class InfrastructureAsset(UUIDPk, Timestamps, DemoFlag, Base):
    __tablename__ = "infrastructure_assets"
    asset_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    asset_type: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    # ROAD | STREETLIGHT | SEWER_LINE | DRAIN | WATER_PIPELINE | MANHOLE | WATER_TANK
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    ward_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("wards.id"), index=True)
    department_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("departments.id"))
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)
    geom = mapped_column(Geometry("GEOMETRY", srid=4326, spatial_index=True), nullable=True)
    condition: Mapped[str] = mapped_column(String(20), default="GOOD", nullable=False)  # GOOD | FAIR | POOR | CRITICAL
    installed_on: Mapped[date | None] = mapped_column(Date)
    last_inspected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    attributes: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)

    ward: Mapped[Ward | None] = relationship(lazy="joined")


class InfrastructureIssue(UUIDPk, Timestamps, DemoFlag, Base):
    __tablename__ = "infrastructure_issues"
    reference_no: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    record_type: Mapped[str] = mapped_column(String(20), default="DEFECT", nullable=False)  # DEFECT | INSPECTION | MAINTENANCE
    issue_type: Mapped[str] = mapped_column(String(40), nullable=False, index=True)  # POTHOLE | SEWER_BLOCKAGE | ...
    asset_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("infrastructure_assets.id"), index=True)
    complaint_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("complaints.id"), index=True)
    ward_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("wards.id"), index=True)
    department_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("departments.id"), index=True)
    severity: Mapped[str] = mapped_column(String(10), default="MEDIUM", nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="OPEN", nullable=False, index=True)  # OPEN | INSPECTED | IN_REPAIR | RESOLVED
    description: Mapped[str] = mapped_column(Text, nullable=False)
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)
    location = mapped_column(Geometry("POINT", srid=4326, spatial_index=True), nullable=True)
    reported_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    inspected_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    inspected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    inspection_notes: Mapped[str | None] = mapped_column(Text)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolution_notes: Mapped[str | None] = mapped_column(Text)
    cost_estimate: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))

    asset: Mapped[InfrastructureAsset | None] = relationship(lazy="joined")
    ward: Mapped[Ward | None] = relationship(lazy="joined")
    department: Mapped[Department | None] = relationship(lazy="joined")


# ------------------------------------------------------------------ projects


class MunicipalProject(UUIDPk, Timestamps, DemoFlag, Base):
    __tablename__ = "municipal_projects"
    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    department_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("departments.id"), index=True)
    ward_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("wards.id"), index=True)
    contractor_name: Mapped[str | None] = mapped_column(String(200))
    sanctioned_budget: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    status: Mapped[str] = mapped_column(String(20), default="PLANNED", nullable=False, index=True)
    # PLANNED | IN_PROGRESS | ON_HOLD | COMPLETED | CANCELLED
    start_date: Mapped[date | None] = mapped_column(Date)
    planned_end_date: Mapped[date | None] = mapped_column(Date)
    actual_end_date: Mapped[date | None] = mapped_column(Date)
    progress_percent: Mapped[int] = mapped_column(SmallInteger, default=0, nullable=False)
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)
    is_public: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)  # approved for transparency portal
    data_source: Mapped[str] = mapped_column(String(40), default="DEMO", nullable=False)
    # Approval: projects proposed by a ward councillor need the Mayor's approval and fund sanction.
    approval_status: Mapped[str] = mapped_column(String(20), default="APPROVED", server_default="APPROVED", nullable=False, index=True)
    # PROPOSED | RETURNED (changes requested) | APPROVED | REJECTED
    proposed_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), index=True)
    proposed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    justification: Mapped[str | None] = mapped_column(Text)
    estimated_cost: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    decided_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decision_note: Mapped[str | None] = mapped_column(Text)

    department: Mapped[Department | None] = relationship(lazy="joined")
    ward: Mapped[Ward | None] = relationship(lazy="joined")


class ProjectMilestone(UUIDPk, Timestamps, DemoFlag, Base):
    __tablename__ = "project_milestones"
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("municipal_projects.id", ondelete="CASCADE"), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    sequence: Mapped[int] = mapped_column(SmallInteger, default=1, nullable=False)
    planned_date: Mapped[date | None] = mapped_column(Date)
    actual_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), default="PENDING", nullable=False)  # PENDING | DONE | DELAYED


class ProjectUpdate(UUIDPk, Timestamps, DemoFlag, Base):
    __tablename__ = "project_updates"
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("municipal_projects.id", ondelete="CASCADE"), nullable=False, index=True)
    author_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    progress_percent: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    note: Mapped[str] = mapped_column(Text, nullable=False)
    is_public: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class ProjectExpenditure(UUIDPk, Timestamps, DemoFlag, Base):
    __tablename__ = "project_expenditures"
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("municipal_projects.id", ondelete="CASCADE"), nullable=False, index=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(16, 2), nullable=False)
    spent_on: Mapped[date] = mapped_column(Date, nullable=False)
    description: Mapped[str] = mapped_column(String(255), nullable=False)
    voucher_ref: Mapped[str | None] = mapped_column(String(80))
    recorded_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))


class ProjectFundRequest(UUIDPk, Timestamps, DemoFlag, Base):
    """A request for funds: the initial sanction with a proposal, or additional funds later. Decided by the Mayor."""

    __tablename__ = "project_fund_requests"
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("municipal_projects.id", ondelete="CASCADE"), nullable=False, index=True)
    kind: Mapped[str] = mapped_column(String(12), default="INITIAL", nullable=False)  # INITIAL | ADDITIONAL
    amount_requested: Mapped[Decimal] = mapped_column(Numeric(16, 2), nullable=False)
    purpose: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(12), default="PENDING", nullable=False, index=True)  # PENDING | APPROVED | REJECTED
    approved_amount: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    requested_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    decided_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decision_note: Mapped[str | None] = mapped_column(Text)

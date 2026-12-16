import uuid
from datetime import datetime

from geoalchemy2 import Geometry
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Table,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import DemoFlag, Timestamps, UUIDPk

role_permissions = Table(
    "role_permissions",
    Base.metadata,
    Column("role_id", UUID(as_uuid=True), ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True),
    Column("permission_id", UUID(as_uuid=True), ForeignKey("permissions.id", ondelete="CASCADE"), primary_key=True),
)


class Role(UUIDPk, Timestamps, Base):
    __tablename__ = "roles"
    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    permissions: Mapped[list["Permission"]] = relationship(secondary=role_permissions, lazy="selectin")


class Permission(UUIDPk, Timestamps, Base):
    __tablename__ = "permissions"
    code: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    description: Mapped[str | None] = mapped_column(Text)


class Department(UUIDPk, Timestamps, DemoFlag, Base):
    __tablename__ = "departments"
    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    name_pa: Mapped[str | None] = mapped_column(String(150))
    name_hi: Mapped[str | None] = mapped_column(String(150))
    description: Mapped[str | None] = mapped_column(Text)
    authority: Mapped[str] = mapped_column(String(20), default="MC", nullable=False)  # MC | BDA | OTHER
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    # Workflow automation: assign new complaints to an available field officer automatically.
    auto_assign: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true", nullable=False)
    # An officer at or above this many open jobs is skipped by auto-assignment.
    max_open_per_officer: Mapped[int] = mapped_column(Integer, default=12, server_default="12", nullable=False)


class Ward(UUIDPk, Timestamps, DemoFlag, Base):
    __tablename__ = "wards"
    number: Mapped[int] = mapped_column(Integer, unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    zone: Mapped[str | None] = mapped_column(String(50))
    boundary = mapped_column(Geometry("MULTIPOLYGON", srid=4326, spatial_index=True), nullable=True)
    # DEMO = illustrative polygon; OFFICIAL = verified dataset supplied by the authority.
    boundary_source: Mapped[str] = mapped_column(String(20), default="DEMO", nullable=False)
    boundary_note: Mapped[str | None] = mapped_column(Text)


class User(UUIDPk, Timestamps, DemoFlag, Base):
    __tablename__ = "users"
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    phone: Mapped[str | None] = mapped_column(String(20), index=True)
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("roles.id"), nullable=False, index=True)
    department_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("departments.id"), index=True)
    ward_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("wards.id"), index=True)
    designation: Mapped[str | None] = mapped_column(String(120))
    preferred_language: Mapped[str] = mapped_column(String(5), default="en", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    failed_login_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Field officer availability for auto-assignment: ON_DUTY | OFF_DUTY | ON_LEAVE.
    duty_status: Mapped[str] = mapped_column(String(12), default="ON_DUTY", server_default="ON_DUTY", nullable=False)
    duty_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    whatsapp_opt_in: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false", nullable=False)

    role: Mapped[Role] = relationship(lazy="joined")
    department: Mapped[Department | None] = relationship(lazy="joined")
    ward: Mapped[Ward | None] = relationship(lazy="joined")

    @property
    def permission_codes(self) -> set[str]:
        return {p.code for p in self.role.permissions}


class RefreshToken(UUIDPk, Timestamps, Base):
    __tablename__ = "refresh_tokens"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    jti: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class CitizenProfile(UUIDPk, Timestamps, DemoFlag, Base):
    __tablename__ = "citizen_profiles"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    address_line: Mapped[str | None] = mapped_column(String(255))
    ward_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("wards.id"), index=True)
    consent_version: Mapped[str | None] = mapped_column(String(20))
    consent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    notification_preferences: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)

    user: Mapped[User] = relationship(lazy="joined")


class OtpChallenge(UUIDPk, Timestamps, Base):
    """One-time sign-in code for citizens. Only a salted hash of the code is stored."""

    __tablename__ = "otp_challenges"
    phone: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    code_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    attempts: Mapped[int] = mapped_column(default=0, nullable=False)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    channel: Mapped[str] = mapped_column(String(20), default="DEMO", nullable=False)  # DEMO | SMS

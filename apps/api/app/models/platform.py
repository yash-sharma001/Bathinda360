"""Integration hub, notifications, audit and settings models."""

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import INET, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import Timestamps, UUIDPk, utcnow


class IntegrationSource(UUIDPk, Timestamps, Base):
    __tablename__ = "integration_sources"
    code: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    authority: Mapped[str] = mapped_column(String(80), nullable=False)
    adapter_type: Mapped[str] = mapped_column(String(20), nullable=False)  # MOCK | CSV | MANUAL | WEBHOOK | REST
    public_url: Mapped[str | None] = mapped_column(String(300))
    # NOT_CONNECTED | MOCK | CONFIGURED | LIVE_VERIFIED | ERROR. LIVE_VERIFIED only after an authorised test.
    connection_status: Mapped[str] = mapped_column(String(20), default="NOT_CONNECTED", nullable=False)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    config: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)  # non-secret config only
    secret_env_var: Mapped[str | None] = mapped_column(String(100))  # name of env var holding credential
    capabilities: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    verified_capabilities_note: Mapped[str | None] = mapped_column(Text)
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)


class SyncJob(UUIDPk, Timestamps, Base):
    __tablename__ = "sync_jobs"
    source_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("integration_sources.id", ondelete="CASCADE"), nullable=False, index=True)
    trigger: Mapped[str] = mapped_column(String(20), nullable=False)  # MANUAL | SCHEDULED | WEBHOOK | UPLOAD
    status: Mapped[str] = mapped_column(String(20), default="RUNNING", nullable=False)  # RUNNING | SUCCEEDED | PARTIAL | FAILED
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    records_seen: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    records_created: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    records_updated: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    records_skipped: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    records_failed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    errors: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    triggered_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    source: Mapped[IntegrationSource] = relationship(lazy="joined")


class ExternalRecordMapping(UUIDPk, Timestamps, Base):
    __tablename__ = "external_record_mappings"
    __table_args__ = (UniqueConstraint("source_id", "entity_type", "external_id", name="uq_ext_mapping"),)
    source_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("integration_sources.id", ondelete="CASCADE"), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(40), nullable=False)
    external_id: Mapped[str] = mapped_column(String(120), nullable=False)
    entity_id: Mapped[uuid.UUID] = mapped_column(nullable=False, index=True)
    checksum: Mapped[str | None] = mapped_column(String(64))
    last_synced_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Notification(UUIDPk, Timestamps, Base):
    __tablename__ = "notifications"
    __table_args__ = (Index("ix_notifications_user_status", "user_id", "status"), Index("ix_notifications_entity", "entity_type", "entity_id"))
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    channel: Mapped[str] = mapped_column(String(20), default="IN_APP", nullable=False)  # IN_APP | EMAIL | SMS | WHATSAPP
    # IN_APP: UNREAD | READ. External: SENT | FAILED | NOT_SENT_ADAPTER_DISABLED
    status: Mapped[str] = mapped_column(String(40), default="UNREAD", nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    link: Mapped[str | None] = mapped_column(String(300))
    entity_type: Mapped[str | None] = mapped_column(String(40))
    entity_id: Mapped[uuid.UUID | None] = mapped_column()
    delivery_detail: Mapped[str | None] = mapped_column(Text)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AuditLog(UUIDPk, Base):
    __tablename__ = "audit_logs"
    __table_args__ = (Index("ix_audit_entity", "entity_type", "entity_id"),)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    actor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), index=True)
    actor_role: Mapped[str | None] = mapped_column(String(40))
    action: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    entity_type: Mapped[str | None] = mapped_column(String(40))
    entity_id: Mapped[str | None] = mapped_column(String(64))
    before: Mapped[dict | None] = mapped_column(JSONB)
    after: Mapped[dict | None] = mapped_column(JSONB)
    ip_address: Mapped[str | None] = mapped_column(INET)
    user_agent: Mapped[str | None] = mapped_column(String(300))
    request_id: Mapped[str | None] = mapped_column(String(64))


class SystemSetting(Base):
    __tablename__ = "system_settings"
    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value: Mapped[dict] = mapped_column(JSONB, nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    updated_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class Announcement(UUIDPk, Timestamps, Base):
    """A city or ward update published by an authorised official (Info Center + Notification Center).

    Scope: ``ward_id`` NULL means city-wide. Updates are never edited after publishing; they can only be
    withdrawn, so what citizens were told stays on record.
    """

    __tablename__ = "announcements"
    __table_args__ = (Index("ix_announcements_status_published", "status", "published_at"),)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    # WATER | SANITATION | ROADS_TRAFFIC | POWER_STREETLIGHT | HEALTH | WEATHER_SAFETY | EVENT | PROJECT | GENERAL
    category: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    severity: Mapped[str] = mapped_column(String(20), default="INFO", nullable=False)  # INFO | ADVISORY | URGENT
    ward_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("wards.id"), index=True)
    department_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("departments.id"))
    author_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    author_role: Mapped[str | None] = mapped_column(String(40))
    issuer_label: Mapped[str] = mapped_column(String(120), nullable=False)
    link_url: Mapped[str | None] = mapped_column(String(300))
    status: Mapped[str] = mapped_column(String(20), default="PUBLISHED", nullable=False)  # PUBLISHED | WITHDRAWN
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    valid_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    withdrawn_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    withdrawn_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    recipients_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false", nullable=False, index=True)

    ward = relationship("Ward", lazy="joined")
    department = relationship("Department", lazy="joined")


class WhatsAppMessage(UUIDPk, Timestamps, Base):
    """Every WhatsApp message in or out. In demo mode outbound messages are stored as SIMULATED_NOT_SENT and
    shown in the in-app simulator; nothing leaves the server."""

    __tablename__ = "whatsapp_messages"
    phone: Mapped[str] = mapped_column(String(20), nullable=False)
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    direction: Mapped[str] = mapped_column(String(3), nullable=False)  # IN | OUT
    kind: Mapped[str] = mapped_column(String(20), nullable=False)  # TEXT | LOCATION | IMAGE | BUTTON | TEMPLATE
    body: Mapped[str] = mapped_column(Text, nullable=False)
    payload: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False)  # RECEIVED | SIMULATED_NOT_SENT | SENT | FAILED
    provider_message_id: Mapped[str | None] = mapped_column(String(120))
    error: Mapped[str | None] = mapped_column(Text)
    complaint_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("complaints.id", ondelete="SET NULL"))
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class WhatsAppSession(UUIDPk, Timestamps, Base):
    """Conversation state for one phone number (what the bot is waiting for next)."""

    __tablename__ = "whatsapp_sessions"
    phone: Mapped[str] = mapped_column(String(20), nullable=False, unique=True)
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    state: Mapped[str] = mapped_column(String(40), default="IDLE", nullable=False)
    data: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    last_inbound_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

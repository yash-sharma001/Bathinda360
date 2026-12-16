"""Notification engine. In-app notifications are real. Email and SMS go through adapters that are disabled by
default: when disabled we record NOT_SENT_ADAPTER_DISABLED — we never pretend a message was delivered.
WhatsApp goes through app.integrations.whatsapp: in demo mode messages stay inside the app (WhatsApp simulator)
and are recorded as SIMULATED_NOT_SENT."""

import logging
import uuid
from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import CitizenProfile, Notification, Role, User

log = logging.getLogger("bathinda360.notify")

EXTERNAL_CHANNELS = {"EMAIL": "email_adapter", "SMS": "sms_adapter"}


def adapter_status() -> dict[str, str]:
    s = get_settings()
    return {
        "IN_APP": "active",
        "EMAIL": "disabled" if s.email_adapter == "disabled" else f"configured:{s.email_adapter}",
        "SMS": "disabled" if s.sms_adapter == "disabled" else f"configured:{s.sms_adapter}",
        "WHATSAPP": {"off": "disabled", "demo": "demo", "cloud": "configured:cloud"}[s.whatsapp_mode],
    }


def _send_external(channel: str, user: User, title: str, body: str) -> tuple[str, str]:
    """Return (status, detail). Real provider integrations plug in here once approved."""
    s = get_settings()
    adapter = getattr(s, EXTERNAL_CHANNELS[channel])
    if adapter == "disabled":
        return "NOT_SENT_ADAPTER_DISABLED", f"{channel} adapter disabled (demo mode). Message was not sent."
    # Placeholder for an approved provider; deliberately not implemented to avoid fake sends.
    return "FAILED", f"{channel} adapter '{adapter}' has no approved provider implementation yet."


def deliver_external(db: Session, user: User, prefs: dict, title: str, body: str, *, link: str | None = None,
                     entity_type: str | None = None, entity_id: uuid.UUID | None = None, whatsapp: bool = True) -> None:
    """Email / SMS per the citizen's preferences, and WhatsApp for anyone who opted in."""
    for channel, key in (("EMAIL", "email"), ("SMS", "sms")):
        if prefs.get(key):
            status, detail = _send_external(channel, user, title, body)
            db.add(Notification(user_id=user.id, channel=channel, status=status, title=title, body=body, link=link,
                                entity_type=entity_type, entity_id=entity_id, delivery_detail=detail))
    if not whatsapp:
        return
    from app.integrations import whatsapp as wa
    from app.services import whatsapp_bot
    if whatsapp_bot.is_quiet(user) or not whatsapp_bot.wants_whatsapp(db, user):
        return
    text = f"*{title}*\n{body}" + (f"\n{wa.link(link)}" if link else "")
    msg = whatsapp_bot.send_to_user(db, user, text, complaint_id=entity_id if entity_type == "complaint" else None)
    if msg is not None:
        detail = {"SIMULATED_NOT_SENT": "Demo mode: shown in the WhatsApp simulator, not sent to WhatsApp.",
                  "SENT": "Accepted by WhatsApp Cloud API."}.get(msg.status, msg.error or msg.status)
        db.add(Notification(user_id=user.id, channel="WHATSAPP", status=msg.status, title=title, body=body, link=link,
                            entity_type=entity_type, entity_id=entity_id, delivery_detail=detail))


def notify(
    db: Session,
    users: Iterable[User],
    title: str,
    body: str,
    *,
    link: str | None = None,
    entity_type: str | None = None,
    entity_id: uuid.UUID | None = None,
    whatsapp: bool = True,
) -> int:
    count = 0
    seen: set[uuid.UUID] = set()
    for user in users:
        if user is None or user.id in seen or not user.is_active:
            continue
        seen.add(user.id)
        db.add(Notification(user_id=user.id, channel="IN_APP", status="UNREAD", title=title, body=body, link=link,
                            entity_type=entity_type, entity_id=entity_id))
        count += 1
        prefs = {}
        if user.role.code == "CITIZEN":
            profile = db.scalar(select(CitizenProfile).where(CitizenProfile.user_id == user.id))
            prefs = (profile.notification_preferences if profile else {}) or {}
        deliver_external(db, user, prefs, title, body, link=link, entity_type=entity_type, entity_id=entity_id, whatsapp=whatsapp)
    return count


def ward_councillors(db: Session, ward_id: uuid.UUID | None) -> list[User]:
    """Active councillors for a ward (normally one)."""
    if ward_id is None:
        return []
    q = select(User).join(Role).where(Role.code == "COUNCILLOR", User.ward_id == ward_id, User.is_active.is_(True))
    return list(db.scalars(q).unique())


def users_with_role(db: Session, role_code: str, department_id: uuid.UUID | None = None) -> list[User]:
    q = select(User).join(Role).where(Role.code == role_code, User.is_active.is_(True))
    if department_id is not None:
        q = q.where(User.department_id == department_id)
    return list(db.scalars(q).unique())

"""City and ward updates ("Info Center") and their delivery to citizens' Notification Center.

Rules:
* Only roles holding ``announcements:publish`` may publish. Scope is enforced here, not in the UI:
  a ward councillor may publish only to their own ward; a department head publishes under their department.
* Citizens receive an in-app notification when an update covers their ward (or the whole city) and they follow
  that topic. URGENT safety updates are always delivered in-app and cannot be muted.
* External channels (SMS / WhatsApp / email) go through the same adapters as every other notification. While the
  adapters are disabled each attempt is recorded as NOT_SENT_ADAPTER_DISABLED: nothing is claimed as sent.
* Published updates are never edited, only withdrawn, so the record of what citizens were told is preserved.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.errors import Forbidden, NotFound
from app.core.rbac import R
from app.models import Announcement, CitizenProfile, Notification, Role, User, Ward
from app.services.notifications import deliver_external

CATEGORIES: dict[str, str] = {
    "WATER": "Water supply",
    "SANITATION": "Sanitation & garbage",
    "ROADS_TRAFFIC": "Roads & traffic",
    "POWER_STREETLIGHT": "Streetlights & power",
    "HEALTH": "Public health",
    "WEATHER_SAFETY": "Weather & safety",
    "EVENT": "Events & camps",
    "PROJECT": "Development works",
    "GENERAL": "General",
}
SEVERITIES = ("INFO", "ADVISORY", "URGENT")
ENTITY = "announcement"


def default_preferences() -> dict:
    return {"enabled": True, "topics": list(CATEGORIES)}


def preferences(profile: CitizenProfile | None) -> dict:
    p = ((profile.notification_preferences if profile else None) or {}).get("city_updates") or {}
    out = default_preferences()
    if "enabled" in p:
        out["enabled"] = bool(p["enabled"])
    if isinstance(p.get("topics"), list):
        out["topics"] = [t for t in p["topics"] if t in CATEGORIES]
    return out


def issuer_label(user: User) -> str:
    code = user.role.code
    if code == R.MAYOR:
        return "Office of the Mayor"
    if code == R.COMMISSIONER:
        return "Municipal Commissioner"
    if code == R.DEPARTMENT_HEAD:
        return user.department.name if user.department else "Department"
    if code == R.COUNCILLOR:
        return f"Councillor, Ward {user.ward.number:02d}" if user.ward else "Ward councillor"
    return "Bathinda 360 administration"


def _resolve_scope(db: Session, user: User, ward_id: uuid.UUID | None) -> tuple[Ward | None, uuid.UUID | None]:
    code = user.role.code
    if code == R.COUNCILLOR:
        if not user.ward_id:
            raise Forbidden("Your account is not linked to a ward")
        if ward_id and ward_id != user.ward_id:
            raise Forbidden("Councillors can publish updates for their own ward only", code="ward_scope")
        ward_id = user.ward_id
    ward = None
    if ward_id:
        ward = db.get(Ward, ward_id)
        if not ward:
            raise NotFound("Ward not found")
    dept_id = user.department_id if code == R.DEPARTMENT_HEAD else None
    return ward, dept_id


def _recipients(db: Session, a: Announcement, author: User) -> list[tuple[User, CitizenProfile | None]]:
    q = (select(User, CitizenProfile).join(Role, User.role_id == Role.id)
         .outerjoin(CitizenProfile, CitizenProfile.user_id == User.id)
         .where(Role.code == R.CITIZEN, User.is_active.is_(True)))
    if a.ward_id:
        q = q.where(CitizenProfile.ward_id == a.ward_id)
    out = []
    for user, profile in db.execute(q).unique().all():
        prefs = preferences(profile)
        if a.severity == "URGENT" or (prefs["enabled"] and a.category in prefs["topics"]):
            out.append((user, profile))
    # Keep the ward's councillor informed of updates for their ward (unless they wrote it).
    if a.ward_id:
        q2 = select(User).join(Role).where(Role.code == R.COUNCILLOR, User.ward_id == a.ward_id, User.is_active.is_(True))
        out += [(u, None) for u in db.scalars(q2).unique() if u.id != author.id]
    return out


def _deliver(db: Session, a: Announcement, author: User) -> int:
    scope = f"Ward {a.ward.number:02d}" if a.ward else "Bathinda city"
    prefix = {"URGENT": "URGENT: ", "ADVISORY": "Advisory: "}.get(a.severity, "")
    title = f"{prefix}{a.title}"[:200]
    body = f"{a.issuer_label} · {scope} — {a.body[:240]}{'…' if len(a.body) > 240 else ''}"
    link = f"/info/updates/{a.id}"
    n = 0
    for user, profile in _recipients(db, a, author):
        db.add(Notification(user_id=user.id, channel="IN_APP", status="UNREAD", title=title, body=body, link=link,
                            entity_type=ENTITY, entity_id=a.id))
        n += 1
        prefs = (profile.notification_preferences if profile else {}) or {}
        deliver_external(db, user, prefs, title, body, link=link, entity_type=ENTITY, entity_id=a.id)
    return n


def publish(db: Session, user: User, *, title: str, body: str, category: str, severity: str,
            ward_id: uuid.UUID | None, valid_until: datetime | None, link_url: str | None, is_demo: bool = False) -> Announcement:
    ward, dept_id = _resolve_scope(db, user, ward_id)
    a = Announcement(title=title.strip(), body=body.strip(), category=category, severity=severity,
                     ward_id=ward.id if ward else None, department_id=dept_id, author_id=user.id,
                     author_role=user.role.code, issuer_label=issuer_label(user), link_url=link_url,
                     valid_until=valid_until, published_at=datetime.now(UTC), is_demo=is_demo)
    db.add(a)
    db.flush()
    db.refresh(a)
    a.recipients_count = _deliver(db, a, user)
    return a


def can_withdraw(user: User, a: Announcement) -> bool:
    if a.status != "PUBLISHED":
        return False
    return user.role.code in (R.SUPER_ADMIN, R.COMMISSIONER) or a.author_id == user.id


def withdraw(db: Session, user: User, a: Announcement) -> None:
    if not can_withdraw(user, a):
        raise Forbidden("You cannot withdraw this update")
    a.status, a.withdrawn_at, a.withdrawn_by_id = "WITHDRAWN", datetime.now(UTC), user.id


def visible_query(now: datetime, *, ward_id: uuid.UUID | None = None, include_expired: bool = False):
    q = select(Announcement).where(Announcement.status == "PUBLISHED", Announcement.published_at <= now)
    if not include_expired:
        q = q.where(or_(Announcement.valid_until.is_(None), Announcement.valid_until > now))
    if ward_id:
        q = q.where(or_(Announcement.ward_id.is_(None), Announcement.ward_id == ward_id))
    return q


def public_view(a: Announcement, now: datetime) -> dict:
    return {
        "id": a.id, "title": a.title, "body": a.body, "category": a.category, "category_label": CATEGORIES.get(a.category, a.category),
        "severity": a.severity, "issuer": a.issuer_label,
        "ward": {"id": a.ward.id, "number": a.ward.number, "name": a.ward.name} if a.ward else None,
        "published_at": a.published_at, "valid_until": a.valid_until, "link_url": a.link_url,
        "status": a.status, "active": a.status == "PUBLISHED" and (a.valid_until is None or a.valid_until > now),
        "is_demo": a.is_demo,
    }

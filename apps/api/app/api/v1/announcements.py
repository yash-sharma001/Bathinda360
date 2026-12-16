"""Info Center: public city/ward updates, publishing by authorised officials, and citizens' update preferences."""

import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select

from app.core.deps import DB, CurrentUser, require
from app.core.errors import Forbidden, NotFound
from app.core.ratelimit import limiter
from app.core.rbac import P, R
from app.models import Announcement, CitizenProfile, User, Ward
from app.services import announcements as svc
from app.services import audit

public = APIRouter(prefix="/public", tags=["public"])
router = APIRouter(tags=["announcements"])


# ------------------------------------------------------------ public (no sign-in)


@public.get("/announcements")
@limiter.limit("120/minute")
def list_public(request: Request, db: DB,
                ward_id: uuid.UUID | None = None,
                category: Annotated[list[str] | None, Query()] = None,
                severity: Annotated[str | None, Query(pattern=r"^(INFO|ADVISORY|URGENT)$")] = None,
                archive: bool = False,
                page: Annotated[int, Query(ge=1)] = 1, page_size: Annotated[int, Query(ge=1, le=50)] = 20):
    """Published city and ward updates. Contains no personal data. ``archive=true`` includes expired updates."""
    now = datetime.now(UTC)
    q = svc.visible_query(now, ward_id=ward_id, include_expired=archive)
    if category:
        q = q.where(Announcement.category.in_(category))
    if severity:
        q = q.where(Announcement.severity == severity)
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    rows = db.scalars(q.order_by(Announcement.published_at.desc()).offset((page - 1) * page_size).limit(page_size)).unique().all()
    urgent = db.scalars(svc.visible_query(now).where(Announcement.severity == "URGENT", Announcement.ward_id.is_(None))
                        .order_by(Announcement.published_at.desc()).limit(3)).unique().all()
    return {
        "items": [svc.public_view(a, now) for a in rows], "total": total, "page": page, "page_size": page_size,
        "urgent_citywide": [svc.public_view(a, now) for a in urgent],
        "categories": [{"code": k, "label": v} for k, v in svc.CATEGORIES.items()],
    }


@public.get("/announcements/{announcement_id}")
@limiter.limit("120/minute")
def get_public(request: Request, announcement_id: uuid.UUID, db: DB):
    a = db.get(Announcement, announcement_id)
    if not a:
        raise NotFound("Update not found")
    # Withdrawn updates stay readable (marked as withdrawn) so links in earlier notifications still explain themselves.
    v = svc.public_view(a, datetime.now(UTC))
    if a.status == "WITHDRAWN":
        v["body"] = "This update was withdrawn by the issuing office."
        v["withdrawn_at"] = a.withdrawn_at
    return v


# ------------------------------------------------------------ officials


class AnnouncementIn(BaseModel):
    title: str = Field(min_length=5, max_length=160)
    body: str = Field(min_length=10, max_length=2000)
    category: str
    severity: str = Field(default="INFO", pattern=r"^(INFO|ADVISORY|URGENT)$")
    ward_id: uuid.UUID | None = None
    valid_until: datetime | None = None
    link_url: str | None = Field(default=None, max_length=300)

    @field_validator("category")
    @classmethod
    def _cat(cls, v: str) -> str:
        if v not in svc.CATEGORIES:
            raise ValueError(f"category must be one of {list(svc.CATEGORIES)}")
        return v

    @field_validator("link_url")
    @classmethod
    def _url(cls, v: str | None) -> str | None:
        if v and not v.startswith("https://"):
            raise ValueError("link must be an https:// address")
        return v or None

    @field_validator("valid_until")
    @classmethod
    def _future(cls, v: datetime | None) -> datetime | None:
        if v is not None:
            if v.tzinfo is None:
                v = v.replace(tzinfo=UTC)
            if v <= datetime.now(UTC):
                raise ValueError("valid_until must be in the future")
        return v


def _staff_view(a: Announcement, user: User, now: datetime) -> dict:
    v = svc.public_view(a, now)
    v.update({"recipients_count": a.recipients_count, "author_role": a.author_role, "withdrawn_at": a.withdrawn_at,
              "can_withdraw": svc.can_withdraw(user, a)})
    return v


@router.get("/announcements")
def list_staff(db: DB, user: Annotated[User, Depends(require(P.ANNOUNCEMENTS_PUBLISH))],
               page: Annotated[int, Query(ge=1)] = 1, page_size: Annotated[int, Query(ge=1, le=100)] = 30):
    """Updates the caller may manage: all of them for city-wide roles; own ward's for a councillor; own department's for a head."""
    q = select(Announcement)
    if user.role.code == R.COUNCILLOR:
        q = q.where(Announcement.ward_id == user.ward_id)
    elif user.role.code == R.DEPARTMENT_HEAD:
        q = q.where(Announcement.department_id == user.department_id)
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    rows = db.scalars(q.order_by(Announcement.published_at.desc()).offset((page - 1) * page_size).limit(page_size)).unique().all()
    now = datetime.now(UTC)
    return {"items": [_staff_view(a, user, now) for a in rows], "total": total, "page": page, "page_size": page_size,
            "categories": [{"code": k, "label": v} for k, v in svc.CATEGORIES.items()],
            "issuer": svc.issuer_label(user), "fixed_ward": ({"id": user.ward.id, "number": user.ward.number, "name": user.ward.name}
                                                             if user.role.code == R.COUNCILLOR and user.ward else None)}


@router.post("/announcements", status_code=201)
@limiter.limit("30/minute")
def create(request: Request, body: AnnouncementIn, db: DB, user: Annotated[User, Depends(require(P.ANNOUNCEMENTS_PUBLISH))]):
    a = svc.publish(db, user, title=body.title, body=body.body, category=body.category, severity=body.severity,
                    ward_id=body.ward_id, valid_until=body.valid_until, link_url=body.link_url)
    audit.record(db, "announcement.published", actor=user, entity_type="announcement", entity_id=a.id,
                 after={"title": a.title, "category": a.category, "severity": a.severity,
                        "ward": a.ward.number if a.ward else None, "recipients": a.recipients_count}, request=request)
    db.commit()
    db.refresh(a)
    return _staff_view(a, user, datetime.now(UTC))


@router.post("/announcements/{announcement_id}/withdraw")
def withdraw(request: Request, announcement_id: uuid.UUID, db: DB, user: Annotated[User, Depends(require(P.ANNOUNCEMENTS_PUBLISH))]):
    a = db.get(Announcement, announcement_id)
    if not a:
        raise NotFound("Update not found")
    svc.withdraw(db, user, a)
    audit.record(db, "announcement.withdrawn", actor=user, entity_type="announcement", entity_id=a.id, request=request)
    db.commit()
    db.refresh(a)
    return _staff_view(a, user, datetime.now(UTC))


# ------------------------------------------------------------ citizens' update preferences


class PreferencesIn(BaseModel):
    enabled: bool
    topics: list[str]


def _profile(db, user: User) -> CitizenProfile:
    if user.role.code != R.CITIZEN:
        raise Forbidden("Update preferences apply to citizen accounts")
    p = db.scalar(select(CitizenProfile).where(CitizenProfile.user_id == user.id))
    if not p:
        p = CitizenProfile(user_id=user.id, notification_preferences={})
        db.add(p)
        db.flush()
    return p


def _prefs_out(db, p: CitizenProfile) -> dict:
    w = db.get(Ward, p.ward_id) if p.ward_id else None
    raw = p.notification_preferences or {}
    return {
        "city_updates": svc.preferences(p),
        "categories": [{"code": k, "label": v} for k, v in svc.CATEGORIES.items()],
        "ward": {"id": w.id, "number": w.number, "name": w.name} if w else None,
        "channels": {"in_app": True, "sms": bool(raw.get("sms")), "whatsapp": bool(raw.get("whatsapp")), "email": bool(raw.get("email"))},
        "note": "Urgent safety updates are always shown in the app. SMS, WhatsApp and email are not connected yet.",
    }


@router.get("/notifications/preferences", tags=["notifications"])
def get_preferences(db: DB, user: CurrentUser):
    p = _profile(db, user)
    db.commit()
    return _prefs_out(db, p)


@router.put("/notifications/preferences", tags=["notifications"])
def put_preferences(body: PreferencesIn, db: DB, user: CurrentUser):
    p = _profile(db, user)
    prefs = dict(p.notification_preferences or {})
    prefs["city_updates"] = {"enabled": body.enabled, "topics": [t for t in body.topics if t in svc.CATEGORIES]}
    p.notification_preferences = prefs
    db.commit()
    return _prefs_out(db, p)

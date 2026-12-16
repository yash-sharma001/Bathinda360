"""Departments, wards, staff directory, user administration, notifications, settings, audit."""

import json
import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from geoalchemy2.shape import to_shape
from pydantic import BaseModel, EmailStr, Field
from shapely.geometry import mapping
from sqlalchemy import func, or_, select

from app.core.deps import DB, CurrentUser, require
from app.core.errors import AppError, Conflict, NotFound
from app.core.rbac import P, R
from app.core.security import hash_password
from app.models import (
    AuditLog,
    Department,
    EscalationRule,
    Notification,
    Role,
    SystemSetting,
    User,
    Ward,
)
from app.schemas.common import ORM, CodeRef, Page, WardRef
from app.services import audit
from app.services import notifications as notif

router = APIRouter()


# ---------------------------------------------------------------- reference


class DepartmentOut(ORM):
    id: uuid.UUID
    code: str
    name: str
    name_pa: str | None
    name_hi: str | None
    authority: str
    is_demo: bool


class WardOut(WardRef):
    zone: str | None
    boundary_source: str
    boundary_note: str | None


@router.get("/wards/locate", tags=["reference"])
def locate_ward(db: DB, _: CurrentUser, lat: Annotated[float, Query(ge=-90, le=90)], lng: Annotated[float, Query(ge=-180, le=180)]):
    """Which ward contains this point (used to pre-fill the ward when a citizen drops a pin)."""
    from app.services.complaints import find_ward, validate_location
    validate_location(lat, lng)
    w = find_ward(db, lat, lng)
    if not w:
        return {"ward": None, "message": "This point is not inside any ward boundary on record. Please choose your ward."}
    return {"ward": {"id": str(w.id), "number": w.number, "name": w.name, "is_demo": w.is_demo, "boundary_source": w.boundary_source}}


@router.get("/departments", response_model=list[DepartmentOut], tags=["reference"])
def departments(db: DB, _: CurrentUser):
    return db.scalars(select(Department).where(Department.is_active.is_(True)).order_by(Department.name)).all()


@router.get("/wards", response_model=list[WardOut], tags=["reference"])
def wards(db: DB):
    """Public: ward list for registration and complaint forms."""
    return db.scalars(select(Ward).order_by(Ward.number)).all()


@router.get("/gis/wards", tags=["gis"])
def ward_geojson(db: DB):
    """Ward boundaries as GeoJSON. Each feature states whether the boundary is DEMO or OFFICIAL."""
    feats = []
    for w in db.scalars(select(Ward).order_by(Ward.number)):
        if w.boundary is None:
            continue
        feats.append({
            "type": "Feature",
            "geometry": mapping(to_shape(w.boundary)),
            "properties": {"id": str(w.id), "number": w.number, "name": w.name, "zone": w.zone,
                           "boundary_source": w.boundary_source, "boundary_note": w.boundary_note, "is_demo": w.is_demo},
        })
    return {"type": "FeatureCollection", "features": feats}


# ------------------------------------------------------------------- users


class UserOut(ORM):
    id: uuid.UUID
    email: str
    full_name: str
    phone: str | None
    designation: str | None
    is_active: bool
    is_demo: bool
    role: CodeRef
    department: CodeRef | None
    ward: WardRef | None
    last_login_at: datetime | None


class UserCreate(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=150)
    password: str = Field(min_length=10, max_length=128)
    role_code: str
    department_id: uuid.UUID | None = None
    ward_id: uuid.UUID | None = None
    designation: str | None = Field(None, max_length=120)
    phone: str | None = Field(None, pattern=r"^\+?[0-9]{10,13}$")


class UserUpdate(BaseModel):
    full_name: str | None = Field(None, min_length=2, max_length=150)
    role_code: str | None = None
    department_id: uuid.UUID | None = None
    ward_id: uuid.UUID | None = None
    designation: str | None = None
    is_active: bool | None = None


@router.get("/users", response_model=Page[UserOut], tags=["users"])
def list_users(
    db: DB,
    user: Annotated[User, Depends(require(P.USERS_READ, P.COMPLAINT_ASSIGN, any_of=True))],
    role: str | None = None,
    department_id: uuid.UUID | None = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 50,
):
    qry = select(User).join(Role)
    if role:
        qry = qry.where(Role.code == role)
    else:
        qry = qry.where(Role.code != R.CITIZEN)  # staff directory; citizens are not listed
    if department_id:
        qry = qry.where(User.department_id == department_id)
    # Department heads only see their own department's staff.
    if P.USERS_MANAGE not in user.permission_codes and P.COMPLAINT_READ_ALL not in user.permission_codes:
        qry = qry.where(User.department_id == user.department_id)
    if role == R.CITIZEN and P.USERS_MANAGE not in user.permission_codes:
        qry = qry.where(False)
    if q:
        qry = qry.where(User.full_name.ilike(f"%{q}%") | User.email.ilike(f"%{q}%"))
    total = db.scalar(select(func.count()).select_from(qry.subquery()))
    items = db.scalars(qry.order_by(User.full_name).offset((page - 1) * page_size).limit(page_size)).unique().all()
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.post("/users", response_model=UserOut, status_code=201, tags=["users"])
def create_user(body: UserCreate, request: Request, db: DB, admin: Annotated[User, Depends(require(P.USERS_MANAGE))]):
    if db.scalar(select(User.id).where(func.lower(User.email) == body.email.lower())):
        raise Conflict("Email already registered")
    role = db.scalar(select(Role).where(Role.code == body.role_code))
    if not role:
        raise AppError("Unknown role", code="validation_error", status_code=422)
    if role.code in (R.DEPARTMENT_HEAD, R.FIELD_OFFICER) and not body.department_id:
        raise AppError("Department is required for this role", code="validation_error", status_code=422)
    u = User(email=body.email.lower(), full_name=body.full_name, password_hash=hash_password(body.password), role_id=role.id,
             department_id=body.department_id, ward_id=body.ward_id, designation=body.designation, phone=body.phone)
    db.add(u)
    db.flush()
    audit.record(db, "user.create", actor=admin, entity_type="user", entity_id=u.id,
                 after={"email": u.email, "role": role.code}, request=request)
    db.commit()
    db.refresh(u)
    return u


@router.patch("/users/{user_id}", response_model=UserOut, tags=["users"])
def update_user(user_id: uuid.UUID, body: UserUpdate, request: Request, db: DB, admin: Annotated[User, Depends(require(P.USERS_MANAGE))]):
    u = db.get(User, user_id)
    if not u:
        raise NotFound("User not found")
    before = {"role": u.role.code, "is_active": u.is_active, "department_id": str(u.department_id) if u.department_id else None}
    data = body.model_dump(exclude_unset=True)
    if "role_code" in data:
        role = db.scalar(select(Role).where(Role.code == data.pop("role_code")))
        if not role:
            raise AppError("Unknown role", code="validation_error", status_code=422)
        u.role_id = role.id
    if u.id == admin.id and data.get("is_active") is False:
        raise AppError("You cannot deactivate your own account", code="validation_error", status_code=422)
    for k, v in data.items():
        setattr(u, k, v)
    db.flush()
    db.refresh(u)
    audit.record(db, "user.update", actor=admin, entity_type="user", entity_id=u.id, before=before,
                 after={"role": u.role.code, "is_active": u.is_active}, request=request)
    db.commit()
    return u


@router.get("/roles", tags=["users"])
def roles(db: DB, _: Annotated[User, Depends(require(P.USERS_READ))]):
    return [{"code": r.code, "name": r.name, "description": r.description, "permissions": sorted(p.code for p in r.permissions)}
            for r in db.scalars(select(Role).order_by(Role.name))]


# ------------------------------------------------------------ notifications


class NotificationOut(ORM):
    id: uuid.UUID
    channel: str
    status: str
    title: str
    body: str
    link: str | None
    entity_type: str | None
    delivery_detail: str | None
    created_at: datetime
    read_at: datetime | None


@router.get("/notifications", tags=["notifications"])
def my_notifications(db: DB, user: CurrentUser, unread_only: bool = False,
                     kind: Annotated[str | None, Query(pattern=r"^(updates|activity)$")] = None,
                     channel: Annotated[str | None, Query(pattern=r"^(IN_APP|EMAIL|SMS|WHATSAPP)$")] = None,
                     page: Annotated[int, Query(ge=1)] = 1, page_size: Annotated[int, Query(ge=1, le=100)] = 20):
    q = select(Notification).where(Notification.user_id == user.id)
    if unread_only:
        q = q.where(Notification.channel == "IN_APP", Notification.status == "UNREAD")
    if channel:
        q = q.where(Notification.channel == channel)
    if kind == "updates":
        q = q.where(Notification.entity_type == "announcement")
    elif kind == "activity":
        q = q.where(or_(Notification.entity_type.is_(None), Notification.entity_type != "announcement"))
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    unread = db.scalar(select(func.count(Notification.id)).where(Notification.user_id == user.id, Notification.channel == "IN_APP",
                                                                Notification.status == "UNREAD"))
    items = db.scalars(q.order_by(Notification.created_at.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    unread_updates = db.scalar(select(func.count(Notification.id)).where(Notification.user_id == user.id, Notification.channel == "IN_APP",
                                                                        Notification.status == "UNREAD", Notification.entity_type == "announcement"))
    return {"items": [NotificationOut.model_validate(n) for n in items], "total": total, "unread": unread, "unread_updates": unread_updates,
            "page": page, "page_size": page_size, "channels": notif.adapter_status()}


@router.post("/notifications/{notification_id}/read", status_code=204, tags=["notifications"])
def mark_read(notification_id: uuid.UUID, db: DB, user: CurrentUser):
    n = db.get(Notification, notification_id)
    if not n or n.user_id != user.id:
        raise NotFound("Notification not found")
    if n.status == "UNREAD":
        n.status, n.read_at = "READ", datetime.now(UTC)
        db.commit()


@router.post("/notifications/read-all", status_code=204, tags=["notifications"])
def mark_all_read(db: DB, user: CurrentUser):
    for n in db.scalars(select(Notification).where(Notification.user_id == user.id, Notification.status == "UNREAD")):
        n.status, n.read_at = "READ", datetime.now(UTC)
    db.commit()


# ------------------------------------------------------------ settings / SLA


@router.get("/settings", tags=["admin"])
def get_settings_list(db: DB, _: Annotated[User, Depends(require(P.SETTINGS_MANAGE, P.SLA_MANAGE, any_of=True))]):
    return [{"key": s.key, "value": s.value, "description": s.description, "updated_at": s.updated_at}
            for s in db.scalars(select(SystemSetting).order_by(SystemSetting.key))]


class SettingIn(BaseModel):
    value: dict


@router.put("/settings/{key}", tags=["admin"])
def put_setting(key: str, body: SettingIn, request: Request, db: DB, admin: Annotated[User, Depends(require(P.SETTINGS_MANAGE))]):
    s = db.get(SystemSetting, key)
    if not s:
        raise NotFound("Unknown setting")
    if len(json.dumps(body.value)) > 5000:
        raise AppError("Value too large", code="validation_error", status_code=422)
    before = s.value
    s.value, s.updated_by_id = body.value, admin.id
    audit.record(db, "settings.update", actor=admin, entity_type="system_setting", entity_id=key, before=before, after=body.value, request=request)
    db.commit()
    return {"key": s.key, "value": s.value}


@router.get("/escalation-rules", tags=["admin"])
def escalation_rules(db: DB, _: Annotated[User, Depends(require(P.SLA_MANAGE, P.AUDIT_READ, any_of=True))]):
    return [{"id": str(r.id), "name": r.name, "level": r.level, "hours_after_sla": r.hours_after_sla,
             "escalate_to_role": r.escalate_to_role, "priority": r.priority, "is_active": r.is_active}
            for r in db.scalars(select(EscalationRule).order_by(EscalationRule.level))]


class EscalationRuleIn(BaseModel):
    hours_after_sla: int = Field(ge=0, le=24 * 30)
    is_active: bool


@router.patch("/escalation-rules/{rule_id}", tags=["admin"])
def update_rule(rule_id: uuid.UUID, body: EscalationRuleIn, request: Request, db: DB,
                actor: Annotated[User, Depends(require(P.SLA_MANAGE))]):
    r = db.get(EscalationRule, rule_id)
    if not r:
        raise NotFound("Rule not found")
    before = {"hours_after_sla": r.hours_after_sla, "is_active": r.is_active}
    r.hours_after_sla, r.is_active = body.hours_after_sla, body.is_active
    audit.record(db, "escalation_rule.update", actor=actor, entity_type="escalation_rule", entity_id=r.id,
                 before=before, after=body.model_dump(), request=request)
    db.commit()
    return {"id": str(r.id), **body.model_dump()}


# -------------------------------------------------------------------- audit


@router.get("/audit-logs", tags=["admin"])
def audit_logs(db: DB, _: Annotated[User, Depends(require(P.AUDIT_READ))],
               action: str | None = None, entity_type: str | None = None, entity_id: str | None = None,
               actor_id: uuid.UUID | None = None,
               page: Annotated[int, Query(ge=1)] = 1, page_size: Annotated[int, Query(ge=1, le=100)] = 50):
    q = select(AuditLog, User.full_name).outerjoin(User, User.id == AuditLog.actor_id)
    if action:
        q = q.where(AuditLog.action.ilike(f"{action}%"))
    if entity_type:
        q = q.where(AuditLog.entity_type == entity_type)
    if entity_id:
        q = q.where(AuditLog.entity_id == entity_id)
    if actor_id:
        q = q.where(AuditLog.actor_id == actor_id)
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    rows = db.execute(q.order_by(AuditLog.created_at.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    return {
        "items": [{"id": str(a.id), "created_at": a.created_at, "actor_name": name, "actor_role": a.actor_role, "action": a.action,
                   "entity_type": a.entity_type, "entity_id": a.entity_id, "before": a.before, "after": a.after,
                   "ip_address": str(a.ip_address) if a.ip_address else None, "request_id": a.request_id} for a, name in rows],
        "total": total, "page": page, "page_size": page_size,
    }

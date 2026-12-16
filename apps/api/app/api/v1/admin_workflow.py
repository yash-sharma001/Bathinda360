"""Departments, complaint categories (routing) and field-officer availability.

Departments and categories are data, not code: dashboards, queues, routing, auto-assignment and the
rule-based classifier all read them from the database, so a department created here works end to end.
Nothing is deleted: departments and categories are deactivated, which keeps every past complaint intact.
"""

import re
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
import secrets

from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy import func, select

from app.core.deps import DB, CurrentUser, require
from app.core.errors import AppError, Conflict, Forbidden, NotFound
from app.core.rbac import P, R
from app.core.security import hash_password
from app.models import Complaint, ComplaintCategory, Department, Role, User, Ward
from app.models import ComplaintStatus as S
from app.services import audit, workflow

router = APIRouter(tags=["admin"])

AUTHORITIES = ("MC", "BDA", "OTHER")


def _code_from(name: str) -> str:
    code = re.sub(r"[^A-Z0-9]+", "_", name.upper()).strip("_")
    return code[:40] or "DEPT"


def _unique_code(db, model, base: str, limit: int) -> str:
    code, n = base[:limit], 2
    while db.scalar(select(model.id).where(model.code == code)):
        suffix = f"_{n}"
        code, n = base[: limit - len(suffix)] + suffix, n + 1
    return code


# ------------------------------------------------------------------ departments


class DepartmentAdminOut(BaseModel):
    id: uuid.UUID
    code: str
    name: str
    name_pa: str | None
    name_hi: str | None
    description: str | None
    authority: str
    is_active: bool
    is_demo: bool
    auto_assign: bool
    max_open_per_officer: int
    officers: int
    officers_on_duty: int
    heads: int
    categories: int
    open_complaints: int


class DepartmentIn(BaseModel):
    name: str = Field(min_length=3, max_length=150)
    name_pa: str | None = Field(None, max_length=150)
    name_hi: str | None = Field(None, max_length=150)
    description: str | None = Field(None, max_length=1000)
    authority: str = Field("MC", pattern="^(MC|BDA|OTHER)$")
    auto_assign: bool = True
    max_open_per_officer: int = Field(12, ge=1, le=200)


class DepartmentUpdate(BaseModel):
    name: str | None = Field(None, min_length=3, max_length=150)
    name_pa: str | None = Field(None, max_length=150)
    name_hi: str | None = Field(None, max_length=150)
    description: str | None = Field(None, max_length=1000)
    is_active: bool | None = None
    auto_assign: bool | None = None
    max_open_per_officer: int | None = Field(None, ge=1, le=200)


def _dept_out(db, d: Department) -> dict:
    from app.models import Role

    staff = db.execute(select(Role.code, User.duty_status, func.count(User.id)).join(Role, User.role_id == Role.id)
                       .where(User.department_id == d.id, User.is_active.is_(True)).group_by(Role.code, User.duty_status)).all()
    officers = sum(n for role, _, n in staff if role == R.FIELD_OFFICER)
    on_duty = sum(n for role, duty, n in staff if role == R.FIELD_OFFICER and duty == "ON_DUTY")
    heads = sum(n for role, _, n in staff if role == R.DEPARTMENT_HEAD)
    cats = db.scalar(select(func.count(ComplaintCategory.id)).where(ComplaintCategory.department_id == d.id,
                                                                    ComplaintCategory.is_active.is_(True))) or 0
    open_ = db.scalar(select(func.count(Complaint.id)).where(Complaint.department_id == d.id, Complaint.status.in_(S.OPEN))) or 0
    return {**{k: getattr(d, k) for k in ("id", "code", "name", "name_pa", "name_hi", "description", "authority", "is_active",
                                           "is_demo", "auto_assign", "max_open_per_officer")},
            "officers": officers, "officers_on_duty": on_duty, "heads": heads, "categories": cats, "open_complaints": open_}


@router.get("/admin/departments", response_model=list[DepartmentAdminOut])
def admin_departments(db: DB, _: Annotated[User, Depends(require(P.DEPARTMENTS_MANAGE, P.SLA_MANAGE, any_of=True))]):
    return [_dept_out(db, d) for d in db.scalars(select(Department).order_by(Department.is_active.desc(), Department.name))]


@router.post("/admin/departments", response_model=DepartmentAdminOut, status_code=201)
def create_department(body: DepartmentIn, request: Request, db: DB, actor: Annotated[User, Depends(require(P.DEPARTMENTS_MANAGE))]):
    if db.scalar(select(Department.id).where(func.lower(Department.name) == body.name.strip().lower())):
        raise Conflict("A department with this name already exists")
    d = Department(code=_unique_code(db, Department, _code_from(body.name), 40), name=body.name.strip(),
                   name_pa=body.name_pa, name_hi=body.name_hi, description=body.description, authority=body.authority,
                   auto_assign=body.auto_assign, max_open_per_officer=body.max_open_per_officer, is_demo=False)
    db.add(d)
    db.flush()
    audit.record(db, "department.create", actor=actor, entity_type="department", entity_id=d.id,
                 after={"code": d.code, "name": d.name}, request=request)
    db.commit()
    return _dept_out(db, d)


@router.patch("/admin/departments/{department_id}", response_model=DepartmentAdminOut)
def update_department(department_id: uuid.UUID, body: DepartmentUpdate, request: Request, db: DB,
                      actor: Annotated[User, Depends(require(P.DEPARTMENTS_MANAGE))]):
    d = db.get(Department, department_id)
    if not d:
        raise NotFound("Department not found")
    data = body.model_dump(exclude_unset=True)
    if "name" in data and data["name"]:
        clash = db.scalar(select(Department.id).where(func.lower(Department.name) == data["name"].strip().lower(), Department.id != d.id))
        if clash:
            raise Conflict("A department with this name already exists")
        data["name"] = data["name"].strip()
    if data.get("is_active") is False and d.is_active:
        active_cats = db.scalar(select(func.count(ComplaintCategory.id)).where(ComplaintCategory.department_id == d.id,
                                                                               ComplaintCategory.is_active.is_(True))) or 0
        if active_cats:
            raise AppError(f"Move or deactivate this department's {active_cats} active complaint categories first, "
                           "so new complaints still have somewhere to go.", code="department_in_use", status_code=422)
    before = {k: getattr(d, k) for k in data}
    for k, v in data.items():
        setattr(d, k, v)
    audit.record(db, "department.update", actor=actor, entity_type="department", entity_id=d.id, before=before, after=data, request=request)
    db.flush()
    if data.get("auto_assign") is True:
        workflow.assign_waiting(db, d.id)
    db.commit()
    return _dept_out(db, d)


# ------------------------------------------------------------------ complaint categories


class CategoryAdminOut(BaseModel):
    id: uuid.UUID
    code: str
    name: str
    name_pa: str | None
    name_hi: str | None
    department_id: uuid.UUID | None
    department_name: str | None
    default_priority: str
    sla_hours: int
    keywords: list[str]
    authority: str
    is_active: bool
    is_demo: bool
    open_complaints: int


def _clean_keywords(v):
    if v is None:
        return v
    if isinstance(v, str):
        v = v.split(",")
    out, seen = [], set()
    for k in v:
        k = str(k).strip().lower()
        if k and k not in seen and len(k) <= 80:
            seen.add(k)
            out.append(k)
    if len(out) > 80:
        raise ValueError("At most 80 keywords")
    return out


class CategoryIn(BaseModel):
    name: str = Field(min_length=3, max_length=150)
    name_pa: str | None = Field(None, max_length=150)
    name_hi: str | None = Field(None, max_length=150)
    department_id: uuid.UUID
    default_priority: str = Field("MEDIUM", pattern="^(LOW|MEDIUM|HIGH|CRITICAL)$")
    sla_hours: int = Field(72, ge=1, le=24 * 60)
    keywords: list[str] = Field(default_factory=list)
    authority: str = Field("MC", pattern="^(MC|BDA|OTHER)$")

    @field_validator("keywords", mode="before")
    @classmethod
    def _kw(cls, v):
        return _clean_keywords(v)


class CategoryUpdate(BaseModel):
    name: str | None = Field(None, min_length=3, max_length=150)
    name_pa: str | None = Field(None, max_length=150)
    name_hi: str | None = Field(None, max_length=150)
    department_id: uuid.UUID | None = None
    default_priority: str | None = Field(None, pattern="^(LOW|MEDIUM|HIGH|CRITICAL)$")
    sla_hours: int | None = Field(None, ge=1, le=24 * 60)
    keywords: list[str] | None = None
    authority: str | None = Field(None, pattern="^(MC|BDA|OTHER)$")
    is_active: bool | None = None

    @field_validator("keywords", mode="before")
    @classmethod
    def _kw(cls, v):
        return _clean_keywords(v)


def _cat_out(db, c: ComplaintCategory) -> dict:
    open_ = db.scalar(select(func.count(Complaint.id)).where(Complaint.category_id == c.id, Complaint.status.in_(S.OPEN))) or 0
    return {**{k: getattr(c, k) for k in ("id", "code", "name", "name_pa", "name_hi", "department_id", "default_priority", "sla_hours",
                                           "authority", "is_active", "is_demo")},
            "keywords": list(c.keywords or []), "department_name": c.department.name if c.department else None, "open_complaints": open_}


def _check_department(db, department_id: uuid.UUID) -> Department:
    d = db.get(Department, department_id)
    if not d or not d.is_active:
        raise AppError("Choose an active department", code="validation_error", status_code=422)
    return d


@router.get("/admin/complaint-categories", response_model=list[CategoryAdminOut])
def admin_categories(db: DB, _: Annotated[User, Depends(require(P.DEPARTMENTS_MANAGE, P.SLA_MANAGE, any_of=True))],
                     department_id: Annotated[uuid.UUID | None, Query()] = None):
    q = select(ComplaintCategory)
    if department_id:
        q = q.where(ComplaintCategory.department_id == department_id)
    return [_cat_out(db, c) for c in db.scalars(q.order_by(ComplaintCategory.is_active.desc(), ComplaintCategory.name)).unique()]


@router.post("/admin/complaint-categories", response_model=CategoryAdminOut, status_code=201)
def create_category(body: CategoryIn, request: Request, db: DB, actor: Annotated[User, Depends(require(P.DEPARTMENTS_MANAGE))]):
    _check_department(db, body.department_id)
    if db.scalar(select(ComplaintCategory.id).where(func.lower(ComplaintCategory.name) == body.name.strip().lower())):
        raise Conflict("A category with this name already exists")
    c = ComplaintCategory(code=_unique_code(db, ComplaintCategory, _code_from(body.name), 50), name=body.name.strip(),
                          name_pa=body.name_pa, name_hi=body.name_hi, department_id=body.department_id,
                          default_priority=body.default_priority, sla_hours=body.sla_hours, keywords=body.keywords,
                          authority=body.authority, is_demo=False)
    db.add(c)
    db.flush()
    db.refresh(c)
    audit.record(db, "category.create", actor=actor, entity_type="complaint_category", entity_id=c.id,
                 after={"code": c.code, "name": c.name, "department_id": str(c.department_id)}, request=request)
    db.commit()
    return _cat_out(db, c)


@router.patch("/complaint-categories/{category_id}", response_model=CategoryAdminOut)
def update_category(category_id: uuid.UUID, body: CategoryUpdate, request: Request, db: DB,
                    actor: Annotated[User, Depends(require(P.DEPARTMENTS_MANAGE, P.SLA_MANAGE, any_of=True))]):
    c = db.get(ComplaintCategory, category_id)
    if not c:
        raise NotFound("Category not found")
    data = body.model_dump(exclude_unset=True)
    structural = set(data) - {"sla_hours", "default_priority"}
    if structural and P.DEPARTMENTS_MANAGE not in actor.permission_codes:
        raise Forbidden("You can change deadlines and priority only", details={"required": [P.DEPARTMENTS_MANAGE]})
    if data.get("department_id"):
        _check_department(db, data["department_id"])
    if "department_id" in data and data["department_id"] is None:
        raise AppError("A category must belong to a department", code="validation_error", status_code=422)
    if data.get("name"):
        clash = db.scalar(select(ComplaintCategory.id).where(func.lower(ComplaintCategory.name) == data["name"].strip().lower(),
                                                             ComplaintCategory.id != c.id))
        if clash:
            raise Conflict("A category with this name already exists")
        data["name"] = data["name"].strip()
    if data.get("is_active") is False and c.code == "OTHER":
        raise AppError("The 'Other' category is the classifier's fallback and cannot be deactivated", code="validation_error", status_code=422)
    before = {k: (str(v) if isinstance(v, uuid.UUID) else v) for k, v in ((k, getattr(c, k)) for k in data)}
    for k, v in data.items():
        setattr(c, k, v)
    db.flush()
    db.refresh(c)
    after = {k: (str(v) if isinstance(v, uuid.UUID) else v) for k, v in data.items()}
    audit.record(db, "sla.update" if not structural else "category.update", actor=actor, entity_type="complaint_category",
                 entity_id=c.id, before=before, after=after, request=request)
    db.commit()
    return _cat_out(db, c)


# ------------------------------------------------------------------ field-officer availability


class DutyIn(BaseModel):
    duty_status: str = Field(pattern="^(ON_DUTY|OFF_DUTY|ON_LEAVE)$")


def _can_manage_staff(user: User, department_id: uuid.UUID) -> bool:
    perms = user.permission_codes
    return P.USERS_MANAGE in perms or (P.COMPLAINT_ASSIGN in perms and (P.COMPLAINT_READ_ALL in perms or user.department_id == department_id))


@router.get("/departments/{department_id}/officers")
def department_officer_board(department_id: uuid.UUID, db: DB, user: CurrentUser, include_inactive: bool = False):
    """Availability and open workload of a department's field officers (optionally with deactivated accounts)."""
    perms = user.permission_codes
    if not (P.COMPLAINT_READ_ALL in perms or P.USERS_MANAGE in perms
            or (P.COMPLAINT_ASSIGN in perms and user.department_id == department_id)):
        raise Forbidden("You can view the officers of your own department only")
    if not db.get(Department, department_id):
        raise NotFound("Department not found")
    rows = [{**r, "is_active": True, "email": None} for r in workflow.officer_board(db, department_id)]
    if _can_manage_staff(user, department_id):
        emails = dict(db.execute(select(User.id, User.email).where(User.id.in_([r["id"] for r in rows]))).all()) if rows else {}
        for r in rows:
            r["email"] = emails.get(r["id"])
    if include_inactive and _can_manage_staff(user, department_id):
        for o in db.scalars(select(User).join(Role).where(Role.code == R.FIELD_OFFICER, User.department_id == department_id,
                                                          User.is_active.is_(False)).order_by(User.full_name)).unique():
            rows.append({"id": o.id, "full_name": o.full_name, "designation": o.designation, "duty_status": o.duty_status,
                         "duty_updated_at": o.duty_updated_at, "open_jobs": 0, "capacity": 0, "available": False, "is_active": False,
                         "email": o.email, "ward": {"id": o.ward.id, "number": o.ward.number, "name": o.ward.name} if o.ward else None})
    return rows


class OfficerCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)
    email: EmailStr
    phone: str | None = Field(None, pattern=r"^\+?[0-9]{10,13}$")
    designation: str | None = Field(None, max_length=120)
    ward_id: uuid.UUID | None = Field(None, description="Home ward: auto-assignment prefers complaints from this ward")


class OfficerUpdate(BaseModel):
    designation: str | None = Field(None, max_length=120)
    ward_id: uuid.UUID | None = None
    is_active: bool | None = None


@router.post("/departments/{department_id}/officers", status_code=201)
def add_field_officer(department_id: uuid.UUID, body: OfficerCreate, request: Request, db: DB, user: CurrentUser):
    """A department head adds a field officer to their own department. A one-time temporary password is returned
    once (it is never stored in plain text); hand it over in person and ask the officer to change it."""
    if not _can_manage_staff(user, department_id):
        raise Forbidden("You can add staff to your own department only")
    dept = db.get(Department, department_id)
    if not dept or not dept.is_active:
        raise NotFound("Department not found")
    if db.scalar(select(User.id).where(func.lower(User.email) == body.email.lower())):
        raise Conflict("This email is already registered")
    if body.ward_id and not db.get(Ward, body.ward_id):
        raise AppError("Unknown ward", code="validation_error", status_code=422)
    role = db.scalar(select(Role).where(Role.code == R.FIELD_OFFICER))
    temp = "B360-" + secrets.token_urlsafe(9)
    o = User(email=body.email.lower(), full_name=body.full_name.strip(), phone=body.phone, designation=body.designation or "Field Officer",
             password_hash=hash_password(temp), role_id=role.id, department_id=dept.id, ward_id=body.ward_id, duty_status="ON_DUTY",
             is_demo=False)
    db.add(o)
    db.flush()
    audit.record(db, "user.create", actor=user, entity_type="user", entity_id=o.id,
                 after={"email": o.email, "role": R.FIELD_OFFICER, "department": dept.code}, request=request)
    assigned = workflow.assign_waiting(db, dept.id)  # the new officer can pick up complaints that were waiting
    db.commit()
    return {"id": str(o.id), "full_name": o.full_name, "email": o.email, "temporary_password": temp, "auto_assigned": assigned}


@router.patch("/departments/{department_id}/officers/{user_id}")
def update_field_officer(department_id: uuid.UUID, user_id: uuid.UUID, body: OfficerUpdate, request: Request, db: DB, user: CurrentUser):
    """Change an officer's home ward or designation, or deactivate / reactivate the account (never deleted)."""
    if not _can_manage_staff(user, department_id):
        raise Forbidden("You can manage staff of your own department only")
    o = db.get(User, user_id)
    if not o or o.department_id != department_id or o.role.code != R.FIELD_OFFICER:
        raise NotFound("Field officer not found")
    data = body.model_dump(exclude_unset=True)
    if data.get("ward_id") and not db.get(Ward, data["ward_id"]):
        raise AppError("Unknown ward", code="validation_error", status_code=422)
    before = {"designation": o.designation, "ward_id": str(o.ward_id) if o.ward_id else None, "is_active": o.is_active}
    for k in ("designation", "ward_id"):
        if k in data:
            setattr(o, k, data[k])
    requeued = 0
    if "is_active" in data and data["is_active"] != o.is_active:
        o.is_active = data["is_active"]
        db.flush()
        if not o.is_active:
            requeued = workflow._requeue_not_started(db, o, "DEACTIVATED")
        else:
            workflow.assign_waiting(db, department_id)
    audit.record(db, "user.update", actor=user, entity_type="user", entity_id=o.id, before=before,
                 after={k: str(v) if v is not None else None for k, v in data.items()}, request=request)
    db.commit()
    return {"id": str(o.id), "is_active": o.is_active, "requeued": requeued}


@router.put("/users/{user_id}/duty")
def set_duty_status(user_id: uuid.UUID, body: DutyIn, request: Request, db: DB, user: CurrentUser):
    """Officers set themselves on or off duty; department heads also record leave. Unstarted jobs of an officer
    who goes off duty are reassigned automatically; jobs waiting for an officer are assigned when one comes on duty."""
    officer = workflow.set_duty(db, user, user_id, body.duty_status, request=request)
    db.commit()
    return {"id": str(officer.id), "duty_status": officer.duty_status, "duty_updated_at": officer.duty_updated_at,
            **getattr(officer, "_duty_result", {"requeued": 0, "auto_assigned": 0})}

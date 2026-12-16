"""Sanitation, infrastructure and municipal-project endpoints.

Every record carries ``is_demo``. Vehicle positions are only ever *simulated* (``gps_source=SIMULATED``) when
DEMO_MODE is on; no device GPS integration exists yet, and the API says so explicitly.
"""

import math
import uuid
from datetime import UTC, date, datetime, time, timedelta, timezone
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request
from geoalchemy2.shape import from_shape, to_shape
from pydantic import BaseModel, Field
from shapely.geometry import Point
from sqlalchemy import case, func, select

from app.core.config import get_settings
from app.core.deps import DB, require
from app.core.errors import AppError, Forbidden, NotFound
from app.core.rbac import P
from app.models import (
    CollectionLog,
    Complaint,
    ComplaintCategory,
    InfrastructureAsset,
    InfrastructureIssue,
    MunicipalProject,
    ProjectFundRequest,
    ProjectExpenditure,
    ProjectMilestone,
    ProjectUpdate,
    Route,
    SanitationVehicle,
    SanitationWorker,
    User,
    Ward,
    WorkerAttendance,
)
from app.models import ComplaintStatus as S
from app.services import audit
from app.services.complaints import find_ward, validate_location

IST = timezone(timedelta(hours=5, minutes=30))
router = APIRouter()


def _today() -> date:
    return datetime.now(IST).date()


def _ward(w: Ward | None):
    return {"id": str(w.id), "number": w.number, "name": w.name, "is_demo": w.is_demo} if w else None


def _dept(d):
    return {"id": str(d.id), "code": d.code, "name": d.name} if d else None


def _page(db, q, page: int, page_size: int, ser):
    total = db.scalar(select(func.count()).select_from(q.order_by(None).subquery()))
    items = db.scalars(q.offset((page - 1) * page_size).limit(page_size)).unique().all()
    return {"items": [ser(x) for x in items], "total": total, "page": page, "page_size": page_size}


# ======================================================================= sanitation
SanRead = Annotated[User, Depends(require(P.SANITATION_READ))]
SanManage = Annotated[User, Depends(require(P.SANITATION_MANAGE))]


def _sanitation_writer(user: User) -> None:
    """Least privilege: only city-wide roles or the Sanitation department may write sanitation records."""
    if P.COMPLAINT_READ_ALL not in user.permission_codes and (not user.department or user.department.code != "SANITATION"):
        raise Forbidden("Only the Sanitation department can record collection or attendance")


def _simulated_position(route: Route | None, now: datetime) -> tuple[float, float, str] | None:
    """Deterministic DEMO position: interpolate along the route's stops by time of shift. Never presented as real GPS."""
    if not route or not route.stops:
        return None
    local = now.astimezone(IST)
    start = datetime.combine(local.date(), route.shift_start or time(6, 30), tzinfo=IST)
    end = datetime.combine(local.date(), route.shift_end or time(13, 0), tzinfo=IST)
    stops = route.stops
    if local < start or local > end or local.weekday() == 6:
        return stops[0]["lat"], stops[0]["lng"], "PARKED"
    frac = (local - start) / (end - start)
    # out-and-back along the stop list so the marker keeps moving through the shift
    pos = (math.sin(frac * math.pi * 2 - math.pi / 2) + 1) / 2 * (len(stops) - 1)
    i = min(int(pos), len(stops) - 2)
    t = pos - i
    a, b = stops[i], stops[i + 1]
    return a["lat"] + (b["lat"] - a["lat"]) * t, a["lng"] + (b["lng"] - a["lng"]) * t, "ON_ROUTE"


def _vehicle(v: SanitationVehicle, route: Route | None, now: datetime):
    pos = None
    if v.gps_source == "SIMULATED" and get_settings().demo_mode and v.status == "ACTIVE":
        sim = _simulated_position(route, now)
        if sim:
            pos = {"lat": round(sim[0], 6), "lng": round(sim[1], 6), "state": sim[2], "at": now, "simulated": True}
    elif v.gps_source == "DEVICE" and v.last_latitude is not None:
        pos = {"lat": v.last_latitude, "lng": v.last_longitude, "state": "REPORTED", "at": v.last_ping_at, "simulated": False}
    return {
        "id": str(v.id), "registration_no": v.registration_no, "vehicle_type": v.vehicle_type, "capacity_kg": v.capacity_kg,
        "status": v.status, "gps_source": v.gps_source, "ward": _ward(v.ward),
        "driver": {"id": str(v.driver.id), "full_name": v.driver.full_name} if v.driver else None,
        "route": {"id": str(route.id), "code": route.code, "name": route.name} if route else None,
        "position": pos, "is_demo": v.is_demo,
    }


@router.get("/sanitation/summary", tags=["sanitation"])
def sanitation_summary(db: DB, user: SanRead, days: Annotated[int, Query(ge=1, le=90)] = 30):
    today = _today()
    since = today - timedelta(days=days)
    log_rows = db.execute(
        select(CollectionLog.collection_date, CollectionLog.status, func.count())
        .where(CollectionLog.collection_date >= since).group_by(CollectionLog.collection_date, CollectionLog.status)
    ).all()
    by_day: dict[date, dict] = {}
    for d, st, n in log_rows:
        by_day.setdefault(d, {"date": d, "COMPLETED": 0, "PARTIAL": 0, "MISSED": 0})[st] = n
    trend = [by_day[k] for k in sorted(by_day)]
    totals = {k: sum(r[k] for r in trend) for k in ("COMPLETED", "PARTIAL", "MISSED")}
    scheduled = sum(totals.values())

    att_day = db.scalar(select(func.max(WorkerAttendance.attendance_date)).where(WorkerAttendance.attendance_date <= today))
    att = dict(db.execute(select(WorkerAttendance.status, func.count()).where(WorkerAttendance.attendance_date == att_day)
                          .group_by(WorkerAttendance.status)).all()) if att_day else {}
    workers = db.scalar(select(func.count()).select_from(SanitationWorker).where(SanitationWorker.is_active)) or 0
    veh = dict(db.execute(select(SanitationVehicle.status, func.count()).group_by(SanitationVehicle.status)).all())

    ward_rows = db.execute(
        select(Ward.id, Ward.number, Ward.name,
               func.count(CollectionLog.id),
               func.sum(case((CollectionLog.status == "MISSED", 1), else_=0)),
               func.sum(case((CollectionLog.status == "PARTIAL", 1), else_=0)))
        .join(CollectionLog, CollectionLog.ward_id == Ward.id).where(CollectionLog.collection_date >= since)
        .group_by(Ward.id, Ward.number, Ward.name).order_by(Ward.number)
    ).all()
    missed_cat = select(ComplaintCategory.id).where(ComplaintCategory.code == "GARBAGE_NOT_COLLECTED").scalar_subquery()
    missed_reports = db.scalar(select(func.count()).select_from(Complaint).where(
        Complaint.category_id == missed_cat, Complaint.created_at >= datetime.combine(since, time(0), tzinfo=IST))) or 0
    open_missed = db.scalar(select(func.count()).select_from(Complaint).where(Complaint.category_id == missed_cat, Complaint.status.in_(S.OPEN))) or 0
    latest = db.scalar(select(func.max(CollectionLog.collection_date)))
    demo = bool(db.scalar(select(func.count()).select_from(CollectionLog).where(CollectionLog.is_demo)))
    return {
        "period_days": days,
        "collection": {**totals, "scheduled": scheduled, "coverage_pct": round(100 * totals["COMPLETED"] / scheduled, 1) if scheduled else None},
        "trend": trend,
        "attendance": {"date": att_day, "workers": workers, **{k: att.get(k, 0) for k in ("PRESENT", "LATE", "LEAVE", "ABSENT")},
                       "present_pct": round(100 * (att.get("PRESENT", 0) + att.get("LATE", 0)) / max(1, sum(att.values())), 1) if att else None},
        "vehicles": {"total": sum(veh.values()), **veh},
        "by_ward": [{"ward_id": str(r[0]), "ward_number": r[1], "ward_name": r[2], "runs": r[3], "missed": int(r[4] or 0), "partial": int(r[5] or 0),
                     "completion_pct": round(100 * (r[3] - (r[4] or 0) - (r[5] or 0)) / r[3], 1) if r[3] else None} for r in ward_rows],
        "missed_pickup_reports": {"received": missed_reports, "open": open_missed},
        "provenance": {"latest_record_at": latest, "generated_at": datetime.now(UTC), "includes_demo_data": demo,
                       "notes": ["Collection logs are entered by supervisors or imported; no live vehicle telematics is connected."]},
    }


@router.get("/sanitation/vehicles", tags=["sanitation"])
def list_vehicles(db: DB, user: SanRead, ward_id: uuid.UUID | None = None):
    q = select(SanitationVehicle).order_by(SanitationVehicle.registration_no)
    if ward_id:
        q = q.where(SanitationVehicle.ward_id == ward_id)
    vehicles = db.scalars(q).unique().all()
    routes = {r.vehicle_id: r for r in db.scalars(select(Route).where(Route.is_active)).unique()}
    now = datetime.now(UTC)
    return {
        "items": [_vehicle(v, routes.get(v.id), now) for v in vehicles],
        "gps_mode": "SIMULATED_DEMO" if get_settings().demo_mode else "DEVICE_ONLY",
        "notice": "DEMO DATA — vehicle positions are simulated along demo routes. No GPS devices are connected."
        if get_settings().demo_mode else "Only positions reported by connected GPS devices are shown.",
    }


@router.get("/sanitation/routes", tags=["sanitation"])
def list_routes(db: DB, user: SanRead, ward_id: uuid.UUID | None = None):
    q = select(Route).order_by(Route.code)
    if ward_id:
        q = q.where(Route.ward_id == ward_id)
    routes = db.scalars(q).unique().all()
    today = _today()
    last = {r.route_id: r for r in db.scalars(select(CollectionLog).where(CollectionLog.collection_date >= today - timedelta(days=3))
                                               .order_by(CollectionLog.collection_date))}
    out = []
    for r in routes:
        coords = [[y, x] for x, y in to_shape(r.path).coords] if r.path is not None else []
        lg = last.get(r.id)
        out.append({"id": str(r.id), "code": r.code, "name": r.name, "ward": _ward(r.ward),
                    "vehicle": {"id": str(r.vehicle.id), "registration_no": r.vehicle.registration_no} if r.vehicle else None,
                    "schedule_days": r.schedule_days, "shift_start": r.shift_start, "shift_end": r.shift_end, "stops": r.stops,
                    "path": coords, "last_log": {"date": lg.collection_date, "status": lg.status} if lg else None,
                    "is_active": r.is_active, "is_demo": r.is_demo})
    return {"items": out}


class CollectionLogIn(BaseModel):
    route_id: uuid.UUID
    collection_date: date
    status: Literal["COMPLETED", "PARTIAL", "MISSED"]
    stops_covered: int | None = Field(None, ge=0, le=500)
    weight_kg: float | None = Field(None, ge=0, le=100000)
    notes: str | None = Field(None, max_length=1000)


def _log(x: CollectionLog):
    return {"id": str(x.id), "route": {"id": str(x.route.id), "code": x.route.code, "name": x.route.name}, "ward_id": str(x.ward_id) if x.ward_id else None,
            "collection_date": x.collection_date, "status": x.status, "started_at": x.started_at, "completed_at": x.completed_at,
            "stops_covered": x.stops_covered, "weight_kg": x.weight_kg, "notes": x.notes, "is_demo": x.is_demo}


@router.get("/sanitation/collection-logs", tags=["sanitation"])
def list_logs(db: DB, user: SanRead, ward_id: uuid.UUID | None = None, status: str | None = None,
              page: Annotated[int, Query(ge=1)] = 1, page_size: Annotated[int, Query(ge=1, le=100)] = 25):
    q = select(CollectionLog).order_by(CollectionLog.collection_date.desc(), CollectionLog.created_at.desc())
    if ward_id:
        q = q.where(CollectionLog.ward_id == ward_id)
    if status:
        q = q.where(CollectionLog.status == status)
    return _page(db, q, page, page_size, _log)


@router.post("/sanitation/collection-logs", status_code=201, tags=["sanitation"])
def create_log(body: CollectionLogIn, request: Request, db: DB, user: SanManage):
    _sanitation_writer(user)
    r = db.get(Route, body.route_id)
    if not r:
        raise NotFound("Route not found")
    if body.collection_date > _today():
        raise AppError("Collection date cannot be in the future", code="invalid_date", status_code=422)
    existing = db.scalar(select(CollectionLog).where(CollectionLog.route_id == r.id, CollectionLog.collection_date == body.collection_date))
    log = existing or CollectionLog(route_id=r.id, vehicle_id=r.vehicle_id, ward_id=r.ward_id, collection_date=body.collection_date)
    log.status, log.stops_covered, log.weight_kg, log.notes, log.logged_by_id = body.status, body.stops_covered, body.weight_kg, body.notes, user.id
    log.is_demo = False
    if not existing:
        db.add(log)
    db.flush()
    audit.record(db, "sanitation.log_collection", actor=user, entity_type="collection_log", entity_id=log.id, after=body.model_dump(mode="json"), request=request)
    db.commit()
    db.refresh(log)
    return _log(log)


@router.get("/sanitation/attendance", tags=["sanitation"])
def attendance(db: DB, user: SanRead, on: date | None = None, ward_id: uuid.UUID | None = None):
    day = on or _today()
    q = select(SanitationWorker, WorkerAttendance).outerjoin(
        WorkerAttendance, (WorkerAttendance.worker_id == SanitationWorker.id) & (WorkerAttendance.attendance_date == day)
    ).where(SanitationWorker.is_active).order_by(SanitationWorker.employee_code)
    if ward_id:
        q = q.where(SanitationWorker.ward_id == ward_id)
    rows = db.execute(q).unique().all()
    # Worker phone numbers are personal data and are not returned here.
    return {"date": day, "items": [{"worker_id": str(w.id), "employee_code": w.employee_code, "full_name": w.full_name, "role": w.role,
                                    "ward": _ward(w.ward), "status": a.status if a else None, "check_in_at": a.check_in_at if a else None,
                                    "source": a.source if a else None, "is_demo": w.is_demo} for w, a in rows]}


class AttendanceIn(BaseModel):
    worker_id: uuid.UUID
    on: date
    status: Literal["PRESENT", "ABSENT", "LEAVE", "LATE"]


@router.post("/sanitation/attendance", tags=["sanitation"])
def mark_attendance(body: AttendanceIn, request: Request, db: DB, user: SanManage):
    _sanitation_writer(user)
    if body.on > _today():
        raise AppError("Attendance cannot be marked for a future date", code="invalid_date", status_code=422)
    w = db.get(SanitationWorker, body.worker_id)
    if not w:
        raise NotFound("Worker not found")
    a = db.scalar(select(WorkerAttendance).where(WorkerAttendance.worker_id == w.id, WorkerAttendance.attendance_date == body.on))
    before = {"status": a.status} if a else None
    if not a:
        a = WorkerAttendance(worker_id=w.id, attendance_date=body.on, is_demo=w.is_demo)
        db.add(a)
    a.status, a.marked_by_id, a.source = body.status, user.id, "MANUAL"
    a.check_in_at = datetime.now(UTC) if body.status in ("PRESENT", "LATE") and body.on == _today() else a.check_in_at
    db.flush()
    audit.record(db, "sanitation.mark_attendance", actor=user, entity_type="worker_attendance", entity_id=a.id, before=before, after={"status": body.status, "date": str(body.on)}, request=request)
    db.commit()
    return {"worker_id": str(w.id), "date": body.on, "status": a.status}


# =================================================================== infrastructure
InfraRead = Annotated[User, Depends(require(P.INFRA_READ))]
InfraManage = Annotated[User, Depends(require(P.INFRA_MANAGE))]


def _asset(a: InfrastructureAsset):
    return {"id": str(a.id), "asset_code": a.asset_code, "asset_type": a.asset_type, "name": a.name, "ward": _ward(a.ward),
            "latitude": a.latitude, "longitude": a.longitude, "condition": a.condition, "installed_on": a.installed_on,
            "last_inspected_at": a.last_inspected_at, "attributes": a.attributes, "is_demo": a.is_demo}


def _issue(i: InfrastructureIssue):
    return {"id": str(i.id), "reference_no": i.reference_no, "record_type": i.record_type, "issue_type": i.issue_type,
            "asset": {"id": str(i.asset.id), "asset_code": i.asset.asset_code, "name": i.asset.name, "asset_type": i.asset.asset_type} if i.asset else None,
            "complaint_id": str(i.complaint_id) if i.complaint_id else None, "ward": _ward(i.ward), "department": _dept(i.department),
            "severity": i.severity, "status": i.status, "description": i.description, "latitude": i.latitude, "longitude": i.longitude,
            "inspected_at": i.inspected_at, "inspection_notes": i.inspection_notes, "resolved_at": i.resolved_at,
            "resolution_notes": i.resolution_notes, "cost_estimate": float(i.cost_estimate) if i.cost_estimate is not None else None,
            "created_at": i.created_at, "updated_at": i.updated_at, "is_demo": i.is_demo}


def _infra_scope(q, user: User, model):
    """Department-scoped roles only see their own department's infrastructure records."""
    if P.COMPLAINT_READ_ALL not in user.permission_codes and user.department_id:
        q = q.where(model.department_id == user.department_id)
    return q


@router.get("/infrastructure/summary", tags=["infrastructure"])
def infra_summary(db: DB, user: InfraRead):
    aq = _infra_scope(select(InfrastructureAsset.asset_type, InfrastructureAsset.condition, func.count()), user, InfrastructureAsset)
    assets: dict[str, dict] = {}
    for t, c, n in db.execute(aq.group_by(InfrastructureAsset.asset_type, InfrastructureAsset.condition)).all():
        assets.setdefault(t, {"asset_type": t, "GOOD": 0, "FAIR": 0, "POOR": 0, "CRITICAL": 0, "total": 0})
        assets[t][c] = n
        assets[t]["total"] += n
    iq = _infra_scope(select(InfrastructureIssue.issue_type, InfrastructureIssue.status, func.count()), user, InfrastructureIssue)
    issues: dict[str, dict] = {}
    for t, s, n in db.execute(iq.group_by(InfrastructureIssue.issue_type, InfrastructureIssue.status)).all():
        issues.setdefault(t, {"issue_type": t, "OPEN": 0, "INSPECTED": 0, "IN_REPAIR": 0, "RESOLVED": 0})
        issues[t][s] = n
    latest = db.scalar(_infra_scope(select(func.max(InfrastructureIssue.updated_at)), user, InfrastructureIssue))
    demo = bool(db.scalar(select(func.count()).select_from(InfrastructureAsset).where(InfrastructureAsset.is_demo)))
    return {"assets": sorted(assets.values(), key=lambda r: -r["total"]), "issues": sorted(issues.values(), key=lambda r: r["issue_type"]),
            "provenance": {"latest_record_at": latest, "generated_at": datetime.now(UTC), "includes_demo_data": demo,
                           "notes": ["Asset register is DEMO data until the municipal asset inventory is supplied."] if demo else []}}


@router.get("/infrastructure/assets", tags=["infrastructure"])
def list_assets(db: DB, user: InfraRead, asset_type: str | None = None, condition: str | None = None, ward_id: uuid.UUID | None = None,
                q: Annotated[str | None, Query(max_length=100)] = None,
                page: Annotated[int, Query(ge=1)] = 1, page_size: Annotated[int, Query(ge=1, le=500)] = 25):
    qry = _infra_scope(select(InfrastructureAsset), user, InfrastructureAsset).order_by(InfrastructureAsset.asset_code)
    if asset_type:
        qry = qry.where(InfrastructureAsset.asset_type == asset_type)
    if condition:
        qry = qry.where(InfrastructureAsset.condition == condition)
    if ward_id:
        qry = qry.where(InfrastructureAsset.ward_id == ward_id)
    if q:
        qry = qry.where(InfrastructureAsset.name.ilike(f"%{q}%") | InfrastructureAsset.asset_code.ilike(f"%{q}%"))
    return _page(db, qry, page, page_size, _asset)


@router.get("/infrastructure/issues", tags=["infrastructure"])
def list_issues(db: DB, user: InfraRead, status: Annotated[list[str] | None, Query()] = None, issue_type: str | None = None,
                ward_id: uuid.UUID | None = None, severity: str | None = None,
                page: Annotated[int, Query(ge=1)] = 1, page_size: Annotated[int, Query(ge=1, le=500)] = 25):
    qry = _infra_scope(select(InfrastructureIssue), user, InfrastructureIssue).order_by(InfrastructureIssue.created_at.desc())
    if status:
        qry = qry.where(InfrastructureIssue.status.in_(status))
    if issue_type:
        qry = qry.where(InfrastructureIssue.issue_type == issue_type)
    if ward_id:
        qry = qry.where(InfrastructureIssue.ward_id == ward_id)
    if severity:
        qry = qry.where(InfrastructureIssue.severity == severity)
    return _page(db, qry, page, page_size, _issue)


class IssueIn(BaseModel):
    record_type: Literal["DEFECT", "INSPECTION", "MAINTENANCE"] = "DEFECT"
    issue_type: str = Field(min_length=3, max_length=40, pattern=r"^[A-Z_]+$")
    asset_id: uuid.UUID | None = None
    complaint_id: uuid.UUID | None = None
    severity: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"] = "MEDIUM"
    description: str = Field(min_length=5, max_length=2000)
    latitude: float
    longitude: float
    cost_estimate: Decimal | None = Field(None, ge=0, le=10**12)


@router.post("/infrastructure/issues", status_code=201, tags=["infrastructure"])
def create_issue(body: IssueIn, request: Request, db: DB, user: InfraManage):
    validate_location(body.latitude, body.longitude)
    asset = db.get(InfrastructureAsset, body.asset_id) if body.asset_id else None
    if body.asset_id and not asset:
        raise NotFound("Asset not found")
    ward = find_ward(db, body.latitude, body.longitude)
    dept_id = asset.department_id if asset else user.department_id
    if P.COMPLAINT_READ_ALL not in user.permission_codes and dept_id != user.department_id:
        raise Forbidden("You can only record issues for your own department's assets")
    n = (db.scalar(select(func.count()).select_from(InfrastructureIssue)) or 0) + 1
    issue = InfrastructureIssue(
        reference_no=f"INF-{datetime.now(IST):%y%m}-{n:05d}", record_type=body.record_type, issue_type=body.issue_type, asset_id=asset.id if asset else None,
        complaint_id=body.complaint_id, ward_id=ward.id if ward else None, department_id=dept_id, severity=body.severity,
        status="INSPECTED" if body.record_type == "INSPECTION" else "OPEN", description=body.description,
        latitude=body.latitude, longitude=body.longitude, location=from_shape(Point(body.longitude, body.latitude), srid=4326),
        reported_by_id=user.id, cost_estimate=body.cost_estimate, is_demo=False,
    )
    if body.record_type == "INSPECTION":
        issue.inspected_by_id, issue.inspected_at, issue.inspection_notes = user.id, datetime.now(UTC), body.description
        if asset:
            asset.last_inspected_at = issue.inspected_at
    db.add(issue)
    db.flush()
    audit.record(db, "infrastructure.create_issue", actor=user, entity_type="infrastructure_issue", entity_id=issue.id, after=body.model_dump(mode="json"), request=request)
    db.commit()
    db.refresh(issue)
    return _issue(issue)


class IssueUpdate(BaseModel):
    status: Literal["INSPECTED", "IN_REPAIR", "RESOLVED"]
    note: str = Field(min_length=3, max_length=2000)
    asset_condition: Literal["GOOD", "FAIR", "POOR", "CRITICAL"] | None = None


ISSUE_FLOW = {"OPEN": {"INSPECTED", "IN_REPAIR"}, "INSPECTED": {"IN_REPAIR", "RESOLVED"}, "IN_REPAIR": {"RESOLVED"}, "RESOLVED": set()}


@router.patch("/infrastructure/issues/{issue_id}", tags=["infrastructure"])
def update_issue(issue_id: uuid.UUID, body: IssueUpdate, request: Request, db: DB, user: InfraManage):
    issue = db.get(InfrastructureIssue, issue_id)
    if not issue or (P.COMPLAINT_READ_ALL not in user.permission_codes and issue.department_id != user.department_id):
        raise NotFound("Issue not found")
    if body.status not in ISSUE_FLOW.get(issue.status, set()):
        raise AppError(f"Cannot move from {issue.status} to {body.status}", code="invalid_transition", status_code=409)
    before = {"status": issue.status}
    now = datetime.now(UTC)
    if body.status == "INSPECTED":
        issue.inspected_by_id, issue.inspected_at, issue.inspection_notes = user.id, now, body.note
    elif body.status == "RESOLVED":
        issue.resolved_at, issue.resolution_notes = now, body.note
    else:
        issue.inspection_notes = (issue.inspection_notes + "\n" if issue.inspection_notes else "") + body.note
    issue.status = body.status
    if body.asset_condition and issue.asset:
        issue.asset.condition = body.asset_condition
        issue.asset.last_inspected_at = now
    audit.record(db, "infrastructure.update_issue", actor=user, entity_type="infrastructure_issue", entity_id=issue.id, before=before,
                 after=body.model_dump(mode="json"), request=request)
    db.commit()
    db.refresh(issue)
    return _issue(issue)


@router.get("/gis/infrastructure", tags=["gis"])
def infra_points(db: DB, user: Annotated[User, Depends(require(P.GIS_READ, P.INFRA_READ))], open_only: bool = True):
    qry = _infra_scope(select(InfrastructureIssue).where(InfrastructureIssue.latitude.is_not(None)), user, InfrastructureIssue)
    if open_only:
        qry = qry.where(InfrastructureIssue.status != "RESOLVED")
    return {"items": [{"id": str(i.id), "reference_no": i.reference_no, "issue_type": i.issue_type, "severity": i.severity, "status": i.status,
                       "lat": i.latitude, "lng": i.longitude, "is_demo": i.is_demo} for i in db.scalars(qry.limit(2000)).unique()]}


# ========================================================================= projects
ProjRead = Annotated[User, Depends(require(P.PROJECTS_READ))]
ProjManage = Annotated[User, Depends(require(P.PROJECTS_MANAGE))]


def _spent(db, ids: list[uuid.UUID]) -> dict[uuid.UUID, Decimal]:
    if not ids:
        return {}
    return dict(db.execute(select(ProjectExpenditure.project_id, func.sum(ProjectExpenditure.amount))
                           .where(ProjectExpenditure.project_id.in_(ids)).group_by(ProjectExpenditure.project_id)).all())


def project_health(p: MunicipalProject, today: date | None = None) -> dict:
    """Planned-vs-actual: expected progress is linear across the planned window; delay is days past planned end."""
    today = today or _today()
    expected = None
    if p.start_date and p.planned_end_date and p.planned_end_date > p.start_date:
        span = (p.planned_end_date - p.start_date).days
        expected = max(0, min(100, round(100 * (today - p.start_date).days / span)))
    end = p.actual_end_date or (today if p.status not in ("COMPLETED", "CANCELLED") else None)
    delay_days = max(0, (end - p.planned_end_date).days) if end and p.planned_end_date else 0
    gap = (expected - p.progress_percent) if expected is not None and p.status == "IN_PROGRESS" else 0
    state = "ON_TRACK"
    if p.status == "ON_HOLD":
        state = "ON_HOLD"
    elif p.status == "COMPLETED":
        state = "COMPLETED_LATE" if delay_days > 0 else "COMPLETED"
    elif delay_days > 0 or gap >= 25:
        state = "DELAYED"
    elif gap >= 10:
        state = "AT_RISK"
    return {"expected_progress": expected, "schedule_gap": gap, "delay_days": delay_days, "health": state}


def _project(p: MunicipalProject, spent: Decimal | None):
    spent = spent or Decimal(0)
    budget = p.sanctioned_budget
    return {"id": str(p.id), "code": p.code, "name": p.name, "description": p.description, "department": _dept(p.department), "ward": _ward(p.ward),
            "contractor_name": p.contractor_name, "sanctioned_budget": float(budget) if budget is not None else None, "spent": float(spent),
            "utilisation_pct": round(float(spent / budget * 100), 1) if budget else None, "status": p.status, "start_date": p.start_date,
            "planned_end_date": p.planned_end_date, "actual_end_date": p.actual_end_date, "progress_percent": p.progress_percent,
            "latitude": p.latitude, "longitude": p.longitude, "is_public": p.is_public, "data_source": p.data_source, "is_demo": p.is_demo,
            "approval_status": p.approval_status, "estimated_cost": float(p.estimated_cost) if p.estimated_cost is not None else None,
            "proposed_at": p.proposed_at, "proposed_by_councillor": p.proposed_by_id is not None,
            "updated_at": p.updated_at, **project_health(p)}


def _ward_only(user: User) -> bool:
    """Ward councillors see only records of their own ward."""
    perms = user.permission_codes
    return P.COMPLAINT_READ_ALL not in perms and P.COMPLAINT_READ_WARD in perms


def _can_manage_project(user: User, p: MunicipalProject) -> bool:
    return P.PROJECTS_MANAGE in user.permission_codes and (P.COMPLAINT_READ_ALL in user.permission_codes or p.department_id == user.department_id)


def _can_report_project(user: User, p: MunicipalProject) -> bool:
    """Progress, spending and milestones: the managing department, or the ward councillor for an approved project in their ward."""
    if p.approval_status != "APPROVED":
        return False
    if _can_manage_project(user, p):
        return True
    return P.PROJECTS_PROPOSE in user.permission_codes and p.ward_id is not None and p.ward_id == user.ward_id


APPROVAL_FILTERS = {"APPROVED": ("APPROVED",), "PENDING": ("PROPOSED", "RETURNED"), "PROPOSED": ("PROPOSED",),
                    "RETURNED": ("RETURNED",), "REJECTED": ("REJECTED",)}


@router.get("/projects", tags=["projects"])
def list_projects(db: DB, user: ProjRead, status: str | None = None, department_id: uuid.UUID | None = None, ward_id: uuid.UUID | None = None,
                  health: str | None = None, q: Annotated[str | None, Query(max_length=100)] = None,
                  approval: Literal["APPROVED", "PENDING", "PROPOSED", "RETURNED", "REJECTED", "ALL"] = "APPROVED"):
    """The project register. By default only approved projects; `approval=PENDING` lists proposals awaiting the Mayor."""
    qry = select(MunicipalProject).order_by(MunicipalProject.code)
    if approval != "ALL":
        qry = qry.where(MunicipalProject.approval_status.in_(APPROVAL_FILTERS[approval]))
    if _ward_only(user):
        qry = qry.where(MunicipalProject.ward_id == (user.ward_id or uuid.UUID(int=0)))
    if status:
        qry = qry.where(MunicipalProject.status == status)
    if department_id:
        qry = qry.where(MunicipalProject.department_id == department_id)
    if ward_id:
        qry = qry.where(MunicipalProject.ward_id == ward_id)
    if q:
        qry = qry.where(MunicipalProject.name.ilike(f"%{q}%") | MunicipalProject.code.ilike(f"%{q}%"))
    projects = db.scalars(qry).unique().all()
    spent = _spent(db, [p.id for p in projects])
    items = [_project(p, spent.get(p.id)) for p in projects]
    if health:
        items = [i for i in items if i["health"] == health]
    totals = {"count": len(items), "budget": sum(i["sanctioned_budget"] or 0 for i in items), "spent": sum(i["spent"] for i in items),
              "delayed": sum(1 for i in items if i["health"] in ("DELAYED", "COMPLETED_LATE")), "at_risk": sum(1 for i in items if i["health"] == "AT_RISK"),
              "completed": sum(1 for i in items if i["status"] == "COMPLETED")}
    demo = any(i["is_demo"] for i in items)
    return {"items": items, "totals": totals,
            "provenance": {"generated_at": datetime.now(UTC), "includes_demo_data": demo,
                           "latest_record_at": max((i["updated_at"] for i in items), default=None),
                           "notes": ["All projects, contractors and amounts shown are fictional DEMO records — not real municipal expenditure."] if demo else []}}


@router.get("/projects/{project_id}", tags=["projects"])
def get_project(project_id: uuid.UUID, db: DB, user: ProjRead):
    p = db.get(MunicipalProject, project_id)
    if not p or (_ward_only(user) and p.ward_id != user.ward_id):
        raise NotFound("Project not found")
    spent = _spent(db, [p.id]).get(p.id)
    ms = db.scalars(select(ProjectMilestone).where(ProjectMilestone.project_id == p.id).order_by(ProjectMilestone.sequence)).all()
    ups = db.execute(select(ProjectUpdate, User.full_name).outerjoin(User, User.id == ProjectUpdate.author_id)
                     .where(ProjectUpdate.project_id == p.id).order_by(ProjectUpdate.created_at.desc())).all()
    exps = db.execute(select(ProjectExpenditure, User).outerjoin(User, User.id == ProjectExpenditure.recorded_by_id)
                      .where(ProjectExpenditure.project_id == p.id).order_by(ProjectExpenditure.spent_on)).unique().all()
    funds = db.scalars(select(ProjectFundRequest).where(ProjectFundRequest.project_id == p.id).order_by(ProjectFundRequest.created_at)).all()
    names = {u.id: u for u in db.scalars(select(User).where(User.id.in_(
        {x for x in [p.proposed_by_id, p.decided_by_id] + [f.requested_by_id for f in funds] + [f.decided_by_id for f in funds] if x})))}

    def who(uid):
        u = names.get(uid)
        return {"full_name": u.full_name, "role": u.role.name} if u else None

    perms = user.permission_codes
    today = _today()
    return {
        **_project(p, spent),
        "can_manage": _can_manage_project(user, p),
        "can_report": _can_report_project(user, p),
        "can_decide": P.PROJECTS_APPROVE in perms and p.approval_status == "PROPOSED",
        "can_resubmit": p.approval_status == "RETURNED" and p.proposed_by_id == user.id,
        "can_request_funds": _can_report_project(user, p) and p.status not in ("COMPLETED", "CANCELLED")
                             and not any(f.status == "PENDING" for f in funds),
        "approval": {"status": p.approval_status, "proposed_by": who(p.proposed_by_id), "proposed_at": p.proposed_at,
                     "justification": p.justification, "estimated_cost": float(p.estimated_cost) if p.estimated_cost is not None else None,
                     "decided_by": who(p.decided_by_id), "decided_at": p.decided_at, "decision_note": p.decision_note},
        "fund_requests": [{"id": str(f.id), "kind": f.kind, "amount_requested": float(f.amount_requested), "purpose": f.purpose, "status": f.status,
                           "approved_amount": float(f.approved_amount) if f.approved_amount is not None else None,
                           "requested_by": who(f.requested_by_id), "decided_by": who(f.decided_by_id), "decided_at": f.decided_at,
                           "decision_note": f.decision_note, "created_at": f.created_at, "is_demo": f.is_demo,
                           "can_decide": P.PROJECTS_APPROVE in perms and f.status == "PENDING" and f.kind == "ADDITIONAL"} for f in funds],
        "milestones": [{"id": str(m.id), "title": m.title, "sequence": m.sequence, "planned_date": m.planned_date, "actual_date": m.actual_date,
                        "status": "DELAYED" if m.status == "PENDING" and m.planned_date and m.planned_date < today else m.status,
                        "slip_days": ((m.actual_date or today) - m.planned_date).days if m.planned_date and (m.actual_date or m.planned_date < today) else 0,
                        "is_demo": m.is_demo} for m in ms],
        "updates": [{"id": str(u.id), "progress_percent": u.progress_percent, "note": u.note, "is_public": u.is_public, "author": name,
                     "created_at": u.created_at, "is_demo": u.is_demo} for u, name in ups],
        "expenditures": [{"id": str(e.id), "amount": float(e.amount), "spent_on": e.spent_on, "description": e.description,
                          "voucher_ref": e.voucher_ref, "is_demo": e.is_demo,
                          "recorded_by": {"full_name": u.full_name, "role": u.role.name} if u else None} for e, u in exps],
    }


class ProjectIn(BaseModel):
    code: str = Field(min_length=3, max_length=40, pattern=r"^[A-Z0-9\-]+$")
    name: str = Field(min_length=5, max_length=200)
    description: str | None = Field(None, max_length=4000)
    department_id: uuid.UUID
    ward_id: uuid.UUID | None = None
    contractor_name: str | None = Field(None, max_length=200)
    sanctioned_budget: Decimal | None = Field(None, ge=0, le=10**13)
    start_date: date | None = None
    planned_end_date: date | None = None
    latitude: float | None = None
    longitude: float | None = None
    data_source: str = Field("MANUAL", max_length=40)


@router.post("/projects", status_code=201, tags=["projects"])
def create_project(body: ProjectIn, request: Request, db: DB, user: ProjManage):
    if P.COMPLAINT_READ_ALL not in user.permission_codes and body.department_id != user.department_id:
        raise Forbidden("You can only create projects for your own department")
    if db.scalar(select(MunicipalProject.id).where(MunicipalProject.code == body.code)):
        raise AppError("A project with this code already exists", code="duplicate_code", status_code=409)
    if body.start_date and body.planned_end_date and body.planned_end_date < body.start_date:
        raise AppError("Planned end date is before start date", code="invalid_dates", status_code=422)
    if body.latitude is not None and body.longitude is not None:
        validate_location(body.latitude, body.longitude)
    p = MunicipalProject(**body.model_dump(), status="PLANNED", progress_percent=0, is_public=False, is_demo=False)
    db.add(p)
    db.flush()
    audit.record(db, "project.create", actor=user, entity_type="municipal_project", entity_id=p.id, after=body.model_dump(mode="json"), request=request)
    db.commit()
    return get_project(p.id, db, user)


class ProjectPatch(BaseModel):
    status: Literal["PLANNED", "IN_PROGRESS", "ON_HOLD", "COMPLETED", "CANCELLED"] | None = None
    contractor_name: str | None = Field(None, max_length=200)
    planned_end_date: date | None = None
    actual_end_date: date | None = None
    is_public: bool | None = None


@router.patch("/projects/{project_id}", tags=["projects"])
def patch_project(project_id: uuid.UUID, body: ProjectPatch, request: Request, db: DB, user: ProjManage):
    p = db.get(MunicipalProject, project_id)
    if not p:
        raise NotFound("Project not found")
    if not _can_manage_project(user, p):
        raise Forbidden("You cannot manage this project")
    if p.approval_status != "APPROVED":
        raise AppError("This project is not approved yet", code="not_approved", status_code=409)
    changes = body.model_dump(exclude_unset=True)
    before = {k: str(getattr(p, k)) for k in changes}
    for k, v in changes.items():
        setattr(p, k, v)
    if changes.get("status") == "COMPLETED" and not p.actual_end_date:
        p.actual_end_date = _today()
        p.progress_percent = 100
    audit.record(db, "project.update", actor=user, entity_type="municipal_project", entity_id=p.id, before=before, after={k: str(v) for k, v in changes.items()}, request=request)
    db.commit()
    return get_project(p.id, db, user)


class ProgressIn(BaseModel):
    progress_percent: int = Field(ge=0, le=100)
    note: str = Field(min_length=5, max_length=2000)
    is_public: bool = False


@router.post("/projects/{project_id}/updates", status_code=201, tags=["projects"])
def add_project_update(project_id: uuid.UUID, body: ProgressIn, request: Request, db: DB, user: ProjRead):
    p = db.get(MunicipalProject, project_id)
    if not p or not _can_report_project(user, p):
        raise NotFound("Project not found")
    if p.status in ("COMPLETED", "CANCELLED"):
        raise AppError("Project is closed", code="project_closed", status_code=409)
    db.add(ProjectUpdate(project_id=p.id, author_id=user.id, progress_percent=body.progress_percent, note=body.note,
                         is_public=body.is_public, is_demo=False))
    p.progress_percent = body.progress_percent
    if p.status == "PLANNED" and body.progress_percent > 0:
        p.status = "IN_PROGRESS"
    audit.record(db, "project.progress", actor=user, entity_type="municipal_project", entity_id=p.id, after=body.model_dump(), request=request)
    db.commit()
    return get_project(p.id, db, user)


class ExpenditureIn(BaseModel):
    amount: Decimal = Field(gt=0, le=10**13)
    spent_on: date
    description: str = Field(min_length=3, max_length=255)
    voucher_ref: str | None = Field(None, max_length=80)


@router.post("/projects/{project_id}/expenditures", status_code=201, tags=["projects"])
def add_expenditure(project_id: uuid.UUID, body: ExpenditureIn, request: Request, db: DB, user: ProjRead):
    p = db.get(MunicipalProject, project_id)
    if not p or not _can_report_project(user, p):
        raise NotFound("Project not found")
    if body.spent_on > _today():
        raise AppError("Expenditure date cannot be in the future", code="invalid_date", status_code=422)
    if p.sanctioned_budget is not None:
        spent = _spent(db, [p.id]).get(p.id) or Decimal(0)
        if spent + body.amount > p.sanctioned_budget:
            raise AppError(f"This would take spending to Rs {spent + body.amount:,.0f}, above the sanctioned Rs {p.sanctioned_budget:,.0f}. "
                           "Request additional funds from the Mayor first.", code="exceeds_sanction", status_code=422)
    db.add(ProjectExpenditure(project_id=p.id, recorded_by_id=user.id, is_demo=False, **body.model_dump()))
    audit.record(db, "project.expenditure", actor=user, entity_type="municipal_project", entity_id=p.id, after=body.model_dump(mode="json"), request=request)
    db.commit()
    return get_project(p.id, db, user)


class MilestonePatch(BaseModel):
    actual_date: date
    status: Literal["DONE"] = "DONE"


@router.patch("/projects/{project_id}/milestones/{milestone_id}", tags=["projects"])
def complete_milestone(project_id: uuid.UUID, milestone_id: uuid.UUID, body: MilestonePatch, request: Request, db: DB, user: ProjRead):
    p = db.get(MunicipalProject, project_id)
    m = db.get(ProjectMilestone, milestone_id)
    if not p or not m or m.project_id != p.id or not _can_report_project(user, p):
        raise NotFound("Milestone not found")
    if body.actual_date > _today():
        raise AppError("Completion date cannot be in the future", code="invalid_date", status_code=422)
    m.actual_date, m.status = body.actual_date, "DONE"
    audit.record(db, "project.milestone_done", actor=user, entity_type="project_milestone", entity_id=m.id, after=body.model_dump(mode="json"), request=request)
    db.commit()
    return get_project(p.id, db, user)


# ================================================================ ward services (councillor 360)
@router.get("/wards/{ward_id}/services", tags=["analytics"])
def ward_services(ward_id: uuid.UUID, db: DB, user: Annotated[User, Depends(require(P.ANALYTICS_READ))],
                  days: Annotated[int, Query(ge=1, le=90)] = 14):
    """Everything the corporation records for one ward: sanitation, infrastructure and projects.

    City-wide roles may open any ward. A ward councillor may open only their own ward; other roles are refused.
    No personal data is returned: worker attendance is counts only and vehicles show registration numbers only.
    """
    perms = user.permission_codes
    city_wide = P.COMPLAINT_READ_ALL in perms
    own_ward = P.COMPLAINT_READ_WARD in perms and user.ward_id == ward_id
    if not (city_wide or own_ward):
        raise NotFound("Ward not found")
    ward = db.get(Ward, ward_id)
    if not ward:
        raise NotFound("Ward not found")
    today = _today()
    since = today - timedelta(days=days - 1)
    now = datetime.now(UTC)

    # --- sanitation
    routes = db.scalars(select(Route).where(Route.ward_id == ward_id).order_by(Route.code)).unique().all()
    route_ids = [r.id for r in routes]
    logs = db.scalars(select(CollectionLog).where(CollectionLog.ward_id == ward_id, CollectionLog.collection_date >= since)
                      .order_by(CollectionLog.collection_date)).unique().all()
    by_day: dict[date, dict] = {}
    for lg in logs:
        by_day.setdefault(lg.collection_date, {"date": lg.collection_date, "COMPLETED": 0, "PARTIAL": 0, "MISSED": 0})[lg.status] += 1
    totals = {k: sum(r[k] for r in by_day.values()) for k in ("COMPLETED", "PARTIAL", "MISSED")}
    runs = sum(totals.values())
    last_log = {}
    for lg in logs:
        last_log[lg.route_id] = lg
    by_vehicle = {r.vehicle_id: r for r in routes if r.vehicle_id}
    vehicles = db.scalars(select(SanitationVehicle).where(
        (SanitationVehicle.ward_id == ward_id) | (SanitationVehicle.id.in_([r.vehicle_id for r in routes if r.vehicle_id])))
        .order_by(SanitationVehicle.registration_no)).unique().all()
    worker_ids = list(db.scalars(select(SanitationWorker.id).where(SanitationWorker.ward_id == ward_id, SanitationWorker.is_active)))
    att_day = db.scalar(select(func.max(WorkerAttendance.attendance_date)).where(
        WorkerAttendance.worker_id.in_(worker_ids), WorkerAttendance.attendance_date <= today)) if worker_ids else None
    att = dict(db.execute(select(WorkerAttendance.status, func.count()).where(
        WorkerAttendance.worker_id.in_(worker_ids), WorkerAttendance.attendance_date == att_day)
        .group_by(WorkerAttendance.status)).all()) if att_day else {}
    missed_cat = select(ComplaintCategory.id).where(ComplaintCategory.code == "GARBAGE_NOT_COLLECTED").scalar_subquery()
    missed_open = db.scalar(select(func.count()).select_from(Complaint).where(
        Complaint.ward_id == ward_id, Complaint.category_id == missed_cat, Complaint.status.in_(S.OPEN))) or 0
    weekday = ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"][today.weekday()]

    # --- infrastructure
    assets: dict[str, dict] = {}
    for t, c, n in db.execute(select(InfrastructureAsset.asset_type, InfrastructureAsset.condition, func.count())
                              .where(InfrastructureAsset.ward_id == ward_id)
                              .group_by(InfrastructureAsset.asset_type, InfrastructureAsset.condition)).all():
        assets.setdefault(t, {"asset_type": t, "GOOD": 0, "FAIR": 0, "POOR": 0, "CRITICAL": 0, "total": 0})
        assets[t][c] = n
        assets[t]["total"] += n
    open_issues = db.scalars(select(InfrastructureIssue).where(InfrastructureIssue.ward_id == ward_id, InfrastructureIssue.status != "RESOLVED")
                             .order_by(InfrastructureIssue.created_at.desc())).unique().all()
    resolved_recent = db.scalar(select(func.count()).select_from(InfrastructureIssue).where(
        InfrastructureIssue.ward_id == ward_id, InfrastructureIssue.status == "RESOLVED",
        InfrastructureIssue.resolved_at >= datetime.combine(since, time(0), tzinfo=IST))) or 0
    sev_rank = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}

    # --- projects
    projects = db.scalars(select(MunicipalProject).where(MunicipalProject.ward_id == ward_id, MunicipalProject.approval_status == "APPROVED")
                          .order_by(MunicipalProject.code)).unique().all()
    spent = _spent(db, [p.id for p in projects])
    proj = [_project(p, spent.get(p.id)) for p in projects]

    demo = ward.is_demo or any(r.is_demo for r in routes) or any(p.is_demo for p in projects)
    latest = max((lg.collection_date for lg in logs), default=None)
    return {
        "ward": _ward(ward),
        "period_days": days,
        "sanitation": {
            "routes": [{"id": str(r.id), "code": r.code, "name": r.name, "schedule_days": r.schedule_days,
                        "runs_today": weekday in (r.schedule_days or []), "shift_start": r.shift_start, "shift_end": r.shift_end,
                        "stops": len(r.stops or []), "vehicle": r.vehicle.registration_no if r.vehicle else None,
                        "last_log": {"date": last_log[r.id].collection_date, "status": last_log[r.id].status} if r.id in last_log else None,
                        "is_demo": r.is_demo} for r in routes],
            "collection": {**totals, "runs": runs, "coverage_pct": round(100 * totals["COMPLETED"] / runs, 1) if runs else None},
            "trend": [by_day[k] for k in sorted(by_day)],
            "vehicles": [_vehicle(v, by_vehicle.get(v.id), now) for v in vehicles],
            "attendance": {"date": att_day, "workers": len(worker_ids), **{k: att.get(k, 0) for k in ("PRESENT", "LATE", "LEAVE", "ABSENT")}},
            "missed_pickup_complaints_open": missed_open,
        },
        "infrastructure": {
            "assets": sorted(assets.values(), key=lambda r: -r["total"]),
            "asset_total": sum(a["total"] for a in assets.values()),
            "poor_or_critical": sum(a["POOR"] + a["CRITICAL"] for a in assets.values()),
            "open_issues": len(open_issues),
            "resolved_in_period": resolved_recent,
            "issues": [_issue(i) for i in sorted(open_issues, key=lambda i: (sev_rank.get(i.severity, 9), i.created_at))[:15]],
        },
        "projects": {
            "items": proj,
            "totals": {"count": len(proj), "budget": sum(p["sanctioned_budget"] or 0 for p in proj), "spent": sum(p["spent"] for p in proj),
                       "delayed": sum(1 for p in proj if p["health"] in ("DELAYED", "COMPLETED_LATE")),
                       "in_progress": sum(1 for p in proj if p["status"] == "IN_PROGRESS")},
        },
        "provenance": {"generated_at": now, "latest_record_at": latest, "includes_demo_data": demo,
                       "notes": ["Sanitation routes, vehicles, assets and projects are fictional DEMO records.",
                                 "Vehicle positions are simulated; no GPS devices are connected.",
                                 "Worker attendance is shown as counts only."] if demo else []},
    }

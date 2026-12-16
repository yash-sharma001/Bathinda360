import csv
import io
import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import select

from app.core.deps import DB, require
from app.core.rbac import P, R
from app.models import User
from app.services import analytics as an
from app.services import audit

router = APIRouter(prefix="/analytics", tags=["analytics"])
Analyst = Annotated[User, Depends(require(P.ANALYTICS_READ))]


def scope_for(user: User, department_id: uuid.UUID | None, ward_id: uuid.UUID | None, category_id: uuid.UUID | None = None) -> an.Scope:
    """Department heads are pinned to their own department; ward councillors to their own ward."""
    perms = user.permission_codes
    if P.COMPLAINT_READ_ALL not in perms:
        if P.COMPLAINT_READ_WARD in perms and not user.department_id:
            # A councillor without an assigned ward sees nothing rather than everything.
            ward_id = user.ward_id or uuid.UUID(int=0)
        else:
            department_id = user.department_id
    return an.Scope(department_id=department_id, ward_id=ward_id, category_id=category_id)


class Common:
    def __init__(
        self,
        period: Annotated[str, Query(description=f"One of {an.PERIODS} or use start/end")] = "30d",
        start: datetime | None = None,
        end: datetime | None = None,
        department_id: uuid.UUID | None = None,
        ward_id: uuid.UUID | None = None,
        category_id: uuid.UUID | None = None,
    ):
        self.period, self.start, self.end = period, start, end
        self.department_id, self.ward_id, self.category_id = department_id, ward_id, category_id


def _ctx(db, user: User, c: Common):
    s, e, label = an.resolve_period(c.period, c.start, c.end)
    scope = scope_for(user, c.department_id, c.ward_id, c.category_id)
    notes = []
    if P.COMPLAINT_READ_ALL not in user.permission_codes:
        notes.append("Scoped to your ward." if P.COMPLAINT_READ_WARD in user.permission_codes and not user.department_id else "Scoped to your department.")
    return s, e, label, scope, an.provenance(db, s, e, notes)


@router.get("/overview")
def overview(db: DB, user: Analyst, c: Annotated[Common, Depends()]):
    """Single call for the Command Centre."""
    s, e, label, scope, prov = _ctx(db, user, c)
    span = e - s
    granularity = "day" if span.days <= 92 else "week"
    return {
        "period": label,
        "kpis": an.kpis(db, s, e, scope),
        "previous_kpis": an.kpis(db, s - span, s, scope),
        "trend": an.trend(db, s, e, scope, granularity),
        "by_ward": an.by_ward(db, s, e, scope),
        "by_department": an.by_department(db, s, e, scope),
        "by_category": an.by_category(db, s, e, scope)[:10],
        "overdue": an.overdue_list(db, scope, limit=10),
        "activity": an.recent_activity(db, scope, limit=12),
        "provenance": prov,
    }


@router.get("/kpis")
def kpis(db: DB, user: Analyst, c: Annotated[Common, Depends()]):
    s, e, label, scope, prov = _ctx(db, user, c)
    return {"period": label, "kpis": an.kpis(db, s, e, scope), "provenance": prov}


@router.get("/wards")
def wards(db: DB, user: Analyst, c: Annotated[Common, Depends()]):
    s, e, label, scope, prov = _ctx(db, user, c)
    return {"period": label, "items": an.by_ward(db, s, e, scope), "provenance": prov}


@router.get("/departments")
def departments(db: DB, user: Analyst, c: Annotated[Common, Depends()]):
    s, e, label, scope, prov = _ctx(db, user, c)
    return {"period": label, "items": an.by_department(db, s, e, scope), "provenance": prov}


@router.get("/trend")
def trend(db: DB, user: Analyst, c: Annotated[Common, Depends()],
          granularity: Annotated[str, Query(pattern=r"^(day|week|month)$")] = "day"):
    s, e, label, scope, prov = _ctx(db, user, c)
    return {"period": label, "items": an.trend(db, s, e, scope, granularity), "provenance": prov}


@router.get("/overdue")
def overdue(db: DB, user: Analyst, c: Annotated[Common, Depends()], limit: Annotated[int, Query(ge=1, le=200)] = 50):
    _, _, _, scope, prov = _ctx(db, user, c)
    return {"items": an.overdue_list(db, scope, limit), "provenance": prov}


@router.get("/report.csv")
def report_csv(request: Request, db: DB, user: Annotated[User, Depends(require(P.REPORTS_EXPORT))], c: Annotated[Common, Depends()]):
    """Downloadable ward & department performance report (aggregates only, no personal data)."""
    s, e, label, scope, prov = _ctx(db, user, c)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Bathinda 360 — Service Performance Report"])
    w.writerow(["Period", f"{s:%Y-%m-%d %H:%M} to {e:%Y-%m-%d %H:%M} UTC", label])
    w.writerow(["Generated at", prov["generated_at"].isoformat()])
    w.writerow(["Latest record", prov["latest_record_at"].isoformat() if prov["latest_record_at"] else "—"])
    w.writerow(["Contains DEMO data", "YES — fictional records, not real Bathinda data" if prov["includes_demo_data"] else "No"])
    w.writerow([])
    w.writerow(["KPI", "Value"])
    for k, v in an.kpis(db, s, e, scope).items():
        w.writerow([k, v if v is not None else "—"])
    w.writerow([])
    w.writerow(["Ward", "Received", "Open", "Overdue", "Resolved", "Avg resolution (h)"])
    for r in an.by_ward(db, s, e, scope):
        w.writerow([f"{r['ward_number']} {r['ward_name']}", r["received"], r["open"], r["overdue"], r["resolved"], r["avg_resolution_hours"] or "—"])
    w.writerow([])
    w.writerow(["Department", "Received", "Open", "Overdue", "Resolved", "Avg resolution (h)"])
    for r in an.by_department(db, s, e, scope):
        w.writerow([r["department_name"], r["received"], r["open"], r["overdue"], r["resolved"], r["avg_resolution_hours"] or "—"])
    buf.seek(0)
    audit.record(db, "report.exported", actor=user, entity_type="report", after={"format": "csv", "period": label}, request=request)
    db.commit()
    fname = f"bathinda360-report-{label}-{prov['generated_at']:%Y%m%d}.csv"
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": f'attachment; filename="{fname}"'})


def _councillors(db) -> dict:
    from app.models import Role
    rows = db.execute(select(User.ward_id, User.full_name).join(Role, Role.id == User.role_id)
                      .where(Role.code == R.COUNCILLOR, User.is_active.is_(True))).all()
    return {str(w): n for w, n in rows if w}


@router.get("/ward-matrix")
def ward_matrix(db: DB, user: Analyst, c: Annotated[Common, Depends()]):
    """Ward-wise performance matrix for the selected period, with previous-period values and the city row."""
    s, e, label, scope, prov = _ctx(db, user, c)
    span = e - s
    rows = an.ward_matrix(db, s, e, scope)
    prev = {r["ward_id"]: r for r in an.ward_matrix(db, s - span, s, scope)}
    names = _councillors(db)
    for r in rows:
        p = prev.get(r["ward_id"], {})
        r["previous"] = {k: p.get(k) for k in ("received", "resolved", "sla_compliance_pct", "avg_resolution_hours", "avg_rating")}
        r["councillor"] = names.get(r["ward_id"])
    city_scope = an.Scope(department_id=scope.department_id, category_id=scope.category_id)
    return {"period": label, "rows": rows, "city": an.kpis(db, s, e, city_scope), "provenance": {
        **prov, "notes": prov["notes"] + ["Open, overdue and critical counts are current snapshots; other columns use the selected period.",
                                         "Ward shapes are a DEMO grid; ward assignment of DEMO complaints is fictional."]}}


@router.get("/wards/{ward_id}/scorecard")
def ward_scorecard(ward_id: uuid.UUID, db: DB, user: Analyst, c: Annotated[Common, Depends()]):
    """Ward dashboard: the ward's KPIs against the city, its rank, trend, categories and overdue items."""
    from app.core.errors import NotFound
    from app.models import Ward
    perms = user.permission_codes
    if P.COMPLAINT_READ_ALL not in perms and P.COMPLAINT_READ_WARD in perms and not user.department_id and user.ward_id != ward_id:
        raise NotFound("Ward not found")
    ward = db.get(Ward, ward_id)
    if not ward:
        raise NotFound("Ward not found")
    c.ward_id = ward_id
    s, e, label, scope, prov = _ctx(db, user, c)
    span = e - s
    city_scope = an.Scope(department_id=scope.department_id, category_id=scope.category_id)
    matrix = an.ward_matrix(db, s, e, city_scope)
    def rank(key, reverse):
        vals = [r for r in matrix if r[key] is not None]
        vals.sort(key=lambda r: r[key], reverse=reverse)
        pos = next((i + 1 for i, r in enumerate(vals) if r["ward_id"] == str(ward_id)), None)
        return {"rank": pos, "of": len(vals)}
    return {
        "period": label,
        "ward": {"id": str(ward.id), "number": ward.number, "name": ward.name, "zone": ward.zone, "is_demo": ward.is_demo,
                 "boundary_source": ward.boundary_source, "councillor": _councillors(db).get(str(ward.id))},
        "kpis": an.kpis(db, s, e, scope),
        "previous_kpis": an.kpis(db, s - span, s, scope),
        "city_kpis": an.kpis(db, s, e, city_scope),
        "ward_count": len(matrix),
        "ranks": {"sla_compliance_pct": rank("sla_compliance_pct", True), "overdue_now": rank("overdue_now", False),
                  "avg_resolution_hours": rank("avg_resolution_hours", False), "received": rank("received", True)},
        "trend": an.trend(db, s, e, scope, "day" if span.days <= 92 else "week"),
        "by_category": an.by_category(db, s, e, scope)[:8],
        "by_department": an.by_department(db, s, e, scope),
        "overdue": an.overdue_list(db, scope, limit=10),
        "activity": an.recent_activity(db, scope, limit=10),
        "provenance": prov,
    }


@router.get("/team-workload")
def team_workload(db: DB, user: Analyst, department_id: uuid.UUID | None = None):
    """Field-officer workload for one department: open, overdue and in-progress items, and resolutions in the last 30 days.

    Department heads are pinned to their own department; city-wide roles may pass department_id.
    """
    from datetime import timedelta
    from sqlalchemy import case, func
    from app.core.errors import Forbidden
    from app.models import Complaint, Role
    from app.models import ComplaintStatus as S
    if P.COMPLAINT_READ_ALL not in user.permission_codes:
        if not user.department_id:
            raise Forbidden("Team workload is available to department and city-wide roles")
        department_id = user.department_id
    dept = department_id or user.department_id
    officers = db.scalars(select(User).join(Role, Role.id == User.role_id).where(Role.code == R.FIELD_OFFICER, User.is_active,
                          *([User.department_id == dept] if dept else [])).order_by(User.full_name)).unique().all()
    ids = [o.id for o in officers]
    now = datetime.now(UTC)
    since = now - timedelta(days=30)
    rows = {}
    if ids:
        for r in db.execute(select(
            Complaint.current_assignee_id,
            func.sum(case((Complaint.status.in_(S.OPEN), 1), else_=0)),
            func.sum(case((Complaint.status.in_(S.OPEN) & (Complaint.sla_due_at < now), 1), else_=0)),
            func.sum(case((Complaint.status == S.IN_PROGRESS, 1), else_=0)),
            func.sum(case((Complaint.status == S.PENDING_APPROVAL, 1), else_=0)),
            func.sum(case((Complaint.resolved_at >= since, 1), else_=0)),
        ).where(Complaint.current_assignee_id.in_(ids)).group_by(Complaint.current_assignee_id)).all():
            rows[r[0]] = [int(x or 0) for x in r[1:]]
    items = []
    for o in officers:
        open_, overdue, inprog, pending, resolved = rows.get(o.id, [0, 0, 0, 0, 0])
        items.append({"id": str(o.id), "full_name": o.full_name, "designation": o.designation, "is_demo": o.is_demo,
                      "open": open_, "overdue": overdue, "in_progress": inprog, "pending_approval": pending, "resolved_30d": resolved})
    return {"department_id": str(dept) if dept else None, "items": items, "generated_at": now}


gis = APIRouter(prefix="/gis", tags=["gis"])


@gis.get("/complaints")
def complaint_points(
    db: DB,
    user: Annotated[User, Depends(require(P.GIS_READ))],
    status: Annotated[list[str] | None, Query()] = None,
    priority: Annotated[list[str] | None, Query()] = None,
    department_id: uuid.UUID | None = None,
    ward_id: uuid.UUID | None = None,
    category_id: uuid.UUID | None = None,
    period: str = "90d",
):
    s, _, _ = an.resolve_period(period)
    scope = scope_for(user, department_id, ward_id, category_id)
    from app.models import ComplaintStatus as S
    statuses = None
    if status:
        statuses = [x for x in status if x != "OPEN"] + (S.OPEN if "OPEN" in status else [])
    # Non-city-wide roles are pinned to their department by scope_for; points never include personal data.
    pts = an.ward_points(db, scope, statuses, s, priority)
    return {"items": pts, "provenance": an.provenance(db, s, None, ["Locations of DEMO complaints are fictional."])}

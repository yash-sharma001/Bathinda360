"""Approved analytics functions. Every query is a parameterised SQLAlchemy expression; nothing
here accepts raw SQL. Results contain aggregates and complaint references only — never citizen
names or contact details. Every payload carries provenance (period, freshness, demo flag)."""

import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta, timezone

from sqlalchemy import Float, and_, case, cast, extract, func, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models import (
    Complaint,
    ComplaintCategory,
    ComplaintStatusHistory,
    Department,
    Feedback,
    Ward,
)
from app.models import ComplaintStatus as S

PERIODS = ["today", "7d", "30d", "90d", "this_month", "last_month", "this_year", "all"]


@dataclass
class Scope:
    department_id: uuid.UUID | None = None
    ward_id: uuid.UUID | None = None
    category_id: uuid.UUID | None = None


def _utc(d: datetime) -> datetime:
    return d if d.tzinfo else d.replace(tzinfo=UTC)


def resolve_period(period: str | None = "30d", start: datetime | None = None, end: datetime | None = None) -> tuple[datetime, datetime, str]:
    now = datetime.now(UTC)
    if start or end:
        s, e = _utc(start or now - timedelta(days=30)), _utc(end or now)
        if s >= e:
            raise AppError("Start must be before end", code="validation_error", status_code=422)
        return s, e, "custom"
    period = period or "30d"
    today = datetime.combine(now.date(), datetime.min.time(), tzinfo=UTC)
    if period == "today":
        return today, now, period
    if period.endswith("d") and period[:-1].isdigit():
        return now - timedelta(days=int(period[:-1])), now, period
    if period == "this_month":
        return today.replace(day=1), now, period
    if period == "last_month":
        first_this = today.replace(day=1)
        first_last = (first_this - timedelta(days=1)).replace(day=1)
        return first_last, first_this, period
    if period == "this_year":
        return today.replace(month=1, day=1), now, period
    if period == "all":
        return datetime(2000, 1, 1, tzinfo=UTC), now, period
    raise AppError(f"Unknown period '{period}'", code="validation_error", status_code=422, details={"allowed": PERIODS})


def _scope_conds(scope: Scope) -> list:
    conds = []
    if scope.department_id:
        conds.append(Complaint.department_id == scope.department_id)
    if scope.ward_id:
        conds.append(Complaint.ward_id == scope.ward_id)
    if scope.category_id:
        conds.append(Complaint.category_id == scope.category_id)
    return conds


def provenance(db: Session, start: datetime | None, end: datetime | None, notes: list[str] | None = None) -> dict:
    latest = db.scalar(select(func.max(Complaint.updated_at)))
    demo = db.scalar(select(func.count(Complaint.id)).where(Complaint.is_demo.is_(True))) or 0
    real = db.scalar(select(func.count(Complaint.id)).where(Complaint.is_demo.is_(False))) or 0
    n = list(notes or [])
    if demo:
        n.append(f"Includes {demo} fictional DEMO complaint records — not real Bathinda data.")
    return {
        "period_start": start,
        "period_end": end,
        "generated_at": datetime.now(UTC),
        "latest_record_at": latest,
        "includes_demo_data": demo > 0,
        "record_counts": {"demo": demo, "non_demo": real},
        "source": "Bathinda 360 database (complaints, status history, feedback)",
        "notes": n,
    }


_resolution_hours = extract("epoch", Complaint.resolved_at - Complaint.created_at) / 3600.0


def kpis(db: Session, start: datetime, end: datetime, scope: Scope = Scope()) -> dict:
    sc = _scope_conds(scope)
    now = datetime.now(UTC)
    in_period = and_(Complaint.created_at >= start, Complaint.created_at < end, *sc)
    resolved_in_period = and_(Complaint.resolved_at >= start, Complaint.resolved_at < end, *sc)

    received = db.scalar(select(func.count(Complaint.id)).where(in_period)) or 0
    open_now = db.scalar(select(func.count(Complaint.id)).where(Complaint.status.in_(S.OPEN), *sc)) or 0
    overdue_now = db.scalar(select(func.count(Complaint.id)).where(Complaint.status.in_(S.OPEN), Complaint.sla_due_at < now, *sc)) or 0
    critical_open = db.scalar(select(func.count(Complaint.id)).where(Complaint.status.in_(S.OPEN), Complaint.priority == "CRITICAL", *sc)) or 0
    pending_review = db.scalar(select(func.count(Complaint.id)).where(Complaint.status.in_([S.SUBMITTED, S.REOPENED]), Complaint.triaged_at.is_(None), *sc)) or 0
    pending_approval = db.scalar(select(func.count(Complaint.id)).where(Complaint.status == S.PENDING_APPROVAL, *sc)) or 0
    row = db.execute(
        select(
            func.count(Complaint.id),
            func.avg(_resolution_hours),
            func.sum(case((Complaint.resolved_at <= Complaint.sla_due_at, 1), else_=0)),
        ).where(resolved_in_period)
    ).one()
    resolved, avg_hours, within_sla = row[0] or 0, row[1], row[2] or 0
    fb = db.execute(
        select(func.avg(cast(Feedback.rating, Float)), func.count(Feedback.id))
        .join(Complaint, Complaint.id == Feedback.complaint_id)
        .where(Feedback.created_at >= start, Feedback.created_at < end, *sc)
    ).one()
    reopened = db.scalar(
        select(func.count(func.distinct(ComplaintStatusHistory.complaint_id)))
        .join(Complaint, Complaint.id == ComplaintStatusHistory.complaint_id)
        .where(ComplaintStatusHistory.to_status == S.REOPENED, ComplaintStatusHistory.created_at >= start,
               ComplaintStatusHistory.created_at < end, *sc)
    ) or 0
    return {
        "received": received,
        "resolved": resolved,
        "open_now": open_now,
        "overdue_now": overdue_now,
        "critical_open": critical_open,
        "pending_review": pending_review,
        "pending_approval": pending_approval,
        "reopened": reopened,
        "avg_resolution_hours": round(float(avg_hours), 1) if avg_hours is not None else None,
        "sla_compliance_pct": round(100.0 * within_sla / resolved, 1) if resolved else None,
        "avg_rating": round(float(fb[0]), 2) if fb[0] is not None else None,
        "feedback_count": fb[1] or 0,
    }


def _grouped(db: Session, key_col, label_cols: list, join_target, join_on, start: datetime, end: datetime, scope: Scope):
    sc = _scope_conds(scope)
    now = datetime.now(UTC)
    received = func.sum(case((and_(Complaint.created_at >= start, Complaint.created_at < end), 1), else_=0))
    open_ = func.sum(case((Complaint.status.in_(S.OPEN), 1), else_=0))
    overdue = func.sum(case((and_(Complaint.status.in_(S.OPEN), Complaint.sla_due_at < now), 1), else_=0))
    resolved = func.sum(case((and_(Complaint.resolved_at >= start, Complaint.resolved_at < end), 1), else_=0))
    avg_res = func.avg(case((and_(Complaint.resolved_at >= start, Complaint.resolved_at < end), _resolution_hours)))
    q = (
        select(key_col, *label_cols, received.label("received"), open_.label("open"), overdue.label("overdue"),
               resolved.label("resolved"), avg_res.label("avg_resolution_hours"))
        .select_from(Complaint)
        .join(join_target, join_on)
        .where(*sc)
        .group_by(key_col, *label_cols)
    )
    return db.execute(q).all()


def by_ward(db: Session, start: datetime, end: datetime, scope: Scope = Scope()) -> list[dict]:
    rows = _grouped(db, Ward.id, [Ward.number, Ward.name, Ward.is_demo], Ward, Ward.id == Complaint.ward_id, start, end, scope)
    out = [{"ward_id": str(r.id), "ward_number": r.number, "ward_name": r.name, "is_demo": r.is_demo,
            "received": int(r.received or 0), "open": int(r.open or 0), "overdue": int(r.overdue or 0),
            "resolved": int(r.resolved or 0),
            "avg_resolution_hours": round(float(r.avg_resolution_hours), 1) if r.avg_resolution_hours is not None else None}
           for r in rows]
    return sorted(out, key=lambda x: x["ward_number"])


def by_department(db: Session, start: datetime, end: datetime, scope: Scope = Scope()) -> list[dict]:
    rows = _grouped(db, Department.id, [Department.code, Department.name], Department, Department.id == Complaint.department_id, start, end, scope)
    out = []
    for r in rows:
        resolved = int(r.resolved or 0)
        out.append({"department_id": str(r.id), "department_code": r.code, "department_name": r.name,
                    "received": int(r.received or 0), "open": int(r.open or 0), "overdue": int(r.overdue or 0), "resolved": resolved,
                    "avg_resolution_hours": round(float(r.avg_resolution_hours), 1) if r.avg_resolution_hours is not None else None})
    return sorted(out, key=lambda x: -x["open"])


def by_category(db: Session, start: datetime, end: datetime, scope: Scope = Scope()) -> list[dict]:
    rows = _grouped(db, ComplaintCategory.id, [ComplaintCategory.code, ComplaintCategory.name], ComplaintCategory,
                    ComplaintCategory.id == Complaint.category_id, start, end, scope)
    out = [{"category_id": str(r.id), "category_code": r.code, "category_name": r.name, "received": int(r.received or 0),
            "open": int(r.open or 0), "overdue": int(r.overdue or 0), "resolved": int(r.resolved or 0)} for r in rows]
    return sorted(out, key=lambda x: -x["received"])


def trend(db: Session, start: datetime, end: datetime, scope: Scope = Scope(), granularity: str = "day") -> list[dict]:
    if granularity not in ("day", "week", "month"):
        raise AppError("granularity must be day, week or month", code="validation_error", status_code=422)
    sc = _scope_conds(scope)
    rec_bucket = func.date_trunc(granularity, func.timezone("Asia/Kolkata", Complaint.created_at)).label("b")
    res_bucket = func.date_trunc(granularity, func.timezone("Asia/Kolkata", Complaint.resolved_at)).label("b")
    received = dict(db.execute(select(rec_bucket, func.count()).where(Complaint.created_at >= start, Complaint.created_at < end, *sc)
                               .group_by(rec_bucket)).all())
    resolved = dict(db.execute(select(res_bucket, func.count()).where(Complaint.resolved_at >= start, Complaint.resolved_at < end, *sc)
                               .group_by(res_bucket)).all())
    keys = sorted(set(received) | set(resolved))
    # fill empty days for a continuous chart
    if granularity == "day" and (end - start).days <= 120:
        d = start.astimezone(timezone(timedelta(hours=5, minutes=30))).date()
        last = end.astimezone(timezone(timedelta(hours=5, minutes=30))).date()
        all_keys = []
        while d <= last:
            all_keys.append(datetime.combine(d, datetime.min.time()))
            d += timedelta(days=1)
        keys = all_keys
    return [{"bucket": k.date().isoformat() if isinstance(k, datetime) else str(k),
             "received": int(received.get(k, 0)), "resolved": int(resolved.get(k, 0))} for k in keys]


def overdue_list(db: Session, scope: Scope = Scope(), limit: int = 50, category_codes: list[str] | None = None) -> list[dict]:
    now = datetime.now(UTC)
    q = (
        select(Complaint)
        .where(Complaint.status.in_(S.OPEN), Complaint.sla_due_at < now, *_scope_conds(scope))
        .order_by(Complaint.sla_due_at.asc())
        .limit(min(limit, 200))
    )
    if category_codes:
        q = q.join(ComplaintCategory, ComplaintCategory.id == Complaint.category_id).where(ComplaintCategory.code.in_(category_codes))
    return [{
        "complaint_id": str(c.id), "reference_no": c.reference_no, "title": c.title, "status": c.status, "priority": c.priority,
        "category": c.category.name if c.category else None, "department": c.department.name if c.department else None,
        "ward": f"{c.ward.number} — {c.ward.name}" if c.ward else None,
        "hours_overdue": round((now - c.sla_due_at).total_seconds() / 3600, 1), "escalation_level": c.escalation_level,
        "assignee": c.current_assignee.full_name if c.current_assignee else None,
        "is_demo": c.is_demo,
    } for c in db.scalars(q).unique()]


def compare(db: Session, a: tuple[datetime, datetime], b: tuple[datetime, datetime], scope: Scope = Scope()) -> dict:
    ka, kb = kpis(db, *a, scope), kpis(db, *b, scope)
    delta = {}
    for k in ("received", "resolved", "reopened", "avg_resolution_hours", "sla_compliance_pct", "avg_rating"):
        va, vb = ka.get(k), kb.get(k)
        if va is None or vb is None:
            delta[k] = None
        else:
            delta[k] = {"change": round(va - vb, 2), "pct": round(100.0 * (va - vb) / vb, 1) if vb else None}
    return {"current": ka, "previous": kb, "delta": delta}


def recent_activity(db: Session, scope: Scope = Scope(), limit: int = 15) -> list[dict]:
    q = (
        select(ComplaintStatusHistory, Complaint.reference_no, Complaint.title, Complaint.is_demo)
        .join(Complaint, Complaint.id == ComplaintStatusHistory.complaint_id)
        .where(*_scope_conds(scope))
        .order_by(ComplaintStatusHistory.created_at.desc())
        .limit(limit)
    )
    return [{"at": h.created_at, "complaint_id": str(h.complaint_id), "reference_no": ref, "title": title,
             "from_status": h.from_status, "to_status": h.to_status,
             "actor_role": h.changed_by.role.name if h.changed_by else "System", "is_demo": demo}
            for h, ref, title, demo in db.execute(q).all()]


def ward_points(db: Session, scope: Scope, statuses: list[str] | None, start: datetime | None = None,
                priority: list[str] | None = None, limit: int = 3000) -> list[dict]:
    q = select(Complaint).where(Complaint.latitude.is_not(None), *_scope_conds(scope))
    if statuses:
        q = q.where(Complaint.status.in_(statuses))
    if priority:
        q = q.where(Complaint.priority.in_(priority))
    if start:
        q = q.where(Complaint.created_at >= start)
    now = datetime.now(UTC)
    return [{"id": str(c.id), "reference_no": c.reference_no, "title": c.title, "status": c.status, "priority": c.priority,
             "category_code": c.category.code if c.category else (c.ai_suggestion or {}).get("category_code"),
             "category": c.category.name if c.category else None, "lat": c.latitude, "lng": c.longitude,
             "ward": c.ward.number if c.ward else None, "overdue": bool(c.status in S.OPEN and c.sla_due_at and c.sla_due_at < now),
             "created_at": c.created_at, "is_demo": c.is_demo}
            for c in db.scalars(q.order_by(Complaint.created_at.desc()).limit(limit)).unique()]


def as_date(d: datetime) -> date:
    return d.date()


# ------------------------------------------------------------------ ward performance matrix

MATRIX_METRICS = ["received", "resolved", "open_now", "overdue_now", "critical_open", "sla_compliance_pct",
                  "avg_resolution_hours", "reopened", "avg_rating", "feedback_count"]


def ward_matrix(db: Session, start: datetime, end: datetime, scope: Scope = Scope()) -> list[dict]:
    """One row per ward (wards with no complaints included) with the same definitions as ``kpis``."""
    now = datetime.now(UTC)
    sc = _scope_conds(Scope(department_id=scope.department_id, category_id=scope.category_id))
    in_p = and_(Complaint.created_at >= start, Complaint.created_at < end)
    res_p = and_(Complaint.resolved_at >= start, Complaint.resolved_at < end)
    is_open = Complaint.status.in_(S.OPEN)
    q = (
        select(
            Ward.id, Ward.number, Ward.name, Ward.zone, Ward.is_demo,
            func.count(Complaint.id).filter(in_p).label("received"),
            func.count(Complaint.id).filter(res_p).label("resolved"),
            func.count(Complaint.id).filter(res_p, Complaint.resolved_at <= Complaint.sla_due_at).label("within_sla"),
            func.avg(_resolution_hours).filter(res_p).label("avg_hours"),
            func.count(Complaint.id).filter(is_open).label("open_now"),
            func.count(Complaint.id).filter(is_open, Complaint.sla_due_at < now).label("overdue_now"),
            func.count(Complaint.id).filter(is_open, Complaint.priority == "CRITICAL").label("critical_open"),
        )
        .select_from(Ward)
        .outerjoin(Complaint, and_(Complaint.ward_id == Ward.id, *sc))
        .group_by(Ward.id, Ward.number, Ward.name, Ward.zone, Ward.is_demo)
        .order_by(Ward.number)
    )
    if scope.ward_id:
        q = q.where(Ward.id == scope.ward_id)
    rows = db.execute(q).all()

    fb = dict((wid, (avg, n)) for wid, avg, n in db.execute(
        select(Complaint.ward_id, func.avg(cast(Feedback.rating, Float)), func.count(Feedback.id))
        .join(Complaint, Complaint.id == Feedback.complaint_id)
        .where(Feedback.created_at >= start, Feedback.created_at < end, *sc).group_by(Complaint.ward_id)).all())
    reopened = dict(db.execute(
        select(Complaint.ward_id, func.count(func.distinct(ComplaintStatusHistory.complaint_id)))
        .join(Complaint, Complaint.id == ComplaintStatusHistory.complaint_id)
        .where(ComplaintStatusHistory.to_status == S.REOPENED, ComplaintStatusHistory.created_at >= start,
               ComplaintStatusHistory.created_at < end, *sc).group_by(Complaint.ward_id)).all())
    # Most frequent category per ward in the period.
    cat_rows = db.execute(
        select(Complaint.ward_id, ComplaintCategory.name, func.count(Complaint.id).label("n"))
        .join(ComplaintCategory, ComplaintCategory.id == Complaint.category_id)
        .where(in_p, *sc).group_by(Complaint.ward_id, ComplaintCategory.name)).all()
    top_cat: dict = {}
    for wid, name, n in cat_rows:
        if wid not in top_cat or n > top_cat[wid][1]:
            top_cat[wid] = (name, n)

    out = []
    for r in rows:
        avg_r, n_fb = fb.get(r.id, (None, 0))
        out.append({
            "ward_id": str(r.id), "ward_number": r.number, "ward_name": r.name, "zone": r.zone, "is_demo": r.is_demo,
            "received": r.received, "resolved": r.resolved, "open_now": r.open_now, "overdue_now": r.overdue_now,
            "critical_open": r.critical_open,
            "sla_compliance_pct": round(100.0 * r.within_sla / r.resolved, 1) if r.resolved else None,
            "avg_resolution_hours": round(float(r.avg_hours), 1) if r.avg_hours is not None else None,
            "reopened": reopened.get(r.id, 0),
            "avg_rating": round(float(avg_r), 2) if avg_r is not None else None, "feedback_count": n_fb,
            "top_category": top_cat.get(r.id, (None, 0))[0],
        })
    return out

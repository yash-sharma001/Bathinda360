"""Public transparency endpoints — no authentication. Aggregates only; no personal data, no complaint
text, no internal remarks. Small groups are suppressed to reduce re-identification risk."""

from fastapi import APIRouter, Request
from sqlalchemy import select

from app.core.config import get_settings
from app.core.deps import DB
from app.core.errors import NotFound
from app.core.ratelimit import limiter
from app.models import MunicipalProject, ProjectUpdate, SystemSetting
from app.services import analytics as an

router = APIRouter(prefix="/public", tags=["public"])


def _cfg(db) -> dict:
    s = db.get(SystemSetting, "transparency_portal")
    cfg = s.value if s else {"enabled": True}
    cfg.setdefault("min_count", get_settings().transparency_min_count)
    return cfg


def _suppress(rows: list[dict], min_count: int, keys: tuple[str, ...]) -> list[dict]:
    out = []
    for r in rows:
        r = dict(r)
        if r.get("received", 0) < min_count:
            for k in keys:
                r[k] = None
            r["suppressed"] = True
        else:
            r["suppressed"] = False
        out.append(r)
    return out


@router.get("/overview")
@limiter.limit("60/minute")
def overview(request: Request, db: DB, period: str = "30d"):
    cfg = _cfg(db)
    if not cfg.get("enabled", True):
        raise NotFound("Transparency portal is not enabled")
    if period not in ("7d", "30d", "90d", "this_month", "last_month", "this_year"):
        period = "30d"
    s, e, label = an.resolve_period(period)
    min_count = int(cfg["min_count"])
    k = an.kpis(db, s, e)
    public_kpis = {key: k[key] for key in ("received", "resolved", "open_now", "overdue_now", "avg_resolution_hours", "sla_compliance_pct", "avg_rating", "feedback_count")}
    wards = [{x: r[x] for x in ("ward_number", "ward_name", "is_demo", "received", "resolved", "open", "avg_resolution_hours")} for r in an.by_ward(db, s, e)]
    depts = [{x: r[x] for x in ("department_name", "received", "resolved", "open", "overdue", "avg_resolution_hours")} for r in an.by_department(db, s, e)]
    cats = [{x: r[x] for x in ("category_name", "received", "resolved")} for r in an.by_category(db, s, e)][:8]
    granularity = "week" if (e - s).days > 45 else "day"
    return {
        "period": label,
        "kpis": public_kpis,
        "trend": an.trend(db, s, e, granularity=granularity),
        "trend_granularity": granularity,
        "by_ward": _suppress(wards, min_count, ("received", "resolved", "open", "avg_resolution_hours")),
        "by_department": _suppress(depts, min_count, ("received", "resolved", "open", "overdue", "avg_resolution_hours")),
        "by_category": [c for c in cats if c["received"] >= min_count],
        "suppression_threshold": min_count,
        "provenance": an.provenance(db, s, e, [f"Groups with fewer than {min_count} complaints are suppressed."]),
    }


@router.get("/projects")
@limiter.limit("60/minute")
def projects(request: Request, db: DB):
    items = []
    for p in db.scalars(select(MunicipalProject).where(MunicipalProject.is_public.is_(True), MunicipalProject.approval_status == "APPROVED").order_by(MunicipalProject.planned_end_date)):
        last = db.scalar(select(ProjectUpdate).where(ProjectUpdate.project_id == p.id, ProjectUpdate.is_public.is_(True))
                         .order_by(ProjectUpdate.created_at.desc()).limit(1))
        items.append({
            "code": p.code, "name": p.name, "department": p.department.name if p.department else None,
            "ward": f"{p.ward.number} — {p.ward.name}" if p.ward else None, "status": p.status, "progress_percent": p.progress_percent,
            "start_date": p.start_date, "planned_end_date": p.planned_end_date, "actual_end_date": p.actual_end_date,
            "sanctioned_budget": float(p.sanctioned_budget) if p.sanctioned_budget is not None else None,
            "latest_update": last.note if last else None, "latest_update_at": last.created_at if last else None,
            "is_demo": p.is_demo, "data_source": p.data_source,
        })
    return {"items": items, "note": "Project records marked DEMO are fictional, including contractors and budgets."}


@router.get("/service-links")
def service_links(db: DB):
    s = db.get(SystemSetting, "official_service_links")
    return {"items": (s.value.get("items") if s else []) or []}

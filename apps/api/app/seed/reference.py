"""Idempotent reference data: roles, permissions, sample departments & categories, DEMO wards,
escalation rules, system settings and integration-source registry."""

from geoalchemy2.shape import from_shape
from shapely.geometry import MultiPolygon, Polygon
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.rbac import PERMISSION_DESCRIPTIONS, ROLE_DEFINITIONS, R
from app.models import (
    ComplaintCategory,
    Department,
    EscalationRule,
    IntegrationSource,
    Permission,
    Role,
    SystemSetting,
    Ward,
)
from app.seed.catalog import CATEGORIES, DEPARTMENTS

# Illustrative grid laid over central Bathinda. NOT official ward boundaries.
# 50 cells to match the number of MC Bathinda wards; the shapes themselves are NOT real boundaries.
WARD_GRID = {"lat0": 30.170, "lng0": 74.900, "dlat": 0.016, "dlng": 0.010, "rows": 5, "cols": 10}
WARD_NOTE = "DEMO: illustrative grid polygon generated for demonstration. Not an official Bathinda ward boundary."


def ward_cells() -> list[tuple[int, Polygon]]:
    g = WARD_GRID
    cells = []
    n = 1
    for r in range(g["rows"]):
        for c in range(g["cols"]):
            la, lo = g["lat0"] + r * g["dlat"], g["lng0"] + c * g["dlng"]
            cells.append((n, Polygon([(lo, la), (lo + g["dlng"], la), (lo + g["dlng"], la + g["dlat"]), (lo, la + g["dlat"]), (lo, la)])))
            n += 1
    return cells


INTEGRATION_SOURCES = [
    {
        "code": "mc_eservices",
        "name": "MC Bathinda e-Services (complaints)",
        "authority": "Municipal Corporation Bathinda",
        "adapter_type": "MOCK",
        "public_url": "https://eservices.mcbathinda.com/Complaints.aspx",
        "capabilities": ["complaints.import (proposed)", "complaints.status_sync (proposed)"],
        "verified_capabilities_note": "Public pages show online complaint registration and tracking. No public API found (research 2026-12-13). Requires authorised access from MC.",
    },
    {
        "code": "mseva",
        "name": "Punjab mSeva (Department of Local Government)",
        "authority": "Department of Local Government, Punjab",
        "adapter_type": "MOCK",
        "public_url": "https://mseva.lgpunjab.gov.in/",
        "capabilities": ["grievance.import (proposed)", "service.links"],
        "verified_capabilities_note": "Portal is JavaScript-rendered; services and APIs UNVERIFIED. Treat as authoritative transaction system; link out.",
    },
    {
        "code": "digital_mc_house",
        "name": "Punjab Digital MC House — Bathinda",
        "authority": "Municipal Corporation Bathinda / LG Punjab (NIC)",
        "adapter_type": "MANUAL",
        "public_url": "https://mcbathinda.punjab.gov.in/Home",
        "capabilities": ["projects.manual_import (proposed)", "council.links"],
        "verified_capabilities_note": "Public pages: councillors, tenders, RTI, forms. No ward boundaries or project register found. No API found.",
    },
    {
        "code": "bda_eservices",
        "name": "Bathinda Development Authority e-Services",
        "authority": "Bathinda Development Authority (separate authority)",
        "adapter_type": "MOCK",
        "public_url": "https://bdabathinda.punjab.gov.in/en/e-services",
        "capabilities": ["redirect.grievance", "service.links"],
        "verified_capabilities_note": "E-services link to PUDA/GMADA systems incl. grievance submission. Bathinda 360 redirects BDA-area issues; no data exchange.",
    },
    {
        "code": "csv_import",
        "name": "CSV bulk import (complaints)",
        "authority": "Bathinda 360",
        "adapter_type": "CSV",
        "public_url": None,
        "capabilities": ["complaints.import"],
        "verified_capabilities_note": "Implemented and tested. Deduplicates on (source, external reference).",
    },
    {
        "code": "field_webhook",
        "name": "Inbound webhook (partner systems)",
        "authority": "Bathinda 360",
        "adapter_type": "WEBHOOK",
        "public_url": None,
        "capabilities": ["complaints.status_update"],
        "verified_capabilities_note": "Implemented with HMAC signature verification. No partner connected.",
    },
]

SETTINGS = {
    "require_resolution_evidence": ({"value": True}, "Field officers must upload a photo before submitting a resolution."),
    "auto_close_days": ({"value": 7}, "Resolved complaints auto-close after this many days without citizen feedback."),
    "transparency_portal": ({"enabled": True, "min_count": 3}, "Publish approved aggregate statistics on the public portal."),
    "official_service_links": ({"items": [
        {"label": "MC Bathinda — Online complaint & tracking", "url": "https://eservices.mcbathinda.com/Complaints.aspx", "authority": "MC Bathinda"},
        {"label": "MC Bathinda — Property tax & e-services", "url": "https://mcbathinda.com/", "authority": "MC Bathinda"},
        {"label": "Punjab mSeva — Urban municipal services", "url": "https://mseva.lgpunjab.gov.in/", "authority": "LG Punjab"},
        {"label": "Digital MC House — Councillors, tenders, RTI", "url": "https://mcbathinda.punjab.gov.in/Home", "authority": "MC Bathinda"},
        {"label": "BDA e-Services (BDA areas, grievance)", "url": "https://bdabathinda.punjab.gov.in/en/e-services", "authority": "Bathinda Development Authority"},
    ]}, "Links to existing authorised services. Bathinda 360 does not replicate their transactions."),
}


def ensure_reference_data(db: Session) -> None:
    perms = {p.code: p for p in db.scalars(select(Permission))}
    for code, desc in PERMISSION_DESCRIPTIONS.items():
        if code not in perms:
            perms[code] = Permission(code=code, description=desc)
            db.add(perms[code])
    db.flush()
    for code, d in ROLE_DEFINITIONS.items():
        role = db.scalar(select(Role).where(Role.code == code))
        if not role:
            role = Role(code=code, name=d["name"], description=d["description"])
            db.add(role)
        role.permissions = [perms[p] for p in d["permissions"]]
    db.flush()

    depts = {d.code: d for d in db.scalars(select(Department))}
    for d in DEPARTMENTS:
        if d["code"] not in depts:
            depts[d["code"]] = Department(**d, description="Sample department for demonstration.", is_demo=True)
            db.add(depts[d["code"]])
    db.flush()

    existing = {c.code for c in db.scalars(select(ComplaintCategory))}
    for code, name, pa, hi, dept, prio, sla, authority, kws in CATEGORIES:
        if code in existing:
            continue
        db.add(ComplaintCategory(code=code, name=name, name_pa=pa, name_hi=hi, department_id=depts[dept].id if dept else None,
                                 default_priority=prio, sla_hours=sla, authority=authority, keywords=kws, is_demo=True))

    if not db.scalar(select(Ward.id).limit(1)):
        zones = ["Demo Zone A", "Demo Zone B", "Demo Zone C", "Demo Zone D", "Demo Zone E"]
        for n, poly in ward_cells():
            db.add(Ward(number=n, name=f"Sample Ward {n:02d}", zone=zones[(n - 1) // WARD_GRID["cols"]],
                        boundary=from_shape(MultiPolygon([poly]), srid=4326), boundary_source="DEMO", boundary_note=WARD_NOTE,
                        is_demo=True))

    if not db.scalar(select(EscalationRule.id).limit(1)):
        db.add(EscalationRule(name="SLA breached — alert department head", level=1, hours_after_sla=0, escalate_to_role=R.DEPARTMENT_HEAD))
        db.add(EscalationRule(name="24h past SLA — escalate to Commissioner", level=2, hours_after_sla=24, escalate_to_role=R.COMMISSIONER))

    for key, (value, desc) in SETTINGS.items():
        if not db.get(SystemSetting, key):
            db.add(SystemSetting(key=key, value=value, description=desc))

    have = {s.code for s in db.scalars(select(IntegrationSource))}
    for s in INTEGRATION_SOURCES:
        if s["code"] not in have:
            status = {"MOCK": "MOCK", "MANUAL": "NOT_CONNECTED", "CSV": "CONFIGURED", "WEBHOOK": "CONFIGURED"}[s["adapter_type"]]
            db.add(IntegrationSource(**s, connection_status=status, is_enabled=s["adapter_type"] in ("CSV", "WEBHOOK", "MOCK"),
                                     secret_env_var="WEBHOOK_SECRET_FIELD" if s["adapter_type"] == "WEBHOOK" else None))
    db.flush()

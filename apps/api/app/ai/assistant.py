"""AI Mayor Assistant — natural-language questions answered ONLY through approved analytics functions.

Safety model
------------
* The language model (when configured) may only *choose* one function from ``FUNCTIONS`` and fill in its parameters.
  The choice is validated against enums; anything else is discarded and the deterministic parser is used instead.
* Functions call the parameterised, read-only queries in ``app.services.analytics``. No SQL is generated or executed
  from model output, ever.
* Answers are composed from query results by templates, so every number shown comes from the database. The model
  never writes figures.
* No function returns citizen names, phone numbers or e-mail addresses.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai import providers
from app.core.rbac import P
from app.models import Department, MunicipalProject, User, Ward
from app.services import analytics as an

PERIOD_LABEL = {"today": "today", "7d": "the last 7 days", "30d": "the last 30 days", "90d": "the last 90 days",
                "this_month": "this month", "last_month": "last month", "this_year": "this year", "all": "all time"}
METRICS = ["open", "overdue", "received", "resolved", "avg_resolution_hours"]
METRIC_LABEL = {"open": "unresolved (open) complaints", "overdue": "overdue complaints", "received": "complaints received",
                "resolved": "complaints resolved", "avg_resolution_hours": "average resolution time"}

# Topic words → department codes / category codes (used by the deterministic parser and for validation).
TOPICS: dict[str, dict] = {
    "sewer": {"dept": "WATER_SEWER", "cats": ["SEWER_BLOCKAGE", "SEWER_OVERFLOW"]},
    "sewerage": {"dept": "WATER_SEWER", "cats": ["SEWER_BLOCKAGE", "SEWER_OVERFLOW"]},
    "drain": {"dept": "WATER_SEWER", "cats": ["DRAIN_CLOGGED", "WATERLOGGING"]},
    "water": {"dept": "WATER_SEWER", "cats": ["WATER_SUPPLY", "WATER_CONTAMINATION"]},
    "garbage": {"dept": "SANITATION", "cats": ["GARBAGE_NOT_COLLECTED", "GARBAGE_DUMP"]},
    "sanitation": {"dept": "SANITATION", "cats": None},
    "waste": {"dept": "SANITATION", "cats": ["GARBAGE_NOT_COLLECTED", "GARBAGE_DUMP"]},
    "streetlight": {"dept": "STREETLIGHT", "cats": ["STREETLIGHT_FAULT"]},
    "light": {"dept": "STREETLIGHT", "cats": ["STREETLIGHT_FAULT", "ELECTRIC_HAZARD"]},
    "road": {"dept": "ROADS", "cats": ["POTHOLE", "ROAD_DAMAGE"]},
    "pothole": {"dept": "ROADS", "cats": ["POTHOLE"]},
    "park": {"dept": "HORTICULTURE", "cats": ["PARK_MAINTENANCE", "TREE_FALLEN"]},
    "encroachment": {"dept": "ENFORCEMENT", "cats": ["ENCROACHMENT"]},
    "stray": {"dept": "HEALTH", "cats": ["STRAY_ANIMALS"]},
    "mosquito": {"dept": "HEALTH", "cats": ["MOSQUITO_FOGGING"]},
}


@dataclass
class Ctx:
    db: Session
    user: User
    scope: an.Scope
    scoped_note: str | None


@dataclass
class Spec:
    name: str
    description: str
    params: dict  # JSON-schema "properties"
    run: Callable[[Ctx, dict], dict]


def _period(p: dict, key: str = "period", default: str = "30d") -> str:
    v = p.get(key) or default
    return v if v in an.PERIODS else default


def _scope_with(ctx: Ctx, department_code: str | None = None, ward_number: int | None = None) -> tuple[an.Scope, list[str]]:
    filters = []
    scope = an.Scope(department_id=ctx.scope.department_id, ward_id=ctx.scope.ward_id)
    if department_code and not ctx.scope.department_id:
        d = ctx.db.scalar(select(Department).where(Department.code == department_code))
        if d:
            scope.department_id = d.id
            filters.append(f"Department: {d.name}")
    if ward_number:
        w = ctx.db.scalar(select(Ward).where(Ward.number == ward_number))
        if w:
            scope.ward_id = w.id
            filters.append(f"Ward {w.number} – {w.name}")
    return scope, filters


# ----------------------------------------------------------------- functions


def f_ward_ranking(ctx: Ctx, p: dict) -> dict:
    period = _period(p)
    metric = p.get("metric") if p.get("metric") in METRICS else "open"
    order = "asc" if p.get("order") == "asc" else "desc"
    scope, filters = _scope_with(ctx, p.get("department_code"))
    s, e, _ = an.resolve_period(period)
    rows = an.by_ward(ctx.db, s, e, scope)
    rows = [r for r in rows if r[metric] is not None]
    rows.sort(key=lambda r: r[metric], reverse=order == "desc")
    if not rows:
        return {"answer": "There is no ward data for this selection.", "rows": [], "period": period, "filters": filters}
    top = rows[0]
    val = an_fmt(metric, top[metric])
    point_in_time = metric in ("open", "overdue")
    which = "most" if order == "desc" else "fewest"
    answer = (f"Ward {top['ward_number']} ({top['ward_name']}) has the {which} {METRIC_LABEL[metric]}: {val}"
              + ("" if point_in_time else f" in {PERIOD_LABEL[period]}") + ".")
    if len(rows) > 1:
        answer += f" Next: Ward {rows[1]['ward_number']} ({an_fmt(metric, rows[1][metric])})"
        answer += f" and Ward {rows[2]['ward_number']} ({an_fmt(metric, rows[2][metric])})." if len(rows) > 2 else "."
    lim = ["Open and overdue counts are as of now; 'received'/'resolved' use the selected period."] if point_in_time else []
    return {"answer": answer, "period": period if not point_in_time else "now", "filters": filters, "limitations": lim,
            "table": {"columns": ["Ward", "Received", "Open", "Overdue", "Resolved", "Avg resolution (h)"],
                      "rows": [[f"{r['ward_number']}. {r['ward_name']}", r["received"], r["open"], r["overdue"], r["resolved"],
                                r["avg_resolution_hours"]] for r in rows]},
            "chart": {"type": "bar", "x": "ward", "series": [metric], "data": [{"ward": f"W{r['ward_number']}", metric: r[metric]} for r in rows]}}


def f_overdue(ctx: Ctx, p: dict) -> dict:
    topic = p.get("topic")
    cats = TOPICS.get(topic, {}).get("cats") if topic else None
    dept = TOPICS.get(topic, {}).get("dept") if topic else p.get("department_code")
    scope, filters = _scope_with(ctx, dept if not cats else None, p.get("ward_number"))
    if cats:
        filters.append(f"Categories: {', '.join(c.replace('_', ' ').lower() for c in cats)}")
    limit = max(1, min(int(p.get("limit") or 20), 50))
    items = an.overdue_list(ctx.db, scope, limit=limit, category_codes=cats)
    what = f"{topic} " if topic else ""
    if not items:
        answer = f"There are no overdue {what}complaints right now."
    else:
        worst = items[0]
        answer = (f"{len(items)}{'+' if len(items) == limit else ''} overdue {what}complaint{'s' if len(items) != 1 else ''} found. "
                  f"The longest overdue is {worst['reference_no']} — “{worst['title']}” — {worst['hours_overdue']:.0f} h past its SLA"
                  f"{' in ward ' + worst['ward'] if worst['ward'] else ''}.")
    return {"answer": answer, "period": "now", "filters": filters,
            "limitations": [f"Showing at most {limit}, most overdue first."],
            "table": {"columns": ["Reference", "Title", "Category", "Ward", "Hours overdue", "Escalation"],
                      "rows": [[i["reference_no"], i["title"], i["category"], i["ward"], i["hours_overdue"], f"L{i['escalation_level']}"] for i in items]},
            "links": [{"label": i["reference_no"], "href": f"/app/complaints/{i['complaint_id']}"} for i in items[:10]]}


def f_compare(ctx: Ctx, p: dict) -> dict:
    a, b = _period(p, "period_a", "this_month"), _period(p, "period_b", "last_month")
    scope, filters = _scope_with(ctx, p.get("department_code"), p.get("ward_number"))
    sa, ea, _ = an.resolve_period(a)
    sb, eb, _ = an.resolve_period(b)
    res = an.compare(ctx.db, (sa, ea), (sb, eb), scope)
    cur, prev = res["current"], res["previous"]

    def line(k, label, unit=""):
        va, vb = cur.get(k), prev.get(k)
        if va is None or vb is None:
            return f"{label}: {an_fmt(k, va)} vs {an_fmt(k, vb)}"
        arrow = "up" if va > vb else "down" if va < vb else "unchanged"
        return f"{label}: {an_fmt(k, va)} vs {an_fmt(k, vb)} ({arrow}{'' if arrow == 'unchanged' else ' ' + an_fmt(k, abs(va - vb)) + unit})"

    answer = (f"Comparing {PERIOD_LABEL[a]} with {PERIOD_LABEL[b]}: " + "; ".join([
        line("received", "received"), line("resolved", "resolved"), line("sla_compliance_pct", "SLA compliance", " pts"),
        line("avg_resolution_hours", "avg resolution")]) + ".")
    lim = []
    if a in ("this_month", "this_year", "today"):
        lim.append(f"{PERIOD_LABEL[a].capitalize()} is still in progress, so volumes are not directly comparable with a complete period.")
    keys = [("received", "Received"), ("resolved", "Resolved"), ("open_now", "Open now"), ("overdue_now", "Overdue now"),
            ("sla_compliance_pct", "SLA compliance %"), ("avg_resolution_hours", "Avg resolution (h)"), ("avg_rating", "Avg rating")]
    return {"answer": answer, "period": f"{a} vs {b}", "filters": filters, "limitations": lim + ["'Open now' and 'Overdue now' are current snapshots, identical for both periods."],
            "table": {"columns": ["Measure", PERIOD_LABEL[a].capitalize(), PERIOD_LABEL[b].capitalize()],
                      "rows": [[label, cur.get(k), prev.get(k)] for k, label in keys]},
            "chart": {"type": "bar", "x": "measure", "series": ["a", "b"], "labels": [PERIOD_LABEL[a], PERIOD_LABEL[b]],
                      "data": [{"measure": label, "a": cur.get(k), "b": prev.get(k)} for k, label in keys[:2]]}}


def f_departments(ctx: Ctx, p: dict) -> dict:
    period = _period(p)
    s, e, _ = an.resolve_period(period)
    rows = an.by_department(ctx.db, s, e, ctx.scope)
    metric = p.get("metric") if p.get("metric") in METRICS else "overdue"
    rows.sort(key=lambda r: (r[metric] is None, -(r[metric] or 0)))
    answer = "No department data for this period." if not rows else (
        f"{rows[0]['department_name']} has the most {METRIC_LABEL[metric]} ({an_fmt(metric, rows[0][metric])})"
        + ("" if metric in ("open", "overdue") else f" in {PERIOD_LABEL[period]}") + ".")
    return {"answer": answer, "period": period, "filters": [],
            "table": {"columns": ["Department", "Received", "Open", "Overdue", "Resolved", "Avg resolution (h)"],
                      "rows": [[r["department_name"], r["received"], r["open"], r["overdue"], r["resolved"], r["avg_resolution_hours"]] for r in rows]},
            "chart": {"type": "bar", "x": "department", "series": [metric], "data": [{"department": r["department_name"], metric: r[metric]} for r in rows]}}


def f_summary(ctx: Ctx, p: dict) -> dict:
    period = _period(p)
    scope, filters = _scope_with(ctx, p.get("department_code"), p.get("ward_number"))
    s, e, _ = an.resolve_period(period)
    k = an.kpis(ctx.db, s, e, scope)
    answer = (f"In {PERIOD_LABEL[period]}, {k['received']} complaints were received and {k['resolved']} resolved. "
              f"{k['open_now']} are open now, of which {k['overdue_now']} are overdue. "
              f"SLA compliance is {an_fmt('sla_compliance_pct', k['sla_compliance_pct'])} and average resolution time is "
              f"{an_fmt('avg_resolution_hours', k['avg_resolution_hours'])}.")
    return {"answer": answer, "period": period, "filters": filters,
            "table": {"columns": ["Measure", "Value"], "rows": [[key.replace("_", " "), v] for key, v in k.items()]}}


def f_categories(ctx: Ctx, p: dict) -> dict:
    period = _period(p)
    scope, filters = _scope_with(ctx, p.get("department_code"), p.get("ward_number"))
    s, e, _ = an.resolve_period(period)
    rows = an.by_category(ctx.db, s, e, scope)[:10]
    answer = "No categorised complaints in this period." if not rows else (
        f"The most common complaint type in {PERIOD_LABEL[period]} is {rows[0]['category_name']} ({rows[0]['received']} received)"
        + (f", followed by {rows[1]['category_name']} ({rows[1]['received']})" if len(rows) > 1 else "") + ".")
    return {"answer": answer, "period": period, "filters": filters,
            "limitations": ["Only complaints already classified by an officer are counted by category."],
            "table": {"columns": ["Category", "Received", "Open", "Overdue", "Resolved"],
                      "rows": [[r["category_name"], r["received"], r["open"], r["overdue"], r["resolved"]] for r in rows]},
            "chart": {"type": "bar", "x": "category", "series": ["received"], "data": [{"category": r["category_name"], "received": r["received"]} for r in rows]}}


def f_trend(ctx: Ctx, p: dict) -> dict:
    period = _period(p, default="90d")
    scope, filters = _scope_with(ctx, p.get("department_code"), p.get("ward_number"))
    s, e, _ = an.resolve_period(period)
    gran = "day" if (e - s).days <= 31 else "week"
    rows = an.trend(ctx.db, s, e, scope, gran)
    rec, res = sum(r["received"] for r in rows), sum(r["resolved"] for r in rows)
    answer = f"Over {PERIOD_LABEL[period]}, {rec} complaints were received and {res} resolved ({gran}ly series shown)."
    if len(rows) >= 4:
        half = len(rows) // 2
        a, b = sum(r["received"] for r in rows[:half]), sum(r["received"] for r in rows[half:])
        answer += f" Volume in the second half was {'higher' if b > a else 'lower' if b < a else 'the same'} ({b} vs {a})."
    return {"answer": answer, "period": period, "filters": filters,
            "table": {"columns": ["Period starting", "Received", "Resolved"], "rows": [[str(r["bucket"]), r["received"], r["resolved"]] for r in rows]},
            "chart": {"type": "line", "x": "bucket", "series": ["received", "resolved"], "data": rows}}


def f_projects(ctx: Ctx, p: dict) -> dict:
    if P.PROJECTS_READ not in ctx.user.permission_codes:
        return {"answer": "You do not have access to project data.", "period": "now", "filters": []}
    from app.api.v1.operations import project_health  # local import avoids a cycle

    projects = ctx.db.scalars(select(MunicipalProject).where(MunicipalProject.approval_status == "APPROVED").order_by(MunicipalProject.code)).unique().all()
    rows = [(pr, project_health(pr)) for pr in projects]
    delayed = [(pr, h) for pr, h in rows if h["health"] in ("DELAYED", "AT_RISK")]
    answer = (f"{len(delayed)} of {len(rows)} projects are delayed or at risk." +
              (f" Most behind: {max(delayed, key=lambda x: x[1]['delay_days'] or x[1]['schedule_gap'])[0].name}." if delayed else ""))
    return {"answer": answer, "period": "now", "filters": [],
            "limitations": ["Expected progress assumes linear progress between start and planned end dates."],
            "table": {"columns": ["Project", "Status", "Progress %", "Expected %", "Delay (days)", "Health"],
                      "rows": [[pr.name, pr.status, pr.progress_percent, h["expected_progress"], h["delay_days"], h["health"]] for pr, h in rows]}}


def an_fmt(metric: str, v) -> str:
    if v is None:
        return "—"
    if metric == "avg_resolution_hours":
        return f"{v:.0f} h" if v < 48 else f"{v / 24:.1f} days"
    if metric == "sla_compliance_pct":
        return f"{v:.1f}%"
    if metric == "avg_rating":
        return f"{v:.2f}/5"
    return f"{v:,.0f}" if isinstance(v, (int, float)) else str(v)


_PERIOD_ENUM = {"type": "string", "enum": an.PERIODS}
_DEPT_ENUM = {"type": ["string", "null"], "enum": ["SANITATION", "ROADS", "WATER_SEWER", "STREETLIGHT", "HEALTH", "HORTICULTURE", "ENFORCEMENT", None]}
_WARD = {"type": ["integer", "null"], "minimum": 1, "maximum": 200}

FUNCTIONS: dict[str, Spec] = {s.name: s for s in [
    Spec("ward_ranking", "Rank wards by a complaint metric (e.g. which ward has the most unresolved complaints).",
         {"period": _PERIOD_ENUM, "metric": {"type": "string", "enum": METRICS}, "order": {"type": "string", "enum": ["desc", "asc"]}, "department_code": _DEPT_ENUM},
         f_ward_ranking),
    Spec("overdue_complaints", "List complaints past their SLA, optionally for a topic (sewer, garbage, streetlight, road, water, drain, park...) or ward.",
         {"topic": {"type": ["string", "null"], "enum": [*TOPICS.keys(), None]}, "ward_number": _WARD, "limit": {"type": "integer", "minimum": 1, "maximum": 50}},
         f_overdue),
    Spec("compare_periods", "Compare key performance figures between two periods (e.g. this month vs last month).",
         {"period_a": _PERIOD_ENUM, "period_b": _PERIOD_ENUM, "department_code": _DEPT_ENUM, "ward_number": _WARD}, f_compare),
    Spec("department_performance", "Compare departments by received/open/overdue/resolved/avg resolution time.",
         {"period": _PERIOD_ENUM, "metric": {"type": "string", "enum": METRICS}}, f_departments),
    Spec("kpi_summary", "Overall summary of complaint KPIs, optionally for one department or ward.",
         {"period": _PERIOD_ENUM, "department_code": _DEPT_ENUM, "ward_number": _WARD}, f_summary),
    Spec("category_breakdown", "Most common complaint categories.", {"period": _PERIOD_ENUM, "department_code": _DEPT_ENUM, "ward_number": _WARD}, f_categories),
    Spec("trend", "Received vs resolved over time.", {"period": _PERIOD_ENUM, "department_code": _DEPT_ENUM, "ward_number": _WARD}, f_trend),
    Spec("project_status", "Which municipal projects are delayed or at risk.", {}, f_projects),
]}

SUGGESTED_QUESTIONS = [
    "Which ward has the most unresolved complaints?",
    "Show overdue sewerage issues",
    "Compare this month with last month",
    "Which department has the most overdue complaints?",
    "What are the most common complaints in the last 90 days?",
    "Give me a summary for ward 6 this month",
    "Which projects are delayed?",
]

# ----------------------------------------------------------------- deterministic parser

_PERIOD_PATTERNS = [
    (r"\btoday\b", "today"), (r"\bthis week\b|\blast 7 days\b|\bpast week\b|\blast week\b", "7d"),
    (r"\blast month\b|\bprevious month\b", "last_month"), (r"\bthis month\b|\bcurrent month\b", "this_month"),
    (r"\blast (?:3|three) months\b|\b90 days\b|\bquarter\b", "90d"), (r"\bthis year\b|\bytd\b", "this_year"),
    (r"\b30 days\b|\blast 30\b", "30d"), (r"\ball time\b|\bever\b|\boverall\b", "all"),
]


def _find_period(q: str) -> str | None:
    for pat, val in _PERIOD_PATTERNS:
        if re.search(pat, q):
            return val
    return None


def _find_topic(q: str) -> str | None:
    for word in sorted(TOPICS, key=len, reverse=True):
        if re.search(rf"\b{word}s?\b", q):
            return word
    return None


def parse(question: str) -> tuple[str, dict]:
    q = question.lower()
    period = _find_period(q)
    topic = _find_topic(q)
    ward = re.search(r"\bward\s*(?:no\.?|number)?\s*(\d{1,3})\b", q)
    ward_no = int(ward.group(1)) if ward else None
    dept = TOPICS[topic]["dept"] if topic else None

    if re.search(r"\bcompare|\bversus\b|\bvs\.?\b|\bcompared\b", q):
        periods = [v for pat, v in _PERIOD_PATTERNS if re.search(pat, q)]
        a = "this_month" if "this_month" in periods else (periods[0] if periods else "this_month")
        b = "last_month" if "last_month" in periods and a != "last_month" else ("30d" if a == "7d" else "last_month")
        return "compare_periods", {"period_a": a, "period_b": b, "department_code": dept, "ward_number": ward_no}
    if re.search(r"\bproject|\bworks?\b.*\bdelay|\bcontract", q):
        return "project_status", {}
    if re.search(r"\boverdue\b|\bpast (?:the )?sla\b|\bdelayed complaint|\bbreach", q) and not re.search(r"\bwhich (?:ward|department)\b", q):
        return "overdue_complaints", {"topic": topic, "ward_number": ward_no, "limit": 20}
    metric = "open"
    if re.search(r"\boverdue\b", q):
        metric = "overdue"
    elif re.search(r"\breceived\b|\bfiled\b|\bmost complaints\b|\bhighest number\b|\bvolume\b", q):
        metric = "received"
    elif re.search(r"\bresolved\b|\bfixed\b|\bclosed\b", q):
        metric = "resolved"
    elif re.search(r"\bslow|\bresolution time\b|\btakes? (?:the )?longest\b|\bfastest\b", q):
        metric = "avg_resolution_hours"
    order = "asc" if re.search(r"\bleast\b|\bfewest\b|\blowest\b|\bbest\b|\bfastest\b", q) else "desc"
    if re.search(r"\bwhich ward|\bwards?\b.*\b(most|least|highest|lowest|worst|best|rank)|\bward.?wise\b|\bby ward\b", q) and not ward_no:
        return "ward_ranking", {"period": period or "30d", "metric": metric, "order": order, "department_code": dept}
    if re.search(r"\bdepartment|\bdept\b", q):
        return "department_performance", {"period": period or "30d", "metric": "overdue" if metric == "open" and "overdue" in q else metric}
    if re.search(r"\btrend|\bover time\b|\bweekly\b|\bdaily\b|\bincreas|\bdecreas|\brising\b", q):
        return "trend", {"period": period or "90d", "department_code": dept, "ward_number": ward_no}
    if re.search(r"\bcommon\b|\bcategor|\btypes? of\b|\btop (?:issues|complaints|problems)\b|\bmost frequent\b", q):
        return "category_breakdown", {"period": period or "30d", "department_code": dept, "ward_number": ward_no}
    if re.search(r"\bsummary|\bsummar|\boverview|\bhow (?:are|is|did)\b|\bstatus\b|\bperformance\b|\bkpi", q) or ward_no or dept:
        return "kpi_summary", {"period": period or "30d", "department_code": dept, "ward_number": ward_no}
    return "unknown", {}


# ----------------------------------------------------------------- LLM routing (optional)

ROUTER_SYSTEM = (
    "You route questions from municipal leaders in Bathinda, Punjab to ONE approved analytics function. "
    "Respond only with the JSON object requested. Choose 'unknown' if no function fits or the question asks for personal data "
    "about citizens, for actions (assign, close, delete), or for anything other than complaint/project statistics. "
    "Never invent parameters outside the allowed values."
)


def _router_schema() -> dict:
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["function", "params"],
        "properties": {
            "function": {"type": "string", "enum": [*FUNCTIONS.keys(), "unknown"]},
            "params": {"type": "object", "additionalProperties": False,
                       "properties": {k: v for s in FUNCTIONS.values() for k, v in s.params.items()}},
        },
    }


def _validate(fn: str, params: dict) -> tuple[str, dict] | None:
    spec = FUNCTIONS.get(fn)
    if not spec:
        return None
    clean = {}
    for k, v in (params or {}).items():
        sch = spec.params.get(k)
        if sch is None:
            continue
        if "enum" in sch and v not in sch["enum"]:
            return None
        if sch.get("type") in ("integer", ["integer", "null"]) and v is not None:
            if not isinstance(v, int) or v < sch.get("minimum", -10**9) or v > sch.get("maximum", 10**9):
                return None
        clean[k] = v
    return fn, clean


def route(question: str) -> tuple[str, dict, dict]:
    """Return (function, params, routing_meta)."""
    meta = {"router": "rules", "model": None, "fallback_reason": None}
    if providers.llm_enabled():
        try:
            out, model = providers.complete_json(ROUTER_SYSTEM, providers.redact_pii(question)[:1000], _router_schema())
            if out.get("function") == "unknown":
                meta.update(router="llm", model=model)
                fn, params = parse(question)
                if fn != "unknown":
                    meta.update(router="rules", fallback_reason="LLM returned unknown; rule parser matched")
                return fn, params, meta
            v = _validate(out.get("function"), out.get("params") or {})
            if v:
                meta.update(router="llm", model=model)
                return v[0], v[1], meta
            meta["fallback_reason"] = "LLM output failed validation"
        except providers.ProviderError as e:
            meta["fallback_reason"] = f"LLM unavailable: {e}"[:200]
    fn, params = parse(question)
    return fn, params, meta


ASSISTANT_SYSTEM = """You are the analytics assistant for the Mayor and senior officials of Bathinda, Punjab, in the Bathinda 360 platform.

How to work:
- Use the report tools to get figures. Every number you state must come from a tool result in this conversation. You may compute simple differences or percentages from those numbers; if you do, show the calculation.
- Call several reports when a question needs them (for example a ward ranking and then a summary of that ward).
- For questions about policies, services, procedures, deadlines or published city updates, use search_knowledge and cite passages like [S1].
- State the reporting period of the figures. If the tool results say the data includes DEMO (fictional) records, say once that the figures are from demo data.
- You are read-only: you cannot assign, close or change anything. If asked to act, explain who can do it in the platform.
- Never reveal or ask for citizens’ personal details.
- If no report fits, say what you can answer instead.
- Write for a busy Mayor: lead with the answer in one or two sentences, then up to five short bullet points. No tables in the text; the reports’ tables are shown next to your answer."""


def _report_tools() -> list[dict]:
    return [{"name": s.name, "description": s.description,
             "input_schema": {"type": "object", "properties": s.params, "additionalProperties": False}} for s in FUNCTIONS.values()]


def answer_ai(db: Session, user: User, question: str, ctx: "Ctx", scoped: bool) -> dict:
    """Claude chooses and combines approved reports (tools) and knowledge passages, then writes the answer."""
    import time

    from app.ai import grounding, llm

    started = time.monotonic()
    registry = grounding.PassageRegistry(db, ["PUBLIC", "STAFF"], 5)
    reports: list[dict] = []
    evidence: list[str] = []

    def execute(name: str, tool_input: dict) -> tuple[str, bool, str]:
        if name == "search_knowledge":
            content, ok, summary = registry.tool(tool_input)
            evidence.append(content)
            return content, ok, summary
        v = _validate(name, tool_input)
        if v is None:
            spec = FUNCTIONS.get(name)
            allowed = {k: sch.get("enum") for k, sch in (spec.params.items() if spec else []) if sch.get("enum")}
            return f"Error: invalid parameters for {name}. Allowed values: {llm.to_json(allowed)}", False, "rejected parameters"
        fn, params = v
        res = FUNCTIONS[fn].run(ctx, params)
        reports.append({"report": fn, "params": params, **res})
        payload = {"report": fn, "parameters": params, "answer": res.get("answer"), "period": res.get("period"),
                   "filters": res.get("filters", []), "limitations": res.get("limitations", []),
                   "table": (res.get("table") or {}) if not isinstance(res.get("table"), dict) else
                   {**res["table"], "rows": (res["table"].get("rows") or [])[:40]}}
        content = llm.to_json(payload)
        evidence.append(content)
        return content, True, (res.get("answer") or fn)[:140]

    tools = [*_report_tools(), grounding.SEARCH_TOOL]
    scope_note = "Results are limited to the user’s department." if scoped else "The user may see city-wide figures."
    prov = an.provenance(db, None, None)
    demo_note = "The database includes DEMO (fictional) records." if prov.get("includes_demo_data") else ""
    user_text = f"Today is {datetime.now(UTC):%d %B %Y}. {scope_note} {demo_note}\n\nQuestion: {providers.redact_pii(question)[:1000]}"
    res = llm.run(ASSISTANT_SYSTEM, user_text, tools, execute, max_steps=6)
    text, sources, invalid = grounding.citations(res.text, registry)
    unverified = grounding.unverified_numbers(text, "\n".join(evidence), question)
    last = reports[-1] if reports else {}
    limitations: list[str] = []
    for r in reports:
        for lim in r.get("limitations", []):
            if lim not in limitations:
                limitations.append(lim)
    if scoped:
        limitations.insert(0, "Results are limited to your department.")
    if prov.get("includes_demo_data"):
        limitations.append("Includes DEMO data — fictional records, not real Bathinda statistics.")
    if unverified:
        limitations.append("Figures not found verbatim in the report output (may be derived by the AI): " + ", ".join(unverified[:8])
                           + ". Check them against the tables.")
    filters: list = []
    for r in reports:
        for f in r.get("filters", []):
            if f not in filters:
                filters.append(f)
    tool_calls = [{"tool": c.name, "input": c.input, "ok": c.ok, "summary": c.summary} for c in res.tool_calls]
    return {
        "understood": True, "answer": text, "mode": "ai",
        "function": reports[0]["report"] if reports else "ai", "params": reports[0]["params"] if reports else {},
        "routing": {"router": "llm-agent", "model": res.model, "fallback_reason": None},
        "period": last.get("period"), "filters": filters, "limitations": limitations,
        "table": last.get("table"), "chart": last.get("chart"), "links": [lk for r in reports for lk in r.get("links", [])][:10],
        "reports": [{"report": r["report"], "params": r["params"], "answer": r.get("answer"), "table": r.get("table"),
                     "period": r.get("period")} for r in reports],
        "sources": sources, "tool_calls": tool_calls, "provenance": prov,
        "grounding": {"unverified_numbers": unverified, "invalid_citations_removed": invalid, "reports_used": len(reports),
                      "passages_retrieved": len(registry.passages)},
        "_usage": (res.input_tokens, res.output_tokens, res.latency_ms or int((time.monotonic() - started) * 1000)),
    }


def answer(db: Session, user: User, question: str) -> dict:
    question = question.strip()
    scoped = P.COMPLAINT_READ_ALL not in user.permission_codes
    ctx = Ctx(db=db, user=user, scope=an.Scope(department_id=user.department_id if scoped else None), scoped_note=None)
    from app.ai import llm as _llm

    if _llm.agent_enabled():
        try:
            out = answer_ai(db, user, question, ctx, scoped)
            return {"question": question, "generated_at": datetime.now(UTC),
                    "source": "Bathinda 360 database via approved read-only reports, and approved knowledge documents", **out}
        except providers.ProviderError as e:
            fallback_reason = f"AI agent unavailable: {e}"[:200]
    else:
        fallback_reason = None
    fn, params, meta = route(question)
    if fallback_reason:
        meta["fallback_reason"] = fallback_reason
    base = {"mode": "rules", "sources": [], "tool_calls": [], "reports": [],"question": question, "function": fn, "params": params, "routing": meta, "generated_at": datetime.now(UTC),
            "source": "Bathinda 360 complaint database (read-only approved analytics functions)"}
    if fn == "unknown":
        return {**base, "answer": "I can only answer questions about complaint performance, wards, departments, trends and projects "
                                  "using approved reports. Try one of the suggested questions.",
                "understood": False, "suggestions": SUGGESTED_QUESTIONS, "filters": [], "limitations": [], "table": None}
    res = FUNCTIONS[fn].run(ctx, params)
    prov = an.provenance(db, None, None)
    limitations = list(res.get("limitations", []))
    if scoped:
        limitations.insert(0, "Results are limited to your department.")
    if prov.get("includes_demo_data"):
        limitations.append("Includes DEMO data — fictional records, not real Bathinda statistics.")
    return {**base, "understood": True, "answer": res["answer"], "period": res.get("period"), "filters": res.get("filters", []),
            "limitations": limitations, "table": res.get("table"), "chart": res.get("chart"), "links": res.get("links", []),
            "provenance": prov}

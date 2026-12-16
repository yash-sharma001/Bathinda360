"""WhatsApp channel: Meta webhook, in-app simulator (demo mode), ward reports and personal opt-in."""

from __future__ import annotations

import json
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel
from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.deps import DB, CurrentUser, require
from app.core.errors import AppError, Forbidden, NotFound
from app.core.ratelimit import limiter
from app.core.rbac import P, R
from app.integrations import whatsapp as wa
from app.models import CitizenProfile, User, WhatsAppMessage, WhatsAppSession
from app.services import audit, whatsapp_bot

router = APIRouter(tags=["whatsapp"])

# A fictional, unregistered number for showing the sign-up flow in the simulator.
DEMO_NEW_NUMBER = "919000099999"


# ------------------------------------------------------------------ status + personal opt-in


@router.get("/whatsapp/status")
def status(db: DB, user: CurrentUser):
    out = wa.status()
    if P.WHATSAPP_MANAGE in user.permission_codes:
        rows = db.execute(select(WhatsAppMessage.direction, WhatsAppMessage.status, func.count())
                          .group_by(WhatsAppMessage.direction, WhatsAppMessage.status)).all()
        out["messages"] = [{"direction": d, "status": s, "count": n} for d, s, n in rows]
    return out


class OptIn(BaseModel):
    opt_in: bool


def _me(db, user: User) -> dict:
    return {"opt_in": whatsapp_bot.wants_whatsapp(db, user) if wa.mode() != "off" else False,
            "phone": user.phone, "has_phone": bool(wa.normalize_phone(user.phone)), **wa.status()}


@router.get("/me/whatsapp")
def my_whatsapp(db: DB, user: CurrentUser):
    return _me(db, user)


@router.put("/me/whatsapp")
def set_my_whatsapp(body: OptIn, db: DB, user: CurrentUser):
    if body.opt_in and not wa.normalize_phone(user.phone):
        raise AppError("Add a mobile number to your account first", code="phone_required", status_code=422)
    user.whatsapp_opt_in = body.opt_in
    p = db.scalar(select(CitizenProfile).where(CitizenProfile.user_id == user.id))
    if p:
        p.notification_preferences = {**(p.notification_preferences or {}), "whatsapp": body.opt_in}
    audit.record(db, "notifications.whatsapp_opt_in" if body.opt_in else "notifications.whatsapp_opt_out", actor=user,
                 entity_type="user", entity_id=user.id, after={"channel": "WHATSAPP"})
    db.commit()
    return _me(db, user)


# ------------------------------------------------------------------ Meta webhook (cloud mode)


@router.get("/whatsapp/webhook", response_class=PlainTextResponse, include_in_schema=False)
def verify_webhook(mode: Annotated[str, Query(alias="hub.mode")] = "", token: Annotated[str, Query(alias="hub.verify_token")] = "",
                   challenge: Annotated[str, Query(alias="hub.challenge")] = ""):
    expected = get_settings().whatsapp_verify_token
    if wa.mode() != "cloud" or not expected or mode != "subscribe" or token != expected:
        raise Forbidden("Webhook verification failed")
    return challenge


@router.post("/whatsapp/webhook", include_in_schema=False)
@limiter.limit("600/minute")
async def receive_webhook(request: Request, db: DB):
    if wa.mode() != "cloud":
        raise NotFound("WhatsApp is not connected (demo mode)")
    raw = await request.body()
    if not wa.verify_signature(raw, request.headers.get("X-Hub-Signature-256")):
        raise Forbidden("Invalid signature")
    try:
        payload = json.loads(raw or b"{}")
    except ValueError:
        raise AppError("Invalid JSON", code="validation_error", status_code=400)
    for m in wa.parse_webhook(payload):
        whatsapp_bot.handle_incoming(db, m)
        db.commit()
    return {"ok": True}


# ------------------------------------------------------------------ simulator (demo mode only)


def _demo_only() -> None:
    if wa.mode() != "demo":
        raise Forbidden("The WhatsApp simulator is only available in demo mode")


Manager = Annotated[User, Depends(require(P.WHATSAPP_MANAGE))]


def _role_label(u: User | None) -> str:
    return u.role.name if u else "Not registered"


@router.get("/whatsapp/simulator/contacts")
def sim_contacts(db: DB, user: Manager):
    _demo_only()
    picks: list[tuple[str, User | None, str]] = []

    def by_email(prefix: str) -> User | None:
        return db.scalar(select(User).where(User.email.like(f"{prefix}@%"), User.is_active.is_(True)))

    for email, hint in (("citizen", "Demo citizen — Ward 06"), ("fo.streetlight1", "Field officer — Streetlights"),
                        ("fo.streetlight2", "Field officer — Streetlights"), ("councillor.w06", "Ward 06 councillor")):
        u = by_email(email)
        if u and wa.normalize_phone(u.phone):
            picks.append((wa.normalize_phone(u.phone), u, hint))
    picks.append((DEMO_NEW_NUMBER, wa.find_user(db, DEMO_NEW_NUMBER), "New number — try registering"))
    seen = {p for p, _, _ in picks}
    for s in db.scalars(select(WhatsAppSession).order_by(WhatsAppSession.updated_at.desc()).limit(15)):
        if s.phone not in seen:
            seen.add(s.phone)
            picks.append((s.phone, wa.find_user(db, s.phone), "Recent conversation"))
    out = []
    for phone, u, hint in picks:
        last = db.scalar(select(WhatsAppMessage).where(WhatsAppMessage.phone == phone).order_by(WhatsAppMessage.created_at.desc()).limit(1))
        out.append({"phone": phone, "name": u.full_name if u else "Unknown number", "role": _role_label(u), "hint": hint,
                    "registered": u is not None, "opted_in": bool(u and whatsapp_bot.wants_whatsapp(db, u)),
                    "last_message": last.body[:80] if last else None, "last_at": last.created_at if last else None})
    return out


def _thread(db, phone: str) -> list[dict]:
    rows = db.scalars(select(WhatsAppMessage).where(WhatsAppMessage.phone == phone)
                      .order_by(WhatsAppMessage.created_at.desc(), WhatsAppMessage.direction.desc()).limit(200)).all()
    return [{"id": m.id, "direction": m.direction, "kind": m.kind, "body": m.body, "buttons": (m.payload or {}).get("buttons", []),
             "status": m.status, "created_at": m.created_at, "complaint_id": m.complaint_id} for m in reversed(rows)]


@router.get("/whatsapp/simulator/messages")
def sim_messages(db: DB, user: Manager, phone: str):
    _demo_only()
    p = wa.normalize_phone(phone)
    if not p:
        raise AppError("Invalid phone number", code="validation_error", status_code=422)
    return {"phone": p, "messages": _thread(db, p)}


@router.post("/whatsapp/simulator/send")
@limiter.limit("120/minute")
async def sim_send(request: Request, db: DB, user: Manager, phone: Annotated[str, Form()],
                   text: Annotated[str | None, Form(max_length=4000)] = None, button_id: Annotated[str | None, Form(max_length=120)] = None,
                   button_title: Annotated[str | None, Form(max_length=40)] = None,
                   latitude: Annotated[float | None, Form()] = None, longitude: Annotated[float | None, Form()] = None,
                   file: UploadFile | None = File(None)):
    """Act as the person with this phone number and send the bot a message (demo mode only)."""
    _demo_only()
    p = wa.normalize_phone(phone)
    if not p:
        raise AppError("Invalid phone number", code="validation_error", status_code=422)
    msg: dict = {"phone": p, "type": "text", "text": text or ""}
    if button_id:
        msg.update(type="button", button_id=button_id, text=button_title or button_id)
    elif latitude is not None and longitude is not None:
        msg.update(type="location", lat=latitude, lng=longitude, text=text or "")
    elif file is not None:
        raw = await file.read(get_settings().upload_max_bytes + 1)
        msg.update(type="image", image_bytes=raw, text=text or "")
    elif not (text or "").strip():
        raise AppError("Type a message", code="validation_error", status_code=422)
    whatsapp_bot.handle_incoming(db, msg)
    audit.record(db, "whatsapp.simulator_message", actor=user, entity_type="whatsapp", after={"phone": p, "type": msg["type"]},
                 request=request)
    db.commit()
    return {"phone": p, "messages": _thread(db, p)}


@router.post("/whatsapp/simulator/reset")
def sim_reset(db: DB, user: Manager, phone: Annotated[str, Form()]):
    _demo_only()
    p = wa.normalize_phone(phone)
    s = db.scalar(select(WhatsAppSession).where(WhatsAppSession.phone == p))
    if s:
        s.state, s.data = "IDLE", {}
    db.commit()
    return {"ok": True}


# ------------------------------------------------------------------ monthly ward reports


class WardReportIn(BaseModel):
    all_wards: bool = False


@router.post("/whatsapp/ward-reports/send")
@limiter.limit("10/minute")
def send_ward_reports(request: Request, body: WardReportIn, db: DB, user: CurrentUser):
    """Councillors get last month's report for their own ward; the Commissioner can send it to every councillor."""
    if body.all_wards:
        if P.WHATSAPP_MANAGE not in user.permission_codes:
            raise Forbidden("Only the Commissioner or an administrator can send reports to all wards")
        result = whatsapp_bot.send_monthly_ward_reports(db, force=True)
    else:
        if user.role.code != R.COUNCILLOR or not user.ward_id:
            raise Forbidden("Ward reports are sent to ward councillors")
        if not whatsapp_bot.wants_whatsapp(db, user):
            raise AppError("Turn on WhatsApp messages in your Notification Center first", code="whatsapp_off", status_code=422)
        start, end, label, key = whatsapp_bot.previous_month()
        sent = whatsapp_bot.send_ward_report(db, user, start, end, label)
        result = {"month": key, "sent": 1 if sent else 0}
    audit.record(db, "whatsapp.ward_reports", actor=user, entity_type="whatsapp", after=result, request=request)
    db.commit()
    return {**result, "mode": wa.mode()}


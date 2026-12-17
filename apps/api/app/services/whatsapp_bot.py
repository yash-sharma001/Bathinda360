"""WhatsApp conversations and WhatsApp versions of key notifications.

Who can do what on WhatsApp (matched by the sender's phone number):

* Citizens: register (with consent), report a problem (category, description, location or ward, optional photo),
  track their complaints, read city updates for their ward, get useful links, and confirm finished work.
* Field officers: receive new jobs with the citizen's name, phone and location; list their jobs; start work;
  mark work done with an after-work photo.
* Ward councillors: confirm finished work in their ward and receive the monthly ward report.
* Other staff: a short summary of open and overdue complaints in their scope.

Every action goes through the same services as the web app, so permissions, deadlines, audit and the
"only the citizen or councillor can close it" rule apply unchanged.
"""

from __future__ import annotations

import re
import secrets
import uuid
from contextvars import ContextVar
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.rbac import P, R
from app.core.security import hash_password
from app.integrations import whatsapp as wa
from app.models import (
    Attachment,
    CitizenProfile,
    Complaint,
    ComplaintCategory,
    Role,
    User,
    Ward,
    WhatsAppMessage,
    WhatsAppSession,
)
from app.models import ComplaintStatus as S

CONSENT_VERSION = "2026-12-v1"
# While the bot itself is replying to someone, generic WhatsApp notifications to that person are skipped:
# the bot's own reply already says the same thing.
_quiet: ContextVar[frozenset] = ContextVar("whatsapp_quiet", default=frozenset())
MENU_WORDS = {"hi", "hello", "hey", "menu", "start", "0", "help", "namaste", "sat sri akal", "ssa"}
REF_RE = re.compile(r"\bB360-[A-Z0-9-]+\b", re.I)

STATUS_LABEL = {
    S.SUBMITTED: "Received", S.ASSIGNED: "Officer assigned", S.IN_PROGRESS: "Work in progress",
    S.PENDING_APPROVAL: "Work done, waiting for confirmation", S.RESOLVED: "Resolved", S.CLOSED: "Closed",
    S.REJECTED: "Closed without action", S.REOPENED: "Reopened",
}


def _now() -> datetime:
    return datetime.now(UTC)


def _fmt(d: datetime | None) -> str:
    if not d:
        return "—"
    ist = d.astimezone(UTC) + timedelta(hours=5, minutes=30)
    return ist.strftime("%d %b, %I:%M %p IST").lstrip("0")


def _maps(c: Complaint) -> str | None:
    if c.latitude is None or c.longitude is None:
        return None
    return f"https://maps.google.com/?q={c.latitude:.6f},{c.longitude:.6f}"


# ------------------------------------------------------------------ session + send helpers


def _session(db: Session, phone: str) -> WhatsAppSession:
    s = db.scalar(select(WhatsAppSession).where(WhatsAppSession.phone == phone))
    if not s:
        s = WhatsAppSession(phone=phone, state="IDLE", data={})
        db.add(s)
        db.flush()
    return s


def _set(sess: WhatsAppSession, state: str, **data) -> None:
    sess.state = state
    sess.data = data


class Reply:
    """Collects the bot's replies for one inbound message."""

    def __init__(self, db: Session, phone: str, user: User | None):
        self.db, self.phone, self.user = db, phone, user

    def __call__(self, text: str, buttons: list[tuple[str, str]] | None = None, complaint_id: uuid.UUID | None = None) -> None:
        wa.send(self.db, self.phone, text, buttons=buttons, user=self.user, complaint_id=complaint_id,
                is_demo=bool(self.user and self.user.is_demo))


def send_to_user(db: Session, user: User, text: str, buttons: list[tuple[str, str]] | None = None,
                 complaint_id: uuid.UUID | None = None) -> WhatsAppMessage | None:
    phone = wa.normalize_phone(user.phone)
    if not phone:
        return None
    return wa.send(db, phone, text, buttons=buttons, user=user, complaint_id=complaint_id, is_demo=user.is_demo)


def is_quiet(user: User) -> bool:
    return user.id in _quiet.get()


def wants_whatsapp(db: Session, user: User) -> bool:
    if wa.mode() == "off" or not user.is_active or not wa.normalize_phone(user.phone):
        return False
    if user.whatsapp_opt_in:
        return True
    if user.role.code == R.CITIZEN:
        p = db.scalar(select(CitizenProfile).where(CitizenProfile.user_id == user.id))
        return bool(p and (p.notification_preferences or {}).get("whatsapp"))
    return False


# ------------------------------------------------------------------ inbound entry point


def handle_incoming(db: Session, msg: dict) -> None:
    """Process one inbound message: {phone, type, text?, button_id?, lat?, lng?, image_bytes?, provider_id?}."""
    phone = wa.normalize_phone(msg.get("phone"))
    if not phone:
        return
    if msg.get("provider_id") and db.scalar(select(WhatsAppMessage.id).where(WhatsAppMessage.provider_message_id == msg["provider_id"])):
        return  # Meta retries webhooks; process each message once
    user = wa.find_user(db, phone)
    kind = {"text": "TEXT", "button": "BUTTON", "location": "LOCATION", "image": "IMAGE"}.get(msg.get("type") or "", "TEXT")
    shown = msg.get("text") or ""
    if kind == "LOCATION":
        shown = f"📍 Location {msg.get('lat')}, {msg.get('lng')}" + (f" ({shown})" if shown else "")
    elif kind == "IMAGE":
        shown = "📷 Photo" + (f": {shown}" if shown else "")
    db.add(WhatsAppMessage(phone=phone, user_id=user.id if user else None, direction="IN", kind=kind, body=shown[:4096] or "(empty)",
                           payload={k: msg[k] for k in ("button_id", "lat", "lng") if msg.get(k) is not None},
                           status="RECEIVED", provider_message_id=msg.get("provider_id"),
                           is_demo=wa.mode() == "demo" or bool(user and user.is_demo)))
    sess = _session(db, phone)
    sess.last_inbound_at = _now()
    sess.user_id = user.id if user else None
    reply = Reply(db, phone, user)
    try:
        _dispatch(db, sess, user, msg, reply)
    except AppError as e:
        reply(f"⚠️ {e.message}")
    db.flush()


def _dispatch(db: Session, sess: WhatsAppSession, user: User | None, msg: dict, reply: Reply) -> None:
    text = (msg.get("text") or "").strip()
    low = text.lower()
    button = msg.get("button_id") or ""

    if user is None:
        return _onboarding(db, sess, msg, text, reply)
    if low == "stop":
        _set_whatsapp(db, user, False)
        _set(sess, "IDLE")
        return reply("You will no longer get Bathinda 360 updates on WhatsApp. Send *SUBSCRIBE* to turn them back on.")
    if low == "subscribe":
        _set_whatsapp(db, user, True)
        return reply("✅ WhatsApp updates are on again.")
    if low in ("cancel", "stop flow", "exit"):
        _set(sess, "IDLE")
        return reply("Cancelled. Send *menu* any time to see the options.")
    if low in MENU_WORDS or button == "menu":
        _set(sess, "IDLE")
        return _menu(db, user, reply)

    # Buttons work from any state.
    if button.startswith(("cf_yes:", "cf_no:")):
        return _confirm_button(db, sess, user, button, reply)
    if button.startswith("start:"):
        return _start_job(db, user, _complaint(db, button.split(":", 1)[1]), reply)
    if button.startswith("done:"):
        return _begin_done(db, sess, user, _complaint(db, button.split(":", 1)[1]), reply)
    if button == "jobs":
        return _my_jobs(db, user, reply)
    if button == "report":
        return _begin_report(db, sess, user, reply)
    if button.startswith("menu_"):
        _set(sess, "IDLE")
        return _menu_choice(db, sess, user, button, reply)

    # Typed commands with a reference number: START / DONE / YES / NO / STATUS B360-...
    ref = REF_RE.search(text)
    if ref and sess.state == "IDLE":
        word = low.split()[0] if low else ""
        c = db.scalar(select(Complaint).where(Complaint.reference_no == ref.group(0).upper()))
        if c is None:
            return reply(f"I could not find {ref.group(0).upper()}. Check the reference number.")
        if word == "start":
            return _start_job(db, user, c, reply)
        if word == "done":
            return _begin_done(db, sess, user, c, reply)
        if word in ("yes", "fixed"):
            return _confirm_button(db, sess, user, f"cf_yes:{c.id}", reply)
        if word in ("no", "notfixed"):
            return _confirm_button(db, sess, user, f"cf_no:{c.id}", reply)
        return _status_one(db, user, c, reply)

    handler = STATE_HANDLERS.get(sess.state)
    if handler:
        return handler(db, sess, user, msg, text, reply)
    return _menu_choice(db, sess, user, low, reply)


# ------------------------------------------------------------------ onboarding (new numbers)


def _onboarding(db: Session, sess: WhatsAppSession, msg: dict, text: str, reply: Reply) -> None:
    low = (msg.get("button_id") or text).lower()
    if sess.state == "ASK_NAME":
        name = re.sub(r"\s+", " ", text).strip()
        if not (2 <= len(name) <= 80) or msg.get("type") != "text":
            return reply("Please type your full name (2–80 letters).")
        return _register(db, sess, name, reply)
    if sess.state == "CONSENT":
        if low in ("yes", "y", "agree", "haan", "ha", "1"):
            _set(sess, "ASK_NAME")
            return reply("Thank you. What is your full name?")
        if low in ("no", "n", "2"):
            _set(sess, "IDLE")
            return reply("No problem. Nothing has been saved. You can still use the website or call 112 in an emergency.")
    _set(sess, "CONSENT")
    reply("🙏 Sat Sri Akal! Welcome to *Bathinda 360* — report civic problems and track them on WhatsApp.\n\n"
          "To do this we create an account with *this phone number* and the name you give. Your details are used only to "
          "handle your complaints and send you updates, and are not shown publicly. You can stop any time by sending *STOP*.\n\n"
          "Do you agree?", buttons=[("yes", "Yes, I agree"), ("no", "No")])


def _register(db: Session, sess: WhatsAppSession, name: str, reply: Reply) -> None:
    role = db.scalar(select(Role).where(Role.code == R.CITIZEN))
    demo = wa.mode() == "demo"
    user = User(email=f"wa.{sess.phone}@whatsapp.bathinda360.invalid", phone=wa.local10(sess.phone), full_name=name,
                password_hash=hash_password(secrets.token_urlsafe(24)), role_id=role.id, whatsapp_opt_in=True, is_demo=demo)
    db.add(user)
    db.flush()
    db.add(CitizenProfile(user_id=user.id, consent_version=CONSENT_VERSION, consent_at=_now(), is_demo=demo,
                          notification_preferences={"in_app": True, "email": False, "sms": False, "whatsapp": True}))
    db.flush()
    db.refresh(user)
    from app.services import audit
    audit.record(db, "auth.register_whatsapp", actor=user, entity_type="user", entity_id=user.id, after={"channel": "WHATSAPP"})
    sess.user_id = user.id
    _set(sess, "IDLE")
    reply.user = user
    reply(f"✅ You are registered, {name.split()[0]}.")
    _menu(db, user, reply)


# ------------------------------------------------------------------ menus


def _set_whatsapp(db: Session, user: User, on: bool) -> None:
    user.whatsapp_opt_in = on
    p = db.scalar(select(CitizenProfile).where(CitizenProfile.user_id == user.id))
    if p:
        p.notification_preferences = {**(p.notification_preferences or {}), "whatsapp": on}
    from app.services import audit
    audit.record(db, "notifications.whatsapp_opt_in" if on else "notifications.whatsapp_opt_out", actor=user,
                 entity_type="user", entity_id=user.id, after={"channel": "WHATSAPP"})


def _pending_confirmations(db: Session, user: User) -> list[Complaint]:
    q = select(Complaint).where(Complaint.status == S.PENDING_APPROVAL)
    if user.role.code == R.CITIZEN:
        q = q.where(Complaint.citizen_id == user.id)
    elif user.role.code == R.COUNCILLOR and user.ward_id:
        q = q.where(Complaint.ward_id == user.ward_id)
    else:
        return []
    return list(db.scalars(q.order_by(Complaint.confirm_requested_at.asc().nullslast()).limit(10)).unique())


def _menu(db: Session, user: User, reply: Reply) -> None:
    first = user.full_name.split()[0]
    code = user.role.code
    if code == R.CITIZEN:
        pending = _pending_confirmations(db, user)
        lines = ["1️⃣ Report a problem", "2️⃣ Track my complaints", "3️⃣ City updates for my area", "4️⃣ Useful info & official services"]
        if pending:
            lines.append(f"5️⃣ Confirm finished work ({len(pending)} waiting)")
        lines.append("6️⃣ Ask a question (help assistant)")
        return reply(f"Hello {first} 👋 What would you like to do? Reply with a number.\n\n" + "\n".join(lines),
                     buttons=[("report", "Report a problem"), ("menu_2", "Track complaints"), ("menu_3", "City updates")])
    if code == R.FIELD_OFFICER:
        return reply(f"Hello {first}. Reply with a number:\n\n1️⃣ My jobs\n\nYou can also type *START <ref>* to start a job "
                     "or *DONE <ref>* to mark it done with a photo.", buttons=[("jobs", "My jobs")])
    if code == R.COUNCILLOR:
        n = len(_pending_confirmations(db, user))
        return reply(f"Hello {first}. Reply with a number:\n\n1️⃣ Work waiting for my confirmation ({n})\n2️⃣ Ward report (last 30 days)",
                     buttons=[("menu_1", "To confirm"), ("menu_2", "Ward report")])
    return reply(f"Hello {first}. Reply *1* for a summary of open and overdue complaints in your area of responsibility.")


def _menu_choice(db: Session, sess: WhatsAppSession, user: User, low: str, reply: Reply) -> None:
    choice = low.removeprefix("menu_")
    code = user.role.code
    if code == R.CITIZEN:
        if choice == "1" or "report" in low or "complaint" in low and "my" not in low:
            return _begin_report(db, sess, user, reply)
        if choice == "2" or "track" in low:
            return _my_complaints(db, user, reply)
        if choice == "3" or "update" in low:
            return _city_updates(db, user, reply)
        if choice == "4" or "info" in low:
            return _info(reply)
        if choice == "5" or "confirm" in low:
            return _ask_pending(db, user, reply)
        if choice == "6" or low in ("ask", "question", "help"):
            _set(sess, "ASK_Q")
            return reply("Type your question in one message — for example *How do I pay property tax?* or "
                         "*How long does a streetlight repair take?* I answer from Bathinda 360’s approved documents.")
        if _looks_like_question(low):
            return _answer_question(db, user, low, reply)
    elif code == R.FIELD_OFFICER and choice == "1":
        return _my_jobs(db, user, reply)
    elif code == R.COUNCILLOR:
        if choice == "1":
            return _ask_pending(db, user, reply)
        if choice == "2":
            end = _now()
            return send_ward_report(db, user, end - timedelta(days=30), end, "last 30 days", reply=reply)
    elif choice == "1":
        return _staff_summary(db, user, reply)
    reply("Sorry, I did not understand that.")
    _menu(db, user, reply)


# ------------------------------------------------------------------ citizen: report a problem


def _categories(db: Session) -> list[ComplaintCategory]:
    q = select(ComplaintCategory).where(ComplaintCategory.is_active.is_(True), ComplaintCategory.authority == "MC",
                                        ComplaintCategory.department_id.isnot(None))
    return list(db.scalars(q.order_by(ComplaintCategory.name)).unique())[:30]


def _begin_report(db: Session, sess: WhatsAppSession, user: User, reply: Reply) -> None:
    if P.COMPLAINT_CREATE not in user.permission_codes:
        return reply("Complaints are filed by citizens. Send *menu* to see your options.")
    cats = _categories(db)
    _set(sess, "R_CAT", cat_ids=[str(c.id) for c in cats])
    lines = [f"{i}. {c.name}" for i, c in enumerate(cats, 1)]
    reply("What kind of problem is it? Reply with a number.\n\n" + "\n".join(lines) + "\n\n0. Not sure / something else\n\n(Send *cancel* to stop.)")


def _r_cat(db, sess, user, msg, text, reply):
    ids = sess.data.get("cat_ids", [])
    if text.isdigit() and 0 <= int(text) <= len(ids):
        cat_id = ids[int(text) - 1] if int(text) else None
        _set(sess, "R_DESC", cat_id=cat_id)
        return reply("Describe the problem in a sentence or two (what, and since when).")
    reply(f"Please reply with a number from 0 to {len(ids)}.")


def _r_desc(db, sess, user, msg, text, reply):
    if msg.get("type") != "text" or len(text) < 10:
        return reply("Please describe the problem in at least 10 characters.")
    _set(sess, "R_LOC", **sess.data, description=text[:4000])
    reply("📍 Where is it? Share the location (📎 → *Location* → send your current or a pinned location), "
          "or type your *ward number* (1–50).")


def _r_loc(db, sess, user, msg, text, reply):
    from app.services import complaints as svc
    if msg.get("type") == "location" and msg.get("lat") is not None:
        lat, lng = float(msg["lat"]), float(msg["lng"])
        ward = svc.find_ward(db, lat, lng)
        if ward is None:
            return reply("That location is outside the Bathinda wards on record. Share a location inside the city, or type the ward number.")
        _set(sess, "R_ADDR", **sess.data, lat=lat, lng=lng, ward_id=str(ward.id), ward_label=f"Ward {ward.number}")
    else:
        m = re.search(r"\d+", text)
        ward = db.scalar(select(Ward).where(Ward.number == int(m.group(0)))) if m else None
        if ward is None:
            return reply("Please share a location or type a valid ward number (1–50).")
        _set(sess, "R_ADDR", **sess.data, ward_id=str(ward.id), ward_label=f"Ward {ward.number}")
    reply("Add an address or a nearby landmark (for example *near Gurdwara, Street 4*), or reply *skip*.")


def _r_addr(db, sess, user, msg, text, reply):
    addr = None if text.lower() in ("skip", "no", "-") else text[:255]
    _set(sess, "R_PHOTO", **sess.data, address=addr)
    reply("📷 Send a photo of the problem, or reply *skip*.", buttons=[("skip", "Skip photo")])


def _r_photo(db, sess, user, msg, text, reply):
    photo = msg.get("image_bytes")
    if msg.get("type") == "image" and photo is None and msg.get("media_id"):
        photo = wa.fetch_media(msg["media_id"])
    if photo is None and (msg.get("button_id") or text).lower() != "skip":
        return reply("Please send a photo, or reply *skip*.")
    return _create_complaint(db, sess, user, photo, reply)


def _create_complaint(db: Session, sess: WhatsAppSession, user: User, photo: bytes | None, reply: Reply) -> None:
    from app.services import complaints as svc
    d = sess.data
    desc = d["description"]
    cat = db.get(ComplaintCategory, uuid.UUID(d["cat_id"])) if d.get("cat_id") else None
    title = re.split(r"(?<=[.!?])\s", desc)[0][:80].strip()
    if len(title) < 5:
        title = (cat.name if cat else "Civic problem reported on WhatsApp")[:80]
    data = {"title": title, "description": desc, "category_id": cat.id if cat else None, "ward_id": uuid.UUID(d["ward_id"]),
            "latitude": d.get("lat"), "longitude": d.get("lng"), "address_text": d.get("address"), "source": "WHATSAPP"}
    token = _quiet.set(_quiet.get() | {user.id})
    try:
        c = svc.create(db, user, data)
        db.flush()
    finally:
        _quiet.reset(token)
    if photo:
        _attach(db, user, c, photo, "CITIZEN_EVIDENCE", "whatsapp-photo.jpg")
    _set(sess, "IDLE")
    db.refresh(c)
    who = f"Assigned to *{c.current_assignee.full_name}*." if c.current_assignee else (
        f"Sent to *{c.department.name}*." if c.department else "A department will review it shortly.")
    reply(f"✅ Complaint registered: *{c.reference_no}*\n{c.title}\n{d.get('ward_label', '')}\n\n{who}\n"
          f"Resolve by: {_fmt(c.sla_due_at)}\n\nYou will get updates here. Send *{c.reference_no}* any time to check its status.\n"
          f"Track online: {wa.link(f'/citizen/complaints/{c.id}')}", complaint_id=c.id)


def _attach(db: Session, user: User, c: Complaint, raw: bytes, kind: str, name: str) -> None:
    from app.ai import service as ai
    from app.services import audit, storage
    processed = storage.process_image(raw, name)
    db.add(Attachment(entity_type="complaint", entity_id=c.id, complaint_id=c.id, kind=kind, file_name=processed["file_name"],
                      stored_path=processed["stored_path"], mime_type=processed["mime_type"], size_bytes=processed["size_bytes"],
                      sha256=processed["sha256"], uploaded_by_id=user.id, is_demo=c.is_demo,
                      ai_analysis=ai.analyse_image(processed["bytes"], processed["mime_type"])))
    audit.record(db, "attachment.upload", actor=user, entity_type="complaint", entity_id=c.id,
                 after={"kind": kind, "sha256": processed["sha256"], "channel": "WHATSAPP"})
    db.flush()


# ------------------------------------------------------------------ citizen: track, updates, info


def _status_line(c: Complaint) -> str:
    who = f" · {c.current_assignee.full_name}" if c.current_assignee else ""
    return f"*{c.reference_no}* — {c.title[:60]}\n   {STATUS_LABEL.get(c.status, c.status)}{who}"


def _my_complaints(db: Session, user: User, reply: Reply) -> None:
    items = list(db.scalars(select(Complaint).where(Complaint.citizen_id == user.id).order_by(Complaint.created_at.desc()).limit(5)).unique())
    if not items:
        return reply("You have no complaints yet. Reply *1* to report a problem.")
    reply("Your latest complaints:\n\n" + "\n\n".join(_status_line(c) for c in items) +
          "\n\nSend a reference number (e.g. " + items[0].reference_no + ") for details.")


def _status_one(db: Session, user: User, c: Complaint, reply: Reply) -> None:
    from app.services import complaints as svc
    if not svc.can_view(user, c):
        return reply("You can only check complaints you filed or that belong to your work.")
    lines = [_status_line(c), f"Ward: {c.ward.number if c.ward else '—'} · Resolve by: {_fmt(c.sla_due_at)}"]
    if c.status == S.PENDING_APPROVAL and user.id == c.citizen_id:
        lines.append("\nThe officer has marked the work as done. Is it fixed?")
        return reply("\n".join(lines), buttons=[(f"cf_yes:{c.id}", "Yes, it's fixed"), (f"cf_no:{c.id}", "No, not fixed")], complaint_id=c.id)
    reply("\n".join(lines), complaint_id=c.id)


def _city_updates(db: Session, user: User, reply: Reply) -> None:
    from app.services import announcements as ann
    p = db.scalar(select(CitizenProfile).where(CitizenProfile.user_id == user.id))
    ward_id = (p.ward_id if p else None) or user.ward_id
    items = list(db.scalars(ann.visible_query(_now(), ward_id=ward_id).order_by(
        ann.Announcement.published_at.desc()).limit(5)).unique())
    if not items:
        return reply(f"No current city updates. All updates: {wa.link('/info')}")
    def one(a):
        icon = {"URGENT": "🚨", "ADVISORY": "⚠️"}.get(a.severity, "📢")
        scope = f"Ward {a.ward.number}" if a.ward else "City-wide"
        return f"{icon} *{a.title}*\n{scope} · {a.issuer_label}\n{a.body[:200]}{'…' if len(a.body) > 200 else ''}"
    reply("Latest updates for you:\n\n" + "\n\n".join(one(a) for a in items) + f"\n\nAll updates: {wa.link('/info')}")


def _info(reply: Reply) -> None:
    reply("ℹ️ *Useful information*\n\n"
          f"• Bathinda Info Center (updates, services, contacts): {wa.link('/info')}\n"
          f"• Official MC & state services (property tax, water bills, certificates): {wa.link('/services')}\n"
          "• Punjab mSeva: https://mseva.lgpunjab.gov.in/\n"
          "• Emergency: call *112* (police, fire, ambulance)\n\n"
          "Payments and certificates are handled on the official portals — Bathinda 360 links to them and does not replace them.")


# ------------------------------------------------------------------ confirmation of finished work


def _complaint(db: Session, cid: str) -> Complaint:
    try:
        c = db.get(Complaint, uuid.UUID(cid))
    except ValueError:
        c = None
    if c is None:
        raise AppError("That complaint could not be found.", code="not_found", status_code=404)
    return c


def _ask_pending(db: Session, user: User, reply: Reply) -> None:
    items = _pending_confirmations(db, user)
    if not items:
        return reply("Nothing is waiting for your confirmation right now. 👍")
    for c in items[:5]:
        _confirmation_message(db, user, c, reply)


def _confirmation_message(db: Session, user: User, c: Complaint, reply) -> None:
    officer = c.current_assignee.full_name if c.current_assignee else "The field officer"
    photo = "with an after-work photo " if any(a.kind == "RESOLUTION_EVIDENCE" for a in db.scalars(
        select(Attachment).where(Attachment.complaint_id == c.id))) else ""
    where = f"Ward {c.ward.number}" if c.ward else ""
    reply(f"🔧 *Is it fixed?* {c.reference_no}\n{c.title}\n{where}\n\n{officer} marked this work as done {photo}"
          f"on {_fmt(c.confirm_requested_at)}.\nPhotos: {wa.link(('/citizen/complaints/' if user.id == c.citizen_id else '/app/complaints/') + str(c.id))}\n\n"
          "Please confirm. It is not closed until you do.",
          buttons=[(f"cf_yes:{c.id}", "Yes, it's fixed"), (f"cf_no:{c.id}", "No, not fixed")], complaint_id=c.id)


def _confirm_button(db: Session, sess: WhatsAppSession, user: User, button: str, reply: Reply) -> None:
    from app.services import workflow
    action, cid = button.split(":", 1)
    c = _complaint(db, cid)
    if workflow.confirmer_role(db, user, c) is None:
        return reply("Only the person who reported it or the ward councillor can confirm this work.")
    if c.status != S.PENDING_APPROVAL:
        return reply(f"{c.reference_no} is not waiting for confirmation (status: {STATUS_LABEL.get(c.status, c.status)}).")
    if action == "cf_yes":
        if user.role.code == R.CITIZEN:
            _set(sess, "C_RATE", cid=str(c.id))
            return reply("Glad to hear it! How would you rate the service? Reply *1* (poor) to *5* (excellent), or *skip*.")
        workflow.confirm_completion(db, user, c, done=True, note="Confirmed on WhatsApp")
        _set(sess, "IDLE")
        return reply(f"✅ Thank you. {c.reference_no} is confirmed as done.", complaint_id=c.id)
    _set(sess, "C_REASON", cid=str(c.id))
    reply("Sorry about that. What is still wrong? (A short description helps the officer fix it.)")


def _c_rate(db, sess, user, msg, text, reply):
    from app.services import workflow
    rating = int(text) if text.isdigit() and 1 <= int(text) <= 5 else None
    if rating is None and text.lower() != "skip":
        return reply("Please reply with a number from 1 to 5, or *skip*.")
    c = _complaint(db, sess.data["cid"])
    workflow.confirm_completion(db, user, c, done=True, note="Confirmed on WhatsApp", rating=rating)
    _set(sess, "IDLE")
    reply(f"✅ Thank you! {c.reference_no} is now closed." + (f" You rated it {rating}/5." if rating else ""), complaint_id=c.id)


def _c_reason(db, sess, user, msg, text, reply):
    from app.services import workflow
    if len(text) < 5:
        return reply("Please describe what is still wrong (at least 5 characters).")
    c = _complaint(db, sess.data["cid"])
    workflow.confirm_completion(db, user, c, done=False, note=text[:1000])
    _set(sess, "IDLE")
    reply(f"Noted. {c.reference_no} has been sent back to the officer for rework. We will update you here.", complaint_id=c.id)


# ------------------------------------------------------------------ field officers


def _my_jobs(db: Session, user: User, reply: Reply) -> None:
    if user.role.code != R.FIELD_OFFICER:
        return reply("Job lists are for field officers.")
    jobs = list(db.scalars(select(Complaint).where(Complaint.current_assignee_id == user.id,
                                                   Complaint.status.in_([S.ASSIGNED, S.IN_PROGRESS, S.REOPENED]))
                           .order_by(Complaint.sla_due_at.asc().nullslast()).limit(8)).unique())
    if not jobs:
        return reply("You have no open jobs. 👍")
    reply(f"You have {len(jobs)} open job(s), most urgent first:")
    for c in jobs:
        _job_card(db, c, reply, header="")


def _job_card(db: Session, c: Complaint, reply, header: str) -> None:
    citizen = c.citizen
    lines = [header] if header else []
    lines += [f"*{c.reference_no}* — {c.title}", f"Status: {STATUS_LABEL.get(c.status, c.status)} · Priority: {c.priority.title()}"]
    if citizen:
        lines.append(f"👤 {citizen.full_name}" + (f" · 📞 {citizen.phone}" if citizen.phone else ""))
    place = ", ".join(x for x in [c.address_text, f"near {c.landmark}" if c.landmark else None,
                                  f"Ward {c.ward.number}" if c.ward else None] if x)
    if place:
        lines.append(f"📍 {place}")
    if _maps(c):
        lines.append(f"🧭 Directions: {_maps(c)}")
    if c.status == S.ASSIGNED:
        lines.append(f"Start by: {_fmt(c.start_due_at)}")
    lines.append(f"Resolve by: {_fmt(c.sla_due_at)}")
    buttons = [(f"start:{c.id}", "Start work")] if c.status == S.ASSIGNED else (
        [(f"done:{c.id}", "Mark work done")] if c.status == S.IN_PROGRESS else [])
    reply("\n".join(lines), buttons=buttons + [("jobs", "My jobs")], complaint_id=c.id)


def _start_job(db: Session, user: User, c: Complaint, reply: Reply) -> None:
    from app.services import complaints as svc
    svc.start_work(db, user, c, "Started (via WhatsApp)")
    reply(f"▶️ Work started on {c.reference_no}. When the job is finished, tap *Mark work done* and send an after-work photo.",
          buttons=[(f"done:{c.id}", "Mark work done")], complaint_id=c.id)


def _begin_done(db: Session, sess: WhatsAppSession, user: User, c: Complaint, reply: Reply) -> None:
    if c.current_assignee_id != user.id:
        return reply("Only the officer assigned to this job can mark it done.")
    if c.status != S.IN_PROGRESS:
        return reply(f"{c.reference_no} is not in progress (status: {STATUS_LABEL.get(c.status, c.status)}). Start work first.")
    _set(sess, "F_PHOTO", cid=str(c.id))
    reply(f"📷 Send an *after-work photo* of {c.reference_no} as proof.")


def _f_photo(db, sess, user, msg, text, reply):
    photo = msg.get("image_bytes")
    if msg.get("type") == "image" and photo is None and msg.get("media_id"):
        photo = wa.fetch_media(msg["media_id"])
    if photo is None:
        return reply("An after-work photo is required. Please send a photo (or *cancel*).")
    c = _complaint(db, sess.data["cid"])
    _attach(db, user, c, photo, "RESOLUTION_EVIDENCE", "whatsapp-after-work.jpg")
    _set(sess, "F_NOTE", cid=str(c.id))
    reply("Photo received ✅. Now describe the work done in one line.")


def _f_note(db, sess, user, msg, text, reply):
    from app.services import complaints as svc
    if len(text) < 5:
        return reply("Please describe the work done (at least 5 characters).")
    c = _complaint(db, sess.data["cid"])
    svc.submit_resolution(db, user, c, text[:1000] + " (via WhatsApp)", require_evidence=True)
    _set(sess, "IDLE")
    reply(f"✅ {c.reference_no} marked as done. The citizen or ward councillor has been asked to confirm. "
          "It is not closed until they do.", complaint_id=c.id)


# ------------------------------------------------------------------ other staff


def _staff_summary(db: Session, user: User, reply: Reply) -> None:
    from app.services import analytics as an
    scope = an.Scope(department_id=user.department_id) if user.role.code == R.DEPARTMENT_HEAD else an.Scope()
    end = _now()
    k = an.kpis(db, end - timedelta(days=30), end, scope)
    area = user.department.name if user.role.code == R.DEPARTMENT_HEAD and user.department else "Bathinda (city-wide)"
    reply(f"📊 *{area}* — last 30 days\nReceived: {k['received']} · Resolved: {k['resolved']}\n"
          f"Open now: {k['open_now']} (overdue {k['overdue_now']}, critical {k['critical_open']})\n"
          f"Within deadline: {k['sla_compliance_pct'] if k['sla_compliance_pct'] is not None else '—'}%\n\nDashboard: {wa.link('/app')}")


# ------------------------------------------------------------------ outbound: jobs, confirmations, reports


def send_assignment(db: Session, officer: User, c: Complaint) -> None:
    if wants_whatsapp(db, officer):
        _job_card(db, c, lambda text, buttons=None, complaint_id=None: send_to_user(db, officer, text, buttons, complaint_id),
                  header="🆕 *New job assigned to you*")


def send_confirmation_prompt(db: Session, user: User, c: Complaint) -> None:
    if wants_whatsapp(db, user):
        _confirmation_message(db, user, c, lambda text, buttons=None, complaint_id=None: send_to_user(db, user, text, buttons, complaint_id))


def send_ward_report(db: Session, councillor: User, start: datetime, end: datetime, label: str, reply=None) -> WhatsAppMessage | None:
    from app.services import analytics as an
    ward = councillor.ward
    if ward is None:
        return None
    scope = an.Scope(ward_id=ward.id)
    k = an.kpis(db, start, end, scope)
    top = [c for c in an.by_category(db, start, end, scope) if c["received"]][:3]
    pct = lambda v: "—" if v is None else f"{v}%"  # noqa: E731
    text = (f"📊 *Ward {ward.number:02d} – {ward.name}: report for {label}*"
            + (" (DEMO DATA — fictional)" if ward.is_demo else "") + "\n\n"
            f"Complaints received: {k['received']}\nResolved: {k['resolved']} · within deadline: {pct(k['sla_compliance_pct'])}\n"
            f"Average time to fix: {k['avg_resolution_hours'] if k['avg_resolution_hours'] is not None else '—'} h\n"
            f"Citizen rating: {k['avg_rating'] if k['avg_rating'] is not None else '—'}/5 ({k['feedback_count']} ratings)\n"
            f"Open now: {k['open_now']} (overdue {k['overdue_now']}) · reopened: {k['reopened']}\n"
            + ("Top issues: " + ", ".join(f"{c['category_name']} ({c['received']})" for c in top) + "\n" if top else "")
            + f"\nFull ward dashboard: {wa.link(f'/app/wards/{ward.id}')}")
    if reply is not None:
        reply(text)
        return None
    if not wants_whatsapp(db, councillor):
        return None
    return send_to_user(db, councillor, text)


def previous_month(now: datetime | None = None) -> tuple[datetime, datetime, str, str]:
    now = now or _now()
    first_this = now.astimezone(UTC).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    first_prev = (first_this - timedelta(days=1)).replace(day=1)
    return first_prev, first_this, first_prev.strftime("%B %Y"), first_prev.strftime("%Y-%m")


def send_monthly_ward_reports(db: Session, *, force: bool = False, ward_id: uuid.UUID | None = None) -> dict:
    """Send last month's report to every ward councillor once per month (or on demand with ``force``)."""
    from app.models import SystemSetting
    start, end, label, key = previous_month()
    setting = db.get(SystemSetting, "whatsapp.ward_reports")
    if not force and setting and (setting.value or {}).get("last_month") == key:
        return {"month": key, "sent": 0, "skipped": "already sent"}
    q = select(User).join(Role).where(Role.code == R.COUNCILLOR, User.is_active.is_(True))
    if ward_id:
        q = q.where(User.ward_id == ward_id)
    sent = sum(1 for u in db.scalars(q).unique() if send_ward_report(db, u, start, end, label) is not None)
    if not force:
        if setting is None:
            db.add(SystemSetting(key="whatsapp.ward_reports", value={"last_month": key},
                                 description="Month for which WhatsApp ward reports were last sent"))
        else:
            setting.value = {"last_month": key}
    return {"month": key, "sent": sent}


def _looks_like_question(low: str) -> bool:
    return len(low) >= 10 and ("?" in low or low.startswith(("how ", "what ", "where ", "when ", "which ", "who ", "can i",
                                                             "is ", "do i", "kya ", "kaise ", "kithe ", "ਕਿਵੇਂ", "ਕੀ ", "कैसे", "क्या ")))


def _answer_question(db: Session, user: User, question: str, reply: Reply) -> None:
    from app.ai import help as help_ai

    res = help_ai.answer(db, question[:500], user=user, channel="WHATSAPP")
    lines = [res["answer"]]
    if res["sources"]:
        lines.append("\n📚 *Sources*")
        for src in res["sources"][:4]:
            url = src.get("url")
            link = (wa.link(url) if url and url.startswith("/") else url) or ""
            lines.append(f"[{src['id']}] {src['title']}" + (" (demo)" if src.get("is_demo") else "") + (f" — {link}" if link else ""))
    for note in res.get("notes", [])[:2]:
        lines.append(f"\n_{note}_")
    lines.append("\nSend *6* to ask another question or *menu* for options.")
    reply("\n".join(lines)[:3500])


def _ask_q(db: Session, sess: WhatsAppSession, user: User, msg: dict, text: str, reply: Reply) -> None:
    _set(sess, "IDLE")
    if msg.get("type") != "text" or len(text.strip()) < 3:
        return reply("Please type your question as a text message. Send *menu* for options.")
    _answer_question(db, user, text.strip(), reply)


STATE_HANDLERS = {
    "ASK_Q": _ask_q,
    "R_CAT": _r_cat, "R_DESC": _r_desc, "R_LOC": _r_loc, "R_ADDR": _r_addr, "R_PHOTO": _r_photo,
    "C_RATE": _c_rate, "C_REASON": _c_reason, "F_PHOTO": _f_photo, "F_NOTE": _f_note,
}

"""WhatsApp channel adapter.

Modes (``WHATSAPP_MODE``):

* ``demo`` (default): outbound messages are stored as ``SIMULATED_NOT_SENT`` and shown in the in-app WhatsApp
  simulator. Nothing leaves the server, and nothing claims to have been delivered.
* ``cloud``: Meta WhatsApp Business Cloud API (Graph API ``/{phone_number_id}/messages``). Needs a verified
  WhatsApp Business account, a registered number, an access token, the app secret (for webhook signatures) and
  approved message templates for business-initiated messages. NOT tested with live credentials.
* ``off``: the channel is disabled.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import re
import uuid
from datetime import UTC, datetime, timedelta

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import User, WhatsAppMessage, WhatsAppSession

log = logging.getLogger("bathinda360.whatsapp")

# WhatsApp only lets a business send free-form messages within 24 hours of the person's last message.
SESSION_WINDOW = timedelta(hours=24)


def mode() -> str:
    return get_settings().whatsapp_mode


def status() -> dict:
    s = get_settings()
    configured = bool(s.whatsapp_access_token and s.whatsapp_phone_number_id and s.whatsapp_app_secret)
    return {
        "mode": s.whatsapp_mode,
        "label": {"demo": "Demo: in-app simulator, nothing is sent",
                  "cloud": "WhatsApp Business Cloud API" + ("" if configured else " (credentials missing)"),
                  "off": "Disabled"}[s.whatsapp_mode],
        "credentials_configured": configured,
        "live_tested": False,
    }


def normalize_phone(raw: str | None) -> str | None:
    """Return an Indian mobile number as 91XXXXXXXXXX (WhatsApp's wa_id format), or None."""
    if not raw:
        return None
    digits = re.sub(r"\D", "", raw)
    if len(digits) == 10:
        digits = "91" + digits
    elif len(digits) == 11 and digits.startswith("0"):
        digits = "91" + digits[1:]
    return digits if 11 <= len(digits) <= 15 else None


def local10(phone: str) -> str:
    return phone[-10:]


def find_user(db: Session, phone: str) -> User | None:
    """Match a WhatsApp number to an active account by its last 10 digits."""
    tail = local10(phone)
    for u in db.scalars(select(User).where(User.phone.isnot(None), User.is_active.is_(True))).unique():
        if re.sub(r"\D", "", u.phone or "")[-10:] == tail:
            return u
    return None


def link(path: str) -> str:
    base = get_settings().public_base_url.rstrip("/")
    return f"{base}{path}" if base else path


def _in_window(db: Session, phone: str) -> bool:
    sess = db.scalar(select(WhatsAppSession).where(WhatsAppSession.phone == phone))
    return bool(sess and sess.last_inbound_at and datetime.now(UTC) - sess.last_inbound_at < SESSION_WINDOW)


def send(db: Session, phone: str, text: str, *, buttons: list[tuple[str, str]] | None = None, user: User | None = None,
         complaint_id: uuid.UUID | None = None, kind: str = "TEXT", is_demo: bool = False) -> WhatsAppMessage | None:
    """Send (or, in demo mode, record) one message. ``buttons`` are (id, title) quick replies, at most 3."""
    m = mode()
    if m == "off":
        return None
    buttons = (buttons or [])[:3]
    msg = WhatsAppMessage(phone=phone, user_id=user.id if user else None, direction="OUT", kind=kind, body=text[:4096],
                          payload={"buttons": [{"id": i, "title": t[:20]} for i, t in buttons]} if buttons else {},
                          status="SIMULATED_NOT_SENT", complaint_id=complaint_id, is_demo=is_demo or m == "demo")
    db.add(msg)
    if m == "cloud":
        _cloud_send(db, msg, buttons)
    return msg


def _cloud_send(db: Session, msg: WhatsAppMessage, buttons: list[tuple[str, str]]) -> None:
    s = get_settings()
    if not (s.whatsapp_access_token and s.whatsapp_phone_number_id):
        msg.status, msg.error = "FAILED", "WhatsApp Cloud API credentials are not configured"
        return
    if not _in_window(db, msg.phone):
        if not s.whatsapp_update_template:
            msg.status, msg.error = "FAILED", "Outside the 24-hour window and no approved template is configured"
            return
        body = {"messaging_product": "whatsapp", "to": msg.phone, "type": "template",
                "template": {"name": s.whatsapp_update_template, "language": {"code": s.whatsapp_template_language},
                             "components": [{"type": "body", "parameters": [{"type": "text", "text": msg.body[:1000]}]}]}}
        msg.kind = "TEMPLATE"
    elif buttons:
        body = {"messaging_product": "whatsapp", "to": msg.phone, "type": "interactive",
                "interactive": {"type": "button", "body": {"text": msg.body[:1024]},
                                "action": {"buttons": [{"type": "reply", "reply": {"id": i, "title": t[:20]}} for i, t in buttons]}}}
    else:
        body = {"messaging_product": "whatsapp", "to": msg.phone, "type": "text", "text": {"body": msg.body, "preview_url": True}}
    url = f"https://graph.facebook.com/{s.whatsapp_graph_version}/{s.whatsapp_phone_number_id}/messages"
    try:
        r = httpx.post(url, json=body, headers={"Authorization": f"Bearer {s.whatsapp_access_token}"}, timeout=10)
        if r.status_code >= 400:
            msg.status, msg.error = "FAILED", f"HTTP {r.status_code}: {r.text[:300]}"
        else:
            msg.status = "SENT"
            msg.provider_message_id = ((r.json().get("messages") or [{}])[0]).get("id")
    except httpx.HTTPError as e:  # network problems must not break the business action that triggered the message
        msg.status, msg.error = "FAILED", f"{type(e).__name__}: {e}"[:300]
        log.warning("WhatsApp send failed: %s", e)


def verify_signature(raw_body: bytes, header: str | None) -> bool:
    """Check Meta's X-Hub-Signature-256 header against the app secret."""
    secret = get_settings().whatsapp_app_secret
    if not secret or not header or not header.startswith("sha256="):
        return False
    expected = hmac.new(secret.encode(), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header.removeprefix("sha256="))


def fetch_media(media_id: str) -> bytes | None:
    """Download an image the person sent (cloud mode)."""
    s = get_settings()
    headers = {"Authorization": f"Bearer {s.whatsapp_access_token}"}
    try:
        meta = httpx.get(f"https://graph.facebook.com/{s.whatsapp_graph_version}/{media_id}", headers=headers, timeout=10)
        meta.raise_for_status()
        data = httpx.get(meta.json()["url"], headers=headers, timeout=20)
        data.raise_for_status()
        return data.content
    except (httpx.HTTPError, KeyError, ValueError) as e:
        log.warning("WhatsApp media download failed: %s", e)
        return None


def parse_webhook(payload: dict) -> list[dict]:
    """Turn a Cloud API webhook body into simple inbound messages: {phone, type, text, button_id, lat, lng, media_id}."""
    out = []
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            for m in (change.get("value") or {}).get("messages", []) or []:
                item = {"phone": m.get("from"), "type": m.get("type"), "provider_id": m.get("id")}
                t = m.get("type")
                if t == "text":
                    item["text"] = (m.get("text") or {}).get("body", "")
                elif t == "interactive":
                    reply = (m.get("interactive") or {}).get("button_reply") or (m.get("interactive") or {}).get("list_reply") or {}
                    item.update(type="button", button_id=reply.get("id"), text=reply.get("title", ""))
                elif t == "button":
                    item.update(type="button", button_id=(m.get("button") or {}).get("payload"), text=(m.get("button") or {}).get("text", ""))
                elif t == "location":
                    loc = m.get("location") or {}
                    item.update(lat=loc.get("latitude"), lng=loc.get("longitude"), text=loc.get("address") or loc.get("name") or "")
                elif t == "image":
                    item.update(media_id=(m.get("image") or {}).get("id"), text=(m.get("image") or {}).get("caption", ""))
                if item["phone"]:
                    out.append(item)
    return out

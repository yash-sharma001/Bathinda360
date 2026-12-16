"""WhatsApp channel: registration, reporting, job cards, confirmation, ward reports, webhook security.

Runs in demo mode (the default): every outbound message must be recorded as SIMULATED_NOT_SENT, never SENT.
"""

import hashlib
import hmac
import json

import pytest
from sqlalchemy import select

from app.core.config import get_settings
from app.models import Attachment, Complaint, User, WhatsAppMessage
from app.services import whatsapp_bot
from tests.conftest import jpeg_bytes

API = "/api/v1"
CIT, FO, CNC, NEW = "919811100001", "919811100002", "919811100003", "919811100009"


@pytest.fixture
def wa_users(db, users):
    for key, phone in (("citizen", CIT), ("fo_light", FO), ("councillor6", CNC)):
        u = db.get(User, users[key].id)
        u.phone = phone[-10:]
        u.whatsapp_opt_in = True
    db.get(User, users["citizen2"].id).phone = "9811100099"
    db.commit()
    return users


def say(client, auth, phone, text=None, **extra):
    data = {"phone": phone, **({"text": text} if text is not None else {}), **{k: str(v) for k, v in extra.items() if k != "photo"}}
    files = {"file": ("p.jpg", extra["photo"], "image/jpeg")} if "photo" in extra else None
    r = client.post(f"{API}/whatsapp/simulator/send", headers=auth("commissioner"), data=data, files=files)
    assert r.status_code == 200, r.text
    return r.json()["messages"]


def last_out(msgs):
    return [m for m in msgs if m["direction"] == "OUT"][-1]


def outbox(db, phone):
    db.expire_all()
    return list(db.scalars(select(WhatsAppMessage).where(WhatsAppMessage.phone == phone, WhatsAppMessage.direction == "OUT")
                           .order_by(WhatsAppMessage.created_at)))


def test_new_number_registers_with_consent(client, auth, db, users):
    msgs = say(client, auth, NEW, "hi")
    assert "Do you agree" in last_out(msgs)["body"]
    msgs = say(client, auth, NEW, button_id="yes", button_title="Yes, I agree")
    assert "full name" in last_out(msgs)["body"]
    msgs = say(client, auth, NEW, "Gurpreet Kaur")
    assert any("registered" in m["body"] for m in msgs)
    db.expire_all()
    u = db.scalar(select(User).where(User.phone == NEW[-10:]))
    assert u and u.role.code == "CITIZEN" and u.whatsapp_opt_in and u.full_name == "Gurpreet Kaur"


def test_new_number_declining_saves_nothing(client, auth, db, users):
    say(client, auth, NEW, "hello")
    msgs = say(client, auth, NEW, "no")
    assert "Nothing has been saved" in last_out(msgs)["body"]
    db.expire_all()
    assert db.scalar(select(User).where(User.phone == NEW[-10:])) is None


def _report(client, auth, db, photo=True):
    cats = whatsapp_bot._categories(db)
    n = next(i for i, c in enumerate(cats, 1) if c.code == "STREETLIGHT_FAULT")
    say(client, auth, CIT, "hi")
    say(client, auth, CIT, "1")
    say(client, auth, CIT, str(n))
    say(client, auth, CIT, "Three street lights are not working on our road since Monday.")
    say(client, auth, CIT, "Ward 6")
    say(client, auth, CIT, "Near the park gate")
    msgs = say(client, auth, CIT, photo=jpeg_bytes()) if photo else say(client, auth, CIT, "skip")
    db.expire_all()
    c = db.scalar(select(Complaint).where(Complaint.source == "WHATSAPP").order_by(Complaint.created_at.desc()))
    return c, msgs


def test_citizen_reports_on_whatsapp_and_officer_gets_job_card(client, auth, db, wa_users):
    c, msgs = _report(client, auth, db)
    assert c is not None and c.ward.number == 6 and c.category.code == "STREETLIGHT_FAULT"
    assert c.reference_no in last_out(msgs)["body"]
    assert db.scalar(select(Attachment).where(Attachment.complaint_id == c.id, Attachment.kind == "CITIZEN_EVIDENCE"))
    # Routed and auto-assigned: the officer's WhatsApp job card names the citizen and has a Start button.
    assert c.current_assignee_id == wa_users["fo_light"].id
    card = [m for m in outbox(db, FO) if c.reference_no in m.body][-1]
    assert wa_users["citizen"].full_name in card.body and "Start by" in card.body
    assert any(b["id"] == f"start:{c.id}" for b in card.payload["buttons"])
    # The bot's own confirmation is not duplicated by the generic "assigned" alert.
    assert not any(f"Complaint {c.reference_no} assigned" in m.body for m in outbox(db, CIT))
    # Demo mode: nothing is claimed as sent.
    assert {m.status for m in outbox(db, FO) + outbox(db, CIT)} == {"SIMULATED_NOT_SENT"}


def test_officer_finishes_on_whatsapp_and_citizen_confirms(client, auth, db, wa_users):
    c, _ = _report(client, auth, db, photo=False)
    say(client, auth, FO, button_id=f"start:{c.id}", button_title="Start work")
    say(client, auth, FO, button_id=f"done:{c.id}", button_title="Mark work done")
    msgs = say(client, auth, FO, "finished")  # text instead of a photo is refused
    assert "photo is required" in last_out(msgs)["body"]
    say(client, auth, FO, photo=jpeg_bytes(color=(10, 200, 10)))
    say(client, auth, FO, "Replaced three LED fittings")
    db.expire_all()
    assert db.get(Complaint, c.id).status == "PENDING_APPROVAL"
    prompt = [m for m in outbox(db, CIT) if "Is it fixed?" in m.body][-1]
    assert any(b["id"] == f"cf_yes:{c.id}" for b in prompt.payload["buttons"])
    say(client, auth, CIT, button_id=f"cf_yes:{c.id}", button_title="Yes, it's fixed")
    msgs = say(client, auth, CIT, "5")
    assert "closed" in last_out(msgs)["body"]
    db.expire_all()
    done = db.get(Complaint, c.id)
    assert done.status == "CLOSED" and done.confirmation_method == "CITIZEN"


def test_citizen_says_not_fixed_on_whatsapp(client, auth, db, wa_users):
    c, _ = _report(client, auth, db, photo=False)
    say(client, auth, FO, f"START {c.reference_no}")
    say(client, auth, FO, f"DONE {c.reference_no}")
    say(client, auth, FO, photo=jpeg_bytes())
    say(client, auth, FO, "Fixed the wiring")
    say(client, auth, CIT, button_id=f"cf_no:{c.id}", button_title="No, not fixed")
    say(client, auth, CIT, "Two lights are still off")
    db.expire_all()
    assert db.get(Complaint, c.id).status == "IN_PROGRESS"


def test_councillor_confirms_on_whatsapp_and_others_cannot(client, auth, db, wa_users):
    c, _ = _report(client, auth, db, photo=False)
    say(client, auth, FO, button_id=f"start:{c.id}")
    say(client, auth, FO, button_id=f"done:{c.id}")
    say(client, auth, FO, photo=jpeg_bytes())
    say(client, auth, FO, "Replaced fittings")
    # The officer cannot confirm their own work.
    msgs = say(client, auth, FO, button_id=f"cf_yes:{c.id}")
    assert "Only the person who reported it" in last_out(msgs)["body"]
    say(client, auth, CNC, "1")
    say(client, auth, CNC, button_id=f"cf_yes:{c.id}")
    db.expire_all()
    done = db.get(Complaint, c.id)
    assert done.status == "RESOLVED" and done.confirmation_method == "COUNCILLOR"


def test_ward_reports(client, auth, db, wa_users):
    r = client.post(f"{API}/whatsapp/ward-reports/send", headers=auth("councillor6"), json={})
    assert r.status_code == 200 and r.json()["sent"] == 1
    assert "report for" in outbox(db, CNC)[-1].body
    assert client.post(f"{API}/whatsapp/ward-reports/send", headers=auth("councillor6"), json={"all_wards": True}).status_code == 403
    r = client.post(f"{API}/whatsapp/ward-reports/send", headers=auth("commissioner"), json={"all_wards": True})
    assert r.status_code == 200 and r.json()["sent"] >= 1


def test_stop_turns_off_whatsapp(client, auth, db, wa_users):
    say(client, auth, CIT, "STOP")
    db.expire_all()
    assert db.get(User, wa_users["citizen"].id).whatsapp_opt_in is False
    assert client.get(f"{API}/me/whatsapp", headers=auth("citizen")).json()["opt_in"] is False


def test_simulator_permissions(client, auth, users):
    assert client.get(f"{API}/whatsapp/simulator/contacts", headers=auth("citizen")).status_code == 403
    assert client.get(f"{API}/whatsapp/simulator/contacts", headers=auth("mayor")).status_code == 403
    assert client.get(f"{API}/whatsapp/simulator/contacts", headers=auth("commissioner")).status_code == 200


@pytest.fixture
def cloud_mode():
    s = get_settings()
    old = (s.whatsapp_mode, s.whatsapp_app_secret, s.whatsapp_verify_token)
    s.whatsapp_mode, s.whatsapp_app_secret, s.whatsapp_verify_token = "cloud", "test-secret", "verify-me"
    yield s
    s.whatsapp_mode, s.whatsapp_app_secret, s.whatsapp_verify_token = old


def test_webhook_closed_in_demo_mode(client):
    assert client.post(f"{API}/whatsapp/webhook", content=b"{}").status_code == 404


def test_webhook_signature_and_verification(client, db, wa_users, cloud_mode):
    assert client.get(f"{API}/whatsapp/webhook", params={"hub.mode": "subscribe", "hub.verify_token": "wrong", "hub.challenge": "x"}).status_code == 403
    r = client.get(f"{API}/whatsapp/webhook", params={"hub.mode": "subscribe", "hub.verify_token": "verify-me", "hub.challenge": "abc"})
    assert r.status_code == 200 and r.text == "abc"
    body = json.dumps({"entry": [{"changes": [{"value": {"messages": [
        {"from": CIT, "id": "wamid.TEST1", "type": "text", "text": {"body": "hi"}}]}}]}]}).encode()
    assert client.post(f"{API}/whatsapp/webhook", content=body, headers={"X-Hub-Signature-256": "sha256=bad"}).status_code == 403
    sig = "sha256=" + hmac.new(b"test-secret", body, hashlib.sha256).hexdigest()
    assert client.post(f"{API}/whatsapp/webhook", content=body, headers={"X-Hub-Signature-256": sig}).status_code == 200
    # A retried delivery of the same message is processed once.
    assert client.post(f"{API}/whatsapp/webhook", content=body, headers={"X-Hub-Signature-256": sig}).status_code == 200
    db.expire_all()
    inbound = db.scalars(select(WhatsAppMessage).where(WhatsAppMessage.provider_message_id == "wamid.TEST1")).all()
    assert len(inbound) == 1
    # (cloud mode has no credentials here, so replies are recorded as FAILED, never as SENT)
    assert all(m.status == "FAILED" for m in outbox(db, CIT))

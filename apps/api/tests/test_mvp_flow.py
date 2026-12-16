"""End-to-end MVP: citizen files → AI suggests → head confirms category → officer assigned automatically →
field officer works and uploads proof → citizen confirms it is fixed → Mayor dashboard reflects it."""

from sqlalchemy import select

from app.models import Ward
from tests.conftest import jpeg_bytes

API = "/api/v1"


def _photo(client, auth, cid, who="fo_light"):
    r = client.post(f"{API}/complaints/{cid}/attachments", headers=auth(who),
                    files={"file": ("after.jpg", jpeg_bytes(), "image/jpeg")}, data={"kind": "RESOLUTION_EVIDENCE"})
    assert r.status_code == 201, r.text
    return r


def test_full_complaint_lifecycle(client, auth, users, streetlight_complaint):
    c = streetlight_complaint
    cid = c["id"]
    assert c["status"] == "SUBMITTED"
    assert c["reference_no"].startswith("B360-")
    assert c["ward"]["number"] == 6, "ward detected from point-in-polygon"
    assert c["department"]["code"] == "STREETLIGHT", "routed to suggested department queue"
    assert c["ai_suggestion"] is None, "citizens do not see internal AI triage data"
    assert c["triaged"] is False, "no category chosen by the citizen: an officer reviews the AI suggestion first"
    assert c["current_assignee"] is None

    # Department head sees it in the untriaged queue with the AI suggestion.
    r = client.get(f"{API}/complaints", params={"untriaged": True}, headers=auth("head_light"))
    assert r.status_code == 200
    assert cid in [i["id"] for i in r.json()["items"]]
    detail = client.get(f"{API}/complaints/{cid}", headers=auth("head_light")).json()
    sug = detail["ai_suggestion"]
    assert sug["category_code"] == "STREETLIGHT_FAULT"
    assert sug["provider"] == "rules" and sug["advisory"] is True
    assert sug["fallback_reason"] == "LLM provider not configured"
    assert "triage" in detail["allowed_actions"]
    assert "assign" not in detail["allowed_actions"], "must review AI suggestion before assignment"
    assert detail["citizen"]["phone"] == "9876543210", "dept head may see contact details"

    # Assigning before triage is refused server-side.
    r = client.post(f"{API}/complaints/{cid}/assign", headers=auth("head_light"), json={"assignee_id": str(users["fo_light"].id)})
    assert r.status_code == 409

    # Confirming the classification assigns an available officer automatically, with deadlines.
    cats = {x["code"]: x for x in client.get(f"{API}/complaint-categories", headers=auth("head_light")).json()}
    r = client.post(f"{API}/complaints/{cid}/triage", headers=auth("head_light"),
                    json={"category_id": cats["STREETLIGHT_FAULT"]["id"], "priority": "HIGH", "note": "Near school"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["triaged"] is True and body["priority"] == "HIGH"
    assert body["status"] == "ASSIGNED"
    assert body["current_assignee"]["id"] == str(users["fo_light"].id)
    assert body["workflow"]["assigned_automatically"] is True
    assert body["start_due_at"] and body["workflow"]["resolve_due_at"]
    assert body["assignments"][0]["method"] == "AUTO" and body["assignments"][0]["assigned_by"] is None
    assert "on duty" in body["assignments"][0]["reason"]

    # Field officer queue
    r = client.get(f"{API}/complaints", headers=auth("fo_light"))
    assert [i["id"] for i in r.json()["items"]] == [cid]
    assert client.get(f"{API}/complaints", headers=auth("fo_light2")).json()["total"] == 0

    r = client.post(f"{API}/complaints/{cid}/start", headers=auth("fo_light"), json={"note": "On site"})
    assert r.status_code == 200 and r.json()["status"] == "IN_PROGRESS"
    assert r.json()["workflow"]["work_started_at"]
    r = client.post(f"{API}/complaints/{cid}/progress", headers=auth("fo_light"), json={"note": "Ordered new LED fittings"})
    assert r.status_code == 200

    # Proof is mandatory
    r = client.post(f"{API}/complaints/{cid}/submit-resolution", headers=auth("fo_light"), json={"note": "Replaced 3 fittings"})
    assert r.status_code == 409 and "photo" in r.json()["error"]["message"].lower()
    r = _photo(client, auth, cid)
    att = r.json()["attachments"][0]
    assert att["kind"] == "RESOLUTION_EVIDENCE" and att["mime_type"] == "image/jpeg"
    assert att["ai_analysis"]["quality"]["width"] == 640
    r = client.post(f"{API}/complaints/{cid}/submit-resolution", headers=auth("fo_light"), json={"note": "Replaced 3 fittings"})
    assert r.status_code == 200 and r.json()["status"] == "PENDING_APPROVAL"
    assert "request_confirmation" in r.json()["allowed_actions"]

    # Nobody but the citizen or the ward's councillor can mark it done.
    head_view = client.get(f"{API}/complaints/{cid}", headers=auth("head_light")).json()
    assert "send_back" in head_view["allowed_actions"] and "confirm_completion" not in head_view["allowed_actions"]
    r = client.post(f"{API}/complaints/{cid}/review", headers=auth("head_light"), json={"approve": True})
    assert r.status_code == 409
    for who in ("fo_light", "head_light", "commissioner", "councillor7", "citizen2"):
        r = client.post(f"{API}/complaints/{cid}/confirm", headers=auth(who), json={"done": True})
        assert r.status_code in (403, 404), (who, r.status_code)
    assert "confirm_completion" in client.get(f"{API}/complaints/{cid}", headers=auth("councillor6")).json()["allowed_actions"]

    # Department head checks the proof and sends it back; a fresh photo is then required.
    r = client.post(f"{API}/complaints/{cid}/review", headers=auth("head_light"), json={"approve": False})
    assert r.status_code == 422, "send-back requires a reason"
    r = client.post(f"{API}/complaints/{cid}/review", headers=auth("head_light"), json={"approve": False, "note": "Photo unclear"})
    assert r.json()["status"] == "IN_PROGRESS"
    r = client.post(f"{API}/complaints/{cid}/submit-resolution", headers=auth("fo_light"), json={"note": "Same photo"})
    assert r.status_code == 409 and "new photo" in r.json()["error"]["message"]
    _photo(client, auth, cid)
    r = client.post(f"{API}/complaints/{cid}/submit-resolution", headers=auth("fo_light"), json={"note": "Clear photo attached"})
    assert r.json()["status"] == "PENDING_APPROVAL"

    # The officer can chase the confirmation, but not repeatedly.
    assert client.post(f"{API}/complaints/{cid}/request-confirmation", headers=auth("fo_light")).status_code == 200
    r = client.post(f"{API}/complaints/{cid}/request-confirmation", headers=auth("fo_light"))
    assert r.status_code == 429

    # Citizen sees status, public timeline only (internal send-back is hidden), and confirms with a rating.
    body = client.get(f"{API}/complaints/{cid}", headers=auth("citizen")).json()
    assert body["status"] == "PENDING_APPROVAL"
    assert "confirm_completion" in body["allowed_actions"]
    notes = " ".join(h["note"] or "" for h in body["history"])
    assert "Photo unclear" not in notes
    assert body["assignments"] == []
    assert body["workflow"]["confirmers"]["citizen"] is True and body["workflow"]["confirmers"]["councillors"]
    r = client.post(f"{API}/complaints/{cid}/confirm", headers=auth("citizen"), json={"done": True, "rating": 5, "note": "Lights are on"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "CLOSED"
    assert body["workflow"]["confirmation_method"] == "CITIZEN" and body["workflow"]["confirmed_at"]
    assert body["feedback"]["rating"] == 5 and body["feedback"]["satisfied"] is True

    # Citizen notifications include in-app + honest external status
    n = client.get(f"{API}/notifications", headers=auth("citizen")).json()
    assert any("Is it fixed?" in x["title"] for x in n["items"])
    sms = [x for x in n["items"] if x["channel"] == "SMS"]
    assert sms and all(x["status"] == "NOT_SENT_ADAPTER_DISABLED" for x in sms)

    # Mayor dashboard reflects the resolution
    r = client.get(f"{API}/analytics/overview", params={"period": "7d"}, headers=auth("mayor"))
    assert r.status_code == 200
    data = r.json()
    assert data["kpis"]["received"] == 1
    assert data["kpis"]["resolved"] == 1
    assert data["kpis"]["avg_rating"] == 5.0
    assert data["kpis"]["sla_compliance_pct"] == 100.0
    assert data["provenance"]["includes_demo_data"] is True
    assert data["provenance"]["latest_record_at"] is not None
    ward6 = [w for w in data["by_ward"] if w["ward_number"] == 6][0]
    assert ward6["received"] == 1 and ward6["resolved"] == 1

    # Audit trail captured every step
    r = client.get(f"{API}/audit-logs", params={"entity_id": cid}, headers=auth("auditor"))
    actions = {a["action"] for a in r.json()["items"]}
    assert {"complaint.create", "complaint.triage", "complaint.auto_assign", "complaint.start", "complaint.submit_resolution",
            "complaint.send_back", "complaint.request_confirmation", "complaint.confirm", "attachment.upload"} <= actions


def test_citizen_reopens_after_councillor_confirms(client, auth, users, streetlight_complaint):
    cid = streetlight_complaint["id"]
    cats = {x["code"]: x for x in client.get(f"{API}/complaint-categories", headers=auth("head_light")).json()}
    r = client.post(f"{API}/complaints/{cid}/triage", headers=auth("head_light"),
                    json={"category_id": cats["STREETLIGHT_FAULT"]["id"], "priority": "MEDIUM"})
    officer = r.json()["current_assignee"]["id"]
    who = "fo_light" if officer == str(users["fo_light"].id) else "fo_light2"
    client.post(f"{API}/complaints/{cid}/start", headers=auth(who), json={})
    _photo(client, auth, cid, who)
    client.post(f"{API}/complaints/{cid}/submit-resolution", headers=auth(who), json={"note": "Done"})
    # Ward councillor confirms on the citizen's behalf → RESOLVED (citizen may still reopen).
    r = client.post(f"{API}/complaints/{cid}/confirm", headers=auth("councillor6"), json={"done": True, "note": "Checked on my round"})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "RESOLVED" and r.json()["workflow"]["confirmation_method"] == "COUNCILLOR"
    r = client.post(f"{API}/complaints/{cid}/feedback", headers=auth("citizen"), json={"rating": 1, "satisfied": False, "comment": "Still dark"})
    body = r.json()
    assert body["status"] == "ASSIGNED", "reopened complaints are assigned again automatically"
    assert body["current_assignee"] is not None
    assert body["workflow"]["confirmed_at"] is None


def test_not_fixed_sends_work_back_to_officer(client, auth, users, streetlight_complaint):
    cid = streetlight_complaint["id"]
    cats = {x["code"]: x for x in client.get(f"{API}/complaint-categories", headers=auth("head_light")).json()}
    client.post(f"{API}/complaints/{cid}/triage", headers=auth("head_light"), json={"category_id": cats["STREETLIGHT_FAULT"]["id"], "priority": "MEDIUM"})
    client.post(f"{API}/complaints/{cid}/start", headers=auth("fo_light"), json={})
    _photo(client, auth, cid)
    client.post(f"{API}/complaints/{cid}/submit-resolution", headers=auth("fo_light"), json={"note": "Done"})
    r = client.post(f"{API}/complaints/{cid}/confirm", headers=auth("citizen"), json={"done": False})
    assert r.status_code == 422, "a reason is required"
    r = client.post(f"{API}/complaints/{cid}/confirm", headers=auth("citizen"), json={"done": False, "note": "Only one light works"})
    body = r.json()
    assert body["status"] == "IN_PROGRESS"
    assert body["current_assignee"]["id"] == str(users["fo_light"].id), "stays with the same officer for rework"
    assert body["workflow"]["rework_count"] == 1
    titles = [n["title"] for n in client.get(f"{API}/notifications", headers=auth("fo_light")).json()["items"]]
    assert any("Not fixed" in t for t in titles)


def test_bda_area_issue_cannot_be_assigned(client, auth, users, db):
    ward = db.scalar(select(Ward).where(Ward.number == 6))
    r = client.post(f"{API}/complaints", headers=auth("citizen"), json={
        "ward_id": str(ward.id),
        "title": "Streetlight issue in BDA colony urban estate",
        "description": "Lights are off in the BDA developed urban estate colony near the park.",
    })
    cid = r.json()["id"]
    cats = {x["code"]: x for x in client.get(f"{API}/complaint-categories", headers=auth("commissioner")).json()}
    r = client.post(f"{API}/complaints/{cid}/triage", headers=auth("commissioner"),
                    json={"category_id": cats["BDA_AREA_ISSUE"]["id"], "priority": "LOW"})
    assert r.json()["authority"] == "BDA"
    assert "assign" not in r.json()["allowed_actions"]
    r = client.post(f"{API}/complaints/{cid}/reject", headers=auth("commissioner"),
                    json={"reason": "BDA area: please use BDA e-Services grievance portal"})
    assert r.json()["status"] == "REJECTED"


def test_duplicate_detection_flags_nearby_similar(client, auth, streetlight_complaint):
    lat, lng = 30.1781, 74.9551  # ~15m away
    r = client.post(f"{API}/complaints/suggest", headers=auth("citizen2"), json={
        "title": "Street lights not working near park", "description": "Lights near the park road are off", "latitude": lat, "longitude": lng})
    dups = r.json()["possible_duplicates"]
    assert dups and dups[0]["reference_no"] == streetlight_complaint["reference_no"]
    assert dups[0]["distance_m"] < 50


def test_location_outside_bathinda_rejected(client, auth):
    r = client.post(f"{API}/complaints", headers=auth("citizen"), json={
        "title": "Pothole on road", "description": "Big pothole on the main road here", "latitude": 28.61, "longitude": 77.20})
    assert r.status_code == 422 and r.json()["error"]["code"] == "location_out_of_area"

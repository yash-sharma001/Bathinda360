"""Workflow automation: routing, availability-based auto-assignment, duty status, deadlines,
confirmation by citizen or ward councillor, scheduled reminders/reassignment, and admin-managed departments."""

from datetime import timedelta

from sqlalchemy import select

from app.models import Complaint, ComplaintCategory, Department, Ward
from app.services import workflow
from tests.conftest import jpeg_bytes

API = "/api/v1"


def _cat(db, code):
    return db.scalar(select(ComplaintCategory).where(ComplaintCategory.code == code))


def _file(client, auth, *, category_code=None, ward_no=6, who="citizen", db=None, title="Streetlight not working",
          description="The street light outside my house has been off for three nights."):
    ward = db.scalar(select(Ward).where(Ward.number == ward_no))
    body = {"title": title, "description": description, "ward_id": str(ward.id)}
    if category_code:
        body["category_id"] = str(_cat(db, category_code).id)
    r = client.post(f"{API}/complaints", headers=auth(who), json=body)
    assert r.status_code == 201, r.text
    return r.json()


def _staff(client, auth, cid, who="head_light"):
    return client.get(f"{API}/complaints/{cid}", headers=auth(who)).json()


def _complete(client, auth, cid, who):
    assert client.post(f"{API}/complaints/{cid}/start", headers=auth(who), json={}).status_code == 200
    client.post(f"{API}/complaints/{cid}/attachments", headers=auth(who),
                files={"file": ("after.jpg", jpeg_bytes(), "image/jpeg")}, data={"kind": "RESOLUTION_EVIDENCE"})
    r = client.post(f"{API}/complaints/{cid}/submit-resolution", headers=auth(who), json={"note": "Fixed"})
    assert r.status_code == 200, r.text


# ------------------------------------------------------------------ routing & auto-assignment


def test_citizen_chosen_category_is_routed_and_assigned_immediately(client, auth, users, db):
    c = _file(client, auth, category_code="STREETLIGHT_FAULT", db=db)
    assert c["triaged"] is True and c["status"] == "ASSIGNED"
    assert c["workflow"]["routed_automatically"] is True and c["workflow"]["assigned_automatically"] is True
    assert c["start_due_at"] is not None and c["workflow"]["resolve_due_at"] is not None
    notes = " ".join(h["note"] or "" for h in c["history"])
    assert "category chosen by the citizen" in notes and "Assigned automatically" in notes


def test_officer_covering_the_ward_is_preferred_then_lowest_workload(client, auth, users, db):
    fo2 = users["fo_light2"]
    fo2.ward_id = db.scalar(select(Ward.id).where(Ward.number == 6))
    db.commit()
    first = _file(client, auth, category_code="STREETLIGHT_FAULT", db=db)
    assert first["current_assignee"]["id"] == str(fo2.id), "fo_light2 covers ward 6"
    # In ward 7 nobody covers the ward, so the officer with fewer open jobs (fo_light, 0 vs 1) gets it.
    second = _file(client, auth, category_code="STREETLIGHT_FAULT", ward_no=7, db=db)
    assert second["current_assignee"]["id"] == str(users["fo_light"].id)


def test_capacity_limit_and_no_officer_available(client, auth, users, db):
    dept = db.scalar(select(Department).where(Department.code == "STREETLIGHT"))
    dept.max_open_per_officer = 1
    db.commit()
    a = _file(client, auth, category_code="STREETLIGHT_FAULT", db=db)
    b = _file(client, auth, category_code="STREETLIGHT_FAULT", db=db)
    assert {a["current_assignee"]["id"], b["current_assignee"]["id"]} == {str(users["fo_light"].id), str(users["fo_light2"].id)}
    c = _file(client, auth, category_code="STREETLIGHT_FAULT", db=db)
    assert c["status"] == "SUBMITTED" and c["current_assignee"] is None, "both officers are at capacity"
    staff = _staff(client, auth, c["id"])
    assert "already has 1 or more open jobs" in staff["workflow"]["waiting_for_officer"]
    assert "auto_assign" in staff["allowed_actions"]
    titles = [n["title"] for n in client.get(f"{API}/notifications", headers=auth("head_light")).json()["items"]]
    assert any("No officer available" in t for t in titles)
    # Head can still try now, and gets a clear reason.
    r = client.post(f"{API}/complaints/{c['id']}/auto-assign", headers=auth("head_light"))
    assert r.status_code == 422 and r.json()["error"]["code"] == "no_officer_available"


def test_duty_status_drives_assignment_and_requeues_unstarted_work(client, auth, users, db):
    fo1, fo2 = users["fo_light"], users["fo_light2"]
    # Both officers off duty → complaint waits.
    for who in ("fo_light", "fo_light2"):
        r = client.put(f"{API}/users/{users[who].id}/duty", headers=auth(who), json={"duty_status": "OFF_DUTY"})
        assert r.status_code == 200, r.text
    c = _file(client, auth, category_code="STREETLIGHT_FAULT", db=db)
    assert c["current_assignee"] is None
    assert "no field officer of the department is on duty" in _staff(client, auth, c["id"])["workflow"]["waiting_for_officer"]
    # fo_light comes on duty → the waiting complaint is assigned straight away.
    client.put(f"{API}/users/{fo1.id}/duty", headers=auth("fo_light"), json={"duty_status": "ON_DUTY"})
    assert _staff(client, auth, c["id"])["current_assignee"]["id"] == str(fo1.id)
    # fo_light2 back on duty; fo_light goes off duty before starting → job moves to fo_light2.
    client.put(f"{API}/users/{fo2.id}/duty", headers=auth("fo_light2"), json={"duty_status": "ON_DUTY"})
    client.put(f"{API}/users/{fo1.id}/duty", headers=auth("fo_light"), json={"duty_status": "OFF_DUTY"})
    d = _staff(client, auth, c["id"])
    assert d["current_assignee"]["id"] == str(fo2.id) and d["status"] == "ASSIGNED"
    # Jobs already started stay with the officer.
    client.post(f"{API}/complaints/{c['id']}/start", headers=auth("fo_light2"), json={})
    client.put(f"{API}/users/{fo1.id}/duty", headers=auth("fo_light"), json={"duty_status": "ON_DUTY"})
    r = client.put(f"{API}/users/{fo2.id}/duty", headers=auth("head_light"), json={"duty_status": "ON_LEAVE"})
    assert r.status_code == 200
    assert _staff(client, auth, c["id"])["current_assignee"]["id"] == str(fo2.id)


def test_duty_status_permissions(client, auth, users):
    fo = users["fo_light"]
    assert client.put(f"{API}/users/{fo.id}/duty", headers=auth("fo_light"), json={"duty_status": "ON_LEAVE"}).status_code == 403
    assert client.put(f"{API}/users/{fo.id}/duty", headers=auth("fo_light2"), json={"duty_status": "OFF_DUTY"}).status_code == 403
    assert client.put(f"{API}/users/{fo.id}/duty", headers=auth("head_roads"), json={"duty_status": "OFF_DUTY"}).status_code == 403
    assert client.put(f"{API}/users/{fo.id}/duty", headers=auth("mayor"), json={"duty_status": "OFF_DUTY"}).status_code == 403
    assert client.put(f"{API}/users/{fo.id}/duty", headers=auth("head_light"), json={"duty_status": "ON_LEAVE"}).status_code == 200
    me = client.get(f"{API}/auth/me", headers=auth("fo_light")).json()
    assert me["duty_status"] == "ON_LEAVE"
    board = client.get(f"{API}/departments/{fo.department_id}/officers", headers=auth("head_light")).json()
    row = next(o for o in board if o["id"] == str(fo.id))
    assert row["duty_status"] == "ON_LEAVE" and row["available"] is False
    assert client.get(f"{API}/departments/{fo.department_id}/officers", headers=auth("head_roads")).status_code == 403


def test_auto_assign_can_be_switched_off_per_department(client, auth, users, db):
    dept = db.scalar(select(Department).where(Department.code == "STREETLIGHT"))
    dept.auto_assign = False
    db.commit()
    c = _file(client, auth, category_code="STREETLIGHT_FAULT", db=db)
    assert c["triaged"] is True and c["current_assignee"] is None
    r = client.post(f"{API}/complaints/{c['id']}/auto-assign", headers=auth("head_light"))
    assert r.status_code == 200 and r.json()["current_assignee"] is not None, "head can still ask for the best officer"


# ------------------------------------------------------------------ confirmation


def test_commissioner_confirms_only_where_ward_has_no_councillor(client, auth, users, db):
    c = _file(client, auth, category_code="STREETLIGHT_FAULT", ward_no=8, db=db)  # no councillor for ward 8 in tests
    who = "fo_light" if c["current_assignee"]["id"] == str(users["fo_light"].id) else "fo_light2"
    _complete(client, auth, c["id"], who)
    assert "confirm_completion" in _staff(client, auth, c["id"], "commissioner")["allowed_actions"]
    c6 = _file(client, auth, category_code="STREETLIGHT_FAULT", ward_no=6, db=db)
    who6 = "fo_light" if c6["current_assignee"]["id"] == str(users["fo_light"].id) else "fo_light2"
    _complete(client, auth, c6["id"], who6)
    assert "confirm_completion" not in _staff(client, auth, c6["id"], "commissioner")["allowed_actions"]
    r = client.post(f"{API}/complaints/{c['id']}/confirm", headers=auth("commissioner"), json={"done": True, "note": "Inspected"})
    assert r.status_code == 200 and r.json()["status"] == "RESOLVED"


def test_scheduled_run_reminds_but_never_closes_unconfirmed_work(client, auth, users, db):
    c = _file(client, auth, category_code="STREETLIGHT_FAULT", db=db)
    who = "fo_light" if c["current_assignee"]["id"] == str(users["fo_light"].id) else "fo_light2"
    _complete(client, auth, c["id"], who)
    row = db.get(Complaint, c["id"])
    base = row.confirm_requested_at
    for day in range(1, 7):
        db.expire_all()
        workflow.run_workflow(db, at=base + timedelta(hours=24 * day + 1))
        db.commit()
    db.expire_all()
    row = db.get(Complaint, c["id"])
    assert row.status == "PENDING_APPROVAL", "never marked done without confirmation"
    assert row.workflow_flags["confirm_reminders"] == 3
    assert row.workflow_flags.get("confirm_escalated_at")
    titles = [n["title"] for n in client.get(f"{API}/notifications", headers=auth("commissioner")).json()["items"]]
    assert any("No confirmation" in t for t in titles)


def test_scheduled_run_reminds_then_reassigns_unstarted_job(client, auth, users, db):
    c = _file(client, auth, category_code="STREETLIGHT_FAULT", db=db)
    first = c["current_assignee"]["id"]
    row = db.get(Complaint, c["id"])
    due = row.start_due_at
    window = timedelta(hours=workflow.start_window_hours(row))
    workflow.run_workflow(db, at=due + timedelta(minutes=5))
    db.commit()
    db.expire_all()
    row = db.get(Complaint, c["id"])
    assert row.workflow_flags.get("start_reminded_at") and str(row.current_assignee_id) == first
    workflow.run_workflow(db, at=due + window + timedelta(minutes=5))
    db.commit()
    db.expire_all()
    row = db.get(Complaint, c["id"])
    assert str(row.current_assignee_id) != first, "handed to the other available officer"
    assert row.workflow_flags.get("auto_reassigned") is True
    # Only once: a later run does not bounce it again.
    second = row.current_assignee_id
    workflow.run_workflow(db, at=row.start_due_at + window * 3)
    db.commit()
    db.expire_all()
    assert db.get(Complaint, c["id"]).current_assignee_id == second


# ------------------------------------------------------------------ admin: departments & categories


def test_admin_creates_department_and_category_that_work_end_to_end(client, auth, users, db):
    r = client.post(f"{API}/admin/departments", headers=auth("commissioner"), json={
        "name": "Fire Safety Cell", "name_pa": "ਅੱਗ ਸੁਰੱਖਿਆ ਸੈੱਲ", "name_hi": "अग्नि सुरक्षा प्रकोष्ठ", "max_open_per_officer": 5})
    assert r.status_code == 201, r.text
    dept = r.json()
    assert dept["code"] == "FIRE_SAFETY_CELL" and dept["auto_assign"] is True and dept["officers"] == 0
    assert client.post(f"{API}/admin/departments", headers=auth("commissioner"), json={"name": "fire safety cell"}).status_code == 409
    r = client.post(f"{API}/admin/complaint-categories", headers=auth("commissioner"), json={
        "name": "Blocked fire exit", "department_id": dept["id"], "default_priority": "HIGH", "sla_hours": 12,
        "keywords": "fire exit, emergency exit, Fire Exit"})
    assert r.status_code == 201, r.text
    cat = r.json()
    assert cat["keywords"] == ["fire exit", "emergency exit"], "keywords cleaned and de-duplicated"

    # The classifier and routing use the new data immediately.
    r = client.post(f"{API}/complaints/suggest", headers=auth("citizen"),
                    json={"title": "Fire exit locked at the market complex", "description": "The fire exit is chained shut."})
    assert r.json()["category_code"] == cat["code"]
    ward = db.scalar(select(Ward).where(Ward.number == 6))
    r = client.post(f"{API}/complaints", headers=auth("citizen"), json={
        "title": "Fire exit locked at the market", "description": "The emergency exit at the market is chained shut.",
        "ward_id": str(ward.id), "category_id": cat["id"]})
    c = r.json()
    assert c["department"]["name"] == "Fire Safety Cell" and c["status"] == "SUBMITTED"
    assert "no active field officers" in _staff(client, auth, c["id"], "commissioner")["workflow"]["waiting_for_officer"]

    # Deactivating a department that still has active categories is refused.
    r = client.patch(f"{API}/admin/departments/{dept['id']}", headers=auth("commissioner"), json={"is_active": False})
    assert r.status_code == 422 and r.json()["error"]["code"] == "department_in_use"
    client.patch(f"{API}/complaint-categories/{cat['id']}", headers=auth("commissioner"), json={"is_active": False})
    r = client.patch(f"{API}/admin/departments/{dept['id']}", headers=auth("commissioner"), json={"is_active": False})
    assert r.status_code == 200 and r.json()["is_active"] is False
    actions = {a["action"] for a in client.get(f"{API}/audit-logs", headers=auth("auditor")).json()["items"]}
    assert {"department.create", "category.create", "department.update"} <= actions


def test_department_management_permissions(client, auth, users, db):
    for who in ("head_light", "fo_light", "mayor", "councillor6", "citizen", "auditor"):
        r = client.post(f"{API}/admin/departments", headers=auth(who), json={"name": "Should Not Exist"})
        assert r.status_code == 403, who
    cat = _cat(db, "STREETLIGHT_FAULT")
    # SLA managers who lack department management may change deadlines only.
    r = client.patch(f"{API}/complaint-categories/{cat.id}", headers=auth("admin"), json={"sla_hours": 36})
    assert r.status_code == 200 and r.json()["sla_hours"] == 36
    r = client.patch(f"{API}/complaint-categories/{cat.id}", headers=auth("head_light"), json={"sla_hours": 30})
    assert r.status_code == 403
    r = client.patch(f"{API}/complaint-categories/{_cat(db, 'OTHER').id}", headers=auth("admin"), json={"is_active": False})
    assert r.status_code == 422

"""Department heads add and manage field officers in their own department only."""

from sqlalchemy import select

from app.models import Department, Ward
from tests.conftest import PASSWORD

API = "/api/v1"


def _dept(db, code):
    return db.scalar(select(Department).where(Department.code == code))


def test_head_adds_officer_who_can_sign_in_and_gets_jobs(client, auth, db):
    light = _dept(db, "STREETLIGHT")
    ward = db.scalar(select(Ward).where(Ward.number == 6))
    r = client.post(f"{API}/departments/{light.id}/officers", headers=auth("head_light"),
                    json={"full_name": "New Lineman", "email": "new.lineman@test.example", "ward_id": str(ward.id)})
    assert r.status_code == 201, r.text
    body = r.json()
    temp = body["temporary_password"]
    assert len(temp) >= 12
    # The officer can sign in at once with the temporary password.
    login = client.post(f"{API}/auth/login", json={"email": "new.lineman@test.example", "password": temp})
    assert login.status_code == 200
    board = client.get(f"{API}/departments/{light.id}/officers", headers=auth("head_light")).json()
    row = next(o for o in board if o["full_name"] == "New Lineman")
    assert row["ward"]["number"] == 6 and row["duty_status"] == "ON_DUTY" and row["email"] == "new.lineman@test.example"
    # Duplicate email refused.
    assert client.post(f"{API}/departments/{light.id}/officers", headers=auth("head_light"),
                       json={"full_name": "Again", "email": "new.lineman@test.example"}).status_code == 409


def test_head_deactivates_and_reactivates_officer(client, auth, db, users):
    light = _dept(db, "STREETLIGHT")
    oid = str(users["fo_light2"].id)
    r = client.patch(f"{API}/departments/{light.id}/officers/{oid}", headers=auth("head_light"), json={"is_active": False})
    assert r.status_code == 200 and r.json()["is_active"] is False
    assert client.post(f"{API}/auth/login", json={"email": "fo_light2@test.example", "password": PASSWORD}).status_code in (401, 403)
    board = client.get(f"{API}/departments/{light.id}/officers", headers=auth("head_light"), params={"include_inactive": True}).json()
    assert any(o["id"] == oid and o["is_active"] is False for o in board)
    assert all(o["id"] != oid for o in client.get(f"{API}/departments/{light.id}/officers", headers=auth("head_light")).json())
    r = client.patch(f"{API}/departments/{light.id}/officers/{oid}", headers=auth("head_light"), json={"is_active": True, "designation": "Senior Lineman"})
    assert r.status_code == 200 and r.json()["is_active"] is True


def test_staff_management_is_department_scoped(client, auth, db, users):
    light, roads = _dept(db, "STREETLIGHT"), _dept(db, "ROADS")
    body = {"full_name": "Someone Else", "email": "someone.else@test.example"}
    # Another department's head, a field officer, a councillor, the Mayor and the auditor cannot add staff here.
    for who in ("head_roads", "fo_light", "councillor6", "mayor", "auditor"):
        assert client.post(f"{API}/departments/{light.id}/officers", headers=auth(who), json=body).status_code == 403
    assert client.patch(f"{API}/departments/{roads.id}/officers/{users['fo_light'].id}", headers=auth("head_roads"),
                        json={"is_active": False}).status_code == 404
    # Commissioner and admin can.
    assert client.post(f"{API}/departments/{light.id}/officers", headers=auth("commissioner"), json=body).status_code == 201

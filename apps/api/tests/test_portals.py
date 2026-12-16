"""Role-specific sign-in pages and the citizen OTP sign-in (demo mode)."""

API = "/api/v1"
from tests.conftest import PASSWORD as PW


def _login(client, key, portal):
    return client.post(f"{API}/auth/login", json={"email": f"{key}@test.example", "password": PW, "portal": portal})


def test_each_role_signs_in_only_through_its_own_page(client, users):
    ok = {"mayor": "mayor", "commissioner": "commissioner", "head_light": "department", "fo_light": "field",
          "councillor6": "councillor", "auditor": "auditor", "admin": "admin", "citizen": "citizen"}
    for key, portal in ok.items():
        assert _login(client, key, portal).status_code == 200, (key, portal)
    r = _login(client, "citizen", "mayor")
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "wrong_portal"
    assert r.json()["error"]["details"]["portal"] == "citizen"
    assert _login(client, "fo_light", "department").status_code == 403
    # a wrong password on the right page is still a plain 401: the page check never runs first
    bad = client.post(f"{API}/auth/login", json={"email": "mayor@test.example", "password": "nope", "portal": "citizen"})
    assert bad.status_code == 401
    # the generic endpoint without a portal keeps working (API clients)
    assert client.post(f"{API}/auth/login", json={"email": "mayor@test.example", "password": PW}).status_code == 200


def test_citizen_otp_sign_in_demo(client, users):
    r = client.post(f"{API}/auth/otp/request", json={"phone": "+919876543210"})
    assert r.status_code == 200
    body = r.json()
    assert body["sent"] is False and body["channel"] == "DEMO" and len(body["demo_code"]) == 6
    wrong = "000000" if body["demo_code"] != "000000" else "111111"
    assert client.post(f"{API}/auth/otp/verify", json={"phone": "9876543210", "code": wrong}).status_code == 401
    ok = client.post(f"{API}/auth/otp/verify", json={"phone": "9876543210", "code": body["demo_code"]})
    assert ok.status_code == 200, ok.text
    me = client.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {ok.json()['access_token']}"}).json()
    assert me["role"]["code"] == "CITIZEN"
    # a code works once only
    assert client.post(f"{API}/auth/otp/verify", json={"phone": "9876543210", "code": body["demo_code"]}).status_code == 401


def test_otp_locks_after_too_many_wrong_codes(client, users):
    code = client.post(f"{API}/auth/otp/request", json={"phone": "9876543210"}).json()["demo_code"]
    wrong = "000000" if code != "000000" else "111111"
    for _ in range(5):
        client.post(f"{API}/auth/otp/verify", json={"phone": "9876543210", "code": wrong})
    assert client.post(f"{API}/auth/otp/verify", json={"phone": "9876543210", "code": code}).status_code == 401


def test_otp_does_not_sign_in_staff(client, users, db):
    from app.models import User
    from sqlalchemy import select
    head = db.scalar(select(User).where(User.email == "head_light@test.example"))
    head.phone = "9811111111"
    db.commit()
    code = client.post(f"{API}/auth/otp/request", json={"phone": "9811111111"}).json()["demo_code"]
    assert client.post(f"{API}/auth/otp/verify", json={"phone": "9811111111", "code": code}).status_code == 401

API = "/api/v1/auth"


def test_register_requires_consent_and_strong_password(client):
    base = {"full_name": "Test Person", "email": "new@test.example", "password": "abcdefgh1", "consent": False}
    r = client.post(f"{API}/register", json=base)
    assert r.status_code == 422
    r = client.post(f"{API}/register", json={**base, "consent": True, "password": "onlyletters"})
    assert r.status_code == 422
    r = client.post(f"{API}/register", json={**base, "consent": True})
    assert r.status_code == 201
    me = client.get(f"{API}/me", headers={"Authorization": f"Bearer {r.json()['access_token']}"}).json()
    assert me["role"]["code"] == "CITIZEN"
    assert "complaint:create" in me["permissions"]
    r = client.post(f"{API}/register", json={**base, "consent": True})
    assert r.status_code == 409


def test_login_failure_generic_message_and_lockout(client, users):
    for _ in range(5):
        r = client.post(f"{API}/login", json={"email": "citizen@test.example", "password": "wrong"})
        assert r.status_code == 401
        assert r.json()["error"]["message"] == "Invalid email or password"
    r = client.post(f"{API}/login", json={"email": "citizen@test.example", "password": "Test-pass-123"})
    assert r.status_code == 401 and "locked" in r.json()["error"]["message"]
    r = client.post(f"{API}/login", json={"email": "nobody@test.example", "password": "x"})
    assert r.json()["error"]["message"] == "Invalid email or password"


def test_refresh_rotation_and_reuse_detection(client, users):
    r = client.post(f"{API}/login", json={"email": "mayor@test.example", "password": "Test-pass-123"})
    rt1 = r.json()["refresh_token"]
    r2 = client.post(f"{API}/refresh", json={"refresh_token": rt1})
    assert r2.status_code == 200
    rt2 = r2.json()["refresh_token"]
    # reuse of rotated token is refused and revokes the family
    assert client.post(f"{API}/refresh", json={"refresh_token": rt1}).status_code == 401
    assert client.post(f"{API}/refresh", json={"refresh_token": rt2}).status_code == 401


def test_access_token_cannot_be_used_as_refresh(client, users):
    r = client.post(f"{API}/login", json={"email": "mayor@test.example", "password": "Test-pass-123"})
    assert client.post(f"{API}/refresh", json={"refresh_token": r.json()["access_token"]}).status_code == 401


def test_logout_revokes_refresh(client, users):
    r = client.post(f"{API}/login", json={"email": "mayor@test.example", "password": "Test-pass-123"}).json()
    assert client.post(f"{API}/logout", json={"refresh_token": r["refresh_token"]}).status_code == 204
    assert client.post(f"{API}/refresh", json={"refresh_token": r["refresh_token"]}).status_code == 401


def test_error_envelope_and_security_headers(client):
    r = client.get("/api/v1/does-not-exist")
    assert r.status_code == 404
    assert set(r.json()["error"]) == {"code", "message", "details", "request_id"}
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert r.headers["X-Request-ID"]

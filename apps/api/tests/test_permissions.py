"""Backend-enforced RBAC and data scoping."""

import pytest

API = "/api/v1"


def test_unauthenticated_requests_rejected(client):
    for path in ("/complaints", "/analytics/overview", "/notifications", "/audit-logs", "/users"):
        r = client.get(API + path)
        assert r.status_code == 401, path
        assert r.json()["error"]["code"] == "unauthorized"


def test_tampered_token_rejected(client, auth):
    h = auth("citizen")
    bad = {"Authorization": h["Authorization"][:-3] + "abc"}
    assert client.get(f"{API}/auth/me", headers=bad).status_code == 401


def test_mayor_is_read_only(client, auth, users, streetlight_complaint):
    cid = streetlight_complaint["id"]
    detail = client.get(f"{API}/complaints/{cid}", headers=auth("mayor")).json()
    assert detail["allowed_actions"] == []
    assert detail["citizen"] is None, "Mayor oversight does not need complainant contact details"
    cats = client.get(f"{API}/complaint-categories", headers=auth("mayor")).json()
    for path, body in [
        ("triage", {"category_id": cats[0]["id"], "priority": "LOW"}),
        ("assign", {"assignee_id": str(users["fo_light"].id)}),
        ("reject", {"reason": "not valid complaint"}),
    ]:
        r = client.post(f"{API}/complaints/{cid}/{path}", headers=auth("mayor"), json=body)
        assert r.status_code == 403, path
    assert client.post(f"{API}/complaints", headers=auth("mayor"), json={"title": "Test complaint", "description": "A test description"}).status_code == 403
    assert client.get(f"{API}/analytics/overview", headers=auth("mayor")).status_code == 200


def test_auditor_reads_but_cannot_act_or_see_pii(client, auth, streetlight_complaint):
    cid = streetlight_complaint["id"]
    d = client.get(f"{API}/complaints/{cid}", headers=auth("auditor")).json()
    assert d["citizen"] is None and d["allowed_actions"] == []
    assert client.get(f"{API}/audit-logs", headers=auth("auditor")).status_code == 200
    assert client.post(f"{API}/complaints/{cid}/reject", headers=auth("auditor"), json={"reason": "invalid entry"}).status_code == 403


def test_citizen_cannot_see_others_complaints(client, auth, streetlight_complaint):
    cid = streetlight_complaint["id"]
    assert client.get(f"{API}/complaints/{cid}", headers=auth("citizen2")).status_code == 404
    assert client.get(f"{API}/complaints", headers=auth("citizen2")).json()["total"] == 0
    assert client.get(f"{API}/complaints", headers=auth("citizen")).json()["total"] == 1


@pytest.mark.parametrize("who", ["citizen", "fo_light", "auditor"])
def test_analytics_and_admin_restricted(client, auth, who):
    if who != "auditor":
        assert client.get(f"{API}/audit-logs", headers=auth(who)).status_code == 403
    assert client.post(f"{API}/users", headers=auth(who), json={
        "email": "x@test.example", "full_name": "X Y", "password": "long-password-1", "role_code": "SUPER_ADMIN"}).status_code == 403
    if who != "auditor":
        assert client.get(f"{API}/analytics/overview", headers=auth(who)).status_code == 403


def test_other_department_head_cannot_act(client, auth, users, streetlight_complaint):
    cid = streetlight_complaint["id"]
    assert client.get(f"{API}/complaints/{cid}", headers=auth("head_roads")).status_code == 404
    cats = client.get(f"{API}/complaint-categories", headers=auth("head_roads")).json()
    r = client.post(f"{API}/complaints/{cid}/triage", headers=auth("head_roads"), json={"category_id": cats[0]["id"], "priority": "LOW"})
    assert r.status_code == 404


def test_cannot_assign_to_officer_of_other_department(client, auth, users, streetlight_complaint):
    cid = streetlight_complaint["id"]
    cats = {x["code"]: x for x in client.get(f"{API}/complaint-categories", headers=auth("head_light")).json()}
    client.post(f"{API}/complaints/{cid}/triage", headers=auth("head_light"), json={"category_id": cats["STREETLIGHT_FAULT"]["id"], "priority": "LOW"})
    r = client.post(f"{API}/complaints/{cid}/assign", headers=auth("head_light"), json={"assignee_id": str(users["fo_roads"].id)})
    assert r.status_code == 422
    r = client.post(f"{API}/complaints/{cid}/assign", headers=auth("head_light"), json={"assignee_id": str(users["citizen2"].id)})
    assert r.status_code == 422


def test_non_assignee_field_officer_cannot_update(client, auth, users, streetlight_complaint):
    cid = streetlight_complaint["id"]
    cats = {x["code"]: x for x in client.get(f"{API}/complaint-categories", headers=auth("head_light")).json()}
    client.post(f"{API}/complaints/{cid}/triage", headers=auth("head_light"), json={"category_id": cats["STREETLIGHT_FAULT"]["id"], "priority": "LOW"})
    client.post(f"{API}/complaints/{cid}/assign", headers=auth("head_light"), json={"assignee_id": str(users["fo_light"].id)})
    assert client.post(f"{API}/complaints/{cid}/start", headers=auth("fo_light2"), json={}).status_code == 404


def test_department_head_analytics_pinned_to_department(client, auth, streetlight_complaint):
    r = client.get(f"{API}/analytics/kpis", params={"period": "7d"}, headers=auth("head_roads"))
    assert r.status_code == 200
    assert r.json()["kpis"]["received"] == 0
    assert "Scoped to your department." in r.json()["provenance"]["notes"]
    r = client.get(f"{API}/analytics/kpis", params={"period": "7d"}, headers=auth("head_light"))
    assert r.json()["kpis"]["received"] == 1


def test_citizen_cannot_upload_resolution_evidence(client, auth, streetlight_complaint):
    from tests.conftest import jpeg_bytes

    cid = streetlight_complaint["id"]
    r = client.post(f"{API}/complaints/{cid}/attachments", headers=auth("citizen"),
                    files={"file": ("x.jpg", jpeg_bytes(), "image/jpeg")}, data={"kind": "RESOLUTION_EVIDENCE"})
    assert r.status_code == 403
    r = client.post(f"{API}/complaints/{cid}/attachments", headers=auth("citizen"),
                    files={"file": ("x.jpg", jpeg_bytes(), "image/jpeg")}, data={"kind": "CITIZEN_EVIDENCE"})
    assert r.status_code == 201
    att_id = r.json()["attachments"][0]["id"]
    assert client.get(f"{API}/attachments/{att_id}", headers=auth("citizen")).status_code == 200
    assert client.get(f"{API}/attachments/{att_id}", headers=auth("citizen2")).status_code == 404


def test_upload_rejects_non_images_and_oversize(client, auth, streetlight_complaint):
    cid = streetlight_complaint["id"]
    r = client.post(f"{API}/complaints/{cid}/attachments", headers=auth("citizen"),
                    files={"file": ("evil.jpg", b"<?php echo 1; ?>", "image/jpeg")}, data={"kind": "CITIZEN_EVIDENCE"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "upload_rejected"
    big = b"\xff\xd8\xff" + b"0" * (5 * 1024 * 1024 + 10)
    r = client.post(f"{API}/complaints/{cid}/attachments", headers=auth("citizen"),
                    files={"file": ("big.jpg", big, "image/jpeg")}, data={"kind": "CITIZEN_EVIDENCE"})
    assert r.status_code == 422


def test_users_listing_excludes_citizens_for_heads(client, auth):
    r = client.get(f"{API}/users", params={"role": "CITIZEN"}, headers=auth("head_light"))
    assert r.status_code == 200 and r.json()["total"] == 0
    r = client.get(f"{API}/users", params={"role": "FIELD_OFFICER"}, headers=auth("head_light"))
    names = {u["full_name"] for u in r.json()["items"]}
    assert names == {"Fo Light", "Fo Light2"}

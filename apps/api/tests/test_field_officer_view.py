"""The officer a job is assigned to sees who reported it and where; others do not get the name in lists."""

API = "/api/v1"


def _assign(client, auth, users, cid, who):
    cats = {x["code"]: x for x in client.get(f"{API}/complaint-categories", headers=auth("head_light")).json()}
    r = client.post(f"{API}/complaints/{cid}/triage", headers=auth("head_light"),
                    json={"category_id": cats["STREETLIGHT_FAULT"]["id"], "priority": "MEDIUM"})
    assert r.status_code == 200, r.text
    if (r.json().get("current_assignee") or {}).get("id") != str(users[who].id):
        r = client.post(f"{API}/complaints/{cid}/assign", headers=auth("head_light"), json={"assignee_id": str(users[who].id)})
        assert r.status_code == 200, r.text


def test_assigned_officer_sees_citizen_name_and_location(client, auth, users, streetlight_complaint):
    cid = streetlight_complaint["id"]
    _assign(client, auth, users, cid, "fo_light")

    mine = client.get(f"{API}/complaints", headers=auth("fo_light")).json()["items"]
    row = next(i for i in mine if i["id"] == cid)
    assert row["citizen_name"] == users["citizen"].full_name
    assert "address_text" in row

    detail = client.get(f"{API}/complaints/{cid}", headers=auth("fo_light")).json()
    assert detail["citizen"]["full_name"] == users["citizen"].full_name
    assert detail["latitude"] is not None or detail["address_text"] is not None


def test_name_not_in_lists_for_others(client, auth, users, streetlight_complaint):
    cid = streetlight_complaint["id"]
    _assign(client, auth, users, cid, "fo_light")
    head_rows = client.get(f"{API}/complaints", headers=auth("head_light")).json()["items"]
    assert next(i for i in head_rows if i["id"] == cid)["citizen_name"] is None
    # Another officer in the same department cannot open the job at all.
    assert client.get(f"{API}/complaints/{cid}", headers=auth("fo_light2")).status_code in (403, 404)

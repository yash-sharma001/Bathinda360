"""Ward-wise registration, the Ward Councillor (MC) role and the Mayor's ward performance matrix."""

from sqlalchemy import select

from app.models import Complaint, Ward
from tests.conftest import WARD6_POINT

API = "/api/v1"


def test_complaint_requires_ward_or_location(client, auth, users):
    r = client.post(f"{API}/complaints", headers=auth("citizen"), json={
        "title": "Garbage not collected", "description": "Garbage has not been collected from our street for four days."})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "ward_required"


def test_complaint_ward_is_taken_from_pin_or_selection(client, auth, users, db, streetlight_complaint):
    c = db.get(Complaint, streetlight_complaint["id"])
    assert c.ward.number == 6
    ward9 = db.scalar(select(Ward).where(Ward.number == 9))
    r = client.post(f"{API}/complaints", headers=auth("citizen"), json={
        "ward_id": str(ward9.id), "title": "Garbage not collected",
        "description": "Garbage has not been collected from our street for four days."})
    assert r.status_code == 201, r.text
    assert r.json()["ward"]["number"] == 9


def test_locate_ward(client, auth):
    lat, lng = WARD6_POINT
    h = auth("citizen")
    assert client.get(f"{API}/wards/locate", headers=h, params={"lat": lat, "lng": lng}).json()["ward"]["number"] == 6
    assert client.get(f"{API}/wards/locate", headers=h, params={"lat": 28.6, "lng": 77.2}).status_code == 422  # not in Bathinda
    outside = client.get(f"{API}/wards/locate", headers=h, params={"lat": 30.262, "lng": 74.95}).json()  # Bathinda, outside the DEMO grid
    assert outside["ward"] is None and outside["message"]


def test_councillor_sees_only_own_ward_without_pii(client, auth, users, streetlight_complaint):
    cid = streetlight_complaint["id"]
    own = client.get(f"{API}/complaints", headers=auth("councillor6")).json()["items"]
    assert [i["id"] for i in own] == [cid]
    assert client.get(f"{API}/complaints", headers=auth("councillor7")).json()["items"] == []
    assert client.get(f"{API}/complaints/{cid}", headers=auth("councillor7")).status_code == 404

    d = client.get(f"{API}/complaints/{cid}", headers=auth("councillor6")).json()
    assert d["citizen"] is None, "councillors do not receive citizen contact details"
    assert d["allowed_actions"] == ["comment_internal"]
    names = {h["changed_by"]["full_name"] for h in d["history"] if h["changed_by"]}
    assert users["citizen"].full_name not in names and "Citizen (name hidden)" in names, "citizen name must not leak via the timeline"
    # Officers with PII access still see who filed it
    h = client.get(f"{API}/complaints/{cid}", headers=auth("head_light")).json()
    assert users["citizen"].full_name in {x["changed_by"]["full_name"] for x in h["history"] if x["changed_by"]}


def test_councillor_cannot_operate_but_can_remark(client, auth, users, streetlight_complaint):
    cid = streetlight_complaint["id"]
    h = auth("councillor6")
    assert client.post(f"{API}/complaints/{cid}/triage", headers=h, json={}).status_code in (403, 422)
    assert client.post(f"{API}/complaints/{cid}/assign", headers=h, json={"assignee_id": str(users["fo_light"].id)}).status_code == 403
    r = client.post(f"{API}/complaints/{cid}/comments", headers=h, json={"body": "Residents confirm the lights are still off.", "internal": True})
    assert r.status_code == 200, r.text
    assert any("Residents confirm" in c["body"] for c in r.json()["comments"])
    # Department head is told about the councillor's remark
    n = client.get(f"{API}/notifications", headers=auth("head_light")).json()["items"]
    assert any("councillor" in (x["title"] + x["body"]).lower() for x in n)


def test_councillor_notified_of_new_complaint_in_ward(client, auth, users, streetlight_complaint):
    six = client.get(f"{API}/notifications", headers=auth("councillor6")).json()["items"]
    seven = client.get(f"{API}/notifications", headers=auth("councillor7")).json()["items"]
    assert any(streetlight_complaint["reference_no"] in x["body"] or streetlight_complaint["reference_no"] in x["title"] for x in six)
    assert seven == []


def test_ward_matrix_for_mayor(client, auth, users, streetlight_complaint):
    r = client.get(f"{API}/analytics/ward-matrix", headers=auth("mayor"), params={"period": "30d"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert len(body["rows"]) == 50
    six = next(x for x in body["rows"] if x["ward_number"] == 6)
    assert six["received"] == 1 and six["open_now"] == 1
    assert six["councillor"] == "Councillor6"
    assert "previous" in six and body["city"]["received"] == 1
    assert body["provenance"]["notes"]


def test_ward_scorecard_scoping(client, auth, users, db, streetlight_complaint):
    ward6 = db.scalar(select(Ward).where(Ward.number == 6))
    ward7 = db.scalar(select(Ward).where(Ward.number == 7))
    r = client.get(f"{API}/analytics/wards/{ward6.id}/scorecard", headers=auth("councillor6"))
    assert r.status_code == 200, r.text
    sc = r.json()
    assert sc["ward"]["number"] == 6 and sc["kpis"]["received"] == 1
    assert sc["ranks"]["received"]["rank"] == 1
    assert client.get(f"{API}/analytics/wards/{ward7.id}/scorecard", headers=auth("councillor7")).status_code == 200
    assert client.get(f"{API}/analytics/wards/{ward7.id}/scorecard", headers=auth("councillor6")).status_code == 404
    assert client.get(f"{API}/analytics/wards/{ward7.id}/scorecard", headers=auth("mayor")).status_code == 200
    # A councillor's KPI view is pinned to their own ward
    k = client.get(f"{API}/analytics/kpis", headers=auth("councillor7")).json()
    assert k["kpis"]["received"] == 0 if "kpis" in k else k["received"] == 0


def _ward(db, n):
    return db.scalar(select(Ward).where(Ward.number == n))


def test_ward_services_scoped_to_councillors_own_ward(client, auth, users, db):
    from app.models import MunicipalProject
    w6, w7 = _ward(db, 6), _ward(db, 7)
    db.add_all([MunicipalProject(code="T-W6", name="Ward 6 park", ward_id=w6.id, status="IN_PROGRESS", progress_percent=40, is_demo=True),
                MunicipalProject(code="T-W7", name="Ward 7 road", ward_id=w7.id, status="IN_PROGRESS", progress_percent=10, is_demo=True)])
    db.commit()
    own = client.get(f"{API}/wards/{w6.id}/services", headers=auth("councillor6"))
    assert own.status_code == 200, own.text
    body = own.json()
    assert {"sanitation", "infrastructure", "projects"} <= body.keys()
    assert [p["code"] for p in body["projects"]["items"]] == ["T-W6"]
    # another ward, and roles without city-wide or ward access, are refused
    assert client.get(f"{API}/wards/{w7.id}/services", headers=auth("councillor6")).status_code == 404
    assert client.get(f"{API}/wards/{w6.id}/services", headers=auth("head_light")).status_code == 404
    assert client.get(f"{API}/wards/{w7.id}/services", headers=auth("mayor")).status_code == 200
    # the projects register is also limited to the councillor's ward
    codes = [p["code"] for p in client.get(f"{API}/projects", headers=auth("councillor6")).json()["items"]]
    assert codes == ["T-W6"]
    other = db.scalar(select(MunicipalProject).where(MunicipalProject.code == "T-W7"))
    assert client.get(f"{API}/projects/{other.id}", headers=auth("councillor6")).status_code == 404
    assert "T-W7" in [p["code"] for p in client.get(f"{API}/projects", headers=auth("mayor")).json()["items"]]


def test_team_workload_pinned_to_department(client, auth, users, streetlight_complaint):
    r = client.get(f"{API}/analytics/team-workload", headers=auth("head_light"))
    assert r.status_code == 200
    names = {o["full_name"] for o in r.json()["items"]}
    assert names == {"Fo Light", "Fo Light2"}
    # a department head cannot look at another department's team
    roads = client.get(f"{API}/analytics/team-workload", headers=auth("head_roads")).json()
    assert {o["full_name"] for o in roads["items"]} == {"Fo Roads"}
    assert client.get(f"{API}/analytics/team-workload", headers=auth("councillor6")).status_code == 403


def test_report_csv_export_is_permissioned_and_audited(client, auth, users, db, streetlight_complaint):
    from app.models import AuditLog

    r = client.get(f"{API}/analytics/report.csv", headers=auth("mayor"), params={"period": "30d"})
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/csv")
    body = r.text
    assert "Contains DEMO data" in body
    assert "Test Citizen" not in body and "9876543210" not in body  # aggregates only, no personal data
    log = db.scalar(select(AuditLog).where(AuditLog.action == "report.exported"))
    assert log is not None and log.actor_role == "MAYOR"
    # Citizens cannot export reports.
    assert client.get(f"{API}/analytics/report.csv", headers=auth("citizen")).status_code == 403

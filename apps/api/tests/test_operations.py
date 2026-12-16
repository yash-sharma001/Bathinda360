"""Sanitation, infrastructure and project endpoints: permissions, demo labelling and planned-vs-actual logic."""

from datetime import date, time, timedelta

import pytest
from geoalchemy2.shape import from_shape
from shapely.geometry import LineString
from sqlalchemy import select

from app.api.v1.operations import _simulated_position, project_health
from app.models import (
    CollectionLog,
    Department,
    InfrastructureAsset,
    MunicipalProject,
    Route,
    SanitationVehicle,
    SanitationWorker,
    Ward,
)

API = "/api/v1"


@pytest.fixture
def sanitation(db):
    ward = db.scalar(select(Ward).where(Ward.number == 6))
    worker = SanitationWorker(employee_code="T-SW-1", full_name="Test Driver", role="DRIVER", ward_id=ward.id, is_demo=True)
    db.add(worker)
    db.flush()
    v = SanitationVehicle(registration_no="T-VEH-1", vehicle_type="TIPPER", ward_id=ward.id, driver_id=worker.id, status="ACTIVE",
                          gps_source="SIMULATED", is_demo=True)
    db.add(v)
    db.flush()
    stops = [{"name": f"S{i}", "lat": 30.20 + i * 0.002, "lng": 74.93 + i * 0.002} for i in range(4)]
    r = Route(code="T-RT-1", name="Test route", ward_id=ward.id, vehicle_id=v.id, schedule_days=["MON"], shift_start=time(6, 30),
              shift_end=time(13, 0), stops=stops, path=from_shape(LineString([(s["lng"], s["lat"]) for s in stops]), srid=4326), is_demo=True)
    db.add(r)
    db.flush()
    db.add(CollectionLog(route_id=r.id, vehicle_id=v.id, ward_id=ward.id, collection_date=date.today() - timedelta(days=1), status="MISSED", is_demo=True))
    db.commit()
    return {"route": r, "vehicle": v, "worker": worker}


def test_sanitation_read_and_demo_gps_labelling(client, auth, sanitation):
    h = auth("mayor")
    v = client.get(f"{API}/sanitation/vehicles", headers=h).json()
    assert v["gps_mode"] == "SIMULATED_DEMO" and "simulated" in v["notice"].lower()
    item = v["items"][0]
    assert item["position"]["simulated"] is True and item["is_demo"] is True
    s = client.get(f"{API}/sanitation/summary", headers=h).json()
    assert s["collection"]["MISSED"] == 1 and s["provenance"]["includes_demo_data"] is True
    routes = client.get(f"{API}/sanitation/routes", headers=h).json()["items"]
    assert len(routes[0]["path"]) == 4
    att = client.get(f"{API}/sanitation/attendance", headers=h).json()
    assert "phone" not in att["items"][0], "worker phone numbers are not exposed"


def test_simulated_position_is_deterministic_and_on_route(sanitation):
    from datetime import datetime, timezone
    r = sanitation["route"]
    t = datetime(2026, 12, 14, 4, 0, tzinfo=timezone.utc)  # Monday 09:30 IST, mid-shift
    a, b = _simulated_position(r, t), _simulated_position(r, t)
    assert a == b and a[2] == "ON_ROUTE"
    lats = [s["lat"] for s in r.stops]
    assert min(lats) <= a[0] <= max(lats)
    night = datetime(2026, 12, 14, 18, 0, tzinfo=timezone.utc)
    assert _simulated_position(r, night)[2] == "PARKED"


def test_sanitation_writes_need_manage_permission(client, auth, sanitation):
    body = {"route_id": str(sanitation["route"].id), "collection_date": str(date.today()), "status": "COMPLETED", "stops_covered": 4}
    assert client.post(f"{API}/sanitation/collection-logs", headers=auth("mayor"), json=body).status_code == 403
    r = client.post(f"{API}/sanitation/collection-logs", headers=auth("admin"), json=body)
    assert r.status_code == 201 and r.json()["is_demo"] is False
    future = {**body, "collection_date": str(date.today() + timedelta(days=2))}
    assert client.post(f"{API}/sanitation/collection-logs", headers=auth("admin"), json=future).status_code == 422
    att = {"worker_id": str(sanitation["worker"].id), "on": str(date.today()), "status": "PRESENT"}
    assert client.post(f"{API}/sanitation/attendance", headers=auth("admin"), json=att).status_code == 200
    assert client.post(f"{API}/sanitation/attendance", headers=auth("auditor"), json=att).status_code == 403


@pytest.fixture
def asset(db):
    d = db.scalar(select(Department).where(Department.code == "STREETLIGHT"))
    a = InfrastructureAsset(asset_code="T-SL-1", asset_type="STREETLIGHT", name="Test light", department_id=d.id, latitude=30.215, longitude=74.935,
                            condition="POOR", is_demo=True)
    db.add(a)
    db.commit()
    return a


def test_infrastructure_issue_lifecycle_and_department_scope(client, auth, asset):
    body = {"issue_type": "STREETLIGHT_FAULT", "asset_id": str(asset.id), "severity": "HIGH", "description": "Lamp fused, pole leaning",
            "latitude": 30.2101, "longitude": 74.9301}
    # Roads field officer cannot log against a streetlight asset.
    assert client.post(f"{API}/infrastructure/issues", headers=auth("fo_roads"), json=body).status_code == 403
    r = client.post(f"{API}/infrastructure/issues", headers=auth("fo_light"), json=body)
    assert r.status_code == 201, r.text
    issue = r.json()
    assert issue["status"] == "OPEN" and issue["ward"] is not None
    iid = issue["id"]
    assert client.patch(f"{API}/infrastructure/issues/{iid}", headers=auth("fo_light"), json={"status": "RESOLVED", "note": "skip"}).status_code == 409
    for st in ("INSPECTED", "IN_REPAIR", "RESOLVED"):
        rr = client.patch(f"{API}/infrastructure/issues/{iid}", headers=auth("fo_light"), json={"status": st, "note": f"{st} done", "asset_condition": "GOOD"})
        assert rr.status_code == 200, rr.text
    assert rr.json()["resolved_at"] is not None
    # Roads department cannot see streetlight issues; commissioner can.
    assert client.get(f"{API}/infrastructure/issues", headers=auth("head_roads")).json()["total"] == 0
    assert client.get(f"{API}/infrastructure/issues", headers=auth("commissioner")).json()["total"] == 1
    assert client.patch(f"{API}/infrastructure/issues/{iid}", headers=auth("mayor"), json={"status": "INSPECTED", "note": "x"}).status_code == 403
    out = client.post(f"{API}/infrastructure/issues", headers=auth("fo_light"), json={**body, "latitude": 28.6, "longitude": 77.2})
    assert out.status_code == 422


def test_project_health_logic():
    today = date(2026, 12, 13)
    p = MunicipalProject(code="X", name="x", status="IN_PROGRESS", start_date=today - timedelta(days=100), planned_end_date=today + timedelta(days=100), progress_percent=50)
    assert project_health(p, today)["health"] == "ON_TRACK"
    p.progress_percent = 20
    assert project_health(p, today)["health"] == "DELAYED"  # 30-point schedule gap
    p.progress_percent = 38
    assert project_health(p, today)["health"] == "AT_RISK"
    late = MunicipalProject(code="Y", name="y", status="IN_PROGRESS", start_date=today - timedelta(days=200), planned_end_date=today - timedelta(days=10), progress_percent=95)
    h = project_health(late, today)
    assert h["health"] == "DELAYED" and h["delay_days"] == 10


def test_projects_crud_permissions(client, auth, db):
    d = db.scalar(select(Department).where(Department.code == "STREETLIGHT"))
    body = {"code": "T-PRJ-1", "name": "LED retrofit pilot", "department_id": str(d.id), "sanctioned_budget": "1000000",
            "start_date": str(date.today() - timedelta(days=10)), "planned_end_date": str(date.today() + timedelta(days=80))}
    assert client.post(f"{API}/projects", headers=auth("mayor"), json=body).status_code == 403
    assert client.post(f"{API}/projects", headers=auth("head_roads"), json=body).status_code == 403
    r = client.post(f"{API}/projects", headers=auth("head_light"), json=body)
    assert r.status_code == 201, r.text
    pid = r.json()["id"]
    assert r.json()["is_demo"] is False and r.json()["is_public"] is False
    r = client.post(f"{API}/projects/{pid}/updates", headers=auth("head_light"), json={"progress_percent": 20, "note": "Poles surveyed"})
    assert r.json()["status"] == "IN_PROGRESS" and r.json()["progress_percent"] == 20
    r = client.post(f"{API}/projects/{pid}/expenditures", headers=auth("head_light"), json={"amount": "250000", "spent_on": str(date.today()), "description": "RA bill 1"})
    assert r.json()["spent"] == 250000 and r.json()["utilisation_pct"] == 25.0
    assert client.post(f"{API}/projects/{pid}/expenditures", headers=auth("head_roads"), json={"amount": "1", "spent_on": str(date.today()), "description": "x y z"}).status_code == 404
    detail = client.get(f"{API}/projects/{pid}", headers=auth("mayor")).json()
    assert detail["can_manage"] is False and len(detail["updates"]) == 1
    dup = client.post(f"{API}/projects", headers=auth("admin"), json=body)
    assert dup.status_code == 409


def test_non_sanitation_head_cannot_write_sanitation_records(client, auth, sanitation):
    body = {"route_id": str(sanitation["route"].id), "collection_date": str(date.today()), "status": "MISSED"}
    assert client.post(f"{API}/sanitation/collection-logs", headers=auth("head_light"), json=body).status_code == 403

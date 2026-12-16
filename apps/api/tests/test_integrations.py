"""Integration Hub: honest status, CSV import + deduplication, mock adapters, signed webhooks."""

import hashlib
import hmac
import json

import pytest
from sqlalchemy import func, select

from app.models import Complaint, ExternalRecordMapping, IntegrationSource

API = "/api/v1"
CSV_HEADER = "external_id,title,description,category_code,latitude,longitude,address_text,reported_at\n"


def _csv(*rows: str) -> bytes:
    return (CSV_HEADER + "\n".join(rows) + "\n").encode()


def _upload(client, h, data: bytes, name="import.csv"):
    return client.post(f"{API}/integrations/csv-import", headers=h, files={"file": (name, data, "text/csv")})


def test_sources_never_report_live_without_verification(client, auth):
    r = client.get(f"{API}/integrations/sources", headers=auth("mayor"))
    assert r.status_code == 200
    items = {s["code"]: s for s in r.json()["items"]}
    assert all(s["connection_status"] != "LIVE_VERIFIED" for s in items.values())
    assert items["mc_eservices"]["connection_status"] == "MOCK"
    assert "No live government integration" in r.json()["notice"]


def test_only_integration_managers_can_import(client, auth):
    data = _csv("EXT-1,Streetlight not working,Light off near the park gate,STREETLIGHT_FAULT,30.215,74.935,,")
    for role in ("mayor", "auditor", "head_light", "citizen"):
        assert _upload(client, auth(role), data).status_code == 403, role


def test_csv_import_creates_untriaged_complaints_and_deduplicates(client, auth, db):
    h = auth("admin")
    data = _csv(
        "EXT-1,Streetlight not working,Light off near the park gate for three nights,STREETLIGHT_FAULT,30.215,74.935,Park gate,2026-12-01T19:30:00",
        "EXT-2,Garbage not collected,Door to door garbage vehicle did not come,,30.205,74.925,,",
        "EXT-3,Bad,too short,,,,,",  # invalid: title/description too short
        "EXT-4,Pothole far away,Deep pothole on a road outside the city,POTHOLE,28.61,77.20,,",  # outside Bathinda
    )
    r = _upload(client, h, data)
    assert r.status_code == 200, r.text
    job = r.json()
    assert (job["records_created"], job["records_failed"], job["status"]) == (2, 2, "PARTIAL")
    assert any("location" in e["error"].lower() or "bathinda" in e["error"].lower() for e in job["errors"])

    imported = db.scalars(select(Complaint).where(Complaint.source == "CSV_IMPORT")).all()
    assert len(imported) == 2
    for c in imported:
        assert c.citizen_id is None, "imports never attach citizen identities"
        assert c.triaged_at is None and c.category_id is None, "imported complaints still need human review"
        assert c.ai_suggestion and c.ai_suggestion["advisory"] is True
    light = next(c for c in imported if c.external_ref == "EXT-1")
    assert light.ward_id is not None
    assert "Source system category: STREETLIGHT_FAULT" in light.ai_suggestion["reasons"][0]

    # Re-upload the same file → nothing duplicated.
    again = _upload(client, h, data).json()
    assert again["records_created"] == 0 and again["records_skipped"] == 2
    assert db.scalar(select(func.count()).select_from(Complaint).where(Complaint.source == "CSV_IMPORT")) == 2

    # A changed record updates the untouched complaint instead of creating a new one.
    changed = _csv("EXT-2,Garbage not collected for a week,Door to door garbage vehicle has not come for a week,,30.205,74.925,,")
    upd = _upload(client, h, changed).json()
    assert upd["records_updated"] == 1 and upd["records_created"] == 0
    db.expire_all()
    assert db.scalar(select(Complaint.title).where(Complaint.external_ref == "EXT-2")) == "Garbage not collected for a week"


def test_changed_source_record_does_not_overwrite_work_in_progress(client, auth, db):
    h = auth("admin")
    _upload(client, h, _csv("EXT-9,Streetlight not working,Light off near the park gate for three nights,STREETLIGHT_FAULT,30.215,74.935,,"))
    c = db.scalar(select(Complaint).where(Complaint.external_ref == "EXT-9"))
    cats = client.get(f"{API}/complaint-categories", headers=h).json()
    cat = next(x for x in cats if x["code"] == "STREETLIGHT_FAULT")
    assert client.post(f"{API}/complaints/{c.id}/triage", headers=h, json={"category_id": cat["id"], "priority": "HIGH"}).status_code == 200
    res = _upload(client, h, _csv("EXT-9,Streetlight not working at all,Edited at source after triage happened here,STREETLIGHT_FAULT,30.215,74.935,,")).json()
    assert res["records_updated"] == 0 and res["records_skipped"] == 1
    assert "not overwritten" in res["errors"][0]["error"]


def test_duplicate_ids_within_batch_and_bad_files(client, auth):
    h = auth("admin")
    r = _upload(client, h, _csv("EXT-5,Streetlight not working,Light off near the park gate,,30.215,74.935,,",
                                 "EXT-5,Streetlight not working,Light off near the park gate,,30.215,74.935,,")).json()
    assert r["records_created"] == 1 and r["records_skipped"] == 1
    assert _upload(client, h, b"foo,bar\n1,2\n").status_code == 422
    assert _upload(client, h, b"\xff\xfe\x00bad", name="x.csv").status_code == 422
    assert _upload(client, h, _csv(), name="import.txt").status_code == 415


def test_mock_sync_is_labelled_simulated_and_idempotent(client, auth, db):
    h = auth("admin")
    test = client.post(f"{API}/integrations/sources/mc_eservices/test", headers=h).json()
    assert test["status"] == "MOCK" and "no connection" in test["message"].lower()
    job = client.post(f"{API}/integrations/sources/mc_eservices/sync", headers=h).json()
    assert job["is_simulated"] is True and job["records_created"] == 5
    sims = db.scalars(select(Complaint).where(Complaint.source == "MC_ESERVICES")).all()
    assert all(c.is_demo for c in sims), "simulated imports are flagged as demo data"
    assert all("simulated" in c.title.lower() for c in sims)
    again = client.post(f"{API}/integrations/sources/mc_eservices/sync", headers=h).json()
    assert again["records_created"] == 0 and again["records_skipped"] == 5
    assert db.scalar(select(func.count()).select_from(ExternalRecordMapping)) == 5
    # Manual sources cannot be "synced".
    assert client.post(f"{API}/integrations/sources/digital_mc_house/sync", headers=h).status_code == 409
    # Mayor may view but not trigger.
    assert client.post(f"{API}/integrations/sources/mc_eservices/sync", headers=auth("mayor")).status_code == 403
    jobs = client.get(f"{API}/integrations/jobs", headers=auth("mayor")).json()
    assert jobs["total"] == 2


def _sign(secret: str, body: bytes) -> str:
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def test_webhook_requires_configuration_and_valid_signature(client, db, monkeypatch):
    src = db.scalar(select(IntegrationSource).where(IntegrationSource.code == "field_webhook"))
    url = f"{API}/integrations/webhooks/field_webhook"
    body = json.dumps({"event": "complaint.created", "data": {"external_id": "WH-1", "title": "Drain clogged near market",
                                                              "description": "Drain clogged and water overflowing", "latitude": 30.215, "longitude": 74.945}}).encode()
    monkeypatch.delenv(src.secret_env_var, raising=False)
    assert client.post(url, content=body).status_code == 503

    monkeypatch.setenv(src.secret_env_var, "test-secret-value")
    assert client.post(url, content=body).status_code == 401
    assert client.post(url, content=body, headers={"X-B360-Signature": _sign("wrong", body)}).status_code == 401
    ok = client.post(url, content=body, headers={"X-B360-Signature": _sign("test-secret-value", body)})
    assert ok.status_code == 202 and ok.json()["status"] == "SUCCEEDED"
    replay = client.post(url, content=body, headers={"X-B360-Signature": _sign("test-secret-value", body)})
    assert replay.status_code == 202
    assert db.scalar(select(func.count()).select_from(Complaint).where(Complaint.external_ref == "WH-1")) == 1

    bad = b'{"event": "complaint.deleted", "data": {}}'
    assert client.post(url, content=bad, headers={"X-B360-Signature": _sign("test-secret-value", bad)}).status_code == 422
    assert client.post(f"{API}/integrations/webhooks/csv_import", content=body).status_code == 404


@pytest.mark.parametrize("code", ["mseva", "bda_eservices"])
def test_portal_adapters_are_mock(client, auth, code):
    r = client.post(f"{API}/integrations/sources/{code}/test", headers=auth("admin")).json()
    assert r["status"] == "MOCK"

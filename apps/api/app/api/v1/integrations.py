"""Integration Hub endpoints. Connection status is reported honestly: MOCK sources never appear as live."""

import json
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, File, Query, Request, UploadFile
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import func, select

from app.core.deps import DB, require
from app.core.errors import AppError, NotFound, Unauthorized
from app.core.ratelimit import limiter
from app.core.rbac import P
from app.integrations.adapters import (
    AdapterError,
    CsvAdapter,
    ExternalComplaint,
    WebhookAdapter,
    adapter_for,
)
from app.integrations.service import run_import
from app.models import ExternalRecordMapping, IntegrationSource, SyncJob, User
from app.services import audit

router = APIRouter(prefix="/integrations", tags=["integrations"])
Reader = Annotated[User, Depends(require(P.INTEGRATIONS_READ))]
Manager = Annotated[User, Depends(require(P.INTEGRATIONS_MANAGE))]
MAX_CSV_BYTES = 2 * 1024 * 1024

STATUS_LABEL = {
    "NOT_CONNECTED": "Not connected",
    "MOCK": "Mock adapter (simulated data)",
    "CONFIGURED": "Configured — awaiting data",
    "LIVE_VERIFIED": "Live — verified with authorised credentials",
    "ERROR": "Error",
}


def _source(db, s: IntegrationSource):
    mapped = db.scalar(select(func.count()).select_from(ExternalRecordMapping).where(ExternalRecordMapping.source_id == s.id)) or 0
    return {"id": str(s.id), "code": s.code, "name": s.name, "authority": s.authority, "adapter_type": s.adapter_type, "public_url": s.public_url,
            "connection_status": s.connection_status, "connection_label": STATUS_LABEL.get(s.connection_status, s.connection_status),
            "is_enabled": s.is_enabled, "capabilities": s.capabilities, "verified_capabilities_note": s.verified_capabilities_note,
            "secret_env_var": s.secret_env_var, "last_sync_at": s.last_sync_at, "last_error": s.last_error, "mapped_records": mapped,
            "can_sync": s.adapter_type == "MOCK" and s.is_enabled, "can_upload": s.adapter_type == "CSV" and s.is_enabled}


def _job(j: SyncJob):
    return {"id": str(j.id), "source": {"code": j.source.code, "name": j.source.name}, "trigger": j.trigger, "status": j.status,
            "started_at": j.started_at, "finished_at": j.finished_at, "records_seen": j.records_seen, "records_created": j.records_created,
            "records_updated": j.records_updated, "records_skipped": j.records_skipped, "records_failed": j.records_failed,
            "errors": j.errors, "is_simulated": j.is_simulated}


def _get(db, code: str) -> IntegrationSource:
    s = db.scalar(select(IntegrationSource).where(IntegrationSource.code == code))
    if not s:
        raise NotFound("Integration source not found")
    return s


@router.get("/sources")
def list_sources(db: DB, user: Reader):
    return {"items": [_source(db, s) for s in db.scalars(select(IntegrationSource).order_by(IntegrationSource.name))],
            "notice": "No live government integration is active. Portal adapters are mock adapters until written authorisation and API access are granted."}


@router.get("/jobs")
def list_jobs(db: DB, user: Reader, source: str | None = None, page: Annotated[int, Query(ge=1)] = 1,
              page_size: Annotated[int, Query(ge=1, le=100)] = 20):
    q = select(SyncJob).order_by(SyncJob.started_at.desc())
    if source:
        q = q.where(SyncJob.source_id == _get(db, source).id)
    total = db.scalar(select(func.count()).select_from(q.order_by(None).subquery()))
    items = db.scalars(q.offset((page - 1) * page_size).limit(page_size)).unique().all()
    return {"items": [_job(j) for j in items], "total": total, "page": page, "page_size": page_size}


@router.post("/sources/{code}/test")
def test_source(code: str, request: Request, db: DB, user: Manager):
    s = _get(db, code)
    res = adapter_for(s).test_connection()
    # A test can never promote a source to LIVE_VERIFIED; that requires an authorised real adapter.
    s.connection_status = res.status
    s.last_error = None if res.ok else res.message
    audit.record(db, "integration.test", actor=user, entity_type="integration_source", entity_id=s.id, after={"status": res.status}, request=request)
    db.commit()
    return {"ok": res.ok, "status": res.status, "message": res.message}


@router.post("/sources/{code}/sync")
def sync_source(code: str, request: Request, db: DB, user: Manager):
    s = _get(db, code)
    if not s.is_enabled:
        raise AppError("Source is disabled", code="source_disabled", status_code=409)
    adapter = adapter_for(s)
    try:
        records = adapter.fetch()
    except AdapterError as e:
        raise AppError(str(e), code="sync_not_supported", status_code=409) from e
    job = run_import(db, s, records, trigger="MANUAL", actor=user, simulated=adapter.simulated, request=request)
    db.commit()
    db.refresh(job)
    return _job(job)


@router.get("/csv-template", response_class=PlainTextResponse)
def csv_template(user: Reader):
    header = ",".join(CsvAdapter.COLUMNS)
    example = 'EXT-0001,Streetlight not working,"Light off near park gate for 3 nights",STREETLIGHT_FAULT,30.2101,74.9402,"Near park gate",2026-12-01T19:30:00'
    return PlainTextResponse(f"{header}\n{example}\n", headers={"Content-Disposition": 'attachment; filename="bathinda360-complaints-template.csv"'})


@router.post("/csv-import")
async def csv_import(request: Request, db: DB, user: Manager, file: Annotated[UploadFile, File()]):
    s = _get(db, "csv_import")
    raw = await file.read(MAX_CSV_BYTES + 1)
    if len(raw) > MAX_CSV_BYTES:
        raise AppError("CSV exceeds 2 MB", code="file_too_large", status_code=413)
    if not (file.filename or "").lower().endswith(".csv"):
        raise AppError("Upload a .csv file", code="unsupported_file", status_code=415)
    try:
        records, errors = CsvAdapter.parse(raw)
    except AdapterError as e:
        raise AppError(str(e), code="invalid_csv", status_code=422) from e
    job = run_import(db, s, records, trigger="UPLOAD", actor=user, simulated=False, pre_errors=errors, request=request)
    db.commit()
    db.refresh(job)
    return _job(job)


class WebhookComplaint(BaseModel):
    external_id: str = Field(min_length=1, max_length=120)
    title: str = Field(min_length=5, max_length=200)
    description: str = Field(min_length=10, max_length=4000)
    category_code: str | None = Field(None, max_length=60)
    latitude: float | None = None
    longitude: float | None = None
    address_text: str | None = Field(None, max_length=255)
    reported_at: datetime | None = None


class WebhookEvent(BaseModel):
    event: str = Field(pattern=r"^complaint\.(created|updated)$")
    data: WebhookComplaint


@router.post("/webhooks/{code}", status_code=202)
@limiter.limit("60/minute")
async def inbound_webhook(code: str, request: Request, db: DB):
    """Signed inbound webhook. Signature: ``X-B360-Signature: sha256=<hex HMAC of raw body>`` using the source secret."""
    s = db.scalar(select(IntegrationSource).where(IntegrationSource.code == code, IntegrationSource.adapter_type == "WEBHOOK"))
    if not s or not s.is_enabled:
        raise NotFound("Webhook not found")
    adapter = WebhookAdapter(s)
    if not adapter.secret():
        raise AppError("Webhook is not configured on this server", code="webhook_not_configured", status_code=503)
    body = await request.body()
    if len(body) > 64 * 1024:
        raise AppError("Payload too large", code="payload_too_large", status_code=413)
    if not adapter.verify(body, request.headers.get(WebhookAdapter.SIGNATURE_HEADER)):
        raise Unauthorized("Invalid webhook signature")
    try:
        evt = WebhookEvent.model_validate(json.loads(body))
    except (ValueError, ValidationError) as e:
        raise AppError("Invalid payload", code="validation_error", status_code=422,
                       details=e.errors(include_url=False) if isinstance(e, ValidationError) else None) from e
    d = evt.data
    rec = ExternalComplaint(external_id=d.external_id, title=d.title, description=d.description,
                            category_code=d.category_code.upper() if d.category_code else None, latitude=d.latitude, longitude=d.longitude,
                            address_text=d.address_text, reported_at=d.reported_at or datetime.now(UTC))
    job = run_import(db, s, [rec], trigger="WEBHOOK", actor=None, request=request)
    db.commit()
    return {"accepted": True, "job_id": str(job.id), "status": job.status}


@router.get("/mappings")
def list_mappings(db: DB, user: Reader, source: str, page: Annotated[int, Query(ge=1)] = 1, page_size: Annotated[int, Query(ge=1, le=100)] = 50):
    s = _get(db, source)
    q = select(ExternalRecordMapping).where(ExternalRecordMapping.source_id == s.id).order_by(ExternalRecordMapping.last_synced_at.desc())
    total = db.scalar(select(func.count()).select_from(q.order_by(None).subquery()))
    rows = db.scalars(q.offset((page - 1) * page_size).limit(page_size)).all()
    return {"items": [{"external_id": m.external_id, "entity_type": m.entity_type, "entity_id": str(m.entity_id), "last_synced_at": m.last_synced_at}
                      for m in rows], "total": total, "page": page, "page_size": page_size}



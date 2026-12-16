"""Import pipeline shared by every adapter: validate → deduplicate → create/update → record a sync job.

Deduplication: ``external_record_mappings`` holds (source, entity_type, external_id) → internal id plus a checksum.
Seen + unchanged → skipped. Seen + changed → updated only while the complaint is still untouched by staff. New →
created as an untriaged complaint so a human reviews it like any other. Imported complaints never carry citizen
contact details.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai import service as ai
from app.core.errors import AppError
from app.core.rbac import R
from app.integrations.adapters import ExternalComplaint
from app.models import (
    Complaint,
    ComplaintStatusHistory,
    ExternalRecordMapping,
    IntegrationSource,
    SyncJob,
    User,
)
from app.models import ComplaintStatus as S
from app.services import audit
from app.services import complaints as svc
from app.services import notifications as notif


def _now() -> datetime:
    return datetime.now(UTC)


def _create_complaint(db: Session, source: IntegrationSource, r: ExternalComplaint, *, is_demo: bool) -> Complaint:
    svc.validate_location(r.latitude, r.longitude)
    suggestion = ai.suggest(db, r.title, r.description)
    source_cat = svc._category_by_code(db, r.category_code) if r.category_code else None
    suggested = svc._category_by_code(db, suggestion.get("category_code"))
    routing = source_cat or suggested
    suggestion["suggested_category_name"] = suggested.name if suggested else None
    if r.category_code:
        suggestion["source_category_code"] = r.category_code
        suggestion["reasons"] = [f"Source system category: {r.category_code}" + ("" if source_cat else " (not recognised)")] + suggestion.get("reasons", [])
    ward = svc.find_ward(db, r.latitude, r.longitude) if r.latitude is not None else None
    created = r.reported_at or _now()
    c = Complaint(
        reference_no=svc._reference(db), title=r.title, description=r.description, category_id=None,
        department_id=routing.department_id if routing else None, ward_id=ward.id if ward else None, citizen_id=None,
        status=S.SUBMITTED, priority=suggestion.get("priority") or "MEDIUM", authority=routing.authority if routing else "MC",
        latitude=r.latitude, longitude=r.longitude,
        location=func.ST_SetSRID(func.ST_MakePoint(r.longitude, r.latitude), 4326) if r.latitude is not None else None,
        address_text=r.address_text, source=source.code.upper()[:40], external_ref=r.external_id, is_demo=is_demo,
        created_at=created, ai_suggestion=suggestion,
    )
    svc._set_sla(c, routing)
    db.add(c)
    db.flush()
    db.add(ComplaintStatusHistory(complaint_id=c.id, from_status=None, to_status=S.SUBMITTED, changed_by_id=None,
                                  note=f"Imported from {source.name} (ref {r.external_id})", is_public=True))
    return c


def run_import(db: Session, source: IntegrationSource, records: list[ExternalComplaint], *, trigger: str, actor: User | None,
               simulated: bool = False, pre_errors: list[dict] | None = None, request=None) -> SyncJob:
    job = SyncJob(source_id=source.id, trigger=trigger, status="RUNNING", started_at=_now(), triggered_by_id=actor.id if actor else None,
                  is_simulated=simulated, errors=[])
    db.add(job)
    db.flush()
    errors: list[dict] = list(pre_errors or [])  # assigned once at the end so the JSONB change is detected
    created_ids = []
    seen_in_batch: set[str] = set()
    for r in records:
        job.records_seen += 1
        if r.external_id in seen_in_batch:
            job.records_skipped += 1
            errors.append({"external_id": r.external_id, "error": "Duplicate external_id within the same batch — skipped"})
            continue
        seen_in_batch.add(r.external_id)
        checksum = r.checksum()
        mapping = db.scalar(select(ExternalRecordMapping).where(ExternalRecordMapping.source_id == source.id,
                                                                ExternalRecordMapping.entity_type == "complaint",
                                                                ExternalRecordMapping.external_id == r.external_id))
        try:
            with db.begin_nested():
                if mapping:
                    mapping.last_synced_at = _now()
                    if mapping.checksum == checksum:
                        job.records_skipped += 1
                        continue
                    c = db.get(Complaint, mapping.entity_id)
                    if c and c.status == S.SUBMITTED and not c.triaged_at:
                        c.title, c.description, c.address_text = r.title, r.description, r.address_text
                        mapping.checksum = checksum
                        job.records_updated += 1
                    else:
                        mapping.checksum = checksum
                        job.records_skipped += 1
                        errors.append({"external_id": r.external_id, "error": "Changed at source but already being handled here — not overwritten"})
                    continue
                # Guard against records created before mappings existed.
                existing = db.scalar(select(Complaint).where(Complaint.source == source.code.upper()[:40], Complaint.external_ref == r.external_id))
                c = existing or _create_complaint(db, source, r, is_demo=simulated)
                db.add(ExternalRecordMapping(source_id=source.id, entity_type="complaint", external_id=r.external_id,
                                             entity_id=c.id, checksum=checksum, last_synced_at=_now()))
                db.flush()
                if existing:
                    job.records_skipped += 1
                else:
                    job.records_created += 1
                    created_ids.append(c)
        except AppError as e:
            job.records_failed += 1
            errors.append({"external_id": r.external_id, "error": e.message})
    job.records_failed += len(pre_errors or [])
    job.finished_at = _now()
    ok = job.records_created + job.records_updated + job.records_skipped
    job.status = "FAILED" if job.records_failed and not ok else ("PARTIAL" if job.records_failed else "SUCCEEDED")
    job.errors = errors[:200]
    source.last_sync_at = job.finished_at
    source.last_error = None if job.status == "SUCCEEDED" else f"{job.records_failed} record(s) failed in last sync"
    if created_ids:
        # Notify department heads once per department, not once per record.
        by_dept: dict = {}
        for c in created_ids:
            by_dept.setdefault(c.department_id, []).append(c)
        for dept_id, items in by_dept.items():
            recipients = notif.users_with_role(db, R.DEPARTMENT_HEAD, dept_id) if dept_id else notif.users_with_role(db, R.COMMISSIONER)
            notif.notify(db, recipients, f"{len(items)} complaint(s) imported from {source.name}", "Imported complaints are awaiting review.",
                         link="/app/complaints?view=review", entity_type="sync_job", entity_id=job.id)
    audit.record(db, "integration.sync", actor=actor, entity_type="sync_job", entity_id=job.id,
                 after={"source": source.code, "trigger": trigger, "simulated": simulated, "seen": job.records_seen,
                        "created": job.records_created, "updated": job.records_updated, "skipped": job.records_skipped,
                        "failed": job.records_failed}, request=request)
    return job

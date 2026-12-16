"""Complaint lifecycle. All permission and scope rules live here and are enforced server-side.

SUBMITTED ─routed (citizen-chosen category, or officer triage)→ auto-assign / assign→ ASSIGNED ─start→ IN_PROGRESS
  ─submit_resolution (after-work photo required)→ PENDING_APPROVAL ("awaiting confirmation")
       ─citizen confirms→ CLOSED   ─ward councillor confirms→ RESOLVED ─citizen satisfied/auto→ CLOSED
       └not fixed (citizen/councillor) or send_back (department head)→ IN_PROGRESS
  RESOLVED ─citizen not satisfied→ REOPENED ─auto-assign / assign→ ASSIGNED
See app/services/workflow.py for the automation rules.
  SUBMITTED/REOPENED/ASSIGNED ─reject→ REJECTED (invalid, duplicate, other authority)
"""

import secrets
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import Request
from sqlalchemy import Select, and_, func, or_, select
from sqlalchemy.orm import Session

from app.ai import service as ai
from app.core.errors import AppError, Forbidden, InvalidTransition, NotFound
from app.core.rbac import P, R
from app.models import (
    Attachment,
    Comment,
    Complaint,
    ComplaintAssignment,
    ComplaintCategory,
    ComplaintStatusHistory,
    Department,
    Feedback,
    User,
    Ward,
)
from app.models import ComplaintStatus as S
from app.services import audit
from app.services import notifications as notif

BATHINDA_BBOX = {"min_lat": 29.95, "max_lat": 30.45, "min_lng": 74.70, "max_lng": 75.20}
REOPEN_WINDOW_DAYS = 7
DUPLICATE_RADIUS_M = 200
DUPLICATE_LOOKBACK_DAYS = 30
_REF_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def now() -> datetime:
    return datetime.now(UTC)


# ----------------------------------------------------------------- scoping


def scope_query(q: Select, user: User) -> Select:
    perms = user.permission_codes
    if P.COMPLAINT_READ_ALL in perms:
        return q
    conds = []
    if P.COMPLAINT_READ_DEPARTMENT in perms and user.department_id:
        conds.append(Complaint.department_id == user.department_id)
    if P.COMPLAINT_READ_WARD in perms and user.ward_id:
        conds.append(Complaint.ward_id == user.ward_id)
    if P.COMPLAINT_READ_ASSIGNED in perms:
        conds.append(Complaint.current_assignee_id == user.id)
    if P.COMPLAINT_READ_OWN in perms:
        conds.append(Complaint.citizen_id == user.id)
    if not conds:
        return q.where(False)
    return q.where(or_(*conds))


def can_view(user: User, c: Complaint) -> bool:
    perms = user.permission_codes
    return (
        P.COMPLAINT_READ_ALL in perms
        or (P.COMPLAINT_READ_DEPARTMENT in perms and user.department_id is not None and c.department_id == user.department_id)
        or (P.COMPLAINT_READ_WARD in perms and user.ward_id is not None and c.ward_id == user.ward_id)
        or (P.COMPLAINT_READ_ASSIGNED in perms and c.current_assignee_id == user.id)
        or (P.COMPLAINT_READ_OWN in perms and c.citizen_id == user.id)
    )


def _require_dept_authority(user: User, c: Complaint, perm: str) -> None:
    if perm not in user.permission_codes:
        raise Forbidden("You do not have permission to perform this action", details={"required": [perm]})
    if P.COMPLAINT_READ_ALL in user.permission_codes:
        return
    if c.department_id is None or c.department_id != user.department_id:
        raise Forbidden("This complaint belongs to another department")


def can_see_pii(user: User, c: Complaint) -> bool:
    if c.citizen_id == user.id:
        return True
    return P.CITIZEN_PII_READ in user.permission_codes and can_view(user, c)


def get_visible(db: Session, user: User, complaint_id: uuid.UUID) -> Complaint:
    c = db.get(Complaint, complaint_id)
    if not c or not can_view(user, c):
        raise NotFound("Complaint not found")  # 404 (not 403) avoids leaking existence
    return c


# ------------------------------------------------------------------ helpers


def _reference(db: Session) -> str:
    for _ in range(10):
        ref = f"B360-{now():%y%m}-" + "".join(secrets.choice(_REF_ALPHABET) for _ in range(5))
        if not db.scalar(select(Complaint.id).where(Complaint.reference_no == ref)):
            return ref
    raise AppError("Could not allocate reference number", status_code=500)


def _history(db: Session, c: Complaint, to_status: str, actor: User | None, note: str | None = None, *, public: bool = True) -> None:
    db.add(ComplaintStatusHistory(complaint_id=c.id, from_status=c.status, to_status=to_status,
                                  changed_by_id=actor.id if actor else None, note=note, is_public=public))
    c.status = to_status


def _snapshot(c: Complaint) -> dict:
    return {
        "status": c.status,
        "priority": c.priority,
        "category_id": str(c.category_id) if c.category_id else None,
        "department_id": str(c.department_id) if c.department_id else None,
        "assignee_id": str(c.current_assignee_id) if c.current_assignee_id else None,
    }


def find_ward(db: Session, lat: float, lng: float) -> Ward | None:
    pt = func.ST_SetSRID(func.ST_MakePoint(lng, lat), 4326)
    return db.scalar(select(Ward).where(func.ST_Contains(Ward.boundary, pt)).limit(1))


def validate_location(lat: float | None, lng: float | None) -> None:
    if lat is None and lng is None:
        return
    if lat is None or lng is None:
        raise AppError("Both latitude and longitude are required", code="validation_error", status_code=422)
    b = BATHINDA_BBOX
    if not (b["min_lat"] <= lat <= b["max_lat"] and b["min_lng"] <= lng <= b["max_lng"]):
        raise AppError("The location appears to be outside Bathinda", code="location_out_of_area", status_code=422)


def find_duplicates(db: Session, *, title: str, description: str, lat: float | None, lng: float | None,
                    category_id: uuid.UUID | None, exclude_id: uuid.UUID | None = None) -> list[dict]:
    """Candidates: open complaints from the last 30 days that are near AND (same category OR similar text)."""
    text = f"{title} {description}"
    sim = func.similarity(func.concat(Complaint.title, " ", Complaint.description), text)
    since = now() - timedelta(days=DUPLICATE_LOOKBACK_DAYS)
    conds = [Complaint.status.in_(S.OPEN), Complaint.created_at >= since]
    if exclude_id:
        conds.append(Complaint.id != exclude_id)
    distance = None
    if lat is not None and lng is not None:
        pt = func.ST_SetSRID(func.ST_MakePoint(lng, lat), 4326)
        geog = func.Geography(pt)
        distance = func.ST_Distance(func.Geography(Complaint.location), geog)
        conds.append(func.ST_DWithin(func.Geography(Complaint.location), geog, DUPLICATE_RADIUS_M))
        match = or_(Complaint.category_id == category_id, sim > 0.25) if category_id else sim > 0.25
        conds.append(match)
    else:
        conds.append(sim > 0.45)
    cols = [Complaint.id, Complaint.reference_no, Complaint.title, Complaint.status, sim.label("similarity")]
    if distance is not None:
        cols.append(distance.label("distance_m"))
    rows = db.execute(select(*cols).where(and_(*conds)).order_by(sim.desc()).limit(3)).all()
    out = []
    for r in rows:
        d = getattr(r, "distance_m", None)
        out.append({
            "complaint_id": str(r.id),
            "reference_no": r.reference_no,
            "title": r.title,
            "status": r.status,
            "text_similarity": round(float(r.similarity), 2),
            "distance_m": round(float(d), 1) if d is not None else None,
        })
    return out


def _category_by_code(db: Session, code: str | None) -> ComplaintCategory | None:
    if not code:
        return None
    return db.scalar(select(ComplaintCategory).where(ComplaintCategory.code == code))


def _set_sla(c: Complaint, category: ComplaintCategory | None) -> None:
    hours = category.sla_hours if category else 72
    c.sla_due_at = (c.created_at or now()) + timedelta(hours=hours)


# ------------------------------------------------------------- operations


def create(db: Session, citizen: User, data: dict, request: Request | None = None) -> Complaint:
    validate_location(data.get("latitude"), data.get("longitude"))
    lat, lng = data.get("latitude"), data.get("longitude")

    chosen = db.get(ComplaintCategory, data["category_id"]) if data.get("category_id") else None
    if data.get("category_id") and not chosen:
        raise AppError("Unknown category", code="validation_error", status_code=422)

    suggestion = ai.suggest(db, data["title"], data["description"])
    suggested = _category_by_code(db, suggestion.get("category_code"))
    routing = chosen or suggested

    ward = None
    if data.get("ward_id"):
        ward = db.get(Ward, data["ward_id"])
        if not ward:
            raise AppError("Unknown ward", code="validation_error", status_code=422)
    elif lat is not None:
        ward = find_ward(db, lat, lng)
    if ward is None:
        raise AppError("Please select your ward, or place the pin inside a Bathinda ward", code="ward_required", status_code=422)

    c = Complaint(
        reference_no=_reference(db),
        title=data["title"].strip(),
        description=data["description"].strip(),
        category_id=chosen.id if chosen else None,
        department_id=routing.department_id if routing else None,
        ward_id=ward.id if ward else None,
        citizen_id=citizen.id,
        status=S.SUBMITTED,
        priority=suggestion.get("priority") or (routing.default_priority if routing else "MEDIUM"),
        authority=routing.authority if routing else "MC",
        latitude=lat,
        longitude=lng,
        location=func.ST_SetSRID(func.ST_MakePoint(lng, lat), 4326) if lat is not None else None,
        address_text=data.get("address_text"),
        landmark=data.get("landmark"),
        source=data.get("source", "B360_WEB"),
        external_ref=data.get("external_ref"),
        is_demo=citizen.is_demo,
        created_at=now(),
    )
    duplicates = find_duplicates(db, title=c.title, description=c.description, lat=lat, lng=lng,
                                 category_id=routing.id if routing else None)
    suggestion["possible_duplicates"] = duplicates
    suggestion["suggested_category_name"] = suggested.name if suggested else None
    c.ai_suggestion = suggestion
    _set_sla(c, routing)
    db.add(c)
    db.flush()
    db.add(ComplaintStatusHistory(complaint_id=c.id, from_status=None, to_status=S.SUBMITTED,
                                  changed_by_id=citizen.id, note="Complaint submitted", is_public=True))
    audit.record(db, "complaint.create", actor=citizen, entity_type="complaint", entity_id=c.id,
                 after={"reference_no": c.reference_no, **_snapshot(c)}, request=request)

    # The citizen chose (or accepted) the category themselves, so the complaint can be routed without an officer
    # re-classifying it. AI-only suggestions still wait for a department head's review.
    from app.services import workflow
    routed = chosen is not None and chosen.is_active and chosen.authority == "MC" and chosen.department_id is not None
    if routed:
        c.triaged_at = now()
        c.routed_automatically = True
        db.add(ComplaintStatusHistory(complaint_id=c.id, from_status=c.status, to_status=c.status, changed_by_id=None,
                                      note=f"Routed to {chosen.department.name if chosen.department else 'the department'} "
                                           f"(category chosen by the citizen). Resolve by {c.sla_due_at:%d %b %Y %H:%M} UTC.",
                                      is_public=True))
        db.flush()
        db.refresh(c)
        officer = workflow.auto_assign(db, c, trigger="new complaint")

    link = f"/citizen/complaints/{c.id}"
    if not routed:
        notif.notify(db, [citizen], f"Complaint {c.reference_no} received",
                     "Your complaint has been registered and will be reviewed by the concerned department.",
                     link=link, entity_type="complaint", entity_id=c.id)
        recipients = notif.users_with_role(db, R.DEPARTMENT_HEAD, c.department_id) if c.department_id else notif.users_with_role(db, R.COMMISSIONER)
        notif.notify(db, recipients, f"New complaint {c.reference_no}", f"{c.title} — awaiting review",
                     link=f"/app/complaints/{c.id}", entity_type="complaint", entity_id=c.id)
    elif officer is None:
        notif.notify(db, [citizen], f"Complaint {c.reference_no} received",
                     f"Your complaint has been sent to {c.department.name if c.department else 'the department'}. "
                     "An officer will be assigned shortly.", link=link, entity_type="complaint", entity_id=c.id)
    notif.notify(db, notif.ward_councillors(db, c.ward_id), f"New complaint in Ward {ward.number}: {c.reference_no}", c.title,
                 link=f"/app/complaints/{c.id}", entity_type="complaint", entity_id=c.id)
    return c


def triage(db: Session, actor: User, c: Complaint, *, category_id: uuid.UUID, priority: str,
           department_id: uuid.UUID | None, note: str | None, request: Request | None = None) -> Complaint:
    _require_dept_authority(actor, c, P.COMPLAINT_TRIAGE)
    if c.status not in (S.SUBMITTED, S.REOPENED, S.ASSIGNED):
        raise InvalidTransition(f"Cannot triage a complaint in status {c.status}")
    category = db.get(ComplaintCategory, category_id)
    if not category:
        raise AppError("Unknown category", code="validation_error", status_code=422)
    target_dept = department_id or category.department_id
    if target_dept and not db.get(Department, target_dept):
        raise AppError("Unknown department", code="validation_error", status_code=422)
    # A department head may move a complaint out of their department (re-route) but not into another's queue
    # and then keep acting on it; scope is re-checked on every subsequent action.
    before = _snapshot(c)
    rerouted = target_dept != c.department_id
    c.category_id = category.id
    c.priority = priority
    c.department_id = target_dept
    c.authority = category.authority
    c.ai_reviewed_by_id = actor.id
    c.ai_reviewed_at = now()
    c.triaged_at = now()
    _set_sla(c, category)
    if c.first_response_at is None:
        c.first_response_at = now()
    if rerouted and c.status == S.ASSIGNED:
        _end_assignment(db, c)
        _history(db, c, S.SUBMITTED, actor, "Re-routed to another department", public=True)
    ai_s = c.ai_suggestion or {}
    accepted = ai_s.get("category_code") == category.code and ai_s.get("priority") == priority
    audit.record(db, "complaint.triage", actor=actor, entity_type="complaint", entity_id=c.id, before=before,
                 after={**_snapshot(c), "ai_suggestion_accepted": accepted, "note": note}, request=request)
    if note:
        db.add(Comment(complaint_id=c.id, author_id=actor.id, body=f"Triage note: {note}", is_internal=True))
    if rerouted and target_dept:
        notif.notify(db, notif.users_with_role(db, R.DEPARTMENT_HEAD, target_dept), f"Complaint {c.reference_no} routed to your department",
                     c.title, link=f"/app/complaints/{c.id}", entity_type="complaint", entity_id=c.id)
    db.flush()
    db.refresh(c)
    from app.services import workflow
    workflow.auto_assign(db, c, trigger="after review")
    return c


def _end_assignment(db: Session, c: Complaint) -> None:
    for a in db.scalars(select(ComplaintAssignment).where(ComplaintAssignment.complaint_id == c.id, ComplaintAssignment.is_active.is_(True))):
        a.is_active = False
        a.ended_at = now()
    c.current_assignee_id = None


def assign(db: Session, actor: User, c: Complaint, *, assignee_id: uuid.UUID, note: str | None,
           due_at: datetime | None, request: Request | None = None) -> Complaint:
    _require_dept_authority(actor, c, P.COMPLAINT_ASSIGN)
    if c.status not in (S.SUBMITTED, S.REOPENED, S.ASSIGNED, S.IN_PROGRESS):
        raise InvalidTransition(f"Cannot assign a complaint in status {c.status}")
    if c.triaged_at is None or c.category_id is None:
        raise InvalidTransition("Review the AI suggestion and confirm category before assigning")
    if c.authority != "MC":
        raise InvalidTransition("This complaint falls under another authority; reject it with a redirect note instead")
    assignee = db.get(User, assignee_id)
    if not assignee or not assignee.is_active or assignee.role.code != R.FIELD_OFFICER:
        raise AppError("Assignee must be an active field officer", code="validation_error", status_code=422)
    if assignee.department_id != c.department_id:
        raise AppError("Assignee must belong to the complaint's department", code="validation_error", status_code=422)
    from app.services import workflow
    before = _snapshot(c)
    was_started = c.status == S.IN_PROGRESS
    workflow.create_assignment(db, c, assignee, actor=actor, method="MANUAL", reason=f"Assigned by {actor.full_name}",
                               note=note, due_at=due_at)
    if was_started:
        # A job already in progress goes to the new officer as a fresh assignment.
        _history(db, c, S.ASSIGNED, actor, f"Reassigned to {assignee.full_name}" + (f" — {note}" if note else ""))
    elif c.status != S.ASSIGNED:
        _history(db, c, S.ASSIGNED, actor, f"Assigned to {assignee.full_name}" + (f" — {note}" if note else ""))
    else:
        db.add(ComplaintStatusHistory(complaint_id=c.id, from_status=c.status, to_status=c.status, changed_by_id=actor.id,
                                      note=f"Reassigned to {assignee.full_name}" + (f" — {note}" if note else ""), is_public=True))
    audit.record(db, "complaint.assign", actor=actor, entity_type="complaint", entity_id=c.id, before=before,
                 after=_snapshot(c), request=request)
    workflow._notify_assigned(db, c, assignee, "")
    return c


def _require_assignee(actor: User, c: Complaint) -> None:
    if P.COMPLAINT_PROGRESS not in actor.permission_codes:
        raise Forbidden("You do not have permission to perform this action", details={"required": [P.COMPLAINT_PROGRESS]})
    if c.current_assignee_id != actor.id:
        raise Forbidden("Only the assigned field officer can update this complaint")


def start_work(db: Session, actor: User, c: Complaint, note: str | None, request: Request | None = None) -> Complaint:
    _require_assignee(actor, c)
    if c.status != S.ASSIGNED:
        raise InvalidTransition(f"Cannot start work from status {c.status}")
    _history(db, c, S.IN_PROGRESS, actor, note or "Work started")
    c.work_started_at = now()
    audit.record(db, "complaint.start", actor=actor, entity_type="complaint", entity_id=c.id, after=_snapshot(c), request=request)
    if c.citizen:
        notif.notify(db, [c.citizen], f"Work started on {c.reference_no}", note or "The field team has started work.",
                     link=f"/citizen/complaints/{c.id}", entity_type="complaint", entity_id=c.id)
    return c


def add_progress(db: Session, actor: User, c: Complaint, note: str, request: Request | None = None) -> Comment:
    _require_assignee(actor, c)
    if c.status != S.IN_PROGRESS:
        raise InvalidTransition("Progress can only be added while work is in progress")
    comment = Comment(complaint_id=c.id, author_id=actor.id, body=note, is_internal=False)
    db.add(comment)
    db.add(ComplaintStatusHistory(complaint_id=c.id, from_status=c.status, to_status=c.status, changed_by_id=actor.id,
                                  note=f"Progress update: {note}", is_public=True))
    audit.record(db, "complaint.progress", actor=actor, entity_type="complaint", entity_id=c.id, after={"note": note}, request=request)
    return comment


def submit_resolution(db: Session, actor: User, c: Complaint, note: str, *, require_evidence: bool,
                      request: Request | None = None) -> Complaint:
    _require_assignee(actor, c)
    if c.status != S.IN_PROGRESS:
        raise InvalidTransition(f"Cannot submit resolution from status {c.status}")
    # Proof is mandatory: an after-work photo uploaded since work (re)started.
    since = c.work_started_at or c.created_at
    last_rework = db.scalar(select(func.max(ComplaintStatusHistory.created_at)).where(
        ComplaintStatusHistory.complaint_id == c.id, ComplaintStatusHistory.from_status == S.PENDING_APPROVAL,
        ComplaintStatusHistory.to_status == S.IN_PROGRESS))
    if last_rework and (since is None or last_rework > since):
        since = last_rework
    proof = select(func.count(Attachment.id)).where(Attachment.complaint_id == c.id, Attachment.kind == "RESOLUTION_EVIDENCE")
    if since is not None:
        proof = proof.where(Attachment.created_at >= since)
    if not db.scalar(proof):
        raise InvalidTransition("Upload an after-work photo as proof before marking the work done"
                                + (" (a new photo is needed after rework)" if last_rework else ""))
    from app.services import workflow
    _history(db, c, S.PENDING_APPROVAL, actor, f"Work completed — waiting for the citizen or ward councillor to confirm: {note}")
    c.confirm_requested_at = now()
    workflow._set_flag(c, confirm_reminders=0, last_confirm_reminder_at=None, confirm_escalated_at=None)
    audit.record(db, "complaint.submit_resolution", actor=actor, entity_type="complaint", entity_id=c.id,
                 after={**_snapshot(c), "note": note}, request=request)
    workflow.ask_for_confirmation(db, c)
    return c


def review_resolution(db: Session, actor: User, c: Complaint, *, approve: bool, note: str | None,
                      request: Request | None = None) -> Complaint:
    _require_dept_authority(actor, c, P.COMPLAINT_APPROVE)
    if c.status != S.PENDING_APPROVAL:
        raise InvalidTransition(f"No resolution awaiting approval (status {c.status})")
    if approve:
        raise InvalidTransition("Only the citizen or the ward councillor can confirm that the work is done")
    if approve:  # pragma: no cover - kept for clarity of the old flow
        _history(db, c, S.RESOLVED, actor, note or "Resolution approved")
        c.resolved_at = now()
        if c.citizen:
            notif.notify(db, [c.citizen], f"Complaint {c.reference_no} resolved",
                         "Your complaint has been resolved. Please confirm and rate the service.",
                         link=f"/citizen/complaints/{c.id}", entity_type="complaint", entity_id=c.id)
        notif.notify(db, notif.ward_councillors(db, c.ward_id), f"Resolved in your ward: {c.reference_no}", c.title,
                     link=f"/app/complaints/{c.id}", entity_type="complaint", entity_id=c.id)
    else:
        if not note:
            raise AppError("A reason is required when sending a resolution back", code="validation_error", status_code=422)
        _history(db, c, S.IN_PROGRESS, actor, f"Sent back for rework by the department: {note}", public=False)
        c.confirm_requested_at = None
        c.rework_count = (c.rework_count or 0) + 1
        if c.current_assignee:
            notif.notify(db, [c.current_assignee], f"Rework required: {c.reference_no}", note,
                         link=f"/app/complaints/{c.id}", entity_type="complaint", entity_id=c.id)
    audit.record(db, "complaint.approve" if approve else "complaint.send_back", actor=actor, entity_type="complaint",
                 entity_id=c.id, after={**_snapshot(c), "note": note}, request=request)
    return c


def reject(db: Session, actor: User, c: Complaint, reason: str, request: Request | None = None) -> Complaint:
    _require_dept_authority(actor, c, P.COMPLAINT_TRIAGE)
    if c.status not in (S.SUBMITTED, S.REOPENED, S.ASSIGNED):
        raise InvalidTransition(f"Cannot reject a complaint in status {c.status}")
    _end_assignment(db, c)
    _history(db, c, S.REJECTED, actor, reason)
    c.closed_at = now()
    audit.record(db, "complaint.reject", actor=actor, entity_type="complaint", entity_id=c.id, after={**_snapshot(c), "reason": reason}, request=request)
    if c.citizen:
        notif.notify(db, [c.citizen], f"Complaint {c.reference_no} closed without action", reason,
                     link=f"/citizen/complaints/{c.id}", entity_type="complaint", entity_id=c.id)
    return c


def mark_duplicate(db: Session, actor: User, c: Complaint, original: Complaint, request: Request | None = None) -> Complaint:
    if original.id == c.id:
        raise AppError("A complaint cannot duplicate itself", code="validation_error", status_code=422)
    c.duplicate_of_id = original.id
    return reject(db, actor, c, f"Duplicate of {original.reference_no}. Progress will be tracked on that complaint.", request)


def give_feedback(db: Session, citizen: User, c: Complaint, *, rating: int, satisfied: bool, comment: str | None,
                  request: Request | None = None) -> Complaint:
    if P.COMPLAINT_FEEDBACK not in citizen.permission_codes or c.citizen_id != citizen.id:
        raise Forbidden("Only the complainant can give feedback")
    if c.status != S.RESOLVED:
        raise InvalidTransition("Feedback can be given once the complaint is resolved")
    existing = db.scalar(select(Feedback).where(Feedback.complaint_id == c.id))
    if existing:
        db.delete(existing)
        db.flush()
    db.add(Feedback(complaint_id=c.id, citizen_id=citizen.id, rating=rating, satisfied=satisfied, comment=comment, is_demo=c.is_demo))
    if satisfied:
        _history(db, c, S.CLOSED, citizen, "Citizen confirmed resolution")
        c.closed_at = now()
    else:
        if c.resolved_at and now() - c.resolved_at > timedelta(days=REOPEN_WINDOW_DAYS):
            raise InvalidTransition(f"Complaints can be reopened within {REOPEN_WINDOW_DAYS} days of resolution")
        _history(db, c, S.REOPENED, citizen, f"Citizen reopened: {comment or 'not satisfied'}")
        c.resolved_at = None
        recipients = notif.users_with_role(db, R.DEPARTMENT_HEAD, c.department_id)
        notif.notify(db, recipients + ([c.current_assignee] if c.current_assignee else []), f"Complaint {c.reference_no} reopened",
                     comment or "Citizen not satisfied with resolution", link=f"/app/complaints/{c.id}",
                     entity_type="complaint", entity_id=c.id)
        _end_assignment(db, c)
        c.confirmed_at = c.confirmed_by_id = c.confirmation_method = None
        c.confirm_requested_at = None
        db.flush()
        from app.services import workflow
        workflow.auto_assign(db, c, trigger="reopened by citizen")
    audit.record(db, "complaint.feedback", actor=citizen, entity_type="complaint", entity_id=c.id,
                 after={"rating": rating, "satisfied": satisfied, "status": c.status}, request=request)
    return c


def add_comment(db: Session, actor: User, c: Complaint, body: str, internal: bool, request: Request | None = None) -> Comment:
    if internal and P.COMPLAINT_COMMENT_INTERNAL not in actor.permission_codes:
        raise Forbidden("You cannot add internal remarks")
    if not internal and actor.role.code not in (R.FIELD_OFFICER, R.DEPARTMENT_HEAD, R.COMMISSIONER, R.SUPER_ADMIN) and c.citizen_id != actor.id:
        raise Forbidden("You cannot add public replies")
    comment = Comment(complaint_id=c.id, author_id=actor.id, body=body, is_internal=internal)
    db.add(comment)
    if actor.role.code == R.COUNCILLOR:
        heads = notif.users_with_role(db, R.DEPARTMENT_HEAD, c.department_id) if c.department_id else notif.users_with_role(db, R.COMMISSIONER)
        notif.notify(db, heads, f"Councillor remark on {c.reference_no}", body[:200], link=f"/app/complaints/{c.id}",
                     entity_type="complaint", entity_id=c.id)
    audit.record(db, "complaint.comment", actor=actor, entity_type="complaint", entity_id=c.id, after={"internal": internal}, request=request)
    return comment


def is_overdue(c: Complaint) -> bool:
    return c.status in S.OPEN and c.sla_due_at is not None and c.sla_due_at < now()

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import func, or_, select

from app.ai import service as ai
from app.core.deps import DB, CurrentUser, require
from app.core.errors import AppError, Forbidden, NotFound
from app.core.rbac import P, R
from app.models import (
    Attachment,
    Comment,
    Complaint,
    ComplaintAssignment,
    ComplaintCategory,
    ComplaintStatusHistory,
    Feedback,
    SystemSetting,
    User,
)
from app.models import ComplaintStatus as S
from app.schemas.common import Page
from app.schemas.complaints import (
    AssignIn,
    CategoryOut,
    CommentIn,
    ConfirmIn,
    ComplaintCreate,
    ComplaintDetail,
    ComplaintListItem,
    DuplicateIn,
    FeedbackIn,
    NoteIn,
    RejectIn,
    RequiredNoteIn,
    ReviewIn,
    SuggestIn,
    TriageIn,
)
from app.services import audit, storage, workflow
from app.services import notifications as notif
from app.services import complaints as svc

router = APIRouter(tags=["complaints"])


def _list_item(c: Complaint, user: User | None = None) -> dict:
    # The officer a job is assigned to sees the complainant's name in their job list;
    # everyone else gets it only on the detail view (subject to citizen_pii:read).
    own_job = user is not None and c.current_assignee_id == user.id and P.CITIZEN_PII_READ in user.permission_codes
    return {
        "address_text": c.address_text,
        "landmark": c.landmark,
        "citizen_name": c.citizen.full_name if own_job and c.citizen else None,
        "id": c.id,
        "reference_no": c.reference_no,
        "title": c.title,
        "status": c.status,
        "priority": c.priority,
        "authority": c.authority,
        "category": c.category,
        "department": c.department,
        "ward": c.ward,
        "current_assignee": c.current_assignee,
        "latitude": c.latitude,
        "longitude": c.longitude,
        "sla_due_at": c.sla_due_at,
        "start_due_at": c.start_due_at,
        "confirm_requested_at": c.confirm_requested_at,
        "is_overdue": svc.is_overdue(c),
        "escalation_level": c.escalation_level,
        "triaged": c.triaged_at is not None,
        "ai_category_code": (c.ai_suggestion or {}).get("category_code"),
        "created_at": c.created_at,
        "updated_at": c.updated_at,
        "is_demo": c.is_demo,
    }


def allowed_actions(user: User, c: Complaint, db=None) -> list[str]:
    perms = user.permission_codes
    dept_ok = P.COMPLAINT_READ_ALL in perms or (c.department_id is not None and c.department_id == user.department_id)
    acts: list[str] = []
    if dept_ok and P.COMPLAINT_TRIAGE in perms and c.status in (S.SUBMITTED, S.REOPENED, S.ASSIGNED):
        acts += ["triage", "reject", "mark_duplicate"]
    if dept_ok and P.COMPLAINT_ASSIGN in perms and c.status in (S.SUBMITTED, S.REOPENED, S.ASSIGNED, S.IN_PROGRESS) \
            and c.triaged_at and c.authority == "MC":
        acts.append("assign")
    is_assignee = c.current_assignee_id == user.id and P.COMPLAINT_PROGRESS in perms
    if is_assignee and c.status == S.ASSIGNED:
        acts.append("start")
    if is_assignee and c.status == S.IN_PROGRESS:
        acts += ["progress", "upload_resolution_evidence", "submit_resolution"]
    if dept_ok and P.COMPLAINT_ASSIGN in perms and c.status in (S.SUBMITTED, S.REOPENED) and c.current_assignee_id is None \
            and c.triaged_at and c.authority == "MC":
        acts.append("auto_assign")
    if is_assignee and c.status == S.PENDING_APPROVAL:
        acts.append("request_confirmation")
    if dept_ok and P.COMPLAINT_APPROVE in perms and c.status == S.PENDING_APPROVAL:
        acts.append("send_back")
    if db is not None and c.status == S.PENDING_APPROVAL and workflow.confirmer_role(db, user, c):
        acts.append("confirm_completion")
    if c.citizen_id == user.id and c.status == S.RESOLVED:
        acts.append("feedback")
    if P.COMPLAINT_COMMENT_INTERNAL in perms:
        acts.append("comment_internal")
    if c.citizen_id == user.id and c.status in S.OPEN:
        acts.append("upload_citizen_evidence")
    return acts


def _detail(db, user: User, c: Complaint) -> ComplaintDetail:
    is_citizen_view = c.citizen_id == user.id and user.role.code == R.CITIZEN
    hist_q = select(ComplaintStatusHistory).where(ComplaintStatusHistory.complaint_id == c.id)
    if is_citizen_view:
        hist_q = hist_q.where(ComplaintStatusHistory.is_public.is_(True))
    history = db.scalars(hist_q.order_by(ComplaintStatusHistory.created_at)).all()
    com_q = select(Comment).where(Comment.complaint_id == c.id)
    if is_citizen_view or P.COMPLAINT_COMMENT_INTERNAL not in user.permission_codes:
        com_q = com_q.where(Comment.is_internal.is_(False))
    comments = db.scalars(com_q.order_by(Comment.created_at)).all()
    attachments = db.scalars(select(Attachment).where(Attachment.complaint_id == c.id).order_by(Attachment.created_at)).all()
    assignments = [] if is_citizen_view else db.scalars(
        select(ComplaintAssignment).where(ComplaintAssignment.complaint_id == c.id).order_by(ComplaintAssignment.created_at)).all()
    feedback = db.scalar(select(Feedback).where(Feedback.complaint_id == c.id))
    pii_ok = svc.can_see_pii(user, c)

    def _who(u):
        # The filing citizen is shown as "Citizen" to anyone without PII access.
        if u is None or pii_ok or u.id != c.citizen_id:
            return u
        return {"id": u.id, "full_name": "Citizen (name hidden)", "designation": None}

    history = [{**{k: getattr(h, k) for k in ("id", "from_status", "to_status", "note", "is_public", "created_at")}, "changed_by": _who(h.changed_by)} for h in history]
    comments = [{**{k: getattr(m, k) for k in ("id", "body", "is_internal", "created_at")}, "author": _who(m.author)} for m in comments]
    citizen = None
    if c.citizen and pii_ok:
        citizen = {"full_name": c.citizen.full_name, "phone": c.citizen.phone, "email": c.citizen.email}
    ai_s = c.ai_suggestion
    if is_citizen_view and ai_s:
        ai_s = None  # internal triage aid; not shown to citizens
    return ComplaintDetail.model_validate({
        **_list_item(c),
        "description": c.description,
        "address_text": c.address_text,
        "landmark": c.landmark,
        "source": c.source,
        "external_ref": c.external_ref,
        "ai_suggestion": ai_s,
        "ai_reviewed_at": c.ai_reviewed_at,
        "triaged_at": c.triaged_at,
        "first_response_at": c.first_response_at,
        "resolved_at": c.resolved_at,
        "closed_at": c.closed_at,
        "duplicate_of_id": c.duplicate_of_id,
        "citizen": citizen,
        "history": history,
        "attachments": [{**{k: getattr(a, k) for k in ("id", "kind", "file_name", "mime_type", "size_bytes", "created_at")},
                         "ai_analysis": None if is_citizen_view else a.ai_analysis,
                         "url": f"/api/v1/attachments/{a.id}"} for a in attachments],
        "comments": comments,
        "assignments": assignments,
        "feedback": feedback,
        "allowed_actions": allowed_actions(user, c, db),
        "workflow": _workflow_view(db, c, is_citizen_view, pii_ok),
    })


def _workflow_view(db, c: Complaint, is_citizen_view: bool, pii_ok: bool) -> dict:
    """Planned vs actual dates for each stage, and who is expected to confirm completion."""
    flags = c.workflow_flags or {}
    councillors = notif.ward_councillors(db, c.ward_id)
    active = db.scalar(select(ComplaintAssignment).where(ComplaintAssignment.complaint_id == c.id, ComplaintAssignment.is_active.is_(True)))
    confirmed_by = None
    if c.confirmed_by:
        hidden = c.confirmation_method == "CITIZEN" and not pii_ok and not is_citizen_view
        confirmed_by = "Citizen (name hidden)" if hidden else c.confirmed_by.full_name
    view = {
        "routed_automatically": c.routed_automatically,
        "assigned_at": active.created_at if active else None,
        "assigned_automatically": bool(active and active.method == "AUTO"),
        "start_due_at": c.start_due_at,
        "work_started_at": c.work_started_at,
        "resolve_due_at": c.sla_due_at,
        "work_completed_at": c.confirm_requested_at,
        "confirmed_at": c.confirmed_at,
        "confirmed_by": confirmed_by,
        "confirmation_method": c.confirmation_method,
        "rework_count": c.rework_count,
        "confirm_reminders": int(flags.get("confirm_reminders") or 0),
        "confirmers": {"citizen": c.citizen_id is not None,
                       "councillors": [u.full_name for u in councillors],
                       "commissioner_fallback": not councillors},
        "waiting_for_officer": None,
    }
    if not is_citizen_view and c.current_assignee_id is None:
        view["waiting_for_officer"] = flags.get("no_officer_reason")
    return view


@router.get("/complaint-categories", response_model=list[CategoryOut])
def list_categories(db: DB, _: CurrentUser):
    return db.scalars(select(ComplaintCategory).where(ComplaintCategory.is_active.is_(True)).order_by(ComplaintCategory.name)).all()


@router.post("/complaints/suggest", tags=["ai"])
def suggest_category(body: SuggestIn, db: DB, user: CurrentUser):
    """Preview the AI/rule suggestion while a citizen is typing. Advisory only; nothing is stored."""
    result = ai.suggest(db, body.title, body.description or body.title)
    cat = db.scalar(select(ComplaintCategory).where(ComplaintCategory.code == result.get("category_code")))
    result["category_id"] = str(cat.id) if cat else None
    result["category_name"] = cat.name if cat else None
    result["authority"] = cat.authority if cat else "MC"
    if body.latitude is not None and body.longitude is not None:
        try:
            svc.validate_location(body.latitude, body.longitude)
            result["possible_duplicates"] = svc.find_duplicates(db, title=body.title, description=body.description,
                                                                lat=body.latitude, lng=body.longitude,
                                                                category_id=cat.id if cat else None)
        except AppError:
            result["possible_duplicates"] = []
    return result


@router.post("/complaints", response_model=ComplaintDetail, status_code=201)
def create_complaint(body: ComplaintCreate, request: Request, db: DB, user: Annotated[User, Depends(require(P.COMPLAINT_CREATE))]):
    c = svc.create(db, user, body.model_dump(), request)
    db.commit()
    db.refresh(c)
    return _detail(db, user, c)


@router.get("/complaints", response_model=Page[ComplaintListItem])
def list_complaints(
    db: DB,
    user: CurrentUser,
    status: Annotated[list[str] | None, Query()] = None,
    priority: Annotated[list[str] | None, Query()] = None,
    ward_id: uuid.UUID | None = None,
    department_id: uuid.UUID | None = None,
    category_id: uuid.UUID | None = None,
    assignee_id: uuid.UUID | None = None,
    overdue: bool | None = None,
    untriaged: bool | None = None,
    mine: bool | None = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
    created_from: datetime | None = None,
    created_to: datetime | None = None,
    sort: Annotated[str, Query(pattern=r"^-?(created_at|sla_due_at|priority|updated_at)$")] = "-created_at",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
):
    qry = svc.scope_query(select(Complaint), user)
    if status:
        if "OPEN" in status:
            status = [s for s in status if s != "OPEN"] + S.OPEN
        qry = qry.where(Complaint.status.in_(status))
    if priority:
        qry = qry.where(Complaint.priority.in_(priority))
    for col, val in ((Complaint.ward_id, ward_id), (Complaint.department_id, department_id),
                     (Complaint.category_id, category_id), (Complaint.current_assignee_id, assignee_id)):
        if val:
            qry = qry.where(col == val)
    if overdue:
        qry = qry.where(Complaint.status.in_(S.OPEN), Complaint.sla_due_at < svc.now())
    if untriaged:
        qry = qry.where(Complaint.triaged_at.is_(None), Complaint.status.in_([S.SUBMITTED, S.REOPENED]))
    if mine:
        qry = qry.where(or_(Complaint.current_assignee_id == user.id, Complaint.citizen_id == user.id))
    if q:
        like = f"%{q.strip()}%"
        qry = qry.where(or_(Complaint.reference_no.ilike(like), Complaint.title.ilike(like)))
    if created_from:
        qry = qry.where(Complaint.created_at >= created_from)
    if created_to:
        qry = qry.where(Complaint.created_at < created_to)
    total = db.scalar(select(func.count()).select_from(qry.subquery()))
    col = getattr(Complaint, sort.lstrip("-"))
    if sort.lstrip("-") == "priority":
        from sqlalchemy import case
        col = case({"CRITICAL": 4, "HIGH": 3, "MEDIUM": 2, "LOW": 1}, value=Complaint.priority)
    qry = qry.order_by(col.desc() if sort.startswith("-") else col.asc(), Complaint.id)
    items = db.scalars(qry.offset((page - 1) * page_size).limit(page_size)).unique().all()
    return {"items": [_list_item(c, user) for c in items], "total": total, "page": page, "page_size": page_size}


@router.get("/complaints/{complaint_id}", response_model=ComplaintDetail)
def get_complaint(complaint_id: uuid.UUID, db: DB, user: CurrentUser):
    return _detail(db, user, svc.get_visible(db, user, complaint_id))


@router.get("/complaints/{complaint_id}/duplicates", tags=["ai"])
def duplicate_candidates(complaint_id: uuid.UUID, db: DB, user: Annotated[User, Depends(require(P.COMPLAINT_TRIAGE))]):
    """Possible duplicates for staff review (nearby + similar text, last 30 days). Advisory only."""
    c = svc.get_visible(db, user, complaint_id)
    lat, lng = c.latitude, c.longitude
    return svc.find_duplicates(db, title=c.title, description=c.description, lat=lat, lng=lng,
                               category_id=c.category_id, exclude_id=c.id)


def _setting(db, key: str, default):
    s = db.get(SystemSetting, key)
    return s.value.get("value", default) if s else default


def _act(fn):
    def wrapper(complaint_id: uuid.UUID, db, user, request, *args, **kwargs):
        c = svc.get_visible(db, user, complaint_id)
        fn(db, user, c, *args, request=request, **kwargs)
        db.commit()
        db.refresh(c)
        return _detail(db, user, c)
    return wrapper


@router.post("/complaints/{complaint_id}/triage", response_model=ComplaintDetail)
def triage(complaint_id: uuid.UUID, body: TriageIn, request: Request, db: DB, user: CurrentUser):
    return _act(lambda db, u, c, request: svc.triage(db, u, c, category_id=body.category_id, priority=body.priority,
                                                      department_id=body.department_id, note=body.note, request=request))(complaint_id, db, user, request)


@router.post("/complaints/{complaint_id}/assign", response_model=ComplaintDetail)
def assign(complaint_id: uuid.UUID, body: AssignIn, request: Request, db: DB, user: CurrentUser):
    return _act(lambda db, u, c, request: svc.assign(db, u, c, assignee_id=body.assignee_id, note=body.note,
                                                      due_at=body.due_at, request=request))(complaint_id, db, user, request)


@router.post("/complaints/{complaint_id}/start", response_model=ComplaintDetail)
def start(complaint_id: uuid.UUID, body: NoteIn, request: Request, db: DB, user: CurrentUser):
    return _act(lambda db, u, c, request: svc.start_work(db, u, c, body.note, request=request))(complaint_id, db, user, request)


@router.post("/complaints/{complaint_id}/progress", response_model=ComplaintDetail)
def progress(complaint_id: uuid.UUID, body: RequiredNoteIn, request: Request, db: DB, user: CurrentUser):
    return _act(lambda db, u, c, request: svc.add_progress(db, u, c, body.note, request=request))(complaint_id, db, user, request)


@router.post("/complaints/{complaint_id}/submit-resolution", response_model=ComplaintDetail)
def submit_resolution(complaint_id: uuid.UUID, body: RequiredNoteIn, request: Request, db: DB, user: CurrentUser):
    req_ev = bool(_setting(db, "require_resolution_evidence", True))
    return _act(lambda db, u, c, request: svc.submit_resolution(db, u, c, body.note, require_evidence=req_ev,
                                                                 request=request))(complaint_id, db, user, request)


@router.post("/complaints/{complaint_id}/review", response_model=ComplaintDetail)
def review(complaint_id: uuid.UUID, body: ReviewIn, request: Request, db: DB, user: CurrentUser):
    return _act(lambda db, u, c, request: svc.review_resolution(db, u, c, approve=body.approve, note=body.note,
                                                                 request=request))(complaint_id, db, user, request)


@router.post("/complaints/{complaint_id}/confirm", response_model=ComplaintDetail)
def confirm(complaint_id: uuid.UUID, body: ConfirmIn, request: Request, db: DB, user: CurrentUser):
    """Complainant or ward councillor confirms the work is done (or says it is not fixed)."""
    return _act(lambda db, u, c, request: workflow.confirm_completion(db, u, c, done=body.done, note=body.note, rating=body.rating,
                                                                       request=request))(complaint_id, db, user, request)


@router.post("/complaints/{complaint_id}/request-confirmation", response_model=ComplaintDetail)
def request_confirmation(complaint_id: uuid.UUID, request: Request, db: DB, user: CurrentUser):
    """Assigned officer re-sends the "is it fixed?" request to the citizen and ward councillor."""
    return _act(lambda db, u, c, request: workflow.request_confirmation(db, u, c, request=request))(complaint_id, db, user, request)


@router.post("/complaints/{complaint_id}/auto-assign", response_model=ComplaintDetail)
def auto_assign_now(complaint_id: uuid.UUID, request: Request, db: DB, user: CurrentUser):
    """Assign to the best available officer now (same rules as automatic assignment)."""
    def run(db, u, c, request):
        if "auto_assign" not in allowed_actions(u, c, db):
            raise Forbidden("You cannot assign this complaint")
        officer, why = workflow.pick_officer(db, c)
        if officer is None:
            raise AppError(f"No officer available: {why}", code="no_officer_available", status_code=422)
        workflow.create_assignment(db, c, officer, actor=u, method="AUTO",
                                   reason=f"Best available officer, chosen at {u.full_name}'s request: {why}")
        svc._history(db, c, S.ASSIGNED, u, f"Assigned to {officer.full_name} ({why})")
        audit.record(db, "complaint.assign", actor=u, entity_type="complaint", entity_id=c.id,
                     after={"assignee_id": str(officer.id), "method": "AUTO", "reason": why}, request=request)
        workflow._notify_assigned(db, c, officer, "")
    return _act(run)(complaint_id, db, user, request)


@router.post("/complaints/{complaint_id}/reject", response_model=ComplaintDetail)
def reject(complaint_id: uuid.UUID, body: RejectIn, request: Request, db: DB, user: CurrentUser):
    return _act(lambda db, u, c, request: svc.reject(db, u, c, body.reason, request=request))(complaint_id, db, user, request)


@router.post("/complaints/{complaint_id}/mark-duplicate", response_model=ComplaintDetail)
def mark_duplicate(complaint_id: uuid.UUID, body: DuplicateIn, request: Request, db: DB, user: CurrentUser):
    original = svc.get_visible(db, user, body.original_id)
    return _act(lambda db, u, c, request: svc.mark_duplicate(db, u, c, original, request=request))(complaint_id, db, user, request)


@router.post("/complaints/{complaint_id}/feedback", response_model=ComplaintDetail)
def feedback(complaint_id: uuid.UUID, body: FeedbackIn, request: Request, db: DB, user: CurrentUser):
    return _act(lambda db, u, c, request: svc.give_feedback(db, u, c, rating=body.rating, satisfied=body.satisfied,
                                                             comment=body.comment, request=request))(complaint_id, db, user, request)


@router.post("/complaints/{complaint_id}/comments", response_model=ComplaintDetail)
def comment(complaint_id: uuid.UUID, body: CommentIn, request: Request, db: DB, user: CurrentUser):
    return _act(lambda db, u, c, request: svc.add_comment(db, u, c, body.body, body.internal, request=request))(complaint_id, db, user, request)


@router.post("/complaints/{complaint_id}/attachments", response_model=ComplaintDetail, status_code=201)
async def upload_attachment(
    complaint_id: uuid.UUID,
    request: Request,
    db: DB,
    user: CurrentUser,
    file: UploadFile = File(...),
    kind: str = Form("CITIZEN_EVIDENCE", pattern=r"^(CITIZEN_EVIDENCE|RESOLUTION_EVIDENCE|PROGRESS)$"),
    latitude: float | None = Form(None),
    longitude: float | None = Form(None),
):
    c = svc.get_visible(db, user, complaint_id)
    acts = allowed_actions(user, c, db)
    if kind == "CITIZEN_EVIDENCE" and "upload_citizen_evidence" not in acts:
        raise Forbidden("You cannot add evidence to this complaint")
    if kind in ("RESOLUTION_EVIDENCE", "PROGRESS") and "upload_resolution_evidence" not in acts:
        raise Forbidden("Only the assigned officer can upload work evidence while work is in progress")
    count = db.scalar(select(func.count(Attachment.id)).where(Attachment.complaint_id == c.id))
    if count >= 10:
        raise AppError("Attachment limit reached (10 per complaint)", code="limit_reached", status_code=422)
    raw = await file.read(storage.get_settings().upload_max_bytes + 1)
    processed = storage.process_image(raw, file.filename or "photo")
    analysis = ai.analyse_image(processed["bytes"], processed["mime_type"])
    att = Attachment(entity_type="complaint", entity_id=c.id, complaint_id=c.id, kind=kind,
                     file_name=processed["file_name"], stored_path=processed["stored_path"],
                     mime_type=processed["mime_type"], size_bytes=processed["size_bytes"], sha256=processed["sha256"],
                     latitude=latitude, longitude=longitude, uploaded_by_id=user.id, ai_analysis=analysis, is_demo=c.is_demo)
    db.add(att)
    audit.record(db, "attachment.upload", actor=user, entity_type="complaint", entity_id=c.id,
                 after={"kind": kind, "sha256": processed["sha256"]}, request=request)
    db.commit()
    db.refresh(c)
    return _detail(db, user, c)


@router.get("/attachments/{attachment_id}", response_class=FileResponse)
def download_attachment(attachment_id: uuid.UUID, db: DB, user: CurrentUser):
    att = db.get(Attachment, attachment_id)
    if not att:
        raise NotFound("Attachment not found")
    if att.complaint_id:
        svc.get_visible(db, user, att.complaint_id)
    elif not ({P.INFRA_READ, P.PROJECTS_READ, P.SANITATION_READ} & user.permission_codes):
        raise NotFound("Attachment not found")
    return FileResponse(storage.absolute_path(att.stored_path), media_type=att.mime_type,
                        headers={"Cache-Control": "private, max-age=3600"})

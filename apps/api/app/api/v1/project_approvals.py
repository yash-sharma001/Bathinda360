"""Ward project proposals: a ward councillor proposes a project with its cost and timeline, the Mayor approves it and
sanctions funds (or returns it for changes, or rejects it). Once approved, the councillor and the executing department
report progress, milestones and spending; additional funds need the Mayor's sanction again."""

import uuid
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import func, select

from app.api.v1.operations import _can_report_project, _project, _spent, _today, get_project
from app.core.deps import DB, CurrentUser, require
from app.core.errors import AppError, Forbidden, NotFound
from app.core.rbac import P, R
from app.models import Department, MunicipalProject, ProjectFundRequest, ProjectMilestone, User, Ward
from app.services import audit
from app.services import notifications as notif

router = APIRouter(tags=["projects"])

Proposer = Annotated[User, Depends(require(P.PROJECTS_PROPOSE))]
Approver = Annotated[User, Depends(require(P.PROJECTS_APPROVE))]


class MilestoneIn(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    planned_date: date


class ProposalIn(BaseModel):
    name: str = Field(min_length=5, max_length=200)
    description: str = Field(min_length=10, max_length=4000)
    justification: str = Field(min_length=10, max_length=4000, description="Why the ward needs it; who benefits")
    department_id: uuid.UUID = Field(description="Department that will execute the work")
    estimated_cost: Decimal = Field(gt=0, le=10**12)
    start_date: date
    planned_end_date: date
    milestones: list[MilestoneIn] = Field(min_length=1, max_length=12)
    latitude: float | None = None
    longitude: float | None = None

    @model_validator(mode="after")
    def _dates(self):
        if self.planned_end_date <= self.start_date:
            raise ValueError("Planned completion must be after the start date")
        for m in self.milestones:
            if not (self.start_date <= m.planned_date <= self.planned_end_date):
                raise ValueError(f"Milestone '{m.title}' must fall between the start and planned completion dates")
        return self


def _now() -> datetime:
    return datetime.now(UTC)


def _mayors(db) -> list[User]:
    return notif.users_with_role(db, R.MAYOR)


def _apply_proposal(db, p: MunicipalProject, body: ProposalIn) -> None:
    dept = db.get(Department, body.department_id)
    if not dept or not dept.is_active:
        raise AppError("Choose an active department to execute the work", code="validation_error", status_code=422)
    p.name, p.description, p.justification = body.name, body.description, body.justification
    p.department_id, p.estimated_cost = body.department_id, body.estimated_cost
    p.start_date, p.planned_end_date = body.start_date, body.planned_end_date
    p.latitude, p.longitude = body.latitude, body.longitude
    for m in db.scalars(select(ProjectMilestone).where(ProjectMilestone.project_id == p.id)):
        db.delete(m)
    db.flush()
    for i, m in enumerate(sorted(body.milestones, key=lambda x: x.planned_date), start=1):
        db.add(ProjectMilestone(project_id=p.id, title=m.title, sequence=i, planned_date=m.planned_date, status="PENDING", is_demo=False))


@router.post("/projects/proposals", status_code=201)
def propose_project(body: ProposalIn, request: Request, db: DB, user: Proposer):
    """A ward councillor proposes a project for their own ward. It is not part of the register until the Mayor approves it."""
    if not user.ward_id:
        raise Forbidden("Only a councillor with a ward can propose ward projects")
    ward = db.get(Ward, user.ward_id)
    year = _today().year
    n = (db.scalar(select(func.count()).select_from(MunicipalProject).where(MunicipalProject.code.like(f"W{ward.number:02d}-P{year}-%"))) or 0) + 1
    p = MunicipalProject(code=f"W{ward.number:02d}-P{year}-{n:03d}", name=body.name, ward_id=ward.id, status="PLANNED", progress_percent=0,
                         is_public=False, data_source="COUNCILLOR_PROPOSAL", is_demo=False, approval_status="PROPOSED",
                         proposed_by_id=user.id, proposed_at=_now())
    db.add(p)
    db.flush()
    _apply_proposal(db, p, body)
    db.add(ProjectFundRequest(project_id=p.id, kind="INITIAL", amount_requested=body.estimated_cost, purpose="Initial sanction for the proposed work",
                              status="PENDING", requested_by_id=user.id, is_demo=False))
    audit.record(db, "project.propose", actor=user, entity_type="municipal_project", entity_id=p.id, after=body.model_dump(mode="json"), request=request)
    notif.notify(db, _mayors(db), f"New project proposal from Ward {ward.number}: {p.name}",
                 f"{user.full_name} requests Rs {body.estimated_cost:,.0f}. Review and decide.",
                 link=f"/app/projects/{p.id}", entity_type="municipal_project", entity_id=p.id)
    db.commit()
    return get_project(p.id, db, user)


@router.put("/projects/{project_id}/proposal")
def resubmit_proposal(project_id: uuid.UUID, body: ProposalIn, request: Request, db: DB, user: Proposer):
    """Revise a proposal the Mayor returned for changes, and send it again."""
    p = db.get(MunicipalProject, project_id)
    if not p or p.proposed_by_id != user.id:
        raise NotFound("Proposal not found")
    if p.approval_status != "RETURNED":
        raise AppError("Only a proposal returned for changes can be revised", code="invalid_transition", status_code=409)
    _apply_proposal(db, p, body)
    p.approval_status, p.proposed_at = "PROPOSED", _now()
    fr = db.scalar(select(ProjectFundRequest).where(ProjectFundRequest.project_id == p.id, ProjectFundRequest.kind == "INITIAL"))
    if fr:
        fr.amount_requested, fr.status, fr.decided_by_id, fr.decided_at, fr.decision_note = body.estimated_cost, "PENDING", None, None, None
    audit.record(db, "project.resubmit", actor=user, entity_type="municipal_project", entity_id=p.id, after=body.model_dump(mode="json"), request=request)
    notif.notify(db, _mayors(db), f"Revised proposal: {p.name}", f"{user.full_name} has revised the proposal after your comments.",
                 link=f"/app/projects/{p.id}", entity_type="municipal_project", entity_id=p.id)
    db.commit()
    return get_project(p.id, db, user)


class DecisionIn(BaseModel):
    decision: Literal["APPROVE", "RETURN", "REJECT"]
    sanctioned_amount: Decimal | None = Field(None, gt=0, le=10**12)
    note: str | None = Field(None, max_length=2000)

    @model_validator(mode="after")
    def _check(self):
        if self.decision == "APPROVE" and self.sanctioned_amount is None:
            raise ValueError("Enter the amount to sanction")
        if self.decision in ("RETURN", "REJECT") and len((self.note or "").strip()) < 5:
            raise ValueError("Explain the reason so the councillor can act on it")
        return self


@router.post("/projects/{project_id}/decision")
def decide_proposal(project_id: uuid.UUID, body: DecisionIn, request: Request, db: DB, user: Approver):
    """The Mayor approves (sanctioning funds, which may be less than requested), returns for changes, or rejects."""
    p = db.get(MunicipalProject, project_id)
    if not p:
        raise NotFound("Project not found")
    if p.approval_status != "PROPOSED":
        raise AppError("This proposal is not awaiting a decision", code="invalid_transition", status_code=409)
    now = _now()
    fr = db.scalar(select(ProjectFundRequest).where(ProjectFundRequest.project_id == p.id, ProjectFundRequest.kind == "INITIAL"))
    p.decided_by_id, p.decided_at, p.decision_note = user.id, now, (body.note or "").strip() or None
    if body.decision == "APPROVE":
        p.approval_status, p.sanctioned_budget = "APPROVED", body.sanctioned_amount
        if fr:
            fr.status, fr.approved_amount = "APPROVED", body.sanctioned_amount
        title = f"Approved: {p.name}"
        msg = f"Sanctioned Rs {body.sanctioned_amount:,.0f}" + (f" (requested Rs {p.estimated_cost:,.0f})" if p.estimated_cost and p.estimated_cost != body.sanctioned_amount else "") + "."
    elif body.decision == "RETURN":
        p.approval_status = "RETURNED"
        if fr:
            fr.status = "PENDING"
        title, msg = f"Changes requested: {p.name}", f"The Mayor's Office returned the proposal: {p.decision_note}"
    else:
        p.approval_status = "REJECTED"
        if fr:
            fr.status = "REJECTED"
        title, msg = f"Not approved: {p.name}", f"Reason: {p.decision_note}"
    if fr and body.decision != "RETURN":
        fr.decided_by_id, fr.decided_at, fr.decision_note = user.id, now, p.decision_note
    audit.record(db, f"project.{body.decision.lower()}", actor=user, entity_type="municipal_project", entity_id=p.id,
                 after=body.model_dump(mode="json"), request=request)
    recipients = [u for u in [db.get(User, p.proposed_by_id) if p.proposed_by_id else None] if u]
    if body.decision == "APPROVE":
        recipients += notif.users_with_role(db, R.DEPARTMENT_HEAD, p.department_id) + notif.users_with_role(db, R.COMMISSIONER)
    notif.notify(db, recipients, title, msg, link=f"/app/projects/{p.id}", entity_type="municipal_project", entity_id=p.id)
    db.commit()
    return get_project(p.id, db, user)


class FundRequestIn(BaseModel):
    amount: Decimal = Field(gt=0, le=10**12)
    purpose: str = Field(min_length=10, max_length=2000)


@router.post("/projects/{project_id}/fund-requests", status_code=201)
def request_funds(project_id: uuid.UUID, body: FundRequestIn, request: Request, db: DB, user: CurrentUser):
    """Ask the Mayor for additional funds on an approved project (for example, when spending would exceed the sanction)."""
    p = db.get(MunicipalProject, project_id)
    if not p or not _can_report_project(user, p):
        raise NotFound("Project not found")
    if p.status in ("COMPLETED", "CANCELLED"):
        raise AppError("Project is closed", code="project_closed", status_code=409)
    if db.scalar(select(ProjectFundRequest.id).where(ProjectFundRequest.project_id == p.id, ProjectFundRequest.status == "PENDING")):
        raise AppError("A fund request for this project is already awaiting a decision", code="conflict", status_code=409)
    fr = ProjectFundRequest(project_id=p.id, kind="ADDITIONAL", amount_requested=body.amount, purpose=body.purpose, status="PENDING",
                            requested_by_id=user.id, is_demo=False)
    db.add(fr)
    db.flush()
    audit.record(db, "project.fund_request", actor=user, entity_type="municipal_project", entity_id=p.id, after=body.model_dump(mode="json"), request=request)
    notif.notify(db, _mayors(db), f"Additional funds requested: {p.name}", f"{user.full_name} requests Rs {body.amount:,.0f}: {body.purpose[:160]}",
                 link=f"/app/projects/{p.id}", entity_type="municipal_project", entity_id=p.id)
    db.commit()
    return get_project(p.id, db, user)


class FundDecisionIn(BaseModel):
    approve: bool
    approved_amount: Decimal | None = Field(None, gt=0, le=10**12)
    note: str | None = Field(None, max_length=2000)

    @model_validator(mode="after")
    def _check(self):
        if self.approve and self.approved_amount is None:
            raise ValueError("Enter the amount to sanction")
        if not self.approve and len((self.note or "").strip()) < 5:
            raise ValueError("Give a reason")
        return self


@router.post("/projects/{project_id}/fund-requests/{request_id}/decision")
def decide_funds(project_id: uuid.UUID, request_id: uuid.UUID, body: FundDecisionIn, request: Request, db: DB, user: Approver):
    p = db.get(MunicipalProject, project_id)
    fr = db.get(ProjectFundRequest, request_id)
    if not p or not fr or fr.project_id != p.id:
        raise NotFound("Fund request not found")
    if fr.status != "PENDING" or fr.kind != "ADDITIONAL":
        raise AppError("This fund request is not awaiting a decision", code="invalid_transition", status_code=409)
    fr.decided_by_id, fr.decided_at, fr.decision_note = user.id, _now(), (body.note or "").strip() or None
    if body.approve:
        fr.status, fr.approved_amount = "APPROVED", body.approved_amount
        p.sanctioned_budget = (p.sanctioned_budget or Decimal(0)) + body.approved_amount
        title, msg = f"Additional funds sanctioned: {p.name}", f"Rs {body.approved_amount:,.0f} added. New sanction: Rs {p.sanctioned_budget:,.0f}."
    else:
        fr.status = "REJECTED"
        title, msg = f"Additional funds not approved: {p.name}", f"Reason: {fr.decision_note}"
    audit.record(db, "project.fund_decision", actor=user, entity_type="project_fund_request", entity_id=fr.id, after=body.model_dump(mode="json"), request=request)
    notif.notify(db, [u for u in [db.get(User, fr.requested_by_id) if fr.requested_by_id else None] if u], title, msg,
                 link=f"/app/projects/{p.id}", entity_type="municipal_project", entity_id=p.id)
    db.commit()
    return get_project(p.id, db, user)


@router.get("/project-approvals")
def approvals_inbox(db: DB, user: CurrentUser):
    """What is waiting for the Mayor: new proposals and additional-fund requests. Councillors see their own ward's items."""
    perms = user.permission_codes
    if not ({P.PROJECTS_APPROVE, P.PROJECTS_PROPOSE, P.COMPLAINT_READ_ALL} & set(perms)):
        raise Forbidden("Not allowed")
    ward_only = P.PROJECTS_APPROVE not in perms and P.COMPLAINT_READ_ALL not in perms
    pq = select(MunicipalProject).where(MunicipalProject.approval_status.in_(("PROPOSED", "RETURNED")))
    fq = (select(ProjectFundRequest, MunicipalProject).join(MunicipalProject, MunicipalProject.id == ProjectFundRequest.project_id)
          .where(ProjectFundRequest.status == "PENDING", ProjectFundRequest.kind == "ADDITIONAL"))
    if ward_only:
        pq = pq.where(MunicipalProject.ward_id == (user.ward_id or uuid.UUID(int=0)))
        fq = fq.where(MunicipalProject.ward_id == (user.ward_id or uuid.UUID(int=0)))
    proposals = db.scalars(pq.order_by(MunicipalProject.proposed_at)).unique().all()
    spent = _spent(db, [p.id for p in proposals])
    funds = db.execute(fq.order_by(ProjectFundRequest.created_at)).unique().all()
    fspent = _spent(db, [p.id for _, p in funds])
    return {
        "proposals": [_project(p, spent.get(p.id)) for p in proposals],
        "fund_requests": [{"id": str(f.id), "project": _project(p, fspent.get(p.id)), "amount_requested": float(f.amount_requested),
                           "purpose": f.purpose, "created_at": f.created_at, "is_demo": f.is_demo} for f, p in funds],
        "counts": {"proposals_awaiting": sum(1 for p in proposals if p.approval_status == "PROPOSED"),
                   "returned": sum(1 for p in proposals if p.approval_status == "RETURNED"), "fund_requests": len(funds),
                   "amount_requested": float(sum((p.estimated_cost or 0) for p in proposals if p.approval_status == "PROPOSED")
                                             + sum(f.amount_requested for f, _ in funds))},
    }

"""Complaint workflow automation.

- Auto-assignment: a routed complaint goes to an available field officer of its department.
  Candidates are active field officers who are ON_DUTY and below the department's open-job limit;
  officers covering the complaint's ward come first, then the lowest open workload, then whoever
  was assigned least recently. If nobody is available the complaint waits in the department queue
  and is assigned as soon as an officer comes on duty (or by the scheduled run).
- Deadlines: "start by" (a quarter of the category SLA, 2–24 hours, never after the SLA) and
  "resolve by" (the category SLA).
- Completion: the officer must upload an after-work photo. The complaint is done only when the
  complainant or the ward councillor confirms it; "not fixed" sends it back to the officer.
  Where the ward has no councillor, the Municipal Commissioner may confirm instead.
- Scheduled run (worker): assign waiting complaints, remind/re-assign officers who have not started,
  remind confirmers. Nothing is ever marked done automatically.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from fastapi import Request
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.core.errors import AppError, Forbidden, InvalidTransition, NotFound
from app.core.rbac import P, R
from app.models import Complaint, ComplaintAssignment, ComplaintStatusHistory, Department, Feedback, Role, User
from app.models import ComplaintStatus as S
from app.services import audit
from app.services import notifications as notif

DUTY_STATUSES = ("ON_DUTY", "OFF_DUTY", "ON_LEAVE")
# Statuses that count as an officer's open workload.
WORKLOAD_STATUSES = (S.ASSIGNED, S.IN_PROGRESS)
CONFIRM_REMINDER_HOURS = 24      # remind the confirmers every 24 h ...
CONFIRM_MAX_REMINDERS = 3        # ... at most three times, then alert the department head and Commissioner
REQUEST_CONFIRM_COOLDOWN_H = 6   # an officer may re-send the confirmation request at most every 6 h


def now() -> datetime:
    return datetime.now(UTC)


def _flags(c: Complaint) -> dict:
    return dict(c.workflow_flags or {})


def _set_flag(c: Complaint, **kv) -> None:
    f = _flags(c)
    f.update(kv)
    c.workflow_flags = f  # reassign so SQLAlchemy sees the JSONB change


def _history(db: Session, c: Complaint, to_status: str, actor: User | None, note: str, *, public: bool = True) -> None:
    db.add(ComplaintStatusHistory(complaint_id=c.id, from_status=c.status, to_status=to_status,
                                  changed_by_id=actor.id if actor else None, note=note, is_public=public))
    c.status = to_status


def start_window_hours(c: Complaint) -> float:
    sla = c.category.sla_hours if c.category else 72
    return min(max(sla * 0.25, 2.0), 24.0)


def start_deadline(c: Complaint, assigned_at: datetime) -> datetime:
    due = assigned_at + timedelta(hours=start_window_hours(c))
    return min(due, c.sla_due_at) if c.sla_due_at else due


# ------------------------------------------------------------------ officers & workload


def open_workload(db: Session, officer_ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
    if not officer_ids:
        return {}
    rows = db.execute(select(Complaint.current_assignee_id, func.count(Complaint.id))
                      .where(Complaint.current_assignee_id.in_(officer_ids), Complaint.status.in_(WORKLOAD_STATUSES))
                      .group_by(Complaint.current_assignee_id)).all()
    counts = {oid: 0 for oid in officer_ids}
    counts.update({r[0]: r[1] for r in rows})
    return counts


def department_officers(db: Session, department_id: uuid.UUID) -> list[User]:
    return list(db.scalars(select(User).join(Role).where(Role.code == R.FIELD_OFFICER, User.department_id == department_id,
                                                         User.is_active.is_(True)).order_by(User.full_name)).unique())


def officer_board(db: Session, department_id: uuid.UUID) -> list[dict]:
    """Availability and workload of a department's field officers (for heads and the assign panel)."""
    dept = db.get(Department, department_id)
    officers = department_officers(db, department_id)
    load = open_workload(db, [o.id for o in officers])
    cap = dept.max_open_per_officer if dept else 12
    return [{"id": o.id, "full_name": o.full_name, "designation": o.designation, "duty_status": o.duty_status,
             "duty_updated_at": o.duty_updated_at, "open_jobs": load.get(o.id, 0), "capacity": cap,
             "ward": {"id": o.ward.id, "number": o.ward.number, "name": o.ward.name} if o.ward else None,
             "available": o.duty_status == "ON_DUTY" and load.get(o.id, 0) < cap} for o in officers]


def pick_officer(db: Session, c: Complaint, *, exclude: set[uuid.UUID] | None = None) -> tuple[User | None, str]:
    """Choose the best available officer. Returns (officer, explanation)."""
    dept = c.department
    officers = [o for o in department_officers(db, c.department_id) if not exclude or o.id not in exclude]
    if not officers:
        return None, "the department has no active field officers"
    on_duty = [o for o in officers if o.duty_status == "ON_DUTY"]
    if not on_duty:
        return None, "no field officer of the department is on duty"
    load = open_workload(db, [o.id for o in on_duty])
    cap = dept.max_open_per_officer if dept else 12
    free = [o for o in on_duty if load[o.id] < cap]
    if not free:
        return None, f"every on-duty officer already has {cap} or more open jobs"
    last = dict(db.execute(select(ComplaintAssignment.assignee_id, func.max(ComplaintAssignment.created_at))
                           .where(ComplaintAssignment.assignee_id.in_([o.id for o in free]))
                           .group_by(ComplaintAssignment.assignee_id)).all())
    epoch = datetime(2000, 1, 1, tzinfo=UTC)
    free.sort(key=lambda o: (0 if (c.ward_id and o.ward_id == c.ward_id) else 1, load[o.id], last.get(o.id) or epoch, o.full_name))
    best = free[0]
    parts = ["on duty"]
    if c.ward_id and best.ward_id == c.ward_id:
        parts.append(f"covers Ward {c.ward.number}" if c.ward else "covers this ward")
    parts.append(f"{load[best.id]} open job{'s' if load[best.id] != 1 else ''}")
    if len(free) > 1:
        parts.append(f"best of {len(free)} available officers")
    return best, ", ".join(parts)


# ------------------------------------------------------------------ assignment


def create_assignment(db: Session, c: Complaint, officer: User, *, actor: User | None, method: str, reason: str | None,
                      note: str | None = None, due_at: datetime | None = None) -> ComplaintAssignment:
    for a in db.scalars(select(ComplaintAssignment).where(ComplaintAssignment.complaint_id == c.id, ComplaintAssignment.is_active.is_(True))):
        a.is_active, a.ended_at = False, now()
    t = now()
    a = ComplaintAssignment(complaint_id=c.id, assignee_id=officer.id, assigned_by_id=actor.id if actor else None,
                            department_id=c.department_id, note=note, due_at=due_at or c.sla_due_at, method=method, reason=reason)
    db.add(a)
    c.current_assignee_id = officer.id
    c.start_due_at = start_deadline(c, t)
    c.work_started_at = None
    if c.first_response_at is None:
        c.first_response_at = t
    f = _flags(c)
    for k in ("start_reminded_at", "no_officer_notified_at"):
        f.pop(k, None)
    c.workflow_flags = f
    return a


def _notify_assigned(db: Session, c: Complaint, officer: User, how: str) -> None:
    from app.services import whatsapp_bot
    notif.notify(db, [officer], f"New job: {c.reference_no}",
                 f"{c.title} — start by {c.start_due_at:%d %b %H:%M} UTC, resolve by {c.sla_due_at:%d %b %H:%M} UTC" if c.sla_due_at else c.title,
                 link=f"/app/complaints/{c.id}", entity_type="complaint", entity_id=c.id, whatsapp=False)
    whatsapp_bot.send_assignment(db, officer, c)  # job card with citizen, phone, location and a Start button
    if c.citizen:
        notif.notify(db, [c.citizen], f"Complaint {c.reference_no} assigned",
                     f"A field officer has been assigned{how}. Expected to be resolved by {c.sla_due_at:%d %b %Y}." if c.sla_due_at
                     else f"A field officer has been assigned{how}.",
                     link=f"/citizen/complaints/{c.id}", entity_type="complaint", entity_id=c.id)


def can_auto_assign(c: Complaint) -> bool:
    return (c.status in (S.SUBMITTED, S.REOPENED) and c.current_assignee_id is None and c.triaged_at is not None
            and c.category_id is not None and c.department_id is not None and c.authority == "MC"
            and c.department is not None and c.department.auto_assign and c.department.is_active)


def auto_assign(db: Session, c: Complaint, *, trigger: str, exclude: set[uuid.UUID] | None = None) -> User | None:
    """Assign to the best available officer. On failure the complaint waits and the head is told once."""
    if not can_auto_assign(c):
        return None
    officer, why = pick_officer(db, c, exclude=exclude)
    if officer is None:
        if not _flags(c).get("no_officer_notified_at"):
            _set_flag(c, no_officer_notified_at=now().isoformat(), no_officer_reason=why)
            db.add(ComplaintStatusHistory(complaint_id=c.id, from_status=c.status, to_status=c.status,
                                          note=f"Waiting for an available officer: {why}", is_public=False))
            heads = notif.users_with_role(db, R.DEPARTMENT_HEAD, c.department_id) or notif.users_with_role(db, R.COMMISSIONER)
            notif.notify(db, heads, f"No officer available for {c.reference_no}",
                         f"{c.title} — {why}. It will be assigned automatically when an officer is available, or assign it manually.",
                         link=f"/app/complaints/{c.id}", entity_type="complaint", entity_id=c.id)
        return None
    reason = f"Automatic ({trigger}): {why}"
    create_assignment(db, c, officer, actor=None, method="AUTO", reason=reason)
    _history(db, c, S.ASSIGNED, None, f"Assigned automatically to {officer.full_name} ({why}). Start by {c.start_due_at:%d %b %H:%M} UTC.")
    _set_flag(c, no_officer_notified_at=None, no_officer_reason=None)
    audit.record(db, "complaint.auto_assign", entity_type="complaint", entity_id=c.id,
                 after={"assignee_id": str(officer.id), "reason": reason})
    _notify_assigned(db, c, officer, " automatically")
    return officer


def assign_waiting(db: Session, department_id: uuid.UUID | None = None, limit: int = 200) -> int:
    """Assign complaints that are routed but still waiting for an officer, most urgent first."""
    q = (select(Complaint).join(Department, Complaint.department_id == Department.id)
         .where(Complaint.status.in_([S.SUBMITTED, S.REOPENED]), Complaint.current_assignee_id.is_(None),
                Complaint.triaged_at.is_not(None), Complaint.category_id.is_not(None), Complaint.authority == "MC",
                Department.auto_assign.is_(True), Department.is_active.is_(True)))
    if department_id:
        q = q.where(Complaint.department_id == department_id)
    prio = case({"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}, value=Complaint.priority, else_=4)
    n = 0
    for c in db.scalars(q.order_by(prio, Complaint.sla_due_at.asc().nulls_last()).limit(limit)).unique():
        if auto_assign(db, c, trigger="officer became available"):
            n += 1
    return n


# ------------------------------------------------------------------ duty status


def set_duty(db: Session, actor: User, officer_id: uuid.UUID, status: str, request: Request | None = None) -> User:
    if status not in DUTY_STATUSES:
        raise AppError("Unknown duty status", code="validation_error", status_code=422)
    officer = db.get(User, officer_id)
    if not officer or officer.role.code != R.FIELD_OFFICER:
        raise NotFound("Field officer not found")
    is_self = officer.id == actor.id
    manager = P.COMPLAINT_ASSIGN in actor.permission_codes and (
        P.COMPLAINT_READ_ALL in actor.permission_codes or actor.department_id == officer.department_id)
    if not (is_self or manager):
        raise Forbidden("You can change only your own duty status, or that of officers in your department")
    if is_self and not manager and status == "ON_LEAVE":
        raise Forbidden("Leave is recorded by your department head")
    before = officer.duty_status
    officer.duty_status, officer.duty_updated_at = status, now()
    audit.record(db, "officer.duty", actor=actor, entity_type="user", entity_id=officer.id,
                 before={"duty_status": before}, after={"duty_status": status}, request=request)
    db.flush()
    officer._duty_result = {"requeued": 0, "auto_assigned": 0}  # transient, reported to the caller
    if status != "ON_DUTY" and before == "ON_DUTY":
        officer._duty_result["requeued"] = _requeue_not_started(db, officer, status)
    if status == "ON_DUTY" and officer.department_id:
        officer._duty_result["auto_assigned"] = assign_waiting(db, officer.department_id)
    return officer


def _requeue_not_started(db: Session, officer: User, status: str) -> int:
    """Jobs the officer has not started go back to the pool; jobs in progress stay with them."""
    label = {"ON_LEAVE": "on leave", "DEACTIVATED": "no longer active"}.get(status, "off duty")
    in_progress = requeued = 0
    for c in db.scalars(select(Complaint).where(Complaint.current_assignee_id == officer.id,
                                                Complaint.status.in_(WORKLOAD_STATUSES))).unique():
        if c.status == S.IN_PROGRESS:
            in_progress += 1
            continue
        for a in db.scalars(select(ComplaintAssignment).where(ComplaintAssignment.complaint_id == c.id, ComplaintAssignment.is_active.is_(True))):
            a.is_active, a.ended_at = False, now()
        c.current_assignee_id, c.start_due_at = None, None
        _history(db, c, S.SUBMITTED, None, f"{officer.full_name} is {label}; returned to the queue for reassignment", public=False)
        db.flush()
        requeued += 1
        auto_assign(db, c, trigger=f"previous officer {label}", exclude={officer.id})
    if in_progress:
        notif.notify(db, notif.users_with_role(db, R.DEPARTMENT_HEAD, officer.department_id),
                     f"{officer.full_name} is {label} with {in_progress} job(s) in progress",
                     "Jobs already started stay with the officer. Reassign them if they cannot be finished.",
                     link="/app", entity_type="user", entity_id=officer.id)
    return requeued


# ------------------------------------------------------------------ completion confirmation


def confirmer_role(db: Session, user: User, c: Complaint) -> str | None:
    """Who may confirm completion: the complainant, the ward's councillor, or the Commissioner where the ward has none."""
    if P.COMPLAINT_CONFIRM not in user.permission_codes:
        return None
    if user.role.code == R.CITIZEN and c.citizen_id == user.id:
        return "CITIZEN"
    if user.role.code == R.COUNCILLOR and c.ward_id and user.ward_id == c.ward_id:
        return "COUNCILLOR"
    if user.role.code in (R.COMMISSIONER, R.SUPER_ADMIN) and not notif.ward_councillors(db, c.ward_id):
        return "COMMISSIONER"
    return None


def confirmers(db: Session, c: Complaint) -> list[User]:
    people = ([c.citizen] if c.citizen and c.citizen.is_active else []) + notif.ward_councillors(db, c.ward_id)
    return people or notif.users_with_role(db, R.COMMISSIONER)


def ask_for_confirmation(db: Session, c: Complaint, *, reminder: bool = False) -> None:
    from app.services import whatsapp_bot
    prefix = "Reminder: " if reminder else ""
    if c.citizen:
        notif.notify(db, [c.citizen], f"{prefix}Is it fixed? {c.reference_no}",
                     "The field officer has marked the work as done and uploaded a photo. Please confirm it is fixed, or tell us it is not.",
                     link=f"/citizen/complaints/{c.id}", entity_type="complaint", entity_id=c.id, whatsapp=False)
    others = [u for u in confirmers(db, c) if not c.citizen or u.id != c.citizen.id]
    notif.notify(db, others, f"{prefix}Please confirm completion: {c.reference_no}",
                 f"{c.title} — work reported done with photo proof. Confirm it is done, or send it back.",
                 link=f"/app/complaints/{c.id}", entity_type="complaint", entity_id=c.id, whatsapp=False)
    # On WhatsApp the same request comes with "Yes, it's fixed" / "No, not fixed" buttons.
    for u in ([c.citizen] if c.citizen else []) + others:
        whatsapp_bot.send_confirmation_prompt(db, u, c)


def request_confirmation(db: Session, actor: User, c: Complaint, request: Request | None = None) -> Complaint:
    if c.current_assignee_id != actor.id or P.COMPLAINT_PROGRESS not in actor.permission_codes:
        raise Forbidden("Only the assigned field officer can ask for confirmation")
    if c.status != S.PENDING_APPROVAL:
        raise InvalidTransition("Confirmation can be requested once the work is submitted as done")
    last = _flags(c).get("last_confirm_request_at")
    if last and now() - datetime.fromisoformat(last) < timedelta(hours=REQUEST_CONFIRM_COOLDOWN_H):
        raise AppError(f"A request was sent recently. You can ask again {REQUEST_CONFIRM_COOLDOWN_H} hours after the last one.",
                       code="too_soon", status_code=429)
    _set_flag(c, last_confirm_request_at=now().isoformat())
    ask_for_confirmation(db, c, reminder=True)
    db.add(ComplaintStatusHistory(complaint_id=c.id, from_status=c.status, to_status=c.status, changed_by_id=actor.id,
                                  note="Field officer asked for confirmation that the work is done", is_public=True))
    audit.record(db, "complaint.request_confirmation", actor=actor, entity_type="complaint", entity_id=c.id, request=request)
    return c


def confirm_completion(db: Session, actor: User, c: Complaint, *, done: bool, note: str | None, rating: int | None = None,
                       request: Request | None = None) -> Complaint:
    who = confirmer_role(db, actor, c)
    if who is None:
        raise Forbidden("Only the complainant or the ward councillor can confirm this work")
    if c.status != S.PENDING_APPROVAL:
        raise InvalidTransition("There is no completed work waiting for confirmation")
    label = {"CITIZEN": "Citizen", "COUNCILLOR": "Ward councillor", "COMMISSIONER": "Municipal Commissioner"}[who]
    t = now()
    if done:
        c.confirmed_at, c.confirmed_by_id, c.confirmation_method = t, actor.id, who
        # Resolution time is when the work was completed, not when someone got round to confirming it.
        c.resolved_at = c.confirm_requested_at or t
        if who == "CITIZEN":
            _history(db, c, S.CLOSED, actor, f"Citizen confirmed the work is done{': ' + note if note else ''}")
            c.closed_at = t
            if rating:
                existing = db.scalar(select(Feedback).where(Feedback.complaint_id == c.id))
                if existing:
                    db.delete(existing)
                    db.flush()
                db.add(Feedback(complaint_id=c.id, citizen_id=actor.id, rating=rating, satisfied=True, comment=note, is_demo=c.is_demo))
        else:
            _history(db, c, S.RESOLVED, actor, f"{label} confirmed the work is done{': ' + note if note else ''}")
            if c.citizen:
                notif.notify(db, [c.citizen], f"Complaint {c.reference_no} confirmed resolved",
                             f"The {label.lower()} confirmed the work is done. If it is not fixed, you can reopen it within 7 days.",
                             link=f"/citizen/complaints/{c.id}", entity_type="complaint", entity_id=c.id)
        notif.notify(db, [u for u in [c.current_assignee] if u], f"Work confirmed: {c.reference_no}", f"{label} confirmed the job is done.",
                     link=f"/app/complaints/{c.id}", entity_type="complaint", entity_id=c.id)
    else:
        if not note or len(note.strip()) < 5:
            raise AppError("Please say what is still wrong", code="validation_error", status_code=422)
        c.rework_count = (c.rework_count or 0) + 1
        c.confirm_requested_at = None
        _set_flag(c, confirm_reminders=0, last_confirm_reminder_at=None, confirm_escalated_at=None)
        _history(db, c, S.IN_PROGRESS, actor, f"{label} says it is not fixed: {note.strip()}")
        notif.notify(db, [u for u in [c.current_assignee] if u] + notif.users_with_role(db, R.DEPARTMENT_HEAD, c.department_id),
                     f"Not fixed — rework needed: {c.reference_no}", f"{label}: {note.strip()}",
                     link=f"/app/complaints/{c.id}", entity_type="complaint", entity_id=c.id)
    audit.record(db, "complaint.confirm" if done else "complaint.not_fixed", actor=actor, entity_type="complaint", entity_id=c.id,
                 after={"by": who, "status": c.status, "note": note}, request=request)
    return c


# ------------------------------------------------------------------ scheduled run


def run_workflow(db: Session, at: datetime | None = None) -> dict:
    t = at or now()
    assigned = assign_waiting(db)

    # Not started by the start deadline: remind once; after a second window, hand to another available officer once.
    reminded = reassigned = 0
    late = select(Complaint).where(Complaint.status == S.ASSIGNED, Complaint.start_due_at.is_not(None), Complaint.start_due_at < t)
    for c in db.scalars(late.limit(500)).unique():
        f = _flags(c)
        if not f.get("start_reminded_at"):
            _set_flag(c, start_reminded_at=t.isoformat())
            notif.notify(db, [u for u in [c.current_assignee] if u], f"Not started yet: {c.reference_no}",
                         f"Work was due to start by {c.start_due_at:%d %b %H:%M} UTC. Start now or tell your department head.",
                         link=f"/app/complaints/{c.id}", entity_type="complaint", entity_id=c.id)
            notif.notify(db, notif.users_with_role(db, R.DEPARTMENT_HEAD, c.department_id), f"Officer has not started {c.reference_no}",
                         f"{c.current_assignee.full_name if c.current_assignee else 'The officer'} has not started work.",
                         link=f"/app/complaints/{c.id}", entity_type="complaint", entity_id=c.id)
            db.add(ComplaintStatusHistory(complaint_id=c.id, from_status=c.status, to_status=c.status,
                                          note="Start deadline missed; officer and department head reminded", is_public=False))
            reminded += 1
            continue
        window = timedelta(hours=start_window_hours(c))
        if f.get("auto_reassigned") or not c.department or not c.department.auto_assign or c.start_due_at + window > t:
            continue
        previous = c.current_assignee
        alt, why = pick_officer(db, c, exclude={previous.id} if previous else None)
        if alt is None:
            continue
        create_assignment(db, c, alt, actor=None, method="AUTO", reason=f"Automatic (previous officer did not start in time): {why}")
        _set_flag(c, auto_reassigned=True)
        db.add(ComplaintStatusHistory(complaint_id=c.id, from_status=c.status, to_status=c.status,
                                      note=f"Not started in time — reassigned automatically to {alt.full_name} ({why})", is_public=True))
        audit.record(db, "complaint.auto_reassign", entity_type="complaint", entity_id=c.id,
                     after={"from": str(previous.id) if previous else None, "to": str(alt.id)})
        _notify_assigned(db, c, alt, " to a different officer")
        if previous:
            notif.notify(db, [previous], f"{c.reference_no} reassigned", "It was not started in time and has been given to another officer.",
                         link="/app", entity_type="complaint", entity_id=c.id)
        reassigned += 1

    # Waiting for confirmation: remind every 24 h, up to three times, then alert the head and Commissioner. Never auto-close.
    confirm_reminders = confirm_alerts = 0
    waiting = select(Complaint).where(Complaint.status == S.PENDING_APPROVAL, Complaint.confirm_requested_at.is_not(None))
    for c in db.scalars(waiting.limit(1000)).unique():
        f = _flags(c)
        last = f.get("last_confirm_reminder_at") or f.get("last_confirm_request_at")
        last_t = datetime.fromisoformat(last) if last else c.confirm_requested_at
        count = int(f.get("confirm_reminders") or 0)
        if count < CONFIRM_MAX_REMINDERS and t - max(last_t, c.confirm_requested_at) >= timedelta(hours=CONFIRM_REMINDER_HOURS):
            ask_for_confirmation(db, c, reminder=True)
            _set_flag(c, confirm_reminders=count + 1, last_confirm_reminder_at=t.isoformat())
            confirm_reminders += 1
        elif count >= CONFIRM_MAX_REMINDERS and not f.get("confirm_escalated_at") \
                and t - c.confirm_requested_at >= timedelta(hours=CONFIRM_REMINDER_HOURS * (CONFIRM_MAX_REMINDERS + 1)):
            _set_flag(c, confirm_escalated_at=t.isoformat())
            notif.notify(db, notif.users_with_role(db, R.DEPARTMENT_HEAD, c.department_id) + notif.users_with_role(db, R.COMMISSIONER),
                         f"No confirmation for {c.reference_no}",
                         f"Work was reported done {c.confirm_requested_at:%d %b} but neither the citizen nor the councillor has confirmed it. "
                         "Follow up; it stays open until confirmed.",
                         link=f"/app/complaints/{c.id}", entity_type="complaint", entity_id=c.id)
            db.add(ComplaintStatusHistory(complaint_id=c.id, from_status=c.status, to_status=c.status,
                                          note="No confirmation after repeated reminders; department head and Commissioner alerted",
                                          is_public=False))
            confirm_alerts += 1
    return {"auto_assigned": assigned, "start_reminders": reminded, "auto_reassigned": reassigned,
            "confirm_reminders": confirm_reminders, "confirm_alerts": confirm_alerts}

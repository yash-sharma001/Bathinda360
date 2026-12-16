"""SLA escalation, auto-close and workflow automation. Run periodically by the worker; also callable from the admin API."""

import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.rbac import R
from app.models import Complaint, ComplaintStatusHistory, EscalationRule, SystemSetting
from app.models import ComplaintStatus as S
from app.services import audit, workflow
from app.services import notifications as notif

log = logging.getLogger("bathinda360.escalation")


def run_escalations(db: Session, now: datetime | None = None) -> dict:
    now = now or datetime.now(UTC)
    rules = list(db.scalars(select(EscalationRule).where(EscalationRule.is_active.is_(True)).order_by(EscalationRule.level)))
    escalated = 0
    for rule in rules:
        threshold = now - timedelta(hours=rule.hours_after_sla)
        q = select(Complaint).where(
            # Work awaiting confirmation is chased by confirmation reminders instead (services/workflow.py).
            Complaint.status.in_([s for s in S.OPEN if s != S.PENDING_APPROVAL]),
            Complaint.sla_due_at.is_not(None),
            Complaint.sla_due_at < threshold,
            Complaint.escalation_level < rule.level,
        )
        if rule.priority:
            q = q.where(Complaint.priority == rule.priority)
        if rule.department_id:
            q = q.where(Complaint.department_id == rule.department_id)
        if rule.category_id:
            q = q.where(Complaint.category_id == rule.category_id)
        for c in db.scalars(q.limit(500)).unique():
            c.escalation_level = rule.level
            c.last_escalated_at = now
            recipients = notif.users_with_role(db, rule.escalate_to_role,
                                               c.department_id if rule.escalate_to_role == R.DEPARTMENT_HEAD else None)
            notif.notify(db, recipients, f"Escalation L{rule.level}: {c.reference_no} is overdue",
                         f"{c.title} — SLA due {c.sla_due_at:%d %b %H:%M} UTC", link=f"/app/complaints/{c.id}",
                         entity_type="complaint", entity_id=c.id)
            db.add(ComplaintStatusHistory(complaint_id=c.id, from_status=c.status, to_status=c.status, note=f"Escalated: {rule.name}",
                                          is_public=False))
            audit.record(db, "complaint.escalate", entity_type="complaint", entity_id=c.id, after={"level": rule.level, "rule": rule.name})
            escalated += 1

    setting = db.get(SystemSetting, "auto_close_days")
    days = int(setting.value.get("value", 7)) if setting else 7
    closed = 0
    for c in db.scalars(select(Complaint).where(Complaint.status == S.RESOLVED, Complaint.resolved_at < now - timedelta(days=days))).unique():
        db.add(ComplaintStatusHistory(complaint_id=c.id, from_status=c.status, to_status=S.CLOSED,
                                      note=f"Auto-closed: no feedback within {days} days"))
        c.status, c.closed_at = S.CLOSED, now
        closed += 1
    return {"escalated": escalated, "auto_closed": closed, **workflow.run_workflow(db, now), "ran_at": now.isoformat()}

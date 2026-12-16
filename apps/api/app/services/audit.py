import ipaddress
from typing import Any

from fastapi import Request
from sqlalchemy.orm import Session

from app.models import AuditLog, User


def _safe_ip(ip: str | None) -> str | None:
    if not ip:
        return None
    try:
        ipaddress.ip_address(ip)
        return ip
    except ValueError:
        return None


def record(
    db: Session,
    action: str,
    *,
    actor: User | None = None,
    entity_type: str | None = None,
    entity_id: Any = None,
    before: dict | None = None,
    after: dict | None = None,
    request: Request | None = None,
) -> AuditLog:
    """Append an audit entry to the current transaction (caller commits)."""
    entry = AuditLog(
        actor_id=actor.id if actor else None,
        actor_role=actor.role.code if actor else None,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id) if entity_id is not None else None,
        before=before,
        after=after,
    )
    if request is not None:
        entry.ip_address = _safe_ip(request.client.host if request.client else None)
        entry.user_agent = (request.headers.get("user-agent") or "")[:300]
        entry.request_id = getattr(request.state, "request_id", None)
    db.add(entry)
    return entry

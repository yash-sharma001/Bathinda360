import uuid
from collections.abc import Callable
from typing import Annotated

import jwt
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import Forbidden, Unauthorized
from app.core.security import decode_token
from app.models import User

bearer = HTTPBearer(auto_error=False)

DB = Annotated[Session, Depends(get_db)]


def get_current_user(
    request: Request,
    db: DB,
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> User:
    if not creds:
        raise Unauthorized("Authentication required")
    try:
        payload = decode_token(creds.credentials, "access")
        user_id = uuid.UUID(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise Unauthorized("Invalid or expired token")
    user = db.get(User, user_id)
    if not user or not user.is_active:
        raise Unauthorized("Account not active")
    request.state.user = user
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def get_optional_user(
    request: Request,
    db: DB,
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> User | None:
    """The signed-in user if a valid token was sent, otherwise None (for endpoints open to the public)."""
    if not creds:
        return None
    try:
        return get_current_user(request, db, creds)
    except Unauthorized:
        return None


OptionalUser = Annotated[User | None, Depends(get_optional_user)]


def require(*perms: str, any_of: bool = False) -> Callable[..., User]:
    """Dependency enforcing that the user holds all (or any) of the given permissions."""

    def checker(user: CurrentUser) -> User:
        held = user.permission_codes
        ok = any(p in held for p in perms) if any_of else all(p in held for p in perms)
        if not ok:
            raise Forbidden("You do not have permission to perform this action", details={"required": list(perms)})
        return user

    return checker


def client_meta(request: Request) -> dict:
    ip = request.client.host if request.client else None
    return {
        "ip_address": ip,
        "user_agent": (request.headers.get("user-agent") or "")[:300],
        "request_id": getattr(request.state, "request_id", None),
    }

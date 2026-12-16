import secrets
import uuid
from datetime import UTC, datetime, timedelta

import bcrypt
import jwt

from app.core.config import get_settings

BCRYPT_ROUNDS = 12


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8")[:72], bcrypt.gensalt(BCRYPT_ROUNDS)).decode()


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8")[:72], password_hash.encode())
    except ValueError:
        return False


def _encode(payload: dict) -> str:
    s = get_settings()
    return jwt.encode(payload, s.effective_jwt_secret(), algorithm=s.jwt_algorithm)


def create_access_token(user_id: uuid.UUID, role: str) -> str:
    s = get_settings()
    now = datetime.now(UTC)
    return _encode(
        {
            "sub": str(user_id),
            "role": role,
            "type": "access",
            "iat": now,
            "exp": now + timedelta(minutes=s.access_token_minutes),
        }
    )


def create_refresh_token(user_id: uuid.UUID) -> tuple[str, str, datetime]:
    s = get_settings()
    now = datetime.now(UTC)
    jti = secrets.token_hex(16)
    exp = now + timedelta(days=s.refresh_token_days)
    token = _encode({"sub": str(user_id), "type": "refresh", "jti": jti, "iat": now, "exp": exp})
    return token, jti, exp


def decode_token(token: str, expected_type: str) -> dict:
    s = get_settings()
    payload = jwt.decode(token, s.effective_jwt_secret(), algorithms=[s.jwt_algorithm])
    if payload.get("type") != expected_type:
        raise jwt.InvalidTokenError("wrong token type")
    return payload

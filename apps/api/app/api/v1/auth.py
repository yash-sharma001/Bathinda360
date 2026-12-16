import hashlib
import hmac
import secrets
import uuid
from datetime import UTC, datetime, timedelta

import jwt
from fastapi import APIRouter, Request
from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.deps import DB, CurrentUser
from app.core.errors import AppError, Conflict, Forbidden, Unauthorized
from app.core.ratelimit import limiter
from app.core.rbac import R
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.models import CitizenProfile, OtpChallenge, RefreshToken, Role, User
from app.schemas.auth import LoginIn, MeOut, OtpRequestIn, OtpVerifyIn, RefreshIn, RegisterIn, TokenOut, UpdateMeIn
from app.services import audit

router = APIRouter(prefix="/auth", tags=["auth"])
settings = get_settings()

# Each role signs in through its own page. The server checks the account's role against the page used,
# so a citizen cannot use the Mayor's sign-in and staff cannot use the citizen OTP flow.
PORTAL_ROLES: dict[str, set[str]] = {
    "citizen": {R.CITIZEN},
    "mayor": {R.MAYOR},
    "commissioner": {R.COMMISSIONER},
    "department": {R.DEPARTMENT_HEAD},
    "field": {R.FIELD_OFFICER},
    "councillor": {R.COUNCILLOR},
    "auditor": {R.AUDITOR},
    "admin": {R.SUPER_ADMIN},
}
PORTAL_FOR_ROLE = {role: portal for portal, roles in PORTAL_ROLES.items() for role in roles}

OTP_TTL_MINUTES = 5
OTP_MAX_ATTEMPTS = 5

MAX_FAILED = 5
LOCK_MINUTES = 15
CONSENT_VERSION = "2026-12-v1"


def _issue(db, user: User) -> TokenOut:
    access = create_access_token(user.id, user.role.code)
    refresh, jti, exp = create_refresh_token(user.id)
    db.add(RefreshToken(user_id=user.id, jti=jti, expires_at=exp))
    return TokenOut(access_token=access, refresh_token=refresh, expires_in=settings.access_token_minutes * 60)


def me_out(user: User) -> MeOut:
    return MeOut.model_validate(
        {
            **{k: getattr(user, k) for k in ("id", "email", "full_name", "phone", "designation", "preferred_language", "is_demo")},
            "role": {"id": user.role.id, "code": user.role.code, "name": user.role.name},
            "department": user.department,
            "ward": user.ward,
            "permissions": sorted(user.permission_codes),
            "duty_status": user.duty_status,
        }
    )


@router.post("/login", response_model=TokenOut)
@limiter.limit(settings.rate_limit_auth)
def login(request: Request, body: LoginIn, db: DB):
    user = db.scalar(select(User).where(func.lower(User.email) == body.email.lower()))
    now = datetime.now(UTC)
    if user and user.locked_until and user.locked_until > now:
        raise Unauthorized("Account temporarily locked after repeated failed attempts. Try again later.")
    if not user or not user.is_active or not verify_password(body.password, user.password_hash):
        if user:
            user.failed_login_count += 1
            if user.failed_login_count >= MAX_FAILED:
                user.locked_until = now + timedelta(minutes=LOCK_MINUTES)
                user.failed_login_count = 0
            audit.record(db, "auth.login_failed", actor=user, entity_type="user", entity_id=user.id, request=request)
            db.commit()
        raise Unauthorized("Invalid email or password")
    if body.portal and user.role.code not in PORTAL_ROLES[body.portal]:
        # Checked only after the password is verified, so this reveals nothing to someone guessing accounts.
        audit.record(db, "auth.login_wrong_portal", actor=user, entity_type="user", entity_id=user.id, request=request,
                     after={"portal": body.portal})
        db.commit()
        raise Forbidden(f"This account is a {user.role.name} account. Please use the {PORTAL_FOR_ROLE.get(user.role.code, 'correct')} sign-in page.",
                        code="wrong_portal", details={"portal": PORTAL_FOR_ROLE.get(user.role.code)})
    user.failed_login_count = 0
    user.locked_until = None
    user.last_login_at = now
    tokens = _issue(db, user)
    audit.record(db, "auth.login", actor=user, entity_type="user", entity_id=user.id, request=request)
    db.commit()
    return tokens


def _norm_phone(phone: str) -> str:
    digits = phone.lstrip("+")
    return digits[-10:]  # Indian mobile numbers: compare on the last 10 digits


def _otp_hash(phone: str, code: str) -> str:
    return hmac.new(settings.effective_jwt_secret().encode(), f"{phone}:{code}".encode(), hashlib.sha256).hexdigest()


def _citizen_by_phone(db, phone: str) -> User | None:
    return db.scalar(select(User).join(Role).where(Role.code == R.CITIZEN, User.is_active,
                                                   func.right(User.phone, 10) == phone).order_by(User.created_at))


@router.post("/otp/request")
@limiter.limit(settings.rate_limit_auth)
def otp_request(request: Request, body: OtpRequestIn, db: DB):
    """Citizen sign-in code. In DEMO mode no SMS is sent: the code is returned in the response and labelled as such."""
    phone = _norm_phone(body.phone)
    if not settings.demo_mode:
        # No SMS gateway is integrated yet. Refuse rather than pretend a code was sent.
        raise AppError("Sign-in by SMS code is not available yet: no SMS gateway is integrated.", code="otp_unavailable", status_code=503)
    code = f"{secrets.randbelow(10**6):06d}"
    now = datetime.now(UTC)
    for old in db.scalars(select(OtpChallenge).where(OtpChallenge.phone == phone, OtpChallenge.consumed_at.is_(None))):
        old.consumed_at = now  # only the latest code is valid
    db.add(OtpChallenge(phone=phone, code_hash=_otp_hash(phone, code), expires_at=now + timedelta(minutes=OTP_TTL_MINUTES),
                        channel="DEMO"))
    audit.record(db, "auth.otp_requested", entity_type="otp", entity_id=None, request=request, after={"phone_last4": phone[-4:]})
    db.commit()
    # Never pretend an SMS went out: in DEMO mode the code is returned for display and flagged as such.
    return {"sent": False, "channel": "DEMO", "expires_in": OTP_TTL_MINUTES * 60, "demo_code": code,
            "message": "DEMO MODE — no SMS was sent. Use the code shown on screen."}


@router.post("/otp/verify", response_model=TokenOut)
@limiter.limit(settings.rate_limit_auth)
def otp_verify(request: Request, body: OtpVerifyIn, db: DB):
    phone = _norm_phone(body.phone)
    now = datetime.now(UTC)
    ch = db.scalar(select(OtpChallenge).where(OtpChallenge.phone == phone, OtpChallenge.consumed_at.is_(None))
                   .order_by(OtpChallenge.created_at.desc()))
    if not ch or ch.expires_at < now or ch.attempts >= OTP_MAX_ATTEMPTS:
        raise Unauthorized("The code has expired or is invalid. Request a new code.")
    ch.attempts += 1
    if not hmac.compare_digest(ch.code_hash, _otp_hash(phone, body.code)):
        db.commit()
        raise Unauthorized("Incorrect code")
    ch.consumed_at = now
    user = _citizen_by_phone(db, phone)
    if not user:
        db.commit()
        raise Unauthorized("No citizen account uses this mobile number. Please create an account first.")
    user.last_login_at = now
    tokens = _issue(db, user)
    audit.record(db, "auth.login", actor=user, entity_type="user", entity_id=user.id, request=request, after={"method": "otp"})
    db.commit()
    return tokens


@router.post("/refresh", response_model=TokenOut)
@limiter.limit("30/minute")
def refresh(request: Request, body: RefreshIn, db: DB):
    try:
        payload = decode_token(body.refresh_token, "refresh")
    except jwt.PyJWTError:
        raise Unauthorized("Invalid refresh token")
    rt = db.scalar(select(RefreshToken).where(RefreshToken.jti == payload.get("jti")))
    now = datetime.now(UTC)
    if not rt or rt.revoked_at or rt.expires_at < now:
        # Reuse of a revoked token indicates theft: revoke every session for that user.
        if rt and rt.revoked_at:
            for t in db.scalars(select(RefreshToken).where(RefreshToken.user_id == rt.user_id, RefreshToken.revoked_at.is_(None))):
                t.revoked_at = now
            db.commit()
        raise Unauthorized("Refresh token expired or revoked")
    user = db.get(User, uuid.UUID(payload["sub"]))
    if not user or not user.is_active:
        raise Unauthorized("Account not active")
    rt.revoked_at = now  # rotation
    tokens = _issue(db, user)
    db.commit()
    return tokens


@router.post("/logout", status_code=204)
def logout(body: RefreshIn, db: DB):
    try:
        payload = decode_token(body.refresh_token, "refresh")
    except jwt.PyJWTError:
        return None
    rt = db.scalar(select(RefreshToken).where(RefreshToken.jti == payload.get("jti")))
    if rt and not rt.revoked_at:
        rt.revoked_at = datetime.now(UTC)
        db.commit()
    return None


@router.post("/register", response_model=TokenOut, status_code=201)
@limiter.limit("5/minute")
def register(request: Request, body: RegisterIn, db: DB):
    if db.scalar(select(User.id).where(func.lower(User.email) == body.email.lower())):
        raise Conflict("An account with this email already exists")
    role = db.scalar(select(Role).where(Role.code == R.CITIZEN))
    user = User(
        email=body.email.lower(),
        phone=body.phone,
        full_name=body.full_name.strip(),
        password_hash=hash_password(body.password),
        role_id=role.id,
        ward_id=body.ward_id,
        preferred_language=body.preferred_language,
    )
    db.add(user)
    db.flush()
    db.add(
        CitizenProfile(
            user_id=user.id,
            ward_id=body.ward_id,
            address_line=body.address_line,
            consent_version=CONSENT_VERSION,
            consent_at=datetime.now(UTC),
            notification_preferences={"in_app": True, "email": False, "sms": False, "whatsapp": False},
        )
    )
    db.refresh(user)
    tokens = _issue(db, user)
    audit.record(db, "auth.register", actor=user, entity_type="user", entity_id=user.id, request=request)
    db.commit()
    return tokens


@router.get("/me", response_model=MeOut)
def me(user: CurrentUser):
    return me_out(user)


@router.patch("/me", response_model=MeOut)
def update_me(body: UpdateMeIn, user: CurrentUser, db: DB, request: Request):
    changes = body.model_dump(exclude_unset=True)
    for k, v in changes.items():
        setattr(user, k, v)
    audit.record(db, "user.update_self", actor=user, entity_type="user", entity_id=user.id, after=changes, request=request)
    db.commit()
    db.refresh(user)
    return me_out(user)

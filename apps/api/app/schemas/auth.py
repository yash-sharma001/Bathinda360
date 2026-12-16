import uuid

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.schemas.common import ORM, CodeRef, WardRef


PORTAL_PATTERN = r"^(citizen|mayor|commissioner|department|field|councillor|auditor|admin)$"


class LoginIn(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=128)
    portal: str | None = Field(None, pattern=PORTAL_PATTERN, description="Role-specific sign-in page; the account's role must match it")


class OtpRequestIn(BaseModel):
    phone: str = Field(pattern=r"^\+?[0-9]{10,13}$")


class OtpVerifyIn(BaseModel):
    phone: str = Field(pattern=r"^\+?[0-9]{10,13}$")
    code: str = Field(pattern=r"^[0-9]{6}$")


class RefreshIn(BaseModel):
    refresh_token: str


class TokenOut(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class RegisterIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)
    email: EmailStr
    phone: str | None = Field(None, pattern=r"^\+?[0-9]{10,13}$")
    password: str = Field(min_length=8, max_length=128)
    ward_id: uuid.UUID | None = None
    address_line: str | None = Field(None, max_length=255)
    preferred_language: str = Field("en", pattern=r"^(en|pa|hi)$")
    consent: bool = Field(description="Consent to processing of personal data for grievance redressal")

    @field_validator("password")
    @classmethod
    def strong(cls, v: str) -> str:
        if not any(c.isdigit() for c in v) or not any(c.isalpha() for c in v):
            raise ValueError("Password must contain letters and numbers")
        return v

    @field_validator("consent")
    @classmethod
    def must_consent(cls, v: bool) -> bool:
        if not v:
            raise ValueError("Consent is required to register")
        return v


class MeOut(ORM):
    id: uuid.UUID
    email: str
    full_name: str
    phone: str | None
    designation: str | None
    preferred_language: str
    is_demo: bool
    role: CodeRef
    department: CodeRef | None
    ward: WardRef | None
    permissions: list[str]
    duty_status: str


class UpdateMeIn(BaseModel):
    full_name: str | None = Field(None, min_length=2, max_length=150)
    phone: str | None = Field(None, pattern=r"^\+?[0-9]{10,13}$")
    preferred_language: str | None = Field(None, pattern=r"^(en|pa|hi)$")

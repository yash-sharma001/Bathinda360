"""Application settings. All secrets come from the environment; nothing is hardcoded."""

from functools import lru_cache
from typing import Annotated, Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Bathinda 360"
    environment: Literal["development", "test", "staging", "production"] = "development"
    demo_mode: bool = True  # Shows DEMO DATA banners; enables simulated GPS & demo OTP.
    api_prefix: str = "/api/v1"

    database_url: str = "postgresql+psycopg://bathinda360:bathinda360@localhost:5432/bathinda360"

    # Security — JWT_SECRET must be supplied via environment outside development.
    jwt_secret: str = Field(default="", repr=False)
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 30
    refresh_token_days: int = 7
    # "http://localhost" is the origin of the Android app (Capacitor WebView, androidScheme "http").
    cors_origins: Annotated[list[str], NoDecode] = ["http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:8080", "http://localhost"]
    rate_limit_default: str = "300/minute"
    rate_limit_auth: str = "10/minute"
    redis_url: str | None = None

    # Uploads
    upload_dir: str = "/data/uploads"
    upload_max_bytes: int = 5 * 1024 * 1024
    upload_allowed_mime: Annotated[list[str], NoDecode] = ["image/jpeg", "image/png", "image/webp"]

    # AI providers — "none" means deterministic rule-based classifier only.
    llm_provider: Literal["none", "anthropic", "openai_compatible"] = "none"
    llm_model: str = ""
    llm_base_url: str | None = None
    llm_api_key: str = Field(default="", repr=False)
    llm_timeout_seconds: float = 20.0
    # Agent loops (tool calls + retrieval) take longer than a single classification call.
    llm_agent_timeout_seconds: float = 90.0
    llm_effort: Literal["low", "medium", "high"] = "medium"
    # Anthropic server-side refusal fallback (beta). Only applies to the first-party Claude API.
    llm_fallbacks: bool = True
    # Retrieval-augmented answers. Without an embedding provider, retrieval is full-text (lexical) only.
    embedding_provider: Literal["none", "voyage", "openai_compatible"] = "none"
    embedding_model: str = ""
    embedding_api_key: str = Field(default="", repr=False)
    embedding_base_url: str | None = None
    rag_top_k: int = 6
    # Let anyone (signed in or not) ask the help assistant from the public Info Center.
    ai_help_public: bool = True
    vision_provider: Literal["none", "anthropic", "openai_compatible"] = "none"

    # Notifications — external channels are disabled (demo) unless configured.
    email_adapter: Literal["disabled", "smtp"] = "disabled"
    sms_adapter: Literal["disabled", "gateway"] = "disabled"
    # WhatsApp: "demo" keeps every message inside the app (WhatsApp simulator) and sends nothing;
    # "cloud" uses Meta's WhatsApp Business Cloud API with the credentials below; "off" disables the channel.
    whatsapp_mode: Literal["off", "demo", "cloud"] = "demo"
    whatsapp_access_token: str = Field(default="", repr=False)
    whatsapp_phone_number_id: str = ""
    whatsapp_app_secret: str = Field(default="", repr=False)
    whatsapp_verify_token: str = Field(default="", repr=False)
    whatsapp_graph_version: str = "v21.0"
    # Business-initiated messages outside WhatsApp's 24-hour window must use a pre-approved template.
    whatsapp_update_template: str = ""
    whatsapp_template_language: str = "en"
    # Public address used in links inside WhatsApp messages, e.g. https://bathinda360.example.
    public_base_url: str = ""

    # SLA / escalation worker
    escalation_interval_seconds: int = 300

    # Transparency: suppress aggregates below this count to protect privacy.
    transparency_min_count: int = 3

    @field_validator("database_url", mode="before")
    @classmethod
    def _psycopg_driver(cls, v):
        # Hosting providers (Render, Heroku-style) hand out postgres:// or postgresql:// URLs;
        # SQLAlchemy needs the psycopg (v3) driver named explicitly.
        if isinstance(v, str):
            for prefix in ("postgres://", "postgresql://"):
                if v.startswith(prefix):
                    return "postgresql+psycopg://" + v[len(prefix):]
        return v

    @field_validator("cors_origins", "upload_allowed_mime", mode="before")
    @classmethod
    def _split_csv(cls, v):
        if isinstance(v, str):
            return [s.strip() for s in v.split(",") if s.strip()]
        return v

    def effective_jwt_secret(self) -> str:
        if self.jwt_secret:
            if self.environment not in ("development", "test") and len(self.jwt_secret) < 32:
                raise RuntimeError("JWT_SECRET must be at least 32 characters outside development")
            return self.jwt_secret
        if self.environment in ("development", "test"):
            # Development-only fallback; never used in staging/production.
            return "dev-only-insecure-secret-change-me-0123456789abcdef"
        raise RuntimeError("JWT_SECRET must be set outside development")


@lru_cache
def get_settings() -> Settings:
    return Settings()

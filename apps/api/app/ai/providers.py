"""Configurable LLM / vision providers. Nothing here is required for the platform to work:
with LLM_PROVIDER=none every AI feature uses deterministic fallbacks.

Personal data minimisation: only complaint title/description (and optionally an image) are
sent to a provider — never names, phone numbers, emails or addresses of citizens.
"""

import base64
import json
import logging
import re

import httpx

from app.core.config import get_settings

log = logging.getLogger("bathinda360.ai")

DEFAULT_ANTHROPIC_MODEL = "claude-opus-5-5"

_PII_PATTERNS = [
    (re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.]+\b"), "[email]"),
    (re.compile(r"(?<!\d)(?:\+?91[\s-]?)?[6-9]\d{9}(?!\d)"), "[phone]"),
    (re.compile(r"\b\d{4}\s?\d{4}\s?\d{4}\b"), "[id-number]"),  # Aadhaar-like
]


def redact_pii(text: str) -> str:
    for pattern, repl in _PII_PATTERNS:
        text = pattern.sub(repl, text)
    return text


class ProviderError(Exception):
    pass


def llm_enabled() -> bool:
    s = get_settings()
    return s.llm_provider != "none" and bool(s.llm_api_key)


def _model() -> str:
    s = get_settings()
    if s.llm_model:
        return s.llm_model
    if s.llm_provider == "anthropic":
        return DEFAULT_ANTHROPIC_MODEL
    raise ProviderError("LLM_MODEL must be set for openai_compatible provider")


def complete_json(system: str, user_text: str, schema: dict, *, image: tuple[bytes, str] | None = None) -> tuple[dict, str]:
    """Return (parsed_json, model_id). Raises ProviderError on any failure."""
    s = get_settings()
    if not llm_enabled():
        raise ProviderError("LLM provider not configured")
    if s.llm_provider == "anthropic":
        return _anthropic_json(system, user_text, schema, image), _model()
    if s.llm_provider == "openai_compatible":
        return _openai_compatible_json(system, user_text, schema, image), _model()
    raise ProviderError(f"Unknown provider {s.llm_provider}")


def _anthropic_json(system: str, user_text: str, schema: dict, image: tuple[bytes, str] | None) -> dict:
    import anthropic  # imported lazily so the SDK is only needed when configured

    s = get_settings()
    client = anthropic.Anthropic(api_key=s.llm_api_key, timeout=s.llm_timeout_seconds, max_retries=1)
    content: list[dict] = []
    if image:
        data, mime = image
        content.append({"type": "image", "source": {"type": "base64", "media_type": mime, "data": base64.standard_b64encode(data).decode()}})
    content.append({"type": "text", "text": user_text})
    try:
        response = client.messages.create(
            model=_model(),
            max_tokens=2048,
            system=system,
            messages=[{"role": "user", "content": content}],
            output_config={"effort": "low", "format": {"type": "json_schema", "schema": schema}},
        )
    except anthropic.APIConnectionError as e:
        raise ProviderError(f"connection error: {e.__class__.__name__}") from e
    except anthropic.RateLimitError as e:
        raise ProviderError("rate limited") from e
    except anthropic.APIStatusError as e:
        raise ProviderError(f"API error {e.status_code}") from e
    if response.stop_reason == "refusal":
        raise ProviderError("model declined the request")
    if response.stop_reason == "max_tokens":
        raise ProviderError("response truncated")
    text = next((b.text for b in response.content if b.type == "text"), None)
    if not text:
        raise ProviderError("empty response")
    try:
        return json.loads(text)
    except json.JSONDecodeError as e:
        raise ProviderError("invalid JSON from model") from e


def _openai_compatible_json(system: str, user_text: str, schema: dict, image: tuple[bytes, str] | None) -> dict:
    s = get_settings()
    if not s.llm_base_url:
        raise ProviderError("LLM_BASE_URL required for openai_compatible provider")
    user_content: list[dict] | str = user_text
    if image:
        data, mime = image
        user_content = [
            {"type": "text", "text": user_text},
            {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{base64.b64encode(data).decode()}"}},
        ]
    payload = {
        "model": _model(),
        "messages": [
            {"role": "system", "content": system + "\nRespond ONLY with JSON matching this schema: " + json.dumps(schema)},
            {"role": "user", "content": user_content},
        ],
        "response_format": {"type": "json_object"},
        "temperature": 0,
    }
    try:
        r = httpx.post(
            s.llm_base_url.rstrip("/") + "/chat/completions",
            json=payload,
            headers={"Authorization": f"Bearer {s.llm_api_key}"},
            timeout=s.llm_timeout_seconds,
        )
        r.raise_for_status()
        return json.loads(r.json()["choices"][0]["message"]["content"])
    except (httpx.HTTPError, KeyError, IndexError, json.JSONDecodeError) as e:
        raise ProviderError(f"openai_compatible error: {e.__class__.__name__}") from e

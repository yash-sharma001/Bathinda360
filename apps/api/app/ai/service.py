"""Complaint intelligence: classification, summarisation, priority, image checks.

Every output is a *suggestion* stored on the complaint and must be accepted or changed
by an authorised official during triage."""

import io
import logging
from datetime import UTC, datetime

from PIL import Image, ImageFilter, ImageStat
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai import providers, rules
from app.ai.rules import CategorySpec
from app.models import ComplaintCategory

log = logging.getLogger("bathinda360.ai")

SYSTEM_PROMPT = (
    "You triage civic complaints for a municipal corporation in Bathinda, Punjab, India. "
    "Complaints may be in English, Punjabi or Hindi. Choose the single best category code from the list given, "
    "a priority (LOW, MEDIUM, HIGH, CRITICAL) based on public-safety and health risk, and write a neutral "
    "one-sentence English summary of at most 30 words. Never invent facts that are not in the complaint. "
    "Your output is a suggestion that a municipal official will review."
)


def load_category_specs(db: Session) -> list[CategorySpec]:
    cats = db.scalars(select(ComplaintCategory).where(ComplaintCategory.is_active.is_(True))).all()
    return [
        CategorySpec(
            code=c.code,
            name=c.name,
            department_code=c.department.code if c.department else None,
            default_priority=c.default_priority,
            keywords=list(c.keywords or []),
        )
        for c in cats
    ]


def _llm_classify(title: str, description: str, specs: list[CategorySpec]) -> dict:
    codes = [s.code for s in specs]
    schema = {
        "type": "object",
        "properties": {
            "category_code": {"type": "string", "enum": codes},
            "priority": {"type": "string", "enum": rules.PRIORITY_ORDER},
            "summary": {"type": "string"},
            "confidence": {"type": "number"},
            "reason": {"type": "string"},
        },
        "required": ["category_code", "priority", "summary", "confidence", "reason"],
        "additionalProperties": False,
    }
    listing = "\n".join(f"- {s.code}: {s.name}" for s in specs)
    text = (
        f"Categories:\n{listing}\n\n"
        f"Complaint title: {providers.redact_pii(title)}\n"
        f"Complaint description: {providers.redact_pii(description)}"
    )
    data, model = providers.complete_json(SYSTEM_PROMPT, text, schema)
    spec = next((s for s in specs if s.code == data.get("category_code")), None)
    if spec is None or data.get("priority") not in rules.PRIORITY_ORDER:
        raise providers.ProviderError("model returned values outside the allowed set")
    return {
        "category_code": spec.code,
        "department_code": spec.department_code,
        "priority": data["priority"],
        "confidence": round(max(0.0, min(1.0, float(data.get("confidence", 0.5)))), 2),
        "summary": str(data.get("summary", ""))[:300],
        "reasons": [str(data.get("reason", ""))[:300]],
        "alternatives": [],
        "provider": get_provider_name(),
        "model": model,
    }


def get_provider_name() -> str:
    from app.core.config import get_settings

    return get_settings().llm_provider


def suggest(db: Session, title: str, description: str, specs: list[CategorySpec] | None = None) -> dict:
    specs = specs if specs is not None else load_category_specs(db)
    result: dict
    fallback_reason = None
    if providers.llm_enabled():
        try:
            result = _llm_classify(title, description, specs)
        except providers.ProviderError as e:
            fallback_reason = str(e)
            log.warning("LLM classification failed, using rules: %s", e)
            result = rules.classify(title, description, specs)
    else:
        fallback_reason = "LLM provider not configured"
        result = rules.classify(title, description, specs)
    result["fallback_reason"] = fallback_reason
    result["generated_at"] = datetime.now(UTC).isoformat()
    result["advisory"] = True
    return result


def analyse_image(data: bytes, mime: str) -> dict:
    """Image quality checks always run locally. Content description only with a configured vision provider."""
    out: dict = {"generated_at": datetime.now(UTC).isoformat(), "advisory": True}
    try:
        img = Image.open(io.BytesIO(data))
        img.load()
        gray = img.convert("L")
        w, h = img.size
        brightness = ImageStat.Stat(gray).mean[0]
        edges = gray.resize((min(w, 512), int(h * min(w, 512) / w))).filter(ImageFilter.FIND_EDGES)
        sharpness = ImageStat.Stat(edges).var[0]
        warnings = []
        if min(w, h) < 320:
            warnings.append("Low resolution image")
        if brightness < 40:
            warnings.append("Image is very dark")
        if sharpness < 60:
            warnings.append("Image may be blurry")
        out["quality"] = {"width": w, "height": h, "brightness": round(brightness, 1), "sharpness": round(sharpness, 1), "warnings": warnings}
    except Exception:  # noqa: BLE001 — corrupt image; upload layer rejects these first
        out["quality"] = {"warnings": ["Could not read image"]}

    from app.core.config import get_settings

    if get_settings().vision_provider != "none" and providers.llm_enabled():
        schema = {
            "type": "object",
            "properties": {
                "description": {"type": "string"},
                "visible_issue": {"type": "string"},
                "matches_civic_issue": {"type": "boolean"},
                "contains_people": {"type": "boolean"},
            },
            "required": ["description", "visible_issue", "matches_civic_issue", "contains_people"],
            "additionalProperties": False,
        }
        try:
            data_json, model = providers.complete_json(
                "Describe civic infrastructure issues visible in photos for municipal triage. Do not identify any person.",
                "Describe what civic issue (if any) is visible in this photo.",
                schema,
                image=(data, mime),
            )
            out["vision"] = {**data_json, "model": model}
        except providers.ProviderError as e:
            out["vision"] = {"unavailable": str(e)}
    else:
        out["vision"] = {"unavailable": "Vision provider not configured — quality checks only"}
    return out

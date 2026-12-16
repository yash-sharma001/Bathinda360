"""Deterministic, explainable complaint classifier. Always available; used when no LLM is
configured or when the LLM fails. Output is advisory: an official reviews it during triage."""

import re
from dataclasses import dataclass, field

from app.seed.catalog import URGENCY_TERMS

RULES_VERSION = "rules-2026.12.1"
PRIORITY_ORDER = ["LOW", "MEDIUM", "HIGH", "CRITICAL"]


@dataclass
class CategorySpec:
    code: str
    name: str
    department_code: str | None
    default_priority: str
    keywords: list[str] = field(default_factory=list)


def _normalise(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower()).strip()


def _contains(haystack: str, needle: str) -> bool:
    needle = needle.lower().lstrip("~")
    if needle.isascii():
        # word boundaries, tolerating simple plurals (light -> lights)
        return re.search(r"(?<![a-z])" + re.escape(needle) + r"(?:s|es)?(?![a-z])", haystack) is not None
    return needle in haystack  # Gurmukhi / Devanagari: substring match


def summarise(title: str, description: str, max_len: int = 160) -> str:
    text = re.sub(r"\s+", " ", f"{title.strip().rstrip('.')}. {description.strip()}").strip()
    first = re.split(r"(?<=[.!?।])\s", text, maxsplit=2)
    out = " ".join(first[:2])
    return out if len(out) <= max_len else out[: max_len - 1].rstrip() + "…"


def classify(title: str, description: str, categories: list[CategorySpec]) -> dict:
    title_n, desc_n = _normalise(title), _normalise(description)
    scores: list[tuple[float, CategorySpec, list[str]]] = []
    for cat in categories:
        matched, score = [], 0.0
        for kw in cat.keywords:
            in_title, in_desc = _contains(title_n, kw), _contains(desc_n, kw)
            if in_title or in_desc:
                matched.append(kw)
                # longer phrases are more specific; "~" marks weak location-type words; title matches weigh more
                weight = 0.35 if kw.startswith("~") else 1.0 + 0.5 * (len(kw.split()) - 1)
                score += weight * (2.0 if in_title else 0.0) + weight * (1.0 if in_desc else 0.0)
        if score > 0:
            scores.append((score, cat, matched))
    scores.sort(key=lambda s: s[0], reverse=True)

    other = next((c for c in categories if c.code == "OTHER"), None)
    if scores:
        top_score, top, matched = scores[0]
        second = scores[1][0] if len(scores) > 1 else 0.0
        confidence = round(min(0.95, 0.45 + 0.5 * (top_score - second) / (top_score + 1.0)), 2)
        alternatives = [{"category_code": c.code, "score": round(s, 2)} for s, c, _ in scores[1:3]]
    else:
        top, matched, confidence, alternatives = other, [], 0.2, []

    priority = top.default_priority if top else "MEDIUM"
    urgency_hits: list[str] = []
    full = f"{title_n} {desc_n}"
    for level in ("CRITICAL", "HIGH"):
        hits = [t for t in URGENCY_TERMS[level] if _contains(full, t)]
        if hits:
            urgency_hits += hits
            if PRIORITY_ORDER.index(level) > PRIORITY_ORDER.index(priority):
                priority = level
            break

    reasons = []
    if matched:
        reasons.append(f"Matched keywords: {', '.join(m.lstrip('~') for m in matched[:6])}")
    else:
        reasons.append("No category keywords matched; defaulted to 'Other'")
    if urgency_hits:
        reasons.append(f"Urgency terms found: {', '.join(urgency_hits[:4])}")

    return {
        "category_code": top.code if top else None,
        "department_code": top.department_code if top else None,
        "priority": priority,
        "confidence": confidence,
        "summary": summarise(title, description),
        "reasons": reasons,
        "alternatives": alternatives,
        "provider": "rules",
        "model": RULES_VERSION,
    }

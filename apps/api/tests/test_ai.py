"""AI classification: deterministic rules, multilingual input, and fallback when LLM fails."""

import pytest

from app.ai import providers, rules
from app.ai import service as ai
from app.ai.rules import CategorySpec
from app.seed.catalog import CATEGORIES

SPECS = [CategorySpec(code, name, dept, prio, kws) for code, name, _pa, _hi, dept, prio, _sla, _auth, kws in CATEGORIES]


@pytest.mark.parametrize(
    "title,desc,expected",
    [
        ("Garbage not collected", "The door to door garbage vehicle did not come for 3 days", "GARBAGE_NOT_COLLECTED"),
        ("Big pothole", "There is a pothole on the main road", "POTHOLE"),
        ("Sewer blocked", "Manhole is choked and sewer water is coming out", "SEWER_BLOCKAGE"),
        ("Streetlight off", "The street light on my road is not working", "STREETLIGHT_FAULT"),
        ("ਕੂੜਾ ਨਹੀਂ ਚੁੱਕਿਆ", "ਸਾਡੀ ਗਲੀ ਵਿੱਚ ਕੂੜੇ ਵਾਲੀ ਗੱਡੀ ਨਹੀਂ ਆਈ", "GARBAGE_NOT_COLLECTED"),
        ("सीवर जाम", "हमारी गली का सीवर जाम है", "SEWER_BLOCKAGE"),
        ("स्ट्रीट लाइट खराब", "पार्क के पास बत्ती बंद है", "STREETLIGHT_FAULT"),
        ("Stray dogs", "Stray dogs are chasing children", "STRAY_ANIMALS"),
    ],
)
def test_rule_classifier_multilingual(title, desc, expected):
    r = rules.classify(title, desc, SPECS)
    assert r["category_code"] == expected
    assert r["provider"] == "rules"
    assert 0 < r["confidence"] <= 0.95
    assert r["reasons"]


def test_unknown_text_defaults_to_other_with_low_confidence():
    r = rules.classify("Hello", "Something about my neighbour's music", SPECS)
    assert r["category_code"] == "OTHER" and r["confidence"] == 0.2


def test_urgency_raises_priority():
    r = rules.classify("Live wire", "Exposed wire near school, risk of electric shock", SPECS)
    assert r["category_code"] == "ELECTRIC_HAZARD"
    assert r["priority"] == "CRITICAL"
    r2 = rules.classify("Pothole", "Pothole on road, urgent, near hospital", SPECS)
    assert r2["priority"] == "HIGH"


def test_classifier_is_deterministic():
    a = rules.classify("Sewer overflow", "Sewage overflowing on road", SPECS)
    b = rules.classify("Sewer overflow", "Sewage overflowing on road", SPECS)
    assert a == b


def test_word_boundaries_avoid_false_matches():
    # "parking" must not match the "park" keyword
    r = rules.classify("Parking problem", "Cars parking on both sides", SPECS)
    assert r["category_code"] != "PARK_MAINTENANCE"


def test_llm_failure_falls_back_to_rules(monkeypatch):
    monkeypatch.setattr(providers, "llm_enabled", lambda: True)

    def boom(*a, **k):
        raise providers.ProviderError("connection error: ConnectTimeout")

    monkeypatch.setattr(providers, "complete_json", boom)
    r = ai.suggest(None, "Pothole on road", "Deep pothole on main road", specs=SPECS)
    assert r["provider"] == "rules"
    assert r["category_code"] == "POTHOLE"
    assert r["fallback_reason"] == "connection error: ConnectTimeout"


def test_llm_output_outside_allowed_set_is_rejected(monkeypatch):
    monkeypatch.setattr(providers, "llm_enabled", lambda: True)
    monkeypatch.setattr(providers, "complete_json", lambda *a, **k: ({"category_code": "DROP TABLE", "priority": "HIGH",
                                                                      "summary": "x", "confidence": 0.9, "reason": "x"}, "m"))
    r = ai.suggest(None, "Pothole on road", "Deep pothole on main road", specs=SPECS)
    assert r["provider"] == "rules"
    assert "outside the allowed set" in r["fallback_reason"]


def test_llm_valid_output_used(monkeypatch):
    monkeypatch.setattr(providers, "llm_enabled", lambda: True)
    monkeypatch.setattr(ai, "get_provider_name", lambda: "anthropic")
    monkeypatch.setattr(providers, "complete_json", lambda *a, **k: ({"category_code": "POTHOLE", "priority": "HIGH",
                                                                      "summary": "Pothole on main road.", "confidence": 0.88,
                                                                      "reason": "Describes a road surface hole"}, "test-model"))
    r = ai.suggest(None, "Road hole", "A hole in the road", specs=SPECS)
    assert r["provider"] == "anthropic" and r["model"] == "test-model" and r["fallback_reason"] is None
    assert r["department_code"] == "ROADS"


def test_pii_redaction_before_sending_to_llm():
    text = "Call me on 9876543210 or mail a.b@example.com, Aadhaar 1234 5678 9012"
    red = providers.redact_pii(text)
    assert "9876543210" not in red and "a.b@example.com" not in red and "1234 5678 9012" not in red


def test_image_analysis_quality_checks_without_vision_provider():
    from tests.conftest import jpeg_bytes

    out = ai.analyse_image(jpeg_bytes((200, 150), (5, 5, 5)), "image/jpeg")
    assert "Low resolution image" in out["quality"]["warnings"]
    assert out["vision"]["unavailable"].startswith("Vision provider not configured")


def test_location_words_do_not_override_issue():
    # Regression: "park" describes where, not what.
    r = rules.classify("Streetlight not working on park road", "Three street lights near the park are not working", SPECS)
    assert r["category_code"] == "STREETLIGHT_FAULT"
    r = rules.classify("Pothole near park", "Deep pothole on the road outside the park gate", SPECS)
    assert r["category_code"] == "POTHOLE"
    r = rules.classify("Park swings broken", "Swings in the park are broken and grass not cut", SPECS)
    assert r["category_code"] == "PARK_MAINTENANCE"

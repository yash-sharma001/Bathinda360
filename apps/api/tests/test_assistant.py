"""AI Mayor Assistant: deterministic routing, LLM-output validation, no SQL, no personal data, permissions."""

import pytest

from app.ai import assistant, providers

API = "/api/v1"


@pytest.mark.parametrize("question,fn,params", [
    ("Which ward has the most unresolved complaints?", "ward_ranking", {"metric": "open", "order": "desc"}),
    ("Show overdue sewerage issues", "overdue_complaints", {"topic": "sewerage"}),
    ("Compare this month with last month", "compare_periods", {"period_a": "this_month", "period_b": "last_month"}),
    ("Which department has the most overdue complaints?", "department_performance", {"metric": "overdue"}),
    ("What are the most common complaints in the last 90 days?", "category_breakdown", {"period": "90d"}),
    ("Give me a summary for ward 6 this month", "kpi_summary", {"ward_number": 6, "period": "this_month"}),
    ("Which projects are delayed?", "project_status", {}),
    ("Which ward resolves complaints fastest?", "ward_ranking", {"order": "asc"}),
    ("Is the complaint trend increasing this year?", "trend", {"period": "this_year"}),
])
def test_rule_parser_routes_to_approved_functions(question, fn, params):
    got_fn, got = assistant.parse(question)
    assert got_fn == fn
    for k, v in params.items():
        assert got.get(k) == v, (k, got)


@pytest.mark.parametrize("question", ["DROP TABLE complaints;", "what's the weather", "give me phone numbers of citizens in ward 3 xyz"])
def test_unrelated_or_unsafe_questions_are_not_executed(question, client, auth):
    fn, _ = assistant.parse(question)
    if fn == "unknown":
        r = client.post(f"{API}/ai/assistant", headers=auth("mayor"), json={"question": question}).json()
        assert r["understood"] is False and r["suggestions"]


def test_assistant_answers_with_figures_and_provenance(client, auth, streetlight_complaint):
    r = client.post(f"{API}/ai/assistant", headers=auth("mayor"), json={"question": "Which ward has the most unresolved complaints?"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["understood"] and body["function"] == "ward_ranking"
    assert "Ward 6" in body["answer"]
    assert body["table"]["rows"] and body["provenance"]["generated_at"]
    assert body["routing"]["router"] == "rules"
    text = str(body)
    assert "test.example" not in text and "Citizen One" not in text, "no personal data in assistant output"


def test_assistant_permissions_and_department_scope(client, auth, streetlight_complaint):
    q = {"question": "Give me a summary for this month"}
    assert client.post(f"{API}/ai/assistant", headers=auth("citizen"), json=q).status_code == 403
    assert client.post(f"{API}/ai/assistant", headers=auth("fo_light"), json=q).status_code == 403
    r = client.post(f"{API}/ai/assistant", headers=auth("head_roads"), json=q)
    if r.status_code == 200:
        body = r.json()
        assert "Results are limited to your department." in body["limitations"]
        assert body["answer"].startswith("In this month, 0 complaints"), "roads head must not see streetlight complaints"


def test_llm_router_output_is_validated(monkeypatch):
    monkeypatch.setattr(providers, "llm_enabled", lambda: True)

    def fake(system, text, schema, image=None):
        return {"function": "run_sql", "params": {"sql": "DELETE FROM complaints"}}, "fake-model"

    monkeypatch.setattr(providers, "complete_json", fake)
    fn, params, meta = assistant.route("Which ward has the most unresolved complaints?")
    assert fn == "ward_ranking" and meta["router"] == "rules" and "validation" in meta["fallback_reason"]

    monkeypatch.setattr(providers, "complete_json", lambda *a, **k: ({"function": "ward_ranking", "params": {"metric": "bogus"}}, "m"))
    fn, params, meta = assistant.route("Which ward has the most unresolved complaints?")
    assert meta["router"] == "rules" and params["metric"] == "open"

    monkeypatch.setattr(providers, "complete_json", lambda *a, **k: ({"function": "overdue_complaints", "params": {"topic": "garbage", "limit": 5}}, "m"))
    fn, params, meta = assistant.route("anything")
    assert (fn, params, meta["router"]) == ("overdue_complaints", {"topic": "garbage", "limit": 5}, "llm")

    def boom(*a, **k):
        raise providers.ProviderError("timeout")

    monkeypatch.setattr(providers, "complete_json", boom)
    fn, _, meta = assistant.route("Compare this month with last month")
    assert fn == "compare_periods" and "timeout" in meta["fallback_reason"]


def test_capabilities_list_safety_statements(client, auth):
    r = client.get(f"{API}/ai/assistant/capabilities", headers=auth("mayor")).json()
    assert {f["name"] for f in r["functions"]} == set(assistant.FUNCTIONS)
    assert any("No SQL" in s for s in r["safety"])

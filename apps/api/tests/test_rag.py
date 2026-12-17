"""Knowledge base (RAG) pipeline and AI assistants.

Claude is never called here: agent tests replace the SDK client with a scripted fake, so they check our tool
loop, citation filtering and number grounding, not the model.
"""

import io
import zipfile
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app.ai import llm
from app.models import AIInteraction, KnowledgeDocument
from app.rag import chunking, evaluate, extract, retrieve
from app.rag.index import sync_system_sources
from tests.test_whatsapp import CIT, last_out, say, wa_users  # noqa: F401

API = "/api/v1"


@pytest.fixture
def kb(db, users):
    sync_system_sources(db)
    db.commit()
    return users


# ------------------------------------------------------------------ ingestion units

def test_chunking_keeps_headings_and_overlaps():
    body = "# Water\n\n" + ("Water supply is checked daily. " * 60) + "\n\n## Sewerage\n\nBlocked sewers are cleared within two days."
    chunks = chunking.chunk_text(body, "Guide")
    assert len(chunks) >= 3
    assert all(len(c.text) <= chunking.TARGET_CHARS + chunking.OVERLAP_CHARS + 10 for c in chunks)
    assert chunks[0].heading == "Water" and chunks[-1].heading == "Sewerage"
    assert [c.ordinal for c in chunks] == list(range(len(chunks)))


def test_extract_html_docx_and_rejects_bad_files():
    html = b"<html><script>alert(1)</script><h1>Tax</h1><p>Pay property tax on the official portal every year please.</p></html>"
    text = extract.extract_text(html, "page.html")
    assert "alert" not in text and "official portal" in text
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("word/document.xml", "<w:document><w:p><w:t>Trade licences are renewed every year at the MC office.</w:t></w:p></w:document>")
    assert "Trade licences" in extract.extract_text(buf.getvalue(), "rules.docx")
    with pytest.raises(extract.ExtractionError):
        extract.extract_text(b"not a pdf at all", "x.pdf")
    with pytest.raises(extract.ExtractionError):
        extract.extract_text(b"MZ\x90\x00", "virus.exe")


# ------------------------------------------------------------------ retrieval

def test_system_sources_and_retrieval_quality(db, kb):
    titles = set(db.scalars(select(KnowledgeDocument.title).where(KnowledgeDocument.status == "APPROVED")))
    assert {"How to use Bathinda 360", "Official Bathinda services and where to go",
            "Complaint categories and resolution deadlines"} <= titles
    again = sync_system_sources(db)
    assert again["created"] == 0 and again["updated"] == 0  # unchanged sources are not re-indexed
    report = evaluate.run(db)
    assert report["hit_at_3"] >= 0.8, report["rows"]


def test_staff_only_documents_are_hidden_from_the_public(db, kb):
    public = retrieve.search(db, "mSeva rendered by JavaScript UNVERIFIED adapter", audiences=["PUBLIC"])
    staff = retrieve.search(db, "mSeva rendered by JavaScript UNVERIFIED adapter", audiences=["PUBLIC", "STAFF"])
    assert all(p.audience == "PUBLIC" for p in public)
    assert any(p.audience == "STAFF" for p in staff)


# ------------------------------------------------------------------ help assistant (no model)

def test_public_help_answers_from_sources_and_logs_redacted_question(client, db, kb):
    r = client.post(f"{API}/ai/help", json={"question": "How do I pay property tax? my number is 9876543210"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["mode"] == "rules" and body["sources"]
    assert any("Official Bathinda services" in s["title"] for s in body["sources"])
    row = db.get(AIInteraction, __import__("uuid").UUID(body["interaction_id"]))
    assert "9876543210" not in row.question and "[phone]" in row.question
    fb = client.post(f"{API}/ai/interactions/{body['interaction_id']}/feedback", json={"helpful": True})
    assert fb.status_code == 200
    db.expire_all()
    assert db.get(AIInteraction, row.id).helpful is True


def test_help_says_so_when_nothing_matches(client, kb):
    body = client.post(f"{API}/ai/help", json={"question": "zzqx flurbington quantum"}).json()
    assert body["sources"] == [] and "couldn't find" in body["answer"]


# ------------------------------------------------------------------ knowledge administration

def test_upload_review_approve_flow(client, auth, db, kb):
    text = ("Community hall booking\n\nResidents can book the Sample Ward 06 community hall for weddings by applying "
            "seven days in advance at the zonal office. The booking fee is listed on the notice board.")
    form = {"title": "Community hall booking rules (DEMO)", "publisher": "Test Office", "text": text, "audience": "PUBLIC"}
    assert client.post(f"{API}/knowledge/documents", headers=auth("citizen"), data=form).status_code == 403
    r = client.post(f"{API}/knowledge/documents", headers=auth("commissioner"), data=form)
    assert r.status_code == 201, r.text
    doc = r.json()
    assert doc["status"] == "DRAFT" and doc["chunk_count"] >= 1
    assert not retrieve.search(db, "community hall booking weddings")  # drafts are never retrieved
    assert client.post(f"{API}/knowledge/documents", headers=auth("commissioner"), data=form).status_code == 409  # duplicate
    r = client.patch(f"{API}/knowledge/documents/{doc['id']}", headers=auth("commissioner"), json={"status": "APPROVED"})
    assert r.status_code == 200 and r.json()["status"] == "APPROVED"
    db.expire_all()
    hits = retrieve.search(db, "community hall booking weddings")
    assert hits and hits[0].title == "Community hall booking rules (DEMO)"
    detail = client.get(f"{API}/knowledge/documents/{doc['id']}", headers=auth("commissioner")).json()
    assert detail["chunks"] and "zonal office" in detail["chunks"][0]["text"]
    system = db.scalar(select(KnowledgeDocument).where(KnowledgeDocument.system_key == "app_help"))
    assert client.patch(f"{API}/knowledge/documents/{system.id}", headers=auth("commissioner"),
                        json={"status": "ARCHIVED"}).status_code == 409
    r = client.patch(f"{API}/knowledge/documents/{doc['id']}", headers=auth("commissioner"), json={"status": "ARCHIVED"})
    assert r.status_code == 200
    db.expire_all()
    assert not retrieve.search(db, "community hall booking weddings")
    ev = client.post(f"{API}/knowledge/evaluate", headers=auth("commissioner")).json()
    assert ev["hit_at_3"] >= 0.8
    assert client.get(f"{API}/ai/interactions", headers=auth("mayor")).status_code == 403


# ------------------------------------------------------------------ Claude agent (scripted fake client)

def _block(**kw):
    return SimpleNamespace(**kw)


def _resp(content, stop):
    return SimpleNamespace(content=content, stop_reason=stop, model="claude-opus-5-5",
                           usage=SimpleNamespace(input_tokens=100, output_tokens=20, cache_read_input_tokens=0))


class FakeClient:
    def __init__(self, script):
        self.script = list(script)
        self.calls = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self.create))

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return self.script.pop(0)


@pytest.fixture
def fake_claude(monkeypatch):
    def install(script):
        fake = FakeClient(script)
        monkeypatch.setattr(llm, "agent_enabled", lambda: True)
        monkeypatch.setattr(llm, "_client", lambda: fake)
        return fake
    return install


def test_help_agent_cites_only_passages_it_saw(client, kb, fake_claude):
    fake = fake_claude([
        _resp([_block(type="tool_use", id="t1", name="search_knowledge", input={"query": "streetlight resolution time"})], "tool_use"),
        _resp([_block(type="text", text="Streetlight faults have a 3 day target [S1][S99].")], "end_turn"),
    ])
    body = client.post(f"{API}/ai/help", json={"question": "How fast are streetlights fixed?"}).json()
    assert body["mode"] == "ai" and body["model"] == "claude-opus-5-5"
    assert "[S99]" not in body["answer"] and body["grounding"]["invalid_citations_removed"] == ["S99"]
    assert body["sources"] and body["sources"][0]["id"] == "S1"
    assert body["tool_calls"][0]["tool"] == "search_knowledge"
    first = fake.calls[0]
    assert first["thinking"] == {"type": "adaptive"} and first["fallbacks"] == "default"
    assert first["tools"][0]["name"] == "search_knowledge"
    tool_result = fake.calls[1]["messages"][-1]["content"][0]
    assert tool_result["type"] == "tool_result" and "<passage" in tool_result["content"]


def test_mayor_agent_uses_reports_and_flags_unverified_numbers(client, auth, kb, fake_claude):
    fake_claude([
        _resp([_block(type="tool_use", id="t1", name="ward_ranking", input={"period": "nonsense"})], "tool_use"),
        _resp([_block(type="tool_use", id="t2", name="ward_ranking", input={"period": "30d", "metric": "open", "order": "desc"})], "tool_use"),
        _resp([_block(type="text", text="The top ward has 98765 open complaints.")], "end_turn"),
    ])
    r = client.post(f"{API}/ai/assistant", headers=auth("mayor"), json={"question": "Which ward has the most unresolved complaints?"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["mode"] == "ai" and body["routing"]["router"] == "llm-agent"
    assert [c["ok"] for c in body["tool_calls"]] == [False, True]  # invalid parameters were rejected, not run
    assert body["reports"] and body["reports"][0]["report"] == "ward_ranking"
    assert "98765" in body["grounding"]["unverified_numbers"]
    assert any("not found verbatim" in lim for lim in body["limitations"])
    assert body["interaction_id"]


def test_agent_failure_falls_back_to_rules(client, auth, kb, monkeypatch):
    monkeypatch.setattr(llm, "agent_enabled", lambda: True)

    def boom():
        raise llm.ProviderError("connection error")
    monkeypatch.setattr(llm, "_client", boom)
    body = client.post(f"{API}/ai/assistant", headers=auth("mayor"), json={"question": "Compare this month with last month"}).json()
    assert body["mode"] == "rules" and body["function"] == "compare_periods"
    assert "AI agent unavailable" in body["routing"]["fallback_reason"]
    help_body = client.post(f"{API}/ai/help", json={"question": "How do I pay property tax?"}).json()
    assert help_body["mode"] == "rules" and help_body["grounding"]["fallback_reason"]


# ------------------------------------------------------------------ WhatsApp

def test_whatsapp_question_answered_with_sources(client, auth, kb, wa_users):  # noqa: F811
    say(client, auth, CIT, "hi")
    msgs = say(client, auth, CIT, "6")
    assert "Type your question" in last_out(msgs)["body"]
    msgs = say(client, auth, CIT, "How do I pay property tax?")
    out = last_out(msgs)["body"]
    assert "Sources" in out and "Official Bathinda services" in out

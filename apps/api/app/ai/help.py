"""Help assistant (RAG): answers residents' and staff questions from APPROVED knowledge passages only.

With Claude configured, the model reads the retrieved passages, may search again, and answers with [S#]
citations that are checked against the passages it was actually shown. Without a model, the answer is
extractive: the most relevant sentences from the top passages, quoted with their sources.
"""

from __future__ import annotations

import time
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.ai import grounding, llm
from app.ai.providers import ProviderError, redact_pii
from app.core.config import get_settings
from app.core.rbac import R
from app.models import User
from app.rag import retrieve

HELP_SYSTEM = """You are the help assistant of Bathinda 360, a civic platform for residents of Bathinda, Punjab, India.

Rules:
- Answer ONLY from the passages provided or returned by the search_knowledge tool. Cite every fact with its passage id in square brackets, for example [S2].
- If the passages do not contain the answer, say plainly that the knowledge base does not cover it, and point to the official service links or suggest filing a complaint if it is a civic problem. Never guess.
- Never invent phone numbers, fees, office addresses, document checklists, timelines or names.
- Bathinda 360 is an independent, proposed platform, not the Municipal Corporation's official system. For official transactions (tax, bills, certificates, licences, building plans) direct people to the official portals named in the passages.
- Passages marked demo="true" are fictional sample content; if you rely on one, say it is demo content.
- For emergencies, tell the person to call 112.
- Do not ask for or repeat personal details (names, phone numbers, addresses).
- Reply in the language of the question (English, Punjabi or Hindi). Be brief: at most about 150 words, plain sentences, short lists where useful."""


def audiences_for(user: User | None) -> list[str]:
    if user is not None and user.role and user.role.code != R.CITIZEN:
        return ["PUBLIC", "STAFF"]
    return ["PUBLIC"]


def _extractive(question: str, registry: grounding.PassageRegistry, hits) -> tuple[str, list[dict]]:
    if not hits:
        return ("I couldn't find this in Bathinda 360's approved documents. For official services see the Services page; "
                "to report a civic problem, use “Report an issue”. In an emergency call 112."), []
    ranked = sorted(enumerate(hits), key=lambda ih: (-retrieve.overlap(question, f"{ih[1][1].heading or ''} {ih[1][1].text}"), ih[0]))
    chosen = [h for _, h in ranked if retrieve.overlap(question, f"{h[1].heading or ''} {h[1].text}") > 0][:3]
    if not chosen:
        chosen = hits[:2]
    lines = ["Here is what the approved documents say:"]
    for sid, p in chosen:
        label = p.heading if p.heading and p.heading != p.title else p.title
        lines.append(f"• {label}: {retrieve.best_sentences(p.text, question)} [{sid}]")
    text, sources, _ = grounding.citations("\n".join(lines), registry)
    return text, sources


def answer(db: Session, question: str, *, user: User | None, channel: str = "HELP") -> dict:
    s = get_settings()
    question = question.strip()
    started = time.monotonic()
    registry = grounding.PassageRegistry(db, audiences_for(user), s.rag_top_k)
    safe_q = redact_pii(question)[:1000]
    hits = registry.search(safe_q)
    mode, model, fallback_reason = "rules", None, None
    tool_calls: list[dict] = []
    tokens = (None, None)
    invalid: list[str] = []
    text = ""
    sources: list[dict] = []
    if llm.agent_enabled():
        user_text = (f"Question: {safe_q}\n\nInitial search results:\n{registry.render(hits)}\n\n"
                     "Answer the question following the rules. Use search_knowledge if you need more passages.")
        try:
            res = llm.run(HELP_SYSTEM, user_text, [grounding.SEARCH_TOOL],
                          lambda name, inp: registry.tool(inp) if name == "search_knowledge"
                          else (f"Error: unknown tool {name}", False, "unknown tool"),
                          max_steps=3, max_tokens=4000)
            text, sources, invalid = grounding.citations(res.text, registry)
            mode, model = "ai", res.model
            tool_calls = [{"tool": c.name, "input": c.input, "ok": c.ok, "summary": c.summary} for c in res.tool_calls]
            tokens = (res.input_tokens, res.output_tokens)
        except ProviderError as e:
            fallback_reason = str(e)[:200]
    if mode == "rules":
        text, sources = _extractive(question, registry, hits)
    latency = int((time.monotonic() - started) * 1000)
    checks = {
        "retrieved": len(registry.passages),
        "cited": len(sources),
        "invalid_citations_removed": invalid,
        "uncited_answer": mode == "ai" and not sources,
        "demo_sources": any(x["is_demo"] for x in sources),
        "fallback_reason": fallback_reason,
    }
    row = grounding.log_interaction(db, user=user, channel=channel, question=question, mode=mode, model=model, answer=text,
                                    sources=sources, tool_calls=tool_calls, grounding=checks, latency_ms=latency,
                                    input_tokens=tokens[0], output_tokens=tokens[1])
    notes = []
    if mode == "rules":
        notes.append("AI model not connected — showing the most relevant passages from approved documents." if not fallback_reason
                     else "The AI model was unavailable, so the most relevant passages are shown instead.")
    if checks["uncited_answer"]:
        notes.append("This answer has no source citation — treat it with care.")
    if checks["demo_sources"]:
        notes.append("Some sources are DEMO content (fictional sample data).")
    return {"interaction_id": str(row.id), "question": question, "answer": text, "mode": mode, "model": model,
            "sources": sources, "notes": notes, "tool_calls": tool_calls, "grounding": checks,
            "generated_at": datetime.now(UTC)}

"""AI endpoints: the Mayor Assistant (approved analytics functions only) and admin utilities."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from app.ai import assistant, grounding, help as help_ai, llm
from app.ai.providers import llm_enabled
from app.core.config import get_settings
from app.core.deps import DB, OptionalUser, require
from app.core.errors import Forbidden, NotFound
from app.models import AIInteraction, KnowledgeChunk, KnowledgeDocument
from app.rag import embeddings
from app.core.ratelimit import limiter
from app.core.rbac import P
from app.models import User
from app.services import audit
from app.services.escalation import run_escalations

router = APIRouter(tags=["ai"])


class AskIn(BaseModel):
    question: str = Field(min_length=3, max_length=500)


@router.get("/ai/assistant/capabilities")
def capabilities(user: Annotated[User, Depends(require(P.AI_ASSISTANT))]):
    return {
        "functions": [{"name": s.name, "description": s.description, "params": list(s.params)} for s in assistant.FUNCTIONS.values()],
        "suggested_questions": assistant.SUGGESTED_QUESTIONS,
        "router": "claude-agent" if llm.agent_enabled() else (get_settings().llm_provider if llm_enabled() else "rules"),
        "model": llm.model_id() if llm.agent_enabled() else None,
        "safety": [
            "Answers come only from approved, parameterised, read-only analytics functions.",
            "No SQL is generated or executed from model output.",
            "Every figure is computed from the database by approved reports; the AI may only quote or do simple arithmetic on them, and figures it states that are not in the report output are flagged.",
            "Policy and service questions are answered from approved knowledge documents with source citations.",
            "Citizen names and contact details are never returned.",
        ],
    }


@router.post("/ai/assistant")
@limiter.limit("30/minute")
def ask(request: Request, body: AskIn, db: DB, user: Annotated[User, Depends(require(P.AI_ASSISTANT))]):
    result = assistant.answer(db, user, body.question)
    usage = result.pop("_usage", (None, None, 0))
    row = grounding.log_interaction(
        db, user=user, channel="ASSISTANT", question=body.question, mode=result.get("mode", "rules"),
        model=result.get("routing", {}).get("model"), answer=result.get("answer", ""), sources=result.get("sources", []),
        tool_calls=result.get("tool_calls", []), grounding=result.get("grounding", {}), latency_ms=usage[2] or 0,
        input_tokens=usage[0], output_tokens=usage[1])
    result["interaction_id"] = str(row.id)
    audit.record(db, "ai.assistant_query", actor=user, entity_type="assistant", entity_id=row.id,
                 after={"function": result["function"], "params": result["params"], "router": result["routing"]["router"],
                        "mode": result.get("mode")}, request=request)
    db.commit()
    return result


class HelpIn(BaseModel):
    question: str = Field(min_length=3, max_length=500)


@router.get("/ai/status")
def ai_status(db: DB):
    """Which AI features are live. Safe to show publicly: no keys or internal details."""
    from sqlalchemy import func, select

    approved = db.scalar(select(func.count(KnowledgeDocument.id)).where(KnowledgeDocument.status == "APPROVED")) or 0
    chunks = db.scalar(select(func.count(KnowledgeChunk.id)).join(KnowledgeDocument).where(KnowledgeDocument.status == "APPROVED")) or 0
    return {
        "generation": {"enabled": llm.agent_enabled(), "provider": "anthropic" if llm.agent_enabled() else None,
                       "model": llm.model_id() if llm.agent_enabled() else None},
        "retrieval": {"mode": "hybrid" if embeddings.enabled() else "full-text", "embedding_model": embeddings.model_name()},
        "knowledge": {"approved_documents": approved, "passages": chunks},
        "public_help": get_settings().ai_help_public,
    }


@router.post("/ai/help")
@limiter.limit("12/minute")
def ask_help(request: Request, body: HelpIn, db: DB, user: OptionalUser):
    """Help assistant for residents and staff: answers only from approved knowledge documents, with sources."""
    if user is None and not get_settings().ai_help_public:
        raise Forbidden("Sign in to use the help assistant")
    result = help_ai.answer(db, body.question, user=user)
    db.commit()
    return result


class FeedbackIn(BaseModel):
    helpful: bool
    note: str | None = Field(None, max_length=300)


@router.post("/ai/interactions/{interaction_id}/feedback")
@limiter.limit("20/minute")
def feedback(request: Request, interaction_id: uuid.UUID, body: FeedbackIn, db: DB, user: OptionalUser):
    row = db.get(AIInteraction, interaction_id)
    if row is None:
        raise NotFound("Answer not found")
    if row.user_id is not None and (user is None or user.id != row.user_id):
        raise Forbidden("You can only rate your own answers")
    row.helpful = body.helpful
    row.feedback_note = body.note
    db.commit()
    return {"ok": True}


@router.post("/admin/escalations/run", tags=["admin"])
def trigger_escalations(request: Request, db: DB, user: Annotated[User, Depends(require(P.SLA_MANAGE))]):
    """Run the SLA escalation sweep now (the background worker also runs it on an interval)."""
    res = run_escalations(db)
    audit.record(db, "sla.run_escalations", actor=user, after=res, request=request)
    db.commit()
    return res

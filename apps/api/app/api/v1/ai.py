"""AI endpoints: the Mayor Assistant (approved analytics functions only) and admin utilities."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from app.ai import assistant
from app.ai.providers import llm_enabled
from app.core.config import get_settings
from app.core.deps import DB, require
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
        "router": get_settings().llm_provider if llm_enabled() else "rules",
        "safety": [
            "Answers come only from approved, parameterised, read-only analytics functions.",
            "No SQL is generated or executed from model output.",
            "Every figure is computed from the database; the model never writes numbers.",
            "Citizen names and contact details are never returned.",
        ],
    }


@router.post("/ai/assistant")
@limiter.limit("30/minute")
def ask(request: Request, body: AskIn, db: DB, user: Annotated[User, Depends(require(P.AI_ASSISTANT))]):
    result = assistant.answer(db, user, body.question)
    audit.record(db, "ai.assistant_query", actor=user, entity_type="assistant", entity_id=None,
                 after={"function": result["function"], "params": result["params"], "router": result["routing"]["router"]}, request=request)
    db.commit()
    return result


@router.post("/admin/escalations/run", tags=["admin"])
def trigger_escalations(request: Request, db: DB, user: Annotated[User, Depends(require(P.SLA_MANAGE))]):
    """Run the SLA escalation sweep now (the background worker also runs it on an interval)."""
    res = run_escalations(db)
    audit.record(db, "sla.run_escalations", actor=user, after=res, request=request)
    db.commit()
    return res

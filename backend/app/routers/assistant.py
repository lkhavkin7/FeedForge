"""Assistant router (Section 5, 7.2, FR-07, FR-08). Both routes require a
valid session (Security boundary 1) — Section 7.2 step 1: "validate_session
required before any /summarize or /ask call."
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.article_cache import article_cache
from app.models.user import User
from app.routers.deps import get_current_user
from app.schemas.assistant import AskRequest, AssistantResponse, SummarizeRequest
from app.security.guards import SecurityConstraintException
from app.services.ai_assistant import AIAssistant

router = APIRouter(prefix="/assistant", tags=["assistant"])
_ai_assistant = AIAssistant()


def _get_article_or_404(article_id: str):
    article = article_cache.get_article_by_id(article_id)
    if article is None:
        raise HTTPException(status_code=404, detail="Article not found.")
    return article


@router.post("/summarize", response_model=AssistantResponse)
async def summarize(
    payload: SummarizeRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AssistantResponse:
    """Satisfies FR-07."""
    article = _get_article_or_404(payload.article_id)
    answer = await _ai_assistant.summarize(db, article=article, query=None, actor=str(current_user.id))
    return AssistantResponse(answer=answer)


@router.post("/ask", response_model=AssistantResponse)
async def ask(
    payload: AskRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AssistantResponse:
    """Satisfies FR-08, MUC-2."""
    article = _get_article_or_404(payload.article_id)
    try:
        answer = await _ai_assistant.summarize(db, article=article, query=payload.question, actor=str(current_user.id))
    except SecurityConstraintException:
        raise HTTPException(status_code=400, detail="Your question could not be processed.") from None
    return AssistantResponse(answer=answer)

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api.deps import get_rag_service
from app.core.security import require_api_key
from app.guardrails.input_validation import validate_question
from app.schemas.rag import RagAskRequest, RagAskResponse
from app.services.rag_service import RagService

router = APIRouter(prefix="/rag", tags=["rag"], dependencies=[Depends(require_api_key)])


@router.post("/ask", response_model=RagAskResponse)
def ask(
    payload: RagAskRequest, rag_service: RagService = Depends(get_rag_service)
) -> RagAskResponse:
    question = validate_question(payload.question)
    return rag_service.ask(question)

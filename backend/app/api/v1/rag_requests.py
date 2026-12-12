"""Read/review endpoints over `rag_requests` (Phase 7's Trace Explorer and
Human Review dashboard pages). `/rag/ask` itself (Phase 1) stays in
`app/api/v1/rag.py` - this module only ever reads what that endpoint
already persisted, plus the one write path needed for marking a request
reviewed.
"""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import get_db_session
from app.core.security import require_api_key
from app.repositories import rag_request_repository as repo
from app.schemas.rag_request import (
    RagRequestDetail,
    RagRequestListResponse,
    RagRequestSummary,
    ReviewRequest,
)

router = APIRouter(
    prefix="/rag-requests", tags=["rag-requests"], dependencies=[Depends(require_api_key)]
)


def _to_summary(request: object) -> RagRequestSummary:
    return RagRequestSummary.model_validate(request, from_attributes=True)


@router.get("", response_model=RagRequestListResponse)
def list_rag_requests_endpoint(
    status: str | None = None,
    requires_human_review: bool | None = None,
    unreviewed_only: bool = False,
    limit: int = 50,
    offset: int = 0,
    session: Session = Depends(get_db_session),
) -> RagRequestListResponse:
    items = repo.list_rag_requests(
        session,
        status=status,
        requires_human_review=requires_human_review,
        unreviewed_only=unreviewed_only,
        limit=limit,
        offset=offset,
    )
    total = repo.count_rag_requests(
        session,
        status=status,
        requires_human_review=requires_human_review,
        unreviewed_only=unreviewed_only,
    )
    return RagRequestListResponse(total=total, items=[_to_summary(r) for r in items])


@router.get("/{request_id}", response_model=RagRequestDetail)
def get_rag_request_endpoint(
    request_id: UUID, session: Session = Depends(get_db_session)
) -> RagRequestDetail:
    request = repo.get_rag_request(session, request_id)
    if request is None:
        raise HTTPException(status_code=404, detail=f"No rag_request found: {request_id}")
    return RagRequestDetail.model_validate(request, from_attributes=True)


@router.post("/{request_id}/review", response_model=RagRequestDetail)
def review_rag_request_endpoint(
    request_id: UUID, payload: ReviewRequest, session: Session = Depends(get_db_session)
) -> RagRequestDetail:
    request = repo.mark_reviewed(session, request_id=request_id, reviewed_by=payload.reviewed_by)
    if request is None:
        raise HTTPException(status_code=404, detail=f"No rag_request found: {request_id}")
    return RagRequestDetail.model_validate(request, from_attributes=True)

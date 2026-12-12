from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel


class RagRequestSummary(BaseModel):
    """List-row shape for the Trace Explorer / Human Review pages -
    everything needed for a table row, nothing that requires a second
    round trip.
    """

    id: UUID
    question: str
    status: str
    requires_human_review: bool
    reviewed_at: datetime | None
    reviewed_by: str | None
    llm_model: str
    embedding_model: str
    retrieval_mode: str
    total_duration_ms: float
    estimated_cost_usd: float | None
    observability_provider: str
    external_trace_id: str | None
    created_at: datetime


class RagRequestDetail(RagRequestSummary):
    answer: str
    retrieval_duration_ms: float
    generation_duration_ms: float
    prompt_tokens: int | None
    completion_tokens: int | None
    retrieved_document_ids: list[str]
    citation_chunk_ids: list[str]


class RagRequestListResponse(BaseModel):
    total: int
    items: list[RagRequestSummary]


class ReviewRequest(BaseModel):
    reviewed_by: str

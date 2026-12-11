from __future__ import annotations

from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, Field


class ResponseStatus(StrEnum):
    ANSWERED = "answered"
    INSUFFICIENT_EVIDENCE = "insufficient_evidence"
    CONFLICTING_EVIDENCE = "conflicting_evidence"
    HUMAN_REVIEW_REQUIRED = "human_review_required"
    REJECTED = "rejected"
    ERROR = "error"


class Citation(BaseModel):
    document_id: str
    chunk_id: str
    policy_version: str
    source: str


class LLMStructuredAnswer(BaseModel):
    """The shape every LLM provider must return.

    Kept separate from `RagAskResponse`: this is what we ask a model to
    produce (and validate with strict structured output); the API response
    adds fields (request_id, final status, retrieved-chunk metadata) that
    are derived afterward, not part of what the model itself decides.
    """

    answer: str
    citations: list[Citation] = Field(default_factory=list)
    requires_human_review: bool = False
    review_reason: str | None = None


class RagAskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)


class RetrievedChunkView(BaseModel):
    document_id: str
    chunk_id: str
    rank: int
    score: float
    source: str


class RagAskResponse(BaseModel):
    request_id: UUID
    answer: str
    citations: list[Citation] = Field(default_factory=list)
    status: ResponseStatus
    requires_human_review: bool = False
    review_reason: str | None = None
    retrieved_chunks: list[RetrievedChunkView] = Field(default_factory=list)
    prompt_tokens: int | None = None
    completion_tokens: int | None = None

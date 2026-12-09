"""Framework-free domain models for the RAG pipeline.

These are plain dataclasses, not Pydantic models - they represent internal
domain state (what the retriever and generator operate on), as distinct from
`app.schemas`, which defines the API's wire contracts.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from enum import StrEnum


class AccessClassification(StrEnum):
    PUBLIC = "public"
    INTERNAL = "internal"
    RESTRICTED = "restricted"


_ACCESS_RANK: dict[AccessClassification, int] = {
    AccessClassification.PUBLIC: 0,
    AccessClassification.INTERNAL: 1,
    AccessClassification.RESTRICTED: 2,
}


def allowed_classifications(max_classification: AccessClassification) -> list[AccessClassification]:
    """Classifications a caller cleared to `max_classification` may see.

    This is a provisional, single-parameter authorization hook for the
    retrieval layer (FR-02's "do not expose unauthorized documents to the
    LLM") - it is not full RBAC. Real identity-based roles land in Phase 8;
    until then, callers pass the ceiling explicitly rather than it being
    derived from an authenticated user.
    """
    ceiling = _ACCESS_RANK[max_classification]
    return [c for c, rank in _ACCESS_RANK.items() if rank <= ceiling]


class DocumentStatus(StrEnum):
    ACTIVE = "active"
    SUPERSEDED = "superseded"
    DRAFT = "draft"


@dataclass(frozen=True)
class DocumentMetadata:
    document_id: str
    title: str
    policy_category: str
    policy_version: str
    effective_date: date
    expiration_date: date | None
    lending_partner: str | None
    access_classification: AccessClassification
    status: DocumentStatus
    source_filename: str


@dataclass(frozen=True)
class Chunk:
    chunk_id: str
    document_id: str
    text: str
    metadata: DocumentMetadata


@dataclass(frozen=True)
class RetrievedChunk:
    chunk: Chunk
    score: float
    rank: int

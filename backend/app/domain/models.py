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

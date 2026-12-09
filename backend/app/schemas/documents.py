from __future__ import annotations

from datetime import date

from pydantic import BaseModel


class DocumentVersionSummary(BaseModel):
    policy_version: str
    title: str
    status: str
    is_deactivated: bool
    effective_date: date
    expiration_date: date | None
    lending_partner: str | None
    access_classification: str
    chunk_count: int


class DocumentDetail(BaseModel):
    document_id: str
    policy_category: str
    versions: list[DocumentVersionSummary]


class IngestResultItem(BaseModel):
    document_id: str
    policy_version: str
    status: str
    chunk_count: int


class IngestResponse(BaseModel):
    ingested: list[IngestResultItem]


class ReindexResponse(BaseModel):
    document_id: str
    chunks_reindexed: int


class DeactivateResponse(BaseModel):
    document_id: str
    versions_updated: int
    is_deactivated: bool

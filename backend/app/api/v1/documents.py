"""Document management endpoints (spec FR-01/§9).

`POST /documents` re-ingests the configured synthetic corpus directory
(`settings.policies_dir`) rather than accepting an arbitrary file upload -
our corpus is a static, version-controlled set of synthetic policy
documents, not user-uploaded content, so there is no real upload use case
to build against yet. This is the same idempotent operation
`scripts/ingest_documents.py` runs from the command line.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.api.deps import get_db_session
from app.core.config import Settings, get_settings
from app.core.security import require_api_key
from app.database.models import DocumentVersionORM
from app.providers.base import EmbeddingProvider
from app.repositories import document_repository as repo
from app.schemas.documents import (
    DeactivateResponse,
    DocumentDetail,
    DocumentVersionSummary,
    IngestResponse,
    IngestResultItem,
    ReindexResponse,
)
from app.services.document_service import DocumentIngestionService

router = APIRouter(prefix="/documents", tags=["documents"], dependencies=[Depends(require_api_key)])


def _get_embedding_provider(request: Request) -> EmbeddingProvider:
    return request.app.state.embedding_provider


def _version_summary(version: DocumentVersionORM) -> DocumentVersionSummary:
    return DocumentVersionSummary(
        policy_version=version.policy_version,
        title=version.title,
        status=version.status,
        is_deactivated=version.is_deactivated,
        effective_date=version.effective_date,
        expiration_date=version.expiration_date,
        lending_partner=version.lending_partner,
        access_classification=version.access_classification,
        chunk_count=len(version.chunks),
    )


@router.post("", response_model=IngestResponse, status_code=202)
def ingest_corpus(
    session: Session = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
    embedding_provider: EmbeddingProvider = Depends(_get_embedding_provider),
) -> IngestResponse:
    service = DocumentIngestionService(session, embedding_provider)
    results = service.ingest_directory(settings.policies_dir)
    return IngestResponse(
        ingested=[
            IngestResultItem(
                document_id=r.document_id,
                policy_version=r.policy_version,
                status=r.status,
                chunk_count=r.chunk_count,
            )
            for r in results
        ]
    )


@router.get("", response_model=list[DocumentDetail])
def list_documents(session: Session = Depends(get_db_session)) -> list[DocumentDetail]:
    documents = repo.list_documents(session)
    return [
        DocumentDetail(
            document_id=doc.document_id,
            policy_category=doc.policy_category,
            versions=[_version_summary(v) for v in doc.versions],
        )
        for doc in documents
    ]


@router.get("/{document_id}", response_model=DocumentDetail)
def get_document(document_id: str, session: Session = Depends(get_db_session)) -> DocumentDetail:
    document = repo.get_document(session, document_id)
    if document is None:
        raise HTTPException(status_code=404, detail=f"Unknown document_id: {document_id}")
    return DocumentDetail(
        document_id=document.document_id,
        policy_category=document.policy_category,
        versions=[_version_summary(v) for v in document.versions],
    )


@router.post("/{document_id}/reindex", response_model=ReindexResponse)
def reindex_document(
    document_id: str,
    session: Session = Depends(get_db_session),
    embedding_provider: EmbeddingProvider = Depends(_get_embedding_provider),
) -> ReindexResponse:
    service = DocumentIngestionService(session, embedding_provider)
    try:
        count = service.reindex_document(document_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return ReindexResponse(document_id=document_id, chunks_reindexed=count)


@router.post("/{document_id}/deactivate", response_model=DeactivateResponse)
def deactivate_document(
    document_id: str, session: Session = Depends(get_db_session)
) -> DeactivateResponse:
    updated = repo.set_deactivated(session, document_id, is_deactivated=True)
    if updated == 0:
        raise HTTPException(status_code=404, detail=f"Unknown document_id: {document_id}")
    return DeactivateResponse(
        document_id=document_id, versions_updated=updated, is_deactivated=True
    )

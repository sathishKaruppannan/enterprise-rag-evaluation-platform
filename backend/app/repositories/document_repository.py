"""Data access layer over the SQLAlchemy models in `app.database.models`.
Business logic (ingestion, retrieval) calls these functions rather than
building queries inline, so the query shapes are reusable and testable on
their own.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.database.models import DocumentChunkORM, DocumentORM, DocumentVersionORM
from app.domain.models import AccessClassification, DocumentStatus, allowed_classifications


def get_or_create_document(session: Session, document_id: str, policy_category: str) -> DocumentORM:
    document = session.get(DocumentORM, document_id)
    if document is None:
        document = DocumentORM(document_id=document_id, policy_category=policy_category)
        session.add(document)
        session.flush()
    return document


def get_version_by_natural_key(
    session: Session, document_id: str, policy_version: str
) -> DocumentVersionORM | None:
    return session.scalar(
        select(DocumentVersionORM).where(
            DocumentVersionORM.document_id == document_id,
            DocumentVersionORM.policy_version == policy_version,
        )
    )


def get_document(session: Session, document_id: str) -> DocumentORM | None:
    return session.scalar(
        select(DocumentORM)
        .where(DocumentORM.document_id == document_id)
        .options(selectinload(DocumentORM.versions).selectinload(DocumentVersionORM.chunks))
    )


def list_documents(session: Session) -> list[DocumentORM]:
    return list(
        session.scalars(
            select(DocumentORM)
            .options(selectinload(DocumentORM.versions))
            .order_by(DocumentORM.document_id)
        )
    )


def get_chunks_for_version(session: Session, document_version_id: object) -> list[DocumentChunkORM]:
    return list(
        session.scalars(
            select(DocumentChunkORM)
            .where(DocumentChunkORM.document_version_id == document_version_id)
            .order_by(DocumentChunkORM.chunk_index)
        )
    )


def set_deactivated(session: Session, document_id: str, is_deactivated: bool) -> int:
    """Marks every version of a document deactivated (or reactivated).
    Returns the number of versions updated.
    """
    versions = list(
        session.scalars(
            select(DocumentVersionORM).where(DocumentVersionORM.document_id == document_id)
        )
    )
    for version in versions:
        version.is_deactivated = is_deactivated
    session.flush()
    return len(versions)


@dataclass(frozen=True)
class RetrievalFilters:
    top_k: int
    as_of: date
    max_access_classification: AccessClassification
    lending_partner: str | None = None


def _eligible_chunks_query(filters: RetrievalFilters):
    query = (
        select(DocumentChunkORM)
        .join(DocumentVersionORM, DocumentChunkORM.document_version_id == DocumentVersionORM.id)
        .where(
            DocumentVersionORM.status == DocumentStatus.ACTIVE,
            DocumentVersionORM.is_deactivated.is_(False),
            DocumentVersionORM.effective_date <= filters.as_of,
            (DocumentVersionORM.expiration_date.is_(None))
            | (DocumentVersionORM.expiration_date >= filters.as_of),
            DocumentVersionORM.access_classification.in_(
                [c.value for c in allowed_classifications(filters.max_access_classification)]
            ),
        )
        .options(selectinload(DocumentChunkORM.version).selectinload(DocumentVersionORM.document))
    )
    if filters.lending_partner is not None:
        query = query.where(
            (DocumentVersionORM.lending_partner.is_(None))
            | (DocumentVersionORM.lending_partner == filters.lending_partner)
        )
    return query


def semantic_search(
    session: Session, query_embedding: list[float], filters: RetrievalFilters
) -> list[tuple[DocumentChunkORM, float]]:
    """Returns (chunk, cosine_distance) ordered by ascending distance
    (closer = more similar), limited to `filters.top_k`.
    """
    distance = DocumentChunkORM.embedding.cosine_distance(query_embedding)
    query = (
        _eligible_chunks_query(filters)
        .where(DocumentChunkORM.embedding.is_not(None))
        .order_by(distance)
        .limit(filters.top_k)
        .add_columns(distance)
    )
    return [(row[0], row[1]) for row in session.execute(query).all()]


def keyword_search(
    session: Session, query_text: str, filters: RetrievalFilters
) -> list[tuple[DocumentChunkORM, float]]:
    """Returns (chunk, ts_rank) ordered by descending rank, limited to
    `filters.top_k`. Rows that don't match the tsquery at all are excluded.
    """
    tsvector = func.to_tsvector("english", DocumentChunkORM.text)
    tsquery = func.websearch_to_tsquery("english", query_text)
    rank = func.ts_rank(tsvector, tsquery)
    query = (
        _eligible_chunks_query(filters)
        .where(tsvector.op("@@")(tsquery))
        .order_by(rank.desc())
        .limit(filters.top_k)
        .add_columns(rank)
    )
    return [(row[0], row[1]) for row in session.execute(query).all()]

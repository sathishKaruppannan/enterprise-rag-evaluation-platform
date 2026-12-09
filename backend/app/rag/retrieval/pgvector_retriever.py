"""Phase 2 primary retrieval path (ADR 0002): semantic search via pgvector,
keyword search via PostgreSQL full-text search, merged by Reciprocal Rank
Fusion (RRF). Converts persisted `DocumentChunkORM` rows back into the same
domain `RetrievedChunk` type the Phase 1 in-memory retriever produces, so
`GroundedAnswerGenerator` and `RagService` work unchanged against either
retrieval backend.
"""

from __future__ import annotations

from datetime import date

from sqlalchemy.orm import Session, sessionmaker

from app.database.models import DocumentChunkORM
from app.domain.models import (
    AccessClassification,
    Chunk,
    DocumentMetadata,
    DocumentStatus,
    RetrievedChunk,
)
from app.providers.base import EmbeddingProvider
from app.repositories.document_repository import RetrievalFilters, keyword_search, semantic_search

_RRF_K = 60  # standard Reciprocal Rank Fusion smoothing constant


def _to_domain_chunk(orm_chunk: DocumentChunkORM) -> Chunk:
    version = orm_chunk.version
    metadata = DocumentMetadata(
        document_id=version.document_id,
        title=version.title,
        policy_category=version.document.policy_category,
        policy_version=version.policy_version,
        effective_date=version.effective_date,
        expiration_date=version.expiration_date,
        lending_partner=version.lending_partner,
        access_classification=AccessClassification(version.access_classification),
        status=DocumentStatus(version.status),
        source_filename=version.source_filename,
    )
    return Chunk(
        chunk_id=orm_chunk.id,
        document_id=version.document_id,
        text=orm_chunk.text,
        metadata=metadata,
    )


class PgVectorHybridRetriever:
    def __init__(
        self,
        session_factory: sessionmaker[Session],
        embedding_provider: EmbeddingProvider,
    ) -> None:
        self._session_factory = session_factory
        self._embedding_provider = embedding_provider

    def retrieve(
        self,
        query: str,
        *,
        top_k: int = 5,
        min_score: float = 0.15,
        max_access_classification: AccessClassification = AccessClassification.INTERNAL,
        lending_partner: str | None = None,
        as_of: date | None = None,
    ) -> list[RetrievedChunk]:
        filters = RetrievalFilters(
            top_k=max(top_k * 3, top_k),  # over-fetch each leg before RRF merge
            as_of=as_of or date.today(),
            max_access_classification=max_access_classification,
            lending_partner=lending_partner,
        )
        (query_embedding,) = self._embedding_provider.embed([query])

        with self._session_factory() as session:
            semantic_hits = semantic_search(session, query_embedding, filters)
            keyword_hits = keyword_search(session, query, filters)

            rrf_scores: dict[str, float] = {}
            chunks_by_id: dict[str, DocumentChunkORM] = {}
            for rank, (chunk, _distance) in enumerate(semantic_hits, start=1):
                rrf_scores[chunk.id] = rrf_scores.get(chunk.id, 0.0) + 1.0 / (_RRF_K + rank)
                chunks_by_id[chunk.id] = chunk
            for rank, (chunk, _ts_rank) in enumerate(keyword_hits, start=1):
                rrf_scores[chunk.id] = rrf_scores.get(chunk.id, 0.0) + 1.0 / (_RRF_K + rank)
                chunks_by_id[chunk.id] = chunk

            ranked_ids = sorted(rrf_scores, key=lambda cid: rrf_scores[cid], reverse=True)
            # RRF scores aren't on a 0..1 cosine-similarity scale; normalize
            # against the best score in this result set so `min_score`
            # behaves consistently with the in-memory retriever's threshold.
            best = rrf_scores[ranked_ids[0]] if ranked_ids else 0.0
            results: list[RetrievedChunk] = []
            for i, chunk_id in enumerate(ranked_ids[:top_k]):
                normalized = rrf_scores[chunk_id] / best if best > 0 else 0.0
                if normalized < min_score:
                    break
                results.append(
                    RetrievedChunk(
                        chunk=_to_domain_chunk(chunks_by_id[chunk_id]),
                        score=round(normalized, 4),
                        rank=i + 1,
                    )
                )
            return results

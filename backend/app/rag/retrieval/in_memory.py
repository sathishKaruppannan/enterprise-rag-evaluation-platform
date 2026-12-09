"""Phase 1 educational-baseline retriever: loads the synthetic policy corpus
into memory and ranks chunks by cosine similarity against the query
embedding. Replaced as the primary retrieval path by pgvector + hybrid
search in Phase 2 (see ADR 0002); this keeps its role afterward as the fast
local/offline fallback, not as the production retrieval path.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

from app.domain.models import Chunk, DocumentStatus, RetrievedChunk
from app.providers.base import EmbeddingProvider
from app.rag.chunking.sectioning import split_into_sections
from app.rag.ingestion.parser import iter_corpus_files, parse_document


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


@dataclass
class _IndexedChunk:
    chunk: Chunk
    embedding: list[float]


class InMemoryRetriever:
    def __init__(self, embedding_provider: EmbeddingProvider) -> None:
        self._embedding_provider = embedding_provider
        self._index: list[_IndexedChunk] = []

    @property
    def is_loaded(self) -> bool:
        return bool(self._index)

    def load_corpus(self, documents_dir: Path) -> int:
        chunks: list[Chunk] = []
        for path in iter_corpus_files(documents_dir):
            metadata, body, _content_hash = parse_document(path)
            if metadata.status is not DocumentStatus.ACTIVE:
                # Superseded/draft documents exist in data/policies for later
                # evaluation scenarios (FR-01); Phase 1 retrieval only serves
                # the current, active policy set. Version-aware filtering by
                # effective date is a Phase 2 concern (ADR 0002).
                continue
            for i, section in enumerate(split_into_sections(body)):
                chunks.append(
                    Chunk(
                        chunk_id=f"{metadata.document_id}-C{i + 1:02d}",
                        document_id=metadata.document_id,
                        text=section,
                        metadata=metadata,
                    )
                )

        if not chunks:
            self._index = []
            return 0

        embeddings = self._embedding_provider.embed([c.text for c in chunks])
        self._index = [
            _IndexedChunk(chunk=chunk, embedding=embedding)
            for chunk, embedding in zip(chunks, embeddings, strict=True)
        ]
        return len(self._index)

    def retrieve(
        self, query: str, *, top_k: int = 5, min_score: float = 0.15
    ) -> list[RetrievedChunk]:
        if not self._index:
            return []
        (query_embedding,) = self._embedding_provider.embed([query])
        scored = [
            (indexed.chunk, _cosine_similarity(query_embedding, indexed.embedding))
            for indexed in self._index
        ]
        above_threshold = [pair for pair in scored if pair[1] >= min_score]
        above_threshold.sort(key=lambda pair: pair[1], reverse=True)
        return [
            RetrievedChunk(chunk=chunk, score=score, rank=i + 1)
            for i, (chunk, score) in enumerate(above_threshold[:top_k])
        ]

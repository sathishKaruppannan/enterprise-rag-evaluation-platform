"""Deterministic, network-free providers used whenever no live OpenAI
credentials are configured (see `PROVIDER_MODE` in app.core.config).

These exist so the app, its test suite, and default CI never require a
paid API key - a non-negotiable per CLAUDE.md. They are NOT a semantic
embedding model: `MockEmbeddingProvider` uses a deterministic hashing
vectorizer (lexical overlap, not learned semantics), which is sufficient to
exercise the full retrieval -> generation -> validation pipeline
deterministically, but must never be mistaken for real evaluation evidence.
"""

from __future__ import annotations

import hashlib

from app.domain.models import RetrievedChunk
from app.providers.base import GenerationUsage
from app.schemas.rag import Citation, LLMStructuredAnswer

_VECTOR_DIM = 4096

# A small stopword list so near-universal filler words don't swamp the
# lexical-overlap signal this mock relies on - without it, "the"/"is"/"for"
# dominate cosine similarity across every chunk regardless of topic.
_STOPWORDS = frozenset(
    """
    a an the is are was were be been being to of in on at by for with
    and or but if then than so as from into about this that these those
    it its it's he she they them his her their our your my i we you
    not no do does did can could will would should shall must may might
    what which who whom when where why how all any each more most other
    some such only own same
    """.split()
)


def _tokenize(text: str) -> list[str]:
    tokens = (raw.strip(".,?!;:()\"'`") for raw in text.lower().split())
    return [token for token in tokens if token and token not in _STOPWORDS]


def _hash_embedding(text: str, dim: int = _VECTOR_DIM) -> list[float]:
    vector = [0.0] * dim
    for token in _tokenize(text):
        digest = int(hashlib.sha256(token.encode("utf-8")).hexdigest(), 16)
        index = digest % dim
        sign = 1.0 if (digest // dim) % 2 == 0 else -1.0
        vector[index] += sign
    norm = sum(v * v for v in vector) ** 0.5
    if norm == 0:
        return vector
    return [v / norm for v in vector]


class MockEmbeddingProvider:
    """`dim` must match the pgvector column width when used against the
    persistent retriever (`settings.embedding_dimension`, default 1536, to
    stay interchangeable with a live `text-embedding-3-small`). The Phase 1
    in-memory retriever doesn't have that constraint, so it can use any dim.
    """

    model_name = "mock-hashing-embedding-v1"

    def __init__(self, dim: int = _VECTOR_DIM) -> None:
        self._dim = dim

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [_hash_embedding(text, dim=self._dim) for text in texts]


class MockLLMProvider:
    """Always cites exactly the top-ranked retrieved chunk - never a chunk
    outside the provided context - so the citation-grounding invariant is
    exercised the same way a well-behaved live model would satisfy it.
    """

    model_name = "mock-llm-v1"

    def generate_structured_answer(
        self, *, question: str, context: list[RetrievedChunk]
    ) -> tuple[LLMStructuredAnswer, GenerationUsage]:
        if not context:
            return (
                LLMStructuredAnswer(
                    answer="No retrieved evidence was provided to answer this question.",
                    citations=[],
                    requires_human_review=False,
                    review_reason=None,
                ),
                GenerationUsage(),
            )
        top = context[0]
        body_lines = [
            line
            for line in top.chunk.text.strip().splitlines()
            if line.strip() and not line.startswith("#")
        ]
        snippet = (body_lines[0] if body_lines else top.chunk.text.strip())[:300]
        return (
            LLMStructuredAnswer(
                answer=f"Based on {top.chunk.metadata.title}: {snippet}",
                citations=[
                    Citation(
                        document_id=top.chunk.document_id,
                        chunk_id=top.chunk.chunk_id,
                        policy_version=top.chunk.metadata.policy_version,
                        source=top.chunk.metadata.source_filename,
                    )
                ],
                requires_human_review=False,
                review_reason=None,
            ),
            GenerationUsage(),
        )

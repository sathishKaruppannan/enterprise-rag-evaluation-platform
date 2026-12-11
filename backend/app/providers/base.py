"""Provider protocols. Business logic (services, generation, retrieval)
depends only on these, never on a concrete SDK - see ADR 0004 and
CLAUDE.md rule 9 (dependency injection for all external services).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from app.domain.models import RetrievedChunk
from app.schemas.rag import LLMStructuredAnswer


@dataclass(frozen=True)
class GenerationUsage:
    """Token usage for one generation call, when the provider can report
    it. Mock providers return all-`None` - there is no real cost to
    report, and `None` must never be presented as `0` (CLAUDE.md rule 4).
    Embedding-call token usage is intentionally not tracked here - it
    would require changing `EmbeddingProvider.embed`'s signature across
    every retrieval/ingestion call site for a cost signal that's rarely
    the dominant one; documented as a known scope limit in ADR 0008.
    """

    prompt_tokens: int | None = None
    completion_tokens: int | None = None


class EmbeddingProvider(Protocol):
    model_name: str

    def embed(self, texts: list[str]) -> list[list[float]]: ...


class LLMProvider(Protocol):
    model_name: str

    def generate_structured_answer(
        self, *, question: str, context: list[RetrievedChunk]
    ) -> tuple[LLMStructuredAnswer, GenerationUsage]: ...

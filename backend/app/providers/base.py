"""Provider protocols. Business logic (services, generation, retrieval)
depends only on these, never on a concrete SDK - see ADR 0004 and
CLAUDE.md rule 9 (dependency injection for all external services).
"""

from __future__ import annotations

from typing import Protocol

from app.domain.models import RetrievedChunk
from app.schemas.rag import LLMStructuredAnswer


class EmbeddingProvider(Protocol):
    model_name: str

    def embed(self, texts: list[str]) -> list[list[float]]: ...


class LLMProvider(Protocol):
    model_name: str

    def generate_structured_answer(
        self, *, question: str, context: list[RetrievedChunk]
    ) -> LLMStructuredAnswer: ...

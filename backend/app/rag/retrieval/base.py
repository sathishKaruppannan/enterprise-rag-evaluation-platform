from __future__ import annotations

from typing import Protocol

from app.domain.models import RetrievedChunk


class Retriever(Protocol):
    def retrieve(
        self, query: str, *, top_k: int = 5, min_score: float = 0.15
    ) -> list[RetrievedChunk]: ...

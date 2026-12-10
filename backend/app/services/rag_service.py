from __future__ import annotations

import uuid

from app.domain.models import RetrievedChunk
from app.providers.base import LLMProvider
from app.rag.generation.generator import GroundedAnswerGenerator
from app.rag.retrieval.base import Retriever
from app.schemas.rag import RagAskResponse, ResponseStatus, RetrievedChunkView


class RagService:
    """Orchestrates retrieval -> generation -> response assembly for the
    online request path. Works against either retrieval backend
    (`InMemoryRetriever` or `PgVectorHybridRetriever`) through the
    `Retriever` protocol - evaluation (RAGAS/deterministic) is intentionally
    not invoked here - it runs asynchronously from Phase 3/5 onward so
    ordinary requests never wait on it (ADR 0005).
    """

    def __init__(
        self,
        retriever: Retriever,
        llm_provider: LLMProvider,
        *,
        top_k: int,
        min_score: float,
    ) -> None:
        self._retriever = retriever
        self._generator = GroundedAnswerGenerator(llm_provider)
        self._top_k = top_k
        self._min_score = min_score

    def ask(self, question: str) -> RagAskResponse:
        return self.ask_with_context(question)[0]

    def ask_with_context(self, question: str) -> tuple[RagAskResponse, list[RetrievedChunk]]:
        """Like `ask`, but also returns the raw retrieved chunks (including
        chunk text) rather than just the API-shaped response. The HTTP
        endpoint only needs the response; the evaluation pipeline
        (`app/services/evaluation_service.py`) needs the actual retrieved
        text too, to pass as RAGAS's `retrieved_contexts` - the flattened
        `RetrievedChunkView` in `RagAskResponse` deliberately omits chunk
        text to keep the API payload small, so this is where that text
        stays available instead of being re-fetched from the DB a second
        time.
        """
        request_id = uuid.uuid4()
        retrieved = self._retriever.retrieve(question, top_k=self._top_k, min_score=self._min_score)

        if not retrieved:
            response = RagAskResponse(
                request_id=request_id,
                answer=(
                    "There is not enough retrieved evidence in the policy corpus "
                    "to answer this question."
                ),
                citations=[],
                status=ResponseStatus.INSUFFICIENT_EVIDENCE,
                requires_human_review=False,
                review_reason=None,
                retrieved_chunks=[],
            )
            return response, []

        generated = self._generator.generate(question=question, retrieved=retrieved)

        response = RagAskResponse(
            request_id=request_id,
            answer=generated.answer,
            citations=generated.citations,
            status=generated.status,
            requires_human_review=generated.requires_human_review,
            review_reason=generated.review_reason,
            retrieved_chunks=[
                RetrievedChunkView(
                    document_id=c.chunk.document_id,
                    chunk_id=c.chunk.chunk_id,
                    rank=c.rank,
                    score=round(c.score, 4),
                    source=c.chunk.metadata.source_filename,
                )
                for c in retrieved
            ],
        )
        return response, retrieved

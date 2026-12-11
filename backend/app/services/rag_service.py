from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field

from app.domain.models import RetrievedChunk
from app.providers.base import GenerationUsage, LLMProvider
from app.rag.generation.generator import GroundedAnswerGenerator
from app.rag.retrieval.base import Retriever
from app.schemas.rag import RagAskResponse, ResponseStatus, RetrievedChunkView


@dataclass(frozen=True)
class RequestTelemetry:
    """Timing and usage for one request, independent of whether any
    observability provider is enabled - `app/api/v1/rag.py` persists this
    to the `rag_requests` table and passes it to the observability
    provider, but `RagService` itself has no knowledge of either.
    """

    retrieval_duration_ms: float
    generation_duration_ms: float
    total_duration_ms: float
    usage: GenerationUsage = field(default_factory=GenerationUsage)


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
        return self.ask_with_telemetry(question)[0]

    def ask_with_context(self, question: str) -> tuple[RagAskResponse, list[RetrievedChunk]]:
        """Like `ask`, but also returns the raw retrieved chunks (including
        chunk text) rather than just the API-shaped response - used by
        `EvaluationService`, which needs the actual retrieved text to pass
        as RAGAS's `retrieved_contexts`.
        """
        response, retrieved, _telemetry = self.ask_with_telemetry(question)
        return response, retrieved

    def ask_with_telemetry(
        self, question: str
    ) -> tuple[RagAskResponse, list[RetrievedChunk], RequestTelemetry]:
        """The full-detail variant, used by the API endpoint
        (`app/api/v1/rag.py`) to persist a `rag_requests` row and report
        to the observability provider.
        """
        request_id = uuid.uuid4()

        retrieval_start = time.monotonic()
        retrieved = self._retriever.retrieve(question, top_k=self._top_k, min_score=self._min_score)
        retrieval_duration_ms = (time.monotonic() - retrieval_start) * 1000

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
            telemetry = RequestTelemetry(
                retrieval_duration_ms=retrieval_duration_ms,
                generation_duration_ms=0.0,
                total_duration_ms=retrieval_duration_ms,
            )
            return response, [], telemetry

        generation_start = time.monotonic()
        generated = self._generator.generate(question=question, retrieved=retrieved)
        generation_duration_ms = (time.monotonic() - generation_start) * 1000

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
            prompt_tokens=generated.usage.prompt_tokens,
            completion_tokens=generated.usage.completion_tokens,
        )
        telemetry = RequestTelemetry(
            retrieval_duration_ms=retrieval_duration_ms,
            generation_duration_ms=generation_duration_ms,
            total_duration_ms=retrieval_duration_ms + generation_duration_ms,
            usage=generated.usage,
        )
        return response, retrieved, telemetry

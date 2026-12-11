"""Grounded answer generation + citation validation.

The key invariant (spec FR-03): citations must reference chunks that were
actually retrieved for this request. This is enforced here in code against
whatever the LLM provider claims - trusting the model's own citation list
would defeat the point of validating it, and a provider (mock or live) that
returns a citation outside the retrieved set is treated as having produced
unverifiable output, not as having made an answerable claim.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.domain.models import RetrievedChunk
from app.providers.base import GenerationUsage, LLMProvider
from app.schemas.rag import Citation, ResponseStatus


@dataclass
class GeneratedAnswer:
    answer: str
    citations: list[Citation]
    status: ResponseStatus
    requires_human_review: bool
    review_reason: str | None
    usage: GenerationUsage


class GroundedAnswerGenerator:
    def __init__(self, llm_provider: LLMProvider) -> None:
        self._llm_provider = llm_provider

    def generate(self, *, question: str, retrieved: list[RetrievedChunk]) -> GeneratedAnswer:
        retrieved_by_chunk_id = {c.chunk.chunk_id: c.chunk for c in retrieved}
        raw, usage = self._llm_provider.generate_structured_answer(
            question=question, context=retrieved
        )

        valid_citations: list[Citation] = []
        fabricated_chunk_ids: list[str] = []
        for citation in raw.citations:
            chunk = retrieved_by_chunk_id.get(citation.chunk_id)
            if chunk is None or chunk.document_id != citation.document_id:
                fabricated_chunk_ids.append(citation.chunk_id)
                continue
            valid_citations.append(citation)

        if fabricated_chunk_ids:
            return GeneratedAnswer(
                answer=raw.answer,
                citations=valid_citations,
                status=ResponseStatus.HUMAN_REVIEW_REQUIRED,
                requires_human_review=True,
                review_reason=(
                    "LLM provider returned citation(s) not present in retrieved "
                    f"evidence: {', '.join(fabricated_chunk_ids)}"
                ),
                usage=usage,
            )

        if raw.requires_human_review:
            return GeneratedAnswer(
                answer=raw.answer,
                citations=valid_citations,
                status=ResponseStatus.HUMAN_REVIEW_REQUIRED,
                requires_human_review=True,
                review_reason=raw.review_reason,
                usage=usage,
            )

        if not valid_citations:
            return GeneratedAnswer(
                answer=raw.answer,
                citations=[],
                status=ResponseStatus.INSUFFICIENT_EVIDENCE,
                requires_human_review=False,
                review_reason=None,
                usage=usage,
            )

        return GeneratedAnswer(
            answer=raw.answer,
            citations=valid_citations,
            status=ResponseStatus.ANSWERED,
            requires_human_review=False,
            review_reason=None,
            usage=usage,
        )

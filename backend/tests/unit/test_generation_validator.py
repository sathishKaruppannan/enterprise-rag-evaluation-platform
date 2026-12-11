from __future__ import annotations

from datetime import date

from app.domain.models import (
    AccessClassification,
    Chunk,
    DocumentMetadata,
    DocumentStatus,
    RetrievedChunk,
)
from app.providers.base import GenerationUsage
from app.rag.generation.generator import GroundedAnswerGenerator
from app.schemas.rag import Citation, LLMStructuredAnswer, ResponseStatus


def _make_retrieved_chunk(
    chunk_id: str = "CREDIT-001-C01", document_id: str = "CREDIT-001"
) -> RetrievedChunk:
    metadata = DocumentMetadata(
        document_id=document_id,
        title="Credit Eligibility Policy",
        policy_category="credit_eligibility",
        policy_version="2.0",
        effective_date=date(2026, 1, 1),
        expiration_date=None,
        lending_partner=None,
        access_classification=AccessClassification.INTERNAL,
        status=DocumentStatus.ACTIVE,
        source_filename="credit_eligibility_policy_v2.md",
    )
    chunk = Chunk(
        chunk_id=chunk_id,
        document_id=document_id,
        text="The minimum credit score is 620.",
        metadata=metadata,
    )
    return RetrievedChunk(chunk=chunk, score=0.9, rank=1)


class _StubLLMProvider:
    model_name = "stub"

    def __init__(self, answer: LLMStructuredAnswer) -> None:
        self._answer = answer

    def generate_structured_answer(
        self, *, question: str, context: list[RetrievedChunk]
    ) -> tuple[LLMStructuredAnswer, GenerationUsage]:
        return self._answer, GenerationUsage(prompt_tokens=42, completion_tokens=7)


def test_valid_citation_marks_answered() -> None:
    retrieved = [_make_retrieved_chunk()]
    raw = LLMStructuredAnswer(
        answer="The minimum credit score is 620.",
        citations=[
            Citation(
                document_id="CREDIT-001",
                chunk_id="CREDIT-001-C01",
                policy_version="2.0",
                source="credit_eligibility_policy_v2.md",
            )
        ],
    )
    generator = GroundedAnswerGenerator(_StubLLMProvider(raw))
    result = generator.generate(question="What is the minimum credit score?", retrieved=retrieved)
    assert result.status == ResponseStatus.ANSWERED
    assert result.citations == raw.citations
    assert result.requires_human_review is False
    assert result.usage == GenerationUsage(prompt_tokens=42, completion_tokens=7)


def test_fabricated_citation_forces_human_review() -> None:
    retrieved = [_make_retrieved_chunk()]
    raw = LLMStructuredAnswer(
        answer="Some answer citing evidence that was never retrieved.",
        citations=[
            Citation(
                document_id="DEALER-001",
                chunk_id="DEALER-001-C99",
                policy_version="1.0",
                source="dealer_eligibility_policy.md",
            )
        ],
    )
    generator = GroundedAnswerGenerator(_StubLLMProvider(raw))
    result = generator.generate(question="irrelevant", retrieved=retrieved)
    assert result.status == ResponseStatus.HUMAN_REVIEW_REQUIRED
    assert result.citations == []
    assert result.review_reason is not None
    assert "DEALER-001-C99" in result.review_reason


def test_no_citations_marks_insufficient_evidence() -> None:
    retrieved = [_make_retrieved_chunk()]
    raw = LLMStructuredAnswer(answer="I cannot find this in the provided evidence.", citations=[])
    generator = GroundedAnswerGenerator(_StubLLMProvider(raw))
    result = generator.generate(question="irrelevant", retrieved=retrieved)
    assert result.status == ResponseStatus.INSUFFICIENT_EVIDENCE


def test_llm_requested_human_review_is_honored() -> None:
    retrieved = [_make_retrieved_chunk()]
    raw = LLMStructuredAnswer(
        answer="Two retrieved documents disagree on the minimum credit score.",
        citations=[
            Citation(
                document_id="CREDIT-001",
                chunk_id="CREDIT-001-C01",
                policy_version="2.0",
                source="credit_eligibility_policy_v2.md",
            )
        ],
        requires_human_review=True,
        review_reason="Conflicting policy versions were retrieved.",
    )
    generator = GroundedAnswerGenerator(_StubLLMProvider(raw))
    result = generator.generate(question="irrelevant", retrieved=retrieved)
    assert result.status == ResponseStatus.HUMAN_REVIEW_REQUIRED
    assert result.review_reason == "Conflicting policy versions were retrieved."

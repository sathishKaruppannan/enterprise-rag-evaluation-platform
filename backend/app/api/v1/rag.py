from __future__ import annotations

import logging

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_db_session, get_observability_provider, get_rag_service
from app.core.config import Settings, get_settings
from app.core.security import require_api_key
from app.guardrails.input_validation import validate_question
from app.observability.base import ObservabilityProvider, SpanRecord
from app.observability.pricing import estimate_generation_cost_usd
from app.repositories.outbox_repository import create_outbox_event
from app.repositories.rag_request_repository import create_rag_request, set_external_trace_id
from app.schemas.rag import RagAskRequest, RagAskResponse
from app.services.rag_service import RagService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/rag", tags=["rag"], dependencies=[Depends(require_api_key)])


def _best_effort_commit(session: Session, *, what: str) -> None:
    """Persistence and trace export must never fail a successful request -
    the user already has their answer. Even the rollback itself is
    guarded: if the connection is the thing that's broken (e.g. Postgres
    unreachable), calling `.rollback()` on it can raise too, and that must
    not propagate either (CLAUDE.md; spec FR-08's export-failure
    requirement; `tests/unit/test_rag_ask_resilience.py`).
    """
    try:
        session.commit()
    except Exception:
        logger.warning("Failed to commit %s - request is unaffected.", what, exc_info=True)
        try:
            session.rollback()
        except Exception:
            logger.warning("Session rollback also failed after %s.", what, exc_info=True)


@router.post("/ask", response_model=RagAskResponse)
def ask(
    payload: RagAskRequest,
    rag_service: RagService = Depends(get_rag_service),
    session: Session = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
    observability_provider: ObservabilityProvider = Depends(get_observability_provider),
) -> RagAskResponse:
    question = validate_question(payload.question)
    response, retrieved, telemetry = rag_service.ask_with_telemetry(question)

    cost_usd = estimate_generation_cost_usd(
        settings.llm_generation_model,
        prompt_tokens=telemetry.usage.prompt_tokens,
        completion_tokens=telemetry.usage.completion_tokens,
    )

    try:
        rag_request = create_rag_request(
            session,
            request_id=response.request_id,
            question=question,
            answer=response.answer,
            status=response.status.value,
            requires_human_review=response.requires_human_review,
            retrieval_mode=settings.retrieval_mode,
            llm_model=settings.llm_generation_model,
            embedding_model=settings.embedding_model,
            retrieved_document_ids=[c.chunk.document_id for c in retrieved],
            retrieved_chunk_ids=[c.chunk.chunk_id for c in retrieved],
            citation_chunk_ids=[c.chunk_id for c in response.citations],
            prompt_tokens=telemetry.usage.prompt_tokens,
            completion_tokens=telemetry.usage.completion_tokens,
            estimated_cost_usd=cost_usd,
            retrieval_duration_ms=telemetry.retrieval_duration_ms,
            generation_duration_ms=telemetry.generation_duration_ms,
            total_duration_ms=telemetry.total_duration_ms,
            observability_provider=observability_provider.name,
            external_trace_id=None,
        )
        # Written in the same transaction as the row above, and committed
        # together right after - this is what makes the outbox pattern
        # transactional (ADR 0005): a crash after this commit can never
        # lose the evaluation job, and a crash before it never queues a
        # job for a request that doesn't durably exist yet.
        create_outbox_event(session, rag_request_id=rag_request.id)
    except Exception:
        logger.warning(
            "Failed to build rag_requests row or outbox event - request is unaffected.",
            exc_info=True,
        )
    _best_effort_commit(session, what="rag_requests row and outbox event")

    try:
        trace_id = observability_provider.record_request_trace(
            correlation_id=str(response.request_id),
            request_name="rag_ask",
            inputs={"question": question},
            outputs={"answer": response.answer, "status": response.status.value},
            spans=[
                SpanRecord(
                    name="retrieve",
                    run_type="retriever",
                    inputs={"question": question},
                    outputs={"retrieved_document_ids": [c.chunk.document_id for c in retrieved]},
                    duration_ms=telemetry.retrieval_duration_ms,
                ),
                SpanRecord(
                    name="generate",
                    run_type="llm",
                    inputs={"question": question, "retrieved_chunk_count": len(retrieved)},
                    outputs={"answer": response.answer},
                    duration_ms=telemetry.generation_duration_ms,
                    prompt_tokens=telemetry.usage.prompt_tokens,
                    completion_tokens=telemetry.usage.completion_tokens,
                    cost_usd=cost_usd,
                ),
            ],
            duration_ms=telemetry.total_duration_ms,
        )
    except Exception:
        logger.warning("Observability trace export failed - request is unaffected.", exc_info=True)
        trace_id = None

    if trace_id:
        try:
            set_external_trace_id(session, request_id=response.request_id, trace_id=trace_id)
        except Exception:
            logger.warning(
                "Failed to record external_trace_id - request is unaffected.", exc_info=True
            )
        _best_effort_commit(session, what="external_trace_id")

    return response

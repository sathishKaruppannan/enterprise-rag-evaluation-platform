"""The actual evaluation logic for a live `/rag/ask` request, kept as a
plain async function separate from the Celery task wrapper
(`app/workers/evaluation_tasks.py`) so it's directly unit-testable without
Celery, a broker, or a worker process.

Unlike Phase 3's golden-dataset evaluation (which *re-runs* retrieval and
generation for a case that has no prior answer), this evaluates the
*already-persisted* answer a real user actually saw - re-running
generation would risk scoring a different answer than the one that went
out, and would cost a second LLM call for no reason. Only reference-free
metrics apply here (no golden `reference`/`expected_document_ids` exists
for an arbitrary live question): `citation_validity`,
`unauthorized_retrieval_rate`, and RAGAS's `Faithfulness`/`AnswerRelevancy`.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import (
    DocumentChunkORM,
    DocumentVersionORM,
    EvaluationRunORM,
    EvaluationScoreORM,
    OutboxEventORM,
    RagRequestORM,
)
from app.domain.models import AccessClassification
from app.evaluation.deterministic import metrics as det
from app.evaluation.ragas.adapter import RagasEvaluator


class OutboxEventNotFoundError(Exception):
    pass


def _retrieved_access_classifications(session: Session, document_ids: list[str]) -> list[str]:
    if not document_ids:
        return []
    rows = session.execute(
        select(DocumentVersionORM.access_classification).where(
            DocumentVersionORM.document_id.in_(document_ids),
            DocumentVersionORM.status == "active",
        )
    ).all()
    return [row[0] for row in rows]


def _ordered_chunk_texts(session: Session, chunk_ids: list[str]) -> list[str]:
    if not chunk_ids:
        return []
    chunks = session.scalars(
        select(DocumentChunkORM).where(DocumentChunkORM.id.in_(chunk_ids))
    ).all()
    text_by_id = {c.id: c.text for c in chunks}
    return [text_by_id[cid] for cid in chunk_ids if cid in text_by_id]


async def evaluate_rag_request(
    session: Session,
    *,
    outbox_event_id: uuid.UUID,
    ragas_evaluator: RagasEvaluator,
    evaluator_version: str,
) -> EvaluationRunORM | None:
    """Idempotent on `(rag_request_id, evaluator_version)` - a redelivered
    Celery task for an already-scored request returns the existing run
    unchanged rather than recomputing or duplicating scores.
    """
    event = session.get(OutboxEventORM, outbox_event_id)
    if event is None:
        raise OutboxEventNotFoundError(str(outbox_event_id))

    existing = session.scalar(
        select(EvaluationRunORM).where(
            EvaluationRunORM.rag_request_id == event.rag_request_id,
            EvaluationRunORM.evaluator_version == evaluator_version,
        )
    )
    if existing is not None:
        return existing

    rag_request = session.get(RagRequestORM, event.rag_request_id)
    if rag_request is None:
        return None  # the request itself no longer exists - nothing to evaluate

    retrieved_contexts = _ordered_chunk_texts(session, rag_request.retrieved_chunk_ids)
    access_classifications = _retrieved_access_classifications(
        session, rag_request.retrieved_document_ids
    )

    deterministic_scores = [
        det.citation_validity(rag_request.citation_chunk_ids, rag_request.retrieved_chunk_ids),
        det.unauthorized_retrieval_rate(
            access_classifications, AccessClassification.INTERNAL.value
        ),
    ]

    ragas_scores = []
    if retrieved_contexts:
        ragas_scores.append(
            await ragas_evaluator.evaluate_faithfulness(
                question=rag_request.question,
                answer=rag_request.answer,
                contexts=retrieved_contexts,
            )
        )
    ragas_scores.append(
        await ragas_evaluator.evaluate_answer_relevancy(
            question=rag_request.question, answer=rag_request.answer
        )
    )

    run = EvaluationRunORM(
        id=uuid.uuid4(),
        batch_id=rag_request.id,  # one live request = one "batch" of one run
        rag_request_id=rag_request.id,
        category="live_request",
        question=rag_request.question,
        generated_answer=rag_request.answer,
        response_status=rag_request.status,
        retrieved_document_ids=rag_request.retrieved_document_ids,
        citation_chunk_ids=rag_request.citation_chunk_ids,
        llm_model=rag_request.llm_model,
        embedding_model=rag_request.embedding_model,
        evaluator_version=evaluator_version,
        ragas_mode="live" if ragas_evaluator.is_available else "skipped_no_credentials",
        started_at=datetime.now(UTC),
    )
    session.add(run)
    session.flush()

    for metric in deterministic_scores:
        session.add(
            EvaluationScoreORM(
                id=uuid.uuid4(),
                evaluation_run_id=run.id,
                metric_name=metric.name,
                metric_family="deterministic",
                status=metric.status,
                value=metric.value,
                detail=metric.detail,
            )
        )
    for ragas_metric in ragas_scores:
        session.add(
            EvaluationScoreORM(
                id=uuid.uuid4(),
                evaluation_run_id=run.id,
                metric_name=ragas_metric.name,
                metric_family="ragas",
                status=ragas_metric.status,
                value=ragas_metric.value,
                detail=ragas_metric.reason or ragas_metric.error,
            )
        )
    session.flush()
    return run

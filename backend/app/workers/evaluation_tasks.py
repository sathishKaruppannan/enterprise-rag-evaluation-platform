"""The Celery task side of live-request evaluation (Phase 5). Thin by
design: all actual scoring logic lives in `app/workers/live_evaluation.py`
(a plain async function, unit-testable without Celery); this module only
owns the DB session lifecycle, the outbox status transitions, and retry
policy.

`task_acks_late` (set on the app in `celery_app.py`) means a worker killed
mid-task redelivers this task to another worker rather than losing it -
`evaluate_rag_request`'s own idempotency check (on `rag_request_id` +
`evaluator_version`) is what makes that redelivery safe rather than merely
survivable: a request that already has a scored `EvaluationRunORM` row is
returned unchanged, never rescored or duplicated.
"""

from __future__ import annotations

import asyncio
import logging
import uuid

from app.core.config import get_settings
from app.database.session import create_db_engine, create_session_factory
from app.evaluation.ragas.adapter import RagasEvaluator
from app.repositories.outbox_repository import mark_completed, mark_failed
from app.workers.celery_app import celery_app
from app.workers.live_evaluation import OutboxEventNotFoundError, evaluate_rag_request

logger = logging.getLogger(__name__)

MAX_RETRIES = 5


@celery_app.task(
    name="app.workers.evaluation_tasks.evaluate_rag_request_task",
    bind=True,
    max_retries=MAX_RETRIES,
)
def evaluate_rag_request_task(self, outbox_event_id: str) -> None:
    settings = get_settings()
    event_uuid = uuid.UUID(outbox_event_id)
    engine = create_db_engine(settings.database_url)
    try:
        session_factory = create_session_factory(engine)
        with session_factory() as session:
            ragas_evaluator = RagasEvaluator(
                openai_api_key=settings.openai_api_key,
                llm_model=settings.llm_evaluator_model,
                embedding_model=settings.embedding_model,
            )
            try:
                asyncio.run(
                    evaluate_rag_request(
                        session,
                        outbox_event_id=event_uuid,
                        ragas_evaluator=ragas_evaluator,
                        evaluator_version=settings.evaluator_version,
                    )
                )
                session.commit()
                mark_completed(session, event_id=event_uuid)
                session.commit()
            except OutboxEventNotFoundError:
                session.rollback()
                logger.error("Outbox event %s not found - dropping.", outbox_event_id)
            except Exception as exc:
                session.rollback()
                mark_failed(session, event_id=event_uuid, error=str(exc))
                session.commit()
                if self.request.retries >= MAX_RETRIES:
                    logger.error(
                        "Evaluation for outbox event %s exhausted retries.",
                        outbox_event_id,
                        exc_info=True,
                    )
                    return
                # Exponential backoff, capped at 60s - this is a local
                # demo worker, not a tuned production retry policy.
                raise self.retry(
                    exc=exc, countdown=min(60, 10 * (2**self.request.retries))
                ) from exc
    finally:
        engine.dispose()

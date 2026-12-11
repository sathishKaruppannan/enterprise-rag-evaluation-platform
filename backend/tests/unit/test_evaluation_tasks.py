"""Phase 5 acceptance criteria exercised at the Celery task level:

- "A worker crash mid-task is recovered on restart without manual
  intervention" - simulated by calling `.apply()` (runs the task
  synchronously through Celery's real retry machinery, no broker needed)
  once with an injected failure, then again as the redelivery.
- "Redelivering a task for an already-scored request does not create
  duplicate EvaluationScore rows" - a third `.apply()` call after success
  must be a no-op against the database.

Uses the real Postgres fixture (`db_session`/`pg_session_factory`) rather
than mocks, because what's actually under test is the transaction/retry
interaction with the database, not just the Python control flow. A
credential-less `RagasEvaluator` keeps this free of paid API calls
(CLAUDE.md rule 8) - RAGAS metrics come back `skipped_no_credentials`,
which is a legitimate, non-fabricated status, not a mocked score.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import EvaluationRunORM, EvaluationScoreORM
from app.repositories.outbox_repository import create_outbox_event
from app.repositories.rag_request_repository import create_rag_request
from app.workers import evaluation_tasks
from app.workers.evaluation_tasks import evaluate_rag_request_task


def _make_rag_request_and_event(session: Session):
    import uuid

    rag_request = create_rag_request(
        session,
        request_id=uuid.uuid4(),
        question="What is the minimum credit score?",
        answer="A minimum credit score of 620 is required.",
        status="answered",
        requires_human_review=False,
        retrieval_mode="pgvector",
        llm_model="mock-llm",
        embedding_model="mock-embedding",
        retrieved_document_ids=["DEALER-001"],
        retrieved_chunk_ids=[],
        citation_chunk_ids=[],
        prompt_tokens=10,
        completion_tokens=10,
        estimated_cost_usd=0.0,
        retrieval_duration_ms=1.0,
        generation_duration_ms=1.0,
        total_duration_ms=2.0,
        observability_provider="noop",
        external_trace_id=None,
    )
    event = create_outbox_event(session, rag_request_id=rag_request.id)
    session.commit()
    return rag_request, event


def test_task_retries_on_failure_then_succeeds_on_redelivery_without_duplicating_scores(
    db_session: Session, monkeypatch
) -> None:
    # The task constructs its own `Settings`/`RagasEvaluator` from the
    # process environment, independent of this test's `db_session` fixture -
    # must force no credentials here too, or a real key left in `.env` would
    # make this test place a real paid RAGAS/OpenAI call (CLAUDE.md rule 19).
    monkeypatch.setenv("OPENAI_API_KEY", "")

    rag_request, event = _make_rag_request_and_event(db_session)

    real_evaluate_rag_request = evaluation_tasks.evaluate_rag_request
    call_count = {"n": 0}

    async def flaky_once_then_real(*args, **kwargs):
        call_count["n"] += 1
        if call_count["n"] == 1:
            raise RuntimeError("simulated worker crash mid-task")
        return await real_evaluate_rag_request(*args, **kwargs)

    monkeypatch.setattr(evaluation_tasks, "evaluate_rag_request", flaky_once_then_real)

    # `.apply()` runs the task synchronously through Celery's real retry
    # machinery (no broker needed): when the task body raises and calls
    # `self.retry(...)`, Celery re-invokes it in-process. The first call
    # "crashes" (simulated); the retry Celery triggers automatically is
    # the "worker restarts and picks it back up" half of the acceptance
    # criterion - no test code drives that second attempt.
    first = evaluate_rag_request_task.apply(args=[str(event.id)])
    assert first.successful(), f"expected eventual success, got: {first.traceback}"
    assert call_count["n"] == 2, "expected exactly one failure followed by one real attempt"

    runs = db_session.query(EvaluationRunORM).filter_by(rag_request_id=rag_request.id).all()
    assert len(runs) == 1
    run = runs[0]
    scores = db_session.scalars(
        select(EvaluationScoreORM).where(EvaluationScoreORM.evaluation_run_id == run.id)
    ).all()
    assert scores, "a successful run should have persisted at least one score"
    score_count_after_success = len(scores)

    # A second, wholly separate delivery of the same task (e.g. a message
    # ack that raced with Celery's retry, so the broker redelivers an
    # already-completed job) must be a complete no-op - same run, same
    # scores, nothing duplicated.
    second = evaluate_rag_request_task.apply(args=[str(event.id)])
    assert second.successful()
    runs_after = db_session.query(EvaluationRunORM).filter_by(rag_request_id=rag_request.id).all()
    assert len(runs_after) == 1
    assert runs_after[0].id == run.id
    scores_after = db_session.scalars(
        select(EvaluationScoreORM).where(EvaluationScoreORM.evaluation_run_id == run.id)
    ).all()
    assert len(scores_after) == score_count_after_success

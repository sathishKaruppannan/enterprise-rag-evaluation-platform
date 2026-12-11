"""Phase 5 acceptance criteria (ADR 0005): a `/rag/ask` call writes an
outbox row in the same transaction as its `rag_requests` row, and a relay
process killed between claiming and publishing an event never loses it.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import OutboxEventORM, RagRequestORM
from app.repositories.outbox_repository import (
    claim_pending_events,
    create_outbox_event,
    reclaim_stale_queued_events,
)
from app.repositories.rag_request_repository import create_rag_request


def _make_rag_request(session: Session) -> RagRequestORM:
    request = create_rag_request(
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
        retrieved_chunk_ids=["DEALER-001::0"],
        citation_chunk_ids=["DEALER-001::0"],
        prompt_tokens=10,
        completion_tokens=10,
        estimated_cost_usd=0.0,
        retrieval_duration_ms=1.0,
        generation_duration_ms=1.0,
        total_duration_ms=2.0,
        observability_provider="noop",
        external_trace_id=None,
    )
    session.commit()
    return request


def test_ask_writes_outbox_event_for_its_rag_request(
    client: TestClient, api_key_header: dict[str, str], db_session: Session
) -> None:
    response = client.post(
        "/api/v1/rag/ask",
        json={"question": "Can an inactive dealer submit a loan application?"},
        headers=api_key_header,
    )
    assert response.status_code == 200
    request_id = uuid.UUID(response.json()["request_id"])

    rag_request = db_session.get(RagRequestORM, request_id)
    assert rag_request is not None

    event = db_session.scalar(
        select(OutboxEventORM).where(OutboxEventORM.rag_request_id == request_id)
    )
    assert event is not None
    assert event.event_type == "evaluate_rag_request"
    assert event.status in ("pending", "queued", "completed")


def test_claim_pending_events_marks_them_queued(db_session: Session) -> None:
    rag_request = _make_rag_request(db_session)
    event = create_outbox_event(db_session, rag_request_id=rag_request.id)
    db_session.commit()

    claimed = claim_pending_events(db_session, limit=1000)
    db_session.commit()

    claimed_ids = {e.id for e in claimed}
    assert event.id in claimed_ids
    db_session.refresh(event)
    assert event.status == "queued"
    assert event.queued_at is not None


def test_reclaim_stale_queued_events_recovers_from_a_crashed_relay(db_session: Session) -> None:
    """Simulates the relay crashing after `claim_pending_events` marked an
    event `queued` but before it reached `celery_app.send_task` - the next
    relay pass (via `reclaim_stale_queued_events`) must reset it to
    `pending` so it gets dispatched again, rather than it being stranded
    forever in `queued`.
    """
    rag_request = _make_rag_request(db_session)
    event = create_outbox_event(db_session, rag_request_id=rag_request.id)
    db_session.commit()

    claim_pending_events(db_session, limit=1000)
    db_session.commit()
    db_session.refresh(event)
    assert event.status == "queued"

    # Not stale yet relative to a grace period in the future.
    not_yet_stale = reclaim_stale_queued_events(
        db_session, older_than=datetime.now(UTC) - timedelta(minutes=5)
    )
    db_session.commit()
    assert event.id not in {e.id for e in not_yet_stale}

    # Past the grace period - the crashed relay's claim is reclaimed.
    reclaimed = reclaim_stale_queued_events(
        db_session, older_than=datetime.now(UTC) + timedelta(seconds=1)
    )
    db_session.commit()
    assert event.id in {e.id for e in reclaimed}
    db_session.refresh(event)
    assert event.status == "pending"
    assert event.queued_at is None

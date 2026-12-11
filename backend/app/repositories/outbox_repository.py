from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import OutboxEventORM


def create_outbox_event(session: Session, *, rag_request_id: uuid.UUID) -> OutboxEventORM:
    """Written in the same transaction as the `RagRequest` it describes
    (see `app/api/v1/rag.py`) - this is what makes the outbox pattern
    actually transactional, not just a queue publish with extra steps.
    """
    event = OutboxEventORM(
        id=uuid.uuid4(),
        rag_request_id=rag_request_id,
        event_type="evaluate_rag_request",
        status="pending",
    )
    session.add(event)
    session.flush()
    return event


def claim_pending_events(session: Session, *, limit: int = 50) -> list[OutboxEventORM]:
    """Returns pending events and marks them `queued` in the same call -
    the relay (`app/workers/outbox_relay.py`) must publish each one to
    Celery right after claiming it, so a crash between claim and publish
    doesn't strand the event: on the next relay run, anything that's been
    `queued` for longer than a grace period is treated as abandoned and
    re-claimed (see `reclaim_stale_queued_events`).
    """
    events = list(
        session.scalars(
            select(OutboxEventORM)
            .where(OutboxEventORM.status == "pending")
            .order_by(OutboxEventORM.created_at)
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
    )
    for event in events:
        event.status = "queued"
        event.queued_at = datetime.now(UTC)
    session.flush()
    return events


def reclaim_stale_queued_events(
    session: Session, *, older_than: datetime, limit: int = 50
) -> list[OutboxEventORM]:
    """Events stuck in `queued` past `older_than` - the relay process may
    have crashed between claiming them and actually publishing to Celery.
    Resets them to `pending` so the next relay pass picks them up again;
    this is the "killing the relay mid-flight does not lose the event"
    guarantee, made concrete.
    """
    events = list(
        session.scalars(
            select(OutboxEventORM)
            .where(OutboxEventORM.status == "queued", OutboxEventORM.queued_at < older_than)
            .order_by(OutboxEventORM.queued_at)
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
    )
    for event in events:
        event.status = "pending"
        event.queued_at = None
    session.flush()
    return events


def mark_completed(session: Session, *, event_id: uuid.UUID) -> None:
    event = session.get(OutboxEventORM, event_id)
    if event is not None:
        event.status = "completed"
        event.completed_at = datetime.now(UTC)
        session.flush()


def mark_failed(session: Session, *, event_id: uuid.UUID, error: str) -> None:
    event = session.get(OutboxEventORM, event_id)
    if event is not None:
        event.status = "failed"
        event.attempts += 1
        event.last_error = error
        event.completed_at = datetime.now(UTC)
        session.flush()

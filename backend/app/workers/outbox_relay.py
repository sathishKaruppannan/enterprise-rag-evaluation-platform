"""Celery Beat periodic tasks that move `OutboxEventORM` rows from the
database into Celery (ADR 0005). Kept deliberately dumb: the relay never
evaluates anything itself, it only claims rows and dispatches a task id -
all evaluation logic lives in `app/workers/evaluation_tasks.py` so it can
be unit-tested without a broker.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

from app.core.config import get_settings
from app.database.session import create_db_engine, create_session_factory
from app.repositories.outbox_repository import claim_pending_events, reclaim_stale_queued_events
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)

# How long an event may sit in "queued" before the relay assumes the
# process that claimed it crashed before actually publishing to Celery,
# and makes it eligible to be claimed again. Generous relative to the
# 5s relay interval - this is a crash-recovery grace period, not a
# normal-path timeout.
_STALE_QUEUED_GRACE_PERIOD = timedelta(minutes=5)


@celery_app.task(name="app.workers.outbox_relay.relay_pending_events")
def relay_pending_events() -> int:
    settings = get_settings()
    engine = create_db_engine(settings.database_url)
    try:
        session_factory = create_session_factory(engine)
        with session_factory() as session:
            events = claim_pending_events(session)
            session.commit()
            for event in events:
                celery_app.send_task(
                    "app.workers.evaluation_tasks.evaluate_rag_request_task",
                    args=[str(event.id)],
                )
            return len(events)
    finally:
        engine.dispose()


@celery_app.task(name="app.workers.outbox_relay.reclaim_stale_events")
def reclaim_stale_events() -> int:
    settings = get_settings()
    engine = create_db_engine(settings.database_url)
    try:
        session_factory = create_session_factory(engine)
        with session_factory() as session:
            older_than = datetime.now(UTC) - _STALE_QUEUED_GRACE_PERIOD
            events = reclaim_stale_queued_events(session, older_than=older_than)
            session.commit()
            if events:
                logger.warning("Reclaimed %d stale queued outbox event(s).", len(events))
            return len(events)
    finally:
        engine.dispose()

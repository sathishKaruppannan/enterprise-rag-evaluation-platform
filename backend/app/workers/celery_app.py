"""Celery app instance (Phase 5, ADR 0005). Local-only by design (see
CLAUDE.md's "Deployment scope"): this runs via `docker compose up` as a
combined worker+beat process, not as a continuously-operated service
anywhere. Verified against Celery 5.7's current configuration API (plain
attribute assignment on `app.conf`, no deprecated `CELERY_*` uppercase
settings style) before writing this.

`task_acks_late=True` + `worker_prefetch_multiplier=1`: a task is only
acked after it finishes, and a worker only prefetches one task at a time.
Together these mean killing a worker mid-task redelivers that task to
another worker rather than silently dropping it - the same "no manual
intervention to recover from a crash" guarantee the outbox gives at the
relay layer, extended to the task layer.
"""

from __future__ import annotations

from celery import Celery

from app.core.config import get_settings

settings = get_settings()

celery_app = Celery(
    "enterprise_rag_evaluation_platform",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
    include=["app.workers.outbox_relay", "app.workers.evaluation_tasks"],
)

celery_app.conf.task_acks_late = True
celery_app.conf.worker_prefetch_multiplier = 1
celery_app.conf.task_default_queue = "evaluation"
celery_app.conf.beat_schedule = {
    "relay-pending-outbox-events": {
        "task": "app.workers.outbox_relay.relay_pending_events",
        "schedule": 5.0,
    },
    "reclaim-stale-queued-outbox-events": {
        "task": "app.workers.outbox_relay.reclaim_stale_events",
        "schedule": 30.0,
    },
}

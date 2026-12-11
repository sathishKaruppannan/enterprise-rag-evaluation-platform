# ADR 0009: Async Evaluation (Phase 5) — Implementation Notes

## Status
Accepted (addendum to ADR 0005, written once the outbox + Celery path actually landed)

## Context
ADR 0005 fixed the *pattern* (transactional outbox + Celery) before any code existed. This addendum records the decisions made while actually building it — things ADR 0005 couldn't have known, and one scope decision specific to this being a local-only portfolio project rather than a deployed service.

## Decisions

**Combined worker + beat process.** `docker-compose.yml`'s `worker` service runs `celery -A app.workers.celery_app worker --beat --loglevel=info` — one process doing both jobs. A real deployment would split them (Beat is a single point of scheduling and must never run more than one instance; worker concurrency scales independently). Combining them is a deliberate local-demo simplification, consistent with CLAUDE.md's "Deployment scope": this never needs to run as a real service, only to demonstrably work via `docker compose up`.

**Idempotency key is `(rag_request_id, evaluator_version)`, enforced by a real unique constraint**, not just "check before insert" in application code. `evaluation_runs.rag_request_id` is nullable (golden-dataset batch runs from Phase 3 have none), and Postgres treats `NULL` as distinct from every other `NULL` in a unique constraint — so the constraint only actually binds live-request rows, exactly the ones that need it. `app/workers/live_evaluation.py`'s own check-then-insert is a fast path to avoid redundant work (re-running RAGAS costs money); the constraint is what actually prevents a duplicate row if two attempts somehow race past that check.

**Business logic is a plain `async` function, not Celery-task code.** `app/workers/live_evaluation.py:evaluate_rag_request` takes a `Session` and returns an `EvaluationRunORM | None` — no Celery imports, no broker. `app/workers/evaluation_tasks.py` is a thin wrapper: owns the DB session lifecycle, calls `asyncio.run(...)` around the async business logic (Celery's prefork worker has no event loop of its own, so this is safe — verified by running the actual test suite, not just reasoning about it), and translates outcomes into outbox status transitions and Celery retry calls. This is what let the acceptance criteria get tested directly (`tests/unit/test_evaluation_tasks.py`) via `task.apply()` instead of needing a running broker.

**`task_acks_late=True` + `worker_prefetch_multiplier=1`** (set in `celery_app.py`): a task is acked only after it finishes, and a worker prefetches one task at a time. A worker killed mid-task causes the broker to redeliver that task to another worker rather than dropping it. Verified this is actually what `self.retry()` plus Celery's own in-process retry machinery does via `Task.apply()` in tests — `self.retry()` inside `.apply()` re-invokes the task body directly (no sleep for the countdown), so a test can assert "fails once, then succeeds" without a 10-second wait.

**Live-request runs are excluded from the Phase 3 batch-listing endpoint.** `evaluation_repository.list_batches()` originally grouped *all* `evaluation_runs` rows by `(batch_id, dataset_version)` with no filter — reasonable when every row was a golden-dataset batch. Once Phase 5 added `category="live_request"` rows with `dataset_version=NULL`, that endpoint broke (`EvaluationBatchListItem.dataset_version` is a non-nullable `str` in the API schema — correctly so, since a UI listing "batches" shouldn't show one-off live requests as if they were a dataset run). Fixed by filtering `list_batches()` to `rag_request_id IS NULL`. Caught by the full test suite, not by manual testing — a real regression a schema-first (not just ORM-first) design caught immediately.

**Reference-free metrics only, computed against the answer already given.** A live request re-scores what the user actually saw (`rag_requests.answer`, `.retrieved_chunk_ids`) rather than re-running retrieval/generation — re-running would risk scoring a different answer than the one that shipped, and costs a second LLM call for nothing. This limits live evaluation to `citation_validity`, `unauthorized_retrieval_rate` (both deterministic, zero-cost), and RAGAS's `Faithfulness`/`AnswerRelevancy` (the two RAGAS metrics that don't need a golden `reference`).

## Live Verification

Verified against the real containerized stack (`docker compose up -d --build`), not just the test suite: a live `POST /api/v1/rag/ask` call produced an `outbox_events` row within the same transaction as its `rag_requests` row, Celery Beat's 5-second relay picked it up, the worker scored it (`citation_validity=1.0`, `unauthorized_retrieval_rate=0.0`, RAGAS metrics correctly `skipped_no_credentials` since the worker container has no `OPENAI_API_KEY` — the key is never committed or passed into the container by default), and the outbox event reached `status=completed`. A backlog of 25 outbox rows accumulated from earlier integration test runs against the same shared dev database was also drained cleanly on worker startup, with zero rows left in a `failed` or stuck `queued` state.

## Consequences
- The three Phase 5 acceptance criteria from `IMPLEMENTATION_PLAN.md` are each covered by a specific automated test, not just asserted in prose: `tests/integration/test_outbox.py` (same-transaction write; crashed-relay recovery via `reclaim_stale_queued_events`) and `tests/unit/test_evaluation_tasks.py` (task-level crash recovery via Celery's real retry path; redelivery does not duplicate scores).
- `mark_failed` never clears `last_error` on a later success — a completed outbox event can still show the error from an earlier failed attempt. This is intentional (an audit trail of transient failures survives even after eventual success) but worth knowing before treating a non-null `last_error` as "currently failing."

## Alternatives Considered
Already covered by ADR 0005; nothing here changed that decision, only how it was built.

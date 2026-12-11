# Phase 5 Smoke Test — Asynchronous Evaluation (Outbox + Celery)

**Date:** 2026-12-11
**Mode:** `PROVIDER_MODE=auto` with mock embedding/LLM providers for `/rag/ask` itself; **no `OPENAI_API_KEY` passed into any container**, so every RAGAS metric in this run is honestly `skipped_no_credentials`, not a fabricated score. **No external paid API calls were made in this smoke test.**
**Infra:** real `docker compose` stack, rebuilt with the new `worker` service (`api`, `postgres`, `redis`, `worker`), same ingested corpus as Phases 2-4.

## 1. Full automated test suite

```
$ uv run ruff check . && uv run ruff format --check . && uv run mypy app
All checks passed! / 92 files already formatted / Success: no issues found in 70 source files

$ uv run pytest -q                                  # Postgres running
77 passed, 1 warning in 3.23s

$ docker compose stop postgres && uv run pytest -q   # Postgres stopped
57 passed, 20 skipped, 1 warning in 2.18s
```

4 new tests this phase, all against the real Postgres fixture (not mocked): `tests/integration/test_outbox.py` (3), `tests/unit/test_evaluation_tasks.py` (1).

## 2. Acceptance criteria, each covered by a specific test

- **"A `/rag/ask` request results in an outbox row in the same transaction."** `test_ask_writes_outbox_event_for_its_rag_request` — calls the real endpoint, reads both the `rag_requests` and `outbox_events` rows back from Postgres, confirms the FK match.
- **"Killing the relay mid-flight and restarting it does not lose the event."** `test_reclaim_stale_queued_events_recovers_from_a_crashed_relay` — claims an event (→ `queued`), then calls `reclaim_stale_queued_events` with a grace period in the future (not yet stale, correctly untouched) and then in the past (stale, correctly reset to `pending`).
- **"A worker crash mid-task is recovered on restart without manual intervention."** `test_task_retries_on_failure_then_succeeds_on_redelivery_without_duplicating_scores` — injects one failure via a monkeypatched `evaluate_rag_request`, calls the real Celery task through `.apply()` (runs Celery's actual retry machinery, no broker needed), asserts it fails once internally then succeeds, with no code in the test driving the retry itself.
- **"Redelivering a task for an already-scored request does not create duplicate `evaluation_scores` rows."** Same test, second half: a wholly separate `.apply()` call against an already-completed outbox event produces the same run id and the same score count — confirmed by the `(rag_request_id, evaluator_version)` unique constraint plus `live_evaluation.py`'s check-before-insert, not just asserted.

## 3. Real end-to-end request through the containerized stack

```
$ docker compose up -d --build        # api, worker, postgres, redis
$ curl -X POST http://localhost:8000/api/v1/rag/ask -H "X-API-Key: dev-local-key" \
    -H "Content-Type: application/json" \
    -d '{"question":"Can an inactive dealer submit a loan application?"}'
# -> {"request_id": "70a63811-5c51-410e-9d0a-c881ded3578c", "status": "answered", ...}
```

Waited ~7s (Beat's relay interval is 5s) then queried Postgres directly:

```sql
SELECT oe.status, oe.attempts, er.id AS run_id, er.ragas_mode
FROM outbox_events oe LEFT JOIN evaluation_runs er ON er.rag_request_id = oe.rag_request_id
WHERE oe.rag_request_id = '70a63811-5c51-410e-9d0a-c881ded3578c';
```
```
  status   | attempts |                run_id                |       ragas_mode
-----------+----------+--------------------------------------+------------------------
 completed |        0 | 73fab254-8b58-4611-8091-711720bc3581  | skipped_no_credentials
```
```sql
SELECT metric_name, metric_family, status, value FROM evaluation_scores
WHERE evaluation_run_id = (SELECT id FROM evaluation_runs WHERE rag_request_id = '70a63811-...');
```
```
         metric_name         | metric_family |         status         | value
-----------------------------+---------------+------------------------+-------
 citation_validity           | deterministic | computed               |     1
 unauthorized_retrieval_rate | deterministic | computed               |     0
 faithfulness                | ragas         | skipped_no_credentials |
 answer_relevancy            | ragas         | skipped_no_credentials |
```

Worker logs for this request showed the task received and completed within milliseconds of the Beat relay tick — no errors, no tracebacks:
```
worker-1 | [...] Task app.workers.outbox_relay.relay_pending_events[...] succeeded [...]: 1
worker-1 | [...] Task app.workers.evaluation_tasks.evaluate_rag_request_task[...] received
worker-1 | [...] Task app.workers.evaluation_tasks.evaluate_rag_request_task[...] succeeded [...]: None
```

## 4. Backlog drain on worker startup

Before this smoke test, the shared dev database already had 25 `outbox_events` rows in `pending` state, accumulated from prior integration test runs against the real Postgres container across earlier phases/sessions (those tests call the real `/rag/ask` endpoint, which now always writes an outbox row). On first `docker compose up` with the new `worker` service, the relay drained all 25 within its first tick and the worker processed every one:

```sql
SELECT status, count(*) FROM outbox_events GROUP BY status;
--  status   | count
-- -----------+-------
--  completed |    30   (25 backlog + the fresh request above + a few more from this session's test runs)
```

```sql
SELECT count(*) FROM outbox_events WHERE last_error IS NOT NULL;
-- 4
```
Those 4 are expected, not a bug: they're the `outbox_events` rows created by `test_task_retries_on_failure_then_succeeds_on_redelivery_without_duplicating_scores` against the same shared dev database. `mark_failed` records `last_error` on the first (test-injected) failure and `mark_completed` never clears it on the later success — intentional (an audit trail of transient failures survives even past eventual success), documented in ADR 0009. All 4 are `status=completed`; zero rows are stuck in `failed` or `queued`.

## What this does and does not prove

- Proves: the outbox pattern is genuinely transactional (verified via direct Postgres reads, not just API responses); a relay crash mid-claim is recoverable without manual intervention (`reclaim_stale_queued_events`, tested directly); a worker-task crash is recovered via Celery's own retry path (tested via `.apply()`, not mocked around); redelivery of an already-scored request is a true no-op (same run id, same score count, enforced by a real unique constraint); the full path works live through the real containerized stack end-to-end, including draining a real backlog.
- Does **not** prove: RAGAS's actual LLM-judge behavior on a live request — no `OPENAI_API_KEY` was available to any container in this run, so every RAGAS score in this smoke test is honestly `skipped_no_credentials`. That remains an open item, same pattern as Phases 1-4's live-credential items.
- Does **not** prove: behavior under genuine concurrent load (multiple workers racing on the same outbox row) — `SELECT ... FOR UPDATE SKIP LOCKED` is the standard, well-documented mechanism for this, but this smoke test didn't specifically stress it with concurrent relay processes.

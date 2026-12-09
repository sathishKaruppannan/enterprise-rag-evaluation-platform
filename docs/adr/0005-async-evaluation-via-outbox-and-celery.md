# ADR 0005: Asynchronous Evaluation via Transactional Outbox + Celery

## Status
Accepted

## Context
RAGAS and LLM-as-judge evaluation involve additional LLM calls that are too slow and too expensive to run synchronously inside the user-facing `/api/v1/rag/ask` request path. But evaluation events must not be silently lost if the request succeeds and a subsequent queue publish fails (the classic dual-write problem: commit the business row, then a separate publish to Redis fails).

## Decision
Use the **transactional outbox pattern**: when a RAG request and its response are persisted, an `outbox_events` row recording "evaluate this request" is written in the *same* database transaction. A separate relay process (or a Celery beat/periodic task) polls unprocessed outbox rows and publishes them to Redis/Celery, marking them processed only after a successful publish. The Celery evaluation worker consumes the queue, runs RAGAS + deterministic evaluators, persists scores, and attaches results to the observability provider's trace.

## Consequences
- Evaluation job creation is atomic with the business write — no race where the response is saved but the evaluation event is lost because the process crashed between the DB commit and the queue publish.
- Requires a relay step (polling or `LISTEN/NOTIFY`) rather than publishing directly from the request handler; small added latency (seconds, not blocking the user) is acceptable since evaluation is already asynchronous.
- Celery tasks are made idempotent (keyed by request ID + evaluator version) so retries after worker crash or redelivery don't double-score or corrupt aggregates.
- Failed evaluation jobs go to a dead-letter state after bounded retries, visible in the dashboard, rather than retrying forever or disappearing silently.

## Alternatives Considered
- **Publish directly to Celery/Redis from the request handler, no outbox**: rejected — a crash or Redis blip between the DB commit and the publish call silently drops the evaluation, which is exactly the failure mode an evaluation platform must not have.
- **Synchronous evaluation inline**: rejected — violates the latency requirement that ordinary RAG requests not wait on LLM-judge evaluation.

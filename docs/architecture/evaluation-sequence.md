# Evaluation Sequence Diagram (Offline Path)

```mermaid
sequenceDiagram
    participant Outbox as Evaluation Outbox (PostgreSQL)
    participant Relay as Outbox Relay
    participant Queue as Redis / Celery
    participant Worker as Evaluation Worker
    participant RAGAS as RAGAS Evaluators
    participant Det as Deterministic Evaluators
    participant DB as PostgreSQL
    participant Obs as Observability (LangSmith / Langfuse)

    Outbox->>Relay: poll unprocessed events
    Relay->>Queue: publish evaluation job (request id, dataset/case id if applicable)
    Relay->>Outbox: mark event processed (only after successful publish)
    Queue->>Worker: deliver job
    Worker->>DB: load request, retrieved chunks, generated response
    Worker->>RAGAS: faithfulness, context precision/recall, relevancy, correctness
    Worker->>Det: citation validity, claim coverage, numeric accuracy, abstention accuracy, etc.
    RAGAS-->>Worker: scores (or explicit failure/non-applicable status)
    Det-->>Worker: scores (or explicit failure/non-applicable status)
    Worker->>DB: persist evaluation run + scores (idempotent on request id + evaluator version)
    Worker->>Obs: attach scores to original trace
    alt worker failure
        Worker->>Queue: retry with backoff (bounded)
        Queue->>Worker: redeliver (idempotent, no double-count)
    end
    alt retries exhausted
        Worker->>DB: mark job failed / dead-letter (visible in dashboard, never silently dropped)
    end
```

See ADR 0005 for why the outbox step exists (preventing lost evaluation events on crash between DB commit and queue publish) and ADR 0006 for why both evaluator families run independently.

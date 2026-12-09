# Database ER Diagram (Conceptual — Phase 0)

This is the conceptual entity/relationship model from spec §8. Alembic migrations and exact column types land in Phase 2; this diagram will be kept in sync as the schema is implemented.

```mermaid
erDiagram
    USERS ||--o{ USER_ROLES : has
    ROLES ||--o{ USER_ROLES : grants

    DOCUMENTS ||--o{ DOCUMENT_VERSIONS : has
    DOCUMENT_VERSIONS ||--o{ DOCUMENT_CHUNKS : splits_into
    DOCUMENT_CHUNKS ||--o| EMBEDDINGS : has

    PROMPT_VERSIONS ||--o{ RAG_REQUESTS : used_by
    RAG_CONFIGURATIONS ||--o{ RAG_REQUESTS : used_by

    RAG_REQUESTS ||--o{ RETRIEVED_CHUNKS : retrieved
    RETRIEVED_CHUNKS }o--|| DOCUMENT_CHUNKS : references
    RAG_REQUESTS ||--|| GENERATED_RESPONSES : produces
    RAG_REQUESTS ||--o{ REQUEST_TRACES : traced_by
    RAG_REQUESTS ||--o{ OUTBOX_EVENTS : enqueues

    EVALUATION_DATASETS ||--o{ DATASET_VERSIONS : has
    DATASET_VERSIONS ||--o{ EVALUATION_CASES : contains
    EVALUATION_RUNS ||--o{ EVALUATION_SCORES : produces
    EVALUATION_RUNS }o--o| EVALUATION_CASES : evaluates
    EVALUATION_RUNS }o--o| RAG_REQUESTS : evaluates

    EXPERIMENTS ||--o{ EXPERIMENT_RESULTS : produces
    EXPERIMENTS }o--|| DATASET_VERSIONS : uses
    EXPERIMENT_RESULTS }o--|| EVALUATION_RUNS : backed_by

    RAG_REQUESTS ||--o{ HUMAN_FEEDBACK : reviewed_by
    USERS ||--o{ HUMAN_FEEDBACK : submits
    USERS ||--o{ AUDIT_LOGS : generates
```

## Indexing / design notes (to be finalized in Phase 2)

- `DOCUMENT_CHUNKS.embedding` — pgvector column with an ANN index (HNSW or IVFFlat, chosen after corpus-size testing).
- `DOCUMENT_VERSIONS` — unique constraint on `(document_id, policy_version)`; content-hash unique index for duplicate detection.
- `RAG_REQUESTS` / `EVALUATION_RUNS` — correlation id (UUID) indexed for cross-system trace lookup.
- `OUTBOX_EVENTS` — processed-flag + created-at index for efficient relay polling; idempotency key = request id.
- `EVALUATION_SCORES` — unique on `(evaluation_run_id, metric_name)` so a metric can't silently double-write.
- Retention: `AUDIT_LOGS` and `REQUEST_TRACES` get a configurable retention window (documented in Phase 8 security docs), not kept forever by default.

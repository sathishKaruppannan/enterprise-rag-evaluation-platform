# Database ER Diagram

This is the conceptual entity/relationship model from spec §8. **`DOCUMENTS`, `DOCUMENT_VERSIONS`, and `DOCUMENT_CHUNKS` are implemented** as of Phase 2 (`backend/app/database/models.py`, `backend/alembic/versions/0001_initial_schema.py`) - scoped to what document management + retrieval actually need, per the note in `models.py`. Everything else below (`USERS`, `RAG_REQUESTS`, `EVALUATION_*`, `EXPERIMENTS`, `HUMAN_FEEDBACK`, `OUTBOX_EVENTS`, `AUDIT_LOGS`, …) remains conceptual, added in the phase that uses it (3/5/6/8) rather than speculatively now.

**Simplification over the diagram below:** `EMBEDDINGS` is not a separate table - it's the `embedding` column directly on `DOCUMENT_CHUNKS` (a 1:1 relationship collapsed into one row, per ADR 0002/0007).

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

## Indexing / design notes

Implemented (Phase 2):
- `DOCUMENT_CHUNKS.embedding` — `vector(1536)` column with an HNSW index (`vector_cosine_ops`) for semantic search.
- `DOCUMENT_CHUNKS.text` — GIN index on `to_tsvector('english', text)` for keyword search (see ADR 0007 on how the two are merged).
- `DOCUMENT_VERSIONS` — unique constraint on `(document_id, policy_version)`; `content_hash` compared at ingestion time for duplicate detection (not a DB-level unique constraint, since the same hash legitimately recurs across unrelated documents).
- Retrieval eligibility filtering (`status = 'active'`, `is_deactivated = false`, `effective_date`/`expiration_date`, `access_classification`, `lending_partner`) happens in the query itself (`app/repositories/document_repository.py`), not via a separate materialized view - acceptable at this corpus size.

Still conceptual (added when their phase lands):
- `RAG_REQUESTS` / `EVALUATION_RUNS` — correlation id (UUID) indexed for cross-system trace lookup.
- `OUTBOX_EVENTS` — processed-flag + created-at index for efficient relay polling; idempotency key = request id.
- `EVALUATION_SCORES` — unique on `(evaluation_run_id, metric_name)` so a metric can't silently double-write.
- Retention: `AUDIT_LOGS` and `REQUEST_TRACES` get a configurable retention window (documented in Phase 8 security docs), not kept forever by default.

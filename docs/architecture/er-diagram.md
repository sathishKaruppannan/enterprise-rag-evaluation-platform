# Database ER Diagram

This is the conceptual entity/relationship model from spec §8. **Implemented so far** (`backend/app/database/models.py`): `DOCUMENTS` → `DOCUMENT_VERSIONS` → `DOCUMENT_CHUNKS` (Phase 2, `0001_initial_schema.py`), and `EVALUATION_RUNS` → `EVALUATION_SCORES` (Phase 3, `0002_evaluation_runs_and_scores.py`) - each scoped to what its phase actually needs, per the note in `models.py`. Note `EVALUATION_DATASETS`/`DATASET_VERSIONS`/`EVALUATION_CASES` below are **not** implemented as tables - the golden dataset is file-based (`data/datasets/*.json`, loaded via `app/evaluation/datasets/loader.py`), like the policy corpus; only what actually happened when it was run is persisted. Everything else below (`USERS`, `RAG_REQUESTS`, `PROMPT_VERSIONS`, `RAG_CONFIGURATIONS`, `EXPERIMENTS`, `HUMAN_FEEDBACK`, `OUTBOX_EVENTS`, `AUDIT_LOGS`, …) remains conceptual, added in the phase that uses it (5/6/8) rather than speculatively now.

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

Implemented (Phase 3):
- `EVALUATION_RUNS.batch_id` — indexed, so a batch of 100 case-runs can be listed/grouped efficiently (`app/repositories/evaluation_repository.py`).
- `EVALUATION_SCORES` — unique on `(evaluation_run_id, metric_name)` so a metric can't silently double-write; `retrieved_document_ids`/`citation_chunk_ids` stored as JSONB on the run row rather than normalized junction tables, since nothing yet queries into them individually.

Still conceptual (added when their phase lands):
- `RAG_REQUESTS` — correlation id (UUID) indexed for cross-system trace lookup (Phase 4/5).
- `OUTBOX_EVENTS` — processed-flag + created-at index for efficient relay polling; idempotency key = request id (Phase 5).
- Retention: `AUDIT_LOGS` and `REQUEST_TRACES` get a configurable retention window (documented in Phase 8 security docs), not kept forever by default.

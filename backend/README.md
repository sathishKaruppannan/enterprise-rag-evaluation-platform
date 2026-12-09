# Backend

FastAPI application implementing the RAG pipeline, evaluation framework, and background workers.
Status: **Phase 2 (Persistent RAG and Document Management) implemented.** Persistent hybrid
retrieval (pgvector semantic + PostgreSQL full-text keyword, merged by Reciprocal Rank Fusion)
and document management (ingest/list/get/reindex/deactivate) run against real PostgreSQL+pgvector,
alongside the Phase 1 in-memory baseline (`RETRIEVAL_MODE=in_memory`, no DB needed). Evaluation,
observability, async workers, and the frontend are not yet implemented - see
`IMPLEMENTATION_PLAN.md` at the repo root.

## Quickstart

### Option A: full stack via Docker Compose (recommended)

```bash
docker compose up -d --build       # from the repo root - postgres, redis, api
docker compose exec api alembic upgrade head
curl -X POST http://localhost:8000/api/v1/documents -H "X-API-Key: dev-local-key"  # ingest the corpus
```

### Option B: backend only, against a local Postgres

```bash
cd backend
uv sync                              # installs locked dependencies into .venv (Python 3.12)
docker compose up -d postgres redis  # from the repo root - or point DATABASE_URL at your own Postgres
uv run alembic upgrade head
uv run python ../scripts/ingest_documents.py
uv run uvicorn app.main:app --reload --port 8000
```

Without `OPENAI_API_KEY` set, the app logs a warning and runs entirely on deterministic mock
providers (`PROVIDER_MODE=auto`, the default) - no external account or cost required, at either
embedding dimension `RETRIEVAL_MODE` needs. To use the real OpenAI API instead, copy
`../.env.example` to `../.env` (or export the vars) and set `OPENAI_API_KEY`.

```bash
curl http://localhost:8000/health/live

curl -X POST http://localhost:8000/api/v1/rag/ask \
  -H "Content-Type: application/json" -H "X-API-Key: dev-local-key" \
  -d '{"question": "Can an inactive dealer submit a loan application?"}'
```

`X-API-Key` must match `RAG_API_KEY` (default `dev-local-key`) - this is the Phase 1 auth stub;
full RBAC lands in Phase 8. `RETRIEVAL_MODE` (default `pgvector`) can be set to `in_memory` to run
without any database at all, same as Phase 1.

## Running tests

```bash
uv run pytest          # 15 tests always run network/infra-free; 12 more run for real
                        # against Postgres if `docker compose up -d postgres` is running,
                        # and skip cleanly (not fail) otherwise
uv run ruff check .
uv run ruff format --check .
uv run mypy app
```

## Module map

| Path | Purpose | Introduced in |
|---|---|---|
| `app/main.py` | FastAPI app entrypoint, router wiring | Phase 1 |
| `app/core/` | Settings (Pydantic Settings), logging, security primitives, exception handlers | Phase 1 / Phase 8 (security) |
| `app/api/v1/` | Versioned REST routers (documents, rag, evaluations, datasets, experiments, observability, feedback) | Phase 1–7 incrementally |
| `app/domain/` | Framework-free domain models and business rules (underwriting policy concepts) | Phase 1 |
| `app/schemas/` | Pydantic v2 request/response schemas | Phase 1 |
| `app/services/` | `rag_service.py` (Phase 1), `document_service.py` ingestion/reindex/deactivate orchestration (Phase 2) | Phase 1–3 |
| `app/rag/ingestion/` | Document parsing + content hashing. **Markdown/TXT with YAML frontmatter only** - PDF/JSON (spec FR-01) deferred until real documents in those formats exist, documented as a known limitation rather than half-implemented | Phase 2 |
| `app/rag/chunking/` | Markdown-section splitting (`sectioning.py`). Configurable fixed-size/overlap chunking is a larger feature deliberately deferred - see its docstring | Phase 1–2 |
| `app/rag/embeddings/` | Not used - the embedding provider abstraction lives in `app/providers/` alongside the LLM provider abstraction instead | — |
| `app/rag/retrieval/` | In-memory cosine similarity (`in_memory.py`, Phase 1) and persistent pgvector + full-text hybrid retrieval via Reciprocal Rank Fusion (`pgvector_retriever.py`, Phase 2); selected via `RETRIEVAL_MODE` behind the shared `Retriever` protocol (`base.py`) | Phase 1–2 |
| `app/database/` | SQLAlchemy `Base`, ORM models (`Document`/`DocumentVersion`/`DocumentChunk`), engine/session factory with pgvector type registration | Phase 2 |
| `app/repositories/` | Query layer over the ORM models: natural-key lookups, eligibility filtering (status/dates/access classification), semantic + keyword search queries | Phase 2 |
| `app/rag/generation/` | Grounded answer generation, structured output validation, abstention/escalation logic | Phase 1 |
| `app/evaluation/ragas/` | RAGAS metric adapters (faithfulness, context precision/recall, relevancy, correctness) | Phase 3 |
| `app/evaluation/deterministic/` | Precision@K, citation validity, claim coverage, numeric policy accuracy, etc. | Phase 3 |
| `app/evaluation/datasets/` | Golden dataset loading/versioning | Phase 3 |
| `app/evaluation/experiments/` | Experiment configuration, execution, comparison | Phase 6 |
| `app/evaluation/regression/` | Quality-gate thresholds, regression report, CLI exit codes | Phase 6 |
| `app/observability/` | `base.py` common interface; `noop.py`, `langsmith.py`, `langfuse.py` adapters | Phase 4 |
| `app/guardrails/` | Input validation, PII redaction, prompt-injection defenses, citation verification | Phase 1 (basic) → Phase 8 (full) |
| `app/providers/` | `base.py` protocols; `openai_provider.py` (live, verified against current SDK docs); `mock_provider.py` (deterministic, network-free - configurable embedding dimension to match the pgvector column) | Phase 1 |
| `app/workers/` | Celery app + tasks (evaluation worker, outbox processor) | Phase 5 |
| `alembic/` | `0001_initial_schema.py`: documents/document_versions/document_chunks, `vector` extension, HNSW + GIN indexes | Phase 2 |
| `tests/unit`, `tests/integration`, `tests/evaluation`, `tests/security`, `tests/e2e` | Test suites per spec testing strategy | Phase 1 onward |

See `../IMPLEMENTATION_PLAN.md` for full phase definitions and acceptance criteria.

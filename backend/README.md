# Backend

FastAPI application implementing the RAG pipeline, evaluation framework, and background workers.
Status: **Phase 4 (Observability) implemented.** Persistent hybrid retrieval, document management,
and a 100-case golden-dataset evaluation suite (deterministic + live-verified RAGAS) run against
real PostgreSQL+pgvector, alongside the Phase 1 in-memory baseline (`RETRIEVAL_MODE=in_memory`, no
DB needed). Every `/rag/ask` call now persists a `rag_requests` row (timing, tokens, estimated
cost) and exports a trace via a pluggable `OBSERVABILITY_PROVIDER` (`noop` by default; `langsmith`/
`langfuse`/`dual` implemented and unit-tested, not yet live-verified). Async workers and the
frontend are not yet implemented - see `IMPLEMENTATION_PLAN.md` at the repo root.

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

### Running an evaluation

```bash
uv run python ../scripts/run_evaluation.py              # full 100-case dataset
uv run python ../scripts/run_evaluation.py --split dev  # dev split only
# or via the API:
curl -X POST http://localhost:8000/api/v1/evaluations -H "X-API-Key: dev-local-key" \
  -H "Content-Type: application/json" -d '{"split": "dev"}'
```

Deterministic metrics always run with zero external API calls. RAGAS metrics only run with
`OPENAI_API_KEY` set - otherwise every RAGAS score is recorded as `skipped_no_credentials`, never
a fabricated value.

### Observability

```bash
OBSERVABILITY_PROVIDER=noop uv run uvicorn app.main:app              # default, zero credentials
OBSERVABILITY_PROVIDER=langsmith LANGSMITH_API_KEY=... uv run uvicorn app.main:app
OBSERVABILITY_PROVIDER=langfuse LANGFUSE_PUBLIC_KEY=... LANGFUSE_SECRET_KEY=... uv run uvicorn app.main:app
```

Every `/rag/ask` call persists a `rag_requests` row regardless of which provider is active -
`select * from rag_requests order by created_at desc limit 1;` to inspect the most recent one.
A DB or telemetry failure never fails the request (`tests/unit/test_rag_ask_resilience.py`).

## Running tests

```bash
uv run pytest          # 57 tests always run network/infra-free; 16 more run for real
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
| `app/services/` | `rag_service.py` (Phase 1, extended Phase 4 with `RequestTelemetry`/`ask_with_telemetry`), `document_service.py` ingest/reindex/deactivate (Phase 2), `evaluation_service.py` orchestrating retrieval → generation → both metric families → persistence (Phase 3) | Phase 1–4 |
| `app/rag/ingestion/` | Document parsing + content hashing. **Markdown/TXT with YAML frontmatter only** - PDF/JSON (spec FR-01) deferred until real documents in those formats exist, documented as a known limitation rather than half-implemented | Phase 2 |
| `app/rag/chunking/` | Markdown-section splitting (`sectioning.py`). Configurable fixed-size/overlap chunking is a larger feature deliberately deferred - see its docstring | Phase 1–2 |
| `app/rag/embeddings/` | Not used - the embedding provider abstraction lives in `app/providers/` alongside the LLM provider abstraction instead | — |
| `app/rag/retrieval/` | In-memory cosine similarity (`in_memory.py`, Phase 1) and persistent pgvector + full-text hybrid retrieval via Reciprocal Rank Fusion (`pgvector_retriever.py`, Phase 2); selected via `RETRIEVAL_MODE` behind the shared `Retriever` protocol (`base.py`) | Phase 1–2 |
| `app/database/` | SQLAlchemy `Base`, ORM models (`Document`/`DocumentVersion`/`DocumentChunk`), engine/session factory with pgvector type registration | Phase 2 |
| `app/repositories/` | Query layer over the ORM models: natural-key lookups, eligibility filtering (status/dates/access classification), semantic + keyword search queries | Phase 2 |
| `app/rag/generation/` | Grounded answer generation, structured output validation, abstention/escalation logic | Phase 1 |
| `app/evaluation/ragas/` | `adapter.py`: RAGAS v0.4 collections API over Faithfulness/ContextPrecision/ContextRecall/AnswerRelevancy/FactualCorrectness; lazy-imports the heavy dependency tree only with credentials | Phase 3 |
| `app/evaluation/deterministic/` | `metrics.py`: Precision@K, Recall@K, MRR, nDCG@K, citation validity, required/forbidden claim coverage ("numeric policy accuracy"), abstention accuracy, unauthorized-retrieval rate - all zero-API-call | Phase 3 |
| `app/evaluation/datasets/` | `loader.py`: loads `data/datasets/golden_v*.json`. Dataset itself is file-based, not DB-backed - see `app/database/models.py` | Phase 3 |
| `app/evaluation/experiments/` | Experiment configuration, execution, comparison | Phase 6 |
| `app/evaluation/regression/` | Quality-gate thresholds, regression report, CLI exit codes | Phase 6 |
| `app/observability/` | `base.py` (`ObservabilityProvider`, `SpanRecord`); `noop.py`/`langsmith.py`/`langfuse.py`/`dual.py` adapters (verified against installed SDK type stubs via mypy, see ADR 0008); `pricing.py` hand-maintained model pricing | Phase 4 |
| `app/guardrails/` | Input validation, PII redaction, prompt-injection defenses, citation verification | Phase 1 (basic) → Phase 8 (full) |
| `app/providers/` | `base.py` protocols (`GenerationUsage` added Phase 4); `openai_provider.py` (live, verified against current SDK docs, now reports token usage); `mock_provider.py` (deterministic, network-free) | Phase 1 |
| `app/workers/` | Celery app + tasks (evaluation worker, outbox processor) | Phase 5 |
| `alembic/` | `0001`: documents/document_versions/document_chunks, `vector` extension, HNSW + GIN indexes. `0002`: evaluation_runs/evaluation_scores. `0003`: rag_requests | Phase 2–4 |
| `tests/unit`, `tests/integration`, `tests/evaluation`, `tests/security`, `tests/e2e` | Test suites per spec testing strategy | Phase 1 onward |

See `../IMPLEMENTATION_PLAN.md` for full phase definitions and acceptance criteria.

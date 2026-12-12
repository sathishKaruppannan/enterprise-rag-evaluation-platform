# Backend

FastAPI application implementing the RAG pipeline, evaluation framework, and background workers.
Status: **Phase 7 (Frontend Dashboard) implemented**, backend side complete through Phase 6.
Persistent hybrid retrieval, document management, and a 100-case golden-dataset evaluation suite
(deterministic + live-verified RAGAS) run against real PostgreSQL+pgvector, alongside the Phase 1
in-memory baseline (`RETRIEVAL_MODE=in_memory`, no DB needed). Every `/rag/ask` call persists a
`rag_requests` row, exports a trace via a pluggable `OBSERVABILITY_PROVIDER` (`noop` by default;
`langsmith`/`langfuse`/`dual` implemented and unit-tested, not yet live-verified), and writes a
transactional outbox event in the same commit - a Celery worker/beat process picks it up,
re-scores the answer with reference-free deterministic + RAGAS metrics, idempotently and with
crash recovery at both the relay and task level (`app/workers/`). Named experiments (a `Settings`
config override run against the golden dataset) can be compared through a three-rule regression
gate - absolute floors, relative regression vs. baseline, and per-category high-risk floors that
block independently of the overall average (`app/evaluation/regression/`,
`app/services/experiment_service.py`). Phase 7 added CORS support and read/review endpoints over
`rag_requests` and the golden dataset specifically for the new `../frontend/` dashboard - see
`app/api/v1/rag_requests.py` and `app/api/v1/datasets.py`.

## Quickstart

### Option A: full stack via Docker Compose (recommended)

```bash
docker compose up -d --build       # from the repo root - postgres, redis, api, worker, frontend
docker compose exec api alembic upgrade head
curl -X POST http://localhost:8000/api/v1/documents -H "X-API-Key: dev-local-key"  # ingest the corpus
```

The dashboard (Phase 7) is then at `http://localhost:5173` - see `../frontend/README.md`.

The `worker` service runs Celery (worker + beat combined, a deliberate local-demo
simplification - see ADR 0009) and asynchronously scores every `/rag/ask` request within a few
seconds via the transactional outbox pattern (ADR 0005); `docker compose logs -f worker` to watch
it. It needs no setup beyond the compose stack itself - there's no separate "Option B" path for
it, since this project never deploys Celery to a real server (CLAUDE.md "Deployment scope").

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

### Asynchronous evaluation (Celery worker)

Every `/rag/ask` call also writes an `outbox_events` row in the same transaction as its
`rag_requests` row (ADR 0005). With the `worker` service running (Docker Compose), Celery Beat
relays pending events every 5s and the worker scores them with reference-free metrics
(`citation_validity`, `unauthorized_retrieval_rate`, RAGAS `Faithfulness`/`AnswerRelevancy`):

```bash
docker compose logs -f worker   # watch it pick up and score requests in real time
```

```sql
select oe.status, er.ragas_mode from outbox_events oe
  join evaluation_runs er on er.rag_request_id = oe.rag_request_id
  order by oe.created_at desc limit 5;
```

To run the worker without Docker (e.g. for local debugging against `uv run uvicorn`):

```bash
uv run celery -A app.workers.celery_app worker --beat --loglevel=info
```

### Experiments and the regression gate

```bash
# Create and run an experiment (a Settings override against the golden dataset)
curl -X POST http://localhost:8000/api/v1/experiments -H "X-API-Key: dev-local-key" \
  -H "Content-Type: application/json" \
  -d '{"name": "top_k=10", "config": {"retrieval_top_k": 10}, "dataset_version": "1.0"}'
curl -X POST http://localhost:8000/api/v1/experiments/<id>/run -H "X-API-Key: dev-local-key" \
  -H "Content-Type: application/json" -d '{}'

# Compare two completed experiments through the regression gate
curl -X POST http://localhost:8000/api/v1/experiments/compare -H "X-API-Key: dev-local-key" \
  -H "Content-Type: application/json" \
  -d '{"baseline_experiment_id": "<id>", "candidate_experiment_id": "<id>"}'

# Or from a CI step / the CLI - exits 1 if blocked, 2 if the two can't be compared at all
uv run python ../scripts/check_regression.py --baseline-id <uuid> --candidate-id <uuid>
```

Comparing two experiments run against different `dataset_version`/`split`/`evaluator_version`
values is rejected (400), never silently compared. Only `Settings` fields listed in
`app/schemas/experiment.py:ExperimentConfig` can be overridden per experiment (an explicit
allowlist, not an arbitrary passthrough). Regression thresholds
(`app/evaluation/regression/thresholds.py`) are "starting targets" calibrated against this
project's own mock-provider baseline - see ADR 0010 before assuming they mean anything against a
real model's output.

### Trace Explorer, Human Review, and Dataset Management (Phase 7)

```bash
# Trace Explorer: list and inspect persisted rag_requests
curl "http://localhost:8000/api/v1/rag-requests?limit=5" -H "X-API-Key: dev-local-key"
curl "http://localhost:8000/api/v1/rag-requests/<id>" -H "X-API-Key: dev-local-key"

# Human Review: the queue, and marking one reviewed
curl "http://localhost:8000/api/v1/rag-requests?requires_human_review=true&unreviewed_only=true" \
  -H "X-API-Key: dev-local-key"
curl -X POST "http://localhost:8000/api/v1/rag-requests/<id>/review" -H "X-API-Key: dev-local-key" \
  -H "Content-Type: application/json" -d '{"reviewed_by": "jane.underwriter"}'

# Dataset Management: read-only view over the file-based golden dataset
curl "http://localhost:8000/api/v1/datasets" -H "X-API-Key: dev-local-key"
curl "http://localhost:8000/api/v1/datasets/1.0/cases?category=prompt_injection_security" \
  -H "X-API-Key: dev-local-key"
```

`reviewed_by` is a free-text label, not a real authenticated user - full RBAC lands in Phase 8.

### CORS (Phase 7)

`CORS_ORIGINS` (default `http://localhost:5173`, comma-separated for more than one) controls
which browser origins may call the API - needed for the dashboard (`../frontend/`), served from a
different port in dev. Verify with a real preflight, not just by reading the config:

```bash
curl -i -X OPTIONS http://localhost:8000/api/v1/rag-requests \
  -H "Origin: http://localhost:5173" -H "Access-Control-Request-Method: GET"
# -> access-control-allow-origin: http://localhost:5173
```

## Running tests

```bash
uv run pytest          # 73 tests always run network/infra-free; 31 more run for real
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
| `app/api/v1/` | Versioned REST routers: `rag.py` (Phase 1), `documents.py` (Phase 2), `evaluations.py` (Phase 3), `experiments.py` (Phase 6), `rag_requests.py`/`datasets.py` (Phase 7, read/review endpoints for the dashboard) | Phase 1–7 |
| `app/domain/` | Framework-free domain models and business rules (underwriting policy concepts) | Phase 1 |
| `app/schemas/` | Pydantic v2 request/response schemas | Phase 1 |
| `app/services/` | `rag_service.py` (Phase 1, extended Phase 4 with `RequestTelemetry`/`ask_with_telemetry`), `document_service.py` ingest/reindex/deactivate (Phase 2), `evaluation_service.py` orchestrating retrieval → generation → both metric families → persistence (Phase 3), `experiment_service.py` running an experiment and comparing two through the regression gate (Phase 6) | Phase 1–6 |
| `app/rag/ingestion/` | Document parsing + content hashing. **Markdown/TXT with YAML frontmatter only** - PDF/JSON (spec FR-01) deferred until real documents in those formats exist, documented as a known limitation rather than half-implemented | Phase 2 |
| `app/rag/chunking/` | Markdown-section splitting (`sectioning.py`). Configurable fixed-size/overlap chunking is a larger feature deliberately deferred - see its docstring | Phase 1–2 |
| `app/rag/embeddings/` | Not used - the embedding provider abstraction lives in `app/providers/` alongside the LLM provider abstraction instead | — |
| `app/rag/retrieval/` | In-memory cosine similarity (`in_memory.py`, Phase 1) and persistent pgvector + full-text hybrid retrieval via Reciprocal Rank Fusion (`pgvector_retriever.py`, Phase 2); selected via `RETRIEVAL_MODE` behind the shared `Retriever` protocol (`base.py`) | Phase 1–2 |
| `app/rag/factory.py` | `build_providers`/`build_retriever` - provider/retriever construction extracted from `app/main.py` so the app's startup singleton and every Phase 6 experiment run share one construction path instead of two that could drift | Phase 6 |
| `app/database/` | SQLAlchemy `Base`, ORM models (`Document`/`DocumentVersion`/`DocumentChunk`), engine/session factory with pgvector type registration | Phase 2 |
| `app/repositories/` | Query layer over the ORM models: natural-key lookups, eligibility filtering (status/dates/access classification), semantic + keyword search queries; `outbox_repository.py` (Phase 5, `SELECT ... FOR UPDATE SKIP LOCKED`); `experiment_repository.py` (Phase 6) | Phase 2, 5, 6 |
| `app/rag/generation/` | Grounded answer generation, structured output validation, abstention/escalation logic | Phase 1 |
| `app/evaluation/ragas/` | `adapter.py`: RAGAS v0.4 collections API over Faithfulness/ContextPrecision/ContextRecall/AnswerRelevancy/FactualCorrectness; lazy-imports the heavy dependency tree only with credentials | Phase 3 |
| `app/evaluation/deterministic/` | `metrics.py`: Precision@K, Recall@K, MRR, nDCG@K, citation validity, required/forbidden claim coverage ("numeric policy accuracy"), abstention accuracy, unauthorized-retrieval rate - all zero-API-call | Phase 3 |
| `app/evaluation/datasets/` | `loader.py`: loads `data/datasets/golden_v*.json`; `list_available_versions()` (Phase 7) globs for what versions exist. Dataset itself is file-based, not DB-backed - see `app/database/models.py` | Phase 3, 7 |
| `app/evaluation/experiments/` | `comparison.py`: pure, DB-free aggregation of `EvaluationScoreORM`-shaped rows into per-metric means, overall and per-category (`Protocol`-typed, unit-tested with plain dataclasses) | Phase 6 |
| `app/evaluation/regression/` | `thresholds.py` (starting-target floors, calibrated against this project's mock-provider baseline - ADR 0010); `gate.py` (absolute/relative/high-risk-category rules, pure functions) | Phase 6 |
| `app/observability/` | `base.py` (`ObservabilityProvider`, `SpanRecord`); `noop.py`/`langsmith.py`/`langfuse.py`/`dual.py` adapters (verified against installed SDK type stubs via mypy, see ADR 0008); `pricing.py` hand-maintained model pricing | Phase 4 |
| `app/guardrails/` | Input validation, PII redaction, prompt-injection defenses, citation verification | Phase 1 (basic) → Phase 8 (full) |
| `app/providers/` | `base.py` protocols (`GenerationUsage` added Phase 4); `openai_provider.py` (live, verified against current SDK docs, now reports token usage); `mock_provider.py` (deterministic, network-free) | Phase 1 |
| `app/workers/` | `celery_app.py` (app + Beat schedule); `outbox_relay.py` (claim/reclaim periodic tasks); `live_evaluation.py` (Celery-free async scoring logic, idempotent on `(rag_request_id, evaluator_version)`); `evaluation_tasks.py` (the Celery task: session lifecycle, retry, dead-letter) | Phase 5 |
| `alembic/` | `0001`: documents/document_versions/document_chunks, `vector` extension, HNSW + GIN indexes. `0002`: evaluation_runs/evaluation_scores. `0003`: rag_requests. `0004`: outbox_events + live-evaluation support. `0005`: experiments + evaluation_runs.experiment_id. `0006`: rag_requests.reviewed_at/reviewed_by | Phase 2–7 |
| `tests/unit`, `tests/integration`, `tests/evaluation`, `tests/security`, `tests/e2e` | Test suites per spec testing strategy | Phase 1 onward |

See `../IMPLEMENTATION_PLAN.md` for full phase definitions and acceptance criteria.

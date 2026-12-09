# Backend

FastAPI application implementing the RAG pipeline, evaluation framework, and background workers.
Status: **Phase 1 (Baseline RAG Application) implemented.** In-memory retrieval + grounded
generation work end-to-end with either mock providers (no credentials needed) or live OpenAI
providers. Persistence (Postgres/pgvector), evaluation, observability, async workers, and the
frontend are not yet implemented - see `IMPLEMENTATION_PLAN.md` at the repo root.

## Quickstart

```bash
cd backend
uv sync                 # installs locked dependencies into .venv (Python 3.12)
uv run uvicorn app.main:app --reload --port 8000
```

Without `OPENAI_API_KEY` set, the app logs a warning and runs entirely on deterministic mock
providers (`PROVIDER_MODE=auto`, the default) - no external account or cost required. To use the
real OpenAI API instead, copy `../.env.example` to `../.env` (or export the vars) and set
`OPENAI_API_KEY`.

```bash
curl http://localhost:8000/health/live

curl -X POST http://localhost:8000/api/v1/rag/ask \
  -H "Content-Type: application/json" -H "X-API-Key: dev-local-key" \
  -d '{"question": "Can an inactive dealer submit a loan application?"}'
```

`X-API-Key` must match `RAG_API_KEY` (default `dev-local-key`) - this is the Phase 1 auth stub;
full RBAC lands in Phase 8.

## Running tests

```bash
uv run pytest          # 15 tests, all network-free (forces PROVIDER_MODE=mock)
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
| `app/services/` | Application services orchestrating domain + repositories | Phase 1–3 |
| `app/rag/ingestion/` | Document parsing (TXT/MD/PDF/JSON), metadata extraction, content hashing | Phase 2 |
| `app/rag/chunking/` | Configurable chunking strategies | Phase 2 |
| `app/rag/embeddings/` | Embedding provider abstraction + caching | Phase 1–2 |
| `app/rag/retrieval/` | In-memory cosine similarity (Phase 1), pgvector + full-text + hybrid retrieval (Phase 2) | Phase 1–2 |
| `app/rag/generation/` | Grounded answer generation, structured output validation, abstention/escalation logic | Phase 1 |
| `app/evaluation/ragas/` | RAGAS metric adapters (faithfulness, context precision/recall, relevancy, correctness) | Phase 3 |
| `app/evaluation/deterministic/` | Precision@K, citation validity, claim coverage, numeric policy accuracy, etc. | Phase 3 |
| `app/evaluation/datasets/` | Golden dataset loading/versioning | Phase 3 |
| `app/evaluation/experiments/` | Experiment configuration, execution, comparison | Phase 6 |
| `app/evaluation/regression/` | Quality-gate thresholds, regression report, CLI exit codes | Phase 6 |
| `app/observability/` | `base.py` common interface; `noop.py`, `langsmith.py`, `langfuse.py` adapters | Phase 4 |
| `app/guardrails/` | Input validation, PII redaction, prompt-injection defenses, citation verification | Phase 1 (basic) → Phase 8 (full) |
| `app/providers/` | LLM/embedding provider abstraction (OpenAI first, swappable) | Phase 1 |
| `app/repositories/` | Data access layer over SQLAlchemy | Phase 2 |
| `app/database/` | Session/engine setup, base models | Phase 2 |
| `app/workers/` | Celery app + tasks (evaluation worker, outbox processor) | Phase 5 |
| `alembic/` | Database migrations | Phase 2 |
| `tests/unit`, `tests/integration`, `tests/evaluation`, `tests/security`, `tests/e2e` | Test suites per spec testing strategy | Phase 1 onward |

See `../IMPLEMENTATION_PLAN.md` for full phase definitions and acceptance criteria.

# Backend

FastAPI application implementing the RAG pipeline, evaluation framework, and background workers.
Status: **scaffolded in Phase 0, no code yet.** `pyproject.toml`, `uv.lock`, and the FastAPI app itself land in Phase 1.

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

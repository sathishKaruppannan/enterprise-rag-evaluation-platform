# Changelog

All notable changes to this project are recorded here, newest first.

## [Unreleased]

### Phase 4 — Observability (2026-12-11)
- `ObservabilityProvider` protocol + `SpanRecord` (`app/observability/base.py`); `noop`/`langsmith`/`langfuse`/`dual` adapters.
- `GenerationUsage` added to the `LLMProvider` contract so real token usage flows from OpenAI through generation to the API response and persistence.
- `RequestTelemetry`/`ask_with_telemetry` on `RagService`; hand-maintained, dated pricing table (`app/observability/pricing.py`).
- `RagRequest` persistence (migration `0003`): one row per `/rag/ask` call with timing, tokens, estimated cost, and external trace id - both persistence and trace export wrapped in defensive error handling so a DB/telemetry failure never fails the request.
- 11 new tests (73 total), including dedicated resilience tests (DB unreachable, observability export raising) that prove - not just assert - the "never fail a request" requirement.
- ADR 0008. A real request verified end-to-end through the rebuilt containerized stack, with the `rag_requests` row inspected directly in Postgres.
- **Found and fixed a real test-isolation bug**: tests were silently making paid OpenAI/RAGAS calls because `monkeypatch.delenv` can't override a value sourced from `backend/.env` (pydantic-settings reads the file independently of `os.environ`). Fixed; full suite went from 76s back to ~3s. See `docs/adr/0008-observability-implementation-notes.md` and the new CLAUDE.md rule 19.

### Phase 3 — Evaluation Framework (2026-12-10)
- Golden evaluation dataset `data/datasets/golden_v1.0.json`: 100 cases matching spec FR-04's category table exactly (30/20/15/15/10/10), 66 dev / 34 regression split.
- Deterministic metrics (`app/evaluation/deterministic/metrics.py`): Precision@K, Recall@K, MRR, nDCG@K, citation validity, required/forbidden claim coverage, abstention accuracy, unauthorized-retrieval rate - every function returns an explicit `computed`/`not_applicable` status.
- RAGAS v0.4 adapter (`app/evaluation/ragas/adapter.py`) over the verified collections API, lazily importing the heavy dependency tree only with credentials; `skipped_no_credentials` otherwise, never a fabricated score.
- `EvaluationRun` → `EvaluationScore` persistence (migration `0002`); `EvaluationService`; `POST/GET /api/v1/evaluations`, `GET /{batch_id}/results`; `scripts/run_evaluation.py`.
- Learning docs for all 5 RAGAS metrics and the deterministic metrics, per spec FR-05.
- 32 new tests (62 total). Full 100-case dataset run against the real Postgres-backed pipeline; a real scoring bug (nDCG exceeding 1.0 from duplicate document IDs) found and fixed in the process, plus two documented metric/mock-provider limitations - see `evidence/phase-3-evaluation-smoke-test.md`.

### Phase 2 — Persistent RAG and Document Management (2026-12-09)
- `docker-compose.yml` (postgres/pgvector, redis, api) + `backend/Dockerfile`.
- SQLAlchemy 2.x models and Alembic migration `0001_initial_schema.py` (documents/document_versions/document_chunks, `vector` extension, HNSW + GIN indexes).
- Idempotent, content-hash-deduped document ingestion/reindex/deactivate (`DocumentIngestionService`); `scripts/ingest_documents.py`.
- `PgVectorHybridRetriever`: pgvector semantic search + PostgreSQL full-text keyword search merged by Reciprocal Rank Fusion (ADR 0007); shared `Retriever` protocol so `RagService` works against either retrieval backend via `RETRIEVAL_MODE`.
- Provisional access-classification ceiling enforced and tested at the retrieval layer.
- Document management API: `POST/GET /api/v1/documents`, `GET /{id}`, `POST /{id}/reindex`, `POST /{id}/deactivate`.
- 12 new tests (27 total); all Phase 2 tests skip cleanly (not fail) when Postgres isn't reachable.
- Verified end-to-end against the real `docker compose` stack from a clean `docker compose down -v`; two real bugs found and fixed in the process (container path mismatch, mock-provider snippet bug) - see `evidence/phase-2-pgvector-smoke-test.md`.

### Phase 1 — Baseline RAG Application (2026-12-09)
- `backend/pyproject.toml` + `uv.lock`: Python 3.12, FastAPI, Pydantic v2, OpenAI SDK v3.x, numpy, pyyaml.
- 17 synthetic underwriting policy documents (`data/policies/`), including a deliberately superseded/conflicting `CREDIT-001` v1.0/v2.0 pair.
- Domain models, API schemas, `EmbeddingProvider`/`LLMProvider` protocols, OpenAI + deterministic mock provider implementations.
- In-memory cosine-similarity retriever; `GroundedAnswerGenerator` enforcing citation grounding against retrieved evidence in code.
- FastAPI app: `/health/live`, `/health/ready`, `POST /api/v1/rag/ask`, `X-API-Key` auth stub, basic input validation.
- 15 passing tests (unit + integration), all network-free by construction; `ruff`/`mypy` clean.
- First evidence artifact: `evidence/phase-1-mocked-smoke-test.md` (mocked, clearly labeled as such).

### Phase 0 — Planning and Architecture (2026-12-09)
- Initial repository scaffold per spec §10.
- `IMPLEMENTATION_PLAN.md`, `CLAUDE.md`, `PROJECT_STATUS.md`.
- ADRs 0001-0006 (modular monolith, pgvector, dependency version strategy, observability abstraction, async evaluation outbox, deterministic + LLM-judge evaluation).
- Architecture diagrams: system context, component, request sequence, ingestion sequence, evaluation sequence, ER diagram.
- `.gitignore`, `.env.example`, `LICENSE` (MIT), root `README.md`.
- No application code yet — Phase 0 is planning only.

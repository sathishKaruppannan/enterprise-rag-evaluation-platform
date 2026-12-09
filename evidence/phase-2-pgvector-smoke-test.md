# Phase 2 Smoke Test — Persistent Hybrid Retrieval (mocked embeddings, real Postgres/pgvector)

**Date:** 2026-12-09T21:00:55Z
**Built on commit (parent):** `87cdf303ab84beec8e13693f8c8ab4e87500b7e3` (Phase 1, committed together with the Phase 2 commit that follows it)
**Mode:** `PROVIDER_MODE=auto`, no `OPENAI_API_KEY` set → mock embeddings/LLM (dim=1536, matching the pgvector column). **No external paid API calls were made.**
**Infra:** real `docker compose up -d --build` stack — `pgvector/pgvector:0.8.6-pg16`, `redis:7-alpine`, and the backend's own `Dockerfile` image — not mocked, not simulated.

## 1. Clean-slate migration (the actual Phase 2 acceptance criterion)

```
$ docker compose down -v        # removes all volumes - truly empty DB
$ docker compose up -d --build  # postgres, redis, api all become healthy
$ docker compose exec api alembic upgrade head
INFO  [alembic.runtime.migration] Running upgrade  -> 0001, initial schema
```

Schema verified after upgrade: `vector` extension installed (0.8.6), `documents`/`document_versions`/`document_chunks` tables present, `document_chunks.embedding` is `vector(1536)`, HNSW index (`vector_cosine_ops`) and GIN full-text index both present. A full destructive `alembic downgrade base` → re-`upgrade head` round-trip was also run manually against the dev database (tables dropped to just `alembic_version`, then fully recreated) - confirmed clean both directions.

## 2. Bug found and fixed during this smoke test

`Settings.policies_dir` is computed relative to the backend package's own file location. That computation gives the right path in local dev (`repo_root/data/policies`) but the **wrong** path inside the container (`/data/policies` instead of the actual mount point `/app/data/policies`), because the container's directory layout (`WORKDIR /app`, code at `/app/app`) differs from the repo's (`backend/app`). Caught by actually running the ingestion endpoint against the container rather than assuming the path logic was layout-agnostic. Fixed with an explicit `POLICIES_DIR=/app/data/policies` override in `docker-compose.yml`'s `api` service environment - documented inline in the compose file.

A second bug (same root cause: not exercising the real path) surfaced once ingestion worked: `MockLLMProvider`'s snippet extraction picked the blank line between a chunk's `## Header` and its body text as the "first body line," producing an empty answer (`"Based on Dealer Eligibility Policy: "`). Fixed in `app/providers/mock_provider.py` by also filtering blank lines, not just header lines. Verified via `uv run pytest` (27/27 still pass) and by rebuilding the container and re-querying.

## 3. Ingestion via the real containerized API

```
$ curl -X POST http://localhost:8000/api/v1/documents -H "X-API-Key: dev-local-key"
```
17 files processed, all `"status": "created"` (clean DB). Resulting row counts:

```sql
select count(*) from documents;         -- 16
select count(*) from document_versions; -- 17
select count(*) from document_chunks;   -- 85
```

Re-running the same `POST /api/v1/documents` call a second time (proven in the automated suite, `test_post_documents_ingest_is_idempotent`) reports all 17 as `"status": "unchanged"` - no duplicate rows, confirming idempotent content-hash-based dedup.

## 4. Hybrid retrieval through the full containerized stack (real HTTP, not TestClient)

Request:
```json
{"question": "Can an inactive dealer submit a loan application?"}
```

Response (abridged):
```json
{
  "answer": "Based on Dealer Eligibility Policy: Only dealers with an Active status in the dealer management system may submit loan applications. An inactive, suspended, or terminated dealer cannot submit a loan application under any circumstances, regardless of applicant creditworthiness.",
  "citations": [{"document_id": "DEALER-001", "chunk_id": "DEALER-001-v1.0-C02", "policy_version": "1.0", "source": "dealer_eligibility_policy.md"}],
  "status": "answered",
  "retrieved_chunks": [
    {"document_id": "DEALER-001", "chunk_id": "DEALER-001-v1.0-C02", "rank": 1, "score": 1.0, "source": "dealer_eligibility_policy.md"},
    {"document_id": "EXCEPTION-001", "chunk_id": "EXCEPTION-001-v1.0-C05", "rank": 2, "score": 0.4919, "source": "policy_exception_handling.md"},
    {"document_id": "COBORROWER-001", "chunk_id": "COBORROWER-001-v1.0-C01", "rank": 3, "score": 0.4841, "source": "co_borrower_cosigner_policy.md"},
    {"document_id": "CREDIT-001", "chunk_id": "CREDIT-001-v2.0-C04", "rank": 4, "score": 0.4766, "source": "credit_eligibility_policy_v2.md"},
    {"document_id": "DEALER-001", "chunk_id": "DEALER-001-v1.0-C05", "rank": 5, "score": 0.4692, "source": "dealer_eligibility_policy.md"}
  ]
}
```

Scores are the Reciprocal-Rank-Fusion merge of the semantic (pgvector cosine) and keyword (Postgres full-text) legs, normalized against the top result (ADR 0007) - ranks strictly increasing, scores non-increasing, exactly as asserted in the automated test.

## 5. Automated test suite

```
$ uv run pytest -v        # with docker compose postgres running
27 passed in 0.72s

$ docker compose stop postgres && uv run pytest -q   # with postgres down
15 passed, 12 skipped in 0.26s   # Phase 1 tests unaffected; Phase 2 DB tests skip, not fail

$ uv run ruff check . && uv run ruff format --check . && uv run mypy app
All checks passed / 56 files already formatted / Success: no issues found in 45 source files
```

Covers, per the Phase 2 acceptance criteria: migration apply-from-empty + idempotent re-apply + schema shape (`test_migrations.py`); idempotent ingestion, document CRUD, reindex, deactivate (`test_documents_endpoint.py`); ranked hybrid retrieval and the access-classification ceiling excluding a `RESTRICTED` lending-partner document from a `PUBLIC`-cleared query while confirming it's still findable at `RESTRICTED` clearance - so the exclusion assertion isn't vacuous (`test_pgvector_retrieval.py`).

## What this does and does not prove

- Proves: real PostgreSQL + pgvector + full-text search + HNSW/GIN indexes work end-to-end through the actual `Dockerfile`-built container, not just against a dev-machine Postgres; ingestion is genuinely idempotent (hash-compared, not just advertised); the classification-ceiling filter actually removes rows from the result set, verified against a case where it would otherwise have matched.
- Does **not** prove: anything about live OpenAI embedding quality/cost in this persistent path (still mocked, same open item as Phase 1) - the embeddings are the deterministic hashing vectorizer at dim 1536, not a real semantic embedding model.

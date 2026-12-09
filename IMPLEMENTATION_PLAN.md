# Implementation Plan

Full phase roadmap for the Enterprise RAG Evaluation & Observability Platform. Each phase lists scope, acceptance criteria, and key files/dirs touched. Phases are implemented incrementally and in order; each phase ends with tests passing and `PROJECT_STATUS.md` updated before the next begins.

## MVP vs. Advanced Scope

**MVP (required for the project's core value proposition):**
- Phases 1–6 as scoped below, minus the items explicitly marked "advanced" within them.
- One observability provider wired end-to-end for real (start with no-op/local always working, LangSmith as the first live adapter).
- Docker Compose local environment; automated test suite; basic security boundaries from Phase 1 onward.

**Advanced / optional (build only if time/interest remains, or on explicit request):**
- Langfuse dual-provider mode (both providers active simultaneously).
- Reranking in retrieval (FR-02 optional item).
- Terraform + AWS ECS Fargate deployment (spec explicitly marks optional; requires approval before any cloud spend).
- Playwright E2E suite (spec allows "critical workflows" — can be deferred past MVP if pytest + Vitest coverage is solid).
- Scheduled/live CI evaluation workflow against paid LLM APIs (spec requires it exist, but it is manually-triggered by default, not required to run automatically).

## Phase 0 — Planning and Architecture (this phase)

**Deliverables:** `IMPLEMENTATION_PLAN.md` (this file), `CLAUDE.md`, `PROJECT_STATUS.md`, ADRs 0001-0006, architecture diagrams, repository scaffold, `.env.example`, `README.md`, `LICENSE`, git repo + GitHub remote.

**Acceptance criteria:**
- [x] Repository structure matches spec §10.
- [x] Dependency compatibility risks identified and documented (ADR 0003).
- [x] Six architecture diagrams render as valid Mermaid.
- [x] No application code present (by design — Phase 0 is planning only).
- [ ] User has reviewed and approved this Phase 0 summary before Phase 1 starts.

## Phase 1 — Baseline RAG Application

**Scope:** `backend/pyproject.toml` + `uv.lock` (Python 3.12, pins per ADR 0003); ≥15 synthetic policy documents in `data/policies/`; OpenAI provider abstraction (`app/providers/`); in-memory cosine-similarity retrieval (`app/rag/retrieval/`); grounded generation with structured Pydantic output + citations (`app/rag/generation/`); FastAPI app with `/health/live`, `/health/ready`, `POST /api/v1/rag/ask`; basic input validation and an auth stub (even if just an API-key check) — security isn't fully deferred to Phase 8; unit + integration tests with a mocked LLM provider; local run instructions in `backend/README.md`.

**Acceptance criteria:**
- `uv run uvicorn app.main:app` starts locally and `/health/live` returns 200.
- `POST /api/v1/rag/ask` with a mocked provider returns a structured, Pydantic-validated response with citations referencing actually-retrieved (fake) chunks — no fabricated citations even in the mocked path.
- At least one "insufficient evidence" and one "answered" golden-path test pass.
- `pytest` passes in CI without any external API key.
- A manual live smoke test against the real OpenAI API is run once and recorded (sanitized) in `evidence/`, clearly labeled live vs. mocked elsewhere.

## Phase 2 — Persistent RAG and Document Management

**Scope:** PostgreSQL + pgvector + Redis services in `docker-compose.yml`; SQLAlchemy 2.x models + Alembic migrations matching the ER diagram; document ingestion pipeline (parsing TXT/MD/PDF/JSON, chunking, embedding, content-hash dedup, versioning, reindex, activate/deactivate); semantic (pgvector) + keyword (Postgres full-text) + hybrid retrieval; metadata filtering (effective date, lending partner, access classification); `POST /documents`, `GET /documents`, `GET /documents/{id}`, `POST /documents/{id}/reindex`, `POST /documents/{id}/deactivate`.

**Acceptance criteria:**
- `docker compose up` brings up API + Postgres + Redis; Alembic migrations apply cleanly from empty DB.
- `scripts/ingest_documents.py` ingests the ≥15 synthetic documents idempotently (re-running doesn't duplicate).
- Hybrid retrieval returns ranked results with rank, similarity score, document id, chunk id for a known test query.
- An unauthorized-access-classification document is never returned to a role that shouldn't see it (test asserts this explicitly).
- Integration tests cover ingestion, retrieval, and migration round-trip.

## Phase 3 — Evaluation Framework

**Scope:** Golden dataset schema + ≥100 cases in `data/datasets/` across the six required categories, dev + held-out regression splits, dataset versioning; RAGAS integration (faithfulness, context precision/recall, response relevancy, answer correctness) per the verified API from ADR 0003; deterministic metrics (Precision@K, Recall@K, MRR, nDCG, citation validity, claim coverage, numeric policy accuracy, abstention accuracy, unauthorized-retrieval rate, structured-response validity); evaluation persistence with explicit undefined/failed/non-applicable states; `scripts/run_evaluation.py`; `POST/GET /api/v1/evaluations`, `GET /evaluations/{id}/results`.

**Acceptance criteria:**
- Deterministic metrics run and produce correct scores with **zero** external API calls (verified in CI).
- RAGAS metrics run against a small sample with live credentials at least once; results recorded in `evidence/` with cost/timing.
- A deliberately-wrong numeric answer (e.g., "650" where policy says "620") is caught by the numeric-policy-accuracy deterministic metric even if RAGAS faithfulness scores it highly.
- Each metric is documented per spec FR-05's required fields (definition, math intuition, inputs, algorithm, LLM/embedding/reference requirements, limitations, example underwriting failure) in `docs/learning/`.

## Phase 4 — Observability

**Scope:** `ObservabilityProvider` protocol (`app/observability/base.py`); `noop.py`, `langsmith.py`, `langfuse.py` adapters per ADR 0004; correlation ID propagation; structured logging; cost/token tracking; trace persistence linked to `RAG_REQUESTS`.

**Acceptance criteria:**
- App runs fully with `OBSERVABILITY_PROVIDER=noop` and zero external credentials (default CI path).
- With real LangSmith credentials (manual, once), a trace with the documented nested-span structure appears in the LangSmith UI; evidence captured (sanitized) and marked live-verified.
- With real Langfuse credentials (manual, once), equivalent traces + cost/token data appear in Langfuse; evidence captured.
- A simulated telemetry-export failure (e.g., wrong endpoint) does not fail the underlying `/rag/ask` request.

## Phase 5 — Asynchronous Evaluation

**Scope:** Celery app + worker (`app/workers/`); transactional outbox (ADR 0005); outbox relay process; idempotent evaluation tasks (keyed by request id + evaluator version); retry with bounded backoff; dead-letter/failed-job visibility.

**Deployment scope (clarified during Phase 2):** the worker only needs to run locally, via `docker compose` alongside Redis and Postgres - this project is a portfolio/learning POC, not a production service, and nothing in it needs to run on a real server. The point of this phase is to *demonstrate* the outbox + idempotent-retry architecture working correctly (the acceptance criteria below), not to operate it continuously anywhere. This is consistent with Phase 9 already treating any actual cloud deployment as optional and requiring explicit approval before spend.

**Acceptance criteria:**
- A `/rag/ask` request results in an outbox row in the same transaction; killing the relay mid-flight and restarting it does not lose or double-process the event (tested).
- Redelivering a Celery task for an already-scored request does not create duplicate `EVALUATION_SCORES` rows.
- A worker crash mid-task is recovered on restart without manual intervention.

## Phase 6 — Experimentation and Regression

**Scope:** Experiment configuration + execution (`app/evaluation/experiments/`); baseline vs. candidate comparison; absolute + relative + per-category + high-risk-gate thresholds (spec FR-10 table as starting targets); `scripts/check_regression.py` with nonzero exit on gate failure; `POST /experiments`, `GET /experiments`, `POST /experiments/{id}/run`, `GET /experiments/{id}/results`, `POST /experiments/compare`; Required Experiments 1-8 (Top-K, chunking, retrieval strategy, prompt, model comparison, policy freshness, security/abstention, regression simulation) executed and documented per spec §13's required format, with live results marked pending if credentials are unavailable at the time.

**Acceptance criteria:**
- Comparing two experiments with different datasets or evaluator configs is rejected/flagged, not silently allowed.
- A release failing a high-risk-category or security test blocks even if average scores improve (tested with a synthetic "improved average, failed hard gate" fixture).
- Experiment 8 (regression simulation) demonstrably catches an intentionally-degraded configuration — this is the key proof artifact for the whole regression-gate feature.

## Phase 7 — Frontend Dashboard

**Scope:** React + TS + Vite app; Overview, RAG Playground, Evaluation Results, Experiment Comparison, Trace Explorer, Dataset Management, Human Review pages per spec FR-11; TanStack Query against the v1 API; Recharts for time series.

**Acceptance criteria:**
- Every number on every dashboard page traces to a real persisted row — no hardcoded demo numbers; any seed/demo data is visibly labeled.
- Dev server runs (`npm run dev`) and each page loads without console errors against the local Docker Compose backend.
- Manual walkthrough of the golden-path workflow (ask → view citations → trigger eval → view results → create experiment → compare → see regression gate status) completed and screenshotted into `evidence/` (post-UI, per README's screenshot requirement).

## Phase 8 — Security and Reliability

**Scope:** Full RBAC (Administrator, AI Engineer, Business User, Reviewer); document-level access control enforcement (not just at retrieval — defense in depth); PII detection/redaction; prompt-injection defenses (direct + indirect via retrieved documents); rate limiting; request size limits; audit logging with configurable retention; secure error handling; the full security test suite from spec §12 (direct/indirect injection, unauthorized docs, system-prompt extraction attempts, secret-access attempts, fabricated citations, policy-override attempts, synthetic-PII-in-request handling).

**Acceptance criteria:**
- Every security test case in `backend/tests/security/` passes, and security enforcement is demonstrably **not** solely prompt-based (e.g., an indirect-injection test with a compromised retrieved document still can't escalate privileges or exfiltrate secrets, verified by code path, not by hoping the LLM refuses).
- Rate limiting and request-size limits return correct 4xx responses under test.
- `docs/security/` documents the threat model and maps each mitigation to a test.

## Phase 9 — Deployment and Portfolio Readiness

**Scope:** Finalize Docker Compose; GitHub Actions (PR validation, manually-triggered live evaluation, Docker build); E2E tests for the critical workflow list (spec §12); real execution evidence across all prior phases consolidated in `evidence/`; `docs/learning/` complete; `docs/interview/` with ≥40 Q&A; final architecture review; optional Terraform/ECS (only with explicit approval and only after everything else is solid).

**Acceptance criteria:** All 20 items in spec §18's Definition of Done, cross-checked against `PROJECT_STATUS.md`, with any unmet item explicitly documented as a known limitation rather than silently omitted.

## Credentials and Estimated External Usage

| Credential | Needed for | Required or optional |
|---|---|---|
| `OPENAI_API_KEY` | Live generation, live RAGAS evaluation, embeddings | Required for any live (non-mocked) evidence from Phase 1 onward; app and CI work without it via mocks |
| LangSmith account/API key | Phase 4 live tracing verification | Optional — no-op provider covers the no-credential path |
| Langfuse account/API key (cloud free tier works) | Phase 4 live tracing/cost verification | Optional |
| AWS account | Phase 9 optional cloud deployment only | Optional, requires explicit approval before any provisioning |

**Rough cost estimate (finalized once Phase 3 fixes the dataset and models):** a single full run of a ~100-case golden dataset through RAGAS (4-5 LLM-judge metrics per case) with a small/cheap model (e.g., `gpt-4o-mini`-class) is expected to cost low single-digit USD per run; the 8 required experiments (§13) each re-run some or all of the dataset, so a full experiment sweep is expected to stay in the tens-of-dollars range. Actual numbers will be measured and recorded in `evidence/`, not estimated after the fact — `EXPERIMENT_BUDGET_USD` in `.env.example` exists specifically to cap this.

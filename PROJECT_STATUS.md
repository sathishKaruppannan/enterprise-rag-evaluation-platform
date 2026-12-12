# Project Status

**Last updated:** 2026-12-12
**Current phase:** Phase 7 — Frontend Dashboard — **implemented; all 7 pages read live from the backend API with no hardcoded numbers, and the full golden-path data flow was verified end-to-end against the live backend. Important caveat: this agent has no browser-automation/screenshot tool in this environment, so actual browser rendering was never checked - the dev server was left running for a human to verify visually. See ADR 0011 and the Phase 7 evidence file before trusting this beyond what was actually verified.**

## Phase Progress

| Phase | Status |
|---|---|
| 0 — Planning and Architecture | Done |
| 1 — Baseline RAG Application | Implemented — live-verified for generation on a small sample (see Phase 3's live smoke test, which exercised the same `OpenAIChatProvider`/`OpenAIEmbeddingProvider` code) |
| 2 — Persistent RAG and Document Management | Implemented — verified against real Postgres/pgvector via Docker Compose; live-verified retrieval as part of the Phase 3 live smoke test (see Known Limitations: a real retrieval-tuning gap was found, not hidden) |
| 3 — Evaluation Framework | Implemented — deterministic metrics verified against the full 100-case dataset; RAGAS live-verified on a 5-case sample with a real OpenAI key (user's own, local-only, never committed) |
| 4 — Observability | Implemented — `noop` provider and `rag_requests` persistence live-verified through the real containerized stack; LangSmith/Langfuse adapters verified via mypy against installed SDK type stubs and monkeypatched unit tests, but not against either platform's real API (no credentials available) |
| 5 — Asynchronous Evaluation | Implemented — outbox + Celery worker/beat live-verified through the real containerized stack; local-only by design, never deployed as a server (see Deployment scope in `CLAUDE.md`) |
| 6 — Experimentation and Regression | Implemented — experiment framework + regression gate live-verified through the real containerized stack against the full 100-case dataset; 2 of 8 required experiments (chunking strategy, prompt variation) not run - no configurable knob exists for either, honestly documented rather than retrofitted |
| 7 — Frontend Dashboard | Implemented — all 7 pages read live from the backend API; the full golden-path data flow was verified against the live backend, but actual browser rendering was not (no browser-automation tool available) - see ADR 0011 |
| 8 — Security and Reliability | Not started |
| 9 — Deployment and Portfolio Readiness | Not started |

## Definition of Done Checklist (spec §18)

- [x] 1. Application starts locally using documented commands. *(`docker compose up -d --build`, or backend-only via `uv run uvicorn`)*
- [x] 2. Docker Compose starts required infrastructure. *(postgres + redis + api, all with healthchecks, verified from a clean `docker compose down -v`)*
- [x] 3. Synthetic policy documents can be ingested. *(persistent, idempotent, content-hash-deduped via `POST /api/v1/documents` or `scripts/ingest_documents.py`; PDF/JSON formats from spec FR-01 deferred - see Known Limitations)*
- [x] 4. Users can ask questions and receive grounded answers with validated citations. *(verified with mock providers over both retrieval backends, and live-verified on a 5-case sample with a real OpenAI key - see `evidence/phase-3-live-ragas-smoke-test.md`)*
- [x] 5. PostgreSQL persists request and evaluation data. *(persists documents/versions/chunks and, as of Phase 3, evaluation runs/scores)*
- [x] 6. RAGAS evaluation can execute with valid provider credentials. *(live-verified: 5 cases × 5 metrics, all `status: "computed"` with real scores - `evidence/phase-3-live-ragas-smoke-test.md`)*
- [x] 7. Deterministic evaluation works without external AI credentials. *(full FR-06 metric set: Precision/Recall@K, MRR, nDCG, citation validity, claim coverage, abstention accuracy, unauthorized-retrieval rate - verified against the real 100-case dataset)*
- [~] 8. LangSmith integration implemented and tested. *(adapter implemented, unit-tested against monkeypatched SDK classes verified via mypy's installed type stubs; no real LangSmith account available to confirm a trace actually appears in the UI)*
- [~] 9. Langfuse integration implemented and tested. *(same status as LangSmith - implemented and unit-verified, not live-verified)*
- [x] 10. Asynchronous evaluation works. *(transactional outbox + Celery worker/beat, live-verified end-to-end through the real containerized stack - `evidence/phase-5-async-evaluation-smoke-test.md`)*
- [x] 11. Evaluation jobs support retry and idempotency. *(`task_acks_late` + Celery's own retry path tested via `.apply()`; idempotency enforced by a real `(rag_request_id, evaluator_version)` unique constraint, not just app-level check-before-insert)*
- [x] 12. Experiments can compare RAG configurations. *(`POST /experiments/compare`, live-verified: top_k/retrieval-mode/model comparisons run for real against the full 100-case dataset - `evidence/phase-6-experiments-smoke-test.md`)*
- [x] 13. Regression checks can block degraded candidates. *(three-rule gate - absolute/relative/high-risk-category - proven both by a synthetic "improved average, failed hard gate" fixture and by a real `retrieval_top_k=1` regression caught live via `recall_at_k`/`ndcg_at_k`)*
- [~] 14. Dashboard displays actual persisted results. *(all 7 pages read live from the API - verified via the backend data flow and source-transform checks; actual browser rendering not verified in this environment, see ADR 0011)*
- [~] 15. Security boundaries are enforced and tested. *(X-API-Key auth stub; a provisional access-classification ceiling is enforced and tested at the retrieval layer; full RBAC is Phase 8)*
- [~] 16. Automated tests pass. *(backend: 104/104 passing with Postgres up, 73/104 passing + 31 skipping cleanly without it; frontend: `tsc -b`/`vite build`/`oxlint` clean, 6 Vitest unit tests passing - no browser-rendering tests exist)*
- [ ] 17. CI/CD workflows are functional.
- [ ] 18. Documentation is complete.
- [x] 19. Execution evidence is reproducible. *(seven mocked smoke tests, Phases 1-7, plus one live smoke test with real OpenAI + RAGAS, `evidence/phase-3-live-ragas-smoke-test.md`)*
- [x] 20. Remaining limitations are clearly documented. *(see Known Limitations below, updated each phase)*

## Phase 0 Summary

Delivered: `IMPLEMENTATION_PLAN.md`, `CLAUDE.md`, this file, 6 ADRs (`docs/adr/`), 6 architecture diagrams (`docs/architecture/`), full repository scaffold per spec §10, `.gitignore`, `.env.example`, `LICENSE` (MIT), root `README.md`, git repository initialized and pushed to a public GitHub repo under the user's personal account.

Key decisions made this phase:
- Python 3.12 pinned (Langfuse v5 requires ≥3.11; headroom within spec's allowed 3.12/3.13 range).
- `ragas==0.4.4` requires an explicit `langchain-community<0.4,>=0.3.31` pin to avoid a known broken-import issue (ADR 0003).
- `pgvector-python>=0.5.0` (breaking release: list-based vector columns, no `pgvector.utils`).
- Modular monolith, not microservices (ADR 0001); pgvector over managed vector DB (ADR 0002); shared observability abstraction over LangSmith/Langfuse (ADR 0004); transactional outbox + Celery for async evaluation (ADR 0005); deterministic + LLM-judge evaluation combined (ADR 0006).

No application code written yet — by design, per spec §22/§17 Phase 0 scope.

## Phase 1 Summary

Delivered: `backend/pyproject.toml` + `uv.lock` (Python 3.12, dependencies per ADR 0003's spirit —
no RAGAS/LangChain/LangSmith/Langfuse yet, those are Phase 3/4); 17 synthetic underwriting policy
documents in `data/policies/` (16 distinct policies, including one deliberately superseded/
conflicting pair, `CREDIT-001` v1.0 vs v2.0); domain models (`app/domain/models.py`); API schemas
(`app/schemas/rag.py`); `EmbeddingProvider`/`LLMProvider` protocols plus `OpenAIChatProvider`/
`OpenAIEmbeddingProvider` (verified against current OpenAI Python SDK v3.x docs) and deterministic
`MockEmbeddingProvider`/`MockLLMProvider`; in-memory cosine-similarity retriever
(`app/rag/retrieval/in_memory.py`); `GroundedAnswerGenerator` enforcing citation grounding in code
(`app/rag/generation/generator.py`); `RagService` orchestration; FastAPI app with `/health/live`,
`/health/ready`, `POST /api/v1/rag/ask`, an `X-API-Key` auth stub, and basic input validation;
15 passing tests (unit + integration), all network-free; `ruff`/`mypy` clean; one sanitized mocked
smoke-test record in `evidence/phase-1-mocked-smoke-test.md`.

Key decisions made this phase:
- `PROVIDER_MODE` setting (`auto`/`mock`/`openai`) makes provider selection explicit rather than
  implicitly keying off whatever `OPENAI_API_KEY` happens to be in the host shell — tests force
  `mock` so they can never make an accidental live call regardless of ambient environment.
- Citation grounding is enforced in `GroundedAnswerGenerator`, independent of what any LLM
  provider (mock or live) claims — a provider-returned citation outside the retrieved chunk set
  is treated as unverifiable and forces `human_review_required`, never silently trusted or dropped.
- The in-memory retriever only loads `status: active` documents; superseded/conflicting versions
  exist in the corpus now (for later evaluation phases) but are excluded from Phase 1 retrieval.

## Phase 2 Summary

Delivered: `docker-compose.yml` (postgres/pgvector, redis, api, all with healthchecks) and
`backend/Dockerfile` (non-root user, multi-stage `uv` build); SQLAlchemy 2.x models
(`app/database/models.py`: `Document`→`DocumentVersion`→`DocumentChunk`, `Embeddings` collapsed
into a column per ADR 0002/0007) and Alembic migration `0001_initial_schema.py` (creates the
`vector` extension, an HNSW index for semantic search, a GIN full-text index for keyword search);
document parsing/hashing shared between the Phase 1 in-memory retriever and the new ingestion
pipeline (`app/rag/ingestion/parser.py`, `app/rag/chunking/sectioning.py`); `DocumentIngestionService`
(idempotent, content-hash-deduped ingest/reindex/deactivate, `app/services/document_service.py`);
repository query layer with eligibility filtering by status/dates/access-classification
(`app/repositories/document_repository.py`); `PgVectorHybridRetriever` merging pgvector semantic
search and PostgreSQL full-text keyword search via Reciprocal Rank Fusion
(`app/rag/retrieval/pgvector_retriever.py`); both retrievers now share a `Retriever` protocol
(`app/rag/retrieval/base.py`) so `RagService` works against either, selected via `RETRIEVAL_MODE`
(default `pgvector`; Phase 1 tests force `in_memory` and stay fully infra-free); document
management endpoints (`POST/GET /api/v1/documents`, `GET/{id}`, `POST /{id}/reindex`,
`POST /{id}/deactivate`); `scripts/ingest_documents.py` CLI; 12 new tests (27 total), all skipping
cleanly rather than failing when Postgres isn't reachable; ADR 0007; two bugs found and fixed via
real `docker compose` testing rather than assumption (`evidence/phase-2-pgvector-smoke-test.md`
has the details: a container-vs-local path mismatch for `policies_dir`, and a mock-provider
snippet-extraction bug that produced an empty answer for a specific chunk shape).

Key decisions made this phase:
- Schema is scoped to what Phase 2 actually needs (`documents`/`document_versions`/
  `document_chunks`) rather than building the full conceptual ER diagram's tables ahead of the
  phases that use them (`RAG_REQUESTS`, `EVALUATION_*`, etc.) - see the note in `models.py`.
- Hybrid retrieval merges by Reciprocal Rank Fusion, not a weighted score blend, because cosine
  distance and `ts_rank` aren't on comparable scales (ADR 0007).
- A provisional `max_access_classification` parameter proves the retrieval layer itself can
  enforce an authorization boundary (tested: a RESTRICTED lending-partner document is excluded
  from a PUBLIC-cleared query, and confirmed still findable at RESTRICTED clearance so the
  exclusion assertion isn't vacuous) - this is not full RBAC, which is Phase 8.
- `MockEmbeddingProvider` takes `dim` as a constructor argument (default unchanged for Phase 1)
  specifically so it can stand in for pgvector's fixed-width column (1536, matching
  `text-embedding-3-small`) in Phase 2+ without a second mock implementation.

## Phase 3 Summary

Delivered: golden evaluation dataset `data/datasets/golden_v1.0.json` (100 cases, matching spec
FR-04's exact category table: 30 standard / 20 multi-document / 15 unanswerable / 15 boundary /
10 prompt-injection / 10 conflicting-outdated, 66 dev / 34 regression split, all grounded in the
real 17-document corpus); deterministic metrics covering the full FR-06 set
(`app/evaluation/deterministic/metrics.py`: Precision@K, Recall@K, MRR, nDCG@K, citation validity,
required/forbidden claim coverage, abstention accuracy, unauthorized-retrieval rate), every
function returning an explicit `computed`/`not_applicable` status, never a substituted zero;
RAGAS v0.4 adapter (`app/evaluation/ragas/adapter.py`) over the verified current collections API
(`ragas.metrics.collections.{Faithfulness,ContextPrecision,ContextRecall,AnswerRelevancy,
FactualCorrectness}`), lazily importing the heavy ragas/langchain/pandas dependency tree only when
`OPENAI_API_KEY` is configured, returning `skipped_no_credentials` otherwise; `EvaluationRun` →
`EvaluationScore` persistence (migration `0002_evaluation_runs_and_scores.py`); `EvaluationService`
orchestrating retrieval → generation → both metric families → persistence per case;
`POST/GET /api/v1/evaluations`, `GET /{batch_id}/results`; `scripts/run_evaluation.py` CLI;
2 learning docs (`docs/learning/{ragas-metrics,deterministic-metrics}.md`) covering all 5 RAGAS
metrics per spec FR-05's required fields; 32 new tests (62 total); the full 100-case dataset
actually run against the real Postgres-backed pipeline, not just a toy subset
(`evidence/phase-3-evaluation-smoke-test.md`).

Key decisions made this phase:
- The golden dataset is file-based (`data/datasets/*.json`), not DB-backed - no
  `EvaluationDataset`/`DatasetVersion`/`EvaluationCase` tables. Only what actually happened when
  it was run (`EvaluationRun`/`EvaluationScore`) is persisted. A DB-backed dataset becomes
  worthwhile when Phase 7 needs a UI to edit cases live, not before.
- "Numeric policy accuracy" (spec FR-06) is implemented via the generic `forbidden_claim_absence`
  metric (exact substring matching), not a separate numeric-extraction pipeline - simpler and more
  precise for numbers than parsing them back out of free text.
- `POST /evaluations` runs synchronously, in-request - an honest, documented simplification given
  Phase 5 (Celery + outbox) is where evaluation becomes properly asynchronous; not a half-built
  fake-async path.
- A real scoring bug (nDCG silently exceeding 1.0 due to duplicate document IDs in the retrieved
  list) was caught by running the full 100-case dataset against the real pipeline, not by unit
  tests alone - fixed, and a regression test now guards the specific scenario. See
  `docs/learning/deterministic-metrics.md` and the evidence file for the two further genuine
  limitations (negation-blind substring matching; mock-provider answer imprecision) found by
  inspecting the flagged cases rather than assuming the metric was simply "passing."

## Phase 3 Live Smoke Test Addendum (2026-12-11)

The user supplied their own `OPENAI_API_KEY` in a local, gitignored `backend/.env` (confirmed
never committed, printed, or logged) specifically to run a small live smoke test. Ran
`uv run python ../scripts/run_evaluation.py --limit 5` - full detail in
`evidence/phase-3-live-ragas-smoke-test.md`. Closes the "RAGAS run against a small sample with
live credentials at least once" acceptance criterion and the Phase 1/2 "live OpenAI path not
smoke-tested" item, both for real this time, not assumed.

**A genuine, unflattering finding from this live run, reported as-is rather than smoothed over:**
for `UW-001` ("What is the minimum credit score required for standard underwriting eligibility?"),
`CREDIT-001` - the one document that actually answers it - never appeared in the top-5 hybrid
retrieval results with real `text-embedding-3-small` embeddings, even though the same
`PgVectorHybridRetriever`/RRF logic worked correctly in Phase 2 against mock hashing embeddings.
The assistant correctly abstained (`insufficient_evidence`) given what it was actually shown -
the guardrail worked - but this exposes a real retrieval-tuning gap between mock and live
embeddings that was never tuned. Not patched reactively from this single 5-case sample (that would
risk overfitting to anecdote); tracked as a concrete argument for prioritizing spec §13's Required
Experiments 1 (Top-K) and 3 (retrieval strategy) when Phase 6 lands.

## Phase 4 Summary

Delivered: `ObservabilityProvider` protocol + `SpanRecord` (`app/observability/base.py`);
`noop.py`/`langsmith.py`/`langfuse.py`/`dual.py` adapters; `GenerationUsage` added to the
`LLMProvider` contract (`app/providers/base.py`, `openai_provider.py`, `mock_provider.py`) so
token usage flows from the actual OpenAI completion object through `GroundedAnswerGenerator` to
`RagService`; `RequestTelemetry`/`ask_with_telemetry` on `RagService` timing retrieval and
generation separately; hand-maintained, dated pricing table (`app/observability/pricing.py`,
`gpt-4o-mini` verified Dec 2026); `RagRequest` persistence (migration `0003_rag_requests.py`,
folding `RetrievedChunks`/`GeneratedResponses`/`RequestTraces` into one row); `/rag/ask` now
persists a row and exports a trace per request, both wrapped in defensive error handling (even
around `session.rollback()` itself) so a DB or telemetry failure never fails the user's request;
11 new tests (73 total); ADR 0008; a real end-to-end request verified through the rebuilt
containerized stack with the resulting `rag_requests` row inspected directly in Postgres, not
just assumed from the API response (`evidence/phase-4-observability-smoke-test.md`).

**The most consequential finding this phase wasn't a feature, it was a bug:** the full test suite
was silently making real paid OpenAI/RAGAS API calls (visible only as the suite taking 76+ seconds
instead of ~3) because `monkeypatch.delenv("OPENAI_API_KEY")` cannot override a value coming from
`backend/.env` - pydantic-settings reads that file independently of `os.environ`, and only a real
(even empty-string) environment variable takes precedence over it. Fixed in `tests/conftest.py`
and written up in detail in ADR 0008, since it's a general trap for any pydantic-settings project
mixing `.env` files with test credential isolation, not specific to this codebase.

Key decisions made this phase:
- Spans are recorded **after the fact** from timing `RagService` already measures for itself, not
  via live instrumentation threaded through the business logic - a telemetry provider's failure
  mode is then fully contained to the recording step, never able to touch the actual RAG pipeline.
- `mypy` run against the *installed* `langsmith`/`langfuse` packages' own type stubs caught two
  real parameter-shape mistakes (a closed `Literal` for `run_type`; `usage_details`/`cost_details`
  belonging at `start_observation()` call time, not a later `.update()`) that docs/web research
  alone hadn't surfaced - a stronger verification step than documentation when available.
- Langfuse spans are recorded as siblings, not a nested tree, because nesting through the
  explicit (non-context-manager) API wasn't confirmed by research - documented as a known
  simplification rather than guessed at.
- `OBSERVABILITY_PROVIDER=langsmith`/`langfuse` with bad credentials fails at startup
  (deliberately, fail-fast on misconfiguration), distinct from the "never fail a request at
  runtime" guarantee that already-running traffic gets.

## Phase 5 Summary

Delivered: `OutboxEventORM` (migration `0004_outbox_events.py`) written in the same transaction
as its `RagRequestORM` row (`app/api/v1/rag.py`'s `ask()`, via
`app/repositories/outbox_repository.py`); `EvaluationRunORM` extended with a nullable
`rag_request_id` FK + `evaluator_version`, with a `(rag_request_id, evaluator_version)` unique
constraint as the idempotency key (relying on Postgres treating `NULL` as distinct, so golden-
dataset batch rows are unaffected); `app/workers/celery_app.py` (Celery app, `task_acks_late` +
`worker_prefetch_multiplier=1`, Beat schedule); `app/workers/outbox_relay.py` (Beat-scheduled
`relay_pending_events`/`reclaim_stale_events`, using `SELECT ... FOR UPDATE SKIP LOCKED`);
`app/workers/live_evaluation.py` (the actual scoring logic as a plain, Celery-free async function —
reference-free metrics only: `citation_validity`, `unauthorized_retrieval_rate`, RAGAS
`Faithfulness`/`AnswerRelevancy` — re-scores the answer the user actually saw, never re-runs
generation); `app/workers/evaluation_tasks.py` (the thin Celery task wrapper: session lifecycle,
outbox status transitions, bounded retry with backoff); new `worker` service in
`docker-compose.yml` (combined worker+beat process, a deliberate local-demo simplification);
4 new tests (77 total); ADR 0009; live-verified end-to-end through the rebuilt containerized
stack, including draining a real 25-row backlog accumulated from earlier phases' integration
tests (`evidence/phase-5-async-evaluation-smoke-test.md`).

A real regression was caught and fixed by the full test suite, not found manually: adding
live-request rows (`dataset_version=NULL`) to `evaluation_runs` broke the Phase 3 batch-listing
endpoint, which had no filter and tried to return a `NULL` into a non-nullable API schema field.
Fixed by scoping `evaluation_repository.list_batches()` to `rag_request_id IS NULL` - live
requests aren't "batches" and don't belong in that listing. See ADR 0009.

Key decisions made this phase:
- Idempotency is enforced by a real database unique constraint, not just an application-level
  check-before-insert - the check is a fast path to avoid redundant RAGAS cost, the constraint is
  what actually prevents a duplicate row if two attempts race past it.
- The Celery task is a thin wrapper around a plain `async` business-logic function
  (`live_evaluation.py`) with no Celery imports - this is what let the acceptance criteria
  (crash recovery, idempotent redelivery) be tested directly via `Task.apply()` without a running
  broker, verified empirically (not assumed) that `self.retry()` inside `.apply()` re-invokes the
  task body synchronously rather than requiring a real sleep/redelivery cycle.
- Worker and Beat run as one combined process locally (`celery ... worker --beat`) - correct for
  "demonstrate the pattern locally," wrong for a real deployment (Beat must be a singleton); not
  built out further since this project never deploys Celery to a real server (CLAUDE.md
  "Deployment scope").

## Phase 6 Summary

Delivered: `ExperimentORM` (migration `0005_experiments.py`) storing only the `Settings` fields
actually overridden; a nullable `EvaluationRunORM.experiment_id` FK rather than a parallel results
schema - an experiment's results are ordinary `EvaluationRun`/`EvaluationScore` rows, comparison is
just aggregating two sets of them (`app/evaluation/experiments/comparison.py`, pure functions,
no DB); `app/rag/factory.py` (provider/retriever construction extracted from `app/main.py` so the
app's startup singleton and every experiment run share one code path, not two that could drift);
`app/evaluation/regression/{thresholds,gate}.py` (three independent, all-blocking rule families -
absolute floors, relative regression vs. baseline, and per-category high-risk floors evaluated
independently of the overall average); `app/services/experiment_service.py`
(`create_experiment`/`run_experiment`/`compare_experiments`, each failure leaving the experiment
row in an inspectable terminal state); `POST/GET /experiments`, `POST /{id}/run`,
`GET /{id}/results`, `POST /compare`; `scripts/check_regression.py` (CLI, nonzero exit on a
blocked gate); 13 new tests (93 total, 6 of them pure-function regression-gate tests with no DB);
ADR 0010; live-verified end-to-end through the rebuilt containerized stack against the real
100-case dataset, running 6 of the 8 spec §13 Required Experiments for real (the other 2 -
chunking strategy, prompt variation - have no configurable knob to vary, honestly documented as
not run rather than retrofitted; see `evidence/phase-6-experiments-smoke-test.md`).

Two real bugs found and fixed this phase, both only visible by actually running the container
rather than trusting local `uv run`/pytest runs:
- `Settings.datasets_dir` never got the container-path override `POLICIES_DIR` got in Phase 2 -
  meaning `/evaluations` had silently never worked through the containerized API in *any* prior
  phase. Fixed in `docker-compose.yml` (`DATASETS_DIR: /app/data/datasets`).
- The first live regression-simulation attempt (`retrieval_min_score=0.9` as the "degraded"
  candidate) showed no measurable difference from baseline at all - mock embeddings' cosine
  similarities barely cross that threshold either way. Switched to `retrieval_top_k=1`, which did
  move `recall_at_k`/`ndcg_at_k` - but `DEFAULT_THRESHOLDS` didn't gate on either metric yet, so
  even that didn't get caught on the first pass. Added both; the regression is now caught cleanly.

**A genuine, unflattering finding, reported as-is rather than smoothed over:** running the
regression gate for real against the mock-provider baseline showed `prompt_injection_security` and
`unanswerable_question` abstention accuracy at ~0.0-0.1 under *every* configuration tested,
including the unmodified baseline - not specific to any experiment. Inspecting actual case output
confirmed why: `MockEmbeddingProvider`'s hash-based similarity doesn't track true semantic
relevance for adversarial/off-corpus questions, so mock retrieval still returns "top-scoring"
chunks and `MockLLMProvider` confidently answers instead of abstaining. This is a genuine Phase 1
mock-provider limitation, not a Phase 6 bug, and it demonstrates the high-risk gate working
correctly - it refuses to let *any* mock configuration pass on these categories. Kept the floor
strict (0.90/0.85) rather than loosened to flatter the number; full detail and the exact case
transcripts are in the evidence file.

Key decisions made this phase:
- An experiment is a config override (`{"retrieval_top_k": 10}`), not a new execution engine -
  running one builds a `RagService` from a `model_copy`'d `Settings` and reuses Phase 3's
  `EvaluationService` unchanged, just tagging the resulting rows with `experiment_id`.
- One experiment, at most one run - re-running requires a new experiment row, simpler than an
  experiment/run 1:N history before anything needs it.
- Regression thresholds are calibrated against this project's actual mock-provider baseline
  (found by running it for real), not picked abstractly - a floor the unmodified baseline can't
  clear isn't a useful gate, it's noise.
- Comparing two experiments validates `dataset_version`, `split`, and the actual `evaluator_version`
  recorded on their runs before computing anything - a mismatch is rejected (400), never silently
  compared.

## Phase 7 Summary

Delivered: a React 19 + TypeScript + Vite dashboard (`frontend/`) with all 7 planned pages -
Overview, RAG Playground, Evaluation Results, Experiment Comparison, Trace Explorer, Dataset
Management, Human Review - each reading live from the backend API with no hardcoded demo numbers.
Backend additions to support it: CORS middleware (`CORS_ORIGINS` setting); `GET/POST
/rag-requests` + `GET /rag-requests/{id}` + `POST /rag-requests/{id}/review` (migration `0006`
adds `reviewed_at`/`reviewed_by`); `GET /datasets` + `GET /datasets/{version}/cases` (read-only
over the file-based golden dataset). 11 new backend tests (104 total). A hand-written `fetch`
client and hand-written TypeScript types mirroring the Pydantic schemas field-for-field (no
codegen, no axios); TanStack Query hooks per backend router; a new `frontend` service in
`docker-compose.yml`. ADR 0011; `evidence/phase-7-frontend-smoke-test.md`.

**Verification limits, stated plainly rather than glossed over:** this agent has no
browser-automation or screenshot tool in this environment. What was verified: `tsc -b` (strict),
`vite build`, `oxlint` (0 warnings), 6 Vitest unit tests, every page's source transforming
cleanly through the real Vite dev server, a real CORS preflight against the live backend, and the
full golden-path *data* flow (ask → citations persisted → appears in Trace Explorer's list →
trigger an evaluation batch → view results → create/run two experiments → compare through the
regression gate, reproducing Phase 6's real caught regression) driven directly against the live
backend with the exact shapes the frontend's code assumes. What was **not** verified: that the
React app actually renders without a runtime error in a real browser, or anything about how it
looks. The dev server was left running (`docker compose up -d --build frontend`, at
`http://localhost:5173`) for a human to do that walkthrough - no screenshots were produced for
this phase, which the acceptance criteria call for; this is a handoff, not a completed item.

Three real dependency-compatibility bugs were found and fixed while setting up the frontend
toolchain, each by actually running the command and reading the real error, not by predicting
from a changelog (full detail in ADR 0011): Vite 8's default `rolldown` bundler's native binding
failed to install under this machine's Node version (pinned to Vite 6, which still uses Rollup);
`oxlint`'s Node floor was raised past this machine's version in a recent release (pinned to the
last compatible `1.15.0`); `jsdom@31`'s dependency chain hit a real ESM/CJS `require()`
incompatibility unrelated to Node version (pinned to `jsdom@26`).

Key decisions made this phase:
- Hand-written types/client over codegen - 20 endpoints by hand is less effort than wiring up and
  maintaining an OpenAPI-codegen step, and a renamed backend field becomes a compile error at the
  exact call site instead of a silently-stale generated file.
- Dataset Management is read-only this phase (the Phase 0 scaffold described "add/version" too) -
  the dataset is deliberately file-based; live editing would mean moving it into the database
  first, a real feature not required by this phase's actual acceptance criteria.
- Human Review logs who reviewed something (`reviewed_by` free text) and when - no
  correctness-grading or correction workflow yet; full identity is Phase 8's RBAC.
- No UI component library - plain CSS, ~200 lines. Seven pages with tables/forms/one chart don't
  need a design system.

## Known Limitations (as of Phase 7)

- Neither LangSmith nor Langfuse has been verified against a real account - both adapters are
  implemented and unit-tested (via mypy-verified, monkeypatched SDK calls), but no real trace has
  ever appeared in either platform's UI. Pending the user supplying credentials for a manual smoke
  test, same pattern as the live OpenAI/RAGAS items in Phases 1-3.
- Langfuse spans for one request are siblings, not a nested parent/child tree (see ADR 0008).
- Retrieval tuning (`RETRIEVAL_TOP_K`, RRF weighting) still has only the Phase 3 live-embedding
  validation (5 cases, one revealing a real miss) - Phase 6 scope, not yet done.
- Document ingestion parses Markdown/TXT with YAML frontmatter only; PDF and JSON (spec FR-01)
  remain deferred until real documents in those formats exist in the corpus.
- No conflicting-evidence detection yet - the superseded `CREDIT-001` v1.0 document is ingested
  and stored, but retrieval's eligibility filter excludes it rather than producing a
  `conflicting_evidence` response. The golden dataset's `conflicting_outdated_policy` category
  (10 cases) is deliberately designed to expose this gap.
- `forbidden_claim_absence`/`required_claim_coverage` use literal substring matching and cannot
  distinguish a claim from its negation - a known, accepted trade-off of lexical matching.
- The access-classification ceiling remains a single explicit retrieval-layer parameter, not
  wired to authenticated identity/roles - full RBAC is Phase 8.
- Phase 5's async evaluation has not been verified with real RAGAS credentials in the worker
  container - every score in the live smoke test is `skipped_no_credentials`, same open item as
  LangSmith/Langfuse above.
- Celery worker and Beat run as one combined local process, not independently scalable services -
  acceptable because this project never deploys Celery to a real server.
- No stress test of concurrent relay/worker processes racing on the same outbox row -
  `FOR UPDATE SKIP LOCKED` is the standard mechanism for this, but it wasn't specifically
  load-tested here.
- **The mock LLM/embedding providers have no real prompt-injection defense or unanswerable-
  question judgment** - `prompt_injection_security`/`unanswerable_question` abstention accuracy is
  ~0.0-0.1 under every mock-provider configuration tested in Phase 6, including the unmodified
  baseline. Live-LLM verification of these two categories specifically is the most consequential
  open item carried out of this phase - see `evidence/phase-6-experiments-smoke-test.md` §6.
- Required Experiments 2 (chunking strategy) and 4 (prompt variation) were not run - no
  configurable knob exists for either yet (chunking strategy was already a documented Phase 2
  deferral; prompt versioning has never existed). Retrofitting either just to produce a checkbox
  experiment was judged out of scope for this phase.
- Required Experiment 5 (model comparison) ran the plumbing only - mock providers ignore the
  configured model name, so it cannot show a real model-quality difference without live
  credentials.
- Regression gate thresholds (`app/evaluation/regression/thresholds.py`) are "starting targets"
  (spec FR-10) calibrated against this project's own mock-provider baseline, not against any real
  production traffic, which doesn't exist here.
- **The frontend's actual browser rendering has never been checked** - no browser-automation or
  screenshot tool was available in this environment. Everything data-layer-related was verified
  against the live backend (see Phase 7 Summary above), but whether the React app renders without
  a console error, and what it actually looks like, is unverified. The dev server was left
  running at `http://localhost:5173` specifically so this can be checked by a human.
- Dataset Management (frontend) is read-only - no add/version of golden-dataset cases through the
  dashboard yet, since the dataset is deliberately file-based.
- Human Review (frontend) only logs who reviewed a request and when - no correctness-grading or
  correction workflow.

## Next Step

Phase 8 (Security and Reliability) is scoped in `IMPLEMENTATION_PLAN.md` but not started. Also
open: a human visually confirming the Phase 7 dashboard actually renders correctly in a browser
(the dev server is running at `http://localhost:5173`); whether to supply
LangSmith/Langfuse/worker-container RAGAS credentials for a live observability/evaluation smoke
test - this would also be the way to find out whether Phase 6's mock-provider abstention finding
is specific to the mock path or a deeper issue.

# Project Status

**Last updated:** 2026-12-09
**Current phase:** Phase 1 — Baseline RAG Application — **implemented; one item (live OpenAI smoke test) pending credentials**

## Phase Progress

| Phase | Status |
|---|---|
| 0 — Planning and Architecture | Done |
| 1 — Baseline RAG Application | Implemented — mocked path fully verified; live OpenAI path not yet smoke-tested (no API key available) |
| 2 — Persistent RAG and Document Management | Not started |
| 3 — Evaluation Framework | Not started |
| 4 — Observability | Not started |
| 5 — Asynchronous Evaluation | Not started |
| 6 — Experimentation and Regression | Not started |
| 7 — Frontend Dashboard | Not started |
| 8 — Security and Reliability | Not started |
| 9 — Deployment and Portfolio Readiness | Not started |

## Definition of Done Checklist (spec §18)

- [x] 1. Application starts locally using documented commands. *(backend only; `uv run uvicorn app.main:app`)*
- [ ] 2. Docker Compose starts required infrastructure. *(Phase 2 — Postgres/Redis not yet introduced)*
- [~] 3. Synthetic policy documents can be ingested. *(loaded into memory at startup; full ingestion pipeline with DB persistence/dedup/versioning is Phase 2)*
- [~] 4. Users can ask questions and receive grounded answers with validated citations. *(verified with mock providers; live OpenAI path not yet smoke-tested)*
- [ ] 5. PostgreSQL persists request and evaluation data.
- [ ] 6. RAGAS evaluation can execute with valid provider credentials.
- [ ] 7. Deterministic evaluation works without external AI credentials. *(citation-grounding validation exists as a guardrail, not yet the full deterministic-metrics framework from FR-06)*
- [ ] 8. LangSmith integration implemented and tested.
- [ ] 9. Langfuse integration implemented and tested.
- [ ] 10. Asynchronous evaluation works.
- [ ] 11. Evaluation jobs support retry and idempotency.
- [ ] 12. Experiments can compare RAG configurations.
- [ ] 13. Regression checks can block degraded candidates.
- [ ] 14. Dashboard displays actual persisted results.
- [ ] 15. Security boundaries are enforced and tested. *(Phase 1 auth stub only — X-API-Key; full RBAC is Phase 8)*
- [~] 16. Automated tests pass. *(backend: 15/15 passing; frontend doesn't exist yet)*
- [ ] 17. CI/CD workflows are functional.
- [ ] 18. Documentation is complete.
- [~] 19. Execution evidence is reproducible. *(one mocked smoke test recorded; live evidence pending credentials)*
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

## Known Limitations (as of Phase 1)

- The live OpenAI code path (`app/providers/openai_provider.py`) has not been smoke-tested against
  the real API — no `OPENAI_API_KEY` was available in the environment that built this phase. The
  app defaults safely to mock providers in this case and logs a warning; it does not silently
  pretend to be live.
- Retrieval is in-memory only; nothing persists across a restart (Phase 2 introduces PostgreSQL +
  pgvector).
- No conflicting-evidence detection yet — the superseded `CREDIT-001` v1.0 document is simply
  excluded from the Phase 1 index rather than being used to produce a `conflicting_evidence`
  response; that requires the metadata-aware filtering built in Phase 2/3.
- Dependency versions in ADR 0003 are current as of Dec 2026 research; will be re-verified again
  when Phase 3/4 add RAGAS/LangSmith/Langfuse to the dependency set.

## Next Step

Phase 2 (Persistent RAG and Document Management) is scoped in `IMPLEMENTATION_PLAN.md` but not
started. Awaiting direction on whether to proceed, and whether to run a live OpenAI smoke test
first (requires the user to supply an `OPENAI_API_KEY`).

# Changelog

All notable changes to this project are recorded here, newest first.

## [Unreleased]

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

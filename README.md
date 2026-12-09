# Enterprise RAG Evaluation & Observability Platform

**Status: Phase 1 (Baseline RAG Application) implemented.** In-memory retrieval + grounded
generation with validated citations work end-to-end, backed by a 17-document synthetic
underwriting corpus, behind either deterministic mock providers (default, no credentials) or
live OpenAI providers. Persistence, evaluation, observability, async workers, and the dashboard
are not yet built - see `PROJECT_STATUS.md` and `IMPLEMENTATION_PLAN.md`.

## Purpose

Most RAG applications retrieve documents and generate answers. Enterprises need more: proof that the right documents were retrieved, that the answer is grounded in evidence, that hallucinations and omissions are caught, that a prompt/model/retrieval change doesn't silently regress quality, and that cost and latency are visible per request.

This project builds an **evaluation and observability platform for RAG systems** — not just another chatbot — and uses it to evaluate itself against a synthetic automotive-lending underwriting knowledge base.

## Business Use Case

A fictional underwriting Q&A assistant answers questions about credit eligibility, income/employment verification, dealer eligibility, loan stipulations, LTV/DTI requirements, lending-partner guidelines, manual-review requirements, and policy exceptions — using only synthetic documents (`data/policies/`). The assistant provides policy information only; it never makes or implies a final lending decision.

## Architecture

See `docs/architecture/system-context.md` for the full diagram and the online/offline execution-path split. Summary:

```mermaid
flowchart LR
    UI[React Dashboard] --> API[FastAPI]
    API --> RAG[RAG Pipeline: retrieval + generation]
    RAG --> DB[(PostgreSQL + pgvector)]
    API --> OUTBOX[Evaluation Outbox] --> QUEUE[Redis/Celery] --> WORKER[Evaluation Worker]
    WORKER --> RAGAS[RAGAS] & DET[Deterministic Metrics]
    API --> OBS[Observability Abstraction] --> LS[LangSmith] & LF[Langfuse]
```

## Technology Stack

Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.x, Alembic, PostgreSQL + pgvector, Redis + Celery, OpenAI API (swappable provider), RAGAS, LangSmith, Langfuse, React + TypeScript + Vite, Docker Compose, GitHub Actions. Full rationale in `docs/adr/`.

## Repository Layout

```text
backend/        FastAPI app, RAG pipeline, evaluation framework, workers (Phase 1+)
frontend/       React dashboard (Phase 7+)
data/           Synthetic policy documents and golden evaluation dataset (Phase 1-3)
scripts/        Operational CLI scripts (Phase 2+)
infrastructure/ Optional Terraform/AWS deployment (Phase 9, optional)
docs/           Architecture, ADRs, learning guides, interview prep, security, deployment
reports/        Regenerable evaluation/experiment output
evidence/       Curated, sanitized, reproducible proof of actual runs
```

Each top-level folder has its own `README.md` mapping subfolders to the phase that fills them in.

## Local Setup

```bash
cd backend
uv sync
uv run uvicorn app.main:app --reload --port 8000
```

Runs with zero external credentials (deterministic mock providers) by default. See
`backend/README.md` for the full quickstart, test commands, and how to switch to live OpenAI
providers. Persistent storage, Docker Compose, and the frontend are not yet implemented
(Phase 2+).

## Status / Roadmap

See `PROJECT_STATUS.md` for the current phase and Definition-of-Done checklist, and `IMPLEMENTATION_PLAN.md` for the full phase-by-phase plan with acceptance criteria.

## Known Limitations

Phase 1 only: retrieval is in-memory (no persistence across restarts), there is no database, no
evaluation framework, no observability integration, and no frontend. The live-OpenAI code path
has not yet been smoke-tested against a real API key (requires credentials not available in the
development environment that built this phase) - see `PROJECT_STATUS.md` for what is and isn't
verified. All forthcoming phases are tracked honestly there rather than claimed ahead of being true.

## License

MIT — see `LICENSE`.

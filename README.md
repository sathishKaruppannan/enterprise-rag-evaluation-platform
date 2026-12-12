# Enterprise RAG Evaluation & Observability Platform

**Status: Phase 7 (Frontend Dashboard) implemented.** Grounded generation with validated
citations runs over a 17-document synthetic underwriting corpus, against either real
PostgreSQL + pgvector hybrid retrieval or the Phase 1 in-memory baseline, behind either
deterministic mock providers (default, no credentials) or live OpenAI providers. A 100-case golden
evaluation dataset is scored by a full deterministic-metrics suite and by RAGAS (both live-verified
with a real OpenAI key on a small sample). Every `/rag/ask` call persists a `rag_requests` row,
exports a trace to a pluggable observability provider (`noop` by default; LangSmith/Langfuse
implemented and unit-tested, not yet verified against either platform's real API), and writes a
transactional outbox event in the same commit - a Celery worker/beat process relays and scores it
asynchronously, idempotently and with crash recovery at both the relay and task level. Named
experiments (a config override run against the golden dataset) can be compared through a
three-rule regression gate - absolute floors, relative regression vs. baseline, and per-category
high-risk floors that block a release even if its overall average improves - live-verified against
the full 100-case dataset, including a real caught regression and a genuine, reported finding that
the mock LLM provider has no real prompt-injection defense. A React + TypeScript dashboard now
covers all of the above (Overview, RAG Playground, Evaluation Results, Experiment Comparison,
Trace Explorer, Dataset Management, Human Review) reading live from this API - see
`frontend/README.md` and `docs/adr/0011-frontend-stack-and-verification-limits.md` for what was
and wasn't possible to verify about it in this environment (no browser-automation tool was
available to this agent).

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
frontend/       React dashboard (Phase 7)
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
docker compose up -d --build
docker compose exec api alembic upgrade head
curl -X POST http://localhost:8000/api/v1/documents -H "X-API-Key: dev-local-key"
curl -X POST http://localhost:8000/api/v1/rag/ask -H "Content-Type: application/json" \
  -H "X-API-Key: dev-local-key" -d '{"question": "Can an inactive dealer submit a loan application?"}'
```

Then open the dashboard at `http://localhost:5173`. Runs with zero external credentials
(deterministic mock providers) by default - PostgreSQL/Redis are the only required
infrastructure, all via Docker Compose. See `backend/README.md` for the backend-only quickstart
(no Docker, point at your own Postgres), test commands, and how to switch to live OpenAI
providers; see `frontend/README.md` for running the dashboard standalone against a backend
running elsewhere.

## Status / Roadmap

See `PROJECT_STATUS.md` for the current phase and Definition-of-Done checklist, and `IMPLEMENTATION_PLAN.md` for the full phase-by-phase plan with acceptance criteria.

## Known Limitations

**The frontend was built and verified only as far as this environment allows - no
browser-automation or screenshot tool was available to the agent that built it.** Type-checking,
production build, lint, unit tests, a real CORS preflight, and the full golden-path *data* flow
(ask → citations → trigger eval → view results → create/run/compare experiments → regression
gate status) were all verified against the live backend. Actual browser rendering was not - see
`docs/adr/0011-frontend-stack-and-verification-limits.md` and
`evidence/phase-7-frontend-smoke-test.md` before trusting this beyond what was actually checked.
Dataset Management is read-only (no add/version yet); Human Review logs who reviewed something,
with no correctness-grading workflow yet.

Neither LangSmith nor Langfuse has been verified against a real account (adapters are implemented
and unit-tested, not live-verified); the async worker has the same gap for RAGAS (every score in
the live smoke tests is `skipped_no_credentials` - no key was passed into any container).
Document ingestion only parses Markdown/TXT with YAML frontmatter - PDF/JSON (spec FR-01) are
deferred until real documents in those formats exist. Deterministic claim-coverage metrics use
literal substring matching and can't distinguish a claim from its negation (see
`docs/learning/deterministic-metrics.md`). Celery worker and Beat run as one combined local
process, not independently scalable services - by design, since this project never deploys Celery
to a real server. **A real, live-verified finding from Phase 6: the mock LLM provider has no
genuine prompt-injection defense or unanswerable-question judgment** - every mock-provider
configuration tested, including the unmodified baseline, fails the regression gate's
high-risk-category floor on those two categories; live-LLM verification of this is the single
most consequential open item right now. Two of the eight spec §13 Required Experiments (chunking
strategy, prompt variation) weren't run - no configurable knob exists for either yet. See
`PROJECT_STATUS.md` for the full, continuously updated list of what is and isn't verified -
forthcoming phases are tracked there honestly rather than claimed ahead of being true.

## License

MIT — see `LICENSE`.

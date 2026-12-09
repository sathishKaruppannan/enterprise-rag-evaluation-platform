# ADR 0001: Modular Monolith Over Microservices

## Status
Accepted

## Context
The platform has several conceptually separable concerns: document ingestion, retrieval, generation, evaluation (sync-adjacent but actually async), experimentation, and observability. Microservices-per-concern would add network boundaries, service discovery, distributed transactions, and multiple deployable units — overhead that doesn't pay for itself at this project's scale, and that would dilute the portfolio signal (AI engineering depth vs. distributed-systems plumbing).

## Decision
Build a single FastAPI application (the "modular monolith") with strict module boundaries (`rag/`, `evaluation/`, `observability/`, `guardrails/`, `providers/`, `repositories/`) plus independently executable Celery workers for the asynchronous evaluation path. Modules communicate in-process through typed interfaces/protocols, not HTTP.

## Consequences
- Simpler local dev (one Docker Compose stack: API + Postgres + Redis + worker), one deployable backend image.
- Module boundaries are enforced by code review discipline and import rules, not network isolation — a cost we accept.
- If a module (e.g., evaluation) later needs independent scaling or a different language, its boundary is already drawn and extraction is a refactor, not a rewrite. No current trigger to do so.
- Celery workers are a separate *process*, not a separate *service boundary* — they import the same `app` package, so provider/config code is shared, not duplicated.

## Alternatives Considered
- **Microservices per concern**: rejected — unjustified operational overhead for a single-developer portfolio project at this scale.
- **Single process, no background workers (evaluate inline)**: rejected — violates the requirement that normal RAG responses must not wait on expensive LLM-judge evaluation (see ADR 0005).

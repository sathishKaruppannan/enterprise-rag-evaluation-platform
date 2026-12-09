# ADR 0004: Observability Abstraction Over LangSmith and Langfuse

## Status
Accepted

## Context
LangSmith and Langfuse have substantially overlapping capabilities (tracing, token/cost tracking, evaluation feedback, dataset/experiment support), but neither is required to run the application, and the spec requires the app to work without either configured. Coupling application code directly to either SDK would make the generation/retrieval/evaluation code paths hard to test and would force a choice the project shouldn't need to make permanently.

## Decision
Define a common `ObservabilityProvider` protocol in `app/observability/base.py` (start span, end span, record generation/tokens/cost, attach evaluation score, flush). Implement:
- `noop.py` — local/no-op provider (default; writes structured logs only), so the app runs with zero external observability credentials.
- `langsmith.py` — adapter over the LangSmith SDK's current tracing/dataset/experiment APIs.
- `langfuse.py` — adapter over the Langfuse v5 client API (see ADR 0003 on the v2→v5 API change).

A configuration flag selects one provider, or a "dual" composite provider that fans the same calls out to both for side-by-side comparison. The RAG pipeline and evaluation worker depend only on the protocol, injected via the provider abstraction in `app/providers/`.

## Consequences
- The app runs fully locally with the no-op provider — no LangSmith/Langfuse account required for the Definition of Done items that don't explicitly require live verification.
- Each adapter can be unit-tested against a fake/mock client; dual-provider mode is just composition, not new application logic.
- A correlation ID generated at request entry is threaded through FastAPI → Celery → PostgreSQL → whichever provider(s) are active, so a request can be traced across process boundaries regardless of which provider is enabled.
- Telemetry export failures (network errors, auth failures) must not fail the underlying business request — the adapters catch and log, never raise into the request path.
- Cost: slightly more indirection than calling either SDK directly, accepted because it is the only way to satisfy "either provider can be enabled independently" and "neither is required to run."

## Alternatives Considered
- **Pick one provider only**: rejected — the spec explicitly wants both demonstrated, and a shared abstraction is itself a demonstrable architectural pattern (vendor-neutral observability), valuable for the portfolio/interview angle.
- **Call both SDKs directly inline wherever tracing is needed**: rejected — duplicates call sites, makes no-op/local operation impossible without conditionals scattered through business logic.

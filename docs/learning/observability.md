# AI Observability: Traces, Correlation IDs, and Cost Tracking

## What we built (Phase 4)

A provider-agnostic observability layer (`app/observability/`) that can export every `/rag/ask` request as a trace to LangSmith, Langfuse, both at once, or nowhere (the default, `noop`) - plus a `rag_requests` database row per request with timing, token usage, and an estimated dollar cost, independent of whether any external provider is even configured.

## Why enterprises need this

A RAG system that "works" in a demo and a RAG system you can operate in production differ mainly in observability. Without it, you cannot answer: which request was slow and why (retrieval or generation)? How much is this feature costing per day? Did a prompt change regress latency or cost? Which specific request produced a bad answer, and what context did it actually see? Logs alone don't answer this at scale - you need structured traces with a stable correlation ID that ties one user-facing request to every internal step, every token, and every dollar it cost, queryable after the fact.

## How it works internally

1. `RagService.ask_with_telemetry()` times retrieval and generation separately and carries token usage (`GenerationUsage`, extended onto the `LLMProvider` protocol this phase) - this is pure business logic, with no knowledge of any observability vendor.
2. The API layer (`app/api/v1/rag.py`) is the only place that knows about both: it computes an estimated cost (`app/observability/pricing.py`, a hand-maintained, dated table - OpenAI never returns a dollar figure, only tokens), persists a `rag_requests` row, and calls whichever `ObservabilityProvider` is configured (`app/observability/noop.py` / `langsmith.py` / `langfuse.py` / `dual.py`) with a list of completed `SpanRecord`s.
3. The request's own `request_id` (already generated for the API response) is reused as the correlation ID threaded into the trace and the DB row - one identifier across the response, the database, and whichever external platform is enabled, so you can pivot between them without a separate mapping table.
4. Both export paths - persistence and trace export - are wrapped in `try`/`except` that catches everything, including failures from the exception-handling itself (a broken DB connection can fail to roll back, too). A user who already has their answer must never see a 500 because a telemetry platform had a bad minute.

## Key implementation files

- `app/observability/base.py` - the `ObservabilityProvider` protocol and `SpanRecord`.
- `app/observability/{noop,langsmith,langfuse,dual}.py` - the four implementations.
- `app/observability/pricing.py` - versioned, hand-maintained model pricing.
- `app/providers/base.py` - `GenerationUsage`, now part of the `LLMProvider` contract.
- `app/services/rag_service.py` - `RequestTelemetry`, `ask_with_telemetry`.
- `app/database/models.py` - `RagRequestORM`; `app/repositories/rag_request_repository.py`.
- `app/api/v1/rag.py` - where it all comes together, defensively.

## Design alternatives considered

- **Live instrumentation** (wrapping real retrieval/generation calls in provider context managers, threaded through `RagService`) was rejected in favor of **recording completed spans after the fact**: `RagService` already measures its own timings for its own telemetry regardless of any observability vendor, so re-using that data to build a historical trace keeps every vendor SDK entirely out of the business-logic layer - a vendor outage can only ever affect the recording step, never the actual RAG pipeline. The cost is losing true live span-nesting semantics for providers whose non-context-manager API doesn't confirm nested-child support (Langfuse here) - documented as a known simplification rather than guessed around.
- **Call the vendor SDK directly from `RagService`**: rejected outright - it would make `RagService` depend on LangSmith/Langfuse, defeating the entire point of ADR 0004's abstraction (either vendor must be swappable or absent with zero code changes elsewhere).

## Trade-offs

- Langfuse spans for one request currently appear as siblings, not a nested tree (see ADR 0008) - full fidelity requires confirming the context-manager nesting API against this project's synchronous, after-the-fact call shape, a follow-up, not done here.
- Cost is an estimate from a hand-maintained table, not the provider's billed amount - acceptable for an engineering signal, not a finance-grade number.
- `OBSERVABILITY_PROVIDER=langsmith`/`langfuse` with bad credentials fails *at startup*, not silently - a deliberate choice (fail fast on misconfiguration) distinct from the "never fail a request at runtime" guarantee for already-running traffic.

## How to run it

```bash
# Default - zero credentials needed:
OBSERVABILITY_PROVIDER=noop uv run uvicorn app.main:app

# With a real LangSmith project:
OBSERVABILITY_PROVIDER=langsmith LANGSMITH_API_KEY=... uv run uvicorn app.main:app

# With a real Langfuse project:
OBSERVABILITY_PROVIDER=langfuse LANGFUSE_PUBLIC_KEY=... LANGFUSE_SECRET_KEY=... uv run uvicorn app.main:app
```

Then `POST /api/v1/rag/ask` and check `select * from rag_requests order by created_at desc limit 1;` - every request produces a row, regardless of which (if any) external provider is active.

## How to test it

`tests/unit/test_observability_providers.py` monkeypatches the real `langsmith.run_trees.RunTree` / `langfuse.Langfuse` classes (imported lazily inside each adapter) to verify the exact call shapes without any network access. `tests/unit/test_rag_ask_resilience.py` proves the actual acceptance criterion: pointing the DB session factory at an unreachable port, and swapping in an observability provider that raises, and confirming `/rag/ask` still returns `200 OK` in both cases.

## How to explain it in a Senior AI Engineer interview

"We built a provider-agnostic observability abstraction so the RAG pipeline never depends on a specific vendor SDK - spans are recorded after the fact from timing the pipeline already measures for its own purposes, which keeps a telemetry outage from ever being able to break a user-facing request. We verified both vendors' current APIs not just from docs but by running mypy against their installed type stubs, which caught two parameter-shape mistakes before any test did. We also found and fixed a real test-isolation bug where a `.env`-file-sourced API key bypassed a naive `monkeypatch.delenv`, which was silently making paid API calls during what should have been free test runs - that's exactly the kind of blast-radius thinking that matters more in AI systems than traditional backend work, because a bug here costs real money, not just CPU time."

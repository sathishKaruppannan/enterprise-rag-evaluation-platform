# ADR 0008: Observability Implementation Notes (LangSmith/Langfuse APIs, Pricing, a Real Test-Isolation Bug)

## Status
Accepted

## Context
ADR 0004 decided on a shared observability abstraction over LangSmith/Langfuse without pinning implementation details. This records what Phase 4 actually verified while building `app/observability/`, including one safety-critical bug the verification process itself surfaced.

## Verified APIs (Dec 2026)

**LangSmith** (`app/observability/langsmith.py`): manual instrumentation (not the `@traceable` decorator - spans here are recorded after the fact, see `app/observability/base.py`) uses `RunTree` directly: construct with `name`/`run_type`/`inputs`, `.post()`, `.create_child(...)` for nested runs, `.end(outputs=...)` + `.patch()`, and `run.set(usage_metadata={...})` for token usage. Credentials pass via environment variables (`LANGSMITH_API_KEY`/`LANGSMITH_PROJECT`/`LANGSMITH_ENDPOINT`) rather than unconfirmed constructor kwargs.

**Langfuse** (`app/observability/langfuse.py`): `Langfuse(public_key=..., secret_key=..., base_url=...)` - **not** `host`; the SDK v5 environment variable is `LANGFUSE_BASE_URL`, and `LANGFUSE_HOST` (a v3-era name) is silently ignored, falling back to `https://cloud.langfuse.com`. Fixed in `.env.example` and `Settings`. Observations use the explicit `start_observation(name=..., as_type=..., input=..., output=..., usage_details=..., cost_details=..., model=...)` call, with `usage_details`/`cost_details` passed directly at creation for the `"generation"` overload, not via a later `.update()`.

**Verification method worth naming explicitly:** beyond docs and web research (which is all ADR 0003/0004 had), `mypy app` run against the *installed* `langsmith`/`langfuse` packages' own type stubs caught two real mistakes before any runtime test did - `RunTree.create_child`'s `run_type` is a closed `Literal`, not a plain `str`, and `Langfuse.start_observation`'s keyword arguments differ per `as_type` overload (mypy reported the full set of overload signatures directly, which is how the exact `usage_details`/`cost_details`-at-creation shape was confirmed, correcting the plan to call `.update()` afterward). Running the type checker against a live, installed SDK is a stronger verification step than reading documentation for a single call shape - prefer it when available.

**Known simplification:** Langfuse spans are recorded as siblings, not a nested parent/child tree, because nesting through the explicit (non-context-manager) API wasn't confirmed by research - only the context-manager variant (`start_as_current_observation`) had a documented nesting example. LangSmith's spans *are* properly nested (`create_child` was directly confirmed).

## Pricing

OpenAI's API returns token counts, never a dollar amount - `app/observability/pricing.py` is a hand-maintained, dated table (`gpt-4o-mini`: $0.15/1M input, $0.60/1M output tokens, verified against public pricing pages Dec 2026), returning `None` - never `0.0` - for an unpriced model or missing token counts. Spec's own words: "maintain versioned model pricing configuration where manual calculation is required." This needs re-checking whenever pricing changes; nothing in this project calls out to a live pricing API.

## A real test-isolation bug found during this phase

While testing RAGAS wiring (Phase 3's live smoke test), the user added a real `OPENAI_API_KEY` to `backend/.env` for a one-time manual test. Phase 4's new evaluation/observability tests then ran **slowly (76+ seconds) and failed an assertion that expected mocked behavior** - because `RagasEvaluator` in `app/main.py` is wired from `settings.openai_api_key` directly, and the existing test fixtures only did `monkeypatch.setenv("PROVIDER_MODE", "mock")` plus (ineffectively) `monkeypatch.delenv("OPENAI_API_KEY")`.

Root cause: `monkeypatch.delenv` operates on `os.environ`. `pydantic-settings` with `SettingsConfigDict(env_file=".env")` reads the `.env` **file** directly as a source independent of `os.environ`; a real environment variable overrides a `.env` file value, but an *absent* environment variable does not - so deleting a non-existent `os.environ` entry did nothing to stop the key from being read out of the file. Tests were, for a period during this phase, silently making real paid OpenAI/RAGAS API calls.

**Fix:** `tests/conftest.py`'s `_force_no_credentials` now does `monkeypatch.setenv("OPENAI_API_KEY", "")` - setting a real (empty) environment variable, which *does* take precedence over the file, and which every `if settings.openai_api_key:` check in the codebase already treats identically to `None` (both are falsy). Verified directly (`get_settings().openai_api_key` is `""`, falsy) before trusting it, not just assumed. Full test suite dropped from 76s back to ~3s once fixed, confirming the live-call hypothesis.

**Why this belongs in an ADR, not just a commit message:** it's a general trap for any pydantic-settings-based project that both (a) supports a `.env` file for local dev convenience and (b) needs tests to guarantee zero ambient credential leakage - `delenv` alone is insufficient whenever a `.env` file is in play, and this is easy to miss because `delenv` reads as "the right thing to do."

## RagRequest Persistence

One row per `/rag/ask` call (`RagRequestORM`, migration `0003`), folding the ER diagram's `RetrievedChunks`/`GeneratedResponses`/`RequestTraces` into a single row - same simplification pattern as `EvaluationRun` (ADR-equivalent note in `app/database/models.py`). Both persistence (this table) and trace export (LangSmith/Langfuse) are wrapped in defensive `try`/`except` in `app/api/v1/rag.py`, including around `session.rollback()` itself (a broken connection can fail to roll back too) - a telemetry or persistence failure must never be the reason a successful `/rag/ask` request fails. Verified with dedicated tests (`tests/unit/test_rag_ask_resilience.py`) that point the session factory at an unreachable port and swap in an observability provider that raises, confirming `200 OK` in both cases - not just asserted in a docstring.

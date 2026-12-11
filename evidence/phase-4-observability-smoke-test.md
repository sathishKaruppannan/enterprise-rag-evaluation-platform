# Phase 4 Smoke Test — Observability (noop live-verified; LangSmith/Langfuse unit-verified only)

**Date:** 2026-12-11T17:25:01Z
**Built on commit (parent):** `f929b041702eb051fd28289cb68439ef34bca4c9` (committed together with the Phase 4 commit that follows it)
**Mode:** `PROVIDER_MODE=auto` with no `OPENAI_API_KEY` passed into the container (mock providers); `OBSERVABILITY_PROVIDER=noop` (default). **No external paid API calls were made in this smoke test.**
**Infra:** real `docker compose` stack, rebuilt with Phase 4 code, same ingested corpus as Phase 2/3.

## 1. A real, safety-critical test-isolation bug found and fixed during this phase

Before any of the testing below, the full test suite was running in **76+ seconds and failing an assertion** that expected mocked RAGAS behavior. Root cause: `RagasEvaluator` (wired in `app/main.py` from `settings.openai_api_key` directly) was picking up a real key left in `backend/.env` from Phase 3's live smoke test. The existing test fixture's `monkeypatch.delenv("OPENAI_API_KEY")` had no effect, because `pydantic-settings` reads `backend/.env` as a file-based source independent of `os.environ` - deleting a non-existent environment variable doesn't block a `.env` file value. **Tests were silently making real paid OpenAI/RAGAS API calls.**

Fixed by setting `OPENAI_API_KEY=""` (an explicit, real, empty environment variable - confirmed by testing that `get_settings().openai_api_key` becomes `""`, which every `if settings.openai_api_key:` check in the codebase already treats as falsy, same as `None`) rather than deleting it. After the fix: **full suite back to ~3 seconds.** Full writeup in ADR 0008 - this is the single most important finding of this phase, more consequential than any feature built.

```
# Before fix:
1 failed, 61 passed, 1 warning in 76.82s

# After fix:
62 passed, 1 warning in 2.88s   (then 73 passed, 1 warning in 2.91s once Phase 4's own tests were added)
```

## 2. Dependency verification

`langsmith` and `langfuse` import cleanly with the pins added this phase:
```
$ uv run python -c "from langsmith.run_trees import RunTree; from langsmith import Client; from langfuse import Langfuse"
langsmith imports OK
langfuse imports OK
```

`mypy app` (not just docs/web research) caught two real parameter-shape mistakes against the *installed* SDKs' own type stubs before any test did:
- `RunTree.create_child`'s `run_type` is a closed `Literal`, not a plain `str`.
- `Langfuse.start_observation`'s `usage_details`/`cost_details` belong at call time for the `"generation"` overload, not via a later `.update()` - mypy printed the full overload signatures, which is how this was confirmed. Both fixed; `mypy app` now reports `Success: no issues found in 63 source files`.

## 3. Real end-to-end request through the containerized stack

```
$ docker compose up -d --build api
$ docker compose exec api alembic upgrade head   # already at head (0003)
$ curl -X POST http://localhost:8000/api/v1/rag/ask -H "X-API-Key: dev-local-key" \
    -H "Content-Type: application/json" \
    -d '{"question":"Can an inactive dealer submit a loan application?"}'
```
Response included new fields `"prompt_tokens": null, "completion_tokens": null` (correctly null - mock provider reports no usage, never a fabricated `0`).

Verified the `rag_requests` row was actually written, not just assumed from the API response:
```sql
select id, question, status, llm_model, embedding_model, prompt_tokens, completion_tokens,
       estimated_cost_usd, retrieval_duration_ms, generation_duration_ms, total_duration_ms,
       observability_provider, external_trace_id
from rag_requests order by created_at desc limit 1;
```
```
id: d6169da5-5f94-4a26-a50f-de5ada806ae9   (exactly matches the API response's request_id)
question: Can an inactive dealer submit a loan application?
status: answered
llm_model: gpt-4o-mini | embedding_model: text-embedding-3-small
prompt_tokens: (null) | completion_tokens: (null) | estimated_cost_usd: (null)
retrieval_duration_ms: 49.12 | generation_duration_ms: 0.035 | total_duration_ms: 49.16
observability_provider: noop | external_trace_id: (null)
```

## 4. Resilience - the actual acceptance criterion, not just a docstring claim

"A simulated telemetry-export failure (e.g. wrong endpoint) does not fail the underlying /rag/ask request" - verified with dedicated tests, not asserted:
- `test_ask_succeeds_when_db_is_unreachable`: points `app.state.db_session_factory` at `postgresql+psycopg://user:pass@localhost:1/nonexistent` (a port nothing listens on) and confirms `POST /rag/ask` still returns `200` with `status: "answered"`.
- `test_ask_succeeds_when_observability_export_fails`: swaps in an observability provider whose `record_request_trace` raises `RuntimeError`, confirms the same `200`/`"answered"` outcome.

Both pass with Postgres running *and* with it stopped (`docker compose stop postgres`): `57 passed, 16 skipped` - the resilience tests themselves never depend on the real container, by design (they point at their own broken/fake targets).

## 5. Full automated test suite

```
$ uv run pytest -v                                      # Postgres running
73 passed in 2.91s

$ docker compose stop postgres && uv run pytest -q      # Postgres stopped
57 passed, 16 skipped

$ uv run ruff check . && uv run ruff format --check . && uv run mypy app
All checks passed / 80 files already formatted / Success: no issues found in 63 source files
```

11 new tests this phase: `test_observability_providers.py` (8 - LangSmith/Langfuse/dual wiring and failure paths via monkeypatched SDK classes, plus pricing), `test_rag_ask_resilience.py` (3 - the two resilience tests above plus a noop-provider sanity check).

## What this does and does not prove

- Proves: the `noop` provider (the default, zero-credential path) works end-to-end through the real containerized stack with real persistence; `/rag/ask` genuinely survives both a DB outage and an observability-export failure, verified against real broken targets, not mocked-away; the LangSmith/Langfuse adapters call exactly the methods/parameters the installed SDKs' own type stubs confirm exist, with the correct shapes.
- Does **not** prove: that a real LangSmith or Langfuse trace actually appears in either platform's UI - no credentials for either were available in this environment. That remains an open item, same pattern as the live OpenAI/RAGAS items in Phases 1-3 - pending the user supplying credentials for a manual smoke test, exactly as was done for RAGAS.

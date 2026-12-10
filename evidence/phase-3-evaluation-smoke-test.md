# Phase 3 Evaluation Smoke Test — MOCKED (deterministic metrics only; RAGAS not live)

**Date:** 2026-12-10T08:13:56Z
**Built on commit (parent):** `ab20dd3e30426978e7eed8eeda7b0c7dee6eb2bd` (Phase 2, committed together with the Phase 3 commit that follows it)
**Mode:** `PROVIDER_MODE=auto`, no `OPENAI_API_KEY` set → mock embeddings/LLM (dim=1536) and `RagasEvaluator.is_available = False`. **No external paid API calls were made.**
**Infra:** real `docker compose` Postgres/pgvector container, real `alembic upgrade head` to revision `0002`, real ingested corpus (16 documents, 85 chunks) from Phase 2.
**Dataset:** `data/datasets/golden_v1.0.json`, all 100 cases, via `uv run python ../scripts/run_evaluation.py`.

## 1. Dependency verification (ADR 0003 Phase 3 addendum)

`ragas==0.4.4` + `langchain-community>=0.3.31,<0.4` actually locked and installed, then verified:
```
$ uv run python -c "import ragas; from ragas.metrics.collections import Faithfulness, ContextPrecision, ContextRecall, AnswerRelevancy, FactualCorrectness; from ragas.llms import llm_factory; from ragas.embeddings.base import embedding_factory"
ragas version: 0.4.4
collections metrics import OK
llm_factory / embedding_factory import OK
```
The broken-import issue found during Phase 0 research (ragas importing a VertexAI module `langchain-community` removed) does **not** manifest with this exact pin combination.

## 2. Full 100-case run against the real database

```
OPENAI_API_KEY not set - using mock providers (not live LLM output).
RAGAS metrics will be recorded as skipped_no_credentials (no OPENAI_API_KEY).

Batch 3c83d9cb-799f-4942-9978-428b490dfade: 100 cases run.

Abstention/status accuracy: 76/100

Average computed score by metric (excludes not_applicable/skipped):
  abstention_accuracy: 0.760 (n=100)
  citation_validity: 1.000 (n=100)
  forbidden_claim_absence: 0.810 (n=21)
  mrr: 0.822 (n=77)
  ndcg_at_k: 0.799 (n=77)
  precision_at_k: 0.353 (n=77)
  recall_at_k: 0.840 (n=77)
  required_claim_coverage: 0.522 (n=78)
  unauthorized_retrieval_rate: 0.000 (n=100)
```

All 500 RAGAS scores (5 metrics × 100 cases) are `status: "skipped_no_credentials"`, `value: null` - verified via SQL:
```sql
select metric_family, status, count(*) from evaluation_scores
where evaluation_run_id in (select id from evaluation_runs where batch_id = '3c83d9cb-799f-4942-9978-428b490dfade')
group by metric_family, status;
-- deterministic | computed               | 707
-- deterministic | not_applicable         | 193
-- ragas         | skipped_no_credentials | 500
```

## 3. A real bug found and fixed by running this, not by unit testing alone

The first run reported **`ndcg_at_k: 1.355`** - mathematically impossible, since nDCG is bounded at 1.0. Root cause: retrieval returns one entry per *chunk*, so the same `document_id` commonly appears more than once in the retrieved list (e.g. two chunks of `DEALER-001` both in the top 5). `precision_at_k`/`recall_at_k`/`mean_reciprocal_rank`/`ndcg_at_k` scored at the document level without deduplicating, so DCG counted a repeated relevant document multiple times while IDCG was computed from the *unique* expected-document count. Fixed with `_dedupe_preserve_order` in `app/evaluation/deterministic/metrics.py`, applied before scoring in all four functions. Re-running after the fix: **`ndcg_at_k: 0.799`** - back within bounds. A regression test (`test_ndcg_at_k_never_exceeds_one_with_duplicate_retrieved_documents`) now guards this specific scenario, since it wasn't caught by earlier unit tests that only used distinct document IDs.

## 4. Two genuine limitations found by inspecting flagged cases, not assumed away

`forbidden_claim_absence` flagged 4 of 100 cases. Inspecting their actual generated answers (`select case_id, generated_answer from evaluation_runs where case_id in (...)`) found two distinct, legitimate causes:

- **Negation blindness** (`UW-015`, `UW-025`, `UW-049`): the generated text *correctly negates* the forbidden claim - e.g. "...it is **not** added on top of them" for a case forbidding the substring `"added on top"`. Literal substring matching has no concept of negation. Documented as a known limitation of lexical claim matching in `docs/learning/deterministic-metrics.md`, not patched around - an NLI/LLM-judge check (RAGAS's Factual Correctness) is the correct tool for this, which is itself evidence for ADR 0006's decision to keep both metric families.
- **Mock-provider imprecision** (`UW-066`): the deterministic `MockLLMProvider` echoes the first retrieved chunk's text verbatim rather than reasoning about a boundary-specific question, and the echoed general-policy text happened to contain a phrase that looked like the wrong answer out of context. This is a known trade-off of the zero-cost mock provider, not a metric defect - documented, not hidden.

## 5. Automated test suite

```
$ uv run pytest -v        # with docker compose postgres running
62 passed in 2.87s

$ docker compose stop postgres && uv run pytest -q
44 passed, 16 skipped    # Phase 1/2 tests unaffected; Phase 3 DB tests skip, not fail

$ uv run ruff check . && uv run ruff format --check . && uv run mypy app
All checks passed / 72 files already formatted / Success: no issues found in 56 source files
```

New in Phase 3: `tests/unit/test_deterministic_metrics.py` (18 tests, including the explicit "wrong numeric answer caught" acceptance-criterion test and the nDCG dedup regression test), `tests/unit/test_ragas_adapter.py` (3 tests covering the no-credentials, computed, and error paths via monkeypatched `ragas.metrics.collections` classes - no real network call), `tests/unit/test_golden_dataset.py` (6 structural-integrity tests on the dataset file), `tests/integration/test_evaluation_endpoint.py` (4 tests against the real API + database).

## What this does and does not prove

- Proves: deterministic metrics compute correctly with zero external API calls, against the real 100-case dataset and the real persistent retrieval pipeline from Phase 2; the numeric-wrong-answer acceptance criterion is satisfied; a real scoring bug was caught and fixed by actually running the full dataset rather than assuming unit tests with toy inputs were sufficient; evaluation persistence (`EvaluationRun`/`EvaluationScore`) round-trips correctly through the API.
- Does **not** prove: anything about RAGAS's actual LLM-judge behavior, or the quality of live OpenAI-backed generation/embeddings in the evaluation path - every RAGAS score here is `skipped_no_credentials` by design, not a live result. This remains the same open item as Phases 1 and 2.

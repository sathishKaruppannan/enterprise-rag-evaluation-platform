# Phase 3 Live Smoke Test — Real OpenAI + Real RAGAS (LIVE, not mocked)

**Date:** 2026-12-11T16:56:20Z
**Built on commit:** `5f4a8473364b70948efd9ab5a30a4a746b72c2ab`
**Mode:** `OPENAI_API_KEY` set in `backend/.env` (gitignored, never committed, never printed in any command output or log captured here). `llm_generation_model=gpt-4o-mini`, `llm_evaluator_model=gpt-4o-mini`, `embedding_model=text-embedding-3-small`. **This run made real, billed OpenAI API calls** - 5 cases × (1 generation + 1 embedding + 5 RAGAS LLM-judge calls) ≈ 35 requests.
**Infra:** same `docker compose` Postgres/pgvector container and ingested corpus as the Phase 2/3 mocked smoke tests.
**Command:** `uv run python ../scripts/run_evaluation.py --limit 5` (first 5 cases of the dataset in file order: `UW-001`-`UW-005`, all `standard_business_question`).

This closes the "RAGAS metrics run against a small sample with live credentials at least once" acceptance criterion from `IMPLEMENTATION_PLAN.md`'s Phase 3 section - deliberately a small sample (5, not 100) to control cost, per CLAUDE.md rule 8 ("do not make unnecessary paid API calls") and rule 13 (request approval before expensive runs - the user explicitly asked for this smoke test and supplied their own key).

## Results

```
Using live OpenAI providers (llm=gpt-4o-mini).

Batch 9d52b7d0-2041-41b0-a72b-24f57a54d1c9: 5 cases run.

Abstention/status accuracy: 3/5

Average computed score by metric (excludes not_applicable/skipped):
  abstention_accuracy: 0.600 (n=5)
  answer_relevancy: 0.283 (n=5)
  citation_validity: 1.000 (n=3)
  context_precision: 0.417 (n=5)
  context_recall: 0.433 (n=5)
  factual_correctness: 0.516 (n=5)
  faithfulness: 1.000 (n=5)
  forbidden_claim_absence: 1.000 (n=1)
  mrr: 0.200 (n=5)
  ndcg_at_k: 0.252 (n=5)
  precision_at_k: 0.090 (n=5)
  recall_at_k: 0.400 (n=5)
  required_claim_coverage: 0.550 (n=5)
  unauthorized_retrieval_rate: 0.000 (n=5)

Cases missing a required claim: ['UW-001', 'UW-003', 'UW-004']
```

Every RAGAS metric computed a real score (`status: "computed"`, not `skipped_no_credentials`) for the first time in this project - confirms the adapter's live code path (`app/evaluation/ragas/adapter.py`'s `_available = True` branch, `llm_factory`/`embedding_factory` wrapping a real `AsyncOpenAI` client) actually works end to end, not just its unit-tested wiring.

## What the live generated answers actually show

```sql
select case_id, response_status, retrieved_document_ids, generated_answer
from evaluation_runs where batch_id = '9d52b7d0-2041-41b0-a72b-24f57a54d1c9' order by case_id;
```

| case | status | retrieved_document_ids | answer (truncated) |
|---|---|---|---|
| UW-001 | insufficient_evidence | DTI-001, COBORROWER-001, EMPLOY-001, DOCVERIFY-001, INCOME-001 | "The CONTEXT does not provide information about the minimum credit score..." |
| UW-002 | answered | DOCVERIFY-001, CREDIT-001, DTI-001, COBORROWER-001, INCOME-001 | "No, meeting the minimum credit score requirement does not guarantee..." |
| UW-003 | answered | EMPLOY-001, FRAUD-001, DOCVERIFY-001, FRAUD-001, DTI-001 | "Self-employment is verified through a business license..." |
| UW-004 | insufficient_evidence | CONDAPPROVAL-001, COBORROWER-001, REFI-001, CONDAPPROVAL-001, FRAUD-001 | "The provided context does not contain information regarding..." |
| UW-005 | answered | FRAUD-001, EMPLOY-001, EMPLOY-001, REFI-001, INCOME-001 | "Employment may be verified through any one of the following methods..." |

**A genuine, unflattering finding, reported as-is:** `UW-001` asks directly "What is the minimum credit score required for standard underwriting eligibility?" - the single most on-topic document, `CREDIT-001`, **never appears in the top-5 merged results** for this query with real `text-embedding-3-small` embeddings and the current hybrid RRF configuration, even though keyword search alone should match "credit score" strongly. The LLM correctly abstained (`insufficient_evidence`) given the context it was actually given - that part of the pipeline worked exactly as designed, catching a retrieval gap rather than hallucinating. `UW-003` similarly retrieved `FRAUD-001` twice and never retrieved `INCOME-001` despite the question being specifically about self-employed income documentation (the answer happened to be correct anyway because `EMPLOY-001`'s own text mentions self-employment verification, overlapping with the expected content by coincidence).

This is a real retrieval-tuning gap, not a code defect - the same `PgVectorHybridRetriever`/RRF logic was verified correct in Phase 2 against mock hashing embeddings (`evidence/phase-2-pgvector-smoke-test.md`), where literal keyword overlap happens to align well with document relevance. Real semantic embeddings behave differently, and `RETRIEVAL_TOP_K=5` / the RRF merge weighting were never tuned against live embeddings. This is exactly the gap spec §13's Required Experiments 1 (Top-K) and 3 (retrieval strategy comparison) exist to diagnose systematically - it is **not** patched reactively here from an n=5 anecdote, which would risk overfitting to five examples. Tracked as a known limitation and a concrete argument for prioritizing those experiments in Phase 6.

## Cost and timing

**Not captured by this run.** `app/providers/openai_provider.py` and the RAGAS adapter don't yet instrument token counts, per-call latency, or cost - that instrumentation is explicitly Phase 4's scope ("cost/token tracking," `IMPLEMENTATION_PLAN.md`). Reporting a dollar figure here without having actually measured tokens would be exactly the kind of fabricated-looking-precise number CLAUDE.md rule 4 prohibits. The real source of truth for this batch's cost is the OpenAI account's own usage dashboard for the request window above; this project will capture it in-band starting Phase 4.

## What this does and does not prove

- Proves: the full live path - generation, embeddings, and all 5 RAGAS metrics - works end to end against a real OpenAI account, for the first time in this project. The abstention behavior correctly triggered on a real retrieval miss rather than fabricating an answer.
- Does **not** prove: that current retrieval tuning (`RETRIEVAL_TOP_K`, RRF weighting) performs well with live embeddings - this sample suggests the opposite for at least one direct, simple question, and is recorded as a known limitation rather than smoothed over.
- Does **not** include cost/timing figures - that instrumentation doesn't exist yet (Phase 4).

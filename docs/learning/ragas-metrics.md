# RAGAS Metrics

Reference for the five RAGAS v0.4 metrics wired in `app/evaluation/ragas/adapter.py`. Verified against current docs (Dec 2026) - see ADR 0003's Phase 3 addendum for the exact API shape and the import-compatibility finding.

Each metric below follows spec FR-05's required fields: definition, mathematical intuition, required inputs, algorithm, whether it needs an LLM/embeddings/reference, known limitations, and an example underwriting failure it would catch.

## Faithfulness

**Definition:** How factually consistent the generated `response` is with the `retrieved_contexts` - not whether it's *correct*, only whether it's *supported by what was retrieved*.

**Math intuition:** The judge LLM decomposes the response into individual factual claims, then checks each claim against the retrieved contexts. Score = (claims supported by context) / (total claims).

**Required inputs:** `user_input`, `response`, `retrieved_contexts`. **Does not** need a reference answer or embeddings.

**Needs:** LLM only.

**Limitations:** Faithfulness to *retrieved* context says nothing about whether that context itself is correct or current - a faithful answer built on a superseded policy document is still unfaithful to reality, just not to what it was shown (see ADR 0006's rationale for pairing this with deterministic checks).

**Example underwriting failure it catches:** The retrieved context states the minimum credit score is 620, but the generated answer says 650 anyway (the model ignored its own context) - faithfulness would score this low even though the number happens to match a real (superseded) policy value.

## Context Precision

**Definition:** Whether the retriever ranks relevant chunks higher than irrelevant ones.

**Math intuition:** Mean precision@k across retrieved chunks - rewards relevant chunks appearing early, penalizes irrelevant chunks placed first even if relevant ones appear later.

**Required inputs:** `user_input`, `retrieved_contexts`, and either a `reference` answer (LLM-based scoring) or `reference_context_ids` (non-LLM variant).

**Needs:** LLM (for the reference-based variant used here) and a reference answer. No embeddings.

**Limitations:** Heavily position-dependent - one irrelevant chunk at rank 1 can tank the score even if every other chunk is perfectly relevant.

**Example underwriting failure it catches:** A query about dealer eligibility returns an irrelevant co-signer policy chunk ranked above the actually-relevant dealer eligibility chunk - low context precision flags the ranking problem even if the final answer happens to be correct.

## Context Recall

**Definition:** How much of the reference answer's content can be traced back to the retrieved context - did retrieval bring back everything needed, not just something relevant.

**Math intuition:** `(claims in reference supported by retrieved context) / (total claims in reference)`. The reference answer is decomposed into claims, each checked for traceability to the retrieved chunks.

**Required inputs:** `user_input`, `retrieved_contexts`, `reference`.

**Needs:** LLM and a reference answer. No embeddings.

**Limitations:** Uses the reference answer as a stand-in for "what should have been retrieved" - if the reference answer omits a nuance the real policy documents contain, recall can't detect that gap.

**Example underwriting failure it catches:** The reference answer for a multi-document question combines facts from `DTI-001` and `MANUAL-REVIEW-001`, but retrieval only returns the `DTI-001` chunk - context recall would be 0.5, flagging that half the needed evidence never made it into context, even before generation happens.

## Answer Relevancy

**Definition:** How well the generated answer actually addresses the question asked (not whether it's grounded or correct - a perfectly grounded, perfectly correct answer to a different question scores low here).

**Math intuition:** The judge LLM generates several artificial questions that the *answer* seems to be answering, embeds them, and compares (cosine similarity) against the embedding of the *original* question. A relevant answer's implied questions should closely resemble the one actually asked.

**Required inputs:** `user_input`, `response`. **Does not** need retrieved context or a reference answer.

**Needs:** LLM (to generate the artificial questions) and embeddings (to compare them).

**Limitations:** Cosine similarity's mathematical range is [-1, 1], so despite the metric nominally targeting [0, 1], extreme cases can fall outside that band.

**Example underwriting failure it catches:** A question asks specifically about Beta Finance Group's DTI maximum, and the answer correctly states the *standard* 45% DTI policy (true and grounded, but answering the wrong question) - answer relevancy would score this low for not addressing what was actually asked.

## Factual Correctness

**Definition:** How accurately the response's claims align with the reference (ground-truth) answer - the one RAGAS metric here that checks correctness against known truth, not just internal consistency with retrieved context.

**Math intuition:** Decomposes both `response` and `reference` into claims, computes true/false positives and false negatives via natural-language inference, then reports precision, recall, and F1 over claim overlap.

**Required inputs:** `response`, `reference`. **Does not** need `user_input`, retrieved context, or embeddings.

**Needs:** LLM only.

**Limitations:** Depends entirely on the reference answer being actually correct (see spec FR-04: reference answers must be independently verified, never auto-trusted as ground truth) and on the judge LLM's claim-decomposition quality for nuanced phrasing.

**Example underwriting failure it catches:** The reference answer says the minimum credit score is 620; the generated answer says 650 (a deliberately-wrong numeric answer) - factual correctness would flag this as a false positive claim. This is the RAGAS-side counterpart to the deterministic `forbidden_claim_absence` check in `docs/learning/deterministic-metrics.md`, which catches the same failure mode without needing an LLM at all.

## Why both deterministic and RAGAS metrics (ADR 0006)

None of the five metrics above are *guaranteed* to catch a wrong number - Faithfulness only checks consistency with retrieved context (which might itself be wrong), and Factual Correctness depends on the judge LLM's claim-extraction quality for exact figures, which is not guaranteed to be perfectly precise. The project pairs these with exact-match deterministic checks (`app/evaluation/deterministic/metrics.py`) specifically so that a fluent, well-cited, LLM-judge-approved answer stating the wrong number is still caught - see `docs/learning/deterministic-metrics.md`.

## Status in this project

Implemented and unit-tested (wiring, result-shaping, error handling - `tests/unit/test_ragas_adapter.py`), but **not yet run against a real LLM**: no `OPENAI_API_KEY` was available in the environment that built Phase 3. Every RAGAS score in the evaluation runs recorded so far is `status: "skipped_no_credentials"`, never a fabricated value - see `PROJECT_STATUS.md` and `evidence/phase-3-evaluation-smoke-test.md`.

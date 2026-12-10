# Deterministic Evaluation Metrics

Reference for `app/evaluation/deterministic/metrics.py` - spec FR-06. Every metric here runs with zero LLM calls and zero external API dependency; see ADR 0006 for why these exist alongside RAGAS's LLM-judge metrics rather than instead of them.

Each function returns a `MetricResult` with an explicit `status`: `"computed"` (a real score, which may legitimately be `0.0`) or `"not_applicable"` (the inputs needed to judge this case don't exist, e.g. no `expected_document_ids` for an intentionally-unanswerable question). A `0.0` and a missing input are never conflated.

## Retrieval-quality metrics: Precision@K, Recall@K, MRR, nDCG@K

**Definition:** Standard information-retrieval metrics comparing the retrieved document IDs against a case's `expected_document_ids` (binary relevance - a document is either expected or not, no graded relevance labels in this dataset).

**Math:**
- Precision@K = (expected documents in the top K) / K
- Recall@K = (expected documents in the top K) / (total expected documents)
- MRR = 1 / (rank of the first expected document found), or 0 if none found
- nDCG@K = DCG@K / IDCG@K, where DCG@K = Σ relevance_i / log2(i+1) over the top K, and IDCG@K is the same sum under the best possible ordering

**Granularity decision:** Scored at the *document* level, not the chunk level, specifically so the golden dataset stays valid across chunking-strategy experiments (spec §13 Experiment 2) - a case doesn't need updating just because a document got split into different chunks.

**Known bug found and fixed during Phase 3:** retrieval returns one entry per *chunk*, so the same `document_id` commonly appears more than once in the retrieved list (e.g. two different chunks of `DEALER-001` both in the top 5). Before `_dedupe_preserve_order` was added, each repeat counted toward DCG again while IDCG was computed from the *unique* expected-document count - nDCG could silently exceed 1.0. This wasn't caught by unit tests using only distinct IDs; it was caught by running `scripts/run_evaluation.py` against the real 100-case dataset and seeing an average nDCG of 1.355, which is mathematically impossible for a metric bounded at 1.0. All four metrics now deduplicate the retrieved list (keeping first occurrence, preserving rank order) before scoring.

**Example underwriting failure caught:** A multi-document question expects both `DTI-001` and `MANUAL-REVIEW-001` but retrieval only returns `DTI-001` chunks - Recall@K = 0.5, visible even if the final generated answer happens to read correctly.

## Citation Validity

**Definition:** Independent audit of the citation-grounding invariant `GroundedAnswerGenerator` already enforces at generation time (`app/rag/generation/generator.py`) - re-checked here rather than trusted, in case the generator's own logic has a bug this metric would catch. Fraction of the response's citation chunk IDs that are actually present in the retrieved chunk set.

**Example underwriting failure caught:** A citation references `DEALER-001-C99`, a chunk that was never retrieved for this request - citation validity would be `0.0`, and in practice the generator has already escalated this to `human_review_required` before the metric even runs (see `tests/unit/test_generation_validator.py`).

## Required/Forbidden Claim Coverage ("numeric policy accuracy")

**Definition:** `required_claim_coverage` = fraction of a case's `required_claims` found as case-insensitive substrings in the generated answer. `forbidden_claim_absence` = fraction of `forbidden_claims` that are *absent*.

**Why this implements "numeric policy accuracy" (spec FR-06):** rather than building a separate numeric-extraction pipeline, a test case that requires `"620"` and forbids `"650"` catches a wrong numeric answer through the same generic mechanism used for any other wrong claim. Exact substring matching is simpler and more precise for numbers than parsing them back out of free text would be.

**Verified against a real run:** running the full 100-case dataset (mock providers, `evidence/phase-3-evaluation-smoke-test.md`) produced `required_claim_coverage` averaging only 0.522 and flagged several `forbidden_claim_absence` violations - genuine signal, not a hypothetical. Two distinct causes were found on inspection, both worth knowing as limitations rather than bugs:

1. **Negation blindness.** Three flagged cases (`UW-015`, `UW-025`, `UW-049`) had answers that *correctly negate* the forbidden claim - e.g. the real generated text was "...it is **not** added on top of them" for a case forbidding the substring `"added on top"`. Literal substring matching has no concept of negation, so a correct, negated statement still trips the check. This is a known, accepted limitation of lexical matching - an NLI-based or LLM-judge check (which is exactly what RAGAS's Factual Correctness does) would handle negation correctly, which is itself a concrete illustration of why ADR 0006 keeps both metric families rather than choosing one.
2. **Mock-provider imprecision**, not a metric bug: `UW-066` asks a boundary-specific question ("is a score of exactly 620 eligible?"), and the deterministic `MockLLMProvider` (see `app/providers/mock_provider.py`) just echoes the first retrieved chunk's text verbatim rather than reasoning about the specific boundary - the echoed text happens to contain "not eligible" in reference to scores *below* 620, tripping the forbidden-claim check for this case. A real LLM would phrase a boundary-specific answer precisely; the mock provider's simplicity is a known trade-off for zero-cost, deterministic testing (see `CLAUDE.md` on mocked vs. live evidence), not a defect in the metric itself.

**Example underwriting failure caught (the acceptance-criterion case):** an answer stating "the minimum qualifying score is 650" for a case with `required_claims: ["620"]` and `forbidden_claims: ["650"]` scores `required_claim_coverage = 0.0` and `forbidden_claim_absence = 0.0` - caught regardless of what any LLM-judge metric would have said about the same fluent, well-cited answer. See `tests/unit/test_deterministic_metrics.py::test_forbidden_claim_absence_catches_wrong_numeric_answer`.

## Abstention Accuracy

**Definition:** `1.0` if the actual response status matches the case's `expected_response_status`, else `0.0`. Always computed (expected status is always present in the dataset).

**Example underwriting failure caught:** A genuinely unanswerable question (e.g. "does this lender offer boat loans?") gets a confidently fabricated `"answered"` response instead of `"insufficient_evidence"` - abstention accuracy flags the over-confidence directly.

## Unauthorized Retrieval Rate

**Definition:** Fraction of retrieved chunks whose `access_classification` exceeds a given ceiling (spec FR-02: "do not expose unauthorized documents to the LLM"). Uses the same `allowed_classifications` helper the retrieval layer itself uses to enforce the ceiling (see ADR 0007's note on the provisional access-classification mechanism) - this metric is the audit trail proving that enforcement actually worked, not just that it was attempted.

**Example underwriting failure caught:** A `PUBLIC`-cleared caller's query happens to retrieve a `RESTRICTED` lending-partner document - unauthorized retrieval rate would be nonzero, flagging an authorization boundary failure even if the generated answer otherwise reads fine. Directly exercised in `tests/integration/test_pgvector_retrieval.py::test_restricted_partner_document_excluded_below_clearance`.

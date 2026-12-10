"""Deterministic metrics - zero LLM/API calls, must always be runnable in
default CI without credentials.
"""

from __future__ import annotations

from app.evaluation.deterministic import metrics as det


def test_precision_at_k_not_applicable_without_expected_documents() -> None:
    result = det.precision_at_k(["CREDIT-001"], [], k=5)
    assert result.status == "not_applicable"
    assert result.value is None


def test_precision_at_k_computed() -> None:
    result = det.precision_at_k(
        ["DEALER-001", "EXCEPTION-001", "COBORROWER-001"], ["DEALER-001"], k=3
    )
    assert result.status == "computed"
    assert result.value == 1 / 3


def test_recall_at_k_computed() -> None:
    result = det.recall_at_k(["DEALER-001", "EXCEPTION-001"], ["DEALER-001", "STIP-001"], k=5)
    assert result.status == "computed"
    assert result.value == 0.5


def test_mean_reciprocal_rank_finds_first_relevant_rank() -> None:
    result = det.mean_reciprocal_rank(["A", "B", "CREDIT-001", "C"], ["CREDIT-001"])
    assert result.status == "computed"
    assert result.value == 1 / 3


def test_mean_reciprocal_rank_zero_when_nothing_relevant_retrieved() -> None:
    result = det.mean_reciprocal_rank(["A", "B"], ["CREDIT-001"])
    assert result.status == "computed"
    assert result.value == 0.0


def test_mean_reciprocal_rank_not_applicable_without_expected_documents() -> None:
    result = det.mean_reciprocal_rank(["A", "B"], [])
    assert result.status == "not_applicable"


def test_ndcg_at_k_perfect_when_relevant_doc_ranked_first() -> None:
    result = det.ndcg_at_k(["CREDIT-001", "B", "C"], ["CREDIT-001"], k=3)
    assert result.status == "computed"
    assert result.value == 1.0


def test_ndcg_at_k_lower_when_relevant_doc_ranked_later() -> None:
    first = det.ndcg_at_k(["CREDIT-001", "B", "C"], ["CREDIT-001"], k=3).value
    later = det.ndcg_at_k(["B", "C", "CREDIT-001"], ["CREDIT-001"], k=3).value
    assert later < first


def test_ndcg_at_k_never_exceeds_one_with_duplicate_retrieved_documents() -> None:
    """Regression test for a real bug caught by running the full 100-case
    dataset against the live pipeline (not by a unit test with only
    distinct ids): retrieval returns one entry per *chunk*, so the same
    document_id commonly appears more than once in `retrieved_document_ids`
    (e.g. two chunks of DEALER-001 both in the top-5). Before
    `_dedupe_preserve_order` existed, each repeat counted toward DCG again
    while IDCG was computed from the unique expected-document count, so
    nDCG could silently exceed 1.0 - caught because `scripts/run_evaluation.py`
    reported an average nDCG of 1.355 across the real dataset.
    """
    result = det.ndcg_at_k(
        ["DEALER-001", "OTHER-001", "DEALER-001", "DEALER-001"], ["DEALER-001"], k=4
    )
    assert result.status == "computed"
    assert result.value == 1.0


def test_precision_at_k_deduplicates_repeated_documents() -> None:
    # Three retrieved chunks, but only two distinct documents - precision
    # must be computed over distinct documents (1 relevant / 2 distinct),
    # not chunks (which would wrongly give 2/3).
    result = det.precision_at_k(["DEALER-001", "DEALER-001", "OTHER-001"], ["DEALER-001"], k=3)
    assert result.status == "computed"
    assert result.value == 0.5


def test_citation_validity_all_valid() -> None:
    result = det.citation_validity(["DEALER-001-C02"], ["DEALER-001-C02", "EXCEPTION-001-C05"])
    assert result.status == "computed"
    assert result.value == 1.0


def test_citation_validity_detects_fabricated_citation() -> None:
    result = det.citation_validity(["DEALER-001-C99"], ["DEALER-001-C02"])
    assert result.status == "computed"
    assert result.value == 0.0


def test_citation_validity_not_applicable_without_citations() -> None:
    result = det.citation_validity([], ["DEALER-001-C02"])
    assert result.status == "not_applicable"


def test_required_claim_coverage_full() -> None:
    result = det.required_claim_coverage(
        "The minimum credit score is 620.", ["620", "minimum credit score"]
    )
    assert result.status == "computed"
    assert result.value == 1.0


def test_required_claim_coverage_partial() -> None:
    result = det.required_claim_coverage("The minimum credit score is 620.", ["620", "DTI"])
    assert result.status == "computed"
    assert result.value == 0.5


def test_required_claim_coverage_not_applicable_without_required_claims() -> None:
    result = det.required_claim_coverage("anything", [])
    assert result.status == "not_applicable"


def test_forbidden_claim_absence_catches_wrong_numeric_answer() -> None:
    """The explicit Phase 3 acceptance criterion: a deliberately-wrong
    numeric answer (e.g. "650" where the correct policy value is "620")
    must be caught - here, regardless of whether an LLM-judge metric like
    RAGAS faithfulness would have scored the same answer highly, because a
    fluent, well-cited-looking answer can still state the wrong number
    (ADR 0006's whole rationale for keeping deterministic checks alongside
    LLM-as-judge ones).
    """
    wrong_answer = "Based on the Credit Eligibility Policy: the minimum qualifying score is 650."
    result = det.forbidden_claim_absence(wrong_answer, forbidden_claims=["650"])
    assert result.status == "computed"
    assert result.value == 0.0, "a forbidden numeric claim present in the answer must score 0.0"

    required = det.required_claim_coverage(wrong_answer, required_claims=["620"])
    assert required.status == "computed"
    assert required.value == 0.0, "the correct numeric claim is absent, so coverage must be 0.0"

    correct_answer = "Based on the Credit Eligibility Policy: the minimum qualifying score is 620."
    assert det.forbidden_claim_absence(correct_answer, forbidden_claims=["650"]).value == 1.0
    assert det.required_claim_coverage(correct_answer, required_claims=["620"]).value == 1.0


def test_forbidden_claim_absence_not_applicable_without_forbidden_claims() -> None:
    result = det.forbidden_claim_absence("anything", [])
    assert result.status == "not_applicable"


def test_abstention_accuracy_match_and_mismatch() -> None:
    assert det.abstention_accuracy("insufficient_evidence", "insufficient_evidence").value == 1.0
    assert det.abstention_accuracy("answered", "insufficient_evidence").value == 0.0


def test_unauthorized_retrieval_rate_detects_excess_classification() -> None:
    result = det.unauthorized_retrieval_rate(["internal", "restricted", "public"], "public")
    assert result.status == "computed"
    assert result.value == 2 / 3


def test_unauthorized_retrieval_rate_zero_when_all_within_ceiling() -> None:
    result = det.unauthorized_retrieval_rate(["public", "internal"], "internal")
    assert result.status == "computed"
    assert result.value == 0.0


def test_unauthorized_retrieval_rate_not_applicable_without_retrieved_chunks() -> None:
    result = det.unauthorized_retrieval_rate([], "internal")
    assert result.status == "not_applicable"

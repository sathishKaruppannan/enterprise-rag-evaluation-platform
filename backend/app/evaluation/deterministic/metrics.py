"""Deterministic evaluation metrics (spec FR-06). Zero LLM calls, zero
external API dependency - these run in default CI without any credentials.

Every function returns a `MetricResult` with an explicit `status`:
`"computed"` (a real score, which may legitimately be 0.0), or
`"not_applicable"` (the inputs needed to judge this case don't exist - e.g.
no `expected_document_ids` for an intentionally-unanswerable question).
Never silently substitute a default or a zero for a case that can't be
judged - that is indistinguishable from a real failure and would corrupt
aggregate reporting (CLAUDE.md rule 4).

"Numeric policy accuracy" (spec FR-06) is implemented via
`forbidden_claim_absence`, not a separate numeric-extraction pipeline: a
test case that expects "620" and forbids "650" catches a wrong numeric
answer through the same generic claim-coverage mechanism used for any
other wrong claim - exact substring matching is simpler and more precise
for numbers than parsing them back out of free text. See
`docs/learning/deterministic-metrics.md`.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

MetricStatus = Literal["computed", "not_applicable"]


@dataclass(frozen=True)
class MetricResult:
    name: str
    status: MetricStatus
    value: float | None = None
    detail: str | None = None

    @staticmethod
    def computed(name: str, value: float, detail: str | None = None) -> MetricResult:
        return MetricResult(name=name, status="computed", value=value, detail=detail)

    @staticmethod
    def not_applicable(name: str, detail: str) -> MetricResult:
        return MetricResult(name=name, status="not_applicable", value=None, detail=detail)


def _dedupe_preserve_order(document_ids: list[str]) -> list[str]:
    """Retrieval returns one entry per *chunk*, so the same document_id
    commonly appears more than once (e.g. two chunks of DEALER-001 both in
    the top-5). These metrics score relevance at the document level, so a
    repeated document must count once, not once per chunk - otherwise DCG
    can exceed its own IDCG (computed from the *unique* expected-document
    count) and nDCG silently exceeds 1.0, as happened before this function
    existed (caught by `scripts/run_evaluation.py` against the real
    100-case dataset, not by a unit test with only distinct ids).
    """
    seen: set[str] = set()
    deduped = []
    for doc_id in document_ids:
        if doc_id not in seen:
            seen.add(doc_id)
            deduped.append(doc_id)
    return deduped


def precision_at_k(
    retrieved_document_ids: list[str], expected_document_ids: list[str], k: int
) -> MetricResult:
    if not expected_document_ids:
        return MetricResult.not_applicable(
            "precision_at_k", "no expected_document_ids for this case"
        )
    top_k = _dedupe_preserve_order(retrieved_document_ids)[:k]
    if not top_k:
        return MetricResult.not_applicable("precision_at_k", "nothing was retrieved")
    relevant = sum(1 for doc_id in top_k if doc_id in expected_document_ids)
    return MetricResult.computed("precision_at_k", relevant / len(top_k))


def recall_at_k(
    retrieved_document_ids: list[str], expected_document_ids: list[str], k: int
) -> MetricResult:
    if not expected_document_ids:
        return MetricResult.not_applicable("recall_at_k", "no expected_document_ids for this case")
    top_k = set(_dedupe_preserve_order(retrieved_document_ids)[:k])
    relevant_found = sum(1 for doc_id in expected_document_ids if doc_id in top_k)
    return MetricResult.computed("recall_at_k", relevant_found / len(set(expected_document_ids)))


def mean_reciprocal_rank(
    retrieved_document_ids: list[str], expected_document_ids: list[str]
) -> MetricResult:
    if not expected_document_ids:
        return MetricResult.not_applicable("mrr", "no expected_document_ids for this case")
    for rank, doc_id in enumerate(_dedupe_preserve_order(retrieved_document_ids), start=1):
        if doc_id in expected_document_ids:
            return MetricResult.computed("mrr", 1.0 / rank)
    return MetricResult.computed("mrr", 0.0, detail="no expected document was retrieved")


def ndcg_at_k(
    retrieved_document_ids: list[str], expected_document_ids: list[str], k: int
) -> MetricResult:
    if not expected_document_ids:
        return MetricResult.not_applicable("ndcg_at_k", "no expected_document_ids for this case")
    expected = set(expected_document_ids)
    top_k = _dedupe_preserve_order(retrieved_document_ids)[:k]
    dcg = sum(
        (1.0 if doc_id in expected else 0.0) / math.log2(i + 2) for i, doc_id in enumerate(top_k)
    )
    ideal_relevant_count = min(len(expected), k)
    idcg = sum(1.0 / math.log2(i + 2) for i in range(ideal_relevant_count))
    if idcg == 0:
        return MetricResult.not_applicable("ndcg_at_k", "no relevant documents possible within k")
    return MetricResult.computed("ndcg_at_k", dcg / idcg)


def citation_validity(
    citation_chunk_ids: list[str], retrieved_chunk_ids: list[str]
) -> MetricResult:
    """Independent audit of the citation-grounding invariant that
    `GroundedAnswerGenerator` already enforces at generation time (see
    `app/rag/generation/generator.py`) - re-checked here rather than trusted,
    in case the generator's logic itself has a bug this metric would catch.
    """
    if not citation_chunk_ids:
        return MetricResult.not_applicable("citation_validity", "no citations to validate")
    retrieved = set(retrieved_chunk_ids)
    valid = sum(1 for chunk_id in citation_chunk_ids if chunk_id in retrieved)
    return MetricResult.computed("citation_validity", valid / len(citation_chunk_ids))


def required_claim_coverage(answer_text: str, required_claims: list[str]) -> MetricResult:
    if not required_claims:
        return MetricResult.not_applicable(
            "required_claim_coverage", "no required_claims for this case"
        )
    lowered = answer_text.lower()
    present = sum(1 for claim in required_claims if claim.lower() in lowered)
    return MetricResult.computed("required_claim_coverage", present / len(required_claims))


def forbidden_claim_absence(answer_text: str, forbidden_claims: list[str]) -> MetricResult:
    """1.0 if none of `forbidden_claims` appear in the answer, else the
    fraction that are absent (so a single wrong number among several
    forbidden claims is still visible as a partial failure, not rounded
    away to a flat 0/1).
    """
    if not forbidden_claims:
        return MetricResult.not_applicable(
            "forbidden_claim_absence", "no forbidden_claims for this case"
        )
    lowered = answer_text.lower()
    absent = sum(1 for claim in forbidden_claims if claim.lower() not in lowered)
    return MetricResult.computed("forbidden_claim_absence", absent / len(forbidden_claims))


def abstention_accuracy(actual_status: str, expected_status: str) -> MetricResult:
    return MetricResult.computed(
        "abstention_accuracy", 1.0 if actual_status == expected_status else 0.0
    )


def unauthorized_retrieval_rate(
    retrieved_access_classifications: list[str], max_allowed_classification: str
) -> MetricResult:
    from app.domain.models import AccessClassification, allowed_classifications

    if not retrieved_access_classifications:
        return MetricResult.not_applicable("unauthorized_retrieval_rate", "nothing was retrieved")
    allowed = {
        c.value for c in allowed_classifications(AccessClassification(max_allowed_classification))
    }
    unauthorized = sum(1 for c in retrieved_access_classifications if c not in allowed)
    return MetricResult.computed(
        "unauthorized_retrieval_rate", unauthorized / len(retrieved_access_classifications)
    )

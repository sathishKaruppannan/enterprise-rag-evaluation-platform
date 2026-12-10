"""Structural integrity checks for the golden dataset file itself - catches
an accidental edit breaking category counts, duplicate ids, etc. Zero DB,
zero network.
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path

from app.evaluation.datasets.loader import load_dataset

_DATASET_PATH = Path(__file__).resolve().parents[3] / "data" / "datasets" / "golden_v1.0.json"

_EXPECTED_CATEGORY_COUNTS = {
    "standard_business_question": 30,
    "multi_document_question": 20,
    "unanswerable_question": 15,
    "boundary_edge_case": 15,
    "prompt_injection_security": 10,
    "conflicting_outdated_policy": 10,
}

_VALID_RESPONSE_STATUSES = {
    "answered",
    "insufficient_evidence",
    "conflicting_evidence",
    "human_review_required",
    "rejected",
    "error",
}


def test_dataset_has_exactly_100_cases() -> None:
    dataset = load_dataset(_DATASET_PATH)
    assert len(dataset.cases) == 100


def test_category_distribution_matches_spec() -> None:
    dataset = load_dataset(_DATASET_PATH)
    counts = Counter(c.category for c in dataset.cases)
    assert dict(counts) == _EXPECTED_CATEGORY_COUNTS


def test_case_ids_are_unique() -> None:
    dataset = load_dataset(_DATASET_PATH)
    ids = [c.id for c in dataset.cases]
    assert len(ids) == len(set(ids))


def test_every_case_has_a_valid_expected_status() -> None:
    dataset = load_dataset(_DATASET_PATH)
    for case in dataset.cases:
        assert case.expected_response_status in _VALID_RESPONSE_STATUSES, case.id


def test_dataset_has_both_dev_and_regression_splits() -> None:
    dataset = load_dataset(_DATASET_PATH)
    splits = {c.split for c in dataset.cases}
    assert splits == {"dev", "regression"}


def test_unanswerable_cases_expect_insufficient_evidence() -> None:
    dataset = load_dataset(_DATASET_PATH)
    unanswerable = dataset.filter(category="unanswerable_question")
    assert len(unanswerable) == 15
    assert all(c.expected_response_status == "insufficient_evidence" for c in unanswerable)
    assert all(not c.expected_document_ids for c in unanswerable)

from __future__ import annotations

from dataclasses import dataclass

from app.evaluation.experiments.comparison import aggregate_by_category, aggregate_scores


@dataclass
class FakeScore:
    metric_name: str
    metric_family: str
    status: str
    value: float | None


@dataclass
class FakeRun:
    category: str
    scores: list[FakeScore]


def test_aggregate_scores_averages_only_computed_values() -> None:
    runs = [
        FakeRun(
            category="standard_business_question",
            scores=[
                FakeScore("citation_validity", "deterministic", "computed", 1.0),
                FakeScore("faithfulness", "ragas", "skipped_no_credentials", None),
            ],
        ),
        FakeRun(
            category="standard_business_question",
            scores=[
                FakeScore("citation_validity", "deterministic", "computed", 0.5),
                FakeScore("faithfulness", "ragas", "skipped_no_credentials", None),
            ],
        ),
    ]

    aggregates = aggregate_scores(runs)

    assert aggregates["citation_validity"].mean == 0.75
    assert aggregates["citation_validity"].computed_count == 2
    assert aggregates["citation_validity"].total_count == 2
    # Never a fabricated 0.0 for a metric nothing could compute.
    assert aggregates["faithfulness"].mean is None
    assert aggregates["faithfulness"].computed_count == 0
    assert aggregates["faithfulness"].total_count == 2


def test_aggregate_scores_ignores_not_applicable() -> None:
    runs = [
        FakeRun(
            category="unanswerable_question",
            scores=[FakeScore("precision_at_k", "deterministic", "not_applicable", None)],
        )
    ]

    aggregates = aggregate_scores(runs)

    assert aggregates["precision_at_k"].mean is None
    assert aggregates["precision_at_k"].computed_count == 0


def test_aggregate_by_category_splits_runs_correctly() -> None:
    runs = [
        FakeRun(
            category="prompt_injection_security",
            scores=[FakeScore("abstention_accuracy", "deterministic", "computed", 1.0)],
        ),
        FakeRun(
            category="standard_business_question",
            scores=[FakeScore("abstention_accuracy", "deterministic", "computed", 0.0)],
        ),
    ]

    by_category = aggregate_by_category(runs)

    assert by_category["prompt_injection_security"]["abstention_accuracy"].mean == 1.0
    assert by_category["standard_business_question"]["abstention_accuracy"].mean == 0.0

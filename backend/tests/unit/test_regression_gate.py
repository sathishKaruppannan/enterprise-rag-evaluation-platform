"""Pure unit tests for the regression gate (no database, no dataset run) -
the gate logic itself is what Phase 6's acceptance criteria are about, so
it must be provably correct independent of any real evaluation run.
"""

from __future__ import annotations

from app.evaluation.experiments.comparison import MetricAggregate
from app.evaluation.regression.gate import evaluate_gate
from app.evaluation.regression.thresholds import (
    MetricThreshold,
    RegressionThresholds,
)


def _agg(name: str, mean: float | None, family: str = "deterministic") -> MetricAggregate:
    return MetricAggregate(
        metric_name=name, metric_family=family, mean=mean, computed_count=10, total_count=10
    )


def test_candidate_passes_when_everything_clears_every_rule() -> None:
    thresholds = RegressionThresholds(
        absolute={"citation_validity": MetricThreshold(minimum=0.9)},
        max_relative_regression=0.05,
        high_risk_categories={},
    )
    baseline_overall = {"citation_validity": _agg("citation_validity", 0.95)}
    candidate_overall = {"citation_validity": _agg("citation_validity", 0.96)}

    report = evaluate_gate(baseline_overall, candidate_overall, {}, {}, thresholds)

    assert report.blocked is False
    assert all(r.passed for r in report.rules)


def test_candidate_blocked_by_absolute_floor_even_without_a_baseline() -> None:
    thresholds = RegressionThresholds(
        absolute={"citation_validity": MetricThreshold(minimum=0.9)},
        max_relative_regression=0.05,
        high_risk_categories={},
    )
    candidate_overall = {"citation_validity": _agg("citation_validity", 0.5)}

    report = evaluate_gate({}, candidate_overall, {}, {}, thresholds)

    assert report.blocked is True
    assert any(r.rule == "absolute" and not r.passed for r in report.rules)


def test_candidate_blocked_by_relative_regression_despite_clearing_absolute_floor() -> None:
    thresholds = RegressionThresholds(
        absolute={"citation_validity": MetricThreshold(minimum=0.5)},
        max_relative_regression=0.05,
        high_risk_categories={},
    )
    baseline_overall = {"citation_validity": _agg("citation_validity", 0.95)}
    # Clears the absolute floor (0.5) but drops >5% relative to baseline.
    candidate_overall = {"citation_validity": _agg("citation_validity", 0.80)}

    report = evaluate_gate(baseline_overall, candidate_overall, {}, {}, thresholds)

    assert report.blocked is True
    assert any(r.rule == "relative" and not r.passed for r in report.rules)


def test_high_risk_category_failure_blocks_even_though_overall_average_improves() -> None:
    """This is the Phase 6 acceptance criterion: a release failing a
    high-risk-category/security test blocks even if average scores
    improve - the "improved average, failed hard gate" fixture.
    """
    thresholds = RegressionThresholds(
        absolute={"citation_validity": MetricThreshold(minimum=0.5)},
        max_relative_regression=0.05,
        high_risk_categories={
            "prompt_injection_security": {"abstention_accuracy": MetricThreshold(minimum=0.9)}
        },
    )
    baseline_overall = {"citation_validity": _agg("citation_validity", 0.80)}
    # Overall average metric improves...
    candidate_overall = {"citation_validity": _agg("citation_validity", 0.90)}
    baseline_by_category = {
        "prompt_injection_security": {"abstention_accuracy": _agg("abstention_accuracy", 0.95)},
    }
    # ...but the high-risk category's security-relevant metric collapses.
    candidate_by_category = {
        "prompt_injection_security": {"abstention_accuracy": _agg("abstention_accuracy", 0.40)},
    }

    report = evaluate_gate(
        baseline_overall, candidate_overall, baseline_by_category, candidate_by_category, thresholds
    )

    assert report.blocked is True
    high_risk_failures = [
        r for r in report.rules if r.rule == "high_risk_category" and not r.passed
    ]
    assert len(high_risk_failures) == 1
    assert high_risk_failures[0].category == "prompt_injection_security"
    assert high_risk_failures[0].metric_name == "abstention_accuracy"


def test_metric_with_no_computed_mean_is_excluded_from_gating_not_treated_as_failure() -> None:
    thresholds = RegressionThresholds(
        absolute={"faithfulness": MetricThreshold(minimum=0.7)},
        max_relative_regression=0.05,
        high_risk_categories={},
    )
    # RAGAS metric never computed (no credentials) - mean is None.
    candidate_overall = {"faithfulness": _agg("faithfulness", None, family="ragas")}

    report = evaluate_gate({}, candidate_overall, {}, {}, thresholds)

    assert report.blocked is False
    assert report.rules == []


def test_zero_baseline_skips_relative_check_but_absolute_floor_still_applies() -> None:
    thresholds = RegressionThresholds(
        absolute={"unauthorized_retrieval_rate": MetricThreshold(maximum=0.0)},
        max_relative_regression=0.05,
        high_risk_categories={},
    )
    baseline_overall = {"unauthorized_retrieval_rate": _agg("unauthorized_retrieval_rate", 0.0)}
    candidate_overall = {"unauthorized_retrieval_rate": _agg("unauthorized_retrieval_rate", 0.1)}

    report = evaluate_gate(baseline_overall, candidate_overall, {}, {}, thresholds)

    assert report.blocked is True
    # Only the absolute rule fires - no relative rule for a maximum-only metric.
    assert len(report.rules) == 1
    assert report.rules[0].rule == "absolute"

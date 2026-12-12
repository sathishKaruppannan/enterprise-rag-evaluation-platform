"""The regression gate itself: given a baseline's and a candidate's
aggregated metrics (overall and per-category), decides whether the
candidate is blocked. Three independent rule families, all blocking:

1. Absolute floors on the candidate overall - a release must clear a
   minimum bar regardless of how it compares to baseline.
2. Relative regression vs baseline on "higher is better" metrics - a
   release must not meaningfully regress even if it still clears #1.
3. Per-category high-risk floors on the candidate - evaluated completely
   independently of the overall averages, which is what makes this catch
   a release that improves on average but breaks on a high-risk category
   (Phase 6 acceptance criterion).

A metric with no computed mean (e.g. RAGAS `skipped_no_credentials`) is
silently excluded from gating on that metric - the gate can only ever
judge what was actually measured, never substitute a default.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.evaluation.experiments.comparison import MetricAggregate
from app.evaluation.regression.thresholds import (
    DEFAULT_THRESHOLDS,
    MetricThreshold,
    RegressionThresholds,
)


@dataclass(frozen=True)
class RuleResult:
    rule: str  # "absolute" | "relative" | "high_risk_category"
    metric_name: str
    category: str | None
    baseline_value: float | None
    candidate_value: float | None
    threshold_description: str
    passed: bool


@dataclass(frozen=True)
class RegressionReport:
    blocked: bool
    rules: list[RuleResult]

    @property
    def failures(self) -> list[RuleResult]:
        return [r for r in self.rules if not r.passed]


def _describe(threshold: MetricThreshold) -> str:
    parts = []
    if threshold.minimum is not None:
        parts.append(f">= {threshold.minimum}")
    if threshold.maximum is not None:
        parts.append(f"<= {threshold.maximum}")
    return " and ".join(parts)


def _passes(value: float, threshold: MetricThreshold) -> bool:
    if threshold.minimum is not None and value < threshold.minimum:
        return False
    if threshold.maximum is not None and value > threshold.maximum:
        return False
    return True


def _check_absolute(
    metric_name: str,
    aggregate: MetricAggregate | None,
    threshold: MetricThreshold,
    *,
    rule: str,
    category: str | None = None,
) -> RuleResult | None:
    if aggregate is None or aggregate.mean is None:
        return None
    return RuleResult(
        rule=rule,
        metric_name=metric_name,
        category=category,
        baseline_value=None,
        candidate_value=aggregate.mean,
        threshold_description=_describe(threshold),
        passed=_passes(aggregate.mean, threshold),
    )


def _check_relative(
    metric_name: str,
    baseline: MetricAggregate | None,
    candidate: MetricAggregate | None,
    max_regression: float,
) -> RuleResult | None:
    if baseline is None or baseline.mean is None or candidate is None or candidate.mean is None:
        return None
    if baseline.mean == 0:
        # Relative change is undefined against a zero baseline; the
        # absolute floor already covers this metric.
        return None
    relative_change = (candidate.mean - baseline.mean) / abs(baseline.mean)
    return RuleResult(
        rule="relative",
        metric_name=metric_name,
        category=None,
        baseline_value=baseline.mean,
        candidate_value=candidate.mean,
        threshold_description=f"no more than {max_regression:.0%} relative drop vs baseline",
        passed=relative_change >= -max_regression,
    )


def evaluate_gate(
    baseline_overall: dict[str, MetricAggregate],
    candidate_overall: dict[str, MetricAggregate],
    baseline_by_category: dict[str, dict[str, MetricAggregate]],
    candidate_by_category: dict[str, dict[str, MetricAggregate]],
    thresholds: RegressionThresholds = DEFAULT_THRESHOLDS,
) -> RegressionReport:
    rules: list[RuleResult] = []

    for metric_name, threshold in thresholds.absolute.items():
        result = _check_absolute(
            metric_name, candidate_overall.get(metric_name), threshold, rule="absolute"
        )
        if result is not None:
            rules.append(result)

        if threshold.minimum is not None:
            relative_result = _check_relative(
                metric_name,
                baseline_overall.get(metric_name),
                candidate_overall.get(metric_name),
                thresholds.max_relative_regression,
            )
            if relative_result is not None:
                rules.append(relative_result)

    for category, category_thresholds in thresholds.high_risk_categories.items():
        candidate_category = candidate_by_category.get(category, {})
        for metric_name, threshold in category_thresholds.items():
            result = _check_absolute(
                metric_name,
                candidate_category.get(metric_name),
                threshold,
                rule="high_risk_category",
                category=category,
            )
            if result is not None:
                rules.append(result)

    blocked = any(not r.passed for r in rules)
    return RegressionReport(blocked=blocked, rules=rules)

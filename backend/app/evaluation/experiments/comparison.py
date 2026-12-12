"""Aggregates `EvaluationScoreORM` rows into per-metric means, overall and
per-category. Pure functions over duck-typed `RunLike`/`ScoreLike`
objects (not SQLAlchemy-specific) so the regression gate can be unit
tested with plain dataclasses, no database required.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol


class ScoreLike(Protocol):
    # `@property`, not plain attributes: mypy checks a Protocol's plain
    # attribute declarations as mutable (invariant), which a real ORM
    # instance's differently-typed attributes would fail to structurally
    # satisfy even when every value is read-only here. `@property`
    # marks these read-only, which mypy checks covariantly.
    @property
    def metric_name(self) -> str: ...
    @property
    def metric_family(self) -> str: ...
    @property
    def status(self) -> str: ...
    @property
    def value(self) -> float | None: ...


class RunLike(Protocol):
    @property
    def category(self) -> str: ...
    @property
    def scores(self) -> Sequence[ScoreLike]: ...


@dataclass(frozen=True)
class MetricAggregate:
    metric_name: str
    metric_family: str
    # None when nothing was ever actually computed for this metric (every
    # score was `not_applicable`/`skipped_no_credentials`/`error`) - never
    # a fabricated 0.0, same "explicit absence" discipline as the metrics
    # themselves (CLAUDE.md rule 4).
    mean: float | None
    computed_count: int
    total_count: int


def _aggregate(scores_by_metric: dict[str, list[ScoreLike]]) -> dict[str, MetricAggregate]:
    aggregates: dict[str, MetricAggregate] = {}
    for metric_name, scores in scores_by_metric.items():
        computed_values = [
            s.value for s in scores if s.status == "computed" and s.value is not None
        ]
        aggregates[metric_name] = MetricAggregate(
            metric_name=metric_name,
            metric_family=scores[0].metric_family,
            mean=sum(computed_values) / len(computed_values) if computed_values else None,
            computed_count=len(computed_values),
            total_count=len(scores),
        )
    return aggregates


def aggregate_scores(runs: Sequence[RunLike]) -> dict[str, MetricAggregate]:
    scores_by_metric: dict[str, list[ScoreLike]] = {}
    for run in runs:
        for score in run.scores:
            scores_by_metric.setdefault(score.metric_name, []).append(score)
    return _aggregate(scores_by_metric)


def aggregate_by_category(runs: Sequence[RunLike]) -> dict[str, dict[str, MetricAggregate]]:
    runs_by_category: dict[str, list[RunLike]] = {}
    for run in runs:
        runs_by_category.setdefault(run.category, []).append(run)
    return {
        category: aggregate_scores(category_runs)
        for category, category_runs in runs_by_category.items()
    }

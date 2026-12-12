from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class ExperimentConfig(BaseModel):
    """Only `Settings` fields considered safe to vary per experiment.

    Field names here MUST exactly match real `Settings` field names
    (`app/core/config.py`) - `app/services/experiment_service.py` merges
    this dict directly via `Settings.model_copy(update=...)`, which does
    not itself validate field names. Deliberately excludes
    `embedding_dimension` (changing it without re-ingesting with a
    matching column width breaks retrieval outright) and every
    credential/infra field.
    """

    retrieval_top_k: int | None = None
    retrieval_min_score: float | None = None
    retrieval_mode: Literal["in_memory", "pgvector"] | None = None
    provider_mode: Literal["auto", "mock", "openai"] | None = None
    llm_generation_model: str | None = None
    embedding_model: str | None = None


class ExperimentCreateRequest(BaseModel):
    name: str
    description: str | None = None
    config: ExperimentConfig = Field(default_factory=ExperimentConfig)
    dataset_version: str = "1.0"
    split: str | None = Field(default=None, description='"dev", "regression", or omitted for all')


class ExperimentRunRequest(BaseModel):
    category: str | None = None
    case_ids: list[str] | None = None
    limit: int | None = None


class ExperimentSummary(BaseModel):
    id: UUID
    name: str
    description: str | None
    config: dict[str, object]
    dataset_version: str
    split: str | None
    status: str
    batch_id: UUID | None
    error: str | None
    created_at: datetime
    completed_at: datetime | None


class ExperimentRunResponse(BaseModel):
    experiment_id: UUID
    batch_id: UUID
    cases_run: int


class ExperimentCompareRequest(BaseModel):
    baseline_experiment_id: UUID
    candidate_experiment_id: UUID


class MetricAggregateView(BaseModel):
    metric_name: str
    metric_family: str
    mean: float | None
    computed_count: int
    total_count: int


class RegressionRuleView(BaseModel):
    rule: str
    metric_name: str
    category: str | None
    baseline_value: float | None
    candidate_value: float | None
    threshold_description: str
    passed: bool


class ExperimentCompareResponse(BaseModel):
    baseline_experiment_id: UUID
    candidate_experiment_id: UUID
    dataset_version: str
    split: str | None
    baseline_overall: list[MetricAggregateView]
    candidate_overall: list[MetricAggregateView]
    baseline_by_category: dict[str, list[MetricAggregateView]]
    candidate_by_category: dict[str, list[MetricAggregateView]]
    blocked: bool
    gate_rules: list[RegressionRuleView]

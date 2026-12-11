from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class EvaluationRequest(BaseModel):
    dataset_version: str = "1.0"
    split: str | None = Field(default=None, description='"dev", "regression", or omitted for all')
    category: str | None = None
    case_ids: list[str] | None = None


class MetricScoreView(BaseModel):
    metric_name: str
    metric_family: str
    status: str
    value: float | None
    detail: str | None


class EvaluationRunSummary(BaseModel):
    run_id: UUID
    case_id: str
    category: str
    response_status: str
    expected_response_status: str


class EvaluationBatchResponse(BaseModel):
    batch_id: UUID
    cases_run: int
    runs: list[EvaluationRunSummary]


class EvaluationRunDetail(BaseModel):
    run_id: UUID
    # Nullable because `EvaluationRunORM` also covers Phase 5 live-request
    # runs, which have no golden-dataset case to reference - this endpoint
    # only ever returns golden-dataset batch results, where both are
    # always populated in practice, but the type reflects the real,
    # now-optional ORM column rather than asserting non-null.
    case_id: str | None
    category: str
    question: str
    generated_answer: str
    response_status: str
    expected_response_status: str | None
    scores: list[MetricScoreView]


class EvaluationBatchListItem(BaseModel):
    batch_id: UUID
    dataset_version: str
    cases_run: int
    started_at: datetime

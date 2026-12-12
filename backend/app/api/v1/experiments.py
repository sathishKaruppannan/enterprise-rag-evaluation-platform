"""Experiment endpoints (Phase 6, spec FR-10/§13). `POST /{id}/run` is
synchronous, same documented simplification as `POST /evaluations`
(`app/services/evaluation_service.py`'s module docstring) - this is a
portfolio-scale dataset run with mock-by-default providers, not a
production experimentation platform.
"""

from __future__ import annotations

import dataclasses
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.api.deps import get_db_session
from app.core.config import Settings, get_settings
from app.core.security import require_api_key
from app.database.models import ExperimentORM
from app.evaluation.experiments.comparison import MetricAggregate
from app.evaluation.ragas.adapter import RagasEvaluator
from app.repositories import experiment_repository as repo
from app.schemas.evaluation import EvaluationRunDetail, MetricScoreView
from app.schemas.experiment import (
    ExperimentCompareRequest,
    ExperimentCompareResponse,
    ExperimentCreateRequest,
    ExperimentRunRequest,
    ExperimentRunResponse,
    ExperimentSummary,
    MetricAggregateView,
    RegressionRuleView,
)
from app.services.experiment_service import (
    ExperimentComparisonError,
    ExperimentRunError,
    compare_experiments,
    create_experiment,
    run_experiment,
)

router = APIRouter(
    prefix="/experiments", tags=["experiments"], dependencies=[Depends(require_api_key)]
)


def _get_ragas_evaluator(request: Request) -> RagasEvaluator:
    return request.app.state.ragas_evaluator


def _to_summary(experiment: ExperimentORM) -> ExperimentSummary:
    return ExperimentSummary(
        id=experiment.id,
        name=experiment.name,
        description=experiment.description,
        config=experiment.config,
        dataset_version=experiment.dataset_version,
        split=experiment.split,
        status=experiment.status,
        batch_id=experiment.batch_id,
        error=experiment.error,
        created_at=experiment.created_at,
        completed_at=experiment.completed_at,
    )


def _to_aggregate_views(aggregates: dict[str, MetricAggregate]) -> list[MetricAggregateView]:
    return [
        MetricAggregateView(
            metric_name=a.metric_name,
            metric_family=a.metric_family,
            mean=a.mean,
            computed_count=a.computed_count,
            total_count=a.total_count,
        )
        for a in aggregates.values()
    ]


@router.post("", response_model=ExperimentSummary, status_code=201)
def create_experiment_endpoint(
    payload: ExperimentCreateRequest, session: Session = Depends(get_db_session)
) -> ExperimentSummary:
    experiment = create_experiment(
        session,
        name=payload.name,
        description=payload.description,
        config=payload.config.model_dump(exclude_none=True),
        dataset_version=payload.dataset_version,
        split=payload.split,
    )
    return _to_summary(experiment)


@router.get("", response_model=list[ExperimentSummary])
def list_experiments_endpoint(
    session: Session = Depends(get_db_session),
) -> list[ExperimentSummary]:
    return [_to_summary(e) for e in repo.list_experiments(session)]


@router.get("/{experiment_id}", response_model=ExperimentSummary)
def get_experiment_endpoint(
    experiment_id: UUID, session: Session = Depends(get_db_session)
) -> ExperimentSummary:
    experiment = repo.get_experiment(session, experiment_id)
    if experiment is None:
        raise HTTPException(status_code=404, detail=f"No experiment found: {experiment_id}")
    return _to_summary(experiment)


@router.post("/{experiment_id}/run", response_model=ExperimentRunResponse)
async def run_experiment_endpoint(
    experiment_id: UUID,
    payload: ExperimentRunRequest,
    request: Request,
    session: Session = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
    ragas_evaluator: RagasEvaluator = Depends(_get_ragas_evaluator),
) -> ExperimentRunResponse:
    experiment = repo.get_experiment(session, experiment_id)
    if experiment is None:
        raise HTTPException(status_code=404, detail=f"No experiment found: {experiment_id}")

    try:
        batch_id, results = await run_experiment(
            session,
            experiment,
            base_settings=settings,
            session_factory=request.app.state.db_session_factory,
            ragas_evaluator=ragas_evaluator,
            category=payload.category,
            case_ids=payload.case_ids,
            limit=payload.limit,
        )
    except ExperimentRunError as exc:
        # `run_experiment` already set `experiment.status = "failed"` and
        # flushed - but `get_db_session` rolls back on ANY exception
        # propagating out of this handler, including the `HTTPException`
        # raised below, which would silently undo that status update and
        # leave the row looking like it never ran. Commit it explicitly
        # first, so the failure itself is durable (same "always leave an
        # inspectable terminal state" principle as the Phase 5 outbox).
        session.commit()
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return ExperimentRunResponse(
        experiment_id=experiment.id, batch_id=batch_id, cases_run=len(results)
    )


@router.get("/{experiment_id}/results", response_model=list[EvaluationRunDetail])
def get_experiment_results_endpoint(
    experiment_id: UUID, session: Session = Depends(get_db_session)
) -> list[EvaluationRunDetail]:
    experiment = repo.get_experiment(session, experiment_id)
    if experiment is None:
        raise HTTPException(status_code=404, detail=f"No experiment found: {experiment_id}")
    runs = repo.get_experiment_runs(session, experiment_id)
    return [
        EvaluationRunDetail(
            run_id=run.id,
            case_id=run.case_id,
            category=run.category,
            question=run.question,
            generated_answer=run.generated_answer,
            response_status=run.response_status,
            expected_response_status=run.expected_response_status,
            scores=[
                MetricScoreView(
                    metric_name=s.metric_name,
                    metric_family=s.metric_family,
                    status=s.status,
                    value=s.value,
                    detail=s.detail,
                )
                for s in run.scores
            ],
        )
        for run in runs
    ]


@router.post("/compare", response_model=ExperimentCompareResponse)
def compare_experiments_endpoint(
    payload: ExperimentCompareRequest, session: Session = Depends(get_db_session)
) -> ExperimentCompareResponse:
    try:
        result = compare_experiments(
            session,
            baseline_id=payload.baseline_experiment_id,
            candidate_id=payload.candidate_experiment_id,
        )
    except ExperimentComparisonError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return ExperimentCompareResponse(
        baseline_experiment_id=result.baseline.id,
        candidate_experiment_id=result.candidate.id,
        dataset_version=result.baseline.dataset_version,
        split=result.baseline.split,
        baseline_overall=_to_aggregate_views(result.baseline_overall),
        candidate_overall=_to_aggregate_views(result.candidate_overall),
        baseline_by_category={
            c: _to_aggregate_views(a) for c, a in result.baseline_by_category.items()
        },
        candidate_by_category={
            c: _to_aggregate_views(a) for c, a in result.candidate_by_category.items()
        },
        blocked=result.gate_report.blocked,
        gate_rules=[RegressionRuleView(**dataclasses.asdict(r)) for r in result.gate_report.rules],
    )

"""Evaluation endpoints (spec FR-05/FR-06/§9).

`POST /evaluations` runs synchronously, in-request - see the module
docstring on `app/services/evaluation_service.py` for why that's an
honest, documented simplification rather than a half-built async path.
"""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.api.deps import get_db_session, get_rag_service
from app.core.config import Settings, get_settings
from app.core.security import require_api_key
from app.evaluation.datasets.loader import load_dataset
from app.evaluation.ragas.adapter import RagasEvaluator
from app.repositories import evaluation_repository as repo
from app.schemas.evaluation import (
    EvaluationBatchListItem,
    EvaluationBatchResponse,
    EvaluationRequest,
    EvaluationRunDetail,
    EvaluationRunSummary,
    MetricScoreView,
)
from app.services.evaluation_service import EvaluationService
from app.services.rag_service import RagService

router = APIRouter(
    prefix="/evaluations", tags=["evaluations"], dependencies=[Depends(require_api_key)]
)


def _get_ragas_evaluator(request: Request) -> RagasEvaluator:
    return request.app.state.ragas_evaluator


@router.post("", response_model=EvaluationBatchResponse, status_code=202)
async def run_evaluation(
    payload: EvaluationRequest,
    session: Session = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
    rag_service: RagService = Depends(get_rag_service),
    ragas_evaluator: RagasEvaluator = Depends(_get_ragas_evaluator),
) -> EvaluationBatchResponse:
    dataset_path = settings.datasets_dir / f"golden_v{payload.dataset_version}.json"
    if not dataset_path.exists():
        raise HTTPException(
            status_code=404, detail=f"No dataset found for version {payload.dataset_version!r}"
        )
    dataset = load_dataset(dataset_path)
    cases = dataset.filter(split=payload.split, category=payload.category)
    if payload.case_ids is not None:
        case_ids = set(payload.case_ids)
        cases = [c for c in cases if c.id in case_ids]
    if not cases:
        raise HTTPException(status_code=400, detail="No cases matched the given filters")

    service = EvaluationService(session, rag_service, ragas_evaluator, settings)
    batch_id, results = await service.evaluate_cases(cases)

    return EvaluationBatchResponse(
        batch_id=batch_id,
        cases_run=len(results),
        runs=[
            EvaluationRunSummary(
                run_id=r.run_id,
                case_id=r.case_id,
                category=next(c.category for c in cases if c.id == r.case_id),
                response_status=r.response_status,
                expected_response_status=r.expected_response_status,
            )
            for r in results
        ],
    )


@router.get("", response_model=list[EvaluationBatchListItem])
def list_evaluation_batches(
    session: Session = Depends(get_db_session),
) -> list[EvaluationBatchListItem]:
    return [
        EvaluationBatchListItem(
            batch_id=b.batch_id,
            dataset_version=b.dataset_version,
            cases_run=b.cases_run,
            started_at=b.started_at,
        )
        for b in repo.list_batches(session)
    ]


@router.get("/{batch_id}/results", response_model=list[EvaluationRunDetail])
def get_evaluation_results(
    batch_id: UUID, session: Session = Depends(get_db_session)
) -> list[EvaluationRunDetail]:
    runs = repo.get_batch_results(session, batch_id)
    if not runs:
        raise HTTPException(status_code=404, detail=f"No evaluation batch found: {batch_id}")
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

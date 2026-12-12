"""Read-only endpoints over the file-based golden dataset (Phase 7's
Dataset Management page). The dataset itself stays file-based
(`app/evaluation/datasets/loader.py`'s module docstring) - this is a
view, not a live-editing UI; adding/versioning cases through the
dashboard is a documented gap, not something quietly half-built here.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from app.core.config import Settings, get_settings
from app.core.security import require_api_key
from app.evaluation.datasets.loader import list_available_versions, load_dataset
from app.schemas.dataset import DatasetVersionSummary, EvaluationCaseView

router = APIRouter(prefix="/datasets", tags=["datasets"], dependencies=[Depends(require_api_key)])


@router.get("", response_model=list[DatasetVersionSummary])
def list_datasets_endpoint(
    settings: Settings = Depends(get_settings),
) -> list[DatasetVersionSummary]:
    summaries = []
    for version in list_available_versions(settings.datasets_dir):
        dataset = load_dataset(settings.datasets_dir / f"golden_v{version}.json")
        summaries.append(
            DatasetVersionSummary(
                dataset_version=dataset.dataset_version,
                description=dataset.description,
                case_count=len(dataset.cases),
            )
        )
    return summaries


@router.get("/{version}/cases", response_model=list[EvaluationCaseView])
def list_dataset_cases_endpoint(
    version: str,
    split: str | None = None,
    category: str | None = None,
    settings: Settings = Depends(get_settings),
) -> list[EvaluationCaseView]:
    dataset_path = settings.datasets_dir / f"golden_v{version}.json"
    if not dataset_path.exists():
        raise HTTPException(status_code=404, detail=f"No dataset found for version {version!r}")
    dataset = load_dataset(dataset_path)
    cases = dataset.filter(split=split, category=category)
    return [EvaluationCaseView.model_validate(c, from_attributes=True) for c in cases]

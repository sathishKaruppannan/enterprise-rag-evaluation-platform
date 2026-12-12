"""Orchestrates Phase 6 experiments: creating one, running it against the
golden dataset under its config override, and comparing two completed
experiments through the regression gate.

Deliberately reuses Phase 3's `EvaluationService` rather than a parallel
execution path - an experiment run differs from a plain `/evaluations`
batch run only in which `RagService` it's built against (a different
`retrieval_top_k`/`retrieval_mode`/model) and in tagging each resulting
`EvaluationRunORM` with `experiment_id`. See `app/rag/factory.py` for how
that per-experiment `RagService` gets built from a copy of the app's
`Settings` with the experiment's config merged in.
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.database.models import ExperimentORM
from app.evaluation.datasets.loader import load_dataset
from app.evaluation.experiments.comparison import (
    MetricAggregate,
    aggregate_by_category,
    aggregate_scores,
)
from app.evaluation.ragas.adapter import RagasEvaluator
from app.evaluation.regression.gate import RegressionReport, evaluate_gate
from app.evaluation.regression.thresholds import DEFAULT_THRESHOLDS, RegressionThresholds
from app.rag.factory import build_providers, build_retriever
from app.repositories import experiment_repository as repo
from app.services.evaluation_service import CaseEvaluationResult, EvaluationService
from app.services.rag_service import RagService

logger = logging.getLogger(__name__)


class ExperimentRunError(Exception):
    """The experiment could not run at all (bad config, missing dataset,
    no matching cases) - the experiment row is still persisted in a
    terminal `failed` state with `error` set, so this is a reportable,
    inspectable failure, not a crash with no trace of what happened.
    """


class ExperimentComparisonError(Exception):
    """Two experiments cannot be meaningfully compared - different
    dataset, split, or evaluator version. Comparing anyway would produce
    a number that looks precise but means nothing (Phase 6 acceptance
    criterion: this must be rejected, not silently allowed).
    """


def create_experiment(
    session: Session,
    *,
    name: str,
    description: str | None,
    config: dict[str, object],
    dataset_version: str,
    split: str | None,
) -> ExperimentORM:
    return repo.create_experiment(
        session,
        name=name,
        description=description,
        config=config,
        dataset_version=dataset_version,
        split=split,
    )


async def run_experiment(
    session: Session,
    experiment: ExperimentORM,
    *,
    base_settings: Settings,
    session_factory: sessionmaker[Session],
    ragas_evaluator: RagasEvaluator,
    category: str | None = None,
    case_ids: list[str] | None = None,
    limit: int | None = None,
) -> tuple[uuid.UUID, list[CaseEvaluationResult]]:
    if experiment.status != "pending":
        raise ExperimentRunError(
            f"Experiment {experiment.id} already has status {experiment.status!r} - "
            "create a new experiment to run the same or a different config again."
        )

    experiment.status = "running"
    session.flush()

    try:
        # `experiment.config`'s keys are validated API input (see
        # `app/schemas/experiment.py:ExperimentConfig`) restricted to a
        # closed set of field names that exactly match real `Settings`
        # fields - `model_copy(update=...)` does not itself validate, so
        # that allowlist is what keeps this safe.
        effective_settings = base_settings.model_copy(update=experiment.config)

        dataset_path = (
            effective_settings.datasets_dir / f"golden_v{experiment.dataset_version}.json"
        )
        if not dataset_path.exists():
            raise ExperimentRunError(f"No dataset found for version {experiment.dataset_version!r}")
        dataset = load_dataset(dataset_path)
        cases = dataset.filter(split=experiment.split, category=category)
        if case_ids is not None:
            wanted = set(case_ids)
            cases = [c for c in cases if c.id in wanted]
        if limit is not None:
            cases = cases[:limit]
        if not cases:
            raise ExperimentRunError(
                "No cases matched this experiment's dataset/split plus the given category/"
                "case_ids/limit filters"
            )

        embedding_provider, llm_provider = build_providers(effective_settings)
        retriever = build_retriever(effective_settings, embedding_provider, session_factory)
        rag_service = RagService(
            retriever,
            llm_provider,
            top_k=effective_settings.retrieval_top_k,
            min_score=effective_settings.retrieval_min_score,
        )
        evaluation_service = EvaluationService(
            session, rag_service, ragas_evaluator, effective_settings
        )
        batch_id, results = await evaluation_service.evaluate_cases(
            cases, experiment_id=experiment.id
        )

        experiment.status = "completed"
        experiment.batch_id = batch_id
        experiment.completed_at = datetime.now(UTC)
        session.flush()
        return batch_id, results
    except ExperimentRunError as exc:
        experiment.status = "failed"
        experiment.error = str(exc)
        experiment.completed_at = datetime.now(UTC)
        session.flush()
        raise
    except Exception as exc:
        logger.exception("Experiment %s failed unexpectedly", experiment.id)
        experiment.status = "failed"
        experiment.error = str(exc)
        experiment.completed_at = datetime.now(UTC)
        session.flush()
        raise ExperimentRunError(str(exc)) from exc


@dataclass(frozen=True)
class ComparisonResult:
    baseline: ExperimentORM
    candidate: ExperimentORM
    baseline_overall: dict[str, MetricAggregate]
    candidate_overall: dict[str, MetricAggregate]
    baseline_by_category: dict[str, dict[str, MetricAggregate]]
    candidate_by_category: dict[str, dict[str, MetricAggregate]]
    gate_report: RegressionReport


def compare_experiments(
    session: Session,
    *,
    baseline_id: uuid.UUID,
    candidate_id: uuid.UUID,
    thresholds: RegressionThresholds = DEFAULT_THRESHOLDS,
) -> ComparisonResult:
    baseline = repo.get_experiment(session, baseline_id)
    candidate = repo.get_experiment(session, candidate_id)
    if baseline is None:
        raise ExperimentComparisonError(f"No experiment found: {baseline_id}")
    if candidate is None:
        raise ExperimentComparisonError(f"No experiment found: {candidate_id}")
    if baseline.status != "completed" or candidate.status != "completed":
        raise ExperimentComparisonError(
            "Both experiments must have status 'completed' before comparing "
            f"(baseline={baseline.status!r}, candidate={candidate.status!r})"
        )
    if baseline.dataset_version != candidate.dataset_version:
        raise ExperimentComparisonError(
            "Cannot compare experiments run against different datasets "
            f"({baseline.dataset_version!r} vs {candidate.dataset_version!r})"
        )
    if baseline.split != candidate.split:
        raise ExperimentComparisonError(
            "Cannot compare experiments run against different splits "
            f"({baseline.split!r} vs {candidate.split!r})"
        )

    baseline_runs = repo.get_experiment_runs(session, baseline.id)
    candidate_runs = repo.get_experiment_runs(session, candidate.id)

    baseline_versions = {r.evaluator_version for r in baseline_runs}
    candidate_versions = {r.evaluator_version for r in candidate_runs}
    if baseline_versions != candidate_versions:
        raise ExperimentComparisonError(
            "Cannot compare experiments scored under different evaluator versions "
            f"({sorted(baseline_versions)} vs {sorted(candidate_versions)}) - scoring logic "
            "changed between runs, so the scores aren't comparable."
        )

    baseline_overall = aggregate_scores(baseline_runs)
    candidate_overall = aggregate_scores(candidate_runs)
    baseline_by_category = aggregate_by_category(baseline_runs)
    candidate_by_category = aggregate_by_category(candidate_runs)
    gate_report = evaluate_gate(
        baseline_overall, candidate_overall, baseline_by_category, candidate_by_category, thresholds
    )

    return ComparisonResult(
        baseline=baseline,
        candidate=candidate,
        baseline_overall=baseline_overall,
        candidate_overall=candidate_overall,
        baseline_by_category=baseline_by_category,
        candidate_by_category=candidate_by_category,
        gate_report=gate_report,
    )
